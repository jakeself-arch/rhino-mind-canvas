"""What a house needs drawn, read from the model: its levels, its four sides, sections through it, and the
frame of each drawing. Everything except `bases` and `line_ends` is plain Python.

North is +Y. (A model drawn at an angle: turn it to the page, or change the titles by hand; they stay.)
"""

import json
import math

from .. import meta, units
from . import numbering
from .model import Drawing

SIDES = {"N": ("North elevation", (-1.0, 0.0, 0.0)), "E": ("East elevation", (0.0, 1.0, 0.0)),
         "S": ("South elevation", (1.0, 0.0, 0.0)), "W": ("West elevation", (0.0, -1.0, 0.0))}
SIDE_ORDER = ("S", "N", "E", "W")
UP = (0.0, 0.0, 1.0)
JOIN_IN = 30.0           # wall bases closer than this are one level (split levels, sunk rooms)
CUT_IN = 48.0            # plans cut 4 ft above the floor: through windows and doors
UNDER_IN = 14.0          # and show down to a little under the floor
MARGIN_PAPER = 1.1       # paper inches kept free around a drawing, for callouts and dimensions
ROOM_MARGIN = 0.45       # the same around an interior elevation

ORDINAL = ("First", "Second", "Third", "Fourth", "Fifth")


# -- levels ---------------------------------------------------------------------------------------------------
class Level(object):
    """z in model units, number (0 = first floor, -1 = basement), name. walls: does anything stand on it yet?"""

    def __init__(self, z, number, name, walls=True):
        self.z, self.number, self.name, self.walls = z, number, name, walls

    def __repr__(self):
        return "<{} z={:g}>".format(self.name, self.z)


def group_levels(zs, join):
    """Levels from the base heights of the walls: [(z, length of wall there)]. The z of a level is the one with
    the most wall. The first floor is the level nearest to 0 (a level above it wins a tie)."""
    groups = []
    for z, w in sorted(zs):
        if groups and z - groups[-1][0][0] <= join:
            groups[-1].append((z, w))
        else:
            groups.append([(z, w)])
    levels = []
    for g in groups:
        by = {}
        for z, w in g:
            k = round(z, 4)
            by[k] = by.get(k, 0.0) + w
        levels.append(min(by, key=lambda k: (-by[k], k)))
    if not levels:
        return []
    first = min(range(len(levels)), key=lambda i: (abs(levels[i]), -levels[i]))
    out = []
    for i, z in enumerate(levels):
        n = i - first
        if n >= 0:
            name = "{} floor".format(ORDINAL[n]) if n < len(ORDINAL) else "Floor {}".format(n + 1)
        else:
            name = "Basement" if n == -1 else "Basement {}".format(-n)
        out.append(Level(z, n, name))
    return out


def level_of(levels, z, slack):
    """The level that something at height z stands on."""
    best = None
    for L in levels:
        if L.z <= z + slack:
            best = L
    return best or (levels[0] if levels else None)


def bases(doc):
    """[(z, length)] of the walls and curtain walls."""
    out = []
    s = units.inch_scale(doc)
    for kind in ("wall", "curtain_wall"):
        for o in meta.all_drivers(doc, kind):
            if o.IsDeleted:
                continue
            c = o.Geometry
            try:
                z = c.PointAtStart.Z + units.parse_length(meta.params(o).get("base_offset") or 0) * s
                out.append((z, c.GetLength()))
            except (AttributeError, TypeError, ValueError):
                continue
    return out


def named(doc):
    """[(name, z)] of the levels that carry walls in a file set up by the house starter (mindcanvas/house keeps them
    in the document text mindcanvas / levels, in inches)."""
    raw = doc.Strings.GetValue("mindcanvas", "levels")
    s = units.inch_scale(doc)
    try:
        return [(x["name"], float(x["z"]) * s) for x in json.loads(raw or "[]") if x.get("wall")]
    except (ValueError, TypeError, KeyError, AttributeError):
        return []


def with_names(levels, names, join):
    """Levels read from the walls, with the names and heights the file gives them. A named level without walls yet is
    one too; walls on none of them keep their own level."""
    if not names:
        return levels
    out = [Level(z, 0, n, any(abs(L.z - z) <= join for L in levels)) for n, z in names]
    out += [L for L in levels if all(abs(L.z - z) > join for _, z in names)]
    out.sort(key=lambda L: L.z)
    first = min(range(len(out)), key=lambda i: (abs(out[i].z), -out[i].z))
    for i, L in enumerate(out):
        L.number = i - first
    return out


def find(doc, box=None):
    """The levels of the model; a model without walls has one, at its lowest point (box) or 0."""
    join = JOIN_IN * units.inch_scale(doc)
    out = with_names(group_levels(bases(doc), join), named(doc), join)
    return out or [Level(box[2] if box else 0.0, 0, "First floor")]


# -- frames ---------------------------------------------------------------------------------------------------
def plan(level, inch, cut_in=CUT_IN):
    h = cut_in * inch
    return Drawing(kind="plan", title=plan_title(level), origin=(0.0, 0.0, level.z + h), x=(1.0, 0.0, 0.0), y=(0.0, 1.0, 0.0),
                   depth=h + UNDER_IN * inch, height=cut_in, source={"type": "level", "z": level.z, "name": level.name})


def plan_title(level):
    return level.name + " plan"


def roof_plan(box):
    return Drawing(kind="roof_plan", title="Roof plan", origin=(0.0, 0.0, box[5]), source={"type": "roof"})


def side(key, z=0.0):
    name, x = SIDES[key]
    return Drawing(kind="elevation", title=name, origin=(0.0, 0.0, z), x=x, y=UP, source={"type": "side", "side": key})


def along(kind, title, a, b, line_id, z=0.0):
    """A section or an interior elevation along the line a -> b, looking to its left."""
    d = Drawing(kind=kind, title=title, source={"type": "line", "id": str(line_id)})
    set_line(d, a, b, z)
    return d


def set_line(d, a, b, z=None):
    """The frame of a drawing from its section line. The origin stays the point of the line nearest to where it
    was, so the drawing doesn't jump when an end of the line is pulled."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    if L < 1e-9:
        raise ValueError("the section line has no length")
    t = (dx / L, dy / L, 0.0)
    z = d.origin[2] if z is None else z
    o = d.origin
    old = d.x if d.source.get("set") else None
    if old is None or abs(old[0] * t[1] - old[1] * t[0]) > 0.02 or old[0] * t[0] + old[1] * t[1] < 0:
        o = a
    s = (o[0] - a[0]) * t[0] + (o[1] - a[1]) * t[1]
    d.origin = (a[0] + t[0] * s, a[1] + t[1] * s, z)
    d.x, d.y = t, UP
    d.source["set"] = True
    return -s, L - s                 # the line's reach along x


def region(parent, rect, title="Detail"):
    """A detail: part (u0, v0, u1, v1) of another drawing."""
    d = Drawing(kind="detail", title=title, crop=rect, auto=False, source={"type": "region", "of": parent.id})
    follow(d, parent)
    return d


def follow(d, parent):
    d.origin, d.x, d.y, d.cut, d.depth, d.height = parent.origin, parent.x, parent.y, parent.cut, parent.depth, parent.height


def auto_sections(box, first_z):
    """Two section lines through the middle of the house, drawn a little past the walls: [(title, a, b)]. A looks
    north and B looks west, as the house starter's sections do."""
    x0, y0, _, x1, y1, _ = box
    cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    e = 0.1 * min(x1 - x0, y1 - y0)
    return [("Section A", (x0 - e, cy, first_z), (x1 + e, cy, first_z)), ("Section B", (cx, y0 - e, first_z), (cx, y1 + e, first_z))]


def from_clip(d, origin, normal):
    """The frame of a drawing from a clipping plane that cuts the way the drawing looks."""
    d.y = UP
    L = math.hypot(normal[0], normal[1])
    n = (normal[0] / L, normal[1] / L, 0.0)
    x = (n[1], -n[0], 0.0)                       # right of the direction of view
    o = d.origin
    if d.source.get("set") and abs(d.x[0] * x[0] + d.x[1] * x[1]) > 0.9998 and d.x[0] * x[0] + d.x[1] * x[1] > 0:
        s = (origin[0] - o[0]) * n[0] + (origin[1] - o[1]) * n[1]      # the plane slid: the drawing keeps its place
        d.origin = (o[0] + n[0] * s, o[1] + n[1] * s, o[2])
    else:
        d.origin = (origin[0], origin[1], 0.0)
    d.x = x
    d.source["set"] = True


# -- crops ----------------------------------------------------------------------------------------------------
def content(d, seen):
    """(u0, v0, u1, v1) of what the drawing shows, its crop left out of the question; None when nothing is there.
    Ground, people and plants only count when there is nothing else."""
    for soft in (False, True):
        box = [1e30, 1e30, -1e30, -1e30]
        for s in seen:
            if s.soft and not soft:
                continue
            us, vs, ws = zip(*[d.local(p) for p in s.box])
            if d.cut and min(ws) >= 0 or d.depth > 0 and max(ws) < -d.depth:
                continue
            box = [min(box[0], min(us)), min(box[1], min(vs)), max(box[2], max(us)), max(box[3], max(vs))]
        if box[0] < box[2] and box[1] < box[3]:
            return tuple(box)
    return None


def margin(scale, inch):
    return MARGIN_PAPER * scale * inch


def room_height(levels, z, box, inch):
    """[low, high] of the storey a line at height z lies in: up to the next level, or to the top of the building
    when that is nearer than 14 ft."""
    L = level_of(levels, z, 12.0 * inch)
    floor = L.z if L else z
    up = [x.z for x in levels if x.z > floor + 12.0 * inch]
    top = min(up) if up else (box[5] if box else floor + 108.0 * inch)
    h = top - floor
    if not up and h > 168.0 * inch:
        h = 108.0 * inch
    return [floor - z, floor - z + max(h, 84.0 * inch)]


def round_out(crop, step):
    """Crop edges on a coarse grid, so a small change of the model doesn't move the drawing's frame."""
    f, c = math.floor, math.ceil
    return (f(crop[0] / step) * step, f(crop[1] / step) * step, c(crop[2] / step) * step, c(crop[3] / step) * step)


def auto_crop(d, seen, inch, reach=None):
    """The crop around what the drawing shows, with room for callouts. reach = (u0, u1): the ends of its section
    line, which set its width. A drawing with source["v"] = [low, high] keeps to these heights above its line: an
    interior elevation shows one room high."""
    v = d.source.get("v")
    if v and reach is not None:
        m = ROOM_MARGIN * d.scale * inch          # the walls it is cut through, not the rooms behind them
        return round_out((min(reach) - m, v[0] - m, max(reach) + m, v[1] + m), 1.0 * inch)
    c = content(d, seen)
    if c is None:
        return None
    if reach is not None:
        u0, u1 = max(c[0], min(reach)), min(c[2], max(reach))
        if u1 > u0:
            c = (u0, c[1], u1, c[3])
    m = margin(d.scale, inch)
    return round_out((c[0] - m, c[1] - m, c[2] + m, c[3] + m), 6.0 * inch)


def scale_for(kind, contents, area, inch, together=1):
    """The scale for drawings that belong together: contents = [(u0, v0, u1, v1)] without their margins."""
    best = None
    for r in numbering.PREFER[kind]:
        m = 2 * MARGIN_PAPER * r
        sizes = [((c[2] - c[0]) / inch + m + 12.0, (c[3] - c[1]) / inch + m + 12.0) for c in contents]
        best = r
        aw, ah = area[2] - area[0], area[3] - area[1]
        if not all(numbering.fits(w, h, r, aw, ah) for w, h in sizes):
            continue
        hs = sorted((h / r + numbering.TITLE_H for _, h in sizes), reverse=True)[:together]
        if sum(hs) + numbering.GAP * (len(hs) - 1) <= ah + 1e-9:
            break
    return float(best)
