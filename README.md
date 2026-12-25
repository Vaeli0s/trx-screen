# TRX Screen: free software for TURZX, Turing Smart Screen and other small USB monitors

Animated themes, live processor and graphics card (CPU and GPU) use and temperatures, a clock, the weather, your own GIFs and your own page on the cheap 3.5", 5" and 7" USB screens from China. For Windows, free and open source. It replaces the program that came with the screen (UsbMonitor, UsbPCMonitor, TURZX). Made by [Spectra](https://spectraprod.com).

**[Download for Windows](https://github.com/Vaeli0s/trx-screen/releases/latest/download/TRX-Screen-Setup.exe)** (20 MB, nothing else to install)

![Eight themes on a 3.5 inch USB screen: water tubes, stats, car dashboard, flip clock, campfire, aquarium, terminal and a GIF](docs/themes.gif)

- **Seven animated themes.** All of them show how busy and how hot your processor and graphics card are. The campfire grows as your processor heats up, and it rains there when it rains outside. The fish swim faster when your PC works harder. The flip clock really flips.
- **All the numbers.** The *Stats* theme adds speed in GHz, power in watts, memory, video memory, and a lit column for every thread of your processor.
- **Show only what you want.** The themes have switches for the time, date, weather, use, temperatures and memory. Switch one off and the rest moves up to fill the page.
- **Your own page.** Drag the clock, temperatures, weather and text where you want them. Pick sizes, colours and a background picture, and save the page as a file to share.
- **Your own GIF.** Drop it on the window. GIF, moving WebP and moving PNG files work.
- **Colours.** Every theme comes in 4 or 5 of them.
- **Upright or on its side.** Click *Rotate* until it is right for your desk. Every theme has its own wide layout.
- **Dims at night.** You choose the hours and how dark.
- **24 or 12 hours, °C or °F.**
- **A tray icon.** Right-click it to switch themes or rotate. Click it for the control window.
- **Light.** It uses under 1% of the processor on the PC it was made on.

![Some of the colours the themes come in](docs/colours.png)

![The same themes on a screen that lies on its side](docs/themes-wide.gif)

## Make your own page

![The control window with the page editor: every piece can be dragged, resized and recoloured](docs/window.png)

Choose *Your page* in the window, then drag the pieces on the picture. They snap to the middle and to each other. Temperatures, use, memory, video memory and the fan can be a number, a ring or a bar. Speed and power are numbers. *Save as a file* gives you a small file; send it to a friend, who opens it with *Open a file*. Your background picture goes into the file too, so choose one you are happy to share.

## Which screens work?

Many shops sell the same few screens under their own names, so the **USB ID** counts, not the brand on the box. TRX Screen finds yours by itself.

| Screen | USB ID | Status |
|---|---|---|
| 3.5" TURZX / Turing Smart Screen, serial number `USB35INCHIPSV2` | `1A86:5722` | Tested on a real one |
| 3.5", 5" and 7" screens sold with UsbMonitor or UsbPCMonitor | `1A86:5722` | Built in, looking for testers |
| 3.5" XuanFang, with or without lights at the back | `1A86:5722`, serial number `2017-2-25` | Built in, looking for testers |
| 5" TURZX / Turing Smart Screen | `1A86:CA21`, `0525:A4A7`, `1D6B:0106` or `1D6B:0121` | Built in, looking for testers |
| 3.5" Kipye Qiye Smart Display | `454D:4E41` | Built in, looking for testers |
| 3.5" WeAct Studio Display FS | `1A86:FE0C` | Built in, looking for testers |

*Looking for testers* means: written from what the [turing-smart-screen-python](https://github.com/mathoudebine/turing-smart-screen-python) project found out, and tested with a pretend screen, but never on a real one. If you have one, [tell us how it goes](../../issues/new/choose). It helps everyone who owns the same screen.

**Not supported:** TURZX screens with a USB ID that starts with `1CBE`, the round 2.1" and 2.8", the 8", 8.8", 9.2" and 12.3" models, AX206 picture frames, Waveshare screens and screens that came with SmartMonitor. For the other TURZX sizes, try [turing-smart-screen-python](https://github.com/mathoudebine/turing-smart-screen-python). A screen with an HDMI plug is a normal monitor and needs no program like this.

**To find your USB ID:** open Device Manager, look under *Ports (COM & LPT)*, open your screen, then *Details* > *Hardware Ids*. `VID_1A86&PID_5722` means `1A86:5722`.

## Install

You need a 64-bit Windows 10 or 11, and nothing else.

1. **[Download TRX-Screen-Setup.exe](https://github.com/Vaeli0s/trx-screen/releases/latest/download/TRX-Screen-Setup.exe)** (20 MB) and open it.
2. Windows may say *Windows protected your PC*, because the app is new and not signed with a paid certificate. Click *More info*, then *Run anyway*. GitHub builds the file from the code on this page, and you can [see it do so](../../actions/workflows/release.yml).
3. Close the program that came with the screen. Only one program can use the screen at a time.

It does not ask for admin rights. **To update,** download it again and open it; your settings, GIFs and pages stay. **To remove it,** use *Settings > Apps* in Windows.

**Processor temperature, speed and power** need [MSI Afterburner](https://www.msi.com/Landing/afterburner/graphics-cards) to be running. It is free and works with any brand of graphics card. Without it you still get the time, the weather, processor use, memory, and everything about NVIDIA cards. Other brands of graphics cards need it too.

**With Python instead:** get [Python 3.10 or newer](https://www.python.org/downloads/), download the code (green **Code** button > **Download ZIP**), unzip it where you want to keep it, and open `install.bat`. To remove it, run `.venv\Scripts\python tools\setup.py --remove` and delete the folder. Moving from this to the installer? Remove it first, then copy `settings.json` and the `gifs` and `pictures` folders to `%LOCALAPPDATA%\TRX Screen`.

## About GIFs

![The GIF theme with its sample planet](docs/gif-theme.png)

These screens are slow. The 3.5" TURZX takes about 155 KB a second, and one full picture is 300 KB, so a full-screen video is not possible. The app only sends the parts that change, then picks a size your GIF can play at.

- Pixel art and GIFs with a still background look best.
- Film clips, where everything moves, end up small or slow.
- The window tells you the size and speed of your GIF. Choose *Smoother* or *Larger* there.

## Make your own theme

Add a file to the `themes` folder, for example `hello.py`, and start the app again. With the installer, that folder is `%LOCALAPPDATA%\TRX Screen\themes`; paste this into the address bar of a folder window. It shows up in the window by itself.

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
- Add `parts = ("time", "cpu", "cpu_use")` under `name` and the window gets a switch for each. Then draw a part only when `scene.shows("cpu")` is true.
- [`trx/scene.py`](trx/scene.py) lists everything a theme can show, and the names of the parts.
- The window shows it live, even without a screen. With the code and Python, `python tools/pictures.py hello` also draws it to `hello.png`.
- Keep moving things small. A 100 × 100 area can change about 6 times a second.
- If a theme has a mistake, the app shows the first theme instead and writes the reason in `log.txt`, next to the `themes` folder.

New themes are welcome as pull requests. Please draw everything yourself or use material you are allowed to share.

## If something goes wrong

| You see | Do this |
|---|---|
| "Another app is using the screen" | Close the program that came with it. It may start with Windows. |
| Stripes or a half picture | Click *Restart the screen* in the window. |
| "The screen stopped answering" | Unplug its USB cable, wait 5 seconds, plug it back in. If it keeps happening, turn off *Animations* and please send us `log.txt`. |
| The screen is not found, or the picture is wrong | Choose your screen by hand in the window, under *Screen*. |

## Questions

**Is this an alternative to the TURZX program or UsbMonitor.exe?** Yes. You do not need the program from the shop, its download page or its driver disc.

**Does it work without AIDA64?** Yes. It reads your PC by itself, with MSI Afterburner for the processor temperature.

**Does it work on Linux or a Mac?** Not yet, only Windows. [turing-smart-screen-python](https://github.com/mathoudebine/turing-smart-screen-python) does.

**Can I use my old TURZX themes?** No, they are made for another program. *Your page* and the GIF theme get you close.

**Why does my screen freeze or restart with other programs?** The 3.5" TURZX sometimes loses a byte. It then reads the colours of the picture as commands, and one of them means "restart". TRX Screen never sends a colour that looks like a command; it sends the nearest one instead. The [lcdd](https://github.com/petrkutalek/lcdd) project found this out.

## How it works

`app.py` runs everything and serves the window on your own PC only (`127.0.0.1`). It reads your sensors once a second, asks the theme for a picture, and `trx/lcd.py` sends the parts that changed. [`trx/screens.py`](trx/screens.py) holds the other kinds of screens and says how to add one. The only thing that goes online is the weather: your city name when you search for it, and its position to [Open-Meteo](https://open-meteo.com/) every 20 minutes. No city, no connection.

Run the tests with `python -m unittest discover tests`. No screen needed. `python tools/build.py` makes the installer.

## Suggest a change or a new theme

Press *Support* in the window, or write to [hello@spectraprod.com](mailto:hello@spectraprod.com). For a screen that does not work, [open an issue](https://github.com/Vaeli0s/trx-screen/issues) so others can find the answer.

## Thanks and licence

- [turing-smart-screen-python](https://github.com/mathoudebine/turing-smart-screen-python) by Matthieu Houdebine and contributors worked out how these screens talk. This project would not exist without it.
- [lcdd](https://github.com/petrkutalek/lcdd) by Petr Kutalek described the weak spots of the 3.5" screen in detail.
- The font is [Urbanist](https://github.com/coreyhu/Urbanist), under the [SIL Open Font License](assets/fonts/Urbanist-OFL.txt).
- Weather data by [Open-Meteo](https://open-meteo.com/), CC BY 4.0.

Copyright © 2026 [Spectra](https://spectraprod.com). TRX Screen is free software under the [GNU General Public License v3.0](LICENSE). It is not made by or connected to TURZX, Turing, XuanFang, Kipye, WeAct or MSI.
