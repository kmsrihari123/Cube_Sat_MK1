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

EVERY = 15      # seconds between photos

def start_camera():
    return subprocess.Popen(["rpicam-still", "-n", "-t", "2000",
                             "--width", "320", "--height", "240", "-q", "30",
                             "--thumb", "none", "-o", PHOTO],
                            stderr=subprocess.DEVNULL)

start_lora()
camera = start_camera()
count = 0
while True:
    if camera.wait() != 0:
        print("Camera failed, trying again")
        time.sleep(2)
        camera = start_camera()
        continue
    with open(PHOTO, "rb") as f:
        photo = f.read()
    start = time.time()
    camera = start_camera()          # next photo, while this one is sent
    pieces = [photo[i:i + PIECE] for i in range(0, len(photo), PIECE)]
    total = len(pieces)
    photo_id = int(start) % 256
    count += 1
    print(f"Photo {count}: {len(photo)} bytes, {total} pieces")
    n = 0
    while n < total or time.time() - start < EVERY - 0.5:
        i = n % total                # spare time: send pieces again
        if not send(bytes([ord("P"), photo_id, i, total]) + pieces[i]):
            print("FAILED piece", i + 1)
        n += 1
        time.sleep(0.05)
    print(f"Sent in {time.time() - start:.0f} s")
