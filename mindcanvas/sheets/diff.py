"""New linework against what is already there, line by line. No Rhino.

Every line gets a key made from its shape and its layer. At a refresh:
    the same key again      the line that is there stays, with everything done to it by hand
    a key that is gone      the line is deleted; if it was reshaped by hand it stays and becomes his
    a new key               a line is added; it takes over the look (weight, color, linetype, layer) that was
                            given by hand to the line it replaces
    deleted by hand         stays deleted as long as the same line comes back
"""

import base64
import hashlib
import math

LINE, LOOP, FILL, DOT = "l", "c", "f", "d"


class Item(object):
    """One piece of linework on paper, inches from the drawing's origin. pts for a line or loop; loops for a
    fill (outline, then holes)."""
    __slots__ = ("kind", "layer", "pts", "loops", "key")

    def __init__(self, kind, layer, pts=None, loops=None):
        self.kind, self.layer, self.pts, self.loops = kind, layer, pts, loops
        self.key = key(kind, layer, [pts] if loops is None else loops)

    def __repr__(self):
        return "<{} {} {}>".format(self.kind, self.layer, self.key)


GRID = 0.002             # inches on paper: two lines closer than this are the same line


def _r(v):
    # the odd shift keeps ordinary fractions of an inch away from the edge of a grid step, where the last digit
    # of a stored number would decide
    return int(math.floor(v / GRID + 0.6863))


def key(kind, layer, paths):
    h = hashlib.sha1("{}|{}".format(kind, layer).encode("utf-8"))
    for pts in paths:
        q = [(_r(x), _r(y)) for x, y in pts]
        if kind in (LOOP, FILL):
            if len(q) > 1 and q[0] == q[-1]:
                q = q[:-1]
            i = q.index(min(q))
            a = q[i:] + q[:i]
            b = [a[0]] + a[:0:-1]
            q = min(a, b)
        else:
            q = min(q, q[::-1])
        h.update(repr(q).encode("ascii"))
    return base64.b64encode(h.digest()[:6], b"-_").decode("ascii")


class There(object):
    """An object that is on the board now: its key when it was drawn, `now` = the key of its present shape
    (None: unchanged), look = what was changed on it by hand ({} = nothing), pts, layer. `read(ref)` gives
    (now, look, pts) when they are needed: only the lines that would go are looked at."""
    __slots__ = ("ref", "key", "now", "look", "pts", "layer", "_read")

    def __init__(self, ref, key_, now=None, look=None, pts=None, layer=None, read=None):
        self.ref, self.key, self.now, self.look, self.pts, self.layer, self._read = ref, key_, now, look or {}, pts, layer, read

    def load(self):
        if self._read is not None:
            self.now, self.look, self.pts = self._read(self.ref)
            self._read = None
        return self


class Plan(object):
    def __init__(self):
        self.add = []            # [(Item, look)]
        self.delete = []         # [There]
        self.release = []        # [There] reshaped by hand and no longer drawn: they become his own lines
        self.keep = 0
        self.removed = set()     # keys deleted by hand that still apply
        self.lost = 0            # looks given by hand that found no line to go to

    @property
    def empty(self):
        return not (self.add or self.delete or self.release)

    def __repr__(self):
        return "<Plan +{} -{} ={}>".format(len(self.add), len(self.delete), self.keep)


def compare(items, there, drawn=None, removed=()):
    """items: the new linework. there: what is on the board. drawn: the keys that were on the board after the
    last refresh (None: unknown). removed: keys deleted by hand before."""
    out = Plan()
    have = {}
    for t in there:
        have.setdefault(t.key, []).append(t)
    gone = set(removed)
    if drawn is not None:
        gone |= set(drawn) - set(have)
    fresh = []
    seen = set()
    for it in items:
        if it.key in seen:           # the same line twice: once is enough
            continue
        seen.add(it.key)
        if it.key in have:
            out.keep += 1
        elif it.key in gone:
            out.removed.add(it.key)
        else:
            fresh.append(it)
    looks = []
    for k, ts in have.items():
        extra = ts if k not in seen else ts[1:]
        for t in extra:
            t.load()
            if t.now is not None and t.now != t.key:
                out.release.append(t)
                continue
            out.delete.append(t)
            if t.look:
                looks.append(t)
    taken = {}
    for t in looks:
        i = successor(t, fresh, taken)
        if i is None:
            out.lost += 1
        else:
            taken[i] = t.look
    out.add = [(it, taken.get(i, {})) for i, it in enumerate(fresh)]
    return out


def successor(t, fresh, taken=()):
    """The new line that takes a deleted line's place: same layer; for a straight line, along the same line and
    overlapping, or the nearest parallel one of about the same length; for others, the nearest similar box."""
    if not t.pts:
        return None
    best = None
    for i, it in enumerate(fresh):
        if i in taken or it.pts is None or it.layer != t.layer:
            continue
        d = _straight(t.pts, it.pts) if len(t.pts) == 2 and len(it.pts) == 2 else (
            _boxes(t.pts, it.pts) if len(t.pts) > 2 and len(it.pts) > 2 else None)
        if d is not None and (best is None or d < best[0]):
            best = (d, i)
    return None if best is None else best[1]


def _straight(a, b, near=1.0):
    ax, ay = a[1][0] - a[0][0], a[1][1] - a[0][1]
    bx, by = b[1][0] - b[0][0], b[1][1] - b[0][1]
    la, lb = math.hypot(ax, ay), math.hypot(bx, by)
    if la < 1e-6 or lb < 1e-6 or abs(ax * by - ay * bx) > 0.01 * la * lb:
        return None
    ux, uy = ax / la, ay / la
    s = [(p[0] - a[0][0]) * ux + (p[1] - a[0][1]) * uy for p in b]
    off = abs((b[0][0] - a[0][0]) * -uy + (b[0][1] - a[0][1]) * ux)
    over = min(la, max(s)) - max(0.0, min(s))
    if off > near or over < 0.3 * min(la, lb):
        return None
    return off + 0.2 * abs(la - lb)


def _boxes(a, b, near=1.0):
    A = (min(p[0] for p in a), min(p[1] for p in a), max(p[0] for p in a), max(p[1] for p in a))
    B = (min(p[0] for p in b), min(p[1] for p in b), max(p[0] for p in b), max(p[1] for p in b))
    d = max(abs(x - y) for x, y in zip(A, B))
    return d if d <= near else None


# -- clipping to the crop -------------------------------------------------------------------------------------
def clip_line(pts, box):
    """The parts of a polyline inside a box: a list of polylines."""
    out, cur = [], []
    for a, b in zip(pts, pts[1:]):
        s = _segment(a, b, box)
        if s is None:
            if len(cur) > 1:
                out.append(cur)
            cur = []
            continue
        p, q = s
        if cur and _near(cur[-1], p):
            cur.append(q)
        else:
            if len(cur) > 1:
                out.append(cur)
            cur = [p, q]
        if not _near(q, b):
            out.append(cur)
            cur = []
    if len(cur) > 1:
        out.append(cur)
    return [c for c in out if sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(c, c[1:])) > GRID]


def _near(a, b):
    return abs(a[0] - b[0]) < 1e-9 and abs(a[1] - b[1]) < 1e-9


def _segment(a, b, box):
    t0, t1 = 0.0, 1.0
    dx, dy = b[0] - a[0], b[1] - a[1]
    for p, q in ((-dx, a[0] - box[0]), (dx, box[2] - a[0]), (-dy, a[1] - box[1]), (dy, box[3] - a[1])):
        if abs(p) < 1e-15:
            if q < 0:
                return None
            continue
        r = q / p
        if p < 0:
            t0 = max(t0, r)
        else:
            t1 = min(t1, r)
        if t0 > t1:
            return None
    f = lambda t: (a[0] + dx * t, a[1] + dy * t)
    return (a if t0 == 0.0 else f(t0)), (b if t1 == 1.0 else f(t1))


def clip_loop(pts, box):
    """A closed polygon clipped to a box (Sutherland-Hodgman); [] when nothing is left."""
    out = list(pts)
    if len(out) > 1 and _near(out[0], out[-1]):
        out = out[:-1]
    for axis, val, sgn in ((0, box[0], 1), (0, box[2], -1), (1, box[1], 1), (1, box[3], -1)):
        src, out = out, []
        for i, a in enumerate(src):
            b = src[(i + 1) % len(src)]
            ia, ib = (a[axis] - val) * sgn >= 0, (b[axis] - val) * sgn >= 0
            if ia:
                out.append(a)
            if ia != ib:
                t = (val - a[axis]) / (b[axis] - a[axis])
                out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out + [out[0]] if len(out) >= 3 else []


def inside(pts, box, eps=1e-9):
    return all(box[0] - eps <= x <= box[2] + eps and box[1] - eps <= y <= box[3] + eps for x, y in pts)
