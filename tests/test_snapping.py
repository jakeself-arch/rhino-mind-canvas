"""Snapping while drawing, in Rhino. Run it in a NEW, EMPTY file (it stops if there is anything in the model):

    _RunPythonScript, choose this file

It builds a few walls, puts the mouse in thought at places in a plan and in a 3D view, and checks where a click there would
go: corners, ends, faces, points picked before, in line with them, with Ortho, with Osnap and SmartTrack off. It asks Rhino
for everything the snapping uses, draws the marks once, and times a mouse move in a model with 300 walls. The mouse itself
is not moved: docs/SNAPPING.md has the steps for that. Rhino's settings are put back at the end.
"""

import math
import os
import sys
import time

import Rhino

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mindcanvas import docutil, engine, library, selection, units, wallnet
from mindcanvas.cmd import snapping

G = Rhino.Geometry
WOOD, PART = "Ext - 2x6 Wood, Fiber Cement", "Int - 2x4 Wood Partition"
problems = []


def say(msg):
    Rhino.RhinoApp.WriteLine(str(msg))


def check(ok, label):
    say(("ok   " if ok else "FAIL ") + label)
    if not ok:
        problems.append(label)


def wall(doc, lib, a, b, style=PART):
    f = lambda v: units.to_model(doc, v * 12.0)
    oid = doc.Objects.AddLine(G.Point3d(f(a[0]), f(a[1]), 0), G.Point3d(f(b[0]), f(b[1]), 0))
    engine.create(doc, doc.Objects.FindId(oid), style, {"height": 108, "lod": "schematic"}, lib)
    return oid


class Hand(object):
    """A pick with points before it, asked where a click would go. Everything in feet."""

    def __init__(self, doc, lib, vp, before=()):
        self.doc, self.vp, self.f = doc, vp, units.to_model(doc, 12.0)
        self.snap = snapping.Snapper(doc, lib)
        self.snap._start([self.world(p) for p in before], None)

    def world(self, p):
        return G.Point3d(p[0] * self.f, p[1] * self.f, 0)

    def at(self, p, px=(0, 0), given=None, shift=False):
        """Where a click px pixels beside p goes: (x, y, what). given: where Rhino's own snap would put it (x, y, z)."""
        c = self.vp.WorldToClient(self.world(p))
        xy = (c.X + px[0], c.Y + px[1])
        if given is not None:
            g = G.Point3d(given[0] * self.f, given[1] * self.f, given[2] * self.f)
        else:
            ok, ray = self.vp.GetFrustumLine(xy[0], xy[1])
            t = -ray.From.Z / ray.Direction.Z
            g = ray.From + ray.Direction * t
        self.snap._look(self.vp, xy, g, shift, None)
        q = self.snap._model()
        got = self.snap.snap
        q = q if q is not None else g
        return q.X / self.f, q.Y / self.f, got.label if got is not None else "nothing"


def near(got, x, y, tol=1e-3):
    return abs(got[0] - x) < tol and abs(got[1] - y) < tol


def rhino_side(doc):
    """What the snapping asks of Rhino is there."""
    gp = Rhino.Input.Custom.GetPoint()
    band = type("Band", (), {"on_mouse_move": lambda *a: None, "on_draw": lambda *a: None})()
    s = snapping.Snapper(doc)
    s.attach(gp, band, [G.Point3d(1, 2, 0), G.Point3d(3, 4, 0)])
    check(len(gp.GetConstructionPoints()) == 2, "Rhino knows the points picked before")
    A = Rhino.ApplicationSettings
    for what, read in (("Osnap", lambda: bool(A.ModelAidSettings.Osnap)), ("Osnap kinds", lambda: snapping._bits(A.ModelAidSettings.OsnapModes)),
                       ("Osnap radius", lambda: float(A.ModelAidSettings.OsnapPickboxRadius)), ("Ortho", lambda: bool(A.ModelAidSettings.Ortho)),
                       ("SmartTrack", lambda: bool(A.SmartTrackSettings.UseSmartTrack)), ("SmartTrack lines", lambda: bool(A.SmartTrackSettings.SmartOrtho)),
                       ("SmartTrack delay", lambda: float(A.SmartTrackSettings.ActivationDelayMilliseconds)),
                       ("SmartTrack points", lambda: int(A.SmartTrackSettings.MaxSmartPoints)), ("Snap kind of a pick", lambda: str(gp.OsnapEventType))):
        try:
            say("     {}: {}".format(what, read()))
        except Exception as ex:
            check(False, "{} can be read ({})".format(what, ex))
    try:
        import Eto.Forms as EF
        snapping._bits(EF.Keyboard.Modifiers) & snapping._bits(EF.Keys.Alt)
        check(True, "the Alt key can be read")
    except Exception as ex:
        check(False, "the Alt key can be read ({})".format(ex))


def places(doc, lib, vp, where, plan):
    w = wallnet.net(doc, lib)[0]
    lo, hi = w.lo / 12.0, w.hi / 12.0
    say("Seen {}:".format(where))
    hand = lambda *before: Hand(doc, lib, vp, before)
    check(near(hand((14, 6)).at((20, hi), (3, 2)), 20, hi), "the corner at the end of a wall's face")
    check(near(hand((14, 6)).at((20, 0), (2, 0)), 20, 0), "the end of the line it was drawn on")
    got = hand((14, 6)).at((14, hi), (3, 2))
    check(near(got, 14, hi), "a wall's face, straight from the start ({}, {:.3f}, {:.3f})".format(got[2], got[0], got[1]))
    got = hand((2, 5), (9, 5)).at((2, 9), (4, 0))           # on the line; how far along it depends on how the view is turned
    check(abs(got[0] - 2) < 1e-3 and abs(got[1] - 9) < 1.0 and got[2] == "In line",
          "in line with a point picked before ({}, {:.3f}, {:.3f})".format(got[2], got[0], got[1]))
    check(near(hand((3, 4), (9, 4), (9, 8)).at((3, 4), (4, 3)), 3, 4), "back on the start")
    check(hand((14, 6)).at((15.4, 9.3))[2] == "nothing", "nothing where there is nothing")
    if plan:
        got = hand().at((8, hi), (0, 3), given=(8.1, hi - 0.1, 9.0))
        check(abs(got[1] - hi) < 1e-3, "a stud's corner under the mouse doesn't win from the face ({}, {:.3f}, {:.3f})".format(got[2], got[0], got[1]))


def drawn(doc, lib, view):
    """The marks draw without an error, in a real picture."""
    h = Hand(doc, lib, view.ActiveViewport, [(3, 4), (9, 4)])
    h.at((3, 8), (3, 0))
    failed = []

    def paint(sender, e):
        try:
            h.snap._draw(e.Display, e.Viewport)
        except Exception as ex:
            failed.append(str(ex))
    Rhino.Display.DisplayPipeline.DrawForeground += paint
    try:
        view.CaptureToBitmap(view.ActiveViewport.Size)
    finally:
        Rhino.Display.DisplayPipeline.DrawForeground -= paint
    check(h.snap.snap is not None and not failed, "the mark, the line and the label draw" + (" ({})".format(failed[0]) if failed else ""))


def speed(doc, lib, vp):
    """A mouse move with 300 walls around, without building them: the plan of the walls is copied."""
    from mindcanvas import runs, snaps
    many = []
    for i in range(300):
        x, y = (i % 20) * 90.0, (i // 20) * 90.0
        many.append(runs.Wall("t{}".format(i), [(x, y), (x + 80, y)] if i % 2 else [(x, y), (x, y + 80)], -3, 4))
    t = time.time()
    ix = snaps.Index(many)
    made = time.time() - t
    h = Hand(doc, lib, vp, [(1, 1), (30, 1), (30, 20)])
    h.snap.ix = ix
    t = time.time()
    n = 200
    for i in range(n):
        h.at((5 + (i * 7) % 90 / 10.0, 5 + (i * 13) % 90 / 10.0))
    each = 1000 * (time.time() - t) / n
    say("     300 walls: read in {:.0f} ms, {:.2f} ms for each mouse move".format(1000 * made, each))
    check(each < 8.0, "a mouse move costs less than 8 ms")


def run(doc):
    del problems[:]
    if docutil.object_count(doc):
        say("This test needs a new, empty file. Nothing was changed.")
        return False
    engine.setup_document(doc)
    lib = library.get(force_reload=True)
    A = Rhino.ApplicationSettings
    M, T = A.ModelAidSettings, A.SmartTrackSettings
    was = (M.Osnap, M.Ortho, M.GridSnap, M.OrthoAngle, T.UseSmartTrack, T.SmartOrtho)
    view = doc.Views.ActiveView
    vp = view.ActiveViewport
    plane, name = vp.GetConstructionPlane(), vp.Name
    vp.PushViewProjection()
    rhino_side(doc)
    try:
        # square lines come with SmartTrack, whatever its Smart ortho says
        M.Osnap, M.Ortho, M.GridSnap, T.UseSmartTrack, T.SmartOrtho = True, False, False, True, False
        check(abs(snapping.Settings().angle - float(M.OrthoAngle)) < 1e-6, "Ortho's angle is in radians ({})".format(M.OrthoAngle))
        M.OrthoAngle = 0.5 * math.pi
        wall(doc, lib, (0, 0), (20, 0), WOOD)
        selection.touch_model()
        f = units.to_model(doc, 12.0)
        box = G.BoundingBox(G.Point3d(-3 * f, -4 * f, 0), G.Point3d(24 * f, 12 * f, 0))
        vp.SetProjection(Rhino.Display.DefinedViewportProjection.Top, None, False)          # a name would rename the view
        vp.SetConstructionPlane(G.Plane.WorldXY)        # the walls stand at zero, and a view can have its plane anywhere
        vp.ZoomBoundingBox(box)
        places(doc, lib, vp, "from above", True)
        w = wallnet.net(doc, lib)[0]
        hi = w.hi / 12.0
        M.Ortho = True
        got = Hand(doc, lib, vp, [(14, 6)]).at((14.5, hi), (0, 2))
        check(near(got, 14, hi), "Ortho keeps it straight and stops at the face")
        M.Ortho = False
        got = Hand(doc, lib, vp, [(14, 6)]).at((14.5, hi), (0, 2), shift=True)
        check(near(got, 14, hi), "Shift does the same")
        M.Osnap = False
        check(Hand(doc, lib, vp, [(5, 9)]).at((20, hi), (3, 2))[2] == "nothing", "Osnap off: walls are left alone")
        M.Osnap, T.UseSmartTrack = True, False
        check(Hand(doc, lib, vp, [(2, 5), (9, 5)]).at((2, 9), (4, 0))[2] == "nothing", "SmartTrack off: no lines")
        T.UseSmartTrack = True
        drawn(doc, lib, view)
        speed(doc, lib, vp)
        vp.SetProjection(Rhino.Display.DefinedViewportProjection.Perspective, None, False)
        vp.ZoomBoundingBox(box)
        places(doc, lib, vp, "in perspective", False)
    finally:
        M.Osnap, M.Ortho, M.GridSnap, M.OrthoAngle, T.UseSmartTrack, T.SmartOrtho = was
        vp.PopViewProjection()
        if vp.Name != name:
            vp.Name = name
        vp.SetConstructionPlane(plane)
        doc.Views.Redraw()
    say("ALL GOOD" if not problems else "{} PROBLEM(S)".format(len(problems)))
    return not problems


if __name__ == "__main__":
    run(Rhino.RhinoDoc.ActiveDoc)
