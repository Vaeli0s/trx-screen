"""Your own GIF, with the time and temperatures under it or beside it."""
import logging
import os
import threading

from PIL import Image, ImageDraw

from trx import gifs
from trx.draw import H, ROOT, W, mix, number, text
from trx.scene import is_wide

STRIP = 132  # height of the part with the numbers
SIDE = 160  # its width when the screen lies on its side
WANT = {"smooth": 10, "balanced": 4, "large": 0}  # pictures a second we try to reach


class Theme:
    name = "Your GIF"
    options = ("gif",)

    def __init__(self, settings):
        self.stats = settings.get("gif_stats", True)
        self.clip, self.message = None, "Choose a GIF"
        name = settings.get("gif")
        if name:
            self.message = "Getting your GIF ready"
            path = os.path.join(ROOT, "gifs", os.path.basename(name))
            if is_wide(settings):
                room = (H - SIDE if self.stats else H, W)
            else:
                room = (W, H - STRIP if self.stats else H)
            self.loader = threading.Thread(target=self.load, args=(path, room, WANT.get(settings.get("gif_size"), 4)), daemon=True)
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
        return self.clip.fps if self.clip and len(self.clip.frames) > 1 else 2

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
            frame = Image.fromarray(self.clip.at(scene.t))
            im.paste(frame, ((wide - frame.width) // 2, (tall - frame.height) // 2))
        else:
            text(d, (wide // 2, tall // 2), self.message, "medium", 19, soft, "ms")
        hot = (206, 52, 40) if light else (255, 132, 112)
        if self.stats and scene.wide:
            x, right = wide + 14, H - 20
            text(d, (x - 2, 100), scene.now.strftime("%H:%M"), "bold", 46, ink)
            text(d, (x, 130), scene.now.strftime("%a ") + str(scene.now.day) + scene.now.strftime(" %b"), "medium", 17, soft)
            if scene.weather:
                text(d, (right, 130), "%d°" % round(scene.weather["temp"]), "medium", 17, soft, "rs")
            for y, name, part in ((198, "CPU", "cpu"), (238, "GPU", "gpu")):
                text(d, (x, y), name, "medium", 17, soft)
                value = getattr(scene, part)
                text(d, (right, y), number(value) + ("" if value is None else "°"), "bold", 30, hot if getattr(scene, part + "_zone") == 2 else ink, "rs")
        elif self.stats:
            top = H - STRIP
            text(d, (20, top + 62), scene.now.strftime("%H:%M"), "bold", 54, ink)
            line = scene.now.strftime("%a ") + str(scene.now.day) + scene.now.strftime(" %b")
            if scene.weather:
                line += "   %d°" % round(scene.weather["temp"])
            text(d, (22, top + 94), line, "medium", 17, soft)
            for y, name, part in ((44, "CPU", "cpu"), (80, "GPU", "gpu")):
                text(d, (228, top + y), name, "medium", 17, soft, "rs")
                value = getattr(scene, part)
                text(d, (300, top + y), number(value) + ("" if value is None else "°"), "bold", 30, hot if getattr(scene, part + "_zone") == 2 else ink, "rs")
        return im

    draw_wide = draw
