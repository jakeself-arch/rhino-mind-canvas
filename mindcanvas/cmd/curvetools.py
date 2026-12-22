"""The curves a wall can be drawn with (MCDrawWall): what each tool asks for and the curve it makes of it.

    TOOLS                            [Tool]: the tools in the panel, in order
    Tool.ways                        [Way]: how it is drawn (a circle from its center, across, through three points)
    Way.make(points, v) -> Made      the curve through the clicks so far; the last point may be the mouse
    RHINO                            [(name, label, script)]: Rhino's own curve commands, run as they are

The common shapes are drawn here and not with Rhino's command of the same name, so the wall itself shows under the mouse, the
points snap to walls, and every setting is in the panel. The rest run Rhino's command and turn what it leaves into walls."""

import math

import Rhino

from .. import units

G = Rhino.Geometry
UP = G.Vector3d.ZAxis


class CantDraw(Exception):
    """The clicks don't make this shape; the text is a sentence for the person."""


class Made(object):
    """curve: None while there are too few points. guides: lines that show how it is drawn. text: its size. ring: it closes."""

    def __init__(self, curve=None, guides=(), text=None):
        self.curve, self.guides, self.text = curve, list(guides), text


class Values(object):
    """What the boxes hold, in model units. radius: None when the mouse sets it. axes: the view's directions in plan."""

    def __init__(self, s, tol, radius=None, sides=6, corner=0.0, degree=3, axes=((1.0, 0.0), (0.0, 1.0)), sweep=None):
        self.s, self.tol, self.radius, self.sides, self.corner, self.degree, self.axes = s, tol, radius, sides, corner, degree, axes
        self.sweep = sweep                      # how far an arc went round before the mouse moved here (radians)

    def show(self, d):
        return units.format_inches(d / self.s)


class Way(object):
    def __init__(self, name, label, prompts, make, boxes=(), free=False, fixed=None):
        """prompts: one for every click. fixed: how many clicks are left to do when a radius is typed. free: goes on until Enter,
        with at least len(prompts) clicks."""
        self.name, self.label, self.prompts, self.make, self.boxes, self.free, self.fixed = name, label, prompts, make, boxes, free, fixed

    def need(self, v):
        return self.fixed if self.fixed and v.radius else len(self.prompts)


class Tool(object):
    def __init__(self, name, label, tip, ways=()):
        self.name, self.label, self.tip, self.ways = name, label, tip, list(ways)

    def way(self, name):
        for w in self.ways:
            if w.name == name:
                return w
        return self.ways[0] if self.ways else None


# -- points in plan -----------------------------------------------------------------------------------------------------
def _at(p, x, y):
    return G.Point3d(x, y, p.Z)


def _apart(a, b):
    return math.hypot(b.X - a.X, b.Y - a.Y)


def _dir(a, b):
    d = _apart(a, b)
    if d < 1e-9:
        raise CantDraw("Two of the points are in the same place.")
    return (b.X - a.X) / d, (b.Y - a.Y) / d


def _line(a, b):
    return G.PolylineCurve([a, b])


def _poly(pts):
    return G.PolylineCurve(list(pts) + [pts[0]])


def _across(a, b, p):
    """How far p lies to the left of the line from a to b."""
    u, w = _dir(a, b)
    return (p.Y - a.Y) * u - (p.X - a.X) * w


# -- the shapes -----------------------------------------------------------------------------------------------------------
def line(p, v):
    if len(p) < 2:
        return Made()
    return Made(_line(p[0], p[1]), text=v.show(_apart(p[0], p[1])))


def _arc_text(v, arc):
    return "{} radius, {} long".format(v.show(arc.Radius), v.show(arc.Length))


def _made_arc(v, a, b, arc, guides=()):
    if not arc.IsValid or arc.Radius > 1e5 * max(_apart(a, b), v.s):
        return Made(_line(a, b), guides, v.show(_apart(a, b)))         # flat: a straight wall
    return Made(G.ArcCurve(arc), guides, _arc_text(v, arc))


def arc_through(p, v):
    if len(p) < 3:
        return Made(_line(p[0], p[1]), text=v.show(_apart(p[0], p[1]))) if len(p) == 2 else Made()
    a, b, m = p
    if v.radius:
        half = 0.5 * _apart(a, b)
        if v.radius < half * (1 - 1e-9):
            raise CantDraw("These ends are {} apart, so the radius is at least {}.".format(v.show(2 * half), v.show(half)))
        d = _across(a, b, m)
        u, w = _dir(a, b)
        side = 1.0 if d >= 0 else -1.0
        rise = math.sqrt(max(v.radius ** 2 - half ** 2, 0.0))
        sag = v.radius + rise if abs(d) > half else v.radius - rise         # pulled out further than half a circle: the long way
        x, y = 0.5 * (a.X + b.X) - w * side * sag, 0.5 * (a.Y + b.Y) + u * side * sag
        m = _at(a, x, y)
    if _apart(a, m) < v.tol or _apart(b, m) < v.tol:
        return Made(_line(a, b), text=v.show(_apart(a, b)))
    return _made_arc(v, a, b, G.Arc(a, m, b))


def turned(before, raw):
    """The sweep of an arc whose end is at raw (radians, any turn), carried on from where it was before."""
    raw = math.atan2(math.sin(raw), math.cos(raw))
    if before is None:
        return raw
    out = raw + 2 * math.pi * round((before - raw) / (2 * math.pi))
    if abs(out) >= 2 * math.pi:
        return raw
    return out


def arc_center(p, v):
    c = p[0]
    if len(p) < 2:
        return Made()
    u = _dir(c, p[1])
    r = v.radius or _apart(c, p[1])
    a = _at(c, c.X + u[0] * r, c.Y + u[1] * r)
    if len(p) < 3:
        return Made(None, [(c, a)], v.show(r) + " radius")
    w = _dir(c, p[2])
    a0 = math.atan2(u[1], u[0])
    sweep = turned(v.sweep, math.atan2(w[1], w[0]) - a0)
    b = _at(c, c.X + w[0] * r, c.Y + w[1] * r)
    out = Made(None, [(c, a), (c, b)], v.show(r) + " radius")
    if abs(sweep) * r > v.tol * 10:
        m = _at(c, c.X + r * math.cos(a0 + 0.5 * sweep), c.Y + r * math.sin(a0 + 0.5 * sweep))
        arc = G.Arc(a, m, b)
        if arc.IsValid:
            out.curve, out.text = G.ArcCurve(arc), _arc_text(v, arc)
    out.sweep = sweep
    return out


def arc_direction(p, v):
    if len(p) < 2:
        return Made()
    a, d = p[0], p[1]
    u = _dir(a, d)
    if len(p) < 3:
        return Made(None, [(a, d)])
    b = p[2]
    if _apart(a, b) < v.tol * 10:
        return Made(None, [(a, d)])
    if abs(_across(a, d, b)) < 1e-6 * _apart(a, b):
        if (b.X - a.X) * u[0] + (b.Y - a.Y) * u[1] < 0:
            raise CantDraw("The end lies straight behind the start, so no arc reaches it.")
        return Made(_line(a, b), [(a, d)], v.show(_apart(a, b)))
    return _made_arc(v, a, b, G.Arc(a, G.Vector3d(u[0], u[1], 0), b), [(a, d)])


def _circle(c, r, v, guides=()):
    if r < v.tol * 10:
        return Made(None, guides)
    return Made(G.ArcCurve(G.Circle(G.Plane(c, UP), r)), guides, "{} radius, {} across".format(v.show(r), v.show(2 * r)))


def circle_center(p, v):
    if v.radius:
        return _circle(p[0], v.radius, v)
    return _circle(p[0], _apart(p[0], p[1]), v, [(p[0], p[1])]) if len(p) > 1 else Made()


def circle_across(p, v):
    if len(p) < 2:
        return Made()
    return _circle(_at(p[0], 0.5 * (p[0].X + p[1].X), 0.5 * (p[0].Y + p[1].Y)), 0.5 * _apart(p[0], p[1]), v, [(p[0], p[1])])


def circle_three(p, v):
    if len(p) < 3:
        return circle_across(p, v)
    a, b, m = p
    if abs(_across(a, b, m)) < 1e-6 * _apart(a, b):
        raise CantDraw("The three points are on one line, so no circle goes through them.")
    arc = G.Arc(a, m, b)
    if not arc.IsValid:
        raise CantDraw("No circle goes through these three points.")
    return _circle(_at(a, arc.Center.X, arc.Center.Y), arc.Radius, v)


def _ellipse(c, u, r1, r2, v, guides=()):
    if min(r1, r2) < v.tol * 10:
        return Made(None, guides)
    if abs(r1 - r2) < v.tol:
        return _circle(c, r1, v, guides)
    pl = G.Plane(c, G.Vector3d(u[0], u[1], 0), G.Vector3d(-u[1], u[0], 0))
    return Made(G.Ellipse(pl, r1, r2).ToNurbsCurve(), guides, "{} by {}".format(v.show(2 * r1), v.show(2 * r2)))


def ellipse_center(p, v):
    if len(p) < 3:
        return Made(None, [(p[0], p[1])] if len(p) > 1 else [])
    c, a, b = p
    d = abs(_across(c, a, b))
    return _ellipse(c, _dir(c, a), _apart(c, a), d, v, [(c, a), (c, b)])


def ellipse_across(p, v):
    if len(p) < 3:
        return Made(None, [(p[0], p[1])] if len(p) > 1 else [])
    a, b, w = p
    return _ellipse(_at(a, 0.5 * (a.X + b.X), 0.5 * (a.Y + b.Y)), _dir(a, b), 0.5 * _apart(a, b), abs(_across(a, b, w)), v, [(a, b)])


def _box(a, b, v):
    """(sizes along the view's directions, those directions) of the box with a and b in opposite corners."""
    X, Y = v.axes
    dx, dy = b.X - a.X, b.Y - a.Y
    return dx * X[0] + dy * X[1], dx * Y[0] + dy * Y[1], X, Y


def ellipse_corners(p, v):
    if len(p) < 2:
        return Made()
    w, h, X, _ = _box(p[0], p[1], v)
    return _ellipse(_at(p[0], 0.5 * (p[0].X + p[1].X), 0.5 * (p[0].Y + p[1].Y)), X, 0.5 * abs(w), 0.5 * abs(h), v)


def _rectangle(a, X, Y, w, h, v, guides=()):
    """w along X and h along Y from the corner a."""
    text = "{} by {}".format(v.show(abs(w)), v.show(abs(h)))
    if min(abs(w), abs(h)) < v.tol * 10:
        return Made(None, guides, text)
    P = lambda x, y: _at(a, a.X + X[0] * x + Y[0] * y, a.Y + X[1] * x + Y[1] * y)
    r = v.corner
    if r < v.tol:
        return Made(_poly([P(0, 0), P(w, 0), P(w, h), P(0, h)]), guides, text)
    if 2 * r > min(abs(w), abs(h)) + v.tol:
        raise CantDraw("A corner radius of {} needs sides of at least {}.".format(v.show(r), v.show(2 * r)))
    r = min(r, 0.5 * abs(w), 0.5 * abs(h))
    sx, sy = math.copysign(1.0, w), math.copysign(1.0, h)
    k = r * (1 - math.sqrt(0.5))
    out = G.PolyCurve()
    corners = [((0, 0), (0, 1), (1, 0)), ((w, 0), (-1, 0), (0, 1)), ((w, h), (0, -1), (-1, 0)), ((0, h), (1, 0), (0, -1))]
    ends = []
    for (x, y), i, o in corners:                # i: from the corner back along the side that comes in, o: along the one that leaves
        i, o = (i[0] * sx * r, i[1] * sy * r), (o[0] * sx * r, o[1] * sy * r)
        mx, my = (i[0] + o[0]) / r * k, (i[1] + o[1]) / r * k
        ends.append((P(x + i[0], y + i[1]), P(x + mx, y + my), P(x + o[0], y + o[1])))
    for j, (s0, m, s1) in enumerate(ends):
        out.Append(G.Arc(s0, m, s1))
        nxt = ends[(j + 1) % 4][0]
        if _apart(s1, nxt) > v.tol:
            out.Append(G.Line(s1, nxt))
    return Made(out, guides, text)


def rectangle_corners(p, v):
    if len(p) < 2:
        return Made()
    w, h, X, Y = _box(p[0], p[1], v)
    return _rectangle(p[0], X, Y, w, h, v)


def rectangle_center(p, v):
    if len(p) < 2:
        return Made()
    c, b = p
    w, h, X, Y = _box(c, b, v)
    a = _at(c, 2 * c.X - b.X, 2 * c.Y - b.Y)
    return _rectangle(a, X, Y, 2 * w, 2 * h, v, [(c, b)])


def rectangle_three(p, v):
    if len(p) < 3:
        return Made(_line(p[0], p[1]), text=v.show(_apart(p[0], p[1]))) if len(p) == 2 else Made()
    a, b, m = p
    u = _dir(a, b)
    return _rectangle(a, u, (-u[1], u[0]), _apart(a, b), _across(a, b, m), v)


def _polygon(c, r, angle, v, guides=()):
    n = v.sides
    side = 2 * r * math.sin(math.pi / n)
    if side < v.tol * 10:
        return Made(None, guides)
    pts = [_at(c, c.X + r * math.cos(angle + 2 * math.pi * i / n), c.Y + r * math.sin(angle + 2 * math.pi * i / n)) for i in range(n)]
    return Made(_poly(pts), guides, "{} sides of {}".format(n, v.show(side)))


def polygon_corner(p, v):
    if len(p) < 2:
        return Made()
    return _polygon(p[0], _apart(p[0], p[1]), math.atan2(p[1].Y - p[0].Y, p[1].X - p[0].X), v, [(p[0], p[1])])


def polygon_side(p, v):
    if len(p) < 2:
        return Made()
    t = math.pi / v.sides
    return _polygon(p[0], _apart(p[0], p[1]) / math.cos(t), math.atan2(p[1].Y - p[0].Y, p[1].X - p[0].X) + t, v, [(p[0], p[1])])


def polygon_edge(p, v):
    if len(p) < 2:
        return Made()
    a, b = p
    u = _dir(a, b)
    d, t = _apart(a, b), math.pi / v.sides
    k = 0.5 * d / math.tan(t)                   # the center lies to the left of the side
    c = _at(a, 0.5 * (a.X + b.X) - u[1] * k, 0.5 * (a.Y + b.Y) + u[0] * k)
    return _polygon(c, 0.5 * d / math.sin(t), math.atan2(a.Y - c.Y, a.X - c.X), v)


def _spread(p, v):
    """The points without those that follow in the same place."""
    out = [p[0]]
    for q in p[1:]:
        if _apart(out[-1], q) > v.tol * 10:
            out.append(q)
    return out


def _free_made(c, v, guides=()):
    if c is None:
        raise CantDraw("Rhino can't draw a curve through these points.")
    return Made(c, guides, v.show(c.GetLength()) + " long")


def smooth(p, v, ring=False):
    """Rhino's InterpCrv."""
    p = _spread(p, v)
    if ring and len(p) > 3 and _apart(p[0], p[-1]) <= v.tol * 10:
        p.pop()
    if len(p) < 2:
        return Made()
    if len(p) == 2:
        return Made(_line(p[0], p[1]), text=v.show(_apart(p[0], p[1])))
    K = G.CurveKnotStyle
    if not ring:
        return _free_made(G.Curve.CreateInterpolatedCurve(p, 3, K.Chord), v)
    c = None
    for pts in (p + [p[0]], p):
        c = G.Curve.CreateInterpolatedCurve(pts, 3, K.ChordPeriodic)
        if c is not None and c.IsClosed:
            return _free_made(c, v)
    t = G.Vector3d(p[1].X - p[-1].X, p[1].Y - p[-1].Y, 0)           # the same direction at both ends closes it without a corner
    t.Unitize()
    return _free_made(G.Curve.CreateInterpolatedCurve(p + [p[0]], 3, K.Chord, t, t), v)


def control(p, v, ring=False):
    """Rhino's Curve."""
    p = _spread(p, v)
    if ring and len(p) > 3 and _apart(p[0], p[-1]) <= v.tol * 10:
        p.pop()
    if len(p) < 2:
        return Made()
    if len(p) == 2:
        return Made(_line(p[0], p[1]), text=v.show(_apart(p[0], p[1])))
    d = min(int(v.degree), len(p) - 1)
    guides = list(zip(p, p[1:])) + ([(p[-1], p[0])] if ring else [])
    if d == 1:
        return Made(_poly(p) if ring else G.PolylineCurve(p), guides)
    return _free_made(G.NurbsCurve.Create(bool(ring), d, p), v, guides)


TOOLS = [
    Tool("Lines", "Lines", "Straight pieces, with an arc in between when you want one", [
        Way("Joined", "Joined", (), None),
        Way("Single", "One at a time", ("Start of the wall", "End of the wall"), line)]),
    Tool("Arc", "Arc", "Part of a circle", [
        Way("Through", "Through", ("Start of the arc", "End of the arc", "How far it bends"), arc_through, ("Radius",)),
        Way("Center", "Center", ("Center of the arc", "Start of the arc", "End of the arc"), arc_center, ("Radius",)),
        Way("Direction", "Direction", ("Start of the arc", "Direction it starts in", "End of the arc"), arc_direction)]),
    Tool("Circle", "Circle", "A round wall", [
        Way("Center", "Center", ("Center of the circle", "A point on the circle"), circle_center, ("Radius",), fixed=1),
        Way("Across", "Across", ("One side of the circle", "The opposite side"), circle_across),
        Way("Three", "3 points", ("First point on the circle", "Second point", "Third point"), circle_three)]),
    Tool("Ellipse", "Ellipse", "An oval wall", [
        Way("Center", "Center", ("Center of the ellipse", "End of the first half", "How wide it is"), ellipse_center),
        Way("Across", "Across", ("One end of the ellipse", "The other end", "How wide it is"), ellipse_across),
        Way("Corners", "Corners", ("Corner of the box around it", "The opposite corner"), ellipse_corners)]),
    Tool("Rectangle", "Rectangle", "Four walls in one go, with round corners if you like", [
        Way("Corners", "Corners", ("First corner", "The opposite corner"), rectangle_corners, ("CornerRadius",)),
        Way("Center", "Center", ("Center of the rectangle", "One of its corners"), rectangle_center, ("CornerRadius",)),
        Way("Three", "3 points", ("Start of one side", "End of that side", "How deep it is"), rectangle_three, ("CornerRadius",))]),
    Tool("Polygon", "Polygon", "Three sides or more, all the same", [
        Way("Corner", "To a corner", ("Center of the polygon", "One of its corners"), polygon_corner, ("Sides",)),
        Way("Side", "To a side", ("Center of the polygon", "Middle of a side"), polygon_side, ("Sides",)),
        Way("Edge", "One side", ("Start of one side", "End of that side"), polygon_edge, ("Sides",))]),
    Tool("Smooth", "Smooth", "A smooth curve through your points (Rhino's InterpCrv)", [
        Way("Points", "Points", ("Start of the curve", "Next point"), smooth, free=True)]),
    Tool("Control", "Control", "A curve pulled by control points (Rhino's Curve)", [
        Way("Points", "Points", ("First control point", "Next control point"), control, ("Degree",), free=True)]),
    Tool("Pick", "Pick", "Click curves that are in the model already"),
    Tool("Rhino", "Rhino", "Any other curve command of Rhino's"),
]

RHINO = [
    ("Conic", "Conic", "_Conic"),
    ("Parabola", "Parabola", "_Parabola"),
    ("Parabola3Pt", "Parabola, 3 points", "_Parabola3Pt"),
    ("Hyperbola", "Hyperbola", "_Hyperbola"),
    ("Catenary", "Catenary", "_Catenary"),
    ("Spiral", "Spiral", "_Spiral _Flat"),
    ("HandleCurve", "Handle curve", "_HandleCurve"),
    ("Sketch", "Sketch", "_Sketch"),
    ("ArcTangent", "Arc on curves", "_Arc _Tangent"),
    ("CircleTangent", "Circle on curves", "_Circle _Tangent"),
    ("EllipseFoci", "Ellipse, foci", "_Ellipse _FromFoci"),
    ("Star", "Star", "_Polygon _Star"),
    ("Blend", "Blend curves", "_BlendCrv"),
    ("ArcBlend", "Arc blend", "_ArcBlend"),
    ("Offset", "Offset a curve", "_Offset"),
    ("Tween", "Between curves", "_TweenCurves"),
]


def tool(name):
    for t in TOOLS:
        if t.name == name:
            return t
    return TOOLS[0]


def script(text):
    """The script of a command name someone typed, None when it isn't one."""
    words = str(text or "").replace("_", " ").split()
    if not words or not all(w.isalnum() for w in words):
        return None
    return " ".join("_" + w for w in words)
