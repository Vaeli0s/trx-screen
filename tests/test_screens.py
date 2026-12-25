"""Pretend screens: each one reads the bytes the way the real one does, and must end up with our picture."""
import os
import sys
import unittest
from types import SimpleNamespace

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from trx import lcd, screens  # noqa: E402


class Pretend:
    """A USB port with a screen behind it. read_one() takes one command off the front of self.data."""
    size, order = (320, 480), "<u2"

    def __init__(self):
        self.data, self.answers, self.light, self.boxes = bytearray(), bytearray(), None, 0
        self.page = np.zeros((self.size[1], self.size[0]), np.uint16)

    def write(self, b):
        self.data += b
        while self.read_one():
            pass

    def read(self, n):
        out, self.answers = bytes(self.answers[:n]), self.answers[n:]
        return out

    def reset_input_buffer(self):
        self.answers.clear()

    def take(self, n):
        if len(self.data) < n:
            return None
        out = bytes(self.data[:n])
        del self.data[:n]
        return out

    def paint(self, x0, y0, x1, y1, pixels):
        self.page[y0:y1 + 1, x0:x1 + 1] = np.frombuffer(pixels, self.order).reshape(y1 - y0 + 1, x1 - x0 + 1)
        self.boxes += 1

    def expected(self, screen, im, turn):
        return np.rot90(screen.pixels(screen.fit(im, turn)), -(turn // 90))


class PretendTurzx(Pretend):
    """Six byte commands. A few models answer six 69s with their size."""
    code = None

    def read_one(self):
        if len(self.data) < 6:
            return False
        if self.data[:6] == b"\x45" * 6:
            self.take(6)
            if self.code:
                self.answers += bytes([self.code]) * 6
            return True
        n, cmd = int.from_bytes(self.data[:5], "big"), self.data[5]
        x0, y0, x1, y1 = n >> 30, n >> 20 & 1023, n >> 10 & 1023, n & 1023
        size = {197: 6 + (x1 - x0 + 1) * (y1 - y0 + 1) * 2, 121: 16}.get(cmd, 6)
        whole = self.take(size)
        if whole is None:
            return False
        assert cmd in (109, 110, 121, 197), cmd
        if cmd == 197:
            assert x1 < self.size[0] and y1 < self.size[1]
            assert len(whole[6:]) % 64 == 0, "only whole USB packets"
            assert not set(whole[6:]) & set(lcd.COMMANDS), "a colour that looks like a command"
            self.paint(x0, y0, x1, y1, whole[6:])
        elif cmd == 110:
            self.light = 255 - x0
        elif cmd == 121:
            assert whole[6:11] == bytes((100, self.size[0] >> 8, self.size[0] & 255, self.size[1] >> 8, self.size[1] & 255))
        return True


class Pretend5(PretendTurzx):
    size, code = (480, 800), 2


class Pretend7(PretendTurzx):
    size, code = (600, 1024), 3


class PretendXuanFang(Pretend):
    order, version = ">u2", 0x11

    def read_one(self):
        if len(self.data) < 10:
            return False
        cmd, values = self.data[0], bytes(self.data[1:9])
        assert self.data[9] == cmd, "out of step"
        x0, y0, x1, y1 = (int.from_bytes(values[i:i + 2], "big") for i in (0, 2, 4, 6))
        whole = self.take(10 + ((x1 - x0 + 1) * (y1 - y0 + 1) * 2 if cmd == 0xCC else 0))
        if whole is None:
            return False
        if cmd == 0xCA:
            assert values[:5] == b"HELLO"
            self.answers += b"\xcaHELLO\x0a" + bytes((self.version, 0, 0xCA))
        elif cmd == 0xCC:
            self.paint(x0, y0, x1, y1, whole[10:])
        elif cmd == 0xCE:
            self.light = values[0]
        else:
            assert (cmd, values[0]) == (0xCB, 0)
        return True


class PretendKipye(Pretend):
    order, area, got = ">u2", None, None

    def read_one(self):
        if not self.data:
            return False
        if self.data[:1] == b"P":
            x0, y0, x1, y1 = self.area
            left = (x1 - x0 + 1) * (y1 - y0 + 1) * 2 - len(self.got)
            part = self.take(1 + min(63, left))
            if part is None:
                return False
            self.got += part[1:]
            return True
        long = {b"CA": 10, b"CC": 4, b"CH": 4, b"D\0": 4, b"A\0": 4}[bytes(self.data[:2])] if len(self.data) > 1 else 99
        whole = self.take(long)
        if whole is None:
            return False
        numbers = [int.from_bytes(whole[i:i + 2], "big") for i in range(2, len(whole), 2)]
        if whole[:2] == b"CA":
            self.area = numbers[0], numbers[2], numbers[1], numbers[3]
        elif whole[:2] == b"CC":
            self.light = numbers[0] * 255 // 500
        elif whole[:1] == b"D":
            self.got = b""
        elif whole[:1] == b"A":
            self.paint(*self.area, self.got)
        return True


class PretendWeAct(Pretend):
    def read_one(self):
        if not self.data:
            return False
        long = {0xC2: 2, 0x02: 3, 0x03: 5, 0x05: 10}[self.data[0]]
        if len(self.data) < long:
            return False
        head = bytes(self.data[:long])
        assert head[-1] == 0x0A
        if head[0] != 5:
            self.take(long)
            if head[0] == 0xC2:
                self.answers += bytes(19)
            elif head[0] == 3:
                self.light = head[1]
            return True
        x0, y0, x1, y1 = (int.from_bytes(head[i:i + 2], "little") for i in (1, 3, 5, 7))
        whole = self.take(long + (x1 - x0 + 1) * (y1 - y0 + 1) * 2)
        if whole is None:
            return False
        self.paint(x0, y0, x1, y1, whole[long:])
        return True


class PretendTurzx5(Pretend):
    """Lies on its side inside: 800 pixels in a row, 480 rows. Everything comes in blocks of 250 bytes."""
    size, version, alpha = (480, 800), b"87", 3

    def __init__(self):
        super().__init__()
        self.rows, self.update, self.full = np.zeros((480, 800, 3), np.uint8), None, False

    @staticmethod
    def unblock(data):
        return b"".join(data[i:i + 249] for i in range(0, len(data), 250))

    def read_one(self):
        if self.full:
            long = 480 * 800 * 4
            whole = self.take(-(-(long + (long - 1) // 249) // 250) * 250)
            if whole is None:
                return False
            self.rows = np.frombuffer(self.unblock(whole)[:long], np.uint8).reshape(480, 800, 4)[..., :3].copy()
            self.full, self.boxes = False, self.boxes + 1
            self.answers += bytes(1024)
            return True
        if self.update:
            long = self.update - 2
            sent = (long + (long - 1) // 249 if long > 250 else long) + 2
            whole = self.take(-(-sent // 250) * 250)
            if whole is None:
                return False
            assert whole[sent - 2:sent] == b"\xef\x69"
            data, i = (self.unblock(whole[:sent - 2]) if long > 250 else whole[:sent - 2]), 0
            assert len(data) == long
            while i < long:
                at, wide = int.from_bytes(data[i:i + 3], "big"), int.from_bytes(data[i + 3:i + 5], "big")
                line = np.frombuffer(data[i + 5:i + 5 + wide * self.alpha], np.uint8).reshape(wide, self.alpha)
                self.rows[at // 800, at % 800:at % 800 + wide] = line[:, :3]
                i += 5 + wide * self.alpha
            self.update, self.boxes = None, self.boxes + 1
            return True
        whole = self.take(250)
        if whole is None:
            return False
        if whole[0] == 0x2C:
            assert whole == b"\x2c" * 250
            return True
        assert whole[1:3] == b"\xef\x69", whole[:12]
        if whole[0] == 0x01:
            self.answers += b"chs_5inch.dev1_rom1." + self.version + bytes(1)
        elif whole[0] in (0x96, 0xCF):
            self.answers += bytes(1024)
        elif whole[0] == 0x7B:
            self.light = whole[10]
        elif whole[0] == 0xC8:
            assert whole[4:8] == bytes((0x17, 0x70, 0x0E, 0x10))
            self.full = True
        elif whole[0] == 0xCC:
            self.update = int.from_bytes(whole[4:7], "big")
        else:
            assert whole[0] in (0x79, 0x7D, 0x86), whole[0]
        return True

    @property
    def page(self):
        return np.rot90(self.rows, -1)[..., ::-1]

    @page.setter
    def page(self, value):
        pass

    def expected(self, screen, im, turn):
        return np.rot90(np.asarray(screen.fit(im, turn).convert("RGB")), -(turn // 90))


class PretendTurzx5New(PretendTurzx5):
    version, alpha = b"89", 4


KINDS = [("turzx35", PretendTurzx), ("monitor5", Pretend5), ("monitor7", Pretend7), ("turzx5", PretendTurzx5), ("turzx5", PretendTurzx5New),
         ("xuanfang", PretendXuanFang), ("kipye", PretendKipye), ("weact", PretendWeAct)]


def open_on(screen, port):
    screen._restart = screen._connect = lambda: port
    screen.open()
    return screen


class AllScreens(unittest.TestCase):
    def setUp(self):
        self.sleep, lcd.time.sleep = lcd.time.sleep, lambda s: None

    def tearDown(self):
        lcd.time.sleep = self.sleep

    def test_every_screen_ends_up_with_the_picture(self):
        for name, pretend in KINDS:
            with self.subTest(screen=pretend.__name__):
                port = pretend()
                screen = open_on(screens.MODELS[name](), port)
                r = np.random.default_rng(3)
                for turn in (0, 90, 180, 270):
                    small = Image.fromarray(r.integers(0, 255, (8, 6, 3), dtype=np.uint8))
                    im = small.resize((480, 320) if turn % 180 else (320, 480), Image.BICUBIC)
                    screen.show(im, turn, reveal=turn == 90)
                    self.assertTrue((port.page == port.expected(screen, im, turn)).all())
                    for x, y in ((10, 10), (200, 30), (300, 300)):  # small changes after it
                        im.paste((255, 80, 0), (x, y, x + 9, y + 3))
                    before = port.boxes
                    self.assertLess(screen.show(im, turn), im.width * im.height)
                    self.assertGreater(port.boxes, before)
                    self.assertTrue((port.page == port.expected(screen, im, turn)).all())
                    self.assertFalse(port.data)  # nothing half sent
                    before = port.boxes
                    screen.show(im, turn)
                    self.assertEqual(port.boxes, before)  # no change, nothing sent
                lights = []
                for percent in (0, 50, 100):
                    screen.brightness(percent)
                    lights.append(port.light)
                self.assertTrue(lights[0] < 10 and 110 < lights[1] < 145 and lights[2] >= 250, lights)

    def test_colours_never_look_like_a_command(self):
        self.assertFalse(np.isin(lcd.SAFE.view(np.uint8), lcd.COMMANDS).any())
        n, safe = np.arange(65536), lcd.SAFE.astype(int)
        self.assertLess((n != safe).mean(), .1)
        off = [np.abs((n >> a & b) - (safe >> a & b)).max() for a, b in ((11, 31), (5, 63), (0, 31))]
        self.assertTrue(off[0] <= 1 and off[1] <= 2 and off[2] <= 2, off)  # one step of red, two of green or blue
        self.assertEqual((safe[0], safe[65535]), (0, 65535))

    def test_old_xuanfang_stays_bright(self):
        port = PretendXuanFang()
        port.version = 0x01
        screen = open_on(screens.XuanFang(), port)
        screen.brightness(30)
        self.assertEqual(port.light, 0)  # this one counts 0 as on

    def test_the_right_screen_is_found(self):
        def usb(vid, pid, serial_number):
            return SimpleNamespace(vid=vid, pid=pid, serial_number=serial_number, device="COM9")
        real = lcd.list_ports.comports
        try:
            for port, model, asks in ((usb(0x1A86, 0x5722, "USB35INCHIPSV2"), screens.Turzx35, False), (usb(0x1A86, 0x5722, "2017-2-25"), screens.XuanFang, False),
                                      (usb(0x1A86, 0x5722, None), screens.Turzx35, True), (usb(0x454D, 0x4E41, "x"), screens.Kipye, False),
                                      (usb(0x1A86, 0xFE0C, "AB1"), screens.WeAct, False), (usb(0x1A86, 0xFE0C, "AD1"), None, False),
                                      (usb(0x1A86, 0xCA21, "USB7INCH"), screens.Turzx5, False), (usb(0x0525, 0xA4A7, "20080411"), screens.Turzx5, False),
                                      (usb(0x046D, 0xC52B, "mouse"), None, False), (usb(None, None, None), None, False)):
                lcd.list_ports.comports = lambda: [usb(None, None, None), port]
                with self.subTest(port=port):
                    self.assertEqual(screens.plugged_in(), model is not None)
                    screen = screens.make()
                    self.assertIs(type(screen), model or screens.Turzx35)
                    self.assertEqual(bool(screen.ask), asks)
        finally:
            lcd.list_ports.comports = real

    def test_a_look_alike_tells_its_size(self):
        for pretend, size in ((PretendTurzx, (320, 480)), (Pretend5, (480, 800)), (Pretend7, (600, 1024))):
            screen = screens.Turzx35()
            screen.ask = screens.ask_size
            self.assertEqual(open_on(screen, pretend()).size, size)

    def test_something_else_with_the_same_usb_id_is_left_alone(self):
        class Silent(PretendTurzx5):
            def write(self, b):
                self.sent = getattr(self, "sent", 0) + len(b)

            def close(self):
                pass
            out_waiting = 0
        port = Silent()
        with self.assertRaises(lcd.ScreenMissing):
            open_on(screens.Turzx5(), port)
        self.assertEqual(port.sent, 750)  # three hellos, nothing else

    def test_joined_boxes_still_cover_everything(self):
        r = np.random.default_rng(4)
        for changes in (1, 8, 40, 400):
            old = np.zeros((480, 320), np.uint16)
            new = old.copy()
            for _ in range(changes):
                new[r.integers(480), r.integers(320)] = 1
            for x0, y0, x1, y1 in lcd.join(lcd.changed_boxes(old, new), 6000):
                old[y0:y1 + 1, x0:x1 + 1] = new[y0:y1 + 1, x0:x1 + 1]
            self.assertTrue((old == new).all())

    def test_boxes_are_whole_tiles_on_every_size(self):
        r = np.random.default_rng(5)
        for model in (screens.Turzx35, screens.Monitor5, screens.Monitor7):
            screen = model()
            w, h = screen.size
            for changes in (1, 40, 3000):
                old = np.zeros((h, w), np.uint16)
                new = old.copy()
                new[r.integers(h, size=changes), r.integers(w, size=changes)] = 1
                boxes = screen.boxes(old, new)
                self.assertLess(len(boxes), 700)
                for x0, y0, x1, y1 in boxes:
                    self.assertEqual((x0 % 8, y0 % 8, (x1 + 1) % 8, (y1 + 1) % 8), (0, 0, 0, 0))
                    old[y0:y1 + 1, x0:x1 + 1] = new[y0:y1 + 1, x0:x1 + 1]
                self.assertTrue((old == new).all())


if __name__ == "__main__":
    unittest.main()
