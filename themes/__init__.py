"""Every .py file in this folder is a theme. See "Make your own theme" in the README."""
import importlib
import logging
import os

from PIL import Image

from trx.draw import H, W

ORDER = ["tubes", "dashboard", "flip", "campfire", "aquarium", "terminal", "gif", "mine"]


def colour_of(name, theme, settings):
    """The colour chosen for this theme, or its first one. None when the theme has no choice."""
    choices = getattr(theme, "colours", {})
    chosen = settings.get("colours", {}).get(name)
    return chosen if chosen in choices else next(iter(choices), None)


def make(name, theme, settings):
    return theme(dict(settings, colour=colour_of(name, theme, settings)))


def picture(theme, scene):
    """The page to show: 320 x 480, or 480 x 320 when the screen lies on its side."""
    if not scene.wide:
        return theme.draw(scene)
    if hasattr(theme, "draw_wide"):
        return theme.draw_wide(scene)
    page = theme.draw(scene)  # made for an upright screen only: the whole page, smaller, in the middle
    out, small = Image.new("RGB", (H, W), page.getpixel((2, H // 2))), page.resize((W * W // H, W), Image.LANCZOS)
    out.paste(small, ((H - small.width) // 2, 0))
    return out


def load_all():
    """{file name: Theme class}, ours first, then anything else found in the folder."""
    here = os.path.dirname(os.path.abspath(__file__))
    names = sorted(f[:-3] for f in os.listdir(here) if f.endswith(".py") and not f.startswith("_"))
    names.sort(key=lambda n: ORDER.index(n) if n in ORDER else len(ORDER))
    found = {}
    for name in names:
        try:
            found[name] = importlib.import_module("themes." + name).Theme
        except Exception:  # one broken theme must not stop the others
            logging.exception("theme %s could not be loaded", name)
    return found
