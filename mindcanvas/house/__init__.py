"""The house starter (MCHouse) and its views (MCView). Guide: docs/HOUSE.md.

    library/house.json     every starting value (the user's zz_user_house.json lies over it)
    spec.py                values -> a plain list of what a file should hold (no Rhino)
    ledger.py              what this command made in a file, so it never touches the user's things (no Rhino)
    apply.py               puts the list into a Rhino document; undo
    views.py               opens a plan / elevation / section, with its cut plane

wall_height(doc) is what other tools need: the wall height of the level being drawn on.
"""

import json

SECTION = "mindcanvas"
LEVELS = "levels"           # document text: [{"name", "z", "wall", "ceiling"}], inches, bottom to top
LEDGER = "house"            # document text: see ledger.py
NEAR_IN = 0.5


def levels(doc):
    """[{"name", "z", "wall", "ceiling"}] of a file set up with MCHouse (inches; wall: the height of its walls, None on
    the grade and the roof plate; ceiling: the clear height)."""
    raw = doc.Strings.GetValue(SECTION, LEVELS) if doc is not None else None
    try:
        out = json.loads(raw) if isinstance(raw, str) and raw else []
        return [l for l in out if isinstance(l, dict) and "name" in l and "z" in l]
    except ValueError:
        return []


def level_at(doc, z):
    """The level that carries walls at elevation z (inches), or None."""
    return next((l for l in levels(doc) if l.get("wall") and abs(float(l["z"]) - z) <= NEAR_IN), None)


def wall_height(doc):
    """The wall height (inches) of the level the active view draws on, or None: not a house file, or
    the construction plane is on no level."""
    try:
        from .. import units
        view = doc.Views.ActiveView
        found = level_at(doc, units.to_inches(doc, view.ActiveViewport.ConstructionPlane().OriginZ)) if view else None
        return float(found["wall"]) if found else None
    except Exception:
        return None             # only ever a default: never in the way of drawing a wall
