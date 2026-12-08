# Biggz Sentinel handoff

**Code due Tuesday, December 8, 2026, at 11:59 p.m. Mountain. Device and video due Thursday, December 10.**

## First bench session

1. Keep the working spare HC-SR04. Connect the radar, DHT11 and TFT using their tested wiring. The plate sweep passed the moving-target check.
2. Connect the ESP32 directly to the laptop. In Thonny select **MicroPython (ESP32)** and the working COM port. COM7 was used for the ultrasonic run.
3. Use the [installation steps](README.md#install-the-esp32-code). Save the three support modules and private Wi-Fi settings to the ESP32. Run the supplied main.py from the computer with **F5** for the first integrated check.
4. Open the **Dashboard: http://...** address printed in Thonny. Move the plate and walk in and out of radar range. Look for independent changes in distance and presence on the TFT and browser.
5. Enter your control key in the browser and press **Arm**. Step away during the countdown, then walk into radar range. Look for one alert. Press **Acknowledge**, then **Disarm**. Leave the radar area long enough for it to clear, walk back in, and confirm presence changes without an armed alert.
6. Run the [Telegram bridge](README.md#run-the-telegram-bridge) before arming again. Trigger one new alert. Turn off Wi-Fi on the phone and send **/status** to test internet access while the laptop bridge stays online.
7. Once the integrated test works, save the supplied main.py as the ESP32 startup file. Restart and confirm the display and dashboard come back. Inspect the flash log for the earlier event.

Use the known wiring and browser controls first. Leave the optional door input disabled for this bench run. Defer touchscreen, servos and camera.

## Turn in the code

- Put the contents of this folder in the Biggz Sentinel Git repository. The README has the wiring table and circuit diagram.
- Review the staged files. Keep real Wi-Fi settings, logs and Telegram credentials out of Git. Complete peer review if outstanding, push the finished code, and verify the instructor can open the repository link. Submit the link through the course instructions.
- For the December 10 video, show the sensors changing the TFT and dashboard, an alert appearing on the phone, and a flash log surviving a reboot. Explain the replacement ultrasonic sensor test and how the laptop bridge works.
