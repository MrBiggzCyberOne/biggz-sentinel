"""Small local HTTP dashboard and JSON API for Biggz Sentinel."""

import json
import socket
from time import ticks_diff, ticks_ms

MAX_REQUEST = 2048
REQUEST_MS = 350
SOCKET_TIMEOUT = 0.15

DASHBOARD = b"""<!doctype html>
<html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Biggz Sentinel</title>
<style>
:root{color-scheme:dark;font:17px system-ui;background:#0b1522;color:#f3f7ff}
main{max-width:36rem;margin:3rem auto;padding:0 1rem}
dl{display:grid;grid-template-columns:1fr 1fr;gap:.65rem;padding:1rem;
background:#142338;border-radius:.6rem}
dd{margin:0;color:#9ee7f1}button,input{font:inherit;padding:.55rem;margin:.2rem}
button{cursor:pointer}label{display:block}#notice{min-height:1.5rem}
</style>
<main><h1>Biggz Sentinel</h1>
<dl><dt>Mode</dt><dd id="mode">Connecting</dd>
<dt>Radar</dt><dd id="presence">---</dd>
<dt>Distance</dt><dd id="range">---</dd>
<dt>Temperature</dt><dd id="temp">---</dd>
<dt>Humidity</dt><dd id="humidity">---</dd>
<dt>Door</dt><dd id="door">---</dd>
<dt>Alert</dt><dd id="alert">---</dd></dl>
<label for="key">Local control key</label>
<input id="key" type="password" autocomplete="off" maxlength="128">
<div><button data-action="arm">Arm</button><button data-action="disarm">Disarm</button>
<button data-action="ack">Acknowledge</button></div>
<p id="notice" role="status"></p>
</main><script>
const put = (id, text) => document.getElementById(id).textContent = text;
const value = (n, unit, missing) => n === null ? missing : n + unit;
const load = (url, options) => {
  const controller = new AbortController();
  const deadline = setTimeout(() => controller.abort(), 2200);
  return fetch(url, {...options, signal: controller.signal, cache: "no-store"})
    .then(async res => {
      if (!res.ok) throw Error(res.status);
      return res.json();
    }).finally(() => clearTimeout(deadline));
};
async function refresh() {
  try {
    const s = await load("/api/status");
    put("mode", s.mode === "ARMING" ? "ARMING " + s.arm_seconds + " s" : s.mode);
    put("presence", s.present ? "Present" : "Clear");
    put("range", value(s.distance_cm, " cm", "No echo"));
    put("temp", value(s.temperature_f, " F", "Unavailable") + (s.high_temp ? " - High" : ""));
    put("humidity", value(s.humidity, "% RH", "Unavailable"));
    put("door", s.door_open === null ? "Not connected" : s.door_open ? "Open" : "Closed");
    put("alert", s.alert_active ? "Active" : "Clear");
  } catch (err) {
    put("mode", "Disconnected - values may be stale");
  }
  setTimeout(refresh, 1400);
}
for (const button of document.querySelectorAll("[data-action]")) {
  button.onclick = async () => {
    try {
      const s = await load("/api/" + button.dataset.action, {
        method: "POST", headers: {"X-Sentinel-Key": document.getElementById("key").value}
      });
      put("notice", "Mode " + s.mode + (s.alert_active ? " - active alert" : ""));
    } catch (err) {
      put("notice", String(err.message) === "403" ?
        "Check the local control key." : "Could not reach the Sentinel.");
    }
  };
}
refresh();
</script></html>
"""


def open_listener():
    server = socket.socket()
    try:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("0.0.0.0", 80))
        server.listen(3)
        server.setblocking(False)
        return server
    except OSError:
        server.close()
        raise


def read_request(client):
    request = b""
    started = ticks_ms()
    while b"\r\n\r\n" not in request:
        if len(request) >= MAX_REQUEST or ticks_diff(ticks_ms(), started) > REQUEST_MS:
            raise ValueError("incomplete request")
        more = client.recv(min(256, MAX_REQUEST - len(request)))
        if not more:
            raise ValueError("missing request")
        request += more

    first, *headers = request.split(b"\r\n\r\n", 1)[0].split(b"\r\n")
    method, path, protocol = first.decode().split()
    if protocol not in ("HTTP/1.0", "HTTP/1.1") or not path.startswith("/"):
        raise ValueError("invalid request line")

    values = {}
    for item in headers:
        name, value = item.decode().split(":", 1)
        values[name.lower()] = value.strip()
    return method, path.split("?", 1)[0], values


def respond(client, status, body, mime="application/json; charset=utf-8"):
    if isinstance(body, dict):
        body = json.dumps(body).encode()
    headers = (
        "HTTP/1.1 {}\r\nContent-Type: {}\r\nContent-Length: {}\r\n"
        "Cache-Control: no-store\r\nConnection: close\r\n"
        "X-Content-Type-Options: nosniff\r\n\r\n"
    ).format(status, mime, len(body)).encode()
    client.sendall(headers)
    client.sendall(body)


def handle_client(client, sentinel, control_key):
    try:
        method, path, headers = read_request(client)
    except (ValueError, UnicodeError):
        respond(client, "400 Bad Request", {"error": "invalid request"})
        return

    now = ticks_ms()
    if method == "GET" and path == "/":
        respond(client, "200 OK", DASHBOARD, "text/html; charset=utf-8")
    elif method == "GET" and path == "/api/status":
        respond(client, "200 OK", sentinel.status(now))
    elif method == "GET" and path == "/api/events":
        resp = {"boot": sentinel.boot_id, "last_seq": sentinel.sequence,
                "alerts": sentinel.alerts}
        respond(client, "200 OK", resp)
    elif method == "POST" and path in ("/api/arm", "/api/disarm", "/api/ack"):
        if not control_key or headers.get("x-sentinel-key") != control_key:
            respond(client, "403 Forbidden", {"error": "control key required"})
            return
        sentinel.command(now, path.rsplit("/", 1)[1])
        respond(client, "200 OK", sentinel.status(now))
    else:
        respond(client, "404 Not Found", {"error": "route not found"})


def poll_server(server, sentinel, control_key):
    try:
        client, _ = server.accept()
    except OSError as exc:
        if exc.args and exc.args[0] in (11, 35, 10035):  # EAGAIN or EWOULDBLOCK
            return
        raise

    try:
        client.settimeout(SOCKET_TIMEOUT)
        handle_client(client, sentinel, control_key)
    except OSError:
        # A slow or disconnected browser can lose its request safely.
        pass
    finally:
        client.close()
