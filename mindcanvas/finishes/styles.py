"""Siding and trim styles: records in library/finishes/*.json and the model's own. A wall stores only a
style's NAME (params["extras"], see edit.py), so changing a style changes every wall that uses it;
detaching gives a wall a style of its own.

    {"type": "siding", "joint": ..., "board": ..., ...}     keys: SIDING below, patterns.py
    {"type": "trim", "material": ..., "base": {"profile": ...}, "casing": {...}, ...}   trimplan.py

`resolve` turns a record into plain numbers (inches) and raises StyleError with a readable message
when a value makes no sense, before anything in the model is touched.
"""

import copy
import json

from .. import units
from . import patterns

SECTION = "finishes"
ENTRY = ("mindcanvas", "finishes")     # document text of the model's own styles
TYPES = ("siding", "trim")


class StyleError(ValueError):
    pass


SIDING = {
    "type": "siding",
    "direction": "horizontal",     # horizontal | vertical
    "joint": "square",             # square | v | lap | dutch | batten | shingle
    "board": 5.125,                # face width; a list repeats; shingles: the exposure
    "gap": 0.125,                  # square: gap after a board; v: groove width; batten: board spacing
    "gap_depth": 0.375,            # how deep the gap / groove goes
    "open": False,                 # square: nothing behind the gap (rainscreen boards, slats)
    "thickness": 0.75,             # how far the boards stand out from the wall
    "step": 0.5,                   # lap / shingle: the butt that shows; dutch: depth of the cove
    "cove": 1.0,                   # dutch: height of the cove
    "batten": 2.5, "batten_thickness": 0.75,
    "shingle": [3.0, 8.0],         # shingle: narrowest, widest
    "gaps": [0.125, 0.25],         # shingle: gap between neighbours
    "offset": 1.5,                 # shingle: joints clear the course below by this
    "stagger": 0.0,                # shingle: butts lifted at random up to this
    "rough": False,                # shingle: split shakes, uneven thickness
    "seed": 1,
    "material": "Cedar Siding",
}
JOINTS = {"horizontal": ("square", "v", "lap", "dutch", "shingle"), "vertical": ("square", "v", "batten")}

# what MCSiding offers for each joint: (key, label, smallest, largest)
FIELDS = {
    "square": [("board", "BoardFace", 0.5, 24.0), ("gap", "Gap", 0.0, 6.0), ("gap_depth", "GapDepth", 0.0, 3.0),
               ("thickness", "Thickness", 0.125, 6.0)],
    "v": [("board", "BoardFace", 1.0, 24.0), ("gap", "GrooveWidth", 0.0625, 2.0), ("gap_depth", "GrooveDepth", 0.03125, 2.0),
          ("thickness", "Thickness", 0.125, 6.0)],
    "lap": [("board", "Exposure", 1.0, 24.0), ("step", "Butt", 0.0625, 2.0), ("thickness", "Thickness", 0.125, 4.0)],
    "dutch": [("board", "Exposure", 2.0, 24.0), ("cove", "Cove", 0.25, 6.0), ("step", "CoveDepth", 0.0625, 2.0),
              ("thickness", "Thickness", 0.125, 4.0)],
    "batten": [("board", "Board", 2.0, 48.0), ("gap", "BoardSpacing", 0.0, 3.0), ("batten", "Batten", 0.5, 12.0),
               ("batten_thickness", "BattenThickness", 0.125, 3.0), ("thickness", "Thickness", 0.125, 4.0)],
    "shingle": [("board", "Exposure", 2.0, 18.0), ("step", "Butt", 0.0625, 2.0), ("stagger", "Stagger", 0.0, 3.0),
                ("thickness", "Thickness", 0.125, 3.0)],
}
TRIM_PARTS = ("base", "casing", "crown", "rail", "corner", "inside")
FLAT = {"type": "rect", "width": 0.75, "depth": 0.75}


def names(lib, type_):
    return sorted(n for n, s in lib.data.get(SECTION, {}).items() if s.get("type", "siding") == type_)


def record(lib, name):
    s = lib.data.get(SECTION, {}).get(name)
    if s is None:
        raise StyleError("The style '{}' is not in the library any more.".format(name))
    return s


def default_face(rec):
    """The face a style goes on when a wall is given without one."""
    return rec.get("face") or ("exterior" if rec.get("type", "siding") == "siding" else "interior")


def style_of(lib, spec):
    """The record a wall's extra uses."""
    return record(lib, (spec.get("options") or {}).get("style"))


# -- the model's own styles ----------------------------------------------------------------------------
# A style edited or added in a model is saved IN the model (document text mindcanvas / finishes: JSON
# {"styles": {name: record}, "profiles": {name: definition}}) and laid over the library files. The files
# are never touched, other models keep the shipped version, and the .3dm carries its own styles.
def raw(doc):
    try:
        v = doc.Strings.GetValue(*ENTRY)
    except AttributeError:          # no document text (offline)
        return ""
    return v if isinstance(v, str) else ""


def table(doc):
    """{"styles": {...}, "profiles": {...}} saved in the model; anything unreadable is left out."""
    out = {"styles": {}, "profiles": {}}
    try:
        data = json.loads(raw(doc) or "{}")
        for k in out:
            out[k] = dict((n, d) for n, d in (data.get(k) or {}).items() if isinstance(d, dict))
    except (ValueError, AttributeError):
        print("Mind Canvas: the siding and trim styles saved in this model could not be read; the library's are used.")
    return out


def library_of(doc, lib):
    """The library with the model's own siding / trim styles and profiles laid over it. The shared library
    object is not changed."""
    key = raw(doc)
    if not key:
        return lib
    hit = getattr(lib, "_finishes", None)
    if hit is not None and hit[0] == key and hit[1] is lib.data.get(SECTION) and hit[2] is lib.data["profiles"]:
        return hit[3]
    view = with_table(lib, table(doc))
    lib._finishes = (key, lib.data.get(SECTION), lib.data["profiles"], view)
    return view


def with_table(lib, t):
    view = copy.copy(lib)
    view.data = dict(lib.data)
    view.data[SECTION] = dict(lib.data.get(SECTION, {}), **t["styles"])
    view.data["profiles"] = dict(lib.data["profiles"], **t["profiles"])
    return view


def _on_undo(sender, e):
    """Undo / Redo of a style edit: put the table of before back and remember the other way."""
    try:
        now = raw(e.Document)
        e.Document.AddCustomUndoEvent("Mind Canvas siding and trim styles", _on_undo, now)
        _store(e.Document, e.Tag or "")
    except Exception as ex:
        print("Mind Canvas siding and trim styles (undo): {}".format(ex))


def _store(doc, text):
    if text:
        doc.Strings.SetString(ENTRY[0], ENTRY[1], text)
    else:
        doc.Strings.Delete(*ENTRY)


def write_table(doc, t):
    """Save the model's styles, inside the current undo step."""
    t = dict((k, v) for k, v in t.items() if v)
    new = json.dumps(t, sort_keys=True) if t else ""
    old = raw(doc)
    if new == old:
        return
    try:
        doc.AddCustomUndoEvent("Mind Canvas siding and trim styles", _on_undo, old)
    except Exception as ex:
        print("Mind Canvas: this style edit can't be undone with Undo ({})".format(ex))
    _store(doc, new)


def profiles_used(rec):
    """Names of the profiles a trim record uses."""
    out = []
    for v in rec.values():
        if isinstance(v, dict):
            out += ([v["profile"]] if v.get("profile") else []) + profiles_used(v)
        elif isinstance(v, list):
            out += [n for x in v if isinstance(x, dict) for n in profiles_used({"x": x})]
    return out


def _num(rec, key, lo, hi, label=None):
    try:
        v = units.parse_length(rec[key])
    except (TypeError, ValueError, ZeroDivisionError):
        raise StyleError("{}: '{}' is not a length.".format(label or key, rec.get(key)))
    if not (lo - 1e-9 <= v <= hi + 1e-9):      # also false for nan
        raise StyleError("{} must be between {} and {}.".format(
            label or key, units.format_inches(lo, 32), units.format_inches(hi, 32)))
    return v


def _pair(rec, key, lo, hi):
    v = rec[key]
    if not isinstance(v, (list, tuple)) or len(v) != 2:
        raise StyleError("{} needs two lengths.".format(key))
    a, b = [_num({key: x}, key, lo, hi) for x in v]
    return [min(a, b), max(a, b)]


def siding(rec):
    """A siding record as numbers, checked."""
    st = dict(SIDING)
    st.update(rec or {})
    d, j = st["direction"], st["joint"]
    if d not in JOINTS or j not in JOINTS[d]:
        raise StyleError("A {} pattern can't have the joint '{}'.".format(d, j))
    lim = dict((k, (lab, a, b)) for k, lab, a, b in FIELDS[j])
    bs = st["board"] if isinstance(st["board"], (list, tuple)) else [st["board"]]
    if not bs:
        raise StyleError("The style needs a board width.")
    lab, a, b = lim["board"]
    ws = [_num({"board": x}, "board", a, b, lab) for x in bs]
    st["board"] = ws if len(ws) > 1 else ws[0]
    for k in ("gap", "gap_depth", "thickness", "step", "cove", "batten", "batten_thickness", "offset", "stagger"):
        lab, a, b = lim.get(k, (k, 0.0, 48.0))
        st[k] = _num(st, k, a, b, lab)
    st["shingle"] = _pair(st, "shingle", 1.0, 24.0)
    st["gaps"] = _pair(st, "gaps", 0.0, 1.0)
    T = st["thickness"]
    if j in ("lap", "dutch", "shingle") and st["step"] >= T:
        raise StyleError("The butt must be less than the thickness ({}).".format(units.format_inches(T, 32)))
    if j in ("square", "v") and not st["open"] and st["gap"] > 0 and st["gap_depth"] >= T:
        raise StyleError("The gap can't be deeper than the boards ({}).".format(units.format_inches(T, 32)))
    if j == "batten" and st["batten"] <= st["gap"]:
        raise StyleError("The battens must be wider than the space between the boards.")
    if j == "batten" and min(ws) + st["gap"] <= st["batten"]:
        raise StyleError("The boards must be wider than the battens.")
    if j == "shingle":
        st["offset"] = min(st["offset"], 0.45 * st["shingle"][0])
        if st["stagger"] > 0.4 * min(ws):
            raise StyleError("Stagger must be less than 40% of the exposure.")
    return st


# -- trim ---------------------------------------------------------------------------------------------
def outline(defn):
    """[(out, up)] of a library profile (its outer outline), in inches."""
    k = defn.get("type")
    L = lambda key: units.parse_length(defn[key])
    if k == "custom":
        pts = [(units.parse_length(x), units.parse_length(y)) for x, y in (defn.get("loops") or [defn["points"]])[0]]
        if len(pts) > 1 and pts[0] == pts[-1]:
            pts.pop()
        return pts
    if k == "rect":
        w, d = L("width"), L("depth")
        return [(0.0, 0.0), (w, 0.0), (w, d), (0.0, d)]
    if k == "angle":
        a, b, t = L("a"), L("b"), L("t")
        return [(0.0, 0.0), (a, 0.0), (a, t), (t, t), (t, b), (0.0, b)]
    raise StyleError("The profile type '{}' can't be used as trim.".format(k))


def shape(lib, name, down=False):
    """A profile as (a, y) points for trimplan. down: drawn hanging from its top (crowns)."""
    defn = lib.data["profiles"].get(name)
    if defn is None:
        raise StyleError("The trim profile '{}' is not in the library.".format(name))
    try:
        pts = outline(defn)
    except (KeyError, TypeError, ValueError) as ex:
        raise StyleError("The trim profile '{}' can't be read ({}).".format(name, ex))
    ups = [y for _, y in pts]
    if down:
        off = max(ups) if min(ups) >= -1e-9 else 0.0         # drawn from its bottom: hang it
        sh = [(off - y, x) for x, y in pts]
    else:
        sh = [(y, x) for x, y in pts]
    if len(sh) < 3 or max(a for a, _ in sh) <= 0 or max(y for _, y in sh) <= 0:
        raise StyleError("The trim profile '{}' has no size.".format(name))
    return sh


def _part(lib, rec, st, key, down=False):
    p = dict(rec)
    p["shape"] = shape(lib, p.get("profile"), down)
    p["material"] = p.get("material") or st.get("material") or lib.data["profiles"][p["profile"]].get("material") or "Wood Trim"
    return p


def trim(lib, rec):
    """A trim record as numbers + shapes, checked."""
    st = {"type": "trim", "material": rec.get("material")}
    for key in TRIM_PARTS:
        v = rec.get(key)
        if not v:
            continue
        if isinstance(v, str):
            v = {"profile": v}
        if key == "inside":
            size = _num({"size": v.get("size", 0.75)}, "size", 0.25, 6.0, "Inside corner")
            st[key] = {"size": size, "profile": "inside corner", "material": v.get("material") or st["material"] or "Wood Trim"}
            continue
        p = _part(lib, v, st, key, down=(key == "crown"))
        if key == "rail":
            p["at"] = _num({"at": v.get("at", 36)}, "at", 0.0, 240.0, "Rail height")
        if key == "casing":
            p["reveal"] = _num({"r": v.get("reveal", 0.1875)}, "r", -1.0, 3.0, "Reveal")
            p["join"] = v.get("join", "miter")
            p["window"] = v.get("window", "frame")
            if p["join"] not in ("miter", "butt") or p["window"] not in ("frame", "stool", "open"):
                raise StyleError("Unknown casing layout.")
            if p["join"] == "miter" and p["window"] == "stool":
                pass                                        # mitered head on legs that stand on the stool
            p["head"] = []
            for h in v.get("head") or []:
                q = _part(lib, h, p, "head")
                q["overhang"] = _num({"o": h.get("overhang", 0)}, "o", 0.0, 12.0, "Overhang")
                p["head"].append(q)
            s = dict({"thickness": 0.75, "nose": 1.25, "horn": 0.75}, **(v.get("stool") or {}))
            p["stool"] = dict((k, _num(s, k, 0.125, 8.0, "Stool " + k)) for k in ("thickness", "nose", "horn"))
            p["apron"] = _part(lib, v["apron"], p, "apron", down=True) if v.get("apron") else None
        st[key] = p
    return st


def resolve(lib, rec):
    return trim(lib, rec) if rec.get("type") == "trim" else siding(rec)


def describe(rec):
    """One short fact for a style row: '1x6 face 5-1/8"' and the like."""
    f = lambda v: units.format_inches(units.parse_length(v), 32)
    if rec.get("type") == "trim":
        parts = [p for p in TRIM_PARTS if rec.get(p)]
        return ", ".join(p if p != "inside" else "inside corners" for p in parts)
    st = dict(SIDING, **rec)
    b = st["board"]
    b = "/".join(f(x) for x in b) if isinstance(b, (list, tuple)) else f(b)
    return "{}{}".format(b, {"lap": " exposure", "dutch": " exposure", "shingle": " exposure"}.get(st["joint"], " face"))


def edited(rec, changes):
    """A copy of a record with some keys changed (None removes one)."""
    out = copy.deepcopy(rec)
    for k, v in changes.items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = v
    return out


def free_name(lib, base):
    ns = lib.data.get(SECTION, {})
    n, i = base, 2
    while n in ns:
        n, i = "{} ({})".format(base, i), i + 1
    return n


def projection(st):
    return patterns.projection(st)
