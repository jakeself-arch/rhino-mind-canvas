"""Walls, windows and doors edited directly, in Rhino. Run it in a NEW, EMPTY file (it stops if there is anything in the model):

    _RunPythonScript, choose this file (MCTest runs it too)

It clicks, drags, moves and deletes the way the mouse and Rhino's own commands do: the handlers get the same events, and live
mode's Idle step runs right after. The report goes to the command history and to direct_test.log in the plugin folder.
"""

import os
import sys
import time
import traceback
import types

import Rhino
import System

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mindcanvas import docutil, engine, grouping, library, live, meta, props, selection, units

G = Rhino.Geometry
LOG = os.path.join(ROOT, "direct_test.log")
CURTAIN = "CW - Captured, Aluminum 2-1/2 x 6"
WOOD, PART = "Ext - 2x6 Wood, Fiber Cement", "Int - 2x4 Wood Partition"
problems = []


def say(msg):
    Rhino.RhinoApp.WriteLine(msg)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(msg + "\n")


def check(ok, what):
    if not ok:
        problems.append(what)
    say(("  ok       " if ok else "  PROBLEM  ") + what)
    return ok


class Model(object):
    def __init__(self, doc, lib):
        self.doc, self.lib, self.f = doc, lib, units.inch_scale(doc) * 12.0

    def wall(self, *xy, **prm):
        style = prm.pop("style", WOOD)
        c = G.PolylineCurve([G.Point3d(x * self.f, y * self.f, 0) for x, y in xy])
        i = self.doc.Objects.AddCurve(c)
        prm.setdefault("height", 108)
        engine.create(self.doc, self.get(i), style, prm, self.lib)
        return i

    def opening(self, w, station, type_="Window - Fixed", **prm):
        size = {"width": 36, "height": 48, "sill": 30, "station": station}
        size.update(prm)
        o, _ = engine.add_opening(self.doc, self.get(w), type_, size, None, self.lib)
        return o.Id

    def get(self, i):
        return self.doc.Objects.FindId(i)

    def parts(self, op):
        return grouping.opening_parts(self.doc, self.get(op))

    def station(self, op):
        return float(meta.params(self.get(op))["station"])

    def click(self, obj):
        """What Rhino selects for a click on obj: its group."""
        self.doc.Objects.UnselectAll()
        gs = obj.Attributes.GetGroupList() or []
        got = list(self.doc.Groups.GroupMembers(gs[len(gs) - 1])) if len(gs) else [obj]
        for o in got:
            self.doc.Objects.Select(o.Id, True)
        selection.touch()
        return got

    def idle(self):
        live._state()["handlers"][2](None, None)

    def move(self, x=0.0, y=0.0, z=0.0):
        """Rhino's Move on the selection."""
        t = G.Transform.Translation(x * self.f, y * self.f, z * self.f)
        for o in list(self.doc.Objects.GetSelectedObjects(False, False)):
            self.doc.Objects.Transform(o.Id, t, True)
        self.idle()

    def delete(self):
        for o in list(self.doc.Objects.GetSelectedObjects(False, False)):
            self.doc.Objects.Delete(o.Id, True)
        self.idle()

    def clear(self):
        with live.quiet():
            for o in list(self.doc.Objects):
                self.doc.Objects.Delete(o, True)
        self.idle()


class Mouse(object):
    """The overlay's own handlers with the events a mouse would send."""

    def __init__(self, view):
        self.view, self.vp = view, view.ActiveViewport

    def at(self, p):
        q = self.vp.WorldToClient(p)
        return q.X, q.Y

    def event(self, xy, shift=False):
        return types.SimpleNamespace(View=self.view, ViewportPoint=types.SimpleNamespace(X=xy[0], Y=xy[1]), Cancel=False, ShiftKeyDown=shift,
                                     CtrlKeyDown=False, IsOverGumball=lambda: False, MouseButton=Rhino.UI.MouseButton.Left)

    def drag(self, a, b, steps=12):
        """Press at a, move to b, let go. Returns (the last preview, milliseconds of one move)."""
        from mindcanvas.viewport import overlay
        a, b = self.at(a), self.at(b)
        e = self.event(a)
        overlay.on_down(e)
        if not e.Cancel:
            return None, 0.0
        t = time.time()
        for i in range(1, steps + 1):
            k = float(i) / steps
            overlay.on_move(self.event((a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)))
        ms = 1000.0 * (time.time() - t) / steps
        got = overlay.state()["press"]["drag"]
        overlay.on_up(self.event(b))
        return got, ms


def show(doc, name, box):
    """A view by its title, zoomed to a box. Whatever renamed the views before, there is always one: the last resort is turned to it."""
    views = list(doc.Views)
    found = [v for v in views if v.ActiveViewport.Name == name] or views[-1:]
    if not found:
        return None
    v = found[0]
    if v.ActiveViewport.Name != name:
        v.ActiveViewport.SetProjection(getattr(Rhino.Display.DefinedViewportProjection, name), name, True)
    doc.Views.ActiveView = v
    v.ActiveViewport.ZoomBoundingBox(box)
    v.Redraw()
    return v


# -- windows and doors -----------------------------------------------------------------------------------------------
def openings(m):
    from mindcanvas.viewport import overlay
    doc = m.doc
    w = m.wall((0, 0), (24, 0))
    a, b = m.opening(w, 60), m.opening(w, 200, "Door - Wood Flush", height=84, sill=0)
    got = m.click(m.parts(a)[0])
    own = set(str(p.Id) for p in m.parts(a)) | set([str(a)])
    check(set(str(o.Id) for o in got) == own, "a click on a window takes its {} parts and its line, nothing else".format(len(own) - 1))
    check([str(d.Id) for d in props.selected(doc)] == [str(a)], "the panel sees just the window")
    got = m.click(grouping.own_parts(doc, w)[0])
    check(not any(o.Attributes.GetUserString(grouping.OPENING_TEXT) for o in got), "a click on the wall takes no window along")

    m.click(m.parts(a)[0])
    t = time.time()
    m.move(2, 0.5)
    say("     Move and rebuild: {:.2f} s".format(time.time() - t))
    check(abs(m.station(a) - 84) < 0.05 and len(m.parts(a)) == len(own) - 1, "Rhino's Move carries it along the wall")
    check([str(d.Id) for d in props.selected(doc)] == [str(a)], "and it stays selected")
    m.move((200 - 84) / 12.0)
    check(abs(m.station(a) - 84) < 0.05 and m.parts(a), "moved onto the door it goes back")

    box = G.BoundingBox(G.Point3d(-2 * m.f, -4 * m.f, -1 * m.f), G.Point3d(26 * m.f, 4 * m.f, 10 * m.f))
    for name in ("Top", "Front", "Perspective"):
        v = show(doc, name, box)
        if v is None:
            say("     no {} view here".format(name))
            continue
        mouse = Mouse(v)
        s0 = m.station(a)
        z = 0.0 if name == "Top" else 54 / 12.0
        P = lambda st: G.Point3d(st / 12.0 * m.f, 0, z * m.f)
        d = overlay.driver_at(v, mouse.at(P(s0)))
        if not check(d is not None and d.Id == a, "{}: the window is what the mouse is on".format(name)):
            continue
        doc.Objects.UnselectAll()
        got, ms = mouse.drag(P(s0), P(s0 + 24))
        check(got is not None and abs(m.station(a) - s0 - 24) < 4, "{}: dragging it moved it to {:.1f} from {:.1f} ({:.1f} ms a move)".format(
            name, m.station(a), s0, ms))
        check([str(x.Id) for x in props.selected(doc)] == [str(a)], "{}: it is selected afterwards".format(name))
        seen = [overlay.driver_at(v, mouse.at(G.Point3d((m.station(a) + dx) / 12.0 * m.f, 0, (z + dz if z else 0) * m.f)))
                for dx in (-12, -6, 0, 6, 12) for dz in (-1.5, -0.5, 0.5, 1.5)]
        check(all(o is not None and o.Id == a for o in seen), "{}: all over it the window is what the mouse is on, selected as it is ({} of {})".format(
            name, sum(o is not None and o.Id == a for o in seen), len(seen)))
        got, _ = mouse.drag(P(m.station(a)), P(s0))
        check(got is not None and abs(m.station(a) - s0) < 4, "{}: selected already, it is dragged back".format(name))
    # up to the next one: where the outline stops it is built
    v = show(doc, "Top", box)
    s0 = m.station(a)
    got, _ = Mouse(v).drag(G.Point3d(s0 / 12.0 * m.f, 0, 0), G.Point3d((m.station(b) - 30) / 12.0 * m.f, 0, 0))
    check(got is not None and got.changes and abs(m.station(a) - got.changes["station"]) < 0.01 and m.parts(a),
          "dragged up to the door it stops beside it ({:.2f}, the door at {:.2f})".format(m.station(a), m.station(b)))
    n = len(grouping.own_parts(doc, w))
    m.click(m.parts(b)[0])
    m.delete()
    check(m.get(b) is None or m.get(b).IsDeleted, "Delete takes the door")
    check(len(grouping.own_parts(doc, w)) > 0 and not doc.Objects.FindByUserString(grouping.OPENING_TEXT, str(b), True), "and the wall closes ({} parts were there)".format(n))

    # an older model: every part in the wall's group
    i = grouping.index_of(doc, "wall", w)
    with live.quiet():
        for o in m.parts(a) + [m.get(a)]:
            x = o.Attributes.Duplicate()
            x.RemoveFromAllGroups()
            if meta.is_part(o):
                x.AddToGroup(i)
            doc.Objects.ModifyAttributes(o, x, True)
    from mindcanvas import shell
    t = time.time()
    shell.regroup()
    check(set(str(o.Id) for o in m.click(m.parts(a)[0])) == set(str(p.Id) for p in m.parts(a)) | set([str(a)]),
          "a model from an older version is regrouped ({:.0f} ms)".format(1000 * (time.time() - t)))


# -- walls --------------------------------------------------------------------------------------------------------------------
def orange(view):
    """Pixels in the color of the layer the walls' lines are on."""
    b = view.CaptureToBitmap(System.Drawing.Size(300, 200))
    n = 0
    for x in range(0, 300):
        for y in range(0, 200):
            c = b.GetPixel(x, y)
            n += c.R > 200 and 60 < c.G < 170 and c.B < 90
    b.Dispose()
    return n


def frames(view, n=10):
    t = time.time()
    for _ in range(n):
        view.Redraw()
    return 1000.0 * (time.time() - t) / n


def ends(m, w):
    c = m.get(w).Geometry
    return [round(v / m.f, 2) for p in (c.PointAtStart, c.PointAtEnd) for v in (p.X, p.Y)]


def rhino(m, text):
    """One of Rhino's own commands on the selection, then live mode."""
    ok = Rhino.RhinoApp.RunScript(text, False)
    m.idle()
    return ok


def near(a, b, tol=0.02):
    return len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


def walls(m):
    from mindcanvas import pathlines
    from mindcanvas.viewport import overlay
    doc, f = m.doc, m.f
    drivers = lambda: set(str(d.Id) for d in meta.all_drivers(doc, "wall"))
    own = lambda w: grouping.own_parts(doc, w)
    s, e = m.wall((20, 0), (0, 0)), m.wall((20, 12), (20, 0))
    n, w = m.wall((0, 12), (20, 12)), m.wall((0, 0), (0, 12))
    p = m.wall((8, 0), (8, 12), style=PART)
    win = m.opening(n, 60)
    door = m.opening(n, 180, "Door - Wood Flush", height=84, sill=0)
    box = G.BoundingBox(G.Point3d(-4 * f, -4 * f, -1 * f), G.Point3d(26 * f, 18 * f, 10 * f))
    top = show(doc, "Top", box)
    if top is None:
        check(False, "a Top view to test in")
        return

    # nobody sees the lines
    pathlines.disable()
    top.Redraw()
    seen, t0 = orange(top), frames(top)
    pathlines.enable(doc)
    top.Redraw()
    left, t1 = orange(top), frames(top)
    check(not pathlines._state()["failed"], "the lines can be left out of the picture")
    check(seen > 20 and left < seen / 10.0, "and they are ({} orange dots before, {} after)".format(seen, left))
    say("     a picture takes {:.1f} ms with the lines hidden, {:.1f} ms with them".format(t1, t0))

    # a click takes the wall with its line
    got = m.click(own(p)[0])
    check(set(str(o.Id) for o in got) == set(str(o.Id) for o in own(p)) | set([str(p)]), "a click on a wall takes all of it, its line too")
    check([str(d.Id) for d in props.selected(doc)] == [str(p)], "the panel sees the wall")

    # Rhino's own commands
    m.click(own(p)[0])
    t = time.time()
    if not rhino(m, "_-Move _Vertical=_No 0,0,0 {:.6f},0,0".format(2 * f)) or near(ends(m, p), [8, 0, 8, 12]):
        say("     Move can't be scripted here; moved without the command")
        m.move(2)
    check(near(ends(m, p), [10, 0, 10, 12]) and own(p), "Move: the wall is where it was moved to ({:.2f} s)".format(time.time() - t))
    check([str(d.Id) for d in props.selected(doc)] == [str(p)], "and it stays selected")

    before = drivers()
    m.click(own(n)[0])
    rhino(m, "_-Copy _Vertical=_No 0,0,0 0,{:.6f},0 _Enter".format(20 * f))
    new = drivers() - before
    if check(len(new) == 1, "Copy makes one new wall ({})".format(len(new))):
        c = System.Guid(list(new)[0])
        ops = grouping.core.hosted(doc, c)
        check(near(ends(m, c), [0, 32, 20, 32]) and len(own(c)) == len(own(n)), "with as many parts as the first ({} and {})".format(
            len(own(c)), len(own(n))))
        check(len(ops) == 2 and all(grouping.opening_parts(doc, o) for o in ops), "with its window and its door")
        check(not [o for o in engine.orphan_parts(doc)], "nothing loose is left behind")

    before = drivers()
    m.click(own(n)[0])
    rhino(m, "_-Mirror _Copy=_Yes {0:.6f},0,0 {0:.6f},{1:.6f},0".format(40 * f, f))
    new = drivers() - before
    if check(len(new) == 1, "Mirror makes one new wall ({})".format(len(new))):
        c = m.get(System.Guid(list(new)[0]))
        check(near(ends(m, c.Id), [80, 12, 60, 12]) and meta.params(c).get("flip") is True, "with its outside on the same side")

    # the mouse
    for name in ("Top", "Perspective"):
        v = show(doc, name, box)
        if v is None:
            continue
        mouse = Mouse(v)
        z = 108 / 12.0 if name != "Top" else 0
        P = lambda x, y: G.Point3d(x * f, y * f, z * f)
        x0 = ends(m, p)[0]
        d = overlay.driver_at(v, mouse.at(P(x0, 6)))
        if not check(d is not None and d.Id == p, "{}: the partition is what the mouse is on".format(name)):
            continue
        doc.Objects.UnselectAll()
        selection.touch()
        t = time.time()
        got, ms = mouse.drag(P(x0, 6), P(x0 - 2, 6))
        check(got is not None and abs(ends(m, p)[0] - (x0 - 2)) < 0.4, "{}: dragging it moved it to {:.2f} from {:.2f} ({:.1f} ms a move, {:.2f} s in all)".format(
            name, ends(m, p)[0], x0, ms, time.time() - t))
        x1 = ends(m, p)[0]
        got, _ = mouse.drag(P(x1, 6), P(x1 + 1, 6))
        check(got is not None and abs(ends(m, p)[0] - x1 - 1) < 0.4, "{}: selected already, it drags the same".format(name))
        mouse.drag(P(ends(m, p)[0], 6), P(x1, 6))
        y0 = ends(m, n)[1]
        got, ms = mouse.drag(P(14, y0), P(14, y0 + 2))
        y1 = ends(m, n)[1]
        check(abs(y1 - y0 - 2) < 0.4 and near(ends(m, e), [20, y1, 20, 0]) and near(ends(m, w), [0, 0, 0, y1]) and near(ends(m, p)[3:], [y1]),
              "{}: an outside wall takes the walls joined to it along ({:.1f} ms a move)".format(name, ms))
        check(abs(m.station(win) - 60) < 0.05 and m.parts(win), "{}: its window rides along".format(name))

    # an end by its dot
    v = show(doc, "Top", box)
    mouse = Mouse(v)
    lone = m.wall((4, -3), (12, -3), style=PART)
    m.click(own(lone)[0])
    overlay.refresh(doc)
    dots = [q for sh in overlay.state()["shapes"] for q in sh.dots]
    if check(len(dots) == 2, "a selected wall has a dot at each end"):
        q = dots[1].point
        mouse.drag(q, q + G.Vector3d(3 * f, 0.1 * f, 0))
        check(near(ends(m, lone), [4, -3, 15, -3], 0.3), "dragging one makes the wall longer: {}".format(ends(m, lone)))

    # an arc
    a = doc.Objects.AddArc(G.Arc(G.Point3d(30 * f, 0, 0), G.Point3d(35 * f, 3 * f, 0), G.Point3d(40 * f, 0, 0)))
    engine.create(doc, m.get(a), PART, {"height": 108}, m.lib)
    m.click(own(a)[0])
    overlay.refresh(doc)
    dots = [q for sh in overlay.state()["shapes"] for q in sh.dots]
    if check(len(dots) == 3, "a curved wall has three dots"):
        v = show(doc, "Top", G.BoundingBox(G.Point3d(26 * f, -4 * f, 0), G.Point3d(44 * f, 10 * f, 0)))
        q = dots[1].point
        L0 = m.get(a).Geometry.GetLength()
        Mouse(v).drag(q, q + G.Vector3d(0, 2 * f, 0))
        check(m.get(a).Geometry.GetLength() > L0 + 0.5 * f and own(a), "its middle dot bends it")

    # Delete
    m.click(own(n)[0])
    t = time.time()
    m.delete()
    check((m.get(n) is None or m.get(n).IsDeleted) and (m.get(win) is None or m.get(win).IsDeleted) and not engine.orphan_parts(doc),
          "Delete takes the wall, its line, its window and its door ({:.2f} s)".format(time.time() - t))
    check(str(n) not in meta.joined_ids(m.get(e)) and own(e), "the walls beside it close up")

    # a curtain wall is one thing too
    c = doc.Objects.AddCurve(G.LineCurve(G.Point3d(0, -20 * f, 0), G.Point3d(20 * f, -20 * f, 0)))
    engine.create(doc, m.get(c), CURTAIN, {"height": 120, "lod": "schematic"}, m.lib)
    got = m.click(own(c)[0])
    check(str(c) in set(str(o.Id) for o in got) and pathlines.is_hidden(c), "a curtain wall has its line with it, unseen")
    m.move(0, -2)
    check(near(ends(m, c), [0, -22, 20, -22]) and own(c), "and moves as one")
    engine.update_params(doc, m.get(c), {"grid": "custom", "verticals": [50, 110, 200]}, m.lib)
    v = show(doc, "Top", G.BoundingBox(G.Point3d(-6 * f, -28 * f, 0), G.Point3d(24 * f, -16 * f, 0)))
    m.click(own(c)[0])
    overlay.refresh(doc)
    dots = [q for sh in overlay.state()["shapes"] for q in sh.dots]
    if check(len(dots) == 2, "it has a dot at each end"):
        Mouse(v).drag(dots[0].point, dots[0].point + G.Vector3d(-2 * f, 0, 0))
        by = -12.0 * ends(m, c)[0]
        got = meta.params(m.get(c))["verticals"]
        check(by > 12 and near(got, [50 + by, 110 + by, 200 + by], 0.05), "its start dragged by {:.0f} in, its grid lines stay where they are: {}".format(by, got))


PARTS = [("Windows and doors", openings), ("Walls", walls)]


def run(doc, log=None):
    global LOG
    LOG = log or LOG
    del problems[:]
    if docutil.object_count(doc):
        Rhino.RhinoApp.WriteLine("This test needs a new, empty file. Nothing was changed.")
        return False
    if os.path.exists(LOG):
        os.remove(LOG)
    from mindcanvas.viewport import overlay
    engine.setup_document(doc)
    lib = library.get(force_reload=True)
    say("Direct editing, Rhino {}".format(Rhino.RhinoApp.Version))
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
