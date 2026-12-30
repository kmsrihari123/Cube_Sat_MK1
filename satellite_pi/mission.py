import os
import subprocess
import time
import spidev
from gpiozero import OutputDevice

PHOTO = os.path.expanduser("~/photo.jpg")
PIECE = 200

rst = OutputDevice(25, initial_value=True)
spi = spidev.SpiDev()
spi.open(0, 0)
spi.max_speed_hz = 1000000

def write(reg, val):
    spi.xfer2([reg | 0x80, val])

def read(reg):
    return spi.xfer2([reg & 0x7F, 0])[1]

def start_lora():
    rst.off()
    time.sleep(0.01)
    rst.on()
    time.sleep(0.05)
    if read(0x42) != 0x12:
        print("LoRa NOT FOUND - check wires")
        raise SystemExit
    write(0x01, 0x80)
    time.sleep(0.01)
    write(0x06, 0x6C)
    write(0x07, 0x60)
    write(0x08, 0x00)
    write(0x0E, 0)
    write(0x1D, 0x72)
    write(0x1E, 0x74)
    write(0x09, 0x88)
    write(0x01, 0x81)
    print("LoRa READY")

def send(data):
    write(0x01, 0x81)
    write(0x12, 0xFF)
    write(0x0D, 0)
    spi.xfer2([0x80] + list(data))
    write(0x22, len(data))
    write(0x01, 0x83)
    start = time.time()
    while not read(0x12) & 0x08:
        if time.time() - start > 3:
            return False
        time.sleep(0.01)
    return True

def take_photo():
    subprocess.run(["rpicam-still", "-n", "-t", "2000",
                    "--width", "320", "--height", "240", "-q", "30",
                    "--thumb", "none", "-o", PHOTO],
                   check=True, stderr=subprocess.DEVNULL)
    with open(PHOTO, "rb") as f:
        return f.read()

def send_photo(photo):
    pieces = [photo[i:i + PIECE] for i in range(0, len(photo), PIECE)]
    total = len(pieces)
    if total > 255:
        print("Photo too big")
        return
    photo_id = int(time.time()) % 256
    print("Photo:", len(photo), "bytes,", total, "pieces")
    for turn in (1, 2):
        for i, piece in enumerate(pieces):
            ok = send(bytes([ord("P"), photo_id, i, total]) + piece)
            print(f"Round {turn}: piece {i + 1}/{total}", "" if ok else "FAILED")
            time.sleep(0.1)
    print("Done")

import os
import threading
import serial

EVERY = 60          # seconds between photos
SENSOR_EVERY = 1    # seconds between sensor packets
latest = {"line": "", "time": 0}

def good_line(raw):
    text = raw.decode("ascii", "ignore").strip()
    if not text.startswith("S,") or "*" not in text:
        return None
    body, check = text.rsplit("*", 1)
    total = 0
    for c in body.encode():
        total ^= c
    try:
        return body if int(check, 16) == total else None
    except ValueError:
        return None

def read_stm32():
    port = serial.Serial("/dev/serial0", 115200, timeout=2)
    while True:
        line = good_line(port.readline())
        if line:
            latest["line"] = line
            latest["time"] = time.time()

last_sensors = 0
def sensors_if_due():
    global last_sensors
    if time.time() - last_sensors < SENSOR_EVERY:
        return
    last_sensors = time.time()
    if time.time() - latest["time"] > 5:
        print("No data from STM32")
        return
    print(latest["line"])
    send(latest["line"].encode())
    time.sleep(0.05)

def start_camera():
    return subprocess.Popen(["rpicam-still", "-n", "-t", "2000",
                             "--width", "320", "--height", "240", "-q", "30",
                             "--thumb", "none", "-o", PHOTO],
                            stderr=subprocess.DEVNULL)

start_lora()
threading.Thread(target=read_stm32, daemon=True).start()
count = 0
while True:
    start = time.time()
    camera = start_camera()
    while camera.poll() is None:          # sensors keep flowing while camera works
        sensors_if_due()
        time.sleep(0.1)
    if camera.returncode != 0 or not os.path.exists(PHOTO):
        print("Camera failed, trying again")
        time.sleep(2)
        continue
    with open(PHOTO, "rb") as f:
        photo = f.read()
    os.remove(PHOTO)                      # photo is in memory now, delete the file
    pieces = [photo[i:i + PIECE] for i in range(0, len(photo), PIECE)]
    total = len(pieces)
    photo_id = int(start) % 256
    count += 1
    print(f"Photo {count}: {len(photo)} bytes, {total} pieces")
    n = 0
    while n < total or time.time() - start < EVERY - 0.5:
        sensors_if_due()
        i = n % total
        if not send(bytes([ord("P"), photo_id, i, total]) + pieces[i]):
            print("FAILED piece", i + 1)
        n += 1
        if n == total:
            print(f"Photo {count} sent in {time.time() - start:.0f} s, repeating until next photo")
        time.sleep(0.05)
