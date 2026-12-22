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
    """A view by its title, zoomed to a box."""
    for v in doc.Views:
        if v.ActiveViewport.Name == name:
            doc.Views.ActiveView = v
            v.ActiveViewport.ZoomBoundingBox(box)
            v.Redraw()
            return v
    return None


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
        mouse.drag(P(m.station(a)), P(s0))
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


PARTS = [("Windows and doors", openings)]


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
