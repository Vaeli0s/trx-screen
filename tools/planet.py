"""Draws gifs/planet.gif, the sample GIF. Everything in it is made here.

Flat colours and few edges on purpose: these screens only take what changed, so a planet
without noise turns smoothly where a detailed one stutters.
"""
import os

import numpy as np
from PIL import Image

N, FRAMES, WAIT = 80, 144, 110  # grid, pictures in one turn, milliseconds for each
SPACE = (18, 20, 38)
SEA, SEA_DARK, LAND, LAND_DARK = (72, 156, 222), (44, 104, 176), (124, 204, 122), (70, 148, 104)
ICE, ICE_DARK, MOON, MOON_DARK = (240, 246, 250), (176, 194, 220), (222, 220, 226), (150, 148, 170)
R, C = 25.5, 39.5
# land as round patches: longitude, latitude, size, all in degrees
LANDS = [(-100, 45, 27), (-85, 28, 16), (-62, -8, 21), (-66, -30, 14), (12, 48, 17), (18, 8, 25), (24, -18, 17),
         (62, 52, 30), (98, 46, 28), (82, 22, 14), (112, 28, 13), (134, -25, 19), (-42, 72, 12)]

# clouds: longitude, latitude, length, height
CLOUDS = [(-20, 30, 20, 4.5), (-6, 24, 15, 4), (150, 8, 22, 4.5), (166, 14, 14, 4), (70, -34, 21, 4.5), (-130, -18, 17, 4)]


def planet(turn):
    y, x = np.mgrid[0:N, 0:N]
    px, py = (x - C) / R, (C - y) / R
    inside = px ** 2 + py ** 2 <= 1
    pz = np.sqrt(np.clip(1 - px ** 2 - py ** 2, 0, 1))
    lean = np.radians(16)
    ax, ay = px * np.cos(lean) + py * np.sin(lean), py * np.cos(lean) - px * np.sin(lean)
    lat, lon = np.arcsin(np.clip(ay, -1, 1)), np.arctan2(ax, pz) + turn
    land = np.zeros((N, N), bool)
    for a, b, size in LANDS:
        a, b = np.radians(a), np.radians(b)
        near = np.sin(lat) * np.sin(b) + np.cos(lat) * np.cos(b) * np.cos(lon - a)
        land |= near > np.cos(np.radians(size))
    ice = np.abs(np.degrees(lat)) > 72
    cloud = np.zeros((N, N), bool)
    for a, b, long, high in CLOUDS:
        away = (lon - np.radians(a) + np.pi) % (2 * np.pi) - np.pi
        cloud |= (np.degrees(away) / long) ** 2 + ((np.degrees(lat) - b) / high) ** 2 < 1
    shade = (px + .34) ** 2 + (py - .3) ** 2 > 1.02  # the shadow stands still while the planet turns
    out = np.full((N, N, 3), SPACE, np.uint8)
    for where, light, dark in ((inside, SEA, SEA_DARK), (inside & land, LAND, LAND_DARK), (inside & (ice | cloud), ICE, ICE_DARK)):
        out[where & ~shade], out[where & shade] = light, dark
    return out, inside


def main():
    r = np.random.default_rng(5)
    stars = [(int(a), int(b), int(c)) for a, b, c in zip(r.integers(1, N - 1, 34), r.integers(1, N - 1, 34), r.integers(0, FRAMES, 34))
             if np.hypot(a - C, b - C) > R + 3]
    frames = []
    for i in range(FRAMES):
        k = 2 * np.pi * i / FRAMES
        g, inside = planet(-k)
        for sx, sy, start in stars:
            g[sy, sx] = (236, 238, 255) if (i + start) % FRAMES > 18 else (92, 96, 140)
        mx, my, front = C + 36 * np.cos(k), C + 10 * np.sin(k), np.sin(k) > 0  # a moon that passes behind the planet
        yy, xx = np.mgrid[0:N, 0:N]
        moon = np.hypot(xx - round(mx), yy - round(my)) <= 3.3
        if not front:
            moon &= ~inside
        g[moon] = MOON
        g[moon & (xx - round(mx) + yy - round(my) > 1)] = MOON_DARK
        frames.append(Image.fromarray(g))
    colours = Image.fromarray(np.concatenate([np.asarray(f) for f in frames[::18]])).quantize(32, Image.Quantize.MAXCOVERAGE)
    small = [f.quantize(palette=colours, dither=Image.Dither.NONE) for f in frames]
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "gifs", "planet.gif")
    small[0].save(path, save_all=True, append_images=small[1:], duration=WAIT, loop=0, optimize=True)


if __name__ == "__main__":
    main()
