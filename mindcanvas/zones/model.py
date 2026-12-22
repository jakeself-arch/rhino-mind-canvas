"""Zones as numbers: parsing, the strips a wall falls into, and the edits. Plain Python, inches."""

import copy

from .. import units

TOP = "top"
TALL = 1e6               # "top" as a number
MIN_H = 1.0              # a part lower than this is left out
MIN_ZONE = 2.0           # lowest part an edit makes
MIN_STEP = 6.0           # shortest stretch of a line an edit makes
ALIGN = ("interior", "exterior")
JOINTS = ("ledge", "gap", "none")
GAP = 0.75               # height of a shadow gap


class ZoneError(Exception):
    """A zone setting that can't be used; the message is for the user."""


def _num(v, what):
    try:
        return float(units.parse_length(v))
    except Exception:
        raise ZoneError("{} '{}' is not a length.".format(what, v))


class Line(object):
    """The top of a zone: steps [(station, height)], sorted, the first at 0."""

    def __init__(self, raw):
        if not isinstance(raw, (list, tuple)):
            raw = [[0, raw]]
        pts = {}
        for q in raw:
            try:
                st, h = q
            except (TypeError, ValueError):
                raise ZoneError("A zone's line has a step that can't be read.")
            pts[max(0.0, _num(st, "Station"))] = TALL if h == TOP else max(0.0, _num(h, "Height"))
        if not pts:
            raise ZoneError("A zone needs a height.")
        steps = sorted(pts.items())
        steps[0] = (0.0, steps[0][1])
        self.steps = [steps[0]]
        for st, h in steps[1:]:
            if abs(h - self.steps[-1][1]) > 1e-6:
                self.steps.append((st, h))

    def at(self, st):
        h = self.steps[0][1]
        for s, v in self.steps:
            if s <= st + 1e-6:
                h = v
        return h

    @property
    def level(self):
        return len(self.steps) == 1

    def raw(self):
        return [[round(s, 4), TOP if h >= TALL else round(h, 4)] for s, h in self.steps]


class Zone(object):
    def __init__(self, raw):
        if not isinstance(raw, dict) or not raw.get("style"):
            raise ZoneError("A wall zone has no style.")
        self.style = raw["style"]
        self.line = Line(raw.get("line", 24))
        self.align = raw.get("align", "interior")
        self.joint = raw.get("joint", "ledge")
        if self.align not in ALIGN:
            raise ZoneError("A zone lines up with the interior or the exterior, not '{}'.".format(self.align))
        if self.joint not in JOINTS:
            raise ZoneError("'{}' is not a zone joint.".format(self.joint))
        self.shift = _num(raw.get("shift", 0) or 0, "Shift")
        self.gap = max(0.0, _num(raw.get("gap", GAP), "Gap"))


def parse(raw):
    return [Zone(z) for z in raw or []]


# -- strips ---------------------------------------------------------------------------------------------
class Strip(object):
    """What a zone covers over one stretch: stations s0..s1, heights z0..z1 above the wall's base."""
    __slots__ = ("s0", "s1", "z0", "z1")

    def __init__(self, s0, s1, z0, z1):
        self.s0, self.s1, self.z0, self.z1 = s0, s1, z0, z1

    def __repr__(self):
        return "<{:g}..{:g} x {:g}..{:g}>".format(self.s0, self.s1, self.z0, self.z1)

    def key(self):
        return tuple(round(v, 4) for v in (self.s0, self.s1, self.z0, self.z1))


def strips(zones, length, height):
    """[[Strip]]: what every zone covers, bottom to top, the wall's own style last. A line above the next one
    pushes it up; what is lower than MIN_H goes to its neighbor."""
    cuts = sorted(set([0.0, length] + [s for z in zones for s, _ in z.line.steps if 1e-3 < s < length - 1e-3]))
    out = [[] for _ in range(len(zones) + 1)]
    for a, b in zip(cuts, cuts[1:]):
        mid = 0.5 * (a + b)
        z = 0.0
        tops = []
        for q in zones:
            t = min(max(q.line.at(mid), z), height)
            if t - z < MIN_H:
                t = z
            elif height - t < MIN_H:
                t = height
            tops.append(t)
            z = t
        tops.append(height)
        z = 0.0
        for i, t in enumerate(tops):
            if t - z > 1e-6:
                row = out[i]
                if row and abs(row[-1].s1 - a) < 1e-6 and abs(row[-1].z0 - z) < 1e-6 and abs(row[-1].z1 - t) < 1e-6:
                    row[-1].s1 = b
                else:
                    row.append(Strip(a, b, z, t))
            z = max(z, t)
    return out


def union(rows):
    """The strips of several zones that lie on each other, as one row."""
    cuts = sorted(set(v for r in rows for q in r for v in (q.s0, q.s1)))
    out = []
    for a, b in zip(cuts, cuts[1:]):
        mid = 0.5 * (a + b)
        here = [q for r in rows for q in r if q.s0 < mid < q.s1]
        if b - a < 1e-6 or not here:
            continue
        z0, z1 = min(q.z0 for q in here), max(q.z1 for q in here)
        if out and abs(out[-1].s1 - a) < 1e-6 and abs(out[-1].z0 - z0) < 1e-6 and abs(out[-1].z1 - z1) < 1e-6:
            out[-1].s1 = b
        else:
            out.append(Strip(a, b, z0, z1))
    return out


def lines(rows):
    """[(lower zone, upper zone, s0, s1, z)]: every level stretch where two zones meet."""
    cuts = sorted(set(v for r in rows for q in r for v in (q.s0, q.s1)))
    out = []
    for a, b in zip(cuts, cuts[1:]):
        mid = 0.5 * (a + b)
        here = [(i, q) for i, r in enumerate(rows) for q in r if q.s0 < mid < q.s1]
        for (i, p), (j, q) in zip(here, here[1:]):
            last = next((m for m in reversed(out) if m[0] == i and m[1] == j and abs(m[3] - a) < 1e-6
                         and abs(m[4] - p.z1) < 1e-6), None)
            if last is not None:
                last[3] = b
            else:
                out.append([i, j, a, b, p.z1])
    return [tuple(m) for m in out]


# -- edits (raw zones in, raw zones out) ------------------------------------------------------------------
def _height(h, height):
    if h == TOP:
        return TALL
    h = _num(h, "Height")
    if h >= height - MIN_H:
        return TALL
    return h


def _set(zone, line):
    out = dict(zone)
    out["line"] = line.raw()
    return out


def _between(raw, i, st0, st1, h, height):
    """Refuse a line that would cross its neighbors over st0..st1."""
    zones = parse(raw)
    for st in _stations(zones, st0, st1):
        lo = min(zones[i - 1].line.at(st), height) if i > 0 else 0.0
        hi = min(zones[i + 1].line.at(st), height) if i + 1 < len(zones) else height
        if h < TALL and 0 < h - lo < MIN_ZONE:
            raise ZoneError("That leaves less than {} of the part below the line.".format(units.format_inches(MIN_ZONE)))
        if h < lo - 1e-6 or (i + 1 < len(zones) and h > hi + 1e-6):
            raise ZoneError("That height is past the next line. Move that one first.")


def _stations(zones, a, b):
    cuts = sorted(set([a, b] + [s for z in zones for s, _ in z.line.steps if a < s < b]))
    return [0.5 * (p + q) for p, q in zip(cuts, cuts[1:])] or [a]


def add(raw, style, h, height, station=0.0, align=None, joint=None):
    """Split the wall at a height: a new level line, `style` below it. In a part that already lies between two
    lines, the new line splits that part. Returns (zones, index of the new zone)."""
    h = _height(h, height)
    if h < MIN_ZONE:
        raise ZoneError("The lower part needs at least {}.".format(units.format_inches(MIN_ZONE)))
    if h >= TALL:
        raise ZoneError("The line has to be below the top of the wall ({}).".format(units.format_inches(height)))
    zones = parse(raw)
    i = sum(1 for z in zones if min(z.line.at(station), height) <= h + 1e-6)
    out = [copy.deepcopy(z) for z in raw or []]
    if i and abs(min(zones[i - 1].line.at(station), height) - h) < MIN_ZONE:
        raise ZoneError("There is already a line at that height. Drag it, or change its style.")
    new = {"style": style, "line": [[0, h]], "align": align or "interior", "joint": joint or "ledge"}
    # a stepped neighbor keeps its place: the new line follows it where it would cross
    pts = []
    for a, b in _cells(zones):
        mid = 0.5 * (a + b)
        lo = zones[i - 1].line.at(mid) if i else 0.0
        hi = zones[i].line.at(mid) if i < len(zones) else TALL
        pts.append([a, min(max(h, lo), hi)])
    new["line"] = Line([[a, TOP if v >= TALL else v] for a, v in pts]).raw()
    out.insert(i, new)
    return out, i


def _cells(zones):
    cuts = sorted(set([0.0] + [s for z in zones for s, _ in z.line.steps]))
    return list(zip(cuts, cuts[1:] + [cuts[-1] + 1e5]))


def step(raw, i, st0, st1, h, length, height):
    """The line of zone i between two stations moved to height h."""
    zones = parse(raw)
    a, b = sorted((st0, st1))
    a, b = max(0.0, a), min(length, b)
    a = 0.0 if a < MIN_STEP else a
    b = length if length - b < MIN_STEP else b
    if b - a < MIN_STEP:
        raise ZoneError("A step has to be at least {} long.".format(units.format_inches(MIN_STEP)))
    h = _height(h, height)
    _between(raw, i, a, b, h, height)
    ln = zones[i].line
    old = [(s, v) for s, v in ln.steps if s < length - 1e-6]
    keep = [(s, v) for s, v in old if s < a - 1e-6 or s > b + 1e-6]
    keep.append((a, h))
    if b < length - 1e-6:
        keep.append((b, ln.at(b)))
    out = [copy.deepcopy(z) for z in raw]
    out[i] = _set(out[i], Line([[s, TOP if v >= TALL else v] for s, v in keep]))
    left = Line(out[i]["line"]).steps
    if len(left) == 1 and left[0][1] <= 0:
        return remove(out, i)[0]
    if all(v >= TALL for s, v in left if s < length - 1e-6):
        raise ZoneError("The line has to be below the top of the wall ({}).".format(units.format_inches(height)))
    return out


def stretch(raw, i, station, length):
    """(start, end, height) of the level stretch of line i at a station."""
    ln = parse(raw)[i].line
    st = [s for s, _ in ln.steps if s < length - 1e-6]
    k = max(n for n, s in enumerate(st) if s <= station + 1e-6)
    return st[k], (st[k + 1] if k + 1 < len(st) else length), ln.at(station)


def move(raw, i, station, h, length, height, all_=False):
    """The stretch of line i at a station (all_: the whole line, its steps kept) moved to height h."""
    a, b, old = stretch(raw, i, station, length)
    if not all_:
        return step(raw, i, a, b, h, length, height)
    if old >= TALL:
        raise ZoneError("The line runs along the top of the wall there. Click where it is lower.")
    h = _height(h, height)
    if h >= TALL:
        raise ZoneError("The line has to be below the top of the wall ({}).".format(units.format_inches(height)))
    d = h - old
    out = raw
    ln = parse(raw)[i].line
    steps = [(s, v) for s, v in ln.steps if s < length - 1e-6]
    order = list(range(len(steps)))
    out = [copy.deepcopy(z) for z in raw]
    out[i] = _set(out[i], Line([[steps[k][0], TOP if steps[k][1] >= TALL else max(0.0, steps[k][1] + d)] for k in order]))
    for k in order:
        e = steps[k + 1][0] if k + 1 < len(steps) else length
        if steps[k][1] < TALL:
            if steps[k][1] > 0 and steps[k][1] + d < MIN_ZONE:
                raise ZoneError("That leaves less than {} of the part below the line.".format(units.format_inches(MIN_ZONE)))
            _between(raw, i, steps[k][0], e, steps[k][1] + d, height)
    return out


def slide(raw, i, old, new, length):
    """The step of line i at station `old` moved to `new`."""
    ln = parse(raw)[i].line
    steps = [(s, v) for s, v in ln.steps if s < length - 1e-6]
    k = next((n for n, (s, _) in enumerate(steps) if n and abs(s - old) < 0.01), None)
    if k is None:
        raise ZoneError("There is no step there any more.")
    lo = steps[k - 1][0] + MIN_STEP
    hi = (steps[k + 1][0] if k + 1 < len(steps) else length) - MIN_STEP
    if not lo - 1e-6 <= new <= hi + 1e-6:
        raise ZoneError("A step has to stay {} from the next one.".format(units.format_inches(MIN_STEP)))
    steps[k] = (new, steps[k][1])
    out = [copy.deepcopy(z) for z in raw]
    out[i] = _set(out[i], Line([[s, TOP if v >= TALL else v] for s, v in steps]))
    return out


def remove(raw, i):
    """Zone i taken out; the part above it reaches down. Returns (zones, removed zone)."""
    out = [copy.deepcopy(z) for z in raw]
    gone = out.pop(i)
    return out, gone


def change(raw, i, **values):
    """Settings of zone i. A joint brings its usual alignment along unless one is given."""
    out = [copy.deepcopy(z) for z in raw]
    if "joint" in values and "align" not in values:
        values["align"] = "exterior" if values["joint"] == "gap" else "interior"
    for k, v in values.items():
        if v is None:
            out[i].pop(k, None)
        else:
            out[i][k] = v
    parse(out)
    return out


def split(raw, station):
    """The zones of the two walls a wall is cut into at a station."""
    a, b = [], []
    for z in raw or []:
        steps = Line(z.get("line", 24)).steps
        left = [[s, TOP if h >= TALL else h] for s, h in steps if s < station - 1e-6]
        right = [[0.0, None]] + [[s - station, TOP if h >= TALL else h] for s, h in steps if s > station + 1e-6]
        h = Line(z.get("line", 24)).at(station)
        right[0][1] = TOP if h >= TALL else h
        a.append(dict(copy.deepcopy(z), line=Line(left).raw()))
        b.append(dict(copy.deepcopy(z), line=Line(right).raw()))
    return a, b


def levelled(raw):
    """The zones with level lines, each at the first height it has below the wall's top (for another wall)."""
    out = []
    for z in raw or []:
        ln = Line(z.get("line", 24))
        h = next((v for _, v in ln.steps if 0 < v < TALL), ln.steps[0][1])
        out.append(dict(copy.deepcopy(z), line=[[0, TOP if h >= TALL else h]]))
    return out


def mapped(raw, where):
    """The zones of a wall whose line changed: where(station) -> the station of that place on the new line."""
    out = []
    for z in raw or []:
        steps = Line(z.get("line", 24)).steps
        if len(steps) > 1 and where(steps[1][0]) > where(steps[1][0] + 1.0):       # the line runs the other way now
            hs = [h for _, h in steps]
            new = [(0.0, hs[-1])] + [(where(s), h) for (s, _), h in zip(steps[:0:-1], hs[-2::-1])]
        else:
            new = [(0.0, steps[0][1])] + [(where(s), h) for s, h in steps[1:]]
        new.sort(key=lambda q: q[0])
        at0 = [h for s, h in new if s <= 1e-6][-1]           # steps the wall's start went past
        new = [(0.0, at0)] + [q for q in new if q[0] > 1e-6]
        out.append(dict(copy.deepcopy(z), line=Line([[s, TOP if h >= TALL else h] for s, h in new]).raw()))
    return out


def shifted(raw, by):
    """The stations moved by `by` (the wall's start moved that far back along its line)."""
    out = []
    for z in raw or []:
        ln = Line(z.get("line", 24))
        steps = [[0.0, None]] + [[s + by, TOP if h >= TALL else h] for s, h in ln.steps if s and s + by > 1e-6]
        h = ln.at(max(0.0, -by))
        steps[0][1] = TOP if h >= TALL else h
        out.append(dict(copy.deepcopy(z), line=Line(steps).raw()))
    return out
