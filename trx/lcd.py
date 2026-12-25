"""Talks to the 3.5" TURZX / Turing USB screen (USB ID 1A86:5722).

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
from serial.tools import list_ports

W, H = 320, 480
CMD_RESET, CMD_BRIGHTNESS, CMD_ORIENTATION, CMD_PICTURE, CMD_SCREEN_ON = 101, 110, 121, 197, 109


class ScreenMissing(Exception):
    pass


class ScreenBusy(Exception):
    pass


class ScreenFrozen(Exception):
    """Windows sees the screen, but the screen does not answer. Only a restart of its USB power helps."""


def find_port():
    for p in list_ports.comports():
        if p.vid == 0x1A86 and p.pid == 0x5722:
            return p.device
    return None


def to_rgb565(img):
    a = np.asarray(img.convert("RGB"), dtype=np.uint16)
    return ((a[..., 0] >> 3) << 11 | (a[..., 1] >> 2) << 5 | a[..., 2] >> 3).astype("<u2")


def changed_boxes(old, new, tile=8):
    """Boxes around what changed, always made of whole 8 x 8 tiles.

    Never send smaller boxes: with many tiny ones (down to a single pixel) the screen
    crashed and restarted itself every few seconds.
    """
    diff = old != new
    rows, cols = diff.shape[0] // tile, diff.shape[1] // tile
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
    return boxes


class Screen:
    def __init__(self):
        self.port = None
        self.shown = None
        self.recent = deque(maxlen=60)  # what was sent last, to explain a frozen screen in the log
        self.opened_at = 0.0

    @property
    def is_open(self):
        return self.port is not None

    @staticmethod
    def _connect():
        name = find_port()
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
            for _ in range(0, W * H * 2 + 6000, 600):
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
        self._command(CMD_SCREEN_ON)
        # always upright, 320 wide, 480 high; show() turns the picture itself
        self.port.write(self._pack(0, 0, 0, 0, CMD_ORIENTATION)
                        + bytes((100, W >> 8, W & 255, H >> 8, H & 255)) + bytes(5))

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
        new = np.ascontiguousarray(np.rot90(to_rgb565(img), -(turn // 90)))
        if reveal or self.shown is None:
            boxes = [(x, y, x + 15, y + 15) for y in range(0, H, 16) for x in range(0, W, 16)]
            boxes.sort(key=lambda b: (b[0] + 8 - W / 2) ** 2 + (b[1] + 8 - H / 2) ** 2)
        else:
            boxes = changed_boxes(self.shown, new)
        sent = 0
        for x0, y0, x1, y1 in boxes:
            pixels = new[y0:y1 + 1, x0:x1 + 1].tobytes()
            self.recent.append((x0, y0, x1, y1))
            # the command goes out on its own, then its pixels: the maker's way, do not join them
            self.port.write(self._pack(x0, y0, x1, y1, CMD_PICTURE))
            for i in range(0, len(pixels), W * 8):
                self.port.write(pixels[i:i + W * 8])
            sent += len(pixels) + 6
        self.shown = new.copy()
        return sent
