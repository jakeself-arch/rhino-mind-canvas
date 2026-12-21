"""What a cabinet style holds. A style is a library assembly of kind "cabinet"
(library/assemblies/cabinets.json); runs name their style, so editing it changes every run that
uses it. A run can be detached: it keeps a copy of the style in params["own_style"], tagged with the
style it came from, and ignores the library until it is given another style or attached again.
Plain Python."""

import copy

from .. import units

FRONTS = ("slab", "shaker", "slim_shaker", "raised", "beaded", "beadboard", "louver")
DRAWERS = ("match", "slab")
OVERLAYS = ("full", "traditional", "inset")
PULLS = ("bar", "knob", "cup", "edge", "none")
TOES = ("recessed", "plinth", "legs", "floating")
OWN = "own_style"

DEFAULTS = {
    "front": "shaker",               # door look
    "drawer_front": "match",         # match the doors | slab
    "rail": 2.25,                    # width of a framed door's rails and stiles
    "overlay": "full",               # full | traditional (face frame shows) | inset (flush in the frame)
    "pull": "bar",
    "pull_length": 6,
    "front_material": "Cabinet Paint - White",
    "upper_material": None,          # wall cabinets in another finish (None = the same)
    "interior_material": "Cabinet Interior",
    "pull_material": "Cabinet Pull - Brushed Nickel",
    "toe": "recessed",
    "toe_height": 4.5,
    "toe_setback": 3,
    "toe_material": None,            # None = the fronts' material
    "counter_material": "Counter - White Quartz",
    "counter_thickness": 1.5,
    "counter_overhang": 1.5,
    "shelf_material": None,          # open boards (None = the wall cabinets' finish)
    "shelf_thickness": 1.5,          # floating shelves; boards on brackets, rods and frames are 1 thick at most
    "backsplash": 0,                 # height of a splash in the counter's material (0 = none)
    "crown": 0,                      # height of a crown on wall and tall cabinets (0 = none)
}
LABELS = [
    ("front", "Door look", "choice", FRONTS), ("drawer_front", "Drawer fronts", "choice", DRAWERS),
    ("rail", "Rail width", "length", None), ("overlay", "Overlay", "choice", OVERLAYS),
    ("pull", "Hardware", "choice", PULLS), ("pull_length", "Pull length", "length", None),
    ("front_material", "Finish", "material", "Cabinet "), ("upper_material", "Wall cabinet finish", "material", "Cabinet "),
    ("pull_material", "Hardware finish", "material", "Cabinet Pull"),
    ("shelf_material", "Open shelves", "material", "Cabinet "), ("shelf_thickness", "Floating shelf thickness", "length", None),
    ("counter_material", "Counter", "material", "Counter"), ("counter_thickness", "Counter thickness", "length", None),
    ("counter_overhang", "Counter overhang", "length", None), ("backsplash", "Splash height", "length", None),
    ("toe", "Base", "choice", TOES), ("toe_height", "Toe kick height", "length", None),
    ("crown", "Crown height", "length", None),
]
_CHOICES = dict((k, c) for k, _, t, c in LABELS if t == "choice")
_RANGE = {"shelf_thickness": (0.5, 6), "rail": (0.25, 6), "pull_length": (1, 60), "toe_height": (0, 24), "toe_setback": (0, 12),
          "counter_thickness": (0.25, 8), "counter_overhang": (0, 12), "backsplash": (0, 60), "crown": (0, 18)}


class StyleError(ValueError):
    pass


def checked(values):
    """The style's keys of a dict, checked and with lengths in inches. Raises StyleError."""
    out = {}
    for k, v in values.items():
        if k not in DEFAULTS:
            continue
        if k in _CHOICES:
            if v not in _CHOICES[k]:
                raise StyleError("{} must be one of {}, not '{}'.".format(k.replace("_", " "), ", ".join(_CHOICES[k]), v))
        elif k in _RANGE:
            try:
                v = round(units.parse_length(v), 4)
            except (TypeError, ValueError):
                raise StyleError("{}: '{}' is not a length.".format(k.replace("_", " "), v))
            lo, hi = _RANGE[k]
            if not lo <= v <= hi:
                raise StyleError("{} must be between {} and {}.".format(
                    k.replace("_", " "), units.format_inches(lo), units.format_inches(hi)))
        elif v is not None and not isinstance(v, str):
            raise StyleError("{} must be a material name.".format(k.replace("_", " ")))
        elif not v and k in ("front_material", "interior_material", "pull_material", "counter_material"):
            raise StyleError("{} needs a material.".format(k.replace("_", " ")))
        out[k] = v
    return out


def merged(definition):
    """DEFAULTS <- a style definition, checked."""
    out = copy.deepcopy(DEFAULTS)
    out.update(checked(definition or {}))
    if out["front"] == "slim_shaker" and "rail" not in (definition or {}):
        out["rail"] = 0.75
    return out


def is_detached(name, params):
    own = params.get(OWN)
    return isinstance(own, dict) and own.get("from") == name


def effective(name, definition, params):
    """The style a run is built with: its own copy when detached, else the library's."""
    return merged(params[OWN] if is_detached(name, params) else definition)


def detached(name, definition, params, changes=None):
    """params["own_style"] of a run detached from style `name` (with changes to its copy)."""
    own = effective(name, definition, params)
    own.update(checked(changes or {}))
    own["from"] = name
    return own


def edited(definition, changes):
    """A style definition with changes; other keys (kind, notes) stay. Raises StyleError."""
    out = copy.deepcopy(definition or {})
    out.update(checked(changes))
    merged(out)
    return out


NAMES = {"slab": "Flat", "shaker": "Shaker", "slim_shaker": "Slim shaker", "raised": "Raised panel", "beaded": "Beaded",
         "beadboard": "Beadboard", "louver": "Louvered"}


def finish_name(material):
    """'Cabinet Paint - White' -> 'White'."""
    return str(material or "").split(" - ")[-1]


def summary(definition):
    """'Shaker, White, full overlay'."""
    st = merged(definition)
    return "{}, {}, {}".format(NAMES[st["front"]], finish_name(st["front_material"]),
                               {"full": "full overlay", "traditional": "face frame", "inset": "inset"}[st["overlay"]])
