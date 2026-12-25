"""Draws the pictures in the README. No screen needed.

  python tools/pictures.py               all themes
  python tools/pictures.py my_theme      one theme, saved as my_theme.png, handy while you make it
  python tools/pictures.py my_theme 90   the same for a screen on its side
"""
import datetime as dt
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["TRX_FONTS"] = "bundled"

from PIL import Image  # noqa: E402

import themes  # noqa: E402
from trx.draw import round_mask  # noqa: E402
from trx.scene import Scene, heat_zone  # noqa: E402

SETTINGS = {"cool_colour": "sky", "hot_at": 85, "city": "Paris", "gif": "planet.gif", "gif_size": "balanced", "gif_stats": True, "turn": 0}
EVERY = 0.1  # seconds between pictures


def play(name, seconds=6.0, warm_up=120.0, turn=0):
    """Pictures of one theme with made-up readings, across a full minute so clocks turn over."""
    settings = dict(SETTINGS, turn=turn)
    theme, scene, out = themes.load_all()[name](settings), Scene(settings), []
    if hasattr(theme, "loader"):
        theme.loader.join()
    start = dt.datetime(2026, 1, 9, 10, 9, 58) - dt.timedelta(seconds=warm_up)
    # big steps first, so themes with a history have something to show, then the real pictures
    times = [i * 2.0 for i in range(round(warm_up / 2))] + [warm_up + i * EVERY for i in range(round(seconds / EVERY))]
    before = 0.0
    for t in times:
        scene.cpu, scene.gpu = 63 + 9 * math.sin(t * .6) * math.sin(t * .13), 48 + 4 * math.sin(t * .09)
        scene.cpu_use, scene.gpu_use = 45 + 30 * math.sin(t * .6), 20.0
        scene.ram_used, scene.ram_total, scene.weather = 14.0, 32.0, {"temp": 8, "icon": "rain"}
        scene.cpu_zone, scene.gpu_zone = heat_zone(scene.cpu, 85), heat_zone(scene.gpu, 85)
        scene.step(start + dt.timedelta(seconds=t), t - before, True)
        before = t
        im = themes.picture(theme, scene)
        if t >= warm_up:
            out.append(im)
    return out


def main():
    if len(sys.argv) > 1:
        play(sys.argv[1], .2, turn=int(sys.argv[2]) if len(sys.argv) > 2 else 0)[-1].save(sys.argv[1] + ".png")
        return
    film_strip("themes.gif", 0, 6, 150, 225)
    film_strip("themes-wide.gif", 90, 3, 314, 209)
    play("gif", .2)[-1].save(os.path.join(ROOT, "docs", "gif-theme.png"))


def film_strip(file, turn, columns, w, h, gap=14):
    names = [n for n in themes.ORDER if n in themes.load_all()]
    films = [play(n, turn=turn) for n in names[:6]]
    mask, pages = round_mask(w, h, 9), []
    for i in range(0, len(films[0])):
        page = Image.new("RGB", (columns * (w + gap) + gap, 6 // columns * (h + gap) + gap), (236, 239, 243))
        for k, film in enumerate(films):
            page.paste(film[i].resize((w, h), Image.LANCZOS), (gap + k % columns * (w + gap), gap + k // columns * (h + gap)), mask)
        pages.append(page)
    palette = pages[-1].quantize(255, Image.Quantize.MAXCOVERAGE)  # keeps small spots of colour, like the fish
    small = [p.quantize(palette=palette, dither=Image.Dither.NONE) for p in pages]
    small[0].save(os.path.join(ROOT, "docs", file), save_all=True, append_images=small[1:], duration=round(EVERY * 1000), loop=0, optimize=True)


if __name__ == "__main__":
    main()
