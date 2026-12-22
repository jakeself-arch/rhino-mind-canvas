"""Walls on every kind of curve, in Rhino. Run it in a NEW, EMPTY file (it stops if there is anything in the model):

    _RunPythonScript, choose this file (MCTest runs it too)

It makes the curve of every tool and way of W, builds a wall on it, and holds the volume of each layer against what the curve
says it has to be. Then: windows, bends that are too tight, the dots, a drag, snapping, two of Rhino's own commands, and how long
the wall under the mouse takes. The report goes to the command history and to wall_curves_test.log in the plugin folder. What needs
a real mouse is in docs/CURVED-WALLS.md.
"""

import os
import sys
import time
import traceback

import Rhino

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mindcanvas import bending, curves, docutil, engine, library, live, meta, selection, snaps, units, wallnet
from mindcanvas.cmd import curvetools, drawwall

G = Rhino.Geometry
LOG = os.path.join(ROOT, "wall_curves_test.log")
WOOD, BRICK, PART = "Ext - 2x6 Wood, Fiber Cement", "Ext - Brick Veneer / 2x6 Wood", "Int - 2x4 Wood Partition"
SLOW_MS = 25.0                  # a picture of the wall under the mouse
problems = []

SHAPES = [
    ("Lines", "Single", [(0, 0), (20, 0)], {}), ("Arc", "Through", [(0, 0), (20, 0), (10, 5)], {}),
    ("Arc", "Through", [(0, 0), (20, 0), (10, 2)], {"radius": 14}), ("Arc", "Center", [(0, 0), (10, 0), (0, 9)], {}),
    ("Arc", "Direction", [(0, 0), (0, 5), (12, 4)], {}), ("Circle", "Center", [(0, 0), (9, 0)], {}),
    ("Circle", "Center", [(0, 0)], {"radius": 8}), ("Circle", "Across", [(0, 0), (16, 0)], {}),
    ("Circle", "Three", [(0, 0), (16, 0), (8, 8)], {}), ("Ellipse", "Center", [(0, 0), (12, 0), (0, 7)], {}),
    ("Ellipse", "Across", [(0, 0), (24, 6), (10, 12)], {}), ("Ellipse", "Corners", [(0, 0), (24, 15)], {}),
    ("Rectangle", "Corners", [(0, 0), (20, 14)], {}), ("Rectangle", "Corners", [(0, 0), (24, -16)], {"corner": 4}),
    ("Rectangle", "Center", [(0, 0), (10, 7)], {}), ("Rectangle", "Three", [(0, 0), (14, 10), (0, 14)], {"corner": 3}),
    ("Polygon", "Corner", [(0, 0), (10, 0)], {"sides": 6}), ("Polygon", "Side", [(0, 0), (9, 3)], {"sides": 5}),
    ("Polygon", "Edge", [(0, 0), (8, 0)], {"sides": 8}), ("Smooth", "Points", [(0, 0), (8, 5), (18, -3), (28, 4)], {}),
    ("Smooth", "Points", [(0, 0), (15, -4), (28, 2), (16, 14), (2, 10)], {"ring": True}),
    ("Control", "Points", [(0, 0), (6, 10), (16, -8), (26, 6)], {}), ("Control", "Points", [(0, 0), (6, 10), (16, -8), (26, 6)], {"degree": 2}),
    ("Control", "Points", [(0, 0), (20, -4), (32, 8), (18, 20), (-2, 14)], {"ring": True}),
]
CLOSED = ("Circle", "Ellipse", "Rectangle", "Polygon")


def say(msg):
    Rhino.RhinoApp.WriteLine(msg)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(msg + "\n")


def check(ok, what):
    if not ok:
        problems.append(what)
    say(("  ok       " if ok else "  PROBLEM  ") + what)
    return ok


def volume(g):
    p = G.VolumeMassProperties.Compute(g)
    return p.Volume if p is not None else 0.0


class Model(object):
    def __init__(self, doc, lib):
        self.doc, self.lib, self.f = doc, lib, units.inch_scale(doc) * 12.0

    def pt(self, x, y):
        return G.Point3d(x * self.f, y * self.f, 0)

    def curve(self, tool, way, pts, o):
        v = curvetools.Values(self.f / 12.0, self.doc.ModelAbsoluteTolerance, o["radius"] * self.f if "radius" in o else None, o.get("sides", 6),
                              o.get("corner", 0) * self.f, o.get("degree", 3))
        w = curvetools.tool(tool).way(way)
        ps = [self.pt(*p) for p in pts]
        return (w.make(ps, v, bool(o.get("ring"))) if w.free else w.make(ps, v)).curve

    def wall(self, c, style=WOOD, **prm):
        i = self.doc.Objects.AddCurve(c)
        prm.setdefault("height", 96)
        r = engine.create(self.doc, self.get(i), style, prm, self.lib)
        return i, r

    def get(self, i):
        return self.doc.Objects.FindId(i)

    def parts(self, i):
        return meta.parts_of(self.doc, i)

    def clear(self):
        with live.quiet():
            for o in list(self.doc.Objects):
                self.doc.Objects.Delete(o, True)
        selection.touch_model()


def layers(m, i):
    """{layer name: volume} of what was built, and the same as the curve says it."""
    from mindcanvas.kinds import wall as wallkind
    d = m.get(i)
    ctx = wallkind.make_context(m.doc, m.lib, d, meta.get(d, meta.ASSEMBLY), meta.params(d))
    pieces = [] if ctx.curve.TryGetPolyline()[0] else curves.rows(ctx.curve, m.doc.ModelAbsoluteTolerance)
    turn = sum(curves.bend(a, b)[0] for piece in pieces for a, b in zip(piece, piece[1:]))
    L = ctx.curve.GetLength()
    want = dict((b.name, (b.d_ext - b.d_int) * (L - turn * 0.5 * (b.d_ext + b.d_int)) * ctx.height) for b in ctx.bands
                if b.component == "solid")
    got = {}
    for p in m.parts(i):
        n = p.Attributes.GetUserString(meta.LAYER)
        if n in want:
            got[n] = got.get(n, 0.0) + volume(p.Geometry)
    return got, want


# -- the parts of the test ------------------------------------------------------------------------------------------------
def shapes(m):
    for tool, way, pts, o in SHAPES:
        name = "{} {}{}".format(tool, way, " " + ", ".join(sorted(o)) if o else "")
        c = m.curve(tool, way, pts, o)
        if not check(c is not None and c.IsValid, name + ": a curve"):
            continue
        ring = tool in CLOSED or bool(o.get("ring"))
        check(bool(c.IsClosed) == ring, name + (": closed" if ring else ": open"))
        if ring and not c.TryGetPolyline()[0]:
            check(not list(curves.geo.kink_parameters(c)) and c.TangentAtStart * c.TangentAtEnd > 0.999, name + ": no corner in it")
        t = time.time()
        i, r = m.wall(c)
        bad = [p for p in m.parts(i) if p.Geometry is not None and not p.Geometry.IsValid]
        got, want = layers(m, i)
        off = ["{} {:.1f}%".format(n, 100.0 * (got.get(n, 0.0) / v - 1.0)) for n, v in want.items() if abs(got.get(n, 0.0) / v - 1.0) > 0.02]
        straight = c.TryGetPolyline()[0]                    # corners take a little: checked by the older tests
        check(len(r.part_ids) > 3 and not bad and (straight or not off), "{}: {} parts in {:.2f} s{}{}".format(
            name, len(r.part_ids), time.time() - t, ", {} not valid".format(len(bad)) if bad else "", ", off: " + "; ".join(off) if off and not straight else ""))
        for w in r.warnings:
            say("           " + w)
        m.clear()


def windows(m):
    for tool, way, pts, o in (SHAPES[1], SHAPES[5], SHAPES[9], SHAPES[13], SHAPES[19], SHAPES[20]):
        i, _ = m.wall(m.curve(tool, way, pts, o))
        n = len(m.parts(i))
        try:
            for st, type_, size in ((100, "Window - Fixed", {"width": 36, "height": 48, "sill": 30}), (190, "Door - Wood Flush", {})):
                op, r = engine.add_opening(m.doc, m.get(i), type_, dict(size, station=st), None, m.lib)
            got, want = layers(m, i)
            cut = [n for n, v in want.items() if not 0.6 * v < got.get(n, 0.0) < 0.995 * v]
            check(len(m.parts(i)) > n and not cut, "{} {}: a window and a door{}".format(tool, way, ", not cut: " + ", ".join(cut) if cut else ""))
        except Exception as ex:
            check(False, "{} {}: a window and a door: {}".format(tool, way, ex))
        m.clear()
    i, r = m.wall(m.curve(*SHAPES[1]), BRICK, height=48)
    check(len(r.part_ids) > 3, "brick on an arc: {} parts in {:.1f} s".format(len(r.part_ids), r.seconds))
    m.clear()
    i, _ = m.wall(m.curve("Circle", "Center", [(0, 0), (3, 0)], {}))
    try:
        engine.add_opening(m.doc, m.get(i), "Window - Fixed", {"width": 60, "height": 48, "sill": 30, "station": 60}, None, m.lib)
        check(False, "a window too wide for the bend is refused")
    except ValueError as ex:
        check("wide fits" in str(ex), "a window too wide for the bend is refused: {}".format(ex))
    m.clear()


def refused(m):
    for name, c in (("a tiny circle", m.curve("Circle", "Center", [(0, 0), (0.1, 0)], {})),
                    ("a line that crosses itself", m.curve("Smooth", "Points", [(0, 0), (10, 0), (10, 6), (4, 6), (4, -6)], {}))):
        oid = m.doc.Objects.AddCurve(c)
        try:
            engine.create(m.doc, m.get(oid), WOOD, {"height": 96}, m.lib)
            check(False, name + " is refused")
        except Exception as ex:
            check(len(list(m.doc.Objects)) == 1, "{} is refused and nothing is built: {}".format(name, ex))
        m.clear()


def dots(m):
    tol = m.doc.ModelAbsoluteTolerance
    for tool, way, pts, o in (SHAPES[1], SHAPES[5], SHAPES[9], SHAPES[13], SHAPES[19], SHAPES[20], SHAPES[21], SHAPES[23]):
        c = m.curve(tool, way, pts, o)
        ds = bending.dots(c, tol)
        name = "{} {}: {} dots".format(tool, way, len(ds))
        if not check(len(ds) >= 3, name):
            continue
        k = 1
        out = ds[k][1] - c.GetBoundingBox(True).Center
        out.Unitize()
        try:
            new = bending.pulled(c, tol, k, ds[k][1] + out * m.f, m.f / 12.0)
            moved = bending.dots(new, tol)
            check(new.IsValid and new.IsClosed == c.IsClosed and len(moved) == len(ds) and moved[k][1].DistanceTo(ds[k][1]) > 0.3 * m.f,
                  "{}, one pulled 12 in out".format(name))
            i, r = m.wall(new, PART)
            check(len(r.part_ids) > 2, name + ", built again")
        except Exception as ex:
            check(False, "{}: {}".format(name, ex))
        m.clear()


def dragged(m):
    import test_direct as td
    from mindcanvas.viewport import overlay
    f = m.f
    i, _ = m.wall(m.curve("Circle", "Center", [(0, 0), (8, 0)], {}), PART)
    m.wall(G.PolylineCurve([m.pt(8, 0), m.pt(18, 0)]), PART)
    v = td.show(m.doc, "Top", G.BoundingBox(m.pt(-12, -14), m.pt(22, 14)))
    if not check(v is not None, "a Top view"):
        return
    m.doc.Objects.UnselectAll()
    got, ms = td.Mouse(v).drag(m.pt(0, 8), m.pt(0, 11))
    c = m.get(i).Geometry.GetBoundingBox(True).Center
    check(got is not None and abs(c.Y - 3 * f) < 0.2 * f, "a round wall dragged 3 ft: its center is at {:.2f} ft, {:.0f} ms a move".format(c.Y / f, ms))
    selection.touch()
    overlay.refresh(m.doc)
    qs = [q for sh in overlay.state()["shapes"] for q in sh.dots]
    if check(len(qs) == 4, "four dots on it: {}".format(len(qs))):
        q = qs[2].point
        got, ms = td.Mouse(v).drag(q, q + G.Vector3d(-2 * f, 0, 0))
        ok, r = m.get(i).Geometry.TryGetCircle(m.doc.ModelAbsoluteTolerance)
        check(ok and abs(r.Radius - 10 * f) < 0.2 * f, "its dot dragged 2 ft: radius {:.2f} ft, {:.0f} ms a move".format(r.Radius / f if ok else 0, ms))


def snapping(m):
    s = m.f / 12.0
    c = m.curve("Smooth", "Points", [(0, 0), (8, 5), (18, -3), (28, 4)], {})
    m.wall(c, PART)
    w = wallnet.net(m.doc, m.lib)[0]
    ix = snaps.Index([w])
    worst, t = 0.0, 0.0
    for d in (w.lo, w.hi):
        true = c.Offset(G.Plane.WorldXY, -d * s, m.doc.ModelAbsoluteTolerance, G.CurveOffsetCornerStyle.Sharp)[0] if abs(d) > 1e-6 else c
        for k in range(1, 20):
            p = true.PointAtNormalizedLength(k / 20.0)
            at = (p.X / s, p.Y / s)
            t0 = time.time()
            got = snaps.solve(ix, snaps.View(at, lambda q: 4 * ((q[0] - at[0]) ** 2 + (q[1] - at[1]) ** 2) ** 0.5, 12, 12))
            t += time.time() - t0
            worst = max(worst, 99.0 if got is None else true.PointAtNormalizedLength(k / 20.0).DistanceTo(G.Point3d(got.p[0] * s, got.p[1] * s, 0)) / s)
    check(worst < 0.02, "a click lands on the faces of a smooth wall, at most {:.4f} in off, {:.1f} ms a move".format(worst, 1000 * t / 38))


def native(m):
    """Rhino's own commands inside W. With the points given, so nobody has to click."""
    st = drawwall.WallTools(m.doc, m.lib)
    loop = drawwall.WallLoop(m.doc, m.lib, st)
    for name, script in (("InterpCrv", "_InterpCrv 0,0,0 {0},{1},0 {2},0,0 _Enter"), ("Circle", "_Circle 0,0,0 {0}")):
        n = len(loop.made)
        loop.command(script.format(8 * m.f, 4 * m.f, 16 * m.f), name)
        left = [o for o in m.doc.Objects if not meta.is_part(o) and not meta.is_driver(o)]
        check(len(loop.made) == n + 1 and not left, "Rhino's {} makes a wall and leaves no curve behind".format(name))
        m.clear()


def pictures(m):
    """How long the wall under the mouse takes."""
    from mindcanvas.viewport import curveband, ghost
    st = drawwall.WallTools(m.doc, m.lib)
    straight = ghost.WallBand(m.doc, m.lib, st.name, st.params())
    straight.points = [m.pt(0, 0), m.pt(10, 0)]
    t = time.time()
    for k in range(50):
        straight.outline(m.pt(10 + 0.1 * k, 8))
    say("           straight: {:.1f} ms".format((time.time() - t) / 50 * 1000))
    for tool, way, pts, o in (SHAPES[1], SHAPES[5], SHAPES[9], SHAPES[13], SHAPES[19], SHAPES[21]):
        v = curvetools.Values(m.f / 12.0, m.doc.ModelAbsoluteTolerance, corner=o.get("corner", 0) * m.f)
        b = curveband.CurveBand(m.doc, m.lib, st.name, st.params(), curvetools.tool(tool).way(way), v)
        b.points = [m.pt(*p) for p in pts[:-1]]
        t = time.time()
        for k in range(30):
            look = b.look(m.pt(pts[-1][0] + 0.02 * k, pts[-1][1]))
        ms = (time.time() - t) / 30 * 1000
        check(ms < SLOW_MS and look.strips and not look.why, "{} {} under the mouse: {:.1f} ms".format(tool, way, ms))


PARTS = [("Every tool", shapes), ("Windows and doors", windows), ("What can't be a wall", refused), ("Dots", dots), ("Dragging", dragged),
         ("Snapping", snapping), ("Rhino's own commands", native), ("The wall under the mouse", pictures)]


def run(doc, log=None):
    global LOG
    LOG = log or LOG
    del problems[:]
    if docutil.object_count(doc):
        Rhino.RhinoApp.WriteLine("This test needs a new, empty file. Nothing was changed.")
        return False
    if os.path.exists(LOG):
        os.remove(LOG)
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    from mindcanvas.viewport import overlay
    engine.setup_document(doc)
    lib = library.get(force_reload=True)
    say("Walls on curves, Rhino {}".format(Rhino.RhinoApp.Version))
    t0 = time.time()
    was_live, was_ui = live.is_on(), overlay.is_on()
    live.enable()
    overlay.enable(True, False)
    kept = overlay._busy, overlay._later
    overlay._busy, overlay._later = (lambda: False), (lambda fn: fn())        # this test runs inside a command
    m = Model(doc, lib)
    try:
        for name, fn in PARTS:
            say(name)
            try:
                fn(m)
            except Exception as ex:
                check(False, "{} stopped: {}".format(name, ex))
                say(traceback.format_exc())
            m.clear()
    finally:
        overlay._busy, overlay._later = kept
        if not was_ui:
            overlay.disable()
        if not was_live:
            live.disable()
    say("{} in {:.0f} s. Report: {}".format("ALL GOOD" if not problems else "{} PROBLEM(S)".format(len(problems)), time.time() - t0, LOG))
    return not problems


if __name__ == "__main__":
    run(Rhino.RhinoDoc.ActiveDoc)
