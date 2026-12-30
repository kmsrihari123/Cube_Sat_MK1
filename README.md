# CubeSat MK-1

A 1U-style CubeSat prototype that powers itself, reads its environment, takes photos and sends everything to a ground station over a LoRa radio link. It starts its mission on its own as soon as the power switch is turned on. No commands are needed.

Final-year B.Sc Computer Science project by **Sri Hari** (Loyola College, Chennai).

![CubeSat MK-1 CAD model](docs/images/CubeSat_MK1_final_views.png)

> Photos of the real satellite will be added soon.

---

## Mission

| # | Objective | How |
|---|---|---|
| 1 | Measure the environment | Temperature, humidity, pressure, altitude, 6 gas sensors |
| 2 | Know orientation and position | MPU6050 (roll / pitch), GPS |
| 3 | Live telemetry | Sensor packet every **1 s** over LoRa |
| 4 | Imaging | One photo every **60 s**, deleted from the Pi after loading |
| 5 | Ground station | ESP32 + Ra-02 receiver, live display on a laptop |
| 6 | Self-powered | 2S 18650 pack (7.4 V) with two buck converters |
| 7 | Autonomous | Mission starts at power-on (systemd service) |

**Future:** high-altitude balloon flight with a target range of 15 km.

---

## System overview

```
 Sensors ──► STM32 Black Pill ──UART──► Raspberry Pi Zero W ──SPI──► Ra-02 LoRa ))) 433.5 MHz
 (DHT11, BMP280, MPU6050,              (camera, packet                                  │
  GPS, 6× MQ gas, OLED)                 builder, photo splitter)                        ▼
                                                                         Ra-02 + ESP32 (ground)
                                                                                 │ USB
                                                                                 ▼
                                                                       Laptop: ground_station.py
```

### Subsystems

| Subsystem | Hardware | Job |
|---|---|---|
| **OBC / sensors** | STM32F411CE Black Pill | Reads every sensor, sends one checksummed line per second |
| **Payload / COM** | Raspberry Pi Zero W + OV5647 camera + Ra-02 (SX1278) | Takes photos, packs sensor data and photo pieces into LoRa packets |
| **EPS** | 2S 18650 → switch → fuse → 2× LM2596 buck | Buck A: Pi + STM32 layer (5.1 V). Buck B: gas sensor heaters (5.0 V) |
| **Ground station** | ESP32 + Ra-02 + laptop | Receives packets, shows live data and rebuilds photos |

### Layer stack

| Layer | Contents |
|---|---|
| Top cover | GPS module (inside, on brackets) |
| L2 | Raspberry Pi Zero W, LoRa, RTC |
| L3 | STM32 + sensors (DHT11, BMP280, MPU6050, OLED) |
| L4 | Gas sensor tray (6 MQ sensors) |
| Bottom | Battery + power (bucks, fuse, switch) |

---

## Radio link

| Setting | Value |
|---|---|
| Module | Ai-Thinker Ra-02 (SX1278) |
| Frequency | 433.5 MHz |
| Spreading factor | SF7 |
| Bandwidth | 125 kHz |
| Coding rate | 4/5 |
| CRC | On |
| TX power | 10 dBm (India 433 MHz licence-free limit) |

### Packet types

| Packet | Format |
|---|---|
| **Sensors** | ASCII: `S,temp,hum,hPa,alt,roll,pitch,lat,lon,sats,g1,g2,g3,g4,g5,g6` |
| **Photo piece** | Binary: `'P'`, photo id, piece index, total pieces, then up to 200 bytes of JPEG |

- Missing sensors send `-`. Gas sensors send `W` while warming up (5 min).
- The STM32 adds an XOR checksum (`*XX`). The Pi drops any line that fails it.
- Photo pieces repeat until the next photo, so the ground station can fill in any it missed.

---

## Repository layout

```
cad/                 CubeSat_MK1_final.zip  (STEP assembly: frame, trays, boards, threaded rods, nuts, harnesses)
docs/images/         Renders (photos of the real build coming soon)
firmware/stm32/      STM32 sensor firmware (Arduino, STM32duino core)
firmware/esp32_ground_rx/  ESP32 ground receiver
satellite_pi/        Raspberry Pi code: mission.py, mission.service, photo scripts
ground_station/      Laptop ground station (live data + photos)
```

---

## Wiring

### STM32 Black Pill

| Part | Connection |
|---|---|
| Power | 5V + G from Buck A |
| I2C bus (MPU6050 0x68, BMP280 0x76, OLED 0x3C) | SCL **B6**, SDA **B7**, VCC 3V3 |
| DHT11 | **B5** |
| GPS | GPS TX → **A3**, GPS RX → **A2**, VCC 3V3 |
| Gas sensors (AO) | **A0, A1, A4, A5, A6, A7** |
| To Pi | **A9** → Pi pin 10, **G** → Pi pin 6 |
| Programming header | G, A10, A9 (CP2102: TXD→A10, RXD→A9, GND→G, **no 5V**) |

### Raspberry Pi Zero W → Ra-02

| Ra-02 | Pi physical pin |
|---|---|
| 3.3V | 17 |
| GND | 20 |
| MOSI | 19 |
| MISO | 21 |
| SCK | 23 |
| NSS | 24 |
| RST | 22 (GPIO25) |

Pi power: pin 2 (5V) and pin 6 (GND) from Buck A, set to 5.1 V.

### ESP32 ground station → Ra-02

| Ra-02 | ESP32 |
|---|---|
| SCK | 18 |
| MISO | 19 |
| MOSI | 23 |
| NSS | 5 |
| RST | 14 |
| DIO0 | 26 |

---

## Setup

### 1. STM32
1. Arduino IDE with the **STM32duino** core. Board: Black Pill F411CE.
2. Libraries: DHT sensor library, Adafruit BMP280, Adafruit SSD1306, Adafruit GFX, TinyGPSPlus.
3. Upload method: **STM32CubeProgrammer (Serial)** through a CP2102.
4. Hold BOOT0, tap NRST, release BOOT0, Upload, then tap NRST.
5. Set `GAS_FITTED = false` if the gas board is not connected.

### 2. Raspberry Pi
```bash
sudo raspi-config nonint do_spi 0
sudo raspi-config nonint do_serial_cons 1
sudo raspi-config nonint do_serial_hw 0
sudo apt install -y python3-serial python3-spidev python3-gpiozero
cp satellite_pi/mission.py ~/
sudo cp satellite_pi/mission.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now mission.service
```

### 3. Ground station
1. Upload `firmware/esp32_ground_rx` to the ESP32 (library: **LoRa** by Sandeep Mistry).
2. On the laptop:
   ```bash
   pip install pyserial pillow
   python ground_station/ground_station.py
   ```
3. Set `PORT` at the top of `ground_station.py` to the ESP32's COM port.

### 4. Run
Turn on the battery switch. Within about 2 minutes, sensor data arrives every second and a new photo every minute.

---

## Lessons learned

- **Never back-power the Pi.** A USB-serial adapter's 5V wire connected at the same time as the battery, plus repeated hot-plugging, damaged the Pi Zero W's RUN line. It was found and worked around at board level. Now the programming header uses TX, RX and GND only.
- **Always `sudo shutdown now`** before cutting power, to protect the SD card.
- **Split the power:** the gas heaters (~0.9 A) have their own buck so the Pi's supply stays clean and cool.
- **Mind the ADC limit:** MQ sensor outputs can reach 5 V. Use a 10k/10k divider on each AO line for the STM32's 3.3 V pins.

---

## Project reviews

| Review | Demo |
|---|---|
| 1 | Photo downlink + GPS, DHT11, BMP280 |
| 2 | + gas sensor array |
| 3 | Complete working satellite |

## Status

- [x] LoRa link Pi → ESP32
- [x] Photo downlink
- [x] All sensors on the STM32
- [x] STM32 → Pi → ground full chain
- [x] Auto-start on power-on
- [ ] Gas sensor voltage dividers
- [ ] 30-minute soak test
- [ ] Read-only SD card
- [ ] Photos of the real build
