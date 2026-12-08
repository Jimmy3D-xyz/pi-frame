"""Fireworks: Build-up's big finish, from the six-photo collage to a single photo.

The collage dims like dusk falling, rockets go up and burst in the colours of
the photos (a few, then a grand finale of several at once), each burst lighting
up the scene, and the new photo comes up through the last falling sparks.

Like the 3D turns, it's drawn ahead in the background (motion.Turn) and played
back like a flip-book. Every frame is worked out from its time alone, so frames
can be drawn in any order, several at once.
"""

from __future__ import annotations

import colorsys
import math
import random

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

SECONDS = 4.6        # how long the whole show takes (at normal speed)
DUSK = 0.72          # how much the collage darkens while the fireworks go off
GRAVITY = 0.5        # screen heights per second², pulling the sparks down
DRAG = 1.6           # how quickly the sparks slow after the burst
WARM = (255, 214, 150)  # a rocket going up


def _smooth(a: float, b: float, x: float) -> float:
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def _colours(img: Image.Image, rng: random.Random, n: int) -> list[tuple[int, int, int]]:
    """Bright colours taken from the photos themselves: their hues, made vivid."""
    small = np.asarray(img.convert("RGB").resize((48, 27), Image.BILINEAR), dtype=np.float32) / 255
    px = small.reshape(-1, 3)
    out = []
    for _ in range(n):
        r, g, b = px[rng.randrange(len(px))]
        h, s, _v = colorsys.rgb_to_hsv(r, g, b)
        if s < 0.15:  # a grey or white part of a photo: gold or silver sparks instead
            out.append(rng.choice([(255, 220, 140), (235, 240, 255)]))
            continue
        r, g, b = colorsys.hsv_to_rgb(h, max(0.6, s), 1.0)
        out.append((int(r * 255), int(g * 255), int(b * 255)))
    return out


def plan(size: tuple[int, int], old: Image.Image, seed: int | None = None, seconds: float = SECONDS) -> dict:
    """The show: when and where each rocket bursts, and its sparks."""
    rng = random.Random(seed)
    w, h = size
    k = seconds / SECONDS  # slower or quicker, all of it
    # a few on their own, then the grand finale: several almost together
    times = [0.75, 1.25, 1.7, 2.05] + [2.45 + 0.12 * i + rng.uniform(0, 0.06) for i in range(4)]
    colours = _colours(old, rng, 2 * len(times))
    bursts = []
    for i, tb in enumerate(times):
        finale = i >= 4
        x = w * rng.uniform(0.15, 0.85) if not finale else w * (0.2 + 0.6 * (i - 4) / 3 + rng.uniform(-0.05, 0.05))
        y = h * rng.uniform(0.18, 0.45)
        n = rng.randint(70, 95) if not finale else rng.randint(90, 120)
        ang = np.array([2 * math.pi * j / n + rng.uniform(-0.05, 0.05) for j in range(n)])
        top = h * rng.uniform(0.5, 0.68) * (1.15 if finale else 1.0)
        # sparks fly out in every direction, near and far: seen from the front, a filled ball
        speed = np.array([top * rng.uniform(0.9, 1.0) * math.sqrt(1 - rng.uniform(-1, 1) ** 2) for _ in range(n)])
        if rng.random() < 0.35:  # now and then a burst with a second ring inside
            speed[::2] *= 0.55
        two = colours[2 * i], colours[2 * i + 1]
        cols = [two[0] if (j % 3) else two[1] for j in range(n)]
        bursts.append({
            "t": tb * k, "launch": (tb - 0.55) * k, "x": x, "y": y, "x0": x + w * rng.uniform(-0.04, 0.04),
            "vx": np.cos(ang) * speed, "vy": np.sin(ang) * speed, "cols": cols,
            "life": min(rng.uniform(1.3, 1.7) * k, seconds * 0.97 - tb * k),  # all gone by the end
            "phase": np.array([rng.uniform(0, 6.3) for _ in range(n)]),
        })
    return {"size": size, "bursts": bursts, "seconds": seconds, "unit": h}


def _where(b: dict, dt: float, g: float):
    """Spark positions dt seconds after their burst (slowing down, falling)."""
    e = (1 - math.exp(-DRAG * dt)) / DRAG
    fall = g * (dt / DRAG - e / DRAG)
    return b["x"] + b["vx"] * e, b["y"] + b["vy"] * e + fall


def frame(show: dict, old: Image.Image, new: Image.Image, t: float) -> Image.Image:
    """One frame, t from 0 to 1. old and new are the frame size."""
    s = t * show["seconds"]
    total = show["seconds"]
    w, h = show["size"]
    g = GRAVITY * show["unit"]
    k = total / SECONDS
    # the scene: the collage dimming, flashes of light from the bursts, the new photo coming up
    mix = _smooth(2.55 * k, 3.7 * k, s)
    light = 1 - DUSK * _smooth(0, 0.6 * k, s) + DUSK * _smooth(3.5 * k, 4.4 * k, s)
    for b in show["bursts"]:
        if s >= b["t"]:
            light += 0.12 * math.exp(-(s - b["t"]) * 7 / k)
    base = old if mix <= 0 else new if mix >= 1 else Image.blend(old, new, mix)
    if abs(light - 1) > 0.005:
        base = Image.eval(base, lambda v, f=light: min(255, int(v * f)))
    # the sparks, on black, then a soft glow round them, both added to the scene
    sparks = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(sparks)
    thick = max(1, round(h / 360))
    for b in show["bursts"]:
        if b["launch"] <= s < b["t"]:  # the rocket going up
            u = (s - b["launch"]) / (b["t"] - b["launch"])
            u = 1 - (1 - u) ** 2
            for j, back in enumerate((0, 0.04, 0.08, 0.12)):
                uu = max(0.0, u - back)
                x = b["x0"] + (b["x"] - b["x0"]) * uu
                y = h + (b["y"] - h) * uu
                f = 1 - j * 0.25
                r = thick + (1 if j == 0 else 0)
                d.ellipse((x - r, y - r, x + r, y + r), fill=tuple(int(c * f) for c in WARM))
            continue
        dt = s - b["t"]
        if dt < 0 or dt > b["life"]:
            continue
        x1, y1 = _where(b, dt, g)
        x0, y0 = _where(b, max(0.0, dt - 0.16 * k), g)
        age = dt / b["life"]
        fade = (1 - age) ** 1.4
        twinkle = 0.55 + 0.45 * np.sin(b["phase"] + dt * 38) if age > 0.55 else np.ones(len(x1))
        for i in range(len(x1)):
            f = fade * twinkle[i]
            if f < 0.03:
                continue
            col = tuple(int(c * f) for c in b["cols"][i])
            d.line((x0[i], y0[i], x1[i], y1[i]), fill=col, width=thick)
            if age < 0.6:
                hot = tuple(min(255, int(c * f + 90 * f)) for c in b["cols"][i])
                d.ellipse((x1[i] - thick, y1[i] - thick, x1[i] + thick, y1[i] + thick), fill=hot)
    half = sparks.resize((max(1, w // 3), max(1, h // 3)), Image.BILINEAR)
    glow = half.filter(ImageFilter.GaussianBlur(max(2, h // 160))).resize((w, h), Image.BILINEAR)
    glow = ImageChops.add(glow, glow)
    return ImageChops.add(ImageChops.add(base.convert("RGB"), sparks), glow)
