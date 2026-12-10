# Biggz Sentinel

Biggz Sentinel is a project for monitoring a home lab. It monitors activity and room conditions near home-lab equipment. An ESP32-S3 displays live presence, straight-ahead distance, temperature, humidity and door status on a TFT and a LAN dashboard. A laptop bridge can send armed alerts to one Telegram chat and answer a read-only /status request.

## Architecture

- The LD2410D provides presence. The HC-SR04 reports distance along its aim. Both readings are independent.
- The ESP32 is a local HTTP server. A browser displays sensor data and offers arm, disarm and acknowledge controls.
- The laptop polls the ESP32 on the LAN and makes outbound HTTPS requests to Telegram. The phone can use its cellular connection. Leave the ESP32 on the private LAN with no port forwarding.
- The ESP32 appends sensor, network, and alert events to its own flash.

### Door status and Telegram alerts

~~~mermaid
flowchart TB
  Reed["Sliding-door reed switch"] -->|"Open or closed"| ESP["ESP32-S3"]
  ESP -->|"Door state"| TFT["On-device TFT"]
  ESP -->|"Door state over the LAN"| Dashboard["Browser dashboard"]
  ESP -->|"Append events"| Log["Flash log"]
  ESP -->|"Alert events polled over the LAN"| Bridge["Laptop Python bridge"]
  Bridge -->|"HTTPS"| API["Telegram Bot API"]
  API -->|"Door-open notification"| Phone["Telegram app"]
~~~

Door status updates in both modes. Opening the door while armed can generate a door alert. The laptop bridge polls `/api/events` to forward that alert to Telegram.

## Hardware and wiring

Reuse the tested bench wiring and power arrangements. Power the boards down before adding or switching leads.

| Device signal | ESP32-S3 connection or power |
|---|---|
| LD2410D T2/OUT | GPIO 5 on the same common-ground setup used on the bench |
| LD2410D VCC | Regulated 5 V for the tested radar module |
| HC-SR04 TRIG | GPIO 6 |
| HC-SR04 ECHO | GPIO 7, direct for the tested 3.3 V-compatible spare |
| HC-SR04 VCC | Breadboard 3.3 V rail for the working spare |
| DHT11 data | GPIO 2, using the working P8 bridge on the bench shield |
| ILI9341 TFT | SPI2 with SCK 3, MOSI 45, MISO 46, CS 14, DC 47 and reset 21. Use the same shield and TFT power as the display test. |
| Ground | ESP32, sensor supply rails, sensors and TFT share ground. |
| Normally open door reed switch | Connect one lead to GND and the other to the GPIO configured as `REED_GPIO` in `wifi_settings.py`. The switch mounts on the fixed frame and the magnet mounts on the sliding door. When the door closes, the magnet closes the switch. |

A 5 V ECHO output requires level shifting before GPIO 7. The baseline uses the working 3.3 V spare.

### Wiring diagram

~~~mermaid
flowchart TB
  Radar["LD2410D radar (5 V)"] -->|"OUT · GPIO 5"| ESP["ESP32-S3"]
  ESP -->|"TRIG · GPIO 6"| Ultrasonic["HC-SR04 ultrasonic (3.3 V)"]
  Ultrasonic -->|"ECHO · GPIO 7"| ESP
  Climate["DHT11 temperature and humidity"] -->|"DATA · GPIO 2 via P8"| ESP
  Magnet["Magnet on sliding door"] -->|"Closes contact when aligned"| Reed["Normally open reed on fixed frame"]
  Reed ---|"One lead · REED_GPIO with pull-up"| ESP
  Reed ---|"Other lead · GND"| Ground["Shared ground"]
  Ground --- ESP
  ESP -->|"SPI2 · SCK 3, MOSI 45, MISO 46, CS 14, DC 47, RST 21"| TFT["ILI9341 TFT"]
~~~

When the door closes, the magnet closes the reed contact and pulls the input low. When the door opens, the pull-up brings the input high.

## Install the ESP32 code

Use the ESP32-S3 MicroPython firmware already working in Thonny. The firmware uses standard ESP32 MicroPython modules.

1. Plug the ESP32 directly into the laptop. In Thonny select **MicroPython (ESP32)** and the active COM port.
2. In **View → Files**, find this project's esp32 folder in the computer pane and the device root in the lower pane. Upload sentinel_core.py, sentinel_display.py and sentinel_web.py to the device root. You can also open each file and select **File → Save as → MicroPython device**.
3. Save a private copy of wifi_settings.example.py to the device root as wifi_settings.py. Enter your SSID, password and a unique local control key using ASCII letters and digits. If the device already has wifi_settings.py, keep the working SSID and PASSWORD and add CONTROL_KEY. A blank key makes the dashboard read-only. The TFT and sensors can operate offline.
4. Open esp32/main.py on the computer and press F5. Watch for **Dashboard: http://...**. Open that address on the same network. Verify the hardware responds before installing automatic startup.
5. Back up the old startup file if present. Save the supplied main.py to the ESP32 root as main.py. Reboot. Biggz Sentinel starts disarmed.

### Use the dashboard

Arming starts a five-second countdown. A new radar detection while armed creates an alert. If radar is already occupied when the countdown ends, it alerts once then. Continuous presence produces one alert per detection. Acknowledge clears the alert indicator while leaving the system armed. Disarm prevents new alert events while sensing continues. Opening the monitored door while armed can trigger a door alert.

The dashboard uses plain HTTP on the trusted LAN. Use a key unique to the device. The read-only JSON endpoints are /api/status and /api/events.

## Run the Telegram bridge

Use the laptop's Python 3. The bridge uses the standard library. Run these commands from the project folder using your available Python command (python or py).

1. Use the Telegram bot you set aside for this project or create one through @BotFather. Send /start in a private chat with the bot. Keep its token private.
2. If you need the chat ID, run this command and enter the bot token at its hidden prompt. It shows private chat IDs with pending messages on the bot. Use one bridge or webhook for this bot.

~~~powershell
python host/telegram_bridge.py --discover-chat
~~~

3. Replace the example IP with the address printed in Thonny. Check the bot login and ESP32 endpoints without sending a Telegram message.

~~~powershell
python host/telegram_bridge.py --device http://192.168.1.50 --check
~~~

4. Start the bridge, entering the token and chat ID when prompted. The optional environment variables are SENTINEL_BOT_TOKEN and SENTINEL_CHAT_ID.

~~~powershell
python host/telegram_bridge.py --device http://192.168.1.50
~~~

5. Leave the bridge running before you arm. Walk into range once and check for an alert. Turn off Wi-Fi on the phone and send /status. The bridge responds to that command only from your configured private chat.
6. Ctrl+C stops the bridge. The ESP32 continues local sensing and logging. A fresh bridge starts with the current event sequence and forwards future alerts. During a connection interruption it can retry events retained in the ESP32's recent-event list.

## Flash logs and recovery

The device appends JSON lines to sentinel.log. A record has a boot ID, sequence number, ESP32 tick timestamp, level and event code. At 24 KiB the file rolls to sentinel.log.1. Two generations are retained. Sensor and network health changes are logged on transitions to keep flash usage bounded.

Stop the program with **Ctrl+C** in Thonny and inspect the tail:

~~~python
print(open("sentinel.log").read()[-1800:])
~~~

Reboot, stop the new run, and look for an earlier boot ID alongside the new boot record. Resume with a reset. A missed echo displays **NO ECHO** while the other sensors continue. Bring the plate back to see distance recover. If Wi-Fi drops, local sensing continues and the dashboard comes back after reconnection.

## Files for Git

Commit the esp32 and host folders, README.md, START_HERE.md, and .gitignore. The Wi-Fi example in the esp32 folder has blank credentials. Keep the private wifi_settings.py, Telegram token, logs and unrelated board backups outside the commit.
