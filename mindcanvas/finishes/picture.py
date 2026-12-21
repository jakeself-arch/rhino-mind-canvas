"""Siding and trim as plain lines: previews in the view and swatches in a list. Pure Python, inches.

    pattern_lines(run, region, style, origin)   the board edges on a wall face: [((u, z), (u, z))]
    swatch(rec, lib, w, h)                      an elevation of the pattern, or the trim's profiles cut through:
                                                ([line], [filled polygon]) in a w x h box, y down
"""

import math

from . import field, patterns, styles

MAX_LINES = 1200


def edges(st, s0, s1, origin):
    """Where a pattern shows a line across its boards between s0 and s1 (the breaks of its section)."""
    ps = patterns.pieces(st, s0, s1, origin)
    out = []
    for a, b in zip(ps, ps[1:]):
        if out and b[0] - out[-1] < 0.3:          # the two edges of a groove read as one line
            continue
        out.append(b[0])
    return out


def _clip_u(region, z, u0=None, u1=None):
    """Free stretches [(ua, ub)] of a level line at height z."""
    u0 = region.u0 if u0 is None else u0
    u1 = region.u1 if u1 is None else u1
    out = []
    for a, b, free in region.columns():
        a, b = max(a, u0), min(b, u1)
        if b - a < 0.05:
            continue
        ta, tb = region.top_at(a), region.top_at(b)
        if z > max(ta, tb):
            continue
        if z > min(ta, tb):                       # under a sloped top: only the part below it
            x = a + (b - a) * (z - ta) / (tb - ta)
            a, b = (x, b) if tb > ta else (a, x)
        if any(lo - 1e-6 <= z <= (hi if hi is not None else 1e9) + 1e-6 for lo, hi in free):
            if out and abs(out[-1][1] - a) < 1e-6:
                out[-1] = (out[-1][0], b)
            else:
                out.append((a, b))
    return out


def _clip_z(region, u):
    """Free stretches [(za, zb)] of a plumb line at u."""
    for a, b, free in region.columns():
        if a - 1e-6 <= u <= b + 1e-6:
            top = region.top_at(u)
            return [(lo, min(top, hi if hi is not None else top)) for lo, hi in free if lo < top]
    return []


def outline(region):
    """The edge of a region and its holes."""
    t = region.top
    pts = [(region.u0, region.z0)] + list(t) + [(region.u1, region.z0)]
    out = [(a, b) for a, b in zip(pts, pts[1:] + pts[:1])]
    for a, b, c, d in region.holes:
        d = min(d, max(region.top_at(a), region.top_at(b)))
        if d > c:
            out += [((a, c), (a, d)), ((a, d), (b, d)), ((b, d), (b, c)), ((b, c), (a, c))]
    return out


def pattern_lines(run, region, st, origin=None, limit=MAX_LINES):
    if not region.ok():
        return []
    out = []
    if st["direction"] == "vertical":
        o = origin if origin is not None else patterns.centered(st, region.u0, region.u1)
        for u in edges(st, region.u0, region.u1, o):
            out += [((u, a), (u, b)) for a, b in _clip_z(region, u)]
    else:
        o = region.z0 if origin is None else origin
        if st["joint"] == "shingle":
            for row in patterns.shingles(st, region.u0, region.u1, region.z0, region.z1, o, run.index if run else 0):
                for g in row:
                    out += [((a, g.z0), (b, g.z0)) for a, b in _clip_u(region, g.z0, g.u0, g.u1)] if g.z0 > region.z0 else []
                    if g is not row[-1]:
                        m = 0.5 * (g.z0 + g.z1)
                        if _clip_u(region, m, g.u1 - 0.1, g.u1 + 0.1):
                            out.append(((g.u1, max(g.z0, region.z0)), (g.u1, min(g.z1 - st["stagger"] - 0.25, region.top_at(g.u1)))))
                if len(out) > limit:              # a big wall: courses only
                    st = dict(st, joint="lap")
                    out = []
                    break
        if st["joint"] != "shingle":
            for z in edges(st, region.z0, region.z1, o):
                out += [((a, z), (b, z)) for a, b in _clip_u(region, z)]
    step = int(math.ceil(len(out) / float(limit))) if len(out) > limit else 1
    return out[::step]


def swatch(rec, lib, w, h, inches=30.0):
    """Lines and filled polygons of a style in a w x h box (origin top left, y down). Siding: `inches` of
    wall from left to right. Trim: its casing, base and other profiles cut through, side by side."""
    if rec.get("type", "siding") == "siding":
        st = styles.siding(rec)
        k = w / float(inches)
        run = field.Run([(0.0, 0.0), (inches, 0.0)], [(0.0, -1.0)] * 2)
        r = field.Region(0.0, inches, 0.0, h / k)
        return [((a[0] * k, h - a[1] * k), (b[0] * k, h - b[1] * k)) for a, b in pattern_lines(run, r, st)], []
    st = styles.trim(lib, rec)
    shapes = []
    for key in ("casing", "base", "corner", "crown", "rail"):
        if st.get(key):
            shapes.append(st[key]["shape"])
            if key == "casing":
                shapes += [x["shape"] for x in st[key]["head"]][:1]
    shapes = shapes[:3]
    if not shapes:
        return [], []
    tall = max(max(a for a, _ in sh) - min(a for a, _ in sh) for sh in shapes)
    wide = sum(max(y for _, y in sh) - min(y for _, y in sh) for sh in shapes)
    pad = 0.12 * h
    k = min((h - 2 * pad) / tall, (w - 2 * pad - (len(shapes) - 1) * pad) / wide)
    x = 0.5 * (w - wide * k - (len(shapes) - 1) * pad)
    polys = []
    for sh in shapes:
        y0, a0 = min(y for _, y in sh), min(a for a, _ in sh)
        polys.append([(x + (y - y0) * k, h - pad - (a - a0) * k) for a, y in sh])
        x += (max(y for _, y in sh) - y0) * k + pad
    return [], polys
