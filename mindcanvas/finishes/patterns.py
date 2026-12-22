"""Siding patterns: a style record -> boards across a run. Pure Python, inches.

Most patterns are a cross-section repeated across the wall: PIECES (s0, s1, y0, y1), where s runs
across the boards (up for horizontal siding, left to right for vertical), and y is how far the
front stands out from the wall. y None = an open gap (you see the wall behind). Shingles are laid
out course by course (`shingles`).

    joint     square    flat board, then a gap (shiplap, nickel gap, channel, open joint, slats)
              v         V-groove between flat boards (tongue and groove)
              lap       bevel boards: thick at the bottom, tucked under the next one (horizontal)
              dutch     flat board with a cove at the top (horizontal)
              batten    boards with a batten over every joint (vertical)
              shingle   separate shingles / shakes in courses (horizontal)
    board     face width of a board, or a list: the widths repeat in that order
"""

import math
import random

EPS = 1e-6
MIN_END = 1.0          # no end board / top course thinner than this next to a corner (merged)


def widths(st):
    b = st["board"]
    return [float(x) for x in b] if isinstance(b, (list, tuple)) else [float(b)]


def module(st, w):
    """[(length, y0, y1)] of one board of face width w and the joint after it."""
    T, j = st["thickness"], st["joint"]
    if j == "lap":
        return [(w, T, T - st["step"])]
    if j == "dutch":
        c, d = min(st["cove"], 0.6 * w), st["step"]
        out = [(w - c, T, T)]
        n = 3                                   # a hollow quarter curve, three facets
        y = lambda i: T - d * math.sin(0.5 * math.pi * i / n)
        return out + [(c / n, y(i), y(i + 1)) for i in range(n)]
    if j == "v":
        v = min(st["gap"] / 2.0, 0.45 * w)
        lo = T - st["gap_depth"]
        return [(v, lo, T), (w - v, T, T), (v, T, lo)]
    if j == "batten":                           # from joint to joint, half a batten at each
        p, h, y = w + st["gap"], 0.5 * st["batten"], T + st["batten_thickness"]
        return [(h, y, y), (p - 2 * h, T, T), (h, y, y)]
    g = st["gap"]
    if g <= EPS:
        return [(w, T, T)]
    if st.get("open"):
        return [(w, T, T), (g, None, None)]
    return [(w, T, T), (g, T - st["gap_depth"], T - st["gap_depth"])]


def pitch(st, w):
    return sum(p[0] for p in module(st, w))


def boards(st, s0, s1, origin):
    """[(start, module)] of the boards covering s0..s1; a board starts at `origin`."""
    ws = widths(st)
    mods = [module(st, w) for w in ws]
    lens = [sum(p[0] for p in m) for m in mods]
    cycle = sum(lens)
    k = int(math.floor((s0 - origin) / cycle))
    s, i = origin + k * cycle, 0
    out = []
    while s < s1 - EPS:
        L = lens[i % len(lens)]
        if s + L > s0 + EPS:
            out.append((s, mods[i % len(mods)]))
        s += L
        i += 1
    return out


def centered(st, s0, s1):
    """Origin that gives both ends the same cut board, a board or a joint on the middle:
    whichever leaves the wider end boards."""
    ws = widths(st)
    mid = 0.5 * (s0 + s1)
    lens = [pitch(st, w) for w in ws]
    if len(ws) > 1:
        return mid - 0.5 * sum(lens)
    p, w = lens[0], ws[0]
    gap = p - w if st["joint"] in ("square", "v") else 0.0
    joint_c = 0.0 if st["joint"] in ("batten", "v") else -0.5 * gap

    def end(o):
        # clear width of the first board, from s0 to the next joint
        r = (o + joint_c - s0) % p
        return min(r if r > EPS else p, p)

    a, b = mid - joint_c, mid - joint_c - 0.5 * p
    return a if end(a) >= end(b) else b


def pieces(st, s0, s1, origin=None, keep0=False, keep1=False):
    """Pieces (s0, s1, y0, y1) covering s0..s1, cut at both ends, in order, without gaps.
    keep0 / keep1: that end meets another run at an inside corner, where the front is shorter
    than the back; piece edges too close to it are dropped."""
    if s1 - s0 < EPS:
        return []
    if origin is None:
        origin = s0
    out = []
    for s, mod in boards(st, s0, s1, origin):
        for L, y0, y1 in mod:
            a, b = max(s, s0), min(s + L, s1)
            if b - a > 1e-4:
                if y0 is None:
                    out.append((a, b, None, None))
                else:
                    f = lambda x: y0 + (y1 - y0) * ((x - s) / L)
                    out.append((a, b, f(a), f(b)))
            s += L
    if not out:
        return []
    out[0] = (s0,) + out[0][1:]
    out[-1] = (out[-1][0], s1) + out[-1][2:]
    T = max([max(p[2], p[3]) for p in out if p[2] is not None] + [0.0])
    if keep0:
        out = _absorb(out, s0 + 1.1 * T + 0.05)
    if keep1:
        out = [(-b, -a, y1, y0) for a, b, y0, y1 in reversed(out)]
        out = [(-b, -a, y1, y0) for a, b, y0, y1 in reversed(_absorb(out, -s1 + 1.1 * T + 0.05))]
    return merge(out)


def _absorb(ps, limit):
    """Drop piece edges before `limit`: the first piece past it runs back to the start."""
    i = 0
    while i < len(ps) - 1 and ps[i][1] < limit:
        i += 1
    a, b, y0, y1 = ps[i]
    return [(ps[0][0], b, y0 if y0 is None else max(y0, 0.01), y1)] + ps[i + 1:]


def merge(ps):
    """Join neighbours that lie on one line."""
    out = []
    for p in ps:
        if out:
            q = out[-1]
            if q[2] is None and p[2] is None:
                out[-1] = (q[0], p[1], None, None)
                continue
            if q[2] is not None and p[2] is not None and abs(q[3] - p[2]) < EPS:
                m0 = (q[3] - q[2]) / max(q[1] - q[0], EPS)
                m1 = (p[3] - p[2]) / max(p[1] - p[0], EPS)
                if abs(m0 - m1) < 1e-6:
                    out[-1] = (q[0], p[1], q[2], p[3])
                    continue
        out.append(p)
    return out


def projection(st):
    """How far the pattern stands out from the wall."""
    return st["thickness"] + (st["batten_thickness"] if st["joint"] == "batten" else 0.0)


# -- shingles and shakes ----------------------------------------------------------------------------
class Shingle(object):
    __slots__ = ("u0", "u1", "z0", "z1", "y0", "y1")

    def __init__(self, u0, u1, z0, z1, y0, y1):
        self.u0, self.u1, self.z0, self.z1, self.y0, self.y1 = u0, u1, z0, z1, y0, y1


def courses(st, z0, z1, origin):
    """[(index, bottom, top)] of the shingle courses covering z0..z1."""
    ws = widths(st)
    cycle = sum(ws)
    k = int(math.floor((z0 - origin) / cycle))
    z, i = origin + k * cycle, k * len(ws)
    out = []
    while z < z1 - EPS:
        h = ws[i % len(ws)]
        if z + h > z0 + EPS:
            out.append((i, z, z + h))
        z += h
        i += 1
    return out


def backing(st):
    """Thickness of the plain slab behind the shingles (what shows in the gaps)."""
    return max(0.1, 0.55 * (st["thickness"] - st["step"]))


def shingles(st, u0, u1, z0, z1, origin, run=0):
    """[[Shingle]] per course. The layout is random but fixed: it depends on the style's seed, the
    run and the course only, and is laid from the left, so moving the right end of a wall or an
    opening leaves the other shingles where they are. Joints keep `offset` from the joints of the
    course below (Cedar Bureau: 1-1/2 in.)."""
    w0, w1 = st["shingle"]
    g0, g1 = st["gaps"]
    off = st["offset"]
    T, step, stag = st["thickness"], st["step"], st["stagger"]
    out, below = [], []
    for i, a, b in courses(st, z0, z1, origin):
        rng = random.Random("{}/{}/{}".format(st.get("seed", 1), run, i))
        joints, row = [], []
        u = u0
        while u < u1 - EPS:
            for _ in range(24):
                w = round(rng.uniform(w0, w1) * 8.0) / 8.0
                if all(abs(u + w - j) >= off for j in below) or u + w >= u1:
                    break
            else:
                w = _clear(u, w0, w1, below, off)
            if u1 - (u + w) < max(MIN_END, 0.5 * w0):
                w = u1 - u
            g = rng.uniform(g0, g1)
            lift = round(rng.random() * stag * 8.0) / 8.0 if stag else 0.0
            thick = T * (1.0 - 0.18 * rng.random()) if st.get("rough") else T
            e = min(u + w, u1)
            # the part above the exposure runs on under the next course (its butts may be lifted)
            za, zb = a + lift, b + stag + 0.25
            slope = step / (b - a)
            last = e >= u1 - EPS
            row.append(Shingle(u, e if last else e - g, za, zb, thick, thick - slope * (zb - za)))
            if not last:
                joints.append(e)
            u = e
        out.append(row)
        below = joints
    return out


def _clear(u, w0, w1, below, off):
    """A width whose joint clears the joints below as well as it can."""
    best = None
    n = 32
    for k in range(n + 1):
        w = w0 + (w1 - w0) * k / n
        d = min([abs(u + w - j) for j in below] + [1e9])
        if best is None or d > best[0]:
            best = (d, w)
    return best[1]
