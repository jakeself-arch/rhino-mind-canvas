"""Where symbols go on a drawing. Paper inches from the drawing's origin. No Rhino.

Each symbol brings a few places it could stand; it gets the one that covers the least linework and no other
symbol. The place it had last time counts as slightly better than an equal one, so tags stay where they are.
"""

import math

HEAVY = ("Cut", "Outline", "Callouts")
CELL = 0.5


class Lines(object):
    """Linework in a grid, to count what lies under a box."""

    def __init__(self, items=()):
        self.cells = {}
        self.segs = []
        for it in items:
            if it.pts is None:
                continue
            w = 3.0 if it.layer in HEAVY else (0.4 if it.layer in ("Cut hatch", "Ground dots", "Beyond") else 1.0)
            for a, b in zip(it.pts, it.pts[1:]):
                self.add(a, b, w)

    def add(self, a, b, w=1.0):
        n = len(self.segs)
        self.segs.append((a, b, w))
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        k = max(1, int(L / (0.5 * CELL)))
        for c in set((int(math.floor((a[0] + (b[0] - a[0]) * i / k) / CELL)), int(math.floor((a[1] + (b[1] - a[1]) * i / k) / CELL)))
                     for i in range(k + 1)):
            self.cells.setdefault(c, []).append(n)

    def under(self, box):
        seen = set()
        for i in range(int(math.floor(box[0] / CELL)), int(math.floor(box[2] / CELL)) + 1):
            for j in range(int(math.floor(box[1] / CELL)), int(math.floor(box[3] / CELL)) + 1):
                seen.update(self.cells.get((i, j), ()))
        return sum(self.segs[n][2] for n in seen if crosses(self.segs[n][0], self.segs[n][1], box))


def crosses(a, b, box):
    from .diff import _segment
    return _segment(a, b, box) is not None


def overlap(a, b):
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0.0


def shift(box, p, pad=0.0):
    return (box[0] + p[0] - pad, box[1] + p[1] - pad, box[2] + p[0] + pad, box[3] + p[1] + pad)


def choose(options, box, lines, taken, area, last=None):
    """The best of `options` [(x, y)] for a symbol of size `box`. taken = boxes of other symbols. area = the
    crop. last = where it was."""
    best = None
    for i, p in enumerate(options):
        b = shift(box, p, 0.02)
        c = lines.under(b) + 0.15 * i
        for t in taken:
            o = overlap(b, t)
            if o > 0:
                c += 20.0 + 200.0 * o
        out = max(area[0] - b[0], b[2] - area[2], area[1] - b[1], b[3] - area[3])
        if out > 0:
            c += 500.0 + 100.0 * out
        if last is not None and abs(p[0] - last[0]) < 0.02 and abs(p[1] - last[1]) < 0.02:
            c -= 0.6
        if best is None or c < best[0] - 1e-9:
            best = (c, p)
    return best[1]


def around(p, n, clear, r):
    """Places for a tag of radius r near p: off the wall on the side n first, then the other side, then along
    the wall and farther out."""
    t = (n[1], -n[0])
    d = clear + r + 0.05
    out = []
    for far in (0.0, 0.3, 0.6):
        for side in (1.0, -1.0):
            for s in (0.0, 0.35, -0.35):
                out.append((p[0] + n[0] * side * (d + far) + t[0] * s, p[1] + n[1] * side * (d + far) + t[1] * s))
    return out


def between(a, b, fs=(0.5, 0.35, 0.65, 0.2, 0.8, 0.1, 0.9)):
    return [(a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f) for f in fs]


def clamp(p, area, m):
    return (min(max(p[0], area[0] + m), area[2] - m), min(max(p[1], area[1] + m), area[3] - m))
