"""Where appliances, sinks and tile attach to a run of cabinets. Plain Python.

The cabinets only leave the opening: a range, dishwasher, refrigerator, sink ... is a Slot with its
place and clear size. A fixture tool can use a run in two ways:

1. `slots(run)` lists every slot of a solved run; kinds.cabinet.slots(ctx) gives the same with
   Rhino planes. Place your own objects there (Slot.id is stable while the piece exists).

2. `register(name, fn)`: fn(slot, style) -> Fit, called when the run is built, so the fixture moves
   and rebuilds with the cabinets. Until something is registered for a name the slot stays
   an empty opening (sinks and cooktops: an uncut counter).

    def farm_sink(slot, style):
        fit = Fit()
        fit.solids["Fireclay"] = [shapes.box(2, slot.width - 2, -slot.depth - 1, -4, 26, 36)]
        fit.counter_cut = (2, slot.width - 2, -slot.depth - 3, -4)
        return fit

Coordinates are the slot's own, in inches: x = 0 at its left side (seen from the front) .. width,
y = 0 at the wall and negative toward the room, z above the floor.
"""

from . import catalog as cat

REGISTRY = {}


class Slot(object):
    """An opening for a fixture. origin = plan point of its left back corner, X = right, F = toward
    the room (unit vectors); z0..z1 = its clear height; counter = the counter's top over it (None:
    the counter stops at the opening)."""

    def __init__(self, name, id_, origin, X, F, width, depth, z0, z1, counter):
        self.name, self.id = name, id_
        self.origin, self.X, self.F = origin, X, F
        self.width, self.depth, self.z0, self.z1, self.counter = width, depth, z0, z1, counter

    def __repr__(self):
        return "<Slot {} {:.2f} x {:.2f}>".format(self.name, self.width, self.z1 - self.z0)


class Fit(object):
    """What a fixture adds: solids {material: [solid]} (shapes.py), and a rectangle (x0, x1, y0, y1)
    cut out of the counter."""

    def __init__(self):
        self.solids = {}
        self.counter_cut = None


def register(name, fn):
    REGISTRY[name] = fn


def unregister(name):
    REGISTRY.pop(name, None)


def slot_of(run, style, u):
    """The Slot of a unit, or None for a cabinet without one."""
    if u.strip or not cat.type_of(u.type).slot:
        return None
    from . import shapes
    leg = run.path.legs[u.leg]
    st = run.st
    top = st["base_height"] + (style["counter_thickness"] if st["counter"] else 0.0)
    z0, z1 = shapes.slot_heights(u, st, style)
    x0, x1 = shapes.slot_sides(u)
    counter = top if st["counter"] and u.row == cat.BASE and cat.type_of(u.type).counter else None
    return Slot(cat.type_of(u.type).slot, u.piece["id"] if u.piece else "u{}".format(u.index), leg.pt(u.x0 + x0),
                leg.X, leg.F, x1 - x0, u.depth, z0, z1, counter)


def slots(run, style):
    return [s for s in (slot_of(run, style, u) for u in run.units) if s is not None]


def fit(slot, style):
    """The registered fixture's Fit for a slot, or None. A fixture that fails leaves its opening
    empty: returns (None, message)."""
    fn = REGISTRY.get(slot.name)
    if fn is None:
        return None, None
    try:
        return fn(slot, style), None
    except Exception as ex:
        return None, "The {} could not be drawn: {}".format(slot.name, ex)
