"""What a house file should hold, worked out from library/house.json and the library: plain dicts, lengths in
inches, no Rhino. apply.py puts it into a document; tests/offline/test_house.py checks it.

    config()                    the values (library/house.json <- zz_user_house.json in the user's own library folder)
    make(cfg, lib, choices)     -> Spec. choices: what one file changed ("stories", "ceiling", "ceilings", "grade",
                                "floor")
"""

import copy
import json
import os
import re

from .. import library, units

FILE = "house.json"
USER_FILE = "zz_user_house.json"
FRAMED = ("joists", "framing")
MAX_CEILING_IN, MIN_CEILING_IN = 40 * 12.0, 72.0


class SpecError(Exception):
    """A value that can't be used; the message is shown as it is."""


def merge(base, over):
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def _read(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except ValueError as ex:
        raise SpecError("{} could not be read: {}".format(os.path.basename(path), ex))
    if not isinstance(data, dict):
        raise SpecError("{} should hold a table of values.".format(os.path.basename(path)))
    return data


def user_dir():
    """The user's own library folder: apart from the versions once MCGetUpdates installs them (library.USER_DIR)."""
    return getattr(library, "USER_DIR", library.LIBRARY_DIR)


def config(directory=None):
    cfg = _read(os.path.join(directory or library.LIBRARY_DIR, FILE))
    user = os.path.join(directory or user_dir(), USER_FILE)
    return merge(cfg, _read(user)) if os.path.exists(user) else cfg


def keep(changes, directory=None):
    """Lay values over the user's own file, for the next houses. Returns its path."""
    folder = directory or user_dir()
    if not os.path.isdir(folder):
        os.makedirs(folder)
    path = os.path.join(folder, USER_FILE)
    data = merge(_read(path) if os.path.exists(path) else {}, changes)
    if "ceiling" in changes.get("levels", {}):          # one height for all: earlier ones for single levels are over
        data["levels"]["ceilings"] = dict(changes["levels"].get("ceilings") or {})
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)
    return path


def inches(value, what):
    try:
        return units.parse_length(value)
    except (ValueError, ZeroDivisionError):
        raise SpecError("{}: '{}' is not a length. Try 9'-1 1/8\".".format(what, value))


def typed(text):
    """A height typed by a person: 9'-1 1/8", 9'1.125", 109.125". A bare number is feet."""
    s = str(text).strip()
    if re.match(r"^-?\d+(\.\d*)?$", s):
        return float(s) * 12.0
    return inches(s, "This height")


def show(v):
    """109.125 -> 9'-1 1/8\""""
    return units.format_inches(v, 32) if abs(v) >= 12 else ("-" if v < 0 else "") + "0'-" + units.format_inches(abs(v), 32).replace("-", " ")


# -- levels ---------------------------------------------------------------------------------------------------
def floor_depth(lib, name):
    """From the top of the wall plates to the top of a floor: its framing and everything above it."""
    total, seen = 0.0, False
    for layer in lib.assembly(name).get("layers") or []:
        layer = lib.resolve_layer(layer)
        total += units.parse_length(layer.get("thickness", 0))
        if layer.get("component") in FRAMED:
            seen = True
            break
    if not seen:
        raise SpecError("The floor style '{}' has no framing.".format(name))
    return total


def framed_floors(lib):
    """The floor styles that can carry an upper level."""
    return [n for n in lib.assemblies("floor")
            if any(lib.resolve_layer(l).get("component") in FRAMED for l in lib.assembly(n).get("layers") or [])]


def trusses(lib):
    """[(depth in inches, floor style)] of the open web truss floors, shallow to deep."""
    out = []
    for name in framed_floors(lib):
        for layer in lib.assembly(name).get("layers") or []:
            layer = lib.resolve_layer(layer)
            if layer.get("component") in FRAMED and (layer.get("options") or {}).get("system") == "truss":
                out.append((units.parse_length(layer.get("thickness", 0)), name))
    return sorted(out)


def ceiling_board(lib, name):
    """What hangs under the framing of a floor style."""
    total, under = 0.0, False
    for layer in lib.assembly(name).get("layers") or []:
        layer = lib.resolve_layer(layer)
        if under:
            total += units.parse_length(layer.get("thickness", 0))
        under = under or layer.get("component") in FRAMED
    return total


def _ceiling(cfg, choices, n):
    """Clear height of level n: this file's own for that level, this file's for all, then the values file's."""
    c, key = cfg["levels"], str(n)
    one = (choices.get("ceilings") or {}).get(key)
    if one is None:
        one = choices.get("ceiling")
    if one is None:
        one = (c.get("ceilings") or {}).get(key, c["ceiling"])
    h = inches(one, "Ceiling height of level {}".format(n))
    if not MIN_CEILING_IN <= h <= MAX_CEILING_IN:
        raise SpecError("The ceiling of level {} would be {} high. Use 6' to 40'.".format(n, show(h)))
    return h


def make_levels(cfg, lib, choices):
    c = cfg["levels"]
    stories = int(choices.get("stories") or c["stories"])
    if not 1 <= stories <= int(c.get("max_stories", 3)):
        raise SpecError("A house here has 1 to {} stories.".format(c.get("max_stories", 3)))
    z = inches(c["first_floor"], "First floor")
    grade = inches(choices.get("grade", c["grade"]), "Grade")
    floor = choices.get("floor") or cfg["current_styles"]["floor"]
    if floor not in lib.assemblies("floor"):
        raise SpecError("There is no floor style called {}.".format(floor))
    depth = floor_depth(lib, floor)
    # a level is the top of the subfloor; its walls carry the plate above the finish floor, the clear height and the board
    around = inches(c.get("finish_floor", 0), "Finish floor") + ceiling_board(lib, floor)
    out = [{"name": "Grade", "z": z + grade, "wall": None}]
    for n in range(1, stories + 1):
        ceiling = _ceiling(cfg, choices, n)
        h = round(ceiling + around, 5)
        out.append({"name": "Level {}".format(n), "z": z, "wall": h, "ceiling": ceiling})
        z += h + (depth if n < stories else 0.0)
    out.append({"name": "Roof plate", "z": z, "wall": None})
    for l in out:
        l["z"] = round(l["z"], 5)
    return out


# -- views ------------------------------------------------------------------------------------------------------
# where the camera looks, which way is up, and the drawing plane's x axis (its y axis is `up`)
LOOK = {"north": ((0, 1, 0), (1, 0, 0)), "south": ((0, -1, 0), (-1, 0, 0)),
        "east": ((1, 0, 0), (0, -1, 0)), "west": ((-1, 0, 0), (0, 1, 0))}
FACES = [("North", "south"), ("South", "north"), ("East", "west"), ("West", "east")]     # the north side is seen looking south


def _upright(name, kind, look, box, display):
    d, x = LOOK[look]
    return {"name": name, "kind": kind, "dir": d, "up": (0, 0, 1), "x": x, "box": box, "display": display,
            "plane_z": 0.0, "level": None, "cut_z": None}


def make_views(cfg, levels):
    c = cfg["views"]
    w, d = [inches(v, "House size") / 2 for v in c["house"]]
    m = inches(c["margin"], "Margin")
    low, top = levels[0]["z"], levels[-1]["z"]
    box = [[-w - m, -d - m, low - m / 2], [w + m, d + m, top + 1.5 * m]]
    out = []
    for l in levels:
        if l["wall"] or l is levels[-1]:
            cut = l["z"] + inches(c["plan_cut"], "Plan cut") if l["wall"] else None
            out.append({"name": "Plan - {}".format(l["name"] if l["wall"] else "Roof"), "kind": "plan", "dir": (0, 0, -1),
                        "up": (0, 1, 0), "x": (1, 0, 0), "box": box, "display": c["drawn"], "plane_z": l["z"],
                        "level": l["name"], "cut_z": cut})
    for side, look in FACES:
        out.append(_upright("Elevation - " + side, "elevation", look, box, c["drawn"]))
    for name, look in c["sections"].items():
        if look not in LOOK:
            raise SpecError("{} should look north, south, east or west.".format(name))
        out.append(_upright(name, "section", look, box, c["drawn"]))
    out.append({"name": "3D", "kind": "3d", "dir": (-0.55, 0.72, -0.42), "up": (0, 0, 1), "x": (1, 0, 0), "box": box,
                "display": c["model"], "plane_z": levels[1]["z"], "level": levels[1]["name"], "cut_z": None, "lens": float(c["lens"])})
    for v in out:
        v["cut_layer"] = cfg["cut_layer"]
    return out


# -- dimension styles ----------------------------------------------------------------------------------------------
def _exponent(fraction):
    n = 0
    while 2 ** n < int(fraction):
        n += 1
    if 2 ** n != int(fraction):
        raise SpecError("Fractions are 2, 4, 8, 16 or 32, not {}.".format(fraction))
    return n


def make_dimensions(cfg, scale_of):
    """One style per drawing scale (the ratio comes from the drawing style of that name) and one at paper size."""
    c = cfg["dimensions"]
    sizes = dict((k, inches(c[k], "Dimension " + k)) for k in
                 ("text", "tick", "arrow", "gap", "past_line", "past_dimension", "offset"))
    out = []
    for name in list(c["scales"]) + [c["paper"]]:
        ratio = 1.0 if name == c["paper"] else scale_of(name)
        if not ratio:
            raise SpecError("There is no drawing scale called {} in library/styles.".format(name))
        out.append(dict(sizes, name=name, scale=float(ratio), font=c["font"], resolution=_exponent(c["fraction"])))
    return out


def scale_of(lib):
    def ratio(name):
        d = lib.data["styles"].get(name)
        while d and "scale" not in d:
            d = lib.data["styles"].get(d.get("extends"))
        return d["scale"] if d else None
    return ratio


# -- the whole list ---------------------------------------------------------------------------------------------------
class Spec(object):
    pass


def make(cfg, lib, choices=None):
    s = Spec()
    s.cfg, s.choices = cfg, dict(choices or {})
    s.levels = make_levels(cfg, lib, s.choices)
    s.views = make_views(cfg, s.levels)
    s.dimensions = make_dimensions(cfg, scale_of(lib))
    s.current_dimension = cfg["dimensions"]["current"]
    s.linetypes = dict((n, [float(v) for v in p]) for n, p in cfg["linetypes"].items())
    s.layers = []
    for path, d in cfg["layers"].items():
        s.layers.append({"path": path, "color": [int(v) for v in d["color"]], "print": float(d["print"]), "linetype": d.get("linetype")})
    known = [l["path"] for l in s.layers]
    for l in s.layers:
        if "::" in l["path"] and l["path"].rsplit("::", 1)[0] not in known:
            raise SpecError("The layer {} has no parent in the list.".format(l["path"]))
        if l["linetype"] and l["linetype"] not in s.linetypes:
            raise SpecError("The layer {} uses a linetype that isn't in the list: {}.".format(l["path"], l["linetype"]))
    if cfg["cut_layer"] not in known:
        raise SpecError("The cut planes' layer {} isn't in the list.".format(cfg["cut_layer"]))
    s.styles, s.missing = {}, []
    for kind, name in dict(cfg["current_styles"], **({"floor": s.choices["floor"]} if s.choices.get("floor") else {})).items():
        if name in lib.assemblies(kind):
            s.styles[kind] = name
        else:
            s.missing.append(name)
    s.units = cfg["units"]
    s.fraction = _exponent(cfg["units"]["fraction"])
    return s
