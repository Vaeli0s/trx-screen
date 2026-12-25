"""Talks to the 3.5" TURZX / Turing USB screen (USB ID 1A86:5722). The others are in screens.py.

Every command is six bytes: x, y, x2, y2 packed as four 10-bit numbers, then the
command number. A picture command is followed by its pixels in RGB565.
Only the parts of the page that changed are sent, which keeps updates quick. It takes
about 155 KB a second, however large or small the parts are.
"""
import logging
import time
from collections import deque

import numpy as np
import serial
from PIL import Image
from serial.tools import list_ports

W, H = 320, 480
CMD_RESET, CMD_BRIGHTNESS, CMD_ORIENTATION, CMD_PICTURE, CMD_SCREEN_ON = 101, 110, 121, 197, 109
COMMANDS = (40, 41, 69, 101, 102, 103, 108, 109, 110, 121, 122, 195, 197)  # every command the screen knows


class ScreenMissing(Exception):
    pass


class ScreenBusy(Exception):
    pass


class ScreenFrozen(Exception):
    """Windows sees the screen, but the screen does not answer. Only a restart of its USB power helps."""


def first(test):
    """The name of the first USB port that fits, or None."""
    return next((p.device for p in list_ports.comports() if test(p)), None)


def to_rgb565(img):
    a = np.asarray(img.convert("RGB"), dtype=np.uint16)
    return ((a[..., 0] >> 3) << 11 | (a[..., 1] >> 2) << 5 | a[..., 2] >> 3).astype("<u2")


def _safe_colours():
    """For all 65536 colours: itself, or the nearest one when one of its two bytes looks like a command.

    This screen now and then loses a byte. It then reads the pixels that follow as commands, and
    colours that spell "restart" or "a picture is coming" made it restart or freeze until it was
    unplugged. Found by the lcdd project: https://github.com/petrkutalek/lcdd (docs/QUIRKS.md).
    """
    n = np.arange(65536)
    bad = np.isin(n >> 8, COMMANDS) | np.isin(n & 255, COMMANDS)
    out, left = n.copy(), n[bad]
    steps = [(r, g, b) for r in range(-1, 2) for g in range(-2, 3) for b in range(-2, 3)]
    for r, g, b in sorted(steps, key=lambda s: 19 * s[0] ** 2 + 9 * s[1] ** 2 + 7 * s[2] ** 2):  # what the eye notices least
        red, green, blue = (left >> 11) + r, (left >> 5 & 63) + g, (left & 31) + b
        fits = (red >= 0) & (red < 32) & (green >= 0) & (green < 64) & (blue >= 0) & (blue < 32)
        new = np.where(fits, red << 11 | green << 5 | blue, 0) & 65535
        fits &= ~bad[new]
        out[left[fits]] = new[fits]
        left = left[~fits]
    return out.astype("<u2")


SAFE = _safe_colours()


def changed_boxes(old, new, tile=8):
    """Boxes around what changed, always made of whole 8 x 8 tiles.

    Never send smaller boxes: with many tiny ones (down to a single pixel) the screen
    crashed and restarted itself every few seconds.
    """
    diff = old != new
    if diff.ndim == 3:
        diff = diff.any(axis=2)
    h, w = diff.shape
    rows, cols = -(-h // tile), -(-w // tile)
    if h % tile or w % tile:
        diff = np.pad(diff, ((0, rows * tile - h), (0, cols * tile - w)))
    grid = diff.reshape(rows, tile, cols, tile).any(axis=(1, 3))
    boxes, above = [], {}
    for r in range(rows):
        used, here = np.flatnonzero(grid[r]), {}
        if len(used):
            for run in np.split(used, np.flatnonzero(np.diff(used) > 2) + 1):  # a gap of one tile is not worth a new box
                span = int(run[0]), int(run[-1])
                top = above.get(span, r)  # the same columns changed one row higher: one taller box
                here[span] = top
                if top < r:
                    boxes.remove((span[0] * tile, top * tile, (span[1] + 1) * tile - 1, r * tile - 1))
                boxes.append((span[0] * tile, top * tile, (span[1] + 1) * tile - 1, (r + 1) * tile - 1))
        above = here
    return [(x0, y0, min(x1, w - 1), min(y1, h - 1)) for x0, y0, x1, y1 in boxes]


def join(boxes, cost, pixel=2):
    """Put boxes together as long as sending the extra pixels is cheaper than sending one more box."""
    b = np.array(boxes, np.int64).reshape(-1, 4)
    if len(b) < 2:
        return boxes

    def area(b):
        return (b[..., 2] - b[..., 0] + 1) * (b[..., 3] - b[..., 1] + 1) * pixel

    def around(one, others):
        return np.concatenate([np.minimum(one[..., :2], others[..., :2]), np.maximum(one[..., 2:], others[..., 2:])], -1)

    size = area(b)
    gain = size[:, None] + size[None] + cost - area(around(b[:, None], b[None]))
    np.fill_diagonal(gain, -1)
    while True:
        i, j = divmod(int(gain.argmax()), len(b))
        if gain[i, j] <= 0:
            return [tuple(map(int, x)) for x in b[size > 0]]
        b[i], size[j], gain[j], gain[:, j] = around(b[i], b[j]), 0, -1, -1
        size[i] = area(b[i])
        row = np.where(size > 0, size + size[i] + cost - area(around(b[i], b)), -1)
        row[i] = -1
        gain[i], gain[:, i] = row, row


class Screen:
    name = 'TURZX / Turing 3.5"'
    size = W, H
    speed = 120 * 1024  # bytes a second we allow ourselves; it can take about 155
    ask = None  # a function that asks the screen for its size

    def __init__(self):
        self.port = None
        self.shown = None
        self.recent = deque(maxlen=60)  # what was sent last, to explain a frozen screen in the log
        self.opened_at = 0.0

    @property
    def is_open(self):
        return self.port is not None

    @staticmethod
    def find():
        return first(lambda p: (p.vid, p.pid) == (0x1A86, 0x5722) and p.serial_number != "2017-2-25")

    def _connect(self):
        name = self.find()
        if not name:
            raise ScreenMissing
        try:
            return serial.Serial(name, 115200, timeout=1, write_timeout=5, rtscts=True)
        except serial.SerialException as e:
            # Windows reports both cases as a PermissionError: 5 is "access is denied",
            # 31 is "a device attached to the system is not functioning", 121 is a timeout
            if "None, 31)" in str(e) or "None, 121)" in str(e):
                raise ScreenFrozen from e
            if "PermissionError" in str(e):
                raise ScreenBusy from e
            raise ScreenMissing from e

    def _restart(self):
        """Restart the screen, so half a picture left by another app cannot garble ours.

        A screen still waiting for pixels would swallow a normal command. Every byte sent
        here is the reset command, so it works however far out of step the screen is.
        """
        port = self._connect()
        try:
            for _ in range(0, self.size[0] * self.size[1] * 2 + 6000, 600):
                port.write(bytes([CMD_RESET]) * 600)
        except serial.SerialException:
            pass  # it went away to restart, which is what we want
        try:
            port.close()
        except (serial.SerialException, OSError):
            pass
        time.sleep(1)
        end = time.monotonic() + 10  # it is normally back after about 2 seconds
        while True:
            try:
                return self._connect()
            except (ScreenMissing, ScreenBusy, ScreenFrozen):
                if time.monotonic() > end:
                    raise
                time.sleep(0.25)

    def open(self):
        self.port = self._restart()
        time.sleep(0.5)
        self.shown, self.opened_at = None, time.monotonic()
        self.recent.clear()
        if self.ask:
            self.size = self.ask(self.port)
        w, h = self.size
        self._command(CMD_SCREEN_ON)
        # always upright; show() turns the picture itself
        self.port.write(self._pack(0, 0, 0, 0, CMD_ORIENTATION)
                        + bytes((100, w >> 8, w & 255, h >> 8, h & 255)) + bytes(5))

    def explain(self):
        return "after %.0f s, last boxes %s" % (time.monotonic() - self.opened_at, list(self.recent))

    def close(self):
        port, self.port, self.shown = self.port, None, None
        if port:
            try:
                end = time.monotonic() + 3  # let the last picture finish before letting go
                while port.out_waiting and time.monotonic() < end:
                    time.sleep(0.02)
                port.close()
            except (serial.SerialException, OSError):
                pass

    @staticmethod
    def _pack(x, y, ex, ey, cmd):
        n = x << 30 | y << 20 | ex << 10 | ey
        return n.to_bytes(5, "big") + bytes((cmd,))

    def _command(self, cmd, x=0):
        self.port.write(self._pack(x, 0, 0, 0, cmd))

    def brightness(self, percent):
        # the screen counts backwards: 0 is brightest, 255 is darkest
        self._command(CMD_BRIGHTNESS, round(255 * (1 - max(0, min(100, percent)) / 100)))

    def show(self, img, turn=0, reveal=False):
        """Send what changed since the last picture. Returns the number of bytes sent.

        turn is 0, 90, 180 or 270 degrees clockwise. A page for 90 or 270 is 480 wide and 320 high.

        A whole new page takes almost 2 seconds. With reveal, it opens from the middle
        outwards instead of being painted from top to bottom, at no extra cost.
        """
        new = np.ascontiguousarray(np.rot90(self.pixels(self.fit(img, turn)), -(turn // 90)))
        whole = reveal or self.shown is None
        sent = 0
        for box in self.first_boxes() if whole else self.boxes(self.shown, new):
            self.recent.append(box)
            sent += self.send(new, *box)
        self.shown = new.copy()
        return sent

    # --- what differs from one kind of screen to the next ----------------------------------

    box_cost = 256  # what one more box costs, counted in bytes; boxes are joined when that is cheaper

    def boxes(self, old, new):
        boxes = changed_boxes(old, new)
        if len(boxes) > 250:  # so many small changes: fewer and larger ones are quicker to find and to send
            boxes = changed_boxes(old, new, 32)
        return join(boxes, self.box_cost)

    def pixels(self, img):
        return SAFE[to_rgb565(img)]

    def first_boxes(self):
        w, h = self.size
        boxes = [(x, y, min(x + 15, w - 1), y + 15) for y in range(0, h, 16) for x in range(0, w, 16)]
        return sorted(boxes, key=lambda b: (b[0] + 8 - w / 2) ** 2 + (b[1] + 8 - h / 2) ** 2)

    def send(self, new, x0, y0, x1, y1):
        """Send one box of the picture. Returns the number of bytes."""
        pixels, line = new[y0:y1 + 1, x0:x1 + 1].tobytes(), self.size[0] * 8
        # the command goes out on its own, then its pixels: the maker's way, do not join them
        self.port.write(self._pack(x0, y0, x1, y1, CMD_PICTURE))
        for i in range(0, len(pixels), line):
            self.port.write(pixels[i:i + line])
        return len(pixels) + 6

    def fit(self, img, turn):
        """Themes draw 320 x 480. A larger screen gets the page enlarged, with its edges drawn out."""
        w, h = self.size if turn % 180 == 0 else self.size[::-1]
        if img.size == (w, h):
            return img
        k = min(w / img.width, h / img.height)
        page = np.asarray(img.convert("RGB").resize((round(img.width * k), round(img.height * k)), Image.LANCZOS))
        left, top = (w - page.shape[1]) // 2, (h - page.shape[0]) // 2
        return Image.fromarray(np.pad(page, ((top, h - page.shape[0] - top), (left, w - page.shape[1] - left), (0, 0)), "edge"))
