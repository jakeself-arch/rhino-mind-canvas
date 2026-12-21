"""A run divided into cabinets. Plain Python, inches.

The run is a straight line or a polyline along the wall. It is walked left to right as seen from
the front of the cabinets, so for a run standing left of the line as drawn the points are reversed;
`Path.to_drawn` / `to_path` convert the distances stored in params["pieces"].

Pieces (params["pieces"]) are what the user placed; everything else is filled with equal cabinets:

    {"id": "a1", "row": "base" | "upper", "type": "range", "at": 84, "width": 30, "pin": false}

    at      its center, along the line as drawn
    width   kept exactly; None = an equal cabinet of another type (it takes the place nearest `at`)
    pin     true = its center stays at `at` (a sink under a window) and the cabinets on each side
            divide their own part; false = it slides to the nearest joint, so that every equal
            cabinet of the run has the same width

Rows: the bottom row first; tall pieces and the openings of the wall then stop the wall cabinets.
"""

import math

from .. import units
from . import catalog as cat

EPS = 1e-6


class LayoutError(ValueError):
    """The run cannot be built as asked; the message says why and what would fit."""


def fmt(v):
    return units.format_inches(v)


# -- settings -------------------------------------------------------------------------------------
_CHOICES = {"side": cat.SIDES, "back": cat.BACKS, "corner": cat.CORNERS, "left_end": cat.ENDS,
            "right_end": cat.ENDS, "dims": cat.DIMS, "lod": cat.LODS}
_LENGTHS = {"max_width": (6, 96), "snap": (0, 12), "base_height": (4, 60), "base_depth": (6, 60),
            "upper_bottom": (0, 144), "upper_height": (6, 120), "upper_depth": (4, 36),
            "tall_height": (24, 180), "counter_back": (0, 48), "ceiling": (60, 480), "base_offset": (-6000, 60000)}
_BOOLS = ("base", "uppers", "align_uppers", "counter", "openings")


def settings(params):
    """SETTINGS <- the run's preset <- the driver's params, checked. Raises LayoutError."""
    run = params.get("run", "kitchen")
    if run not in cat.RUNS:
        raise LayoutError("Unknown run '{}'. Known: {}.".format(run, ", ".join(cat.RUN_NAMES)))
    out = dict(cat.SETTINGS)
    out.update(cat.RUNS[run])
    for k in cat.SETTINGS:
        if params.get(k) is not None:
            out[k] = params[k]
    out["run"] = run
    for k, choices in _CHOICES.items():
        if out[k] not in choices:
            raise LayoutError("{} must be one of {}, not '{}'.".format(k.replace("_", " "), ", ".join(choices), out[k]))
    for k, (lo, hi) in _LENGTHS.items():
        out[k] = length(out[k], k.replace("_", " "), lo, hi)
    for k in _BOOLS:
        out[k] = bool(out[k])
    try:
        if float(out["count"]) != int(out["count"]):
            raise ValueError
        out["count"] = int(out["count"])
    except (TypeError, ValueError, OverflowError):
        raise LayoutError("The number of cabinets must be a whole number, not '{}'.".format(out["count"]))
    if not 0 <= out["count"] <= 200:
        raise LayoutError("The number of cabinets must be between 0 and 200.")
    try:
        if not 0 <= int(out["shelf_count"]) <= 20 or float(out["shelf_count"]) != int(out["shelf_count"]):
            raise ValueError
        out["shelf_count"] = int(out["shelf_count"])
    except (TypeError, ValueError, OverflowError):
        raise LayoutError("The number of shelves must be a whole number from 0 to 20, not '{}'.".format(out["shelf_count"]))
    for k, row in (("base_fill", cat.BASE), ("upper_fill", cat.UPPER)):
        if row not in cat.type_of(out[k]).rows:
            raise LayoutError("'{}' does not go in that row.".format(cat.label(out[k])))
    if not out["base"] and not out["uppers"]:
        raise LayoutError("This run has neither base nor wall cabinets.")
    if out["base"] and out["uppers"] and out["upper_bottom"] < out["base_height"] - EPS:
        raise LayoutError("The wall cabinets start at {}, below the top of the base cabinets ({}).".format(
            fmt(out["upper_bottom"]), fmt(out["base_height"])))
    return out


def length(v, what, lo=0.0, hi=1e9):
    if isinstance(v, bool):
        raise LayoutError("{}: '{}' is not a length.".format(what, v))
    try:
        x = round(units.parse_length(v), 4)
        if x != x or abs(x) == float("inf"):
            raise ValueError(v)
    except (TypeError, ValueError, ZeroDivisionError, AttributeError):
        raise LayoutError("{}: '{}' is not a length. Write 30, 30-1/2 or 2'-6.".format(what, v))
    if not (lo - EPS <= x <= hi + EPS):
        raise LayoutError("{} must be between {} and {}, not {}.".format(what, fmt(lo), fmt(hi), fmt(x)))
    return x


# -- the line ----------------------------------------------------------------------------------------
class Leg(object):
    """One straight part, left (0) to right (L) as seen from the front. X = right, F = out of the
    front (both unit vectors in plan)."""

    def __init__(self, index, p, q, start):
        self.index, self.P, self.Q, self.start = index, p, q, start
        self.L = math.hypot(q[0] - p[0], q[1] - p[1])
        self.X = ((q[0] - p[0]) / self.L, (q[1] - p[1]) / self.L)
        self.F = (self.X[1], -self.X[0])

    def pt(self, x, out=0.0):
        """Plan point x along the leg, `out` in front of the line."""
        return (self.P[0] + self.X[0] * x + self.F[0] * out, self.P[1] + self.X[1] * x + self.F[1] * out)

    def local(self, p):
        dx, dy = p[0] - self.P[0], p[1] - self.P[1]
        return dx * self.X[0] + dy * self.X[1], dx * self.F[0] + dy * self.F[1]


class Path(object):
    def __init__(self, points, side="right"):
        pts = []
        for p in points:
            p = (float(p[0]), float(p[1]))
            if not pts or math.hypot(p[0] - pts[-1][0], p[1] - pts[-1][1]) > 1e-3:
                pts.append(p)
        out = []
        for i, p in enumerate(pts):              # drop points on a straight line
            if 0 < i < len(pts) - 1:
                a, b = out[-1], pts[i + 1]
                cr = (p[0] - a[0]) * (b[1] - p[1]) - (p[1] - a[1]) * (b[0] - p[0])
                dt = (p[0] - a[0]) * (b[0] - p[0]) + (p[1] - a[1]) * (b[1] - p[1])
                if abs(cr) < 1e-6 * max(1.0, abs(dt)) and dt > 0:
                    continue
            out.append(p)
        if len(out) < 2:
            raise LayoutError("A run of cabinets needs a line with some length.")
        if math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) < 1e-3:
            raise LayoutError("A run of cabinets follows an open line; draw one run per side of a closed shape.")
        self.reversed = side == "left"
        if self.reversed:
            out.reverse()
        self.points = out
        self.legs, s = [], 0.0
        for i in range(len(out) - 1):
            leg = Leg(i, out[i], out[i + 1], s)
            self.legs.append(leg)
            s += leg.L
        self.L = s

    def to_path(self, at):
        return self.L - at if self.reversed else at

    to_drawn = to_path

    def leg_at(self, s):
        for leg in self.legs:
            if s <= leg.start + leg.L + EPS:
                return leg
        return self.legs[-1]

    def turn(self, i):
        """Degrees the path turns between legs i and i + 1: + = toward the front (an inside corner)."""
        a, b = self.legs[i].X, self.legs[i + 1].X
        return -math.degrees(math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1]))


# -- results ---------------------------------------------------------------------------------------
class Unit(object):
    """One cabinet, opening, filler or end panel: x0..x1 along its leg, z0..z1 above the floor."""

    def __init__(self, row, leg, x0, x1, type_, z0, z1, depth, piece=None):
        self.row, self.leg, self.x0, self.x1, self.type = row, leg, x0, x1, type_
        self.z0, self.z1, self.depth, self.piece = z0, z1, depth, piece
        self.index = -1

    @property
    def width(self):
        return self.x1 - self.x0

    @property
    def mid(self):
        return 0.5 * (self.x0 + self.x1)

    @property
    def strip(self):
        return self.type in cat.STRIPS

    @property
    def tall(self):
        return not self.strip and cat.type_of(self.type).tall

    @property
    def equal(self):
        """Its width comes from the equal division."""
        return not self.strip and (self.piece is None or self.piece["width"] is None)

    def __repr__(self):
        return "<{} {} leg {} {:.3f}..{:.3f}>".format(self.row, self.type, self.leg, self.x0, self.x1)


class Corner(object):
    """The corner between legs i and i + 1 of a row. kind susan | diagonal | blind | outside;
    size = how far it reaches along each leg from the vertex."""

    def __init__(self, row, i, kind, size, turn, z0, z1, depth):
        self.row, self.i, self.kind, self.size, self.turn = row, i, kind, size, turn
        self.z0, self.z1, self.depth = z0, z1, depth


class Run(object):
    def __init__(self, st, path):
        self.st, self.path = st, path
        self.units, self.corners, self.warnings = [], [], []

    def row(self, name):
        return [u for u in self.units if u.row == name]

    def cabinets(self, row=None):
        return [u for u in self.units if not u.strip and (row is None or u.row == row)]

    def at_drawn(self, u):
        """The unit's center along the line as drawn (what params["pieces"] stores)."""
        return round(self.path.to_drawn(self.path.legs[u.leg].start + u.mid), 4)

    def unit_at(self, s, row):
        """The cabinet of a row under a distance along the path (nearest one)."""
        best = None
        for u in self.cabinets(row):
            a = self.path.legs[u.leg].start + u.x0
            d = max(a - s, s - (a + u.width), 0.0)
            if best is None or d < best[0] - EPS:
                best = (d, u)
        return best[1] if best else None

    def equal_width(self, row=cat.BASE):
        """The shared width of a row's equal cabinets, or None when they differ (or there are none)."""
        ws = [u.width for u in self.row(row) if u.equal]
        return ws[0] if ws and max(ws) - min(ws) < 1.0 / 64 else None


# -- pieces ----------------------------------------------------------------------------------------
def pieces(params, path=None):
    """params["pieces"], checked: [{"id", "row", "type", "at", "width", "pin"}]."""
    out = []
    seen = set()
    for n, raw in enumerate(params.get("pieces") or []):
        if not isinstance(raw, dict):
            raise LayoutError("Piece {} cannot be read.".format(n + 1))
        t = cat.type_of(raw.get("type"))
        row = raw.get("row") or t.rows[0]
        if row not in t.rows:
            raise LayoutError("A {} does not go in the {} row.".format(t.label.lower(), "wall" if row == cat.UPPER else "bottom"))
        w = raw.get("width")
        if w is not None:
            w = length(w, t.label + " width", 1, 240)
        elif t.slot and t.width and not raw.get("equal"):
            w = float(t.width)
        pid = str(raw.get("id") or "p{}".format(n + 1))
        while pid in seen:
            pid += "'"
        seen.add(pid)
        out.append({"id": pid, "row": row, "type": t.key, "at": length(raw.get("at", 0), t.label + " position", -1e6, 1e6),
                    "width": w, "pin": bool(raw.get("pin")) and w is not None, "tall": t.tall})
    return out


# -- the equal division -----------------------------------------------------------------------------
class Span(object):
    """A clear stretch of a row between fixed things: pieces slide in it, equal cabinets fill it."""

    def __init__(self, leg, a, b, wall_a, wall_b):
        self.leg, self.a, self.b = leg, a, b
        self.wall_a, self.wall_b = wall_a, wall_b       # the span ends at an end of the leg
        self.fixed, self.types = [], []
        self.n = 0

    @property
    def free(self):
        return self.b - self.a - sum(p["width"] for p in self.fixed)

    def least(self):
        """Fewest equal cabinets: one per piece without a width."""
        return len(self.types)


def counts(spans, max_width, count=0):
    """How many equal cabinets each span gets, so that widths match as closely as possible over the
    whole row and none is wider than max_width (count > 0: that many in all, max_width ignored)."""
    live = [s for s in spans if s.free >= cat.MIN_CABINET - EPS or s.least()]
    for s in spans:
        s.n = 0
    if not live:
        return
    if count > 0:
        for s in live:
            s.n = max(1, s.least())
        while sum(s.n for s in live) < count:
            max(live, key=lambda s: s.free / s.n).n += 1
        return
    fewest = [max(s.least(), int(math.ceil(s.free / max_width - 1e-9)), 1) for s in live]
    best = None
    targets = set()
    for s, n in zip(live, fewest):
        targets.update(s.free / k for k in range(n, n + 4))
    for t in sorted(targets, reverse=True):
        ns = [max(n, int(math.ceil(s.free / t - 1e-9))) for s, n in zip(live, fewest)]
        ws = [s.free / n for s, n in zip(live, ns)]
        # one more cabinet has to bring the widths 5 inches closer; slivers cost extra
        score = (max(ws) - min(ws)) + 5.0 * sum(ns) + 3.0 * sum(n for w, n in zip(ws, ns) if w < 15.0 - EPS)
        if min(ws) >= min(cat.MIN_CABINET, min(s.free / n for s, n in zip(live, fewest))) - EPS and (
                best is None or score < best[0] - EPS):
            best = (score, ns)
    for s, n in zip(live, best[1]):
        s.n = n


def place(span, snap=0.0):
    """[(x0, x1, piece or None | "filler")] of a span, left to right."""
    n = span.n
    free = span.free
    fixed = sorted(span.fixed, key=lambda p: p["x"])
    out = []
    w = free / n if n else 0.0
    rest = 0.0 if n else free
    if n and snap > 0:
        w2 = math.floor(w / snap + 1e-9) * snap
        if w2 >= max(cat.MIN_CABINET, snap) - EPS:
            rest = free - n * w2
            w = w2
    lead = tail = 0.0
    if rest > EPS:
        if span.wall_a and not span.wall_b:
            lead = rest
        elif span.wall_b and not span.wall_a:
            tail = rest
        else:
            lead = tail = 0.5 * rest
    x = span.a
    if lead > EPS:
        out.append((x, x + lead, "filler"))
        x += lead
    # how many equal cabinets stand before each fixed piece: the joint nearest to where it wants to be
    k, before, used = 0, [], 0.0
    for p in fixed:
        want = (p["x"] - x - used - 0.5 * p["width"]) / w if w > EPS else 0
        k = min(max(int(math.floor(want + 0.5)), k), n)
        before.append(k)
        used += p["width"]
    cells = []
    j = 0
    for i in range(n + 1):
        while j < len(fixed) and before[j] == i:
            cells.append((x, x + fixed[j]["width"], fixed[j]))
            x += fixed[j]["width"]
            j += 1
        if i < n:
            cells.append((x, x + w, None))
            x += w
    # pieces without a width take the equal cabinet nearest to them
    open_ = [i for i, c in enumerate(cells) if c[2] is None]
    for p in sorted(span.types, key=lambda p: p["x"]):
        if not open_:
            break
        i = min(open_, key=lambda i: (abs(0.5 * (cells[i][0] + cells[i][1]) - p["x"]), i))
        open_.remove(i)
        cells[i] = (cells[i][0], cells[i][1], p)
    out += cells
    if tail > EPS:
        out.append((x, x + tail, "filler"))
    return out


def _spans(leg, lo, hi, blocks):
    """The clear stretches of lo..hi between blocks [(a, b)]."""
    out, x = [], lo
    for a, b in sorted(blocks):
        a, b = max(a, lo), min(b, hi)
        if b <= a + EPS:
            continue
        if a > x + EPS:
            out.append(Span(leg, x, a, x <= lo + EPS, False))
        x = max(x, b)
    if hi > x + EPS:
        out.append(Span(leg, x, hi, x <= lo + EPS, True))
    return out


def _nearest(spans, p, need):
    """The span holding a piece's position, else the nearest one it fits in."""
    fits = [s for s in spans if s.leg == p["leg"] and s.free >= need - EPS] or [s for s in spans if s.free >= need - EPS]
    if not fits:
        return None
    return min(fits, key=lambda s: (s.leg != p["leg"], max(s.a - p["x"], p["x"] - s.b, 0.0)))


def fill(ranges, blocks, todo, max_width, count, snap):
    """Divide a row. ranges {leg: (lo, hi)}, blocks {leg: [(a, b)]}, todo = pieces with "leg" and
    "x". Returns [(leg, x0, x1, piece | None | "filler")]."""
    out = []
    blocks = dict((k, list(v)) for k, v in blocks.items())
    # pinned pieces first: they stay where they are, as long as they clear each other and the ends
    for p in sorted([p for p in todo if p["pin"]], key=lambda p: (p["leg"], p["x"])):
        spans = []
        for leg, (lo, hi) in sorted(ranges.items()):
            spans += _spans(leg, lo, hi, blocks.get(leg, []))
        s = _nearest(spans, p, p["width"])
        if s is None:
            raise LayoutError(_no_room(p, spans))
        x0 = min(max(p["x"] - 0.5 * p["width"], s.a), s.b - p["width"])
        blocks.setdefault(s.leg, []).append((x0, x0 + p["width"]))
        out.append((s.leg, x0, x0 + p["width"], p))
    spans = []
    for leg, (lo, hi) in sorted(ranges.items()):
        spans += _spans(leg, lo, hi, blocks.get(leg, []))
    for p in sorted([p for p in todo if not p["pin"] and p["width"] is not None], key=lambda p: -p["width"]):
        s = _nearest(spans, p, p["width"])
        if s is None:
            raise LayoutError(_no_room(p, spans))
        s.fixed.append(p)
    for p in [p for p in todo if not p["pin"] and p["width"] is None]:
        s = _nearest(spans, p, cat.MIN_CABINET)
        if s is not None and s.free / (s.least() + 1) >= cat.MIN_CABINET - EPS:
            s.types.append(p)
    counts(spans, max_width, count)
    for s in spans:
        out += [(s.leg, a, b, p) for a, b, p in place(s, snap)]
    return sorted(out, key=lambda c: (c[0], c[1]))


def _no_room(p, spans):
    most = max([s.free for s in spans] or [0.0])
    return "No room for the {} ({} wide): the longest clear part of the run is {}.".format(
        cat.label(p["type"]).lower(), fmt(p["width"]), fmt(max(most, 0.0)))


# -- the whole run -----------------------------------------------------------------------------------
def _corners(run, row, depth, z0, z1, blind_only=False, boards=False):
    """Corners of a row; returns {leg: [from the left end, from the right end]} taken by them.
    boards = open shelves that run on around them."""
    st, path = run.st, run.path
    used = dict((leg.index, [0.0, 0.0]) for leg in path.legs)
    for i in range(len(path.legs) - 1):
        t = path.turn(i)
        if abs(t) > 135.5:
            raise LayoutError("The line turns {:.0f} degrees; cabinets go around corners up to 135.".format(abs(t)))
        if t < 0:
            run.corners.append(Corner(row, i, "shelf" if boards else "outside", 0.0, t, z0, z1, depth))
            continue
        meet = depth * math.tan(math.radians(0.5 * t))       # where the two front lines cross
        if boards:
            if meet > min(path.legs[i].L - used[i][0], path.legs[i + 1].L) + EPS:
                raise LayoutError("A leg of the run is too short for {} deep shelves around the corner.".format(fmt(depth)))
            run.corners.append(Corner(row, i, "shelf", meet, t, z0, z1, depth))
            used[i][1] += meet
            used[i + 1][0] += meet
            continue
        kind = "blind" if blind_only else st["corner"]
        size = depth + cat.CORNER_LEG
        if kind != "blind" and (not 60 <= t <= 120 or size - meet < 6):
            kind = "blind"
        room = min(path.legs[i].L - used[i][0], path.legs[i + 1].L)
        if kind != "blind" and size > room + EPS:
            kind = "blind"
            run.warnings.append("A leg of the run is too short for a {} corner cabinet; it is a blind corner.".format(fmt(size)))
        if kind == "blind":
            size = meet + (cat.BLIND_FILLER if t > 1 else 0.0)
            if size > room + EPS:
                raise LayoutError("A leg of the run is {} long, too short for {} deep cabinets around the corner.".format(
                    fmt(min(path.legs[i].L, path.legs[i + 1].L)), fmt(depth)))
        run.corners.append(Corner(row, i, kind, size, t, z0, z1, depth))
        used[i][1] += size
        used[i + 1][0] += size
    return used


def _ends(run, ranges, row, z0, z1, depth):
    """Fillers and panels at the two ends of the run."""
    st = run.st
    for which, li in (("left_end", 0), ("right_end", len(run.path.legs) - 1)):
        w = {"panel": cat.END_PANEL, "filler": cat.END_FILLER}.get(st[which], 0.0)
        lo, hi = ranges[li]
        if w <= 0 or hi - lo < w + cat.MIN_CABINET:
            continue
        a, b = (lo, lo + w) if which == "left_end" else (hi - w, hi)
        run.units.append(Unit(row, li, a, b, st[which], z0, z1, depth))
        ranges[li] = (b, hi) if which == "left_end" else (lo, a)


def _z(st, p):
    """(z0, z1, depth) of a bottom-row cabinet."""
    tall = cat.type_of(p).tall
    return 0.0, (st["tall_height"] if tall else st["base_height"]), st["base_depth"]


def solve(points, params, openings=()):
    """The run. points = the line as drawn (inches), openings = [(x0, y0, x1, y1, z0, z1)] windows and
    doors near it (plan ends, sill and head above the run's floor). Raises LayoutError."""
    st = settings(params)
    path = Path(points, st["side"])
    if path.L < cat.MIN_CABINET:
        raise LayoutError("A run of cabinets is at least {} long.".format(fmt(cat.MIN_CABINET)))
    run = Run(st, path)
    all_pieces = pieces(params, path)
    for p in all_pieces:
        s = min(max(path.to_path(p["at"]), 0.0), path.L)
        leg = path.leg_at(s)
        p["leg"], p["x"] = leg.index, s - leg.start
    windows = _openings(path, openings) if st["openings"] else []
    talls = []
    if st["base"]:
        z0, z1, depth = _z(st, st["base_fill"])
        used = _corners(run, cat.BASE, depth, z0, z1, cat.type_of(st["base_fill"]).tall,
                        cat.type_of(st["base_fill"]).boards)
        ranges = dict((leg.index, (used[leg.index][0], leg.L - used[leg.index][1])) for leg in path.legs)
        if not cat.type_of(st["base_fill"]).boards:          # boards end where they end
            _ends(run, ranges, cat.BASE, z0, z1, depth)
        blocks = {}
        for li, a, b, w0, w1 in windows:
            if w0 < 3.0 and w1 > 12.0:                       # a door: nothing stands in front of it
                blocks.setdefault(li, []).append((a - cat.OPENING_MARGIN, b + cat.OPENING_MARGIN))
            elif w0 < st["base_height"] - EPS:
                run.warnings.append("A window sill at {} is below the top of the base cabinets.".format(fmt(w0)))
        for li, a, b, p in fill(ranges, blocks, [p for p in all_pieces if p["row"] == cat.BASE], st["max_width"],
                                st["count"], st["snap"]):
            _add(run, cat.BASE, li, a, b, p, st["base_fill"], lambda t: _z(st, t))
        talls = [u for u in run.units if u.tall]
    if st["uppers"]:
        z0, z1, depth = st["upper_bottom"], st["upper_bottom"] + st["upper_height"], st["upper_depth"]
        used = _corners(run, cat.UPPER, depth, z0, z1, False, cat.type_of(st["upper_fill"]).boards)
        blocks = {}
        for u in talls:
            blocks.setdefault(u.leg, []).append((u.x0, u.x1))
            for c in list(run.corners):                       # a tall cabinet next to the corner fills it
                if c.row == cat.UPPER and c.i in (u.leg, u.leg - 1):
                    leg = path.legs[u.leg]
                    at_end = c.i == u.leg and u.x1 > leg.L - used[u.leg][1] + EPS
                    at_start = c.i == u.leg - 1 and u.x0 < used[u.leg][0] - EPS
                    if at_end or at_start:
                        run.corners.remove(c)
                        used[c.i][1] = used[c.i + 1][0] = 0.0
                        other = c.i + 1 if at_end else c.i
                        o = path.legs[other]
                        blocks.setdefault(other, []).append((0.0, u.depth) if at_end else (o.L - u.depth, o.L))
        ranges = dict((leg.index, (used[leg.index][0], leg.L - used[leg.index][1])) for leg in path.legs)
        if not cat.type_of(st["upper_fill"]).boards:
            _ends(run, ranges, cat.UPPER, z0, z1, depth)
        for li, a, b, w0, w1 in windows:
            if w0 < z1 - EPS and w1 > z0 + EPS:
                blocks.setdefault(li, []).append((a - cat.OPENING_MARGIN, b + cat.OPENING_MARGIN))
        todo = [p for p in all_pieces if p["row"] == cat.UPPER]
        todo += _hoods(run, todo, blocks)
        if st["align_uppers"]:
            cells = _aligned(run, ranges, blocks, todo, st)
        else:
            cells = fill(ranges, blocks, todo, st["max_width"], 0 if st["base"] else st["count"], st["snap"])
        for li, a, b, p in cells:
            _add(run, cat.UPPER, li, a, b, p, st["upper_fill"], lambda t: (z0, z1, depth))
    _one_board(run)
    run.units.sort(key=lambda u: (u.row, u.leg, u.x0))
    for i, u in enumerate(run.units):
        u.index = i
    _notes(run)
    return run


def _one_board(run):
    """Neighboring floating shelves are one board, unless the user set a number of bays."""
    st = run.st
    if st["align_uppers"] or (st["count"] and not st["base"]):
        return
    plain = sorted((u for u in run.units if u.type == "floating" and u.piece is None), key=lambda u: (u.leg, u.x0))
    last = None
    for u in plain:
        if last is not None and last.leg == u.leg and abs(last.x1 - u.x0) < 1e-4:
            last.x1 = u.x1
            run.units.remove(u)
        else:
            last = u


def _add(run, row, li, a, b, p, fill_type, dims):
    if p == "filler":
        if cat.type_of(fill_type).boards:
            return
        t, piece = "filler", None
        z0, z1, d = dims(fill_type)
    else:
        t, piece = (p["type"], p) if p else (fill_type, None)
        z0, z1, d = dims(t)
    run.units.append(Unit(row, li, a, b, t, z0, z1, d, piece))


def _hoods(run, todo, blocks):
    """Wall cabinets leave the width of a range or cooktop open for its hood, unless the user
    placed something there."""
    out = []
    for u in run.units:
        if u.row != cat.BASE or u.type not in ("range", "cooktop"):
            continue
        if any(p["leg"] == u.leg and u.x0 - EPS <= p["x"] <= u.x1 + EPS for p in todo):
            continue
        if any(a < u.x1 - EPS and b > u.x0 + EPS for a, b in blocks.get(u.leg, [])):
            continue
        out.append({"id": "hood of " + (u.piece["id"] if u.piece else "?"), "row": cat.UPPER, "type": "hood", "at": None,
                    "width": u.width, "pin": True, "tall": False, "leg": u.leg, "x": u.mid, "auto": True})
    return out


def _aligned(run, ranges, blocks, todo, st):
    """Wall cabinets on the joints of the bottom row: its joints cut every clear stretch."""
    fixed = [p for p in todo if p["width"] is not None]
    for p in fixed:
        p["pin"] = True
    cells = []
    joints = {}
    for u in run.row(cat.BASE):
        joints.setdefault(u.leg, set()).update((round(u.x0, 6), round(u.x1, 6)))
    for li, a, b, p in fill(ranges, blocks, fixed, 1e9, 0, 0):
        if p:
            cells.append((li, a, b, p))
            continue
        xs = [a] + [x for x in sorted(joints.get(li, ())) if a + cat.MIN_CABINET < x < b - cat.MIN_CABINET] + [b]
        cells += [(li, x0, x1, None) for x0, x1 in zip(xs, xs[1:])]
    for p in [p for p in todo if p["width"] is None]:
        open_ = [i for i, c in enumerate(cells) if c[3] is None and c[0] == p["leg"]]
        if open_:
            i = min(open_, key=lambda i: abs(0.5 * (cells[i][1] + cells[i][2]) - p["x"]))
            cells[i] = cells[i][:3] + (p,)
    return cells


def _openings(path, openings, reach=18.0):
    """[(leg, x0, x1, z0, z1)] of the windows and doors in the wall behind each leg."""
    out = []
    for x0, y0, x1, y1, z0, z1 in openings:
        for leg in path.legs:
            (a, oa), (b, ob) = leg.local((x0, y0)), leg.local((x1, y1))
            if max(abs(oa), abs(ob)) > reach or abs(oa - ob) > 0.1 * abs(a - b) + 0.5:
                continue
            a, b = min(a, b), max(a, b)
            if b > EPS and a < leg.L - EPS:
                out.append((leg.index, a, b, z0, z1))
    return out


def _notes(run):
    for u in run.units:
        if u.equal and u.width < cat.MIN_CABINET - EPS:
            run.warnings.append("A cabinet is only {} wide.".format(fmt(u.width)))
            break
    st = run.st
    for row, least in ((cat.BASE, st["base"]), (cat.UPPER, st["uppers"])):
        if least and not run.cabinets(row) and not any(c.row == row for c in run.corners):
            run.warnings.append("No room for {} cabinets.".format("wall" if row == cat.UPPER else "base"))


def describe(run):
    """One line: 12'-0" run: 3 cabinets at 28", 1 range opening ..."""
    st = run.st
    bits = []
    for row, name in ((cat.BASE, ""), (cat.UPPER, " above")):
        eq = [u for u in run.row(row) if u.equal]
        if eq:
            w = run.equal_width(row)
            ws = fmt(w) if w is not None else "{} to {}".format(fmt(min(u.width for u in eq)), fmt(max(u.width for u in eq)))
            if all(cat.type_of(u.type).boards for u in eq):
                what = cat.label(eq[0].type).lower()
                bits.append("{}, {}".format(what, ws) if len(eq) == 1 else "{}, {} bays at {}".format(what, len(eq), ws))
            else:
                bits.append("{} equal at {}{}".format(len(eq), ws, name))
        named = {}
        for u in run.row(row):
            if u.piece is not None and u.piece["width"] is not None and not u.piece.get("auto"):
                named[u.type] = named.get(u.type, 0) + 1
        bits += ["{} {}{}".format(n, cat.label(t).lower(), name) for t, n in sorted(named.items())]
    return "{} {} run: {}".format(fmt(run.path.L), st["run"], ", ".join(bits) or "corner only")
