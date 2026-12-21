"""Open shelves. Plain Python, inches; solids as in shapes.py.

Two families (catalog.Type.boards tells them apart):

    boards      floating, bracket, hanging, frame, frame_tall: long boards that run on through neighbors of the
                same type and around corners in one piece, with their supports on the equal bays. Built for a
                whole run by boards().
    cabinets    cubbies, plate_rack, drawer_open, legs (and the older open / tall_open in shapes.py): each
                stands in its own width. Built by unit().
"""

from . import catalog as cat
from . import shapes

SPACING = 14.0           # shelves about this far apart when the run does not say how many
BOARD_T = 1.0            # a board that rests on brackets, rods or a frame
TUBE = 0.75              # square tube of a metal frame
ROD_R = 0.25
FOOT = 6.0               # the lowest board of a tall frame above the floor
SPAN = {"bracket": 32.0, "hanging": 36.0, "frame": 48.0, "frame_tall": 48.0}      # farthest between two supports
INSET = 4.0              # the first bracket or rod from a board's end
CELL = 13.0              # cubbies
DOWEL, DOWEL_R = 2.0, 0.1875
POST = 2.25
APRON = 4.0
LOW_SHELF = 8.0


def thickness(type_, style):
    return style["shelf_thickness"] if type_ == "floating" else min(BOARD_T, style["shelf_thickness"])


def levels(type_, z0, z1, count, t):
    """The undersides of the boards between z0 and z1, from the lowest."""
    lo, hi = z0, z1 - t
    if type_ in ("frame", "frame_tall"):
        lo, hi = z0 + (FOOT if type_ == "frame_tall" else TUBE), hi - TUBE
    room = max(0.0, hi - lo)
    n = count or 1 + int(round(room / SPACING))
    n = max(1, min(n, 1 + int(room / (t + 2.0))))          # never closer than 2 inches
    return [lo + room * i / (n - 1.0) for i in range(n)] if n > 1 else [lo]


def unit_levels(u, st, style):
    t = thickness(u.type, style)
    return levels(u.type, u.z0, u.z1, st["shelf_count"], t), t


def supports(run, s, type_, row):
    """Where the supports of one stretch stand (inches along its leg): near its ends, on the joints of its
    bays, and between those when a board would span too far."""
    us = [u for u in run.row(row) if u.leg == s.leg and u.type == type_ and u.x0 >= s.x0 - 1e-6 and u.x1 <= s.x1 + 1e-6]
    if not us:
        return []
    ends = 0.5 * TUBE if type_.startswith("frame") else INSET
    a, b = min(u.x0 for u in us), max(u.x1 for u in us)
    ends = min(ends, 0.2 * (b - a))
    xs = [a + ends] + sorted(u.x1 for u in us if u.x1 < b - 1e-6) + [b - ends]
    out = [xs[0]]
    for p, q in zip(xs, xs[1:]):
        n = max(1, int(-(-(q - p) // SPAN[type_])))
        out += [p + (q - p) * i / n for i in range(1, n + 1)]
    return out


def _bracket(x, z, d, leg):
    """A flat metal angle under a board whose underside is at z."""
    a, t = d - 1.5, 0.25
    return ("prism", "x", [[(0, z), (0, z - leg), (-t, z - leg), (-t, z - t), (-a, z - t), (-a, z)]], x - 0.5, x + 0.5)


def groups(run):
    """[(Type, row, chain of Stretch, its units)]: board shelves that hang together, around corners too."""
    out, through = [], lambda c: c.kind == "shelf"
    for row in (cat.BASE, cat.UPPER):
        for t in cat.TYPES:
            if not t.boards or row not in t.rows or not any(u.type == t.key for u in run.row(row)):
                continue
            for chain in shapes.stretches(run, lambda u, k=t.key: u.type == k, row, through):
                us = [u for u in run.row(row) if u.type == t.key and any(s.leg == u.leg and s.x0 - 1e-6 <= u.x0 < s.x1 for s in chain)]
                if not us:
                    continue                            # a corner by itself
                out.append((t, row, chain, us))
    return out


def boards(run, style):
    """[Placed] of the board shelves of a run: the boards, then their supports, per stretch."""
    out, path, st = [], run.path, run.st
    for t, row, chain, us in groups(run):
        d = us[0].depth
        zs, h = unit_levels(us[0], st, style)
        tube = TUBE if t.key.startswith("frame") else 0.0
        o, X = path.legs[chain[0].leg].pt(chain[0].x0), path.legs[chain[0].leg].X
        loop = shapes.ccw(shapes._to_local(shapes.band(path, chain, d - tube, -tube), o, X))
        g = shapes.Groups()
        g.add("shelf", *[("prism", "z", [loop], z, z + h) for z in zs])
        out.append(shapes.Placed(g, o, X, t.key + " shelves", None, row, t.key))
        if t.key == "floating" or st["lod"] == "schematic":
            continue
        for s in chain:
            leg = path.legs[s.leg]
            g = shapes.Groups()
            for x in supports(run, s, t.key, row):
                x -= s.x0
                if t.key == "bracket":
                    below = min([b - a for a, b in zip(zs, zs[1:])] or [99.0]) - h
                    g.add("metal", *[_bracket(x, z, d, max(1.0, min(0.6 * d, below - 1.0, 7.0))) for z in zs])
                elif t.key == "hanging":
                    top = max(st["ceiling"], us[0].z1)
                    g.add("metal", *[("cyl", (x, y, zs[0] - 0.75), (x, y, top), ROD_R) for y in (-1.0, -d + 1.0)])
                else:
                    z0, z1 = us[0].z0, us[0].z1
                    g.add("metal", ("prism", "x", [shapes.rect(-d, 0, z0, z1), shapes.rect(-d + TUBE, -TUBE, z0 + TUBE, z1 - TUBE)],
                                    x - 0.5 * TUBE, x + 0.5 * TUBE))
            if g:
                out.append(shapes.Placed(g, leg.pt(s.x0), leg.X, t.key + " supports", None, row, t.key))
    return out


# -- shelf cabinets -------------------------------------------------------------------------------------------
def cells(w, h, count=0):
    """(columns, rows) of cubbies."""
    return max(1, int(round(w / CELL))), count or max(1, int(round(h / CELL)))


def cubby_holes(w, z0, z1, count=0):
    """[(x0, x1, z0, z1)] of the openings."""
    S = shapes.SHEET
    nx, nz = cells(w, z1 - z0, count)
    dx, dz = (w - S * (nx + 1)) / nx, (z1 - z0 - S * (nz + 1)) / nz
    if dx < 2 or dz < 2:
        return []
    return [(S + i * (dx + S), S + i * (dx + S) + dx, z0 + S + j * (dz + S), z0 + S + j * (dz + S) + dz)
            for i in range(nx) for j in range(nz)]


def plate_rows(z0, z1):
    """[(z0, z1)] of a plate rack's rows, clear heights."""
    S = shapes.SHEET
    n = max(1, int(round((z1 - z0) / 15.0)))
    dz = (z1 - z0 - S * (n + 1)) / n
    return [(z0 + S + i * (dz + S), z0 + S + i * (dz + S) + dz) for i in range(n)]


def dowels(w):
    """x of a plate rack's dowels, 2 inches on center, centered."""
    inner = w - 2 * shapes.SHEET
    n = max(1, int((inner - 0.5) / DOWEL))
    return [0.5 * w + (i - 0.5 * (n - 1)) * DOWEL for i in range(n)]


def drawer_height(style, h):
    return min(8.0 if style["overlay"] != "full" else shapes.DRAWER_TOP, 0.45 * h)


def low_shelf(h):
    """Underside of the shelf between the legs."""
    return min(LOW_SHELF, 0.3 * h)


def unit(g, u, st, style, lod):
    """Adds a shelf cabinet to Groups g in its own coordinates (its toe kick is the caller's)."""
    w, d, z1, t = u.width, u.depth, u.z1, u.type
    z0 = u.z0 + (0.0 if t == "legs" else shapes.toe_height(style, u.z0))
    S, box = shapes.SHEET, shapes.box
    if w < 2 * S + 3 or z1 - z0 < 2 * S + 3:
        g.add("body", box(0, w, -d, 0, z0, z1))
    elif t == "cubbies":
        holes = cubby_holes(w, z0, z1, st["shelf_count"])
        g.add("body", ("prism", "y", [shapes.rect(0, w, z0, z1)] + [shapes.rect(*h) for h in holes], -d, -0.25))
        g.add("inside", box(0, w, -0.25, 0, z0, z1))
    elif t == "plate_rack":
        rows = plate_rows(z0, z1)
        g.add("body", ("prism", "y", [shapes.rect(0, w, z0, z1)] + [shapes.rect(S, w - S, a, b) for a, b in rows], -d, -0.25))
        g.add("inside", box(0, w, -0.25, 0, z0, z1))
        if lod != "schematic":
            for y in (-d + 1.0, -3.0) if lod == "detail" else (-d + 1.0,):
                g.add("body", *[("cyl", (x, y, a), (x, y, b), DOWEL_R) for x in dowels(w) for a, b in rows])
    elif t == "drawer_open":
        cut = z1 - drawer_height(style, z1 - z0)
        shapes._closed(g, "drawer", w, d, cut, z1, style, lod)
        shapes.shelves(g, w, d, z0, cut, 0.0, 12.0, st["shelf_count"])
    elif t == "legs":
        for x0, x1 in ((0, POST), (w - POST, w)):
            for y0, y1 in ((-d, -d + POST), (-POST, 0)):
                g.add("body", box(x0, x1, y0, y1, 0, z1 - APRON))
        g.add("body", ("prism", "z", [shapes.rect(0, w, -d, 0), shapes.rect(S, w - S, -d + S, -S)], z1 - APRON, z1))
        e, p, q = 0.25, POST, d
        lp = [(p, -q + e), (w - p, -q + e), (w - p, -q + p), (w - e, -q + p), (w - e, -p), (w - p, -p),
              (w - p, -e), (p, -e), (p, -p), (e, -p), (e, -q + p), (p, -q + p)]
        z = low_shelf(z1)
        g.add("shelf", ("prism", "z", [lp], z, z + BOARD_T))


SHELF_CABINETS = ("cubbies", "plate_rack", "drawer_open", "legs")
