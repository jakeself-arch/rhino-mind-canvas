"""Cabinets as light solids. Plain Python, inches: this module decides what a cabinet looks like;
build.py only turns its solids into Rhino blocks.

A solid is a tuple:
    ("box", x0, x1, y0, y1, z0, z1)
    ("prism", axis, loops, a, b)     closed loops (the first is the outline, the others holes) in the
                                     plane across the axis, from a to b along it. Loop points are
                                     (y, z) for axis x, (x, z) for y, (x, y) for z
    ("cyl", (x, y, z), (x, y, z), r)
    ("poly", points, faces)          a closed faceted solid

A cabinet's own coordinates: x = 0 at its left side seen from the front, y = 0 at the wall and
negative toward the room, z above the floor. `groups` maps a role (body, front, toe, pull, glass,
inside, counter, crown) to its solids; the style says which material each role gets.
No joinery, hinges or drawer boxes: only what shows.
"""

import math

from . import catalog as cat

FRONT_T = 0.75           # door and drawer front thickness
PANEL_T = 0.25           # a framed door's panel
RECESS = 0.375           # ... set back from the frame's face
FRAME = 1.5              # face frame stiles and rails
GAP = 0.125              # between two fronts
INSET_GAP = 3.0 / 32
OVERLAP = 0.5            # traditional overlay onto the frame, each side
OVERLAP_TB = 0.375       # ... top and bottom
SHEET = 0.75             # sides and shelves that show (open and glass cabinets)
DRAWER_TOP = 6.0         # height of a top drawer front
CROWN_OUT = 0.6          # a crown's projection / height


def box(x0, x1, y0, y1, z0, z1):
    return ("box", min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1), min(z0, z1), max(z0, z1))


def rect(a0, a1, b0, b1):
    return [(a0, b0), (a1, b0), (a1, b1), (a0, b1)]


def ring(x0, x1, z0, z1, t, y0, y1, tz=None):
    """A rectangular frame, t wide, facing the room."""
    tz = t if tz is None else tz
    return ("prism", "y", [rect(x0, x1, z0, z1), rect(x0 + t, x1 - t, z0 + tz, z1 - tz)], y0, y1)


class Groups(dict):
    def add(self, role, *solids):
        self.setdefault(role, []).extend(s for s in solids if s is not None)


class Front(object):
    """A door or drawer front: x0..x1, z0..z1 seen from the front. kind door | drawer | false;
    hinge left | right for doors; high = its pull sits at the bottom (wall cabinets)."""

    def __init__(self, kind, x0, x1, z0, z1, hinge=None, high=False, glass=False):
        self.kind, self.x0, self.x1, self.z0, self.z1 = kind, x0, x1, z0, z1
        self.hinge, self.high, self.glass = hinge, high, glass

    @property
    def w(self):
        return self.x1 - self.x0

    @property
    def h(self):
        return self.z1 - self.z0


# -- which fronts a cabinet has -----------------------------------------------------------------------
def rows_of(type_, height):
    """The fronts of a cabinet, top down: [(kind, height or None = an equal share of the rest)]."""
    top = min(DRAWER_TOP, 0.4 * height)
    if type_ in ("door_drawer", "trash"):
        return [("drawer", top), ("doors" if type_ == "door_drawer" else "pullout", None)]
    if type_ == "sink":
        return [("false", top), ("doors", None)]
    if type_ == "cooktop":
        return [("false", top), ("drawer", None), ("drawer", None)]
    if type_ == "drawers":
        return [("drawer", top), ("drawer", None), ("drawer", None)]
    if type_ == "drawers_4":
        return [("drawer", None)] * 4
    if type_ == "drawer":
        return [("drawer", None)]
    if type_ in ("doors", "glass"):
        return [("doors", None)]
    return []


def openings(type_, x0, x1, z0, z1, style, framed):
    """The cabinet's front openings, top down: [(kind, x0, x1, z0, z1)] with the face frame (or the
    gaps of a full overlay) already taken off."""
    rows = rows_of(type_, z1 - z0)
    if not rows:
        return []
    if framed:
        a, b, lo, hi, mid = x0 + FRAME, x1 - FRAME, z0 + FRAME, z1 - FRAME, FRAME
    else:
        a, b, lo, hi, mid = x0 + 0.5 * GAP, x1 - 0.5 * GAP, z0, z1 - GAP, GAP
    given = sum(h for k, h in rows if h is not None)
    # a height given for a row is the front's own; in a face frame it covers part of the rails
    given -= 2 * OVERLAP_TB * sum(1 for k, h in rows if h is not None) if framed else 0.0
    share = [1 for k, h in rows if h is None]
    each = (hi - lo - mid * (len(rows) - 1) - given) / max(1, len(share))
    out, z = [], hi
    for kind, h in rows:
        hh = each if h is None else (h - (2 * OVERLAP_TB if framed else 0.0))
        out.append((kind, a, b, z - hh, z))
        z -= hh + mid
    return out


def fronts(type_, x0, x1, z0, z1, style, high=False):
    """([Front], framed openings) of a cabinet between x0..x1 and z0..z1."""
    framed = style["overlay"] in ("traditional", "inset")
    holes = openings(type_, x0, x1, z0, z1, style, framed)
    if min([min(b - a, d - c) for k, a, b, c, d in holes] or [1.0]) < 1.0:
        return [], []
    out = []
    pair_gap = GAP
    for kind, a, b, c, d in holes:
        if style["overlay"] == "traditional":
            a, b, c, d = a - OVERLAP, b + OVERLAP, c - OVERLAP_TB, d + OVERLAP_TB
        elif style["overlay"] == "inset":
            a, b, c, d = a + INSET_GAP, b - INSET_GAP, c + INSET_GAP, d - INSET_GAP
        if kind == "doors":
            glass = type_ == "glass"
            if x1 - x0 > cat.PAIR_OVER + 1e-6:
                m = 0.5 * (a + b)
                out.append(Front("door", a, m - 0.5 * pair_gap, c, d, "left", high, glass))
                out.append(Front("door", m + 0.5 * pair_gap, b, c, d, "right", high, glass))
            else:
                out.append(Front("door", a, b, c, d, "left", high, glass))
        elif kind == "pullout":
            out.append(Front("pullout", a, b, c, d))
        else:
            out.append(Front(kind, a, b, c, d))
    return out, holes if framed else []


# -- one front ------------------------------------------------------------------------------------------
def panel(f, style, y, lod="detail"):
    """Solids of a front with its back at y, by role ("front", "glass")."""
    g = Groups()
    x0, x1, z0, z1 = f.x0, f.x1, f.z0, f.z1
    y1 = y - FRONT_T                                   # the face toward the room
    look = style["front"]
    if f.kind != "door" and f.kind != "pullout" and style["drawer_front"] == "slab":
        look = "slab"
    rail = style["rail"]
    if f.glass:
        r = rail if look != "slab" else 0.75
        g.add("front", ring(x0, x1, z0, z1, min(r, 0.3 * f.w, 0.3 * f.h), y1, y))
        r = min(r, 0.3 * f.w, 0.3 * f.h)
        g.add("glass", box(x0 + r, x1 - r, y - 0.5, y - 0.375, z0 + r, z1 - r))
        return g
    if look == "slab" or lod == "schematic" or f.w < 2 * rail + 1.5 or f.h < 2 * rail + 1.0:
        g.add("front", box(x0, x1, y1, y, z0, z1))
        return g
    a, b, c, d = x0 + rail, x1 - rail, z0 + rail, z1 - rail
    g.add("front", ring(x0, x1, z0, z1, rail, y1, y))
    yp = y1 + RECESS                                   # the panel's face
    if look in ("shaker", "slim_shaker") or lod == "design" or f.kind in ("drawer", "false") and look in ("beadboard", "louver"):
        g.add("front", box(a, b, yp, yp + PANEL_T, c, d))
    elif look == "beaded":
        g.add("front", box(a, b, yp, yp + PANEL_T, c, d))
        if b - a > 1.5 and d - c > 1.5:
            g.add("front", ring(a, b, c, d, 0.375, y1 + 0.125, yp))
    elif look == "raised":
        g.add("front", _raised(a, b, c, d, y1 + 0.0625, yp + 0.125, yp + 0.125 + PANEL_T))
    elif look == "beadboard":
        g.add("front", _boards(a, b, c, d, yp, yp + PANEL_T))
    elif look == "louver":
        n = max(1, int(round((d - c) / 1.75)))
        p = (d - c) / n
        for i in range(n):
            z = c + i * p
            g.add("front", ("prism", "x", [[(y1 + 0.1, z + 0.02), (y1 + 0.35, z + 0.02), (y - 0.1, z + p - 0.02),
                                            (y - 0.35, z + p - 0.02)]], a, b))
    return g


def _raised(x0, x1, z0, z1, y_field, y_edge, y_back):
    """A raised panel: its field stands out to y_field, beveled down to y_edge around it."""
    b = min(1.25, 0.25 * (x1 - x0), 0.25 * (z1 - z0))
    if b < 0.2:
        return box(x0, x1, y_edge, y_back, z0, z1)
    P = []
    for y, i in ((y_back, 0.0), (y_edge, 0.0), (y_field, b)):
        P += [(x0 + i, y, z0 + i), (x1 - i, y, z0 + i), (x1 - i, y, z1 - i), (x0 + i, y, z1 - i)]
    F = [(3, 2, 1, 0), (8, 9, 10, 11)]
    for k in (0, 4):
        for i in range(4):
            j = (i + 1) % 4
            F.append((k + i, k + j, k + 4 + j, k + 4 + i))
    return ("poly", P, F)


def _boards(x0, x1, z0, z1, y_face, y_back):
    """A beadboard panel: one solid whose face has a groove every 2 inches or so."""
    n = max(2, int(round((x1 - x0) / 2.0)))
    w, g, d = (x1 - x0) / n, 0.0625, 0.125
    pts = [(x0, y_back), (x0, y_face)]
    for i in range(1, n):
        x = x0 + i * w
        pts += [(x - g, y_face), (x, y_face + d), (x + g, y_face)]
    pts += [(x1, y_face), (x1, y_back)]
    return ("prism", "z", [pts], z0, z1)


def pull(f, style, y):
    """Hardware on a front whose face is at y."""
    kind = style["pull"]
    if kind == "none" or f.kind == "false":
        return []
    xm = 0.5 * (f.x0 + f.x1)
    drawer = f.kind in ("drawer", "pullout")
    L = min(style["pull_length"], 0.75 * (f.w if drawer else f.h))
    if L < 1:
        return []
    rail = style["rail"] if style["front"] != "slab" else 2.25
    side = max(1.0, min(0.5 * rail, 1.5))
    if drawer:
        zc = 0.5 * (f.z0 + f.z1) if f.h < 9 else f.z1 - max(1.5, 0.5 * rail)
        xs = [xm] if f.w <= 36 else [f.x0 + 0.25 * f.w, f.x1 - 0.25 * f.w]
        centers = [(x, zc) for x in xs]
    else:
        x = f.x1 - side if f.hinge == "left" else f.x0 + side
        reach = 0.5 * L if kind == "bar" else 0.0
        zc = f.z0 + 2.5 + reach if f.high else f.z1 - 2.5 - reach
        centers = [(x, zc)]
    out = []
    for x, z in centers:
        if kind == "edge":
            top = f.z0 if (f.high and not drawer) else f.z1
            w = min(L, 0.6 * f.w)
            xc = x if drawer else (f.x1 - 0.5 * w - 0.5 if f.hinge == "left" else f.x0 + 0.5 * w + 0.5)
            s = -1.0 if (f.high and not drawer) else 1.0
            out.append(box(xc - 0.5 * w, xc + 0.5 * w, y - 0.75, y, top - 0.09 * s, top + 0.03 * s))
            out.append(box(xc - 0.5 * w, xc + 0.5 * w, y - 0.75, y - 0.65, top - 0.6 * s, top - 0.09 * s))
        elif kind == "knob" or (kind == "cup" and not drawer):
            out.append(("cyl", (x, y, z), (x, y - 0.6, z), 0.25))
            out.append(("cyl", (x, y - 0.6, z), (x, y - 1.0, z), 0.6))
        elif kind == "cup":
            w = min(L, 0.7 * f.w)
            arc = [(y - 1.0 * math.cos(t), z + 0.9 * math.sin(t)) for t in [math.radians(a) for a in range(0, 91, 15)]]
            inner = [(y - 0.88 * math.cos(t), z + 0.78 * math.sin(t)) for t in [math.radians(a) for a in range(90, -1, -15)]]
            out.append(("prism", "x", [arc + inner], x - 0.5 * w, x + 0.5 * w))
            for xe in (x - 0.5 * w, x + 0.5 * w - 0.1):
                out.append(("prism", "x", [[(y, z)] + arc], xe, xe + 0.1))
        else:
            h = 0.5 * L
            post = max(0.3, h - 0.75)
            if drawer:
                out.append(box(x - h, x + h, y - 1.25, y - 0.85, z - 0.2, z + 0.2))
                out += [box(x + s * post - 0.15, x + s * post + 0.15, y - 0.85, y, z - 0.15, z + 0.15) for s in (-1, 1)]
            else:
                out.append(box(x - 0.2, x + 0.2, y - 1.25, y - 0.85, z - h, z + h))
                out += [box(x - 0.15, x + 0.15, y - 0.85, y, z + s * post - 0.15, z + s * post + 0.15) for s in (-1, 1)]
    return out


# -- a whole cabinet ------------------------------------------------------------------------------------------
def _closed(g, type_, w, d, z0, z1, style, lod, high=False, x0=0.0):
    """A closed cabinet body with its fronts."""
    x1 = x0 + w
    if lod == "schematic":
        g.add("body", box(x0, x1, -d - FRONT_T, 0, z0, z1))
        return
    fr, holes = fronts(type_, x0, x1, z0, z1, style, high)
    framed = bool(holes)
    if type_ == "glass":
        shelves(g, w, d - (FRONT_T if framed else 0.0), z0, z1, x0)
    else:
        g.add("body", box(x0, x1, -d + (FRONT_T if framed else 0.0), 0, z0, z1))
    y = -d
    if framed:
        g.add("body", ("prism", "y", [rect(x0, x1, z0, z1)] + [rect(a, b, c, e) for k, a, b, c, e in holes], -d, -d + FRONT_T))
        y = -d if style["overlay"] == "traditional" else -d + FRONT_T
    for f in fr:
        for role, solids in panel(f, style, y, lod).items():
            g.add(role, *solids)
        if lod == "detail":
            g.add("pull", *pull(f, style, y - FRONT_T))


def shelf_count(h, spacing=12.0, count=0):
    """Shelves inside an open box of height h (its bottom is not counted)."""
    n = count - 1 if count else int(round(h / spacing)) - 1
    return max(0, min(n, int(h / 3.0) - 1))


def shelves(g, w, d, z0, z1, x0=0.0, spacing=12.0, count=0):
    """An open box with shelves: sides, top and bottom as one frame, a back, shelves about every foot (or count of them)."""
    x1 = x0 + w
    if w < 2 * SHEET + 1 or z1 - z0 < 2 * SHEET + 1:
        g.add("body", box(x0, x1, -d, 0, z0, z1))
        return
    g.add("body", ring(x0, x1, z0, z1, SHEET, -d, 0))
    a, b = x0 + SHEET, x1 - SHEET
    g.add("inside", box(a, b, -0.25, 0, z0 + SHEET, z1 - SHEET))
    n = shelf_count(z1 - z0, spacing, count)
    for i in range(1, n + 1):
        z = z0 + (z1 - z0) * i / (n + 1.0)
        g.add("inside", box(a, b, -d + 0.25, -0.25, z - 0.5 * SHEET, z + 0.5 * SHEET))


def face(style):
    """How far the finished front stands before a cabinet's depth."""
    return 0.0 if style["overlay"] == "inset" else FRONT_T


def toe_height(style, z0):
    return style["toe_height"] if z0 < 1e-6 else 0.0


def _toe(g, x0, x1, d, style, legs=True):
    h = style["toe_height"]
    if h <= 0 or style["toe"] == "floating":
        return
    if style["toe"] == "legs":
        for x in ((x0 + 0.75, x0 + 2.75), (x1 - 2.75, x1 - 0.75)):
            for y in ((-d + 0.25, -d + 2.25), (-2.5, -0.5)):
                if x[1] - x[0] > 0 and x1 - x0 > 6:
                    g.add("body", box(x[0], x[1], y[0], y[1], 0, h))
        return
    if style["toe"] == "plinth":
        g.add("toe", box(x0, x1, -d - FRONT_T, 0, 0, h))
    else:
        g.add("toe", box(x0, x1, -d + min(style["toe_setback"], 0.5 * d), 0, 0, h))


# Heights inside the tall cabinets with an opening (the opening's own size, published widths / heights
# in docs/CABINETS.md): a 36 x 72 refrigerator opening, a 30 double wall oven about 51 high over a
# drawer.
FRIDGE_H = 72.0
OVEN_Z = (14.0, 65.0)
HOOD_Z = 66.0            # hood 30 above a 36 high counter


def slot_heights(u, st, style):
    """(bottom, top) of the opening a cabinet leaves for its fixture."""
    toe = toe_height(style, u.z0)
    if u.type == "range":
        return 0.0, st["base_height"] + style["counter_thickness"]
    if u.type in ("dishwasher", "undercounter"):
        return 0.0, u.z1
    if u.type == "fridge":
        return 0.0, min(FRIDGE_H, u.z1)
    if u.type == "oven":
        return min(OVEN_Z[0], 0.4 * u.z1), min(OVEN_Z[1], u.z1 - 0.5)
    if u.type == "hood":
        return min(max(HOOD_Z, u.z0), u.z1), u.z1
    return toe, u.z1


def slot_sides(u):
    """(left, right) of the opening across the cabinet."""
    w = u.width
    if u.type == "fridge":
        return SHEET, w - SHEET
    if u.type == "oven":
        return FRAME, w - FRAME
    return 0.0, w


def cabinet(u, st, style, lod=None):
    """Groups of one unit in its own coordinates. Slots stay empty (fixtures.py fills them)."""
    from . import shelving
    g = Groups()
    lod = lod or st["lod"]
    w, d, z0, z1 = u.width, u.depth, u.z0, u.z1
    t = u.type
    toe = toe_height(style, z0)
    if t in ("range", "dishwasher", "undercounter", "hood", "gap", "knee") or not u.strip and cat.type_of(t).boards:
        return g                                       # boards: shelving.boards, for the whole run
    if u.strip:
        if u.row == cat.BASE and toe and style["toe"] not in ("floating", "legs") and t == "filler":
            _toe(g, 0, w, d, style)
        g.add("front" if t == "filler" else "body", box(0, w, -d - FRONT_T, -d if t == "filler" else 0,
                                                        toe if t == "filler" else z0, z1))
        if t == "filler":
            g.add("body", box(0, w, -d, 0, toe, z1))
        return g
    if t == "fridge":
        for a, b in ((0, SHEET), (w - SHEET, w)):
            g.add("body", box(a, b, -d - FRONT_T, 0, 0, z1))
        lo, _ = slot_heights(u, st, style)
        top = _
        if z1 - top >= cat.MIN_CABINET:
            _closed(g, "doors", w - 2 * SHEET, d, top, z1, style, lod, True, SHEET)
        return g
    if toe and t != "legs":
        _toe(g, 0, w, d, style)
    if t == "open" or t == "tall_open":
        shelves(g, w, d, z0 + toe, z1, 0.0, 12.0, st["shelf_count"])
    elif t in shelving.SHELF_CABINETS:
        shelving.unit(g, u, st, style, lod)
    elif t == "pantry":
        split = st["upper_bottom"] if z1 - st["upper_bottom"] >= 15 and st["upper_bottom"] - toe >= 24 else None
        if split is None:
            _closed(g, "doors", w, d, toe, z1, style, lod)
        else:
            _closed(g, "doors", w, d, toe, split, style, lod)
            _closed(g, "doors", w, d, split, z1, style, lod, True)
    elif t == "oven":
        a, b = slot_heights(u, st, style)
        _closed(g, "drawer", w, d, toe, a, style, lod)
        for x0, x1 in ((0, FRAME), (w - FRAME, w)):
            g.add("body", box(x0, x1, -d - FRONT_T, 0, a, b))
        g.add("inside", box(FRAME, w - FRAME, -1.0, 0, a, b))
        if z1 - b >= cat.MIN_CABINET:
            _closed(g, "doors", w, d, b, z1, style, lod, True)
        else:
            g.add("body", box(0, w, -d - FRONT_T, 0, b, z1))
    else:
        _closed(g, t, w, d, z0 + toe, z1, style, lod, u.row == cat.UPPER)
    return g


# -- corners ------------------------------------------------------------------------------------------------------
def meet(p, d, q, e):
    """Where two plan lines (point, direction) cross."""
    cr = d[0] * e[1] - d[1] * e[0]
    if abs(cr) < 1e-9:
        return None
    s = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / cr
    return (p[0] + d[0] * s, p[1] + d[1] * s)


def corner_outline(path, c, out):
    """Plan outline of a corner cabinet whose fronts stand `out` in front of the line (world inches)."""
    a, b = path.legs[c.i], path.legs[c.i + 1]
    V = a.Q
    if c.kind == "outside":
        W = meet(a.pt(a.L, out), a.X, b.pt(0, out), b.X) or a.pt(a.L, out)
        return [V, a.pt(a.L, out), W, b.pt(0, out)]
    A, B = a.pt(a.L - c.size, out), b.pt(c.size, out)
    pts = [V, a.pt(a.L - c.size), A]
    if c.kind != "diagonal":
        W = meet(a.pt(a.L, out), a.X, b.pt(0, out), b.X)
        if W is not None:
            pts.append(W)
    return pts + [B, b.pt(c.size)]


class Placed(object):
    """Groups standing at a plan point with a direction (X = right seen from the front)."""

    def __init__(self, groups, origin, X, label, index=None, row=None, type_=None):
        self.groups, self.origin, self.X = groups, origin, X
        self.label, self.index, self.row, self.type = label, index, row, type_


def _to_local(pts, origin, X):
    Y = (-X[1], X[0])
    return [((p[0] - origin[0]) * X[0] + (p[1] - origin[1]) * X[1],
             (p[0] - origin[0]) * Y[0] + (p[1] - origin[1]) * Y[1]) for p in pts]


def ccw(pts):
    a = sum(pts[i - 1][0] * pts[i][1] - pts[i][0] * pts[i - 1][1] for i in range(len(pts)))
    return pts if a > 0 else list(reversed(pts))


def corner(run, c, style):
    """[Placed] of a corner: its body and toe, and its doors on the faces that show."""
    path, lod = run.path, run.st["lod"]
    a, b = path.legs[c.i], path.legs[c.i + 1]
    V = a.Q
    toe = toe_height(style, c.z0)
    d = c.depth
    framed = style["overlay"] != "full"
    g = Groups()
    loc = lambda pts: ccw(_to_local(pts, V, a.X))
    skin = FRONT_T if lod == "schematic" or c.kind in ("outside", "blind") else 0.0
    out = [Placed(g, V, a.X, "corner", None, c.row, c.kind)]
    g.add("body", ("prism", "z", [loc(corner_outline(path, c, d + skin))], c.z0 + toe, c.z1))
    if toe and style["toe"] in ("recessed", "plinth"):
        back = min(style["toe_setback"], 0.5 * d) if style["toe"] == "recessed" else -FRONT_T
        g.add("toe", ("prism", "z", [loc(corner_outline(path, c, d - back))], 0, toe))
    if c.kind in ("outside", "blind") or lod == "schematic":
        return out
    high = c.row == cat.UPPER
    split = [(c.z0 + toe, c.z1)]
    if c.kind == "diagonal":
        A, B = a.pt(a.L - c.size, d), b.pt(c.size, d)
        faces = [(A, B, None)]
    else:
        W = meet(a.pt(a.L, d), a.X, b.pt(0, d), b.X)
        faces = [(a.pt(a.L - c.size, d), W, "left"), (W, b.pt(c.size, d), "right")]
    for P, Q, hinge in faces:
        w = math.hypot(Q[0] - P[0], Q[1] - P[1])
        X = ((Q[0] - P[0]) / w, (Q[1] - P[1]) / w)
        fg = Groups()
        for lo, hi in split:
            # two doors of an L-shaped corner meet at its inside corner: keep their thickness clear
            x0 = 0.5 * GAP if hinge != "right" else FRONT_T + GAP
            x1 = w - 0.5 * GAP if hinge != "left" else w - FRONT_T - GAP
            if hinge is None:
                x0, x1 = x0 + 0.5, x1 - 0.5
            f = Front("door", x0, x1, lo + (0.5 if framed else 0), hi - (0.5 if framed else GAP), hinge or "left", high)
            if f.w < 2:
                continue
            for role, solids in panel(f, style, 0.0, lod).items():
                fg.add(role, *solids)
            if lod == "detail" and hinge != "right":
                p = Front(f.kind, f.x0, f.x1, f.z0, f.z1, "right" if hinge == "left" else "left", high)
                fg.add("pull", *pull(p, style, -FRONT_T))
        out.append(Placed(fg, P, X, "corner door", None, c.row, c.kind))
    return out


# -- counters, splash, back, crown ------------------------------------------------------------------------------------
class Stretch(object):
    """A counter's length along one leg: x0..x1; open0 / open1 = it ends in the room there;
    on0 / on1 = it goes on around the corner into the next leg."""

    def __init__(self, leg, x0, x1):
        self.leg, self.x0, self.x1 = leg, x0, x1
        self.open0 = self.open1 = self.on0 = self.on1 = False


def stretches(run, wants, row, through=lambda c: True):
    """Neighboring units for which wants(unit) holds, as chains of Stretch around the corners for which
    through(corner) holds."""
    path = run.path
    corners = dict((c.i, c) for c in run.corners if c.row == row and through(c))
    chains, cur = [], []
    for leg in path.legs:
        us = [u for u in run.row(row) if u.leg == leg.index]
        lo = corners[leg.index - 1].size if leg.index - 1 in corners else 0.0
        hi = leg.L - (corners[leg.index].size if leg.index in corners else 0.0)
        s = None
        if leg.index - 1 in corners:
            s = Stretch(leg.index, 0.0, lo)
            s.on0 = bool(cur)
        x = lo
        for u in us:
            if u.x0 > x + 1e-4 and s is not None:        # a door or a gap between cabinets
                cur.append(s)
                chains.append(cur)
                cur, s = [], None
            if wants(u):
                if s is None:
                    s = Stretch(leg.index, u.x0, u.x1)
                s.x1 = u.x1
            elif s is not None:
                cur.append(s)
                chains.append(cur)
                cur, s = [], None
            x = u.x1
        if s is not None:
            if leg.index in corners and s.x1 >= hi - 1e-4:
                s.x1, s.on1 = leg.L, True
                cur.append(s)
            else:
                cur.append(s)
                chains.append(cur)
                cur = []
        elif leg.index in corners:                         # the corner alone starts the next chain
            s = Stretch(leg.index, hi, leg.L)
            s.on1 = True
            cur = [s] if leg.L - hi > 1e-4 else []
    if cur:
        chains.append(cur)
    return [c for c in chains if sum(s.x1 - s.x0 for s in c) > 0.5]


def edge(path, chain, front, e0=0.0, e1=0.0, cut=None):
    """Plan points of a chain's line `front` before the wall line, lengthened e0 / e1 at its ends.
    cut {corner: (size, depth)}: diagonal corner cabinets, whose face the line follows."""
    out = []
    for k, s in enumerate(chain):
        leg = path.legs[s.leg]
        if k == 0:
            out.append(leg.pt(s.x0 - e0, front))
        if k == len(chain) - 1:
            out.append(leg.pt(s.x1 + e1, front))
            continue
        nx = path.legs[chain[k + 1].leg]
        if cut and s.leg in cut:
            size, depth = cut[s.leg]
            P, Q = leg.pt(leg.L - size, depth), nx.pt(size, depth)
            w = math.hypot(Q[0] - P[0], Q[1] - P[1])
            D = ((Q[0] - P[0]) / w, (Q[1] - P[1]) / w)
            P = (P[0] + D[1] * (front - depth), P[1] - D[0] * (front - depth))
            out += [meet(leg.pt(0, front), leg.X, P, D), meet(nx.pt(0, front), nx.X, P, D)]
        else:
            out.append(meet(leg.pt(leg.L, front), leg.X, nx.pt(0, front), nx.X) or leg.pt(leg.L, front))
    return out


def band(path, chain, front, back, e0=0.0, e1=0.0, cut=None):
    """Plan outline of a strip along a chain, from `front` before the line to `back` behind it."""
    return edge(path, chain, front, e0, e1, cut) + list(reversed(edge(path, chain, -back, e0, e1)))


def sweep(rings):
    """A faceted solid through rings of points (the same profile at every corner of a path)."""
    n = len(rings[0])
    P = [p for r in rings for p in r]
    F = [tuple(range(n)), tuple(range(len(P) - 1, len(P) - 1 - n, -1))]
    for k in range(len(rings) - 1):
        for i in range(n):
            j = (i + 1) % n
            F.append((k * n + i, (k + 1) * n + i, (k + 1) * n + j, k * n + j))
    return ("poly", P, F)


def _run_ends(run, chain):
    """Whether the chain's two ends are open ends of the run (its counter overhangs there)."""
    st, path = run.st, run.path
    a, b = chain[0], chain[-1]
    left = a.leg == 0 and a.x0 < 1e-3 and st["left_end"] in ("open", "panel")
    right = b.leg == len(path.legs) - 1 and b.x1 > path.legs[-1].L - 1e-3 and st["right_end"] in ("open", "panel")
    return left, right


def counters(run, style, cuts=()):
    """[Placed] of the counters and their splash. cuts = [(unit, (x0, x1, y0, y1))] openings a
    fixture makes in the counter."""
    st, path = run.st, run.path
    if not (st["counter"] and st["base"]):
        return []
    has = lambda u: u.strip or cat.type_of(u.type).counter
    z = st["base_height"]
    t, over = style["counter_thickness"], style["counter_overhang"]
    out = []
    low = lambda c: c.z1 < z + 1e-3                     # a corner of tall cabinets or shelves carries none
    for chain in stretches(run, has, cat.BASE, low):
        left, right = _run_ends(run, chain)
        pts = band(path, chain, st["base_depth"] + over, st["counter_back"], over if left else 0.0, over if right else 0.0,
                   dict((c.i, (c.size, c.depth)) for c in run.corners if c.row == cat.BASE and c.kind == "diagonal"))
        o, X = path.legs[chain[0].leg].pt(chain[0].x0), path.legs[chain[0].leg].X
        loops = [ccw(_to_local(pts, o, X))]
        for u, (a, b, c, d) in cuts:
            if any(s.leg == u.leg and s.x0 - 1e-6 <= u.x0 and u.x1 <= s.x1 + 1e-6 for s in chain):
                leg = path.legs[u.leg]
                d = min(d, -0.5)
                c = max(c, -(st["base_depth"] + over) + 0.5)
                loops.append(ccw(_to_local([leg.pt(u.x0 + a, -c), leg.pt(u.x0 + b, -c), leg.pt(u.x0 + b, -d),
                                            leg.pt(u.x0 + a, -d)], o, X)))
        g = Groups()
        g.add("counter", ("prism", "z", loops, z, z + t))
        out.append(Placed(g, o, X, "counter", None, cat.BASE, "counter"))
        h = style["backsplash"]
        if h > 0 and st["back"] == "wall":
            if st["uppers"]:
                h = min(h, max(0.5, st["upper_bottom"] - z - t))
            sp = Groups()
            sp.add("counter", ("prism", "z", [ccw(_to_local(band(path, chain, 0.75, 0.0), o, X))], z + t, z + t + h))
            out.append(Placed(sp, o, X, "splash", None, cat.BASE, "splash"))
    return out


def backs(run, style):
    """The finished back of an island or peninsula: a panel behind the cabinets of each leg."""
    st, path = run.st, run.path
    if st["back"] != "finished" or not st["base"] or st["counter_back"] < FRONT_T and st["counter_back"] > 0:
        return []
    out = []
    for chain in stretches(run, lambda u: u.type not in ("legs", "frame_tall"), cat.BASE):
        o, X = path.legs[chain[0].leg].pt(chain[0].x0), path.legs[chain[0].leg].X
        g = Groups()
        top = max([u.z1 for u in run.row(cat.BASE)] or [st["base_height"]])
        g.add("body", ("prism", "z", [ccw(_to_local(band(path, chain, 0.0, FRONT_T), o, X))], 0, min(top, st["base_height"])))
        out.append(Placed(g, o, X, "back", None, cat.BASE, "back"))
    return out


def crowns(run, style):
    """A crown along the top of the wall cabinets and of the tall ones, mitered around corners and
    returned to the wall where a cabinet's side shows."""
    h = style["crown"]
    if h <= 0:
        return []
    path, st = run.path, run.st
    p = CROWN_OUT * h
    # (out of the front, up)
    prof = [(-0.75, 0.0), (0.25, 0.0), (0.25 + 0.15 * p, 0.2 * h), (0.6 * p, 0.45 * h), (p, 0.8 * h), (p, h), (-0.75, h)]
    out = []
    solid = lambda c: c.kind != "shelf"
    boards = lambda u: not u.strip and cat.type_of(u.type).boards
    for row, wants in ((cat.UPPER, lambda u: u.type not in ("gap", "hood") and not boards(u)), (cat.BASE, lambda u: u.tall and not boards(u))):
        if not any(wants(u) for u in run.row(row)) and not any(c.row == row and solid(c) for c in run.corners):
            continue
        cut = dict((c.i, (c.size, c.depth)) for c in run.corners if c.row == row and c.kind == "diagonal")
        for chain in stretches(run, wants, row, solid):
            us = [u for u in run.row(row) if wants(u) and any(s.leg == u.leg and s.x0 - 1e-6 <= u.x0 < s.x1 for s in chain)]
            if row == cat.BASE:
                if not us:
                    continue                              # a blind corner of the low cabinets
                d, z = us[0].depth, us[0].z1
                chain = [s for s in chain if any(u.leg == s.leg for u in us)]
                chain[0].x0 = max(chain[0].x0, min(u.x0 for u in us if u.leg == chain[0].leg))
                chain[-1].x1 = min(chain[-1].x1, max(u.x1 for u in us if u.leg == chain[-1].leg))
            else:
                d, z = st["upper_depth"], st["upper_bottom"] + st["upper_height"]
            a, b = chain[0], chain[-1]
            shows0 = st["left_end"] != "wall" if a.leg == 0 and a.x0 < 1e-3 else not _beside_tall(run, a.leg, a.x0, row)
            shows1 = st["right_end"] != "wall" if b.leg == len(path.legs) - 1 and b.x1 > path.legs[-1].L - 1e-3 \
                else not _beside_tall(run, b.leg, b.x1, row)
            lines = []
            for o, up in prof:
                pts = edge(path, chain, d + face(style) + o, o if shows0 else 0.0, o if shows1 else 0.0, cut)
                if shows0:
                    pts.insert(0, path.legs[a.leg].pt(a.x0 - o, 0.0))
                if shows1:
                    pts.append(path.legs[b.leg].pt(b.x1 + o, 0.0))
                lines.append(pts)
            o, X = path.legs[a.leg].pt(a.x0), path.legs[a.leg].X
            loc = [_to_local(pts, o, X) for pts in lines]
            rings = [[(loc[i][k][0], loc[i][k][1], z + prof[i][1]) for i in range(len(prof))] for k in range(len(loc[0]))]
            g = Groups()
            g.add("crown", sweep(rings))
            out.append(Placed(g, o, X, "crown", None, row, "crown"))
    return out


def _beside_tall(run, leg, x, row):
    return row == cat.UPPER and any(u.tall and u.leg == leg and u.x0 - 1e-3 <= x <= u.x1 + 1e-3 for u in run.units)


def run_solids(run, style):
    """Everything of a run: [Placed], [Slot fits' warnings]."""
    from . import fixtures, shelving
    out, warnings, cuts = [], [], []
    for u in run.units:
        leg = run.path.legs[u.leg]
        g = cabinet(u, run.st, style)
        if g:
            out.append(Placed(g, leg.pt(u.x0), leg.X, u.type, u.index, u.row, u.type))
        slot = fixtures.slot_of(run, style, u)
        if slot is None:
            continue
        fit, msg = fixtures.fit(slot, style)
        if msg:
            warnings.append(msg)
        if fit is None:
            continue
        fg = Groups()
        for material, solids in fit.solids.items():
            fg.add("=" + material, *solids)
        if fg:
            out.append(Placed(fg, slot.origin, slot.X, slot.name, u.index, u.row, "fixture"))
        if fit.counter_cut:
            a = slot_sides(u)[0]
            x0, x1, y0, y1 = fit.counter_cut
            cuts.append((u, (x0 + a, x1 + a, y0, y1)))
    for c in run.corners:
        if c.kind != "shelf":
            out += corner(run, c, style)
    out += shelving.boards(run, style)
    out += counters(run, style, cuts) + backs(run, style) + crowns(run, style)
    return out, warnings


def material_of(role, style, row):
    """The material of a role ("=Name" is a material itself)."""
    if role.startswith("="):
        return role[1:]
    face = style["front_material"]
    if row == cat.UPPER and style["upper_material"]:
        face = style["upper_material"]
    return {"body": face, "front": face, "crown": face, "toe": style["toe_material"] or face, "glass": "Glass",
            "pull": style["pull_material"], "metal": style["pull_material"],
            "shelf": style["shelf_material"] or style["upper_material"] or style["front_material"], "inside": style["interior_material"],
            "counter": style["counter_material"]}[role]
