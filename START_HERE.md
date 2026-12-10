# Biggz Sentinel quick start

1. Wire the radar, ultrasonic sensor, DHT11, TFT and door reed switch using the [wiring table and diagram](README.md#hardware-and-wiring).
2. Follow the [ESP32 installation steps](README.md#install-the-esp32-code). Configure the private Wi-Fi settings and set `REED_GPIO` to the pin wired to the door switch.
3. Run `main.py` in Thonny and open the dashboard address shown in the shell. Walk into radar range, move through the ultrasonic beam, and open and close the door. Check that the TFT and dashboard update. Verify the temperature and humidity readings.
4. Close the door and clear the radar area. Start the [Telegram bridge](README.md#run-the-telegram-bridge) and arm Sentinel. After the countdown, open the door and check for a Telegram alert. Acknowledge the alert, close the door and repeat the test with a radar detection.
5. Disarm Sentinel and verify that live readings still update. Save `main.py` as the startup file on the device, reboot and confirm the dashboard returns. Check that the [flash log](README.md#flash-logs-and-recovery) still contains earlier events.
