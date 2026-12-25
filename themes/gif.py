"""Your own GIF, with the time, use and temperatures under it or beside it."""
import logging
import os
import threading

from PIL import Image, ImageDraw

from trx import gifs
from trx.draw import H, W, mix, spread, text, width
from trx.places import GIFS
from trx.scene import is_wide, wants

SIDE = 160  # width of the part with the numbers when the screen lies on its side
WANT = {"smooth": 12, "balanced": 7, "large": 3}  # pictures a second we try to reach


class Theme:
    name = "Your GIF"
    options = ("gif",)
    parts = ("time", "date", "weather", "cpu_use", "cpu", "gpu_use", "gpu", "gpu_mem", "ram")
    extra = ("gpu_mem", "ram")  # off until people switch them on, they make the GIF smaller
    kept, lock = {}, threading.Lock()  # the last clips, so a switch does not make you wait

    def __init__(self, settings):
        self.line = any(wants(settings, k) for k in ("time", "date", "weather"))
        self.cells = [k for k in ("cpu", "gpu") if wants(settings, k) or wants(settings, k + "_use")] + [k for k in ("ram", "gpu_mem") if wants(settings, k)]
        rows = (len(self.cells) + 1) // 2
        self.strip = (60 if self.line else 0) + (62 * rows + 10 if rows else 8 if self.line else 0)  # height of the part with the numbers
        self.stats = self.line or bool(self.cells)
        self.clip, self.old, self.message = None, None, "Choose a GIF"
        self.at, self.next_at, self.playing = 0, None, None
        name = settings.get("gif")
        if name:
            self.message = "Getting your GIF ready"
            path = os.path.join(GIFS, os.path.basename(name))
            with self.lock:
                self.old = next((c for k, c in reversed(self.kept.items()) if k[0] == path), None)  # plays on while the new size is made
            if is_wide(settings):
                room = (H - SIDE if self.stats else H, W)
            else:
                room = (W, H - self.strip)
            self.loader = threading.Thread(target=self.load, args=(path, room, WANT.get(settings.get("gif_size"), 7)), daemon=True)
            self.loader.start()

    def load(self, path, room, want):
        try:
            key = path, os.path.getmtime(path), room, want
            clip = self.kept.get(key) or gifs.open_clip(path, room, want)
            with self.lock:
                self.kept.pop(key, None)
                while len(self.kept) > 1:
                    self.kept.pop(next(iter(self.kept)))
                self.kept[key] = self.clip = clip
        except Exception:  # a damaged file must not stop the screen
            logging.exception("could not open %s", path)
            self.old, self.message = None, "This GIF does not open"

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

    def frame(self, scene, clip):
        """One picture after the other, never skipping one, even when the screen is late."""
        waits = clip.waits
        if self.playing is not clip:  # the new size goes on where the old one was
            self.at, self.playing = round(self.at * len(waits) / len(self.playing.waits)) % len(waits) if self.playing else 0, clip
        if self.next_at is None:
            self.next_at = scene.t + waits[0]
        elif scene.t >= self.next_at - .012:
            self.at = (self.at + 1) % len(waits)
            self.next_at = max(self.next_at + waits[self.at], scene.t + waits[self.at] / 2)
        return Image.fromarray(clip.frames[self.at])

    def draw(self, scene):
        clip = self.clip or self.old
        back = clip.back if clip else (30, 33, 42)
        light = .299 * back[0] + .587 * back[1] + .114 * back[2] > 140
        ink = (24, 26, 34) if light else (250, 248, 242)
        soft = mix(back, ink, .68)
        im = Image.new("RGB", (H, W) if scene.wide else (W, H), back)
        d = ImageDraw.Draw(im)
        wide, tall = im.size
        if self.stats:
            wide, tall = (wide - SIDE, tall) if scene.wide else (wide, tall - self.strip)
        if clip:
            frame = self.frame(scene, clip)
            cut = max(0, frame.width - wide) // 2, max(0, frame.height - tall) // 2
            frame = frame.crop((*cut, cut[0] + min(wide, frame.width), cut[1] + min(tall, frame.height)))
            # on the 8 x 8 grid of the screen, or every picture costs a third more to send
            im.paste(frame, ((wide - frame.width) // 16 * 8, (tall - frame.height) // 16 * 8))
        else:
            text(d, (wide // 2, tall // 2), self.message, "medium", 19, soft, "ms")
        hot = (206, 52, 40) if light else (255, 132, 112)
        colours = ink, soft, hot
        day, weather = scene.now.strftime("%a ") + str(scene.now.day) + scene.now.strftime(" %b"), scene.weather if scene.shows("weather") else None
        out = scene.degrees(weather["temp"]) + "°" if weather else ""
        if self.stats and scene.wide:
            x, right = wide + 14, H - 20
            blocks = [("time", 34)] * scene.shows("time") + [("day", 13)] * bool(scene.shows("date") or out) + [(k, 43) for k in self.cells]
            for (k, h), y in zip(blocks, spread([h for _, h in blocks], 2, W - 2, 34)):
                if k == "time":
                    text(d, (x - 2, y + h), scene.clock(), "bold", 46, ink)
                elif k == "day":
                    if out and width(day + out, "medium", 17) > right - x - 8:
                        day = day[4:]  # a long one goes without its weekday
                    text(d, (x, y + h), day if scene.shows("date") else out, "medium", 17, soft)
                    if scene.shows("date"):
                        text(d, (right, y + h), out, "medium", 17, soft, "rs")
                else:
                    self.cell(d, scene, k, x, y + 13, colours)
        elif self.stats:
            top = H - self.strip
            if self.line:
                line = "   ".join(([day] if scene.shows("date") else []) + ([out] if out else []))
                if scene.shows("time"):
                    text(d, (18, top + 44), scene.clock(), "bold", 46, ink)
                    text(d, (300, top + 44), line, "medium", 17, soft, "rs")
                else:
                    text(d, (20, top + 38), line, "bold", 22, ink)
                top += 60
            for i, k in enumerate(self.cells):
                self.cell(d, scene, k, 20 + 156 * (i % 2), top + 20 + 62 * (i // 2), colours)
        return im

    @staticmethod
    def cell(d, scene, kind, left, y, colours):
        """A name with its numbers under it: use and temperature, or how full the memory is."""
        ink, soft, hot = colours
        text(d, (left, y), {"cpu": "Processor", "gpu": "Graphics", "ram": "Memory", "gpu_mem": "Video memory"}[kind], "medium", 17, soft)
        if kind in ("ram", "gpu_mem"):
            share = scene.ram if kind == "ram" else scene.gpu_mem
            return text(d, (left, y + 30), scene.percent(None if share is None else 100 * share), "bold", 27, ink)
        use, value = scene.percent(getattr(scene, kind + "_use")), getattr(scene, kind)
        heat, size, room = scene.degrees(value) + ("" if value is None else "°"), 27, 126 if scene.wide else 136
        if scene.shows(kind + "_use"):
            while scene.shows(kind) and width(use + heat, "bold", size) + 10 > room:  # 100% next to 100°
                size -= 1
            text(d, (left, y + 30), use, "bold", size, ink)
            left = max(left + 72, left + width(use, "bold", size) + 10)
        if scene.shows(kind):
            text(d, (left, y + 30), heat, "bold", size, hot if getattr(scene, kind + "_zone") == 2 else ink)

    draw_wide = draw
