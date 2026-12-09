"""Build-up's big finishes, from the six-photo collage to a single photo.
They take turns (shuffled, never the same twice running):

- Fireworks (fireworks.py): dusk falls, fireworks burst in the photos' colours.
- Shatter: the collage cracks like glass and the pieces fall away.
- Whirlwind: the collage breaks into coloured dots that swirl round and settle
  into the new photo.
- Tile wave: little squares flip over in a wave from one corner.
- Confetti: party poppers fire from the bottom corners, confetti tumbles down.

Each is drawn ahead in the background (motion.Turn) and played back like a
flip-book. plan() works out the whole show once; frame() draws one moment of it
from its time alone, so frames can be drawn in any order, several at once.
"""

from __future__ import annotations

import colorsys
import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance

from . import fireworks

SECONDS = {"fireworks": fireworks.SECONDS, "shatter": 3.2, "whirlwind": 4.2, "tiles": 3.0, "confetti": 4.4}
NAMES = {"fireworks": "Fireworks", "shatter": "Shatter", "whirlwind": "Whirlwind",
         "tiles": "Tile wave", "confetti": "Confetti"}
KINDS = tuple(SECONDS)


def _smooth(a: float, b: float, x: float) -> float:
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def _dim(img: Image.Image, f: float) -> Image.Image:
    return img if abs(f - 1) < 0.005 else ImageEnhance.Brightness(img).enhance(f)


def _vivid(img: Image.Image, rng: random.Random, n: int) -> list[tuple[int, int, int]]:
    """Bright colours from the photos' own hues (and some party colours for grey photos)."""
    px = np.asarray(img.convert("RGB").resize((48, 27), Image.BILINEAR), dtype=np.float32).reshape(-1, 3) / 255
    party = [(255, 70, 90), (255, 200, 40), (60, 200, 255), (120, 230, 90), (200, 110, 255), (255, 140, 40)]
    out = []
    for _ in range(n):
        r, g, b = px[rng.randrange(len(px))]
        h, s, _v = colorsys.rgb_to_hsv(r, g, b)
        if s < 0.2 or rng.random() < 0.35:
            out.append(rng.choice(party))
        else:
            r, g, b = colorsys.hsv_to_rgb(h, max(0.65, s), 1.0)
            out.append((int(r * 255), int(g * 255), int(b * 255)))
    return out


# ---------- shatter ----------

def _shatter_plan(size, old, rng, seconds):
    w, h = size
    cx, cy = w * rng.uniform(0.35, 0.65), h * rng.uniform(0.35, 0.6)
    reach = math.hypot(max(cx, w - cx), max(cy, h - cy)) * 1.05
    spokes = rng.randint(13, 17)
    angles = sorted(2 * math.pi * (i + rng.uniform(-0.3, 0.3)) / spokes for i in range(spokes))
    rings = [0.0] + [reach * f for f in (0.09, 0.22, 0.4, 0.65)] + [reach]
    # the corners where cracks meet, wobbled so no two pieces are the same shape
    pts = [[(cx + r * math.cos(a) * (rng.uniform(0.85, 1.12) if 0 < j < len(rings) - 1 else 1),
             cy + r * math.sin(a) * (rng.uniform(0.85, 1.12) if 0 < j < len(rings) - 1 else 1))
            for a in angles] for j, r in enumerate(rings)]
    old = old.convert("RGB")
    shards, cracks = [], []
    for j in range(len(rings) - 1):
        for i in range(spokes):
            k = (i + 1) % spokes
            poly = [pts[j][i], pts[j][k], pts[j + 1][k], pts[j + 1][i]] if j else [(cx, cy), pts[1][i], pts[1][k]]
            xs, ys = [p[0] for p in poly], [p[1] for p in poly]
            box = (max(0, int(min(xs))), max(0, int(min(ys))), min(w, int(max(xs)) + 1), min(h, int(max(ys)) + 1))
            if box[2] - box[0] < 2 or box[3] - box[1] < 2:
                continue
            mask = Image.new("L", (box[2] - box[0], box[3] - box[1]))
            local = [(x - box[0], y - box[1]) for x, y in poly]
            ImageDraw.Draw(mask).polygon(local, fill=255)
            piece = old.crop(box).convert("RGBA")
            piece.putalpha(mask)
            ImageDraw.Draw(piece).line(local + [local[0]], fill=(255, 255, 255, 110), width=max(1, h // 400))
            mx, my = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            dist = math.hypot(mx - cx, my - cy) / reach
            out = math.atan2(my - cy, mx - cx)
            shards.append({"img": piece, "at": (box[0], box[1]), "mid": (mx, my), "poly": poly,
                           "go": 0.35 + dist * 0.9 + rng.uniform(0, 0.25),
                           "vx": math.cos(out) * h * rng.uniform(0.08, 0.3), "vy": math.sin(out) * h * rng.uniform(0.0, 0.2) - h * 0.15,
                           "spin": rng.uniform(-200, 200), "away": rng.uniform(0.15, 0.45)})
            cracks.append((dist, poly))
    return {"shards": shards, "cracks": cracks, "centre": (cx, cy)}


def _shatter_frame(show, old, new, s, total):
    w, h = show["size"]
    g = h * 2.6
    scene = _dim(new, 0.55 + 0.45 * _smooth(1.2, total * 0.95, s)).convert("RGB")
    flat = old.convert("RGB").copy()
    falling = []
    # pieces that haven't gone yet stay in the collage; the cracks run out from the hit
    hole = Image.new("L", (w, h), 255)
    hd = ImageDraw.Draw(hole)
    for sh in show["shards"]:
        if s >= sh["go"]:
            hd.polygon(sh["poly"], fill=0, outline=0, width=max(2, h // 300))
            falling.append(sh)
    run = min(1.0, s / 0.3)  # the cracks, on what's still in place
    d = ImageDraw.Draw(flat)
    for dist, poly in show["cracks"]:
        if dist <= run * 1.05:
            d.line(poly + [poly[0]], fill=(235, 240, 245), width=max(1, h // 500))
    scene.paste(flat, (0, 0), hole)
    flash = 0.3 * min(s / 0.04, max(0.0, 1 - (s - 0.04) / 0.12))
    if flash > 0:  # the moment of the hit: a white flash
        scene = Image.blend(scene, Image.new("RGB", (w, h), (255, 255, 255)), flash)
    for sh in falling:
        dt = s - sh["go"]
        x = sh["mid"][0] + sh["vx"] * dt
        y = sh["mid"][1] + sh["vy"] * dt + 0.5 * g * dt * dt
        if y - sh["img"].height > h * 1.1:
            continue
        k = max(0.3, 1 - sh["away"] * dt)  # falling away from you, so smaller
        piece = sh["img"]
        if k < 0.995:
            piece = piece.resize((max(1, int(piece.width * k)), max(1, int(piece.height * k))), Image.BILINEAR)
        piece = piece.rotate(sh["spin"] * dt, resample=Image.BILINEAR, expand=True)
        scene.paste(piece, (int(x - piece.width / 2), int(y - piece.height / 2)), piece)
    return scene


# ---------- whirlwind ----------

def _whirl_plan(size, old, new, rng, seconds):
    w, h = size
    step = max(4, round(w / 140))
    xs, ys = np.meshgrid(np.arange(step // 2, w, step), np.arange(step // 2, h, step))
    p0 = np.stack([xs.ravel(), ys.ravel()], 1).astype(np.float32)
    n = len(p0)
    p1 = p0[np.random.default_rng(rng.randrange(1 << 30)).permutation(n)]
    a = np.asarray(old.convert("RGB"), dtype=np.float32)
    b = np.asarray(new.convert("RGB"), dtype=np.float32)
    c0 = a[p0[:, 1].astype(int), p0[:, 0].astype(int)]
    c1 = b[p1[:, 1].astype(int), p1[:, 0].astype(int)]
    cx, cy = w / 2, h / 2
    far = math.hypot(cx, cy)
    d0 = np.hypot(p0[:, 0] - cx, p0[:, 1] - cy) / far
    d1 = np.hypot(p1[:, 0] - cx, p1[:, 1] - cy) / far
    k = seconds / SECONDS["whirlwind"]
    rs = np.random.default_rng(rng.randrange(1 << 30))
    start = (0.15 + 0.6 * (1 - d0) + rs.uniform(0, 0.25, n)) * k  # the middle goes first
    end = (2.9 + 0.5 * d1 + rs.uniform(0, 0.25, n)) * k            # and the edges settle last
    turns = rs.uniform(0.8, 1.3, n) * rng.choice([-1, 1])
    return {"step": step, "p0": p0, "p1": p1, "c0": c0, "c1": c1, "start": start, "end": end, "turns": turns}


def _whirl_frame(show, old, new, s, total):
    w, h = show["size"]
    step = show["step"]
    u = np.clip((s - show["start"]) / (show["end"] - show["start"]), 0, 1)
    e = u * u * (3 - 2 * u)
    moving = (u > 0) & (u < 1)
    # the scene behind: the collage darkening as it breaks up, the new photo coming up as the dots settle
    before = float(np.mean(u > 0))
    after = float(np.mean(u >= 1))
    back = Image.blend(_dim(old, 1 - 0.85 * before), _dim(new, 0.15 + 0.85 * after), after)
    arr = np.asarray(back.convert("RGB")).copy()
    cx, cy = w / 2, h / 2
    p = show["p0"] * (1 - e)[:, None] + show["p1"] * e[:, None]
    ang = show["turns"] * 2 * math.pi * np.sin(math.pi * e)
    pull = 1 - 0.45 * np.sin(math.pi * e)  # drawn in towards the middle on the way round
    dx, dy = (p[:, 0] - cx) * pull, (p[:, 1] - cy) * pull
    x = cx + dx * np.cos(ang) - dy * np.sin(ang)
    y = cy + dx * np.sin(ang) + dy * np.cos(ang)
    col = show["c0"] * (1 - e)[:, None] + show["c1"] * e[:, None]
    size = np.where(moving, np.maximum(2, step * (1 - 0.55 * np.sin(math.pi * e))), 0).astype(int)
    for r in np.unique(size[size > 0]):
        sel = size == r
        xi = (x[sel] - r / 2).astype(int)
        yi = (y[sel] - r / 2).astype(int)
        cc = col[sel].astype(np.uint8)
        for oy in range(r):
            for ox in range(r):
                xx, yy = xi + ox, yi + oy
                ok = (xx >= 0) & (xx < w) & (yy >= 0) & (yy < h)
                arr[yy[ok], xx[ok]] = cc[ok]
    return Image.fromarray(arr)


# ---------- tile wave ----------

def _tiles_plan(size, old, new, rng, seconds):
    w, h = size
    cols = 16
    t = math.ceil(w / cols)
    rows = math.ceil(h / t)
    corner = rng.choice([(0, 0), (1, 0), (0, 1), (1, 1)])
    k = seconds / SECONDS["tiles"]
    tiles = []
    old, new = old.convert("RGB"), new.convert("RGB")
    for r in range(rows):
        for c in range(cols):
            box = (c * t, r * t, min(w, (c + 1) * t), min(h, (r + 1) * t))
            fx = c / (cols - 1) if corner[0] == 0 else 1 - c / (cols - 1)
            fy = r / max(1, rows - 1) if corner[1] == 0 else 1 - r / max(1, rows - 1)
            go = (0.1 + 1.6 * (fx + fy) / 2 + rng.uniform(0, 0.08)) * k
            tiles.append({"box": box, "a": old.crop(box), "b": new.crop(box), "go": go, "dur": 0.7 * k,
                          "flip_down": rng.random() < 0.25})
    return {"tiles": tiles}


def _tiles_frame(show, old, new, s, total):
    w, h = show["size"]
    scene = Image.new("RGB", (w, h), (8, 8, 10))
    for tl in show["tiles"]:
        x0, y0, x1, y1 = tl["box"]
        u = min(1.0, max(0.0, (s - tl["go"]) / tl["dur"]))
        if u <= 0:
            scene.paste(tl["a"], (x0, y0))
            continue
        if u >= 1:
            scene.paste(tl["b"], (x0, y0))
            continue
        e = u * u * (3 - 2 * u)
        face, f = (tl["a"], math.cos(e * math.pi)) if e < 0.5 else (tl["b"], -math.cos(e * math.pi))
        light = 0.55 + 0.45 * f
        tw, th = x1 - x0, y1 - y0
        if tl["flip_down"]:
            nh = max(1, int(th * f))
            pic = _dim(face.resize((tw, nh), Image.BILINEAR), light)
            scene.paste(pic, (x0, y0 + (th - nh) // 2))
        else:
            nw = max(1, int(tw * f))
            pic = _dim(face.resize((nw, th), Image.BILINEAR), light)
            scene.paste(pic, (x0 + (tw - nw) // 2, y0))
    return scene


# ---------- confetti ----------

def _confetti_plan(size, old, rng, seconds):
    w, h = size
    k = seconds / SECONDS["confetti"]
    cols = _vivid(old, rng, 24)
    pieces = []
    for volley, t0 in enumerate((0.15, 0.9, 1.5)):
        for side in (0, 1):
            for _ in range(70 if volley < 2 else 45):
                ang = math.radians(rng.uniform(55, 82))
                sp = h * rng.uniform(2.0, 3.4)
                pieces.append({
                    "t0": (t0 + rng.uniform(0, 0.08)) * k, "x0": w * (0.02 if side == 0 else 0.98), "y0": h * 1.02,
                    "vx": math.cos(ang) * sp * (1 if side == 0 else -1), "vy": -math.sin(ang) * sp,
                    "col": rng.choice(cols), "w": h * rng.uniform(0.012, 0.02), "l": h * rng.uniform(0.02, 0.035),
                    "spin": rng.uniform(4, 11), "turn": rng.uniform(-6, 6), "phase": rng.uniform(0, 6.3),
                    "sway": h * rng.uniform(0.01, 0.03), "fall": h * rng.uniform(0.22, 0.34),
                    "streamer": rng.random() < 0.08,
                })
    return {"pieces": pieces, "drag": 2.6 / k}


def _confetti_where(p, dt, drag, fall):
    """Fired up fast, slowed by the air, then drifting down at its own pace, swaying."""
    e = (1 - math.exp(-drag * dt)) / drag
    x = p["x0"] + p["vx"] * e + p["sway"] * math.sin(p["phase"] + dt * 3.1)
    y = p["y0"] + p["vy"] * e + fall * max(0.0, dt - e)
    return x, y


def _confetti_frame(show, old, new, s, total):
    w, h = show["size"]
    mix = _smooth(total * 0.45, total * 0.8, s)
    scene = Image.blend(old, new, mix) if 0 < mix < 1 else (new if mix >= 1 else old)
    scene = scene.convert("RGB").copy()
    d = ImageDraw.Draw(scene)
    drag = show["drag"]
    left = 1 - _smooth(total * 0.8, total * 0.97, s)  # what's still falling shrinks away at the end
    if left <= 0:
        return scene
    for p in show["pieces"]:
        dt = s - p["t0"]
        if dt <= 0:
            continue
        x, y = _confetti_where(p, dt, drag, p["fall"])
        if y > h + p["l"] * 2:
            continue
        if p["streamer"]:  # a curly ribbon trailing behind
            pts = [_confetti_where(p, max(0.0, dt - i * 0.035 * left), drag, p["fall"]) for i in range(8)]
            pts = [(px + math.sin(p["phase"] + i) * p["w"], py) for i, (px, py) in enumerate(pts)]
            d.line(pts, fill=p["col"], width=max(1, int(p["w"] * 0.5 * left)))
            continue
        a = p["turn"] * dt
        flat = math.cos(p["phase"] + p["spin"] * dt)  # tumbling: seen edge-on, then face-on
        hw, hl = p["w"] / 2 * max(0.15, abs(flat)) * left, p["l"] / 2 * left
        ca, sa = math.cos(a), math.sin(a)
        quad = [(x + ca * dx - sa * dy, y + sa * dx + ca * dy) for dx, dy in ((-hw, -hl), (hw, -hl), (hw, hl), (-hw, hl))]
        shade = 0.6 + 0.4 * abs(flat)
        d.polygon(quad, fill=tuple(int(c * shade) for c in p["col"]))
    return scene


# ---------- one way in ----------

def plan(kind: str, size: tuple[int, int], old: Image.Image, new: Image.Image, seed: int | None = None) -> dict:
    """The whole show for one finish (old and new at the frame size). Shows are worked out
    at their usual length; played quicker or slower, the frames are simply shown faster or slower."""
    rng = random.Random(seed)
    seconds = SECONDS[kind]
    if kind == "fireworks":
        show = fireworks.plan(size, old, seed=rng.randrange(1 << 30))
    elif kind == "shatter":
        show = _shatter_plan(size, old, rng, seconds)
    elif kind == "whirlwind":
        show = _whirl_plan(size, old, new, rng, seconds)
    elif kind == "tiles":
        show = _tiles_plan(size, old, new, rng, seconds)
    elif kind == "confetti":
        show = _confetti_plan(size, old, rng, seconds)
    else:
        raise ValueError(f"no finish called {kind}")
    show.update(kind=kind, size=size, seconds=seconds)
    return show


def frame(show: dict, old: Image.Image, new: Image.Image, t: float) -> Image.Image:
    """One moment of the show, t from 0 to 1."""
    kind, total = show["kind"], show["seconds"]
    s = t * total
    if kind == "fireworks":
        return fireworks.frame(show, old, new, t)
    return {"shatter": _shatter_frame, "whirlwind": _whirl_frame, "tiles": _tiles_frame,
            "confetti": _confetti_frame}[kind](show, old, new, s, total)
