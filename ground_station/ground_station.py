# CubeSat MK-1 ground station: live photo + sensors (runs on the laptop)
# Install once:  pip install pyserial pillow
import io
import time

PORT = "COM5"      # <-- change to your ESP32 port


class Photo:
    """Collects the numbered pieces of one photo."""

    def __init__(self):
        self.key = None
        self.pieces = {}
        self.total = 0
        self.finished = False

    def add(self, packet):
        """Returns True if this piece was new."""
        if len(packet) < 5 or packet[0] != ord("P"):
            return False
        photo_id, index, total = packet[1], packet[2], packet[3]
        if index >= total:
            return False
        if (photo_id, total) != self.key:
            self.key = (photo_id, total)
            self.pieces = {}
            self.total = total
            self.finished = False
        if index in self.pieces:
            return False
        self.pieces[index] = packet[4:]
        return True

    def complete(self):
        return self.total > 0 and len(self.pieces) == self.total

    def data(self):
        """All bytes up to the first missing piece."""
        out = b""
        for i in range(self.total):
            if i not in self.pieces:
                break
            out += self.pieces[i]
        return out


def decode_line(line):
    """'PKT -45 50AB...' -> (signal, bytes), or None."""
    parts = line.strip().split()
    if len(parts) != 3 or parts[0] != "PKT":
        return None
    try:
        return int(parts[1]), bytes.fromhex(parts[2])
    except ValueError:
        return None


GAS = ["Gas 1 (A0)", "Gas 2 (A1)", "Gas 3 (A4)", "Gas 4 (A5)", "Gas 5 (A6)", "Gas 6 (A7)"]
NAMES = ["Temperature", "Humidity", "Pressure", "Altitude", "Roll", "Pitch",
         "Latitude", "Longitude", "Satellites"] + GAS


def parse_sensors(text):
    """'S,temp,hum,hpa,alt,roll,pitch,lat,lon,sats,g1..g6' -> list of (name, value), or None."""
    v = text.split(",")
    if len(v) != 16 or v[0] != "S":
        return None

    def show(value, unit):
        return "--" if value == "-" else value + unit

    out = [("Temperature", show(v[1], " C")), ("Humidity", show(v[2], " %")),
           ("Pressure", show(v[3], " hPa")), ("Altitude", show(v[4], " m")),
           ("Roll", show(v[5], " deg")), ("Pitch", show(v[6], " deg")),
           ("Latitude", show(v[7], "")), ("Longitude", show(v[8], "")),
           ("Satellites", v[9])]
    for name, g in zip(GAS, v[10:16]):
        if g == "-":
            out.append((name, "not fitted"))
            continue
        if g == "W":
            out.append((name, "warming up"))
            continue
        text_g = g + " %"
        try:
            if float(g) > 20:
                text_g += "  GAS!"
        except ValueError:
            pass
        out.append((name, text_g))
    return out


def open_image(data):
    from PIL import Image, ImageFile
    ImageFile.LOAD_TRUNCATED_IMAGES = True      # show half-received photos
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
        return image.convert("RGB")
    except Exception:
        return None


def main():
    import tkinter as tk
    import serial
    from PIL import ImageTk

    try:
        port = serial.Serial(PORT, 115200, timeout=0)
    except serial.SerialException as error:
        print("Cannot open", PORT, "-", error)
        print("Close Arduino Serial Monitor and check PORT in this file.")
        return

    root = tk.Tk()
    root.title("CubeSat MK-1 Ground Station")
    root.configure(bg="black")
    picture = tk.Label(root, bg="black")
    picture.grid(row=0, column=0, padx=10, pady=10)
    blank = tk.PhotoImage(width=640, height=480)
    picture.configure(image=blank)
    status = tk.Label(root, text="Waiting for LoRa...", fg="white",
                      bg="black", font=("Arial", 16))
    status.grid(row=1, column=0, pady=(0, 10))
    side = tk.Frame(root, bg="black")
    side.grid(row=0, column=1, padx=(10, 30), pady=10)
    values = {}
    for row, name in enumerate(NAMES):
        tk.Label(side, text=name, fg="gray70", bg="black", anchor="w",
                 font=("Arial", 14)).grid(row=row, column=0, sticky="w", pady=3)
        values[name] = tk.Label(side, text="--", fg="white", bg="black",
                                width=16, anchor="e", font=("Arial", 14, "bold"))
        values[name].grid(row=row, column=1, sticky="e", pady=3)
    heard = tk.Label(root, text="No sensor data yet", fg="gray70", bg="black",
                     font=("Arial", 12))
    heard.grid(row=1, column=1)
    last_sensor = [0.0]

    photo = Photo()
    buffer = b""

    def update():
        nonlocal buffer
        try:
            buffer += port.read(port.in_waiting or 1)
        except serial.SerialException:
            status.configure(text="ESP32 unplugged. Close and run again.")
            return
        while b"\n" in buffer:
            raw, buffer = buffer.split(b"\n", 1)
            line = raw.decode("ascii", "ignore").strip()
            result = decode_line(line)
            if result is None:
                if line:
                    print(line)
                continue
            signal, packet = result
            if packet[:1] != b"P":
                text = packet.decode("utf-8", "replace")
                print(text, signal)
                for name, value in parse_sensors(text) or []:
                    values[name].configure(
                        text=value, fg="red" if "GAS!" in value else "white")
                    last_sensor[0] = time.time()
                continue
            if not photo.add(packet):
                continue
            text = f"{len(photo.pieces)} / {photo.total} pieces   Signal {signal}"
            image = open_image(photo.data())
            if image:
                shown = ImageTk.PhotoImage(image.resize((640, 480)))
                picture.configure(image=shown)
                picture.image = shown
            if photo.complete() and not photo.finished:
                photo.finished = True
                name = time.strftime("photo_%H%M%S.jpg")
                with open(name, "wb") as f:
                    f.write(photo.data())
                text = f"PHOTO COMPLETE   saved as {name}"
                print(text)
            status.configure(text=text)
        if last_sensor[0]:
            heard.configure(
                text=f"Sensors updated {time.time() - last_sensor[0]:.0f} s ago")
        root.after(30, update)

    update()
    root.mainloop()


if __name__ == "__main__":
    main()
