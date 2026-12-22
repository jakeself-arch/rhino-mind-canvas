"""What can carry a tag and stand in a schedule. One interface for all of it:

    Kind(key, name, title, columns, read, ...)      register(Kind(...))

    read(doc, lib, levels) -> [Item]    every object of the kind in the model, each with its cells

Tags, marks, schedules, change detection and the check before printing work from Kind and Item alone. A new
kind of object joins by registering here, or, for an assembly kind of the plugin, by a function in its own
module (mindcanvas/kinds/<kind>.py):

    def schedule_kinds():
        from ..sheets.kinds import Kind, Item, Column
        return [Kind("fixture", "fixture", "Fixture schedule", [Column("mark", "Mark", 0.7), ...], read)]

so that neither has to know the other. A kind that fails to read is left out with a message; the rest goes on.
"""

import System
import Rhino

from .. import geo, library, meta, units
from . import levels as lv
from . import marks
from .tables import Column

G = Rhino.Geometry
MARK, BY = "mc.mark", "mc.mark.by"          # on the object: its mark; "hand" when it was typed
FMT = units.format_inches


class Item(object):
    """id        what the mark, the tag and the row belong to (an object id, or "<id>#<part>")
    obj       the Rhino object that keeps the mark (None: the mark comes from `mark`, e.g. a cabinet's code)
    sig       two items with one sig are the same type
    at, n     the point the tag goes with (x, y, z) and the way it faces (a window: outward), unit vector
    clear     how far from `at` a tag has to stay, model units
    level     number of its level (0 = first floor)
    cells     {column key: text}
    count     how many it stands for
    high      its height above `at`: on elevations the tag goes to the middle"""

    def __init__(self, id, sig, at=None, n=(0.0, 1.0, 0.0), clear=0.0, level=0, cells=None, obj=None, mark=None, by_hand=False,
                 count=1, order=(), high=0.0):
        self.id, self.sig, self.at, self.n, self.clear, self.level = id, sig, at, n, clear, level
        self.cells, self.obj, self.mark, self.by_hand = dict(cells or {}), obj, mark, by_hand
        self.count, self.order, self.high = count, order, high


class Kind(object):
    """key       "door"
    name      what one is called ("door"), title: of its schedule
    shape     its tag's block: "Door", "Window" or "" (a plain box)
    scheme    marks.SCHEMES, or "own": read() gives the marks
    by_type   one schedule row per mark (windows), else one per object (doors)
    tag_on    drawing kinds that carry its tags unless he turns them off
    schedule  part of a new set when the model has any
    prefix    in front of new marks"""

    def __init__(self, key, name, title, columns, read, shape="", scheme="number", by_type=True, tag_on=(), schedule=True, prefix=""):
        self.key, self.name, self.title, self.columns, self.read = key, name, title, columns, read
        self.shape, self.scheme, self.by_type, self.tag_on, self.schedule, self.prefix = shape, scheme, by_type, tuple(tag_on), \
            schedule, prefix


_KINDS = {}


def register(kind):
    _KINDS[kind.key] = kind
    return kind


def every():
    """{key: Kind}: the built-in ones, the registered ones and those the assembly kinds bring along."""
    out = dict((k.key, k) for k in _built_in())
    out.update(_KINDS)
    from .. import kinds as assembly_kinds
    for mod in assembly_kinds.KINDS.values():
        fn = getattr(mod, "schedule_kinds", None)
        if fn is not None:
            for k in fn():
                out[k.key] = k
    return out


def collect(doc, lib=None, levels=None, say=None):
    """{kind key: [Item]} with every mark set, and {kind key: known marks}. The document is not changed."""
    from . import store
    lib = lib or library.get()
    levels = levels if levels is not None else lv.find(doc)
    items, known = {}, {}
    for key, k in every().items():
        try:
            xs = k.read(doc, lib, levels)
        except Exception as ex:
            if say:
                say("The {} could not be read: {}".format(k.title.lower(), ex))
            continue
        if k.scheme == "own":
            items[key] = [i for i in xs if i.mark]
            continue
        got, table = marks.assign([marks.Thing(i.id, i.sig, i.level, i.mark, i.by_hand, i.order) for i in xs], k.scheme,
                                  store.known_marks(doc, key), k.prefix)
        for i in xs:
            i.mark = got[i.id]
        items[key], known[key] = xs, table
    return items, known


def write_marks(doc, txn, items, known):
    """Keep new marks on their objects."""
    from . import store
    for key, xs in items.items():
        for i in xs:
            if i.obj is None or meta.get(i.obj, MARK) == i.mark:
                continue
            a = i.obj.Attributes.Duplicate()
            a.SetUserString(MARK, i.mark)
            txn.modify(i.obj, a)
            i.obj = doc.Objects.FindId(i.obj.Id)
        if key in known:
            store.save_marks(doc, key, known[key])


def _mark_of(o):
    return meta.get(o, MARK), meta.get(o, BY) == "hand"


# -- doors and windows -------------------------------------------------------------------------------------------
def _openings(doc, lib, levels, category):
    from ..openings import core
    s = units.inch_scale(doc)
    for o in meta.all_drivers(doc, "opening"):
        if o.IsDeleted:
            continue
        name = meta.get(o, meta.ASSEMBLY)
        prm = meta.params(o)
        try:
            t = core.merged_type(lib, name, prm)
        except KeyError:
            t = {"category": "door" if "door" in (name or "").lower() else "window"}
        if t.get("category", "window") != category:
            continue
        host = core.host_of(doc, o)
        c = o.Geometry
        a, b = c.PointAtStart, c.PointAtEnd
        m = c.PointAt(c.Domain.Mid)
        L = max(a.DistanceTo(b), 1e-9)
        n = _outward(host, m) or (-(b.Y - a.Y) / L, (b.X - a.X) / L, 0.0)
        w = _len(prm.get("width"), _len(t.get("width"), L / s))
        h = _len(prm.get("height"), _len(t.get("height"), 0.0))
        z0 = m.Z - _len(prm.get("sill"), 0.0) * s
        lev = lv.level_of(levels, z0, 12.0 * s)
        yield o, name or "", prm, t, host, m, n, w, h, lev, s


def _outward(host, p):
    """The exterior side of a wall at a point, as kinds/wall.py has it (left of the oriented curve, or flipped)."""
    if host is None:
        return None
    try:
        c = geo.orient_driver(host.Geometry)
        if meta.params(host).get("flip"):
            c.Reverse()
        ok, t = c.ClosestPoint(G.Point3d(p.X, p.Y, c.PointAtStart.Z))
        y = geo.frame_at(c, t).YAxis
        return (y.X, y.Y, 0.0)
    except Exception:
        return None


def _len(v, default):
    try:
        return units.parse_length(v) if v not in (None, "") else default
    except (TypeError, ValueError):
        return default


def _short(name, *prefixes):
    for p in prefixes:
        if name.startswith(p):
            return name[len(p):]
    return name


def _glass(t):
    g = t.get("glazing") or {}
    n = int(g.get("lites") or 1)
    if n < 2:
        return "{} single".format(FMT(_len(g.get("glass"), 0.25)))
    return "{} insulated".format(FMT(n * _len(g.get("glass"), 0.25) + (n - 1) * _len(g.get("space"), 0.5)))


def _lite_glass(t, T):
    """A door lite: the unit when it fits the leaf, else one pane (openings/units.py)."""
    g = dict(t.get("glazing") or {})
    g.update((t["leaf"]["lite"] or {}).get("glazing") or {})
    n = int(g.get("lites") or 1)
    unit = n * _len(g.get("glass"), 0.25) + (n - 1) * _len(g.get("space"), 0.5)
    if n < 2 or unit > T - 0.125:
        return "{} single".format(FMT(_len(t["leaf"]["lite"].get("glass"), 0.25)))
    return "{} insulated".format(FMT(unit))


def size_text(w, h):
    return "{} x {}".format(FMT(w), FMT(h))


def _wall_clear(doc, lib, host, s):
    """Half of the host's thickness: the tag stays off the wall."""
    try:
        a = lib.assembly(meta.get(host, meta.ASSEMBLY))
        return min(18.0, sum(_len(lib.resolve_layer(l).get("thickness"), 0.0) for l in a.get("layers", []))) * s
    except Exception:
        return 6.0 * s


def doors(doc, lib, levels):
    out = []
    for o, name, prm, t, host, m, n, w, h, lev, s in _openings(doc, lib, levels, "door"):
        leaf = t.get("leaf") or {}
        T = _len(leaf.get("thickness"), 1.75)
        pair = int(leaf.get("leaves") or 1) > 1
        hinge, swing = prm.get("hinge") or t.get("hinge", "left"), prm.get("swing") or t.get("swing", "in")
        lite = leaf.get("lite")
        cells = {
            "size": size_text(w, h), "thickness": FMT(T),
            "door": "{}{}{}".format(leaf.get("material", ""), ", glass lite" if lite else "", ", pair" if pair else ""),
            "frame": (t.get("frame") or {}).get("material", ""), "glass": _lite_glass(t, T) if lite else "",
            "swing": "{}, swings {}".format("Pair" if pair else hinge.capitalize(), swing), "type": _short(name, "Door - "),
        }
        mark, hand = _mark_of(o)
        out.append(Item(str(o.Id), "|".join([name, size_text(w, h)]), (m.X, m.Y, m.Z), n, _wall_clear(doc, lib, host, s), lev.number if lev else 0,
                        cells, o, mark, hand, order=(round(-m.Y / (60 * s)), round(m.X / s)), high=h * s))
    return out


OPERATION = {"fixed": "Fixed", "casement": "Casement", "awning": "Awning", "double_hung": "Double hung", "sliding": "Sliding"}


def windows(doc, lib, levels):
    out = []
    for o, name, prm, t, host, m, n, w, h, lev, s in _openings(doc, lib, levels, "window"):
        mu = t.get("mullions") or {}
        lites = (int(mu.get("vertical") or 0) + 1) * (int(mu.get("horizontal") or 0) + 1)
        sill = _len(prm.get("sill"), _len(t.get("sill"), 0.0))
        kind = OPERATION.get(t.get("operation"), _short(name, "Window - "))
        cells = {
            "size": size_text(w, h), "type": kind + (", {} lites".format(lites) if lites > 1 else ""),
            "sill": FMT(sill), "head": FMT(sill + h), "frame": (t.get("frame") or {}).get("material", ""), "glass": _glass(t),
        }
        mark, hand = _mark_of(o)
        out.append(Item(str(o.Id), "|".join([name, size_text(w, h), str(prm.get("overrides") or "")]), (m.X, m.Y, m.Z), n,
                        _wall_clear(doc, lib, host, s), lev.number if lev else 0, cells, o, mark, hand,
                        order=(round(-m.Y / (60 * s)), round(m.X / s)), high=h * s))
    return out


def curtain_walls(doc, lib, levels):
    out = []
    s = units.inch_scale(doc)
    for o in meta.all_drivers(doc, "curtain_wall"):
        if o.IsDeleted:
            continue
        prm = meta.params(o)
        name = meta.get(o, meta.ASSEMBLY) or ""
        try:
            asm = lib.assembly(name)
        except Exception:
            asm = {}
        c = o.Geometry
        L, h = c.GetLength() / s, _len(prm.get("height"), _len(asm.get("default_height"), 160.0))
        m, t = c.PointAt(c.Domain.Mid), c.TangentAt(c.Domain.Mid)
        lev = lv.level_of(levels, m.Z + _len(prm.get("base_offset"), 0.0) * s, 12.0 * s)
        mark, hand = _mark_of(o)
        cells = {"size": size_text(L, h), "type": name, "area": "{:,.0f} sf".format(L * h / 144.0)}
        out.append(Item(str(o.Id), "|".join([name, size_text(L, h)]), (m.X, m.Y, m.Z), (-t.Y, t.X, 0.0), 8.0 * s, lev.number if lev else 0,
                        cells, o, mark, hand, order=(round(-m.Y / (60 * s)), round(m.X / s)), high=h * s))
    return out


# -- cabinets (mindcanvas/kinds/cabinet.py, when the plugin has it) -----------------------------------------------
CODES = {"sink": "SB", "drawers": "DB", "drawers_4": "DB", "drawer": "DB", "pantry": "P", "oven": "OC", "fridge": "RS", "tall_open": "TS",
         "frame_tall": "TS"}
NOT_CABINETS = ("range", "dishwasher", "undercounter", "gap", "knee")


def _in(v):
    """Cabinet codes: 36, 33.5"""
    return "{:g}".format(round(v * 2) / 2.0)


def cabinet_code(u):
    """B36, W3036 (width, height), SB36, DB18: the usual short names, from a unit of cabinets/layout.py."""
    if u.type in NOT_CABINETS or u.strip:
        return None
    if u.row == "upper":
        return "W{}{}".format(_in(u.width), _in(u.z1 - u.z0))
    return "{}{}".format(CODES.get(u.type, "T" if u.tall else "B"), _in(u.width))


def cabinets(doc, lib, levels):
    from .. import kinds as assembly_kinds
    mod = assembly_kinds.KINDS.get("cabinet")
    if mod is None:
        return []
    out = []
    s = units.inch_scale(doc)
    label = _cabinet_label()
    for o in meta.all_drivers(doc, "cabinet"):
        if o.IsDeleted:
            continue
        name = meta.get(o, meta.ASSEMBLY)
        ctx = mod.make_context(doc, lib, o, name, meta.params(o))
        lev = lv.level_of(levels, ctx.base_z, 12.0 * s)
        for i, u in enumerate(ctx.run.units):
            code = cabinet_code(u)
            if code is None:
                continue
            leg = ctx.run.path.legs[u.leg]
            p = leg.pt(u.mid, u.depth)
            at = (p[0] * s, p[1] * s, ctx.base_z + 0.5 * (u.z0 + u.z1) * s)
            cells = {"size": " x ".join(FMT(v) for v in (u.width, u.z1 - u.z0, u.depth)), "type": label(u.type),
                     "row": "Above" if u.row == "upper" else ("Tall" if u.tall else "Base"), "style": name}
            out.append(Item("{}#{}".format(o.Id, i), "|".join([code, name or "", u.type]), at, (leg.F[0], leg.F[1], 0.0), 0.0,
                            lev.number if lev else 0, cells, None, code))
    return out


def _cabinet_label():
    try:
        from ..cabinets import catalog
        return catalog.label
    except ImportError:
        return lambda k: k.replace("_", " ").capitalize()


# -- trim and siding on walls --------------------------------------------------------------------------------------
def finishes(doc, lib, levels):
    """The extras of walls: siding patterns and trim styles (mindcanvas/finishes) and swept profiles (trims.py).
    One row for each style and face, with the length of wall it runs along."""
    s = units.inch_scale(doc)
    by = {}
    for o in meta.all_drivers(doc, "wall"):
        if o.IsDeleted:
            continue
        prm = meta.params(o)
        L = o.Geometry.GetLength() / s / 12.0
        for e in prm.get("extras") or []:
            opt = e.get("options") or {}
            what = {"siding": "Siding", "trimset": "Trim", "sweep": "Trim"}.get(e.get("component"))
            if what is None:
                continue
            style = opt.get("style") or opt.get("profile") or e.get("name") or ""
            face = opt.get("face") or ("interior" if e.get("component") == "sweep" else "exterior")
            if e.get("component") == "sweep":
                z = opt.get("z", "base")
                style += {"base": ", base", "top": ", top"}.get(z, "")
            r = by.setdefault((what, style, face), [0, 0.0])
            r[0] += 1
            r[1] += L
    out = []
    for (what, style, face), (n, L) in sorted(by.items()):
        sig = "|".join((what, style, face))
        out.append(Item(sig, sig, cells={"what": what, "style": style, "face": face.capitalize(), "walls": str(n),
                                         "length": "{:,.0f} ft".format(L)}, order=(what, style, face)))
    return out


def _built_in():
    C = Column
    return [
        Kind("door", "door", "Door schedule", [
            C("mark", "No.", 0.55, "center"), C("size", "Size (W x H)", 1.35), C("thickness", "Thick.", 0.65), C("door", "Door", 1.8),
            C("frame", "Frame", 1.1), C("glass", "Glass", 1.15), C("swing", "Hand", 1.35), C("hardware", "Hardware", 1.1, hand=True),
            C("remarks", "Remarks", 1.8, hand=True)], doors, "Door", "level", False, ("plan",)),
        Kind("window", "window", "Window schedule", [
            C("mark", "Mark", 0.55, "center"), C("qty", "Qty", 0.45, "center"), C("size", "Size (W x H)", 1.35), C("type", "Type", 1.3),
            C("sill", "Sill", 0.75), C("head", "Head", 0.75), C("frame", "Frame", 1.0), C("glass", "Glass", 1.15),
            C("u", "U-factor", 0.7, "center", True), C("shgc", "SHGC", 0.6, "center", True),
            C("tempered", "Tempered", 0.8, "center", True), C("remarks", "Remarks", 1.6, hand=True)], windows, "Window", "letter", True,
            ("plan", "elevation")),
        Kind("curtain_wall", "curtain wall", "Curtain wall schedule", [
            C("mark", "Mark", 0.7, "center"), C("qty", "Qty", 0.45, "center"), C("size", "Size (L x H)", 1.6), C("type", "System", 2.6),
            C("area", "Area each", 0.9), C("remarks", "Remarks", 1.8, hand=True)], curtain_walls, "Window", "number", True, ("plan",), prefix="CW"),
        Kind("cabinet", "cabinet", "Cabinet schedule", [
            C("mark", "Code", 0.8), C("qty", "Qty", 0.45, "center"), C("size", "Size (W x H x D)", 2.0), C("type", "Type", 1.7),
            C("row", "Place", 0.7), C("style", "Style", 1.7), C("remarks", "Remarks", 1.4, hand=True)], cabinets, "", "own", True, ("interior",)),
        Kind("finish", "finish", "Siding and trim schedule", [
            C("mark", "Mark", 0.6, "center"), C("what", "What", 0.7), C("style", "Style", 2.4), C("face", "Face", 0.85), C("walls", "Walls", 0.6, "center"),
            C("length", "Wall length", 1.0), C("remarks", "Remarks", 1.8, hand=True)], finishes, "", "number", True, ()),
    ]


def owner_id(item_id):
    """The Rhino object behind an item id, or None."""
    try:
        return System.Guid(item_id.split("#")[0])
    except Exception:
        return None
