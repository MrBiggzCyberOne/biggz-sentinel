"""Poll Biggz Sentinel over LAN and send alerts through the Telegram Bot API."""

import argparse
import getpass
import json
import os
import sys
import time
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def get_json(url, payload=None, timeout=5):
    if payload is None:
        request = Request(url, headers={"Accept": "application/json"})
    else:
        request = Request(url, json.dumps(payload).encode(),
                          {"Content-Type": "application/json", "Accept": "application/json"})
    with urlopen(request, timeout=timeout) as response:
        data = json.loads(response.read(65537))
    if not isinstance(data, dict):
        raise ValueError("expected JSON object")
    return data


def telegram(token, method, arguments, timeout=8):
    data = get_json("https://api.telegram.org/bot{}/{}".format(token, method),
                    arguments, timeout=timeout)
    if not data.get("ok"):
        raise ValueError("Telegram rejected " + method)
    return data["result"]


def status_text(status):
    def reading(key, suffix, fallback):
        value = status.get(key)
        return fallback if value is None else str(value) + suffix

    door = status.get("door_open")
    lines = [
        "Biggz Sentinel",
        "Mode: " + status["mode"],
        "Radar: " + ("Present" if status["present"] else "Clear"),
        "Distance: " + reading("distance_cm", " cm", "No echo"),
        "Temperature: " + reading("temperature_f", " F", "Unavailable"),
        "Humidity: " + reading("humidity", "% RH", "Unavailable"),
        "Alert: " + ("Active" if status["alert_active"] else "Clear"),
    ]
    if door is not None:
        lines.append("Door: " + ("Open" if door else "Closed"))
    return "\n".join(lines)


def send_message(token, chat_id, text):
    telegram(token, "sendMessage", {"chat_id": chat_id, "text": text})


def parse_device_url(value):
    if "://" not in value:
        value = "http://" + value
    parts = urlsplit(value)
    if (parts.scheme != "http" or not parts.hostname or parts.username or parts.password
            or parts.path not in ("", "/") or parts.query or parts.fragment):
        raise ValueError("Enter the ESP32 LAN address, e.g. http://192.168.1.50")
    return value.rstrip("/")


def bridge(device, token, chat_id):
    boot_id = None
    last_alert = 0
    offset = None
    previous_problem = ""
    print("Bridge ready. Leave it running and arm Sentinel from its LAN dashboard.")
    while True:
        problems = []
        try:
            events = get_json(device + "/api/events")
            if boot_id is None:
                last_alert = int(events["last_seq"])   # Start with current events as a baseline.
            elif boot_id != events["boot"]:
                last_alert = 0
            boot_id = events["boot"]
            for alert in events["alerts"]:
                seq = int(alert["seq"])
                if seq <= last_alert:
                    continue
                label = {"presence_alert": "Radar detected presence.",
                         "door_alert": "The monitored door opened."}.get(alert["code"])
                if label:
                    send_message(token, chat_id, "Biggz Sentinel alert\n" + label)
                    print("Forwarded", alert["code"], seq)
                last_alert = seq
        except (URLError, TimeoutError, OSError, ValueError, KeyError, TypeError):
            problems.append("Alert connection issue")

        try:
            query = {"timeout": 3, "limit": 10, "allowed_updates": ["message"]}
            if offset is not None:
                query["offset"] = offset
            for update in telegram(token, "getUpdates", query):
                message = update.get("message", {})
                chat = message.get("chat", {})
                words = (message.get("text") or "").split()
                command = words[0].split("@", 1)[0].lower() if words else ""
                if chat.get("id") == chat_id and chat.get("type") == "private" and command == "/status":
                    try:
                        result = status_text(get_json(device + "/api/status"))
                    except (URLError, TimeoutError, OSError, ValueError, KeyError, TypeError):
                        result = "Biggz Sentinel is currently unreachable on the local network."
                    send_message(token, chat_id, result)
                offset = update["update_id"] + 1
        except (URLError, TimeoutError, OSError, ValueError, KeyError, TypeError):
            problems.append("Telegram polling issue")

        problem = " / ".join(problems)
        if problem and problem != previous_problem:
            print(problem + ". Retrying.")
        if previous_problem and not problem:
            print("Connections recovered.")
        previous_problem = problem
        if problem:
            time.sleep(3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", help="ESP32 LAN IP or http URL")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Check ESP32 JSON and Telegram token without sending")
    mode.add_argument("--discover-chat", action="store_true", help="Show private chat IDs from pending messages")
    args = parser.parse_args()

    try:
        token = os.environ.get("SENTINEL_BOT_TOKEN") or getpass.getpass("Telegram bot token: ").strip()
        if not token:
            raise ValueError("a Telegram bot token is needed")
        telegram(token, "getMe", {})
        print("Telegram HTTPS and bot token verified.")

        if args.discover_chat:
            updates = telegram(token, "getUpdates", {"timeout": 3, "allowed_updates": ["message"]})
            chat_ids = {update.get("message", {}).get("chat", {}).get("id")
                        for update in updates
                        if update.get("message", {}).get("chat", {}).get("type") == "private"}
            if chat_ids:
                print("Private chat ID(s):", *sorted(chat_ids))
            else:
                print("Send /start to your bot, then run this command again.")
            return 0

        device = parse_device_url(args.device or input("ESP32 dashboard address: ").strip())
        print(status_text(get_json(device + "/api/status")))
        if args.check:
            events = get_json(device + "/api/events")
            print("ESP32 events verified. Session:", events["boot"])
            return 0

        chat_id = int(os.environ.get("SENTINEL_CHAT_ID") or input("Private Telegram chat ID: ").strip())
        if chat_id <= 0:
            raise ValueError("expected a positive private chat ID")
        bridge(device, token, chat_id)
    except KeyboardInterrupt:
        print("\nBridge stopped.")
        return 0
    except (URLError, TimeoutError, OSError, ValueError, KeyError, TypeError) as exc:
        # Do not print exception text, which can contain a URL with the token.
        print("Setup failed ({}). Check the ESP32 URL, token and connectivity.".format(type(exc).__name__),
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
