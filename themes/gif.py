"""Your own GIF, with the time, use and temperatures under it or beside it."""
import logging
import os
import threading

from PIL import Image, ImageDraw

from trx import gifs
from trx.draw import H, W, mix, text, width
from trx.places import GIFS
from trx.scene import is_wide

STRIP = 132  # height of the part with the numbers
SIDE = 160  # its width when the screen lies on its side
WANT = {"smooth": 12, "balanced": 7, "large": 3}  # pictures a second we try to reach


class Theme:
    name = "Your GIF"
    options = ("gif",)

    def __init__(self, settings):
        self.stats = settings.get("gif_stats", True)
        self.clip, self.message = None, "Choose a GIF"
        self.at, self.next_at = 0, None
        name = settings.get("gif")
        if name:
            self.message = "Getting your GIF ready"
            path = os.path.join(GIFS, os.path.basename(name))
            if is_wide(settings):
                room = (H - SIDE if self.stats else H, W)
            else:
                room = (W, H - STRIP if self.stats else H)
            self.loader = threading.Thread(target=self.load, args=(path, room, WANT.get(settings.get("gif_size"), 7)), daemon=True)
            self.loader.start()

    def load(self, path, room, want):
        try:
            self.clip = gifs.open_clip(path, room, want)
        except Exception:  # a damaged file must not stop the screen
            logging.exception("could not open %s", path)
            self.message = "This GIF does not open"

    @property
    def note(self):
        """One line for the control window."""
        if not self.clip:
            return self.message + "."
        if len(self.clip.frames) == 1:
            return "This picture does not move."
        return "Plays at about %d pictures a second, %d × %d." % (max(1, round(self.clip.fps)), *self.clip.size)

    def fps(self, scene):
        return max(1, 1 / max(.05, self.next_at - scene.t)) if self.next_at else 2

    def frame(self, scene):
        """One picture after the other, never skipping one, even when the screen is late."""
        waits = self.clip.waits
        if self.next_at is None:
            self.next_at = scene.t + waits[0]
        elif scene.t >= self.next_at - .012:
            self.at = (self.at + 1) % len(waits)
            self.next_at = max(self.next_at + waits[self.at], scene.t + waits[self.at] / 2)
        return Image.fromarray(self.clip.frames[self.at])

    def draw(self, scene):
        back = self.clip.back if self.clip else (30, 33, 42)
        light = .299 * back[0] + .587 * back[1] + .114 * back[2] > 140
        ink = (24, 26, 34) if light else (250, 248, 242)
        soft = mix(back, ink, .68)
        im = Image.new("RGB", (H, W) if scene.wide else (W, H), back)
        d = ImageDraw.Draw(im)
        wide, tall = im.size
        if self.stats:
            wide, tall = (wide - SIDE, tall) if scene.wide else (wide, tall - STRIP)
        if self.clip:
            frame = self.frame(scene)
            # on the 8 x 8 grid of the screen, or every picture costs a third more to send
            im.paste(frame, ((wide - frame.width) // 16 * 8, (tall - frame.height) // 16 * 8))
        else:
            text(d, (wide // 2, tall // 2), self.message, "medium", 19, soft, "ms")
        hot = (206, 52, 40) if light else (255, 132, 112)
        if self.stats and scene.wide:
            x, right = wide + 14, H - 20
            text(d, (x - 2, 76), scene.clock(), "bold", 46, ink)
            text(d, (x, 106), scene.now.strftime("%a ") + str(scene.now.day) + scene.now.strftime(" %b"), "medium", 17, soft)
            if scene.weather:
                text(d, (right, 106), scene.degrees(scene.weather["temp"]) + "°", "medium", 17, soft, "rs")
            for y, name, part in ((166, "Processor", "cpu"), (242, "Graphics", "gpu")):
                self.numbers(d, scene, part, name, x, x + 72, y, (ink, soft, hot))
        elif self.stats:
            top = H - STRIP
            text(d, (18, top + 44), scene.clock(), "bold", 46, ink)
            line = scene.now.strftime("%a ") + str(scene.now.day) + scene.now.strftime(" %b")
            if scene.weather:
                line += "   " + scene.degrees(scene.weather["temp"]) + "°"
            text(d, (300, top + 44), line, "medium", 17, soft, "rs")
            self.numbers(d, scene, "cpu", "Processor", 20, 92, top + 80, (ink, soft, hot))
            self.numbers(d, scene, "gpu", "Graphics", 176, 248, top + 80, (ink, soft, hot))
        return im

    @staticmethod
    def numbers(d, scene, part, name, left, second, y, colours):
        """Use and temperature next to each other, under the name."""
        ink, soft, hot = colours
        value = getattr(scene, part)
        text(d, (left, y), name, "medium", 17, soft)
        use = scene.percent(getattr(scene, part + "_use"))
        text(d, (left, y + 30), use, "bold", 27, ink)
        text(d, (max(second, left + width(use, "bold", 27) + 12), y + 30), scene.degrees(value) + ("" if value is None else "°"), "bold", 27, hot if getattr(scene, part + "_zone") == 2 else ink)

    draw_wide = draw
