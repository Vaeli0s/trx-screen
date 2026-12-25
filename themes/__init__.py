"""Every .py file in this folder is a theme. See "Make your own theme" in the README."""
import importlib
import logging
import os

ORDER = ["tubes", "dashboard", "flip", "campfire", "aquarium", "terminal", "gif"]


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
