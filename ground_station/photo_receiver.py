# CubeSat MK-1 photo receiver (runs on the laptop)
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
    root.title("CubeSat MK-1 Photo")
    root.configure(bg="black")
    picture = tk.Label(root, bg="black")
    picture.pack(padx=10, pady=10)
    blank = tk.PhotoImage(width=640, height=480)
    picture.configure(image=blank)
    status = tk.Label(root, text="Waiting for LoRa...", fg="white",
                      bg="black", font=("Arial", 16))
    status.pack(pady=(0, 10))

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
                print("Message:", packet.decode("utf-8", "replace"), signal)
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
        root.after(30, update)

    update()
    root.mainloop()


if __name__ == "__main__":
    main()
