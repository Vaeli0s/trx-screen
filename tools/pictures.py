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
from trx import pages  # noqa: E402
from trx.draw import round_mask  # noqa: E402
from trx.scene import Scene, heat_zone  # noqa: E402

SETTINGS = {"colours": {}, "unit": "c", "clock": "24", "hot_at": 85, "city": "Paris", "gif": "planet.gif", "gif_size": "balanced",
            "gif_stats": True, "turn": 0, "pages": pages.start()}
EVERY = 0.1  # seconds between pictures


def play(name, seconds=6.0, warm_up=120.0, turn=0, colour=None):
    """Pictures of one theme with made-up readings, across a full minute so clocks turn over."""
    settings = dict(SETTINGS, turn=turn, colours={name: colour} if colour else {})
    theme, scene, out = themes.make(name, themes.load_all()[name], settings), Scene(settings), []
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
        scene.example(t)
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
    film_strip("themes.gif", 0, 4, 200, 300)
    film_strip("themes-wide.gif", 90, 4, 240, 160)
    colours()
    play("gif", .2)[-1].save(os.path.join(ROOT, "docs", "gif-theme.png"))


def colours(w=132, h=198, gap=14):
    """Some of the colours the themes come in."""
    chosen = (("tubes", 1), ("stats", 1), ("dashboard", 1), ("flip", 1), ("campfire", 1), ("aquarium", 2), ("terminal", 1))
    sheet, mask, all_themes = Image.new("RGB", (len(chosen) * (w + gap) + gap, h + 2 * gap), (236, 239, 243)), round_mask(w, h, 9), themes.load_all()
    for k, (name, n) in enumerate(chosen):
        page = play(name, 1.5, turn=0, colour=list(all_themes[name].colours)[n])[-1]
        sheet.paste(page.resize((w, h), Image.LANCZOS), (gap + k * (w + gap), gap), mask)
    sheet.save(os.path.join(ROOT, "docs", "colours.png"), optimize=True)


def film_strip(file, turn, columns, w, h, gap=14):
    names = [n for n in themes.ORDER if n in themes.load_all()]
    films = [play(n, turn=turn) for n in names[:8]]
    mask, pages = round_mask(w, h, 9), []
    for i in range(0, len(films[0])):
        page = Image.new("RGB", (columns * (w + gap) + gap, -(-len(films) // columns) * (h + gap) + gap), (236, 239, 243))
        for k, film in enumerate(films):
            page.paste(film[i].resize((w, h), Image.LANCZOS), (gap + k % columns * (w + gap), gap + k // columns * (h + gap)), mask)
        pages.append(page)
    # the colours used most stay exact, the rest of the palette keeps small spots of colour, like the fish
    most = [c for _, c in sorted(pages[-1].getcolors(1 << 24), reverse=True)[:150]]
    spots = pages[-1].quantize(105, Image.Quantize.MAXCOVERAGE).getpalette()[:315]
    palette = Image.new("P", (1, 1))
    palette.putpalette([v for c in most for v in c] + spots)
    small = [p.quantize(palette=palette, dither=Image.Dither.NONE) for p in pages]
    small[0].save(os.path.join(ROOT, "docs", file), save_all=True, append_images=small[1:], duration=round(EVERY * 1000), loop=0, optimize=True)


if __name__ == "__main__":
    main()
