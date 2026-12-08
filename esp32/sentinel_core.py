"""Biggz Sentinel arming, event tracking and persistent flash log."""

import json
import os
from time import ticks_add, ticks_diff

LOG_LIMIT = 24 * 1024
MAX_RECENT_ALERTS = 12


def append_log(record, path="sentinel.log"):
    """Append a JSON line. Retain one previous generation when full."""
    line = json.dumps(record) + "\n"
    try:
        size = os.stat(path)[6]
    except OSError:
        size = 0
    if size + len(line) > LOG_LIMIT:
        try:
            os.remove(path + ".1")
        except OSError:
            pass
        os.rename(path, path + ".1")
    with open(path, "a") as log:
        log.write(line)


class Sentinel:
    def __init__(self, boot_id, now, arm_delay_ms=5000, high_temp_f=85.0,
                 logger=append_log):
        self.boot_id = boot_id
        self.arm_delay_ms = arm_delay_ms
        self.high_temp_f = high_temp_f
        self.logger = logger
        self.mode = "DISARMED"
        self.arm_at = now
        self.present = False
        self.distance_cm = None
        self.temperature_f = None
        self.humidity = None
        self.door_open = None
        self.high_temp = False
        self.alert_active = False
        self.alerts = []
        self.sequence = 0
        self.health = {}
        self.event(now, "info", "boot")

    def event(self, now, level, code):
        self.sequence += 1
        record = {"boot": self.boot_id, "seq": self.sequence,
                  "ticks_ms": now, "level": level, "code": code}
        try:
            self.logger(record)
        except OSError:
            print("Flash log write failed:", code)
        return record

    def check_health(self, now, name, good):
        """Log only transitions so missing echoes cannot fill flash every loop."""
        if self.health.get(name) == good:
            return
        self.health[name] = good
        self.event(now, "info" if good else "error",
                   name + ("_ok" if good else "_unavailable"))

    def command(self, now, action):
        if action == "arm" and self.mode == "DISARMED":
            self.mode = "ARMING"
            self.arm_at = ticks_add(now, self.arm_delay_ms)
            self.event(now, "info", "arming")
        elif action == "disarm" and self.mode != "DISARMED":
            self.mode = "DISARMED"
            self.alert_active = False
            self.event(now, "info", "disarmed")
        elif action == "ack" and self.alert_active:
            self.alert_active = False
            self.event(now, "info", "alert_acknowledged")

    def update(self, now, present, distance_cm, temp_f, humidity, door_open):
        old_present = self.present
        old_door = self.door_open
        old_high_temp = self.high_temp
        self.present = present
        self.distance_cm = distance_cm
        self.temperature_f = temp_f
        self.humidity = humidity
        self.door_open = door_open
        self.high_temp = temp_f is not None and temp_f >= self.high_temp_f

        self.check_health(now, "echo", distance_cm is not None)
        self.check_health(now, "climate", temp_f is not None)
        if present != old_present:
            self.event(now, "info", "presence" if present else "clear")
        if self.high_temp != old_high_temp:
            self.event(now, "info", "high_temperature" if self.high_temp else "temperature_normal")

        just_armed = self.mode == "ARMING" and ticks_diff(now, self.arm_at) >= 0
        if just_armed:
            self.mode = "ARMED"
            self.event(now, "info", "armed")

        new_presence = present and (not old_present or just_armed)
        new_open_door = door_open is True and (old_door is not True or just_armed)
        if self.mode == "ARMED" and (new_presence or new_open_door):
            code = "presence_alert" if new_presence else "door_alert"
            self.alert_active = True
            self.alerts.append(self.event(now, "alert", code))
            if len(self.alerts) > MAX_RECENT_ALERTS:
                self.alerts.pop(0)

    def status(self, now):
        arm_ms = max(0, ticks_diff(self.arm_at, now)) if self.mode == "ARMING" else 0
        return {
            "mode": self.mode,
            "arm_seconds": (arm_ms + 999) // 1000,
            "present": self.present,
            "distance_cm": round(self.distance_cm, 1) if self.distance_cm is not None else None,
            "temperature_f": self.temperature_f,
            "humidity": self.humidity,
            "high_temp": self.high_temp,
            "door_open": self.door_open,
            "alert_active": self.alert_active,
        }
