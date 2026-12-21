"""Dimension strings of a run, in plan and in elevation. Plain Python, inches: build.py turns each
Dim into a Rhino dimension in the model's current dimension style, so they are ordinary annotations
that are made again whenever the run changes."""

from . import catalog as cat
from . import shapes, shelving

FIRST, STEP = 8.0, 8.0        # first string from the cabinets, next strings further out


class Dim(object):
    """A dimension from a to b (3D points); its line passes through `at`. X, Y = the directions of
    the plane it is drawn in (X = reading direction). what = unit | overall | height, index = the unit."""

    def __init__(self, a, b, at, X, Y, what, index=None):
        self.a, self.b, self.at, self.X, self.Y, self.what, self.index = a, b, at, X, Y, what, index

    @property
    def value(self):
        return sum((q - p) ** 2 for p, q in zip(self.a, self.b)) ** 0.5


def _marks(run, row, leg):
    """[(x0, x1, unit index or None)] along a leg: cabinets, fillers, panels and corners."""
    us = [(u.x0, u.x1, u.index) for u in run.row(row) if u.leg == leg.index]
    out, x = [], 0.0
    for a, b, i in us:
        if a > x + 1e-3:
            out.append((x, a, None))
        out.append((a, b, i))
        x = b
    if leg.L > x + 1e-3:
        out.append((x, leg.L, None))
    return out


def plan(run, style, z=0.0, first=FIRST, step=STEP):
    """Widths on the floor in front of the bottom row (the wall row when there is no other), and
    each leg's length outside them."""
    out = []
    row = cat.BASE if run.st["base"] else cat.UPPER
    front = (run.st["base_depth"] if run.st["base"] else run.st["upper_depth"]) + shapes.FRONT_T
    for leg in run.path.legs:
        X, Y = (leg.X[0], leg.X[1], 0.0), (-leg.X[1], leg.X[0], 0.0)
        P = lambda x, o: leg.pt(x, o) + (z,)
        marks = _marks(run, row, leg)
        for a, b, i in marks:
            out.append(Dim(P(a, front), P(b, front), P(0.5 * (a + b), front + first), X, Y, "unit", i))
        if len(marks) > 1:
            out.append(Dim(P(0, front), P(leg.L, front), P(0.5 * leg.L, front + first + step), X, Y, "overall"))
    return out


def elevation(run, style, z=0.0, first=FIRST, step=STEP):
    """In the plane of the fronts: widths under the cabinets and over the wall cabinets, the leg's
    length, heights at its right end."""
    st = run.st
    out = []
    front = max(st["base_depth"] if st["base"] else 0, st["upper_depth"] if st["uppers"] else 0) + 2.5
    talls = [u.z1 for u in run.units if u.tall]
    for leg in run.path.legs:
        X, Y = (leg.X[0], leg.X[1], 0.0), (0.0, 0.0, 1.0)
        P = lambda x, h: leg.pt(x, front) + (z + h,)
        n = 0
        for row, base, sign in ((cat.BASE, 0.0, -1.0), (cat.UPPER, None, 1.0)):
            if not st["base" if row == cat.BASE else "uppers"]:
                continue
            h = base if base is not None else max([st["upper_bottom"] + st["upper_height"]] + talls)
            marks = _marks(run, row, leg)
            for a, b, i in marks:
                out.append(Dim(P(a, h), P(b, h), P(0.5 * (a + b), h + sign * first), X, Y, "unit", i))
            if len(marks) > 1 and n == 0:
                out.append(Dim(P(0, h), P(leg.L, h), P(0.5 * leg.L, h + sign * (first + step)), X, Y, "overall"))
            n += 1
        us = [u for u in run.units if u.leg == leg.index and not u.strip]
        if not us:
            continue
        hs = {0.0}
        if st["base"]:
            low = [u for u in us if u.row == cat.BASE and not u.tall]
            if low:
                hs.add(st["base_height"] + (style["counter_thickness"] if st["counter"] else 0.0))
            hs.update(u.z1 for u in us if u.tall)
        if st["uppers"] and any(u.row == cat.UPPER for u in us):
            hs.update((st["upper_bottom"], st["upper_bottom"] + st["upper_height"]))
        for u in us:
            if cat.type_of(u.type).boards:                 # the underside of every shelf
                hs.update(shelving.unit_levels(u, st, style)[0])
        hs = sorted(round(h, 4) for h in hs)
        x = leg.L
        for a, b in zip(hs, hs[1:]):
            if b - a > 0.05:
                out.append(Dim(P(x, a), P(x, b), P(x + first, 0.5 * (a + b)), (0.0, 0.0, 1.0), (-leg.X[0], -leg.X[1], 0.0), "height"))
    return out


def strings(run, style, which, z=0.0):
    out = []
    if which in ("plan", "both"):
        out += plan(run, style, z)
    if which in ("elevation", "both"):
        out += elevation(run, style, z)
    return out
