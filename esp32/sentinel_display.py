"""TFT driver and ultrasonic timing from the Biggz Sentinel bench scripts."""

import framebuf
from machine import Pin, SPI, time_pulse_us
from time import sleep_ms, sleep_us


WIDTH = 240
HEIGHT = 320
BACKGROUND = 0x2108
WHITE = 0xFFFF
CYAN = 0xFF07


class Display:
    def __init__(self):
        self.spi = SPI(2, baudrate=4_000_000, sck=Pin(3),
                       mosi=Pin(45), miso=Pin(46))
        self.cs = Pin(14, Pin.OUT, value=1)
        self.dc = Pin(47, Pin.OUT, value=0)
        reset = Pin(21, Pin.OUT, value=1)
        reset.off()
        sleep_ms(20)
        reset.on()
        sleep_ms(120)

        self.command(0x11)                  # Wake the display.
        sleep_ms(120)
        self.command(0x3A, b"\x55")          # 16-bit RGB565.
        self.command(0x36, b"\x00")          # Tested portrait orientation.
        self.command(0x29)
        sleep_ms(20)
        self.command(0x2A, b"\x00\x00\x00\xEF")
        self.command(0x2B, b"\x00\x00\x01\x3F")
        self.pixels = bytearray(WIDTH * HEIGHT * 2)
        self.canvas = framebuf.FrameBuffer(self.pixels, WIDTH, HEIGHT, framebuf.RGB565)

    def command(self, address, data=None):
        self.cs.off()
        try:
            self.dc.off()
            self.spi.write(bytes((address,)))
            if data is not None:
                self.dc.on()
                self.spi.write(data)
        finally:
            self.cs.on()

    def render(self, status):
        canvas = self.canvas
        canvas.fill(BACKGROUND)
        canvas.text("BIGGZ SENTINEL", 12, 14, CYAN)
        mode = status["mode"]
        if mode == "ARMING":
            mode += " {}s".format(status["arm_seconds"])
        canvas.text(mode, 12, 30, WHITE)
        canvas.hline(12, 49, 216, CYAN)

        distance = status["distance_cm"]
        temperature = status["temperature_f"]
        humidity = status["humidity"]
        rows = (
            ("RADAR PRESENCE", "PRESENT" if status["present"] else "CLEAR"),
            ("ULTRASONIC DISTANCE", "NO ECHO" if distance is None else "{:.1f} cm".format(distance)),
            ("TEMPERATURE", "UNAVAILABLE" if temperature is None else "{:.1f} F".format(temperature)),
            ("HUMIDITY", "UNAVAILABLE" if humidity is None else "{}% RH".format(humidity)),
        )
        for index, (label, value) in enumerate(rows):
            y = 62 + index * 47
            canvas.text(label, 12, y, CYAN)
            canvas.text(value, 12, y + 15, WHITE)

        if status["door_open"] is not None:
            canvas.text("DOOR OPEN" if status["door_open"] else "DOOR CLOSED", 12, 257, WHITE)
        if status["alert_active"]:
            canvas.text("PRESENCE / DOOR ALERT", 12, 275, WHITE)
        if status["high_temp"]:
            canvas.text("HIGH TEMPERATURE", 12, 293, WHITE)
        self.command(0x2C, self.pixels)


def read_distance_cm(trigger, echo):
    trigger.on()
    sleep_us(12)
    trigger.off()
    pulse_us = time_pulse_us(echo, 1, 30_000)
    return pulse_us * 0.0343 / 2 if pulse_us > 0 else None


