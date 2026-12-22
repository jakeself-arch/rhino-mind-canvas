"""Wall zones: several wall types in one wall, stacked by height, with lines between them that may step.

A wall keeps one line in plan. Its own style is the part at the top; params["zones"] lists the parts below it,
from the bottom up (lengths in inches):

    {"style": "Ext - ...",            any wall style of the library
     "line":  [[0, 24], [120, 48]],   the top of this part: from each station on, this height above the wall's
                                      base ("top": up to the top of the wall). Stations are distances along the
                                      wall's line as drawn, like a window's
     "align": "interior",             which faces line up with the wall's own style: interior (the thicker part
                                      stands out as a ledge) | exterior (flush outside)
     "shift": 0,                      then moved out (+) or in (-)
     "joint": "ledge"}                what finishes the line: ledge (cap flashing) | gap (shadow gap) | none

A wall style can carry "zones" of its own; a wall's params["zones"] replaces them ([] = none).

    model.py    reading and checking the zones, the strips they make of a wall, every edit (plain Python)
    build.py    a build context per part, what each layer covers, cutting layers to it
    joints.py   ledge caps and shadow gaps
    edit.py     the edits on walls of the model, as one undo step each

Layers that both parts share (same material, thickness, options and place) are built once over both, so studs and
gypsum board run through. Corners are worked out height by height (joins/find.py).
"""

from . import model


def of(params, assembly):
    """The raw zones of a wall ([] for a plain wall)."""
    z = params.get("zones")
    if z is None:
        z = (assembly or {}).get("zones")
    return z or []


__all__ = ["model", "of"]
