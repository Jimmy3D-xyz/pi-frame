"""Collages of 1 to 6 photos (a "collage" of one is a photo on the mat).

Layouts are defined for a landscape screen as fractions of the screen
(x0, y0, x1, y1); for a portrait screen they're turned on their side. For each
collage, every layout for that many photos is tried with every way of placing
the photos, and the one where the photos' shapes best match their spaces wins,
so portrait photos go in tall spaces and landscape photos in wide ones.
"""

from __future__ import annotations

import itertools
import math
import random

from PIL import Image, ImageOps

BACKGROUND = (26, 25, 23)  # a dark walnut mat between the photos

LAYOUTS: dict[int, list[list[tuple[float, float, float, float]]]] = {
    1: [
        [(0, 0, 1, 1)],                                              # one, on the mat
    ],
    2: [
        [(0, 0, .5, 1), (.5, 0, 1, 1)],                              # side by side
        [(0, 0, .38, 1), (.38, 0, 1, 1)],                            # one tall, one wide
        [(0, 0, 1, .5), (0, .5, 1, 1)],                              # one above the other
    ],
    3: [
        [(0, 0, .62, 1), (.62, 0, 1, .5), (.62, .5, 1, 1)],          # one big, two stacked
        [(0, 0, 1 / 3, 1), (1 / 3, 0, 2 / 3, 1), (2 / 3, 0, 1, 1)],  # three tall
        [(0, 0, .5, .5), (0, .5, .5, 1), (.5, 0, 1, 1)],             # two stacked, one big
    ],
    4: [
        [(0, 0, .5, .5), (.5, 0, 1, .5), (0, .5, .5, 1), (.5, .5, 1, 1)],                 # 2 x 2
        [(0, 0, .6, 1), (.6, 0, 1, 1 / 3), (.6, 1 / 3, 1, 2 / 3), (.6, 2 / 3, 1, 1)],      # big + 3
        [(0, 0, .25, 1), (.25, 0, .5, 1), (.5, 0, .75, 1), (.75, 0, 1, 1)],                # four tall
    ],
    5: [
        [(0, 0, .5, 1), (.5, 0, .75, .5), (.75, 0, 1, .5), (.5, .5, .75, 1), (.75, .5, 1, 1)],  # big + 2x2
        [(0, 0, .5, .55), (.5, 0, 1, .55), (0, .55, 1 / 3, 1), (1 / 3, .55, 2 / 3, 1), (2 / 3, .55, 1, 1)],
        [(0, 0, 1 / 3, 1), (1 / 3, 0, 2 / 3, .5), (1 / 3, .5, 2 / 3, 1), (2 / 3, 0, 1, .5), (2 / 3, .5, 1, 1)],
    ],
    6: [
        [(0, 0, 1 / 3, .5), (1 / 3, 0, 2 / 3, .5), (2 / 3, 0, 1, .5),
         (0, .5, 1 / 3, 1), (1 / 3, .5, 2 / 3, 1), (2 / 3, .5, 1, 1)],                     # 3 x 2
        [(0, 0, 2 / 3, 2 / 3), (2 / 3, 0, 1, 1 / 3), (2 / 3, 1 / 3, 1, 2 / 3),
         (0, 2 / 3, 1 / 3, 1), (1 / 3, 2 / 3, 2 / 3, 1), (2 / 3, 2 / 3, 1, 1)],            # big + 5
        [(0, 0, 1 / 3, 1), (1 / 3, 0, 2 / 3, .5), (1 / 3, .5, 2 / 3, 1),
         (2 / 3, 0, 1, 1 / 3), (2 / 3, 1 / 3, 1, 2 / 3), (2 / 3, 2 / 3, 1, 1)],            # one tall + 2 + 3
    ],
}
COUNTS = tuple(sorted(LAYOUTS))  # what "Mix it up" picks from


def _cells(layout, size, gap, margin):
    """Fractional layout -> pixel boxes, with even gaps between photos."""
    w, h = size
    iw, ih = w - 2 * margin, h - 2 * margin
    boxes = []
    for x0, y0, x1, y1 in layout:
        bx0 = margin + x0 * iw + (gap / 2 if x0 > 0 else 0)
        by0 = margin + y0 * ih + (gap / 2 if y0 > 0 else 0)
        bx1 = margin + x1 * iw - (gap / 2 if x1 < 1 else 0)
        by1 = margin + y1 * ih - (gap / 2 if y1 < 1 else 0)
        boxes.append((round(bx0), round(by0), round(bx1), round(by1)))
    return boxes


def _transpose(layout):
    return [(y0, x0, y1, x1) for x0, y0, x1, y1 in layout]


def _mirrors(layout) -> list:
    """The layout and its mirror images (left-right, top-bottom, both), without
    repeats: a big space can be on either side, the smaller ones above or below."""
    out, seen = [], set()
    for fx in (False, True):
        for fy in (False, True):
            lay = [((1 - x1, y0, 1 - x0, y1) if fx else (x0, y0, x1, y1)) for x0, y0, x1, y1 in layout]
            lay = [((x0, 1 - y1, x1, 1 - y0) if fy else (x0, y0, x1, y1)) for x0, y0, x1, y1 in lay]
            key = frozenset((round(a, 4), round(b, 4), round(c, 4), round(d, 4)) for a, b, c, d in lay)
            if key not in seen:
                seen.add(key)
                out.append(lay)
    return out


NEAR_WEIGHT = 0.6  # with near: how much keeping a photo where it was counts against its shape fitting


def _moved(box, was, unit) -> float:
    """How far a photo moves and grows or shrinks, going from space was to space box."""
    dx = (box[0] + box[2] - was[0] - was[2]) / 2
    dy = (box[1] + box[3] - was[1] - was[3]) / 2
    area = max(1, (box[2] - box[0]) * (box[3] - box[1])) / max(1, (was[2] - was[0]) * (was[3] - was[1]))
    return math.hypot(dx, dy) / unit + 0.5 * abs(math.log(area))


def plan(aspects: list[float], size: tuple[int, int], rng: random.Random | None = None, near: list | None = None):
    """Pick the layout and placement whose spaces best fit the photos' shapes,
    trying each layout's mirror images too. Placements that fit as well as the
    best (within a whisker) are equally good, so one of those is picked at random:
    the big space isn't always on the left.
    near: where the first photos are now (pixel boxes, in the order of aspects), for
    a collage that grows: they stay as close to where they were as they can.
    Returns (boxes, order) where order[i] is the photo for box i."""
    rng = rng or random
    n = len(aspects)
    unit = min(size)
    gap = max(4, int(unit * 0.012))
    portrait = size[1] > size[0]
    found = []  # (cost, boxes, order)
    for layout in LAYOUTS[n]:
        for lay in _mirrors(layout):
            lay = _transpose(lay) if portrait else lay
            boxes = _cells(lay, size, gap, gap)
            cell_aspects = [(b[2] - b[0]) / max(1, b[3] - b[1]) for b in boxes]
            best_here = None
            for order in itertools.permutations(range(n)):
                # how much of each photo would be cropped away, summed (log scale)
                cost = sum(abs(math.log(cell_aspects[i] / aspects[order[i]])) for i in range(n))
                if near:
                    cost += NEAR_WEIGHT * sum(_moved(boxes[i], near[order[i]], unit)
                                              for i in range(n) if order[i] < len(near))
                if best_here is None or cost < best_here[0]:
                    best_here = (cost, boxes, order)
            found.append(best_here)
    best = min(c for c, _, _ in found)
    ties = [f for f in found if f[0] <= best + 0.01 * n]
    choice = rng.choice(ties)
    return choice[1], choice[2]


def compose(images: list[Image.Image], size: tuple[int, int]) -> Image.Image:
    return layout(images, size)[0]


def layout(images: list[Image.Image], size: tuple[int, int],
           near: list | None = None) -> tuple[Image.Image, list[tuple[int, int, int, int]]]:
    """The collage, and where each photo went: boxes[i] = (x0, y0, x1, y1) of images[i].
    near: where the first photos were before (see plan)."""
    if len(images) not in LAYOUTS:
        raise ValueError(f"collages take 1 to 6 photos, not {len(images)}")
    boxes, order = plan([im.width / im.height for im in images], size, near=near)
    canvas = Image.new("RGB", size, BACKGROUND)
    where = [None] * len(images)
    for box, idx in zip(boxes, order):
        place_tile(canvas, images[idx], box)
        where[idx] = box
    return canvas, where


def place_tile(canvas: Image.Image, img: Image.Image, box) -> None:
    """Put a photo into one space of a collage, cropped to fill it."""
    tile = (box[2] - box[0], box[3] - box[1])
    canvas.paste(ImageOps.fit(img, tile, Image.LANCZOS, centering=(0.5, 0.4)), box[:2])
