"""Edits of a run's pieces: each takes the driver's params and its solved run and returns new params
(the old ones are not touched). Plain Python, shared by the commands and the cabinet window."""

import copy

from . import catalog as cat
from . import layout


def _list(params):
    out = copy.deepcopy(params)
    out["pieces"] = [dict(p) for p in params.get("pieces") or []]
    return out


def _new_id(params):
    used = set(str(p.get("id")) for p in params.get("pieces") or [])
    n = 1
    while "p{}".format(n) in used:
        n += 1
    return "p{}".format(n)


def _raw(params, unit):
    """The stored piece of a unit (stored pieces without an id are matched by their order)."""
    if unit is None or unit.piece is None:
        return None
    for n, p in enumerate(params["pieces"]):
        if str(p.get("id") or "p{}".format(n + 1)) == unit.piece["id"]:
            return p
    return None


def _ids(params):
    for n, p in enumerate(params["pieces"]):
        p.setdefault("id", "p{}".format(n + 1))


def _fill(run, row):
    return run.st["base_fill" if row == cat.BASE else "upper_fill"]


def _tidy(params, run, piece):
    """An equal cabinet of the row's usual type needs no piece."""
    if piece.get("width") is None and piece["type"] == _fill(run, piece["row"]) and not cat.type_of(piece["type"]).slot:
        params["pieces"].remove(piece)
    if not params["pieces"]:
        params.pop("pieces")
    return params


def set_type(params, run, unit, type_, width="own"):
    """Make a unit another cabinet. width "own" = the type's own width (equal when it has none),
    a number, or None = equal."""
    t = cat.type_of(type_)
    if unit.row not in t.rows:
        raise layout.LayoutError("A {} does not go in the {} row.".format(t.label.lower(), "wall" if unit.row == cat.UPPER else "bottom"))
    out = _list(params)
    _ids(out)
    p = _raw(out, unit)
    if p is None:
        p = {"id": _new_id(out), "row": unit.row, "at": run.at_drawn(unit), "width": None, "pin": False}
        out["pieces"].append(p)
    same_size = p.get("type") is not None and p.get("width") is not None and cat.type_of(p["type"]).width == t.width
    p["type"] = type_
    p.pop("equal", None)
    if width == "own":
        if not same_size:
            p["width"] = t.width
    else:
        p["width"] = None if width is None else layout.length(width, t.label + " width", 1, 240)
    if p["width"] is None:
        p["pin"] = False
        if t.width:
            p["equal"] = True
    return _tidy(out, run, p)


def set_width(params, run, unit, width):
    """Type a cabinet's width: it keeps it and the equal ones share the rest. None = equal again."""
    if unit.strip:
        raise layout.LayoutError("Fillers and end panels take the space that is left; change the run's ends instead.")
    type_ = unit.type
    if unit.piece is not None and unit.piece.get("auto"):
        raise layout.LayoutError("The hood opening follows the range under it.")
    out = _list(params)
    _ids(out)
    p = _raw(out, unit)
    if p is None:
        p = {"id": _new_id(out), "row": unit.row, "type": type_, "at": run.at_drawn(unit), "pin": False}
        out["pieces"].append(p)
    t = cat.type_of(type_)
    p["width"] = None if width is None else layout.length(width, t.label + " width", 1, 240)
    if width is None:
        p["pin"] = False
        if t.width:
            p["equal"] = True
    else:
        p.pop("equal", None)
    return _tidy(out, run, p)


def put(params, run, row, at, type_, width="own", pin=False):
    """Place a new piece with its center at `at` (inches along the line as drawn)."""
    t = cat.type_of(type_)
    if row not in t.rows:
        row = t.rows[0]
    out = _list(params)
    _ids(out)
    w = t.width if width == "own" else (None if width is None else layout.length(width, t.label + " width", 1, 240))
    p = {"id": _new_id(out), "row": row, "type": type_, "at": round(float(at), 4), "width": w, "pin": bool(pin) and w is not None}
    if w is None and t.width:
        p["equal"] = True
    out["pieces"].append(p)
    return out


def move(params, run, unit, at, pin=None):
    """Move a placed piece's center to `at` (as drawn); pin True keeps it exactly there."""
    out = _list(params)
    _ids(out)
    p = _raw(out, unit)
    if p is None:
        raise layout.LayoutError("Only a placed cabinet can be moved; give this one a type or a width first.")
    p["at"] = round(float(at), 4)
    if pin is not None:
        p["pin"] = bool(pin) and p.get("width") is not None
    return out


def set_pin(params, run, unit, on):
    """Pin a unit where it stands now (it gets its present width when it was an equal one)."""
    out = _list(params)
    _ids(out)
    p = _raw(out, unit)
    if p is None:
        if not on:
            return out
        p = {"id": _new_id(out), "row": unit.row, "type": unit.type}
        out["pieces"].append(p)
    p["at"] = run.at_drawn(unit)
    if on and p.get("width") is None:
        p["width"] = round(unit.width, 4)
        p.pop("equal", None)
    p["pin"] = bool(on)
    return out


def remove(params, run, unit):
    """Back to an equal cabinet."""
    out = _list(params)
    _ids(out)
    p = _raw(out, unit)
    if p is not None:
        out["pieces"].remove(p)
    if not out["pieces"]:
        out.pop("pieces")
    return out


def equalize(params, row=None):
    """Drop typed widths and pins: every cabinet of the row (both rows) shares the run equally.
    Openings for fixtures keep their width."""
    out = _list(params)
    _ids(out)
    keep = []
    for p in out["pieces"]:
        t = cat.type_of(p["type"])
        if row is None or (p.get("row") or t.rows[0]) == row:
            p["pin"] = False
            if not t.slot:
                p["width"] = None
                if t.width:
                    p["equal"] = True
        keep.append(p)
    out["pieces"] = keep
    if not keep:
        out.pop("pieces")
    return out
