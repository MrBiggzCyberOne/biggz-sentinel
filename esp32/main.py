"""Biggz Sentinel ESP32-S3 firmware. Install the companion modules beside it."""

import binascii
import network
import os
from machine import Pin
from time import sleep_ms, ticks_add, ticks_diff, ticks_ms

import dht
from sentinel_core import Sentinel
from sentinel_display import Display, read_distance_cm
from sentinel_web import open_listener, poll_server

SAMPLE_MS = 280
CLIMATE_MS = 2000
TFT_MS = 700
RETRY_MS = 12000


def load_settings():
    try:
        import wifi_settings
    except ImportError:
        print("Add private wifi_settings.py for the LAN dashboard.")
        return "", "", "", None, 85.0

    return (getattr(wifi_settings, "SSID", ""), getattr(wifi_settings, "PASSWORD", ""),
            getattr(wifi_settings, "CONTROL_KEY", ""), getattr(wifi_settings, "REED_GPIO", None),
            getattr(wifi_settings, "HIGH_TEMP_F", 85.0))


def main():
    ssid, password, key, reed_gpio, high_temp = load_settings()
    start = ticks_ms()
    sentinel = Sentinel(binascii.hexlify(os.urandom(6)).decode(), start, high_temp_f=high_temp)
    radar = Pin(5, Pin.IN)
    trigger = Pin(6, Pin.OUT, value=0)
    echo = Pin(7, Pin.IN)
    climate = dht.DHT11(Pin(2))
    reed = Pin(reed_gpio, Pin.IN, Pin.PULL_UP) if reed_gpio is not None else None

    try:
        display = Display()
    except (OSError, MemoryError):
        display = None
        sentinel.event(start, "error", "tft_start_failed")

    wifi = network.WLAN(network.STA_IF) if ssid else None
    if wifi is not None:
        try:
            wifi.active(True)
        except OSError:
            sentinel.event(start, "error", "wifi_activation_failed")

    server = None
    sample_at = tft_at = wifi_at = listen_at = climate_at = start
    temp_f = humidity = None
    print("Biggz Sentinel started in DISARMED mode.")

    try:
        while True:
            now = ticks_ms()
            if ticks_diff(now, climate_at) >= 0:
                climate_at = ticks_add(now, CLIMATE_MS)
                try:
                    climate.measure()
                    temp_f = climate.temperature() * 9 / 5 + 32
                    humidity = climate.humidity()
                except OSError:
                    temp_f = humidity = None

            if ticks_diff(now, sample_at) >= 0:
                sample_at = ticks_add(now, SAMPLE_MS)
                distance = read_distance_cm(trigger, echo)
                door_open = bool(reed.value()) if reed is not None else None
                sentinel.update(now, bool(radar.value()), distance, temp_f, humidity, door_open)

            if display is not None and ticks_diff(now, tft_at) >= 0:
                tft_at = ticks_add(now, TFT_MS)
                try:
                    display.render(sentinel.status(now))
                except OSError:
                    sentinel.check_health(now, "tft", False)
                else:
                    sentinel.check_health(now, "tft", True)

            if wifi is not None:
                connected = wifi.isconnected()
                sentinel.check_health(now, "wifi", connected)
                if not connected:
                    if server is not None:
                        server.close()
                        server = None
                        listen_at = now
                    if ticks_diff(now, wifi_at) >= 0:
                        wifi_at = ticks_add(now, RETRY_MS)
                        try:
                            if not wifi.active():
                                wifi.active(True)
                            wifi.disconnect()
                            if password:
                                wifi.connect(ssid, password)
                            else:
                                wifi.connect(ssid)
                        except OSError:
                            pass
                elif server is None and ticks_diff(now, listen_at) >= 0:
                    try:
                        server = open_listener()
                        print("Dashboard: http://{}".format(wifi.ifconfig()[0]))
                    except OSError:
                        listen_at = ticks_add(now, RETRY_MS)
                        sentinel.check_health(now, "http", False)
                    else:
                        sentinel.check_health(now, "http", True)

            if server is not None:
                try:
                    poll_server(server, sentinel, key)
                except OSError:
                    server.close()
                    server = None
                    listen_at = ticks_add(now, RETRY_MS)
                    sentinel.check_health(now, "http", False)

            sleep_ms(30)
    finally:
        if server is not None:
            server.close()
        trigger.off()


if __name__ == "__main__":
    main()
