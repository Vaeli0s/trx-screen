# TRX Screen

Animated themes, live temperatures and your own GIFs on the small 3.5" USB screens sold as **TURZX** or **Turing Smart Screen**. Free, open source, and it replaces the program that came with the screen. Made by [Spectra](https://spectraprod.com).

![Six themes: water tubes, car dashboard, flip clock, campfire, aquarium and terminal](docs/themes.gif)

- **Six animated themes.** The campfire grows as your processor heats up, and it rains there when it rains outside. The fish swim faster when your PC works harder. The flip clock really flips.
- **Your own GIF.** Drop it on the window. GIF, moving WebP and moving PNG files work.
- **Upright or on its side.** Click *Rotate* until it is right for your desk. Every theme has its own wide layout.
- **A tray icon.** Right-click it to switch themes or rotate. Click it for the control window.
- **A simple control window.** Pick a theme, brightness, the temperature that turns numbers red, and your city for the weather.
- **Light.** It uses under 1% of the processor and about 75 MB of memory on the PC it was made on.
- **Themes are small Python files.** [Make your own](#make-your-own-theme).

![The same six themes on a screen that lies on its side](docs/themes-wide.gif)

## Does it work with my screen?

| Screen | USB ID | Status |
|---|---|---|
| 3.5" TURZX / Turing, 320 × 480 | `1A86:5722` | Works, tested on a real one |
| Any other model | | Not supported yet |

This is the first version, and it has only been tested on one screen. If it misbehaves on yours, [please tell us](../../issues/new/choose).

**To find your USB ID:** open Device Manager, look under *Ports (COM & LPT)*, open your screen, then *Details* > *Hardware Ids*.

If yours is a different model, try [turing-smart-screen-python](https://github.com/mathoudebine/turing-smart-screen-python), which supports many more of them. You can also [tell us about it](../../issues/new/choose), whether it works or not.

## Install

You need Windows 10 or 11 and [Python 3.10 or newer](https://www.python.org/downloads/).

1. Download this project (green **Code** button > **Download ZIP**) and unzip it where you want to keep it.
2. Close the program that came with the screen. Only one program can use the screen at a time.
3. Open `install.bat`. It makes a desktop shortcut and asks if the app should start with Windows.

**Processor temperature** needs [MSI Afterburner](https://www.msi.com/Landing/afterburner/graphics-cards) to be running. It is free and works with any brand of graphics card. Without it you still get the time, the weather, processor use, memory, and the temperature of NVIDIA cards.

**To remove it:** run `.venv\Scripts\python tools\setup.py --remove`, then delete the folder.

## About GIFs

![The GIF theme with its sample planet](docs/gif-theme.png)

These screens are slow. This one takes about 155 KB a second, and one full picture is 300 KB, so a full-screen video is not possible. The app only sends the parts that change, then picks a size your GIF can play at.

- Pixel art and GIFs with a still background look best.
- Film clips, where everything moves, end up small or slow.
- The window tells you the size and speed of your GIF. Choose *Smoother* or *Larger* there.

## Make your own theme

Add a file to the `themes` folder, for example `themes/hello.py`, and start the app again. It shows up in the window by itself.

```python
from PIL import Image, ImageDraw

from trx.draw import H, W, number, text


class Theme:
    name = "Hello"

    def __init__(self, settings):
        self.x = 0

    def fps(self, scene):
        return 10  # pictures a second

    def draw(self, scene):
        im = Image.new("RGB", (W, H), (24, 40, 72))
        d = ImageDraw.Draw(im)
        text(d, (20, 80), scene.now.strftime("%H:%M"), "bold", 58, (255, 244, 220))
        text(d, (20, 130), "Processor " + number(scene.cpu) + "°", "medium", 24, (255, 244, 220))
        self.x = (self.x + 60 * scene.dt) % W
        d.ellipse((self.x, 240, self.x + 40, 280), fill=(255, 150, 80))
        return im
```

- For a screen on its side, add `draw_wide(self, scene)` that returns a 480 × 320 picture. Without it, your upright page is shown smaller in the middle.
- [`trx/scene.py`](trx/scene.py) lists everything a theme can show.
- `python tools/pictures.py hello` draws it to `hello.png`, no screen needed. The window also shows it live without a screen.
- Keep moving things small. A 100 × 100 area can change about 6 times a second.
- If a theme has a mistake, the app shows the first theme instead and writes the reason in `log.txt`.

New themes are welcome as pull requests. Please draw everything yourself or use material you are allowed to share.

## If something goes wrong

| You see | Do this |
|---|---|
| "Another app is using the screen" | Close the program that came with it. It may start with Windows. |
| Stripes or a half picture | Click *Restart the screen* in the window. |
| "The screen stopped answering" | Unplug its USB cable, wait 5 seconds, plug it back in. If it keeps happening, turn off *Animations* and please send us `log.txt`. |

## How it works

`app.py` runs everything and serves the window on your own PC only (`127.0.0.1`). It reads your sensors once a second, asks the theme for a picture, and `trx/lcd.py` sends the parts that changed. The only thing that goes online is the weather: your city name when you search for it, and its position to [Open-Meteo](https://open-meteo.com/) every 20 minutes. No city, no connection.

Run the tests with `python -m unittest discover tests`. No screen needed.

## Thanks and licence

- [turing-smart-screen-python](https://github.com/mathoudebine/turing-smart-screen-python) by Matthieu Houdebine and contributors worked out how these screens talk. This project would not exist without it.
- The font is [Urbanist](https://github.com/coreyhu/Urbanist), under the [SIL Open Font License](assets/fonts/Urbanist-OFL.txt).
- Weather data by [Open-Meteo](https://open-meteo.com/), CC BY 4.0.

Copyright © 2026 [Spectra](https://spectraprod.com). TRX Screen is free software under the [GNU General Public License v3.0](LICENSE). It is not made by or connected to TURZX, Turing or MSI.
