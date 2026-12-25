"""Gets a GIF ready for a screen that can only take about 155 KB a second.

A full page is 300 KB, so a large GIF where everything moves cannot play smoothly. This
module works out how much of the picture really changes, then picks the largest size
that still plays well.
"""
import math
import os

import numpy as np
from PIL import Image, ImageSequence

from .lcd import changed_boxes, to_rgb565

KINDS = {"GIF": ".gif", "WEBP": ".webp", "PNG": ".png"}  # moving WebP and PNG files work too
SPEED = 112 * 1024  # under what the app allows itself, so there is room for the clock and numbers
MAX_FRAMES = 240
TOP_FPS = 15
CALM = 14  # colour changes smaller than this are not worth sending


class Clip:
    frames = ()       # RGB arrays, all the same size
    ends = ()         # when each one stops being shown, in seconds
    fps = 1.0         # how many a second the screen can keep up with
    back = (0, 0, 0)  # colour around the picture

    @property
    def size(self):
        return self.frames[0].shape[1], self.frames[0].shape[0]

    def at(self, t):
        return self.frames[min(len(self.frames) - 1, int(np.searchsorted(self.ends, t % self.ends[-1], side="right")))]


def _resize(im, scale):
    size = max(1, round(im.width * scale)), max(1, round(im.height * scale))
    if size == im.size:
        return im
    # small pixel art stays sharp, everything else is smoothed
    return im.resize(size, Image.NEAREST if scale >= 2 and scale == int(scale) else Image.LANCZOS)


def _calm(frames):
    """Keep the old pixel where the colour hardly changed. GIF noise costs a lot to send."""
    out = [frames[0]]
    for f in frames[1:]:
        moved = np.abs(f.astype(np.int16) - out[-1]).max(axis=2, keepdims=True) > CALM
        out.append(np.where(moved, f, out[-1]))
    return out


def _bytes(frames, stride):
    """Average number of bytes to go from one shown picture to the next."""
    n = len(frames)
    if n < 2:
        return 1.0
    small = {}

    def get(i):
        if i not in small:
            f = frames[i]
            h, w = -(-f.shape[0] // 8) * 8, -(-f.shape[1] // 8) * 8
            full = np.zeros((h, w, 3), np.uint8)
            full[:f.shape[0], :f.shape[1]] = f
            small[i] = to_rgb565(Image.fromarray(full))
        return small[i]

    picks = sorted({int(i) for i in np.linspace(0, n - 1, min(n, 40))})
    total = sum((b[2] - b[0] + 1) * (b[3] - b[1] + 1) * 2 + 6
                for i in picks for b in changed_boxes(get(i), get((i + stride) % n)))
    return max(1.0, total / len(picks))


def _playable(frames, own):
    fps = min(own, TOP_FPS)
    for _ in range(4):  # skipping pictures makes each step larger, so look again
        fps = min(own, TOP_FPS, SPEED / _bytes(frames, max(1, round(own / fps))))
    return max(.4, fps)


def open_clip(path, room, want=4):
    """room is (width, height). The picture is made smaller until it plays `want` pictures a second."""
    clip = Clip()
    with Image.open(path) as im:
        if im.format not in KINDS:
            raise ValueError("not a GIF")
        skip = math.ceil(getattr(im, "n_frames", 1) / MAX_FRAMES)
        fit = min(room[0] / im.width, room[1] / im.height)
        if fit >= 2:
            fit = math.floor(fit)
        pictures, times, t = [], [], 0.0
        for i, frame in enumerate(ImageSequence.Iterator(im)):
            wait = frame.info.get("duration") or 100
            t += (100 if wait < 20 else wait) / 1000  # browsers do the same with a missing time
            if i % skip == 0:
                pictures.append(_resize(frame.convert("RGBA"), fit)), times.append(t)
            else:
                times[-1] = t
    first = np.asarray(pictures[0], np.float32)
    edge = np.concatenate([first[0], first[-1], first[:, 0], first[:, -1]])
    clip.back = tuple(int(v) for v in edge[:, :3].mean(axis=0)) if edge[:, 3].min() > 250 else (246, 247, 249)

    def flat(p):
        page = Image.new("RGBA", p.size, (*clip.back, 255))
        page.alpha_composite(p)
        return np.asarray(page.convert("RGB"))

    own = len(times) / t
    frames = _calm([flat(p) for p in pictures])
    fps = _playable(frames, own)
    want = min(own, want)
    if fps < want:
        k = max(math.sqrt(fps / want), 96 / max(pictures[0].size))
        sharp = fit >= 2 and round(fit * k) >= 1  # pixel art only looks right at whole sizes
        scale = round(fit * k) / fit if sharp else k
        if scale < 1:
            frames = _calm([flat(p.resize((max(1, round(p.width * scale)), max(1, round(p.height * scale))),
                                          Image.NEAREST if sharp else Image.LANCZOS)) for p in pictures])
            fps = _playable(frames, own)
    clip.frames, clip.ends, clip.fps = frames, np.array(times), fps
    return clip


def check(path):
    """The right file ending if this really is a picture we can play, otherwise None."""
    try:
        with Image.open(path) as im:
            if im.format in KINDS and im.width * im.height <= 4096 * 4096:
                im.load()
                return KINDS[im.format]
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        pass
    return None


def listing(folder):
    try:
        return sorted((f for f in os.listdir(folder) if f.lower().endswith(tuple(KINDS.values()))), key=str.lower)
    except OSError:
        return []
