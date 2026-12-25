"""The other small USB screens. They look alike, but each family has its own language.

Only the 3.5" TURZX in lcd.py was tested on a real screen by us. The ones here follow the open
source project turing-smart-screen-python, where they are known to work, and are tested with
pretend screens that read every byte. Themes draw 320 x 480; larger screens get that page enlarged.

To add a screen: make a class with find(), start(), brightness() and send(), and put it in MODELS.
"""
import time

import numpy as np
import serial
from serial.tools import list_ports

from . import lcd
from .lcd import H, W, Screen, ScreenMissing

TURZX_SERIAL = "USB35INCHIPSV2"


class Plain(Screen):
    """Shared by the screens below: one connection, no restart, few and large boxes."""
    order = ">u2"  # how the two bytes of a pixel are sorted
    box_cost = 6000  # what one more box costs, counted in bytes; boxes are joined when that is cheaper

    def open(self):
        self.port = self._connect()
        self.shown, self.opened_at = None, time.monotonic()
        self.recent.clear()
        self.port.reset_input_buffer()
        self.start()

    def first_boxes(self):
        return [(0, 0, self.size[0] - 1, self.size[1] - 1)]

    def boxes(self, old, new):
        return join(lcd.changed_boxes(old, new), self.box_cost)

    def start(self):
        """Say hello and set the screen upright."""


def join(boxes, cost, pixel=2):
    """Put boxes together as long as sending the extra pixels is cheaper than sending one more box."""
    boxes = list(boxes)
    if len(boxes) > 60:  # so many small changes: one large box is quicker to find and to send
        a = np.array(boxes)
        return [(int(a[:, 0].min()), int(a[:, 1].min()), int(a[:, 2].max()), int(a[:, 3].max()))]

    def area(b):
        return (b[2] - b[0] + 1) * (b[3] - b[1] + 1) * pixel

    while len(boxes) > 1:
        best = None
        for i, a in enumerate(boxes):
            for j in range(i + 1, len(boxes)):
                b = boxes[j]
                both = min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])
                gain = area(a) + area(b) + cost - area(both)
                if gain > 0 and (best is None or gain > best[0]):
                    best = gain, i, j, both
        if best is None:
            return boxes
        _, i, j, both = best
        boxes = [b for k, b in enumerate(boxes) if k not in (i, j)] + [both]
    return boxes


class Monitor5(Screen):
    """The same language as the 3.5" TURZX on a larger glass, sold with UsbMonitor or UsbPCMonitor."""
    name, size = '5" UsbMonitor type', (480, 800)


class Monitor7(Screen):
    name, size = '7" UsbMonitor type', (600, 1024)


class XuanFang(Plain):
    """XuanFang 3.5", also the "flagship" with lights at the back."""
    name = 'XuanFang 3.5"'
    dims = True  # some only know on and off

    @staticmethod
    def find():
        return lcd.first(lambda p: (p.vid, p.pid) == (0x1A86, 0x5722) and p.serial_number == "2017-2-25")

    def _say(self, cmd, *data):
        self.port.write(bytes((cmd, *data, *bytes(8 - len(data)), cmd)))

    def start(self):
        self._say(0xCA, *b"HELLO")
        answer = self.port.read(10)
        if len(answer) == 10 and answer[6] == 0x0A:
            self.dims = answer[7] >= 0x11
        self._say(0xCB, 0)

    def brightness(self, percent):
        self._say(0xCE, round(255 * percent / 100) if self.dims else 0)

    def send(self, new, x0, y0, x1, y1):
        pixels = new[y0:y1 + 1, x0:x1 + 1].astype(self.order).tobytes()
        self._say(0xCC, *(v for n in (x0, y0, x1, y1) for v in (n >> 8, n & 255)))
        for i in range(0, len(pixels), W * 8):
            self.port.write(pixels[i:i + W * 8])
        time.sleep(.05)  # it needs a moment after every picture, or the next one comes out broken
        return len(pixels) + 10


class Kipye(Plain):
    """Kipye Qiye Smart Display 3.5"."""
    name = 'Kipye Qiye 3.5"'

    @staticmethod
    def find():
        return lcd.first(lambda p: (p.vid, p.pid) == (0x454D, 0x4E41))

    def _say(self, data):
        self.port.write(data)
        self.port.reset_input_buffer()  # it answers everything, nothing there we need

    def start(self):
        self._say(b"CH\0\0")

    def brightness(self, percent):
        for _ in range(2):  # it sometimes misses the first one
            self._say(b"CC" + (round(percent) * 5).to_bytes(2, "big"))

    def send(self, new, x0, y0, x1, y1):
        pixels = new[y0:y1 + 1, x0:x1 + 1].astype(self.order).tobytes()
        self._say(b"CA" + b"".join(n.to_bytes(2, "big") for n in (x0, x1, y0, y1)))
        self._say(b"D\0\0\0")
        for i in range(0, len(pixels), 63):
            self.port.write(b"P" + pixels[i:i + 63])
        self._say(b"A\0\0\0")
        return len(pixels) + 18


class WeAct(Plain):
    """WeAct Studio Display FS 3.5"."""
    name, order = 'WeAct Studio FS 3.5"', "<u2"

    @staticmethod
    def find():
        # its 0.96" brother has the same USB ID and a serial number that starts with AD
        return lcd.first(lambda p: (p.vid, p.pid) == (0x1A86, 0xFE0C) and not (p.serial_number or "").startswith("AD"))

    def start(self):
        self.port.write(b"\xc2\n")
        self.port.read(19)  # its version
        self.port.write(b"\x02\0\n")

    def brightness(self, percent):
        self.port.write(bytes((3, round(255 * percent / 100), 1000 & 255, 1000 >> 8, 10)))

    def send(self, new, x0, y0, x1, y1):
        pixels = new[y0:y1 + 1, x0:x1 + 1].astype(self.order).tobytes()
        self.port.write(b"\x05" + b"".join(n.to_bytes(2, "little") for n in (x0, y0, x1, y1)) + b"\n")
        for i in range(0, len(pixels), W * 4):
            self.port.write(pixels[i:i + W * 4])
        return len(pixels) + 10


class Turzx5(Plain):
    """TURZX / Turing 5". Everything goes out in blocks of 250 bytes, and it answers after every picture."""
    name, size, speed = 'TURZX / Turing 5"', (480, 800), 600 * 1024
    ASLEEP = lambda p: p.serial_number == "USB7INCH" or (p.vid, p.pid) == (0x1A86, 0xCA21)  # noqa: E731
    # the second two are used by other devices too, so start() looks at the answer before anything is drawn
    AWAKE = lambda p: p.serial_number == "20080411" or (p.vid, p.pid) in ((0x0525, 0xA4A7), (0x1D6B, 0x0121), (0x1D6B, 0x0106))  # noqa: E731

    @staticmethod
    def find():
        return lcd.first(Turzx5.AWAKE) or lcd.first(Turzx5.ASLEEP)

    def open(self):
        asleep = lcd.first(Turzx5.ASLEEP)
        if asleep and not lcd.first(Turzx5.AWAKE):
            end = time.monotonic() + 15
            while not lcd.first(Turzx5.AWAKE):  # opening its port a few times switches it on
                if time.monotonic() > end:
                    raise ScreenMissing
                try:
                    serial.Serial(asleep, 115200, timeout=1, rtscts=True).close()
                except serial.SerialException:
                    pass
                time.sleep(1)
            time.sleep(1)
        super().open()

    def _say(self, message, answer=0, fill=b"\0"):
        self.port.write(message + fill * (-len(message) % 250))
        return self.port.read(answer) if answer else b""

    def start(self):
        self.count = 0
        for _ in range(3):
            answer = self._say(bytes.fromhex("01ef6900000001000000c5d3"), 23)
            at = answer.find(b"chs_")
            if at >= 0:
                break
            self.port.reset_input_buffer()
        else:
            self.close()
            raise ScreenMissing  # something else with the same USB ID
        try:
            version = int(answer[at:].split(b".")[2][:3].strip(b"\0 "))
        except (IndexError, ValueError):
            version = 87
        self.alpha = 88 < version <= 100  # newer ones want four bytes for every pixel
        self._say(bytes.fromhex("79ef6900000001"))
        self._say(bytes.fromhex("96ef6900000001"), 1024)
        self._say(bytes.fromhex("7def69000000050000002d") + bytes(4))

    def brightness(self, percent):
        self._say(bytes.fromhex("7bef6900000001000000") + bytes((round(255 * percent / 100),)))

    @staticmethod
    def _blocks(data):
        return b"\0".join(data[i:i + 249] for i in range(0, len(data), 249))

    def pixels(self, img):
        return np.asarray(img.convert("RGB"))

    def send(self, new, x0, y0, x1, y1):
        """The glass is mounted on its side: its first row is our right edge."""
        part = np.rot90(new[y0:y1 + 1, x0:x1 + 1])[..., ::-1]
        w, h = self.size
        rows, columns = part.shape[:2]
        if (columns, rows) == (h, w):
            page = np.dstack([part, np.full((rows, columns), 255, np.uint8)]).tobytes()
            self._say(bytes.fromhex("86ef6900000001"))
            self._say(b"\x2c", fill=b"\x2c")
            self._say(bytes.fromhex("c8ef69001770") + (w * w // 64).to_bytes(2, "big"))
            data = self._blocks(page)
            self._say(data, 1024)
        else:
            if self.alpha:
                part = np.dstack([part, np.full((rows, columns), 255, np.uint8)])
            lines = b"".join(((w - 1 - x1 + r) * h + y0).to_bytes(3, "big") + columns.to_bytes(2, "big") + part[r].tobytes() for r in range(rows))
            data = (self._blocks(lines) if len(lines) > 250 else lines) + b"\xef\x69"
            self._say(b"\xcc\xef\x69\0" + (len(lines) + 2).to_bytes(3, "big") + bytes(3) + self.count.to_bytes(4, "big"))
            self._say(data)
            self.count += 1
        self._say(bytes.fromhex("cfef6900000001"), 1024)
        return len(data)


class Turzx35(Screen):
    """The one this app was made on. Its look-alikes tell their size when asked."""


MODELS = {"turzx35": Turzx35, "monitor5": Monitor5, "monitor7": Monitor7, "turzx5": Turzx5,
          "xuanfang": XuanFang, "kipye": Kipye, "weact": WeAct}


def ask_size(port):
    """UsbMonitor screens answer with their size: 1 is 3.5", 2 is 5", 3 is 7". TURZX ones stay silent."""
    port.reset_input_buffer()
    port.write(b"\x45" * 6)
    answer = port.read(6)
    port.reset_input_buffer()
    return {b"\x02" * 6: Monitor5.size, b"\x03" * 6: Monitor7.size}.get(answer, (W, H))


def make(choice="auto"):
    """The right class for the screen that is plugged in, or for the one chosen by hand."""
    if choice in MODELS:
        return MODELS[choice]()
    for model in (XuanFang, Kipye, WeAct, Turzx35, Turzx5):  # Turzx5 last: other devices share its USB ID
        if model.find():
            screen = model()
            if model is Turzx35 and lcd.first(lambda p: (p.vid, p.pid) == (0x1A86, 0x5722)
                                              and p.serial_number != TURZX_SERIAL):
                screen.ask = ask_size
            return screen
    return Turzx35()


def plugged_in(choice="auto"):
    return any(m.find() for m in ([MODELS[choice]] if choice in MODELS else MODELS.values()))
