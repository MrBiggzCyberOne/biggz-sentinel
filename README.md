# Biggz Sentinel

Biggz Sentinel is an ESP32-S3 monitor for a home lab. It watches for people entering the room, tracks whether the door is open, and monitors temperature and humidity around the equipment. Live readings appear on the built-in TFT and a browser dashboard. A computer running a Telegram bridge can forward alerts when the system is armed and answer a read-only `/status` request.

## Architecture

| Component | What it does |
|---|---|
| ESP32-S3 microcontroller | Reads the sensors, manages alerts, hosts the local dashboard and logs events to flash. |
| ILI9341 TFT screen | Shows live sensor readings, door status, arm state and alerts on the device. |
| LD2410D radar | Detects presence in the monitored area. |
| HC-SR04 ultrasonic sensor | Measures distance from the returning echo. Changes in that distance help detect someone moving through the sensor's beam near the entry. |
| Reed switch and magnet | Detect whether the door is open or closed. The prototype uses a 3D-printed sliding door. |
| DHT11 | Monitors temperature and relative humidity around the equipment. The firmware flags temperatures at or above `HIGH_TEMP_F` and displays humidity so you can spot spikes. |

The Telegram bridge polls the ESP32 over the LAN and connects to Telegram over HTTPS. Keep the ESP32 on the private LAN with no port forwarding. A phone can receive Telegram messages over cellular data while the Telegram bridge is online.

### Door status and Telegram alerts

~~~mermaid
flowchart TB
  Reed["Reed switch"] -->|"Open or closed"| ESP["ESP32-S3"]
  ESP -->|"Door state"| TFT["On-device TFT"]
  ESP -->|"Door state over the LAN"| Dashboard["Browser dashboard"]
  ESP -->|"Append events"| Log["Flash log"]
  ESP -->|"Alert events polled over the LAN"| Bridge["Telegram bridge on a computer"]
  Bridge -->|"HTTPS"| API["Telegram Bot API"]
  API -->|"Door-open notification"| Phone["Telegram app"]
~~~

The TFT and dashboard show door status whether Sentinel is armed or disarmed. Opening the door while armed can generate an alert. The Telegram bridge polls `/api/events` and forwards new alerts to the configured Telegram chat.

## Hardware and wiring

Power down the ESP32 and sensor supplies before changing any wiring.

| Device signal | ESP32-S3 connection or power |
|---|---|
| LD2410D T2/OUT | GPIO 5 |
| LD2410D VCC | Regulated 5 V |
| HC-SR04 TRIG | GPIO 6 |
| HC-SR04 ECHO | GPIO 7. Use a direct connection with the tested 3.3 V-compatible sensor. |
| HC-SR04 VCC | Breadboard 3.3 V rail for the tested sensor. |
| DHT11 data | GPIO 2 through the P8 bridge on the bench shield. |
| ILI9341 TFT | SPI2 with SCK 3, MOSI 45, MISO 46, CS 14, DC 47 and reset 21. Use the TFT power connection on the tested shield. |
| Reed switch | Connect one lead to GND and the other to the input configured as `REED_GPIO` in `wifi_settings.py`. Mount the switch on the frame and the magnet on the sliding door. |
| Ground | Connect the ESP32, sensor supplies, sensors and TFT to a shared ground. |

If your ultrasonic module outputs a 5 V ECHO signal, level-shift it before connecting it to GPIO 7.

### Wiring diagram

~~~mermaid
flowchart TB
  Radar["LD2410D radar (5 V)"] -->|"OUT · GPIO 5"| ESP["ESP32-S3"]
  ESP -->|"TRIG · GPIO 6"| Ultrasonic["HC-SR04 ultrasonic (3.3 V)"]
  Ultrasonic -->|"ECHO · GPIO 7"| ESP
  Climate["DHT11 temperature and humidity"] -->|"DATA · GPIO 2 via P8"| ESP
  Magnet["Magnet on sliding door"] -->|"Closes contact when aligned"| Reed["Reed switch on fixed frame"]
  Reed ---|"One lead · REED_GPIO with pull-up"| ESP
  Reed ---|"Other lead · GND"| Ground["Shared ground"]
  Ground --- ESP
  ESP -->|"SPI2 · SCK 3, MOSI 45, MISO 46, CS 14, DC 47, RST 21"| TFT["ILI9341 TFT"]
~~~

When the door closes, the magnet closes the switch and pulls the input low. Opening the door moves the magnet away and the input's pull-up brings it high.

## Install the ESP32 code

Use [Thonny](https://thonny.org/) with MicroPython firmware for the ESP32-S3.

1. Connect the ESP32 over USB. In Thonny, select **MicroPython (ESP32)** and the board's serial port.
2. Open **View → Files**. Copy `esp32/sentinel_core.py`, `esp32/sentinel_display.py` and `esp32/sentinel_web.py` to the root of the device. You can also open each file and use **File → Save as → MicroPython device**.
3. Copy `esp32/wifi_settings.example.py` to the device as `wifi_settings.py`, or update the copy already on the board. Set `SSID` and `PASSWORD` for the LAN, choose a unique `CONTROL_KEY` using ASCII letters and digits, and set `REED_GPIO` to the GPIO wired to the reed switch. Use `HIGH_TEMP_F` to set the high-temperature threshold in Fahrenheit. A blank control key leaves the dashboard read-only. The TFT and sensors can run without Wi-Fi.
4. Open `esp32/main.py` in Thonny and press **F5**. Open the dashboard address printed in the shell from a browser on the same network. Check the sensor readings and open and close the door to verify both states.
5. Back up any existing startup file. Save `esp32/main.py` to the root of the device as `main.py` and reboot. Biggz Sentinel starts disarmed.

### Use the dashboard

Enter the control key to use these controls.

| Control | What it does |
|---|---|
| **Arm** | Starts a five-second countdown. Once armed, a new radar detection or door opening can trigger an alert. If presence is already detected or the door is open when the countdown ends, the system can alert immediately. |
| **Acknowledge** | Clears the current alert indicator and leaves the arm state unchanged. |
| **Disarm** | Clears the alert indicator and stops new armed alerts. Sensor readings continue to update. |

A continuous radar detection produces one alert until the area clears and presence is detected again. Ultrasonic readings provide additional visibility into movement. Automatic presence alerts use the radar.

The dashboard uses HTTP on the local network. Its read-only JSON endpoints are `/api/status` and `/api/events`.

## Run the Telegram bridge

The bridge requires Python 3 on a computer on the same LAN as the ESP32. The commands below run from the repository root. Use `py` if that is your Python launcher.

1. Create a bot through `@BotFather` or use a bot you already have for Sentinel. Open a private chat with the bot and send `/start`.
2. If you need the chat ID, run the command below and enter your token at the hidden prompt. It lists private chats with pending updates. Run only one bridge or webhook for this bot.

~~~powershell
python host/telegram_bridge.py --discover-chat
~~~

3. Replace the example address with the ESP32 address shown in Thonny. Use `--check` to verify bot credentials and access to the ESP32 endpoints.

~~~powershell
python host/telegram_bridge.py --device http://192.168.1.50 --check
~~~

4. Start the bridge and enter the bot token and chat ID when prompted. You can also supply them through `SENTINEL_BOT_TOKEN` and `SENTINEL_CHAT_ID`.

~~~powershell
python host/telegram_bridge.py --device http://192.168.1.50
~~~

5. With the bridge running, arm Sentinel and trigger a radar or door alert. Check the configured Telegram chat. Send `/status` to test the read-only status reply. To test from outside the LAN, turn off Wi-Fi on the phone and use cellular data.
6. Press **Ctrl+C** to stop the bridge. The ESP32 continues sensing and logging. A fresh bridge starts at the current event sequence and forwards future alerts. During a temporary connection interruption, a running bridge can retry events still held in the ESP32's recent-alert list.

## Flash logs and recovery

Sentinel appends one JSON record per event to `sentinel.log`. Each record includes a boot ID, sequence number, millisecond tick count, level and event code. When the file reaches the 24 KiB limit, it rolls over to `sentinel.log.1`. The device retains the current log and one rotated copy. Sensor and network health events are recorded when the state changes.

To inspect recent entries, stop the program in Thonny with **Ctrl+C** and run this in the shell.

~~~python
print(open("sentinel.log").read()[-1800:])
~~~

Reset the ESP32 to resume monitoring. An earlier boot ID alongside the new boot record shows that logs survived restart.

| Symptom | What to check |
|---|---|
| **NO ECHO** | Place a target in front of the HC-SR04 and confirm a distance reading returns. Check the trigger and echo wiring if the reading stays unavailable. The other sensors continue running. |
| Door state fails to change | Confirm `REED_GPIO` matches the wired input, the other lead goes to ground, and the magnet lines up with the switch when the door is closed. |
| Dashboard unavailable | Check the ESP32's current LAN address and the browser's network connection. Local sensing continues if Wi-Fi drops. |
| Telegram alerts stop | Confirm the bridge is running, then use `--check` to verify the bot and ESP32 connection. |

## Repository files

- `esp32/` contains the MicroPython firmware and the settings template.
- `host/` contains the Python Telegram bridge.
- [`START_HERE.md`](START_HERE.md) has a quick setup and verification checklist.

Keep your local `wifi_settings.py`, Telegram credentials, logs and device backups out of Git.
