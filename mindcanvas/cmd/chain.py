"""Drawing a line of points with the thing's real thickness under the mouse, and the loop that lets a tool stay
on: used by MCDrawWall, MCDrawCurtain, the corners of MCDrawFloor / MCDrawRoof and the Draw option of
MCWall, MCCurtainWall, MCFloor, MCRoof and MCStair.

    points(doc, band, title, settings)    -> (band, closed, how)
    draw_curve(doc, prompt, closed)       a plain rubber band -> curve or None
    Loop(doc, lib, label).run(...)        draw, build, start the next one
"""

import Rhino

from .. import ask, docutil, engine, launch, meta, remove, theme
from . import ui

RI = ask
G = Rhino.Geometry
DONE, STOP, UNDO, OTHER = "done", "stop", "undo", "other"


class Line(object):
    """The preview of a plain line (no thickness): same surface as ghost.WallBand."""

    def __init__(self, doc):
        self.doc, self.points, self.mids, self.through, self.xy = doc, [], {}, None, None

    def curve(self, closed=False):
        from ..viewport import ghost
        return ghost.path(self.points, self.mids, closed)

    def on_mouse_move(self, sender, e):
        p = e.WindowPoint
        self.xy = (p.X, p.Y)

    def on_draw(self, sender, e):
        from .. import units
        from ..viewport import ghost, shapes
        if not self.points:
            return
        try:
            p = G.Point3d(e.CurrentPoint.X, e.CurrentPoint.Y, self.points[0].Z)
            mids = dict(self.mids)
            if self.through is not None:
                mids[len(self.points) - 1] = self.through
            col = ghost._c(ghost._ink())
            e.Display.DrawPolyline(shapes.pts(ghost.path(self.points + [p], mids)), col, int(theme.num("canvas.preview.width")))
            if self.xy is not None:
                L = self.points[-1].DistanceTo(p) / units.inch_scale(self.doc)
                ghost._tag(e.Display, e.Viewport, [shapes.fmt(L)], self.xy)
        except Exception as ex:
            print("Mind Canvas preview: {}".format(ex))


def _far(doc, a, b):
    return a.DistanceTo(b) > doc.ModelAbsoluteTolerance * 10


def points(doc, band, title, settings=None, first=None, need=2, ring=False):
    """Pick points until Enter (DONE), Close (closed is True), Esc or another tool (STOP). UNDO: Undo with no
    point left. OTHER: an option of `settings` ended the picking. settings: object with
        options(gp)            adds its options
        picked(gp)             reads the option that was used; True when the band must be made again
        band()                 a new band with the current settings
        prompt()               optional text for the prompt
    ring: the line closes when it is finished (floors and roofs)."""
    if first is not None:
        band.points.append(first)
    arc = 0                                     # 1: the next point is on an arc, 2: it ends the arc
    while True:
        n = len(band.points)
        gp = launch.stoppable(RI.Custom.GetPoint())
        gp.SetCommandPrompt("Start of the {}".format(title) if n == 0 else
                            "A point the arc passes through" if arc == 1 else "End of the arc" if arc == 2 else
                            "Next point" + (" (Enter to finish)" if n >= need else ""))
        gp.AcceptNothing(True)
        gp.AcceptUndo(True)
        i_close = gp.AddOption("Close", label="Close the loop") if n >= 3 and not ring else -1
        i_arc = gp.AddOption("Line" if arc else "Arc", label="Straight again" if arc else "Next one is an arc") if n else -1
        i_undo = gp.AddOption("Undo", label="Drop the last point") if n else -1
        if settings is not None:
            settings.options(gp)
        if n:
            gp.SetBasePoint(band.points[-1], True)
            gp.Constrain(G.Plane(G.Point3d(0, 0, band.points[0].Z), G.Vector3d.ZAxis), False)
        gp.MouseMove += band.on_mouse_move
        gp.DynamicDraw += band.on_draw
        res = gp.Get()
        if res == RI.GetResult.Point:
            p = gp.Point()
            if n:
                p = G.Point3d(p.X, p.Y, band.points[0].Z)
            if arc == 1:
                band.through, arc = p, 2
                continue
            if n and not _far(doc, p, band.points[-1]):
                continue                        # the same point twice
            if n >= 3 and not _far(doc, p, band.points[0]):
                if band.through is not None:
                    band.mids[n - 1], band.through = band.through, None
                return band, True, DONE         # back at the start: closed
            if band.through is not None:
                band.mids[n - 1], band.through = band.through, None
            band.points.append(p)
            arc = 0
        elif res == RI.GetResult.Undo or res == RI.GetResult.Option and gp.OptionIndex() == i_undo:
            if arc:
                band.through, arc = None, 0
            elif n:
                band.points.pop()
                band.mids.pop(len(band.points) - 1, None)
            else:
                return band, False, UNDO
        elif res == RI.GetResult.Option:
            i = gp.OptionIndex()
            if i == i_close:
                return band, True, DONE
            if i == i_arc:
                band.through, arc = None, 0 if arc else 1
            elif settings is not None:
                again = settings.picked(gp)
                if again == OTHER:
                    return band, False, OTHER
                if again:
                    band = _again(band, settings)
        elif res == RI.GetResult.Nothing:
            if n == 0:
                return band, False, STOP
            if n >= need:
                return band, ring, DONE
            ui.say("Pick at least {} points, or press Esc.".format(need))
        elif res == RI.GetResult.CustomMessage and str(gp.CustomMessage()) == launch.STYLE:
            if settings is not None and settings.style_changed():
                band = _again(band, settings)
        else:                                   # Esc, another tool, or Rhino closes
            return band, ring, "exit" if res == RI.GetResult.ExitRhino else STOP


def _again(band, settings):
    new = settings.band()
    new.points, new.mids, new.through, new.xy = band.points, band.mids, band.through, band.xy
    return new


def draw_curve(doc, title, closed=False):
    """A new curve drawn point by point, or None."""
    from ..viewport import ghost
    band, ring, how = points(doc, Line(doc), title, need=3 if closed else 2, ring=closed)
    if how != DONE:
        return None
    return doc.Objects.FindId(docutil.in_model(doc, doc.Objects.AddCurve(ghost.path(band.points, band.mids, ring))))


class Loop(object):
    """Things built while a tool stays on. add() builds one; undo() takes the last one back."""

    def __init__(self, doc, lib, label):
        self.doc, self.lib, self.label, self.made = doc, lib, label, []

    def add(self, curve, name, params):
        """Build on a new curve. When that fails nothing stays behind and the tool goes on."""
        doc = self.doc
        oid = docutil.in_model(doc, doc.Objects.AddCurve(curve))
        try:
            r = engine.create(doc, doc.Objects.FindId(oid), name, params, self.lib)
        except Exception as ex:
            with engine._quiet():
                engine.delete_parts(doc, oid)
                doc.Objects.Delete(oid, True)
            ui.say("This {} could not be built: {}. Nothing was added.".format(self.label, str(ex).rstrip(". ")))
            doc.Views.Redraw()
            return None
        self.made.append(oid)
        ui.report(r, "{}:".format(self.label.capitalize()))
        doc.Views.Redraw()
        return r

    def undo(self):
        while self.made:
            d = self.doc.Objects.FindId(self.made.pop())
            if d is None or not meta.is_driver(d):
                continue
            remove.delete(self.doc, [d], self.lib)
            ui.say("Took the last {} back.".format(self.label))
            self.doc.Views.Redraw()
            return
        ui.say("Nothing left to take back here. Esc stops, then Ctrl+Z undoes earlier work.")

    def result(self):
        return ui.Result.Success if self.made else ui.Result.Cancel

    def run(self, title, settings):
        """Draw lines and build each one with settings.name / params(), until Esc. A line that is still being drawn
        when the tool stops is built too: nothing you clicked is lost (Undo drops points)."""
        from ..viewport import ghost
        while True:
            launch.drawing_with(settings.name)
            band, closed, how = points(self.doc, settings.band(), title, settings)
            if how == UNDO:
                self.undo()
                continue
            if how in (DONE, STOP) and len(band.points) >= 2:
                self.add(ghost.path(band.points, band.mids, closed), settings.name, settings.params())
                settings.remember()
            if how != DONE:
                return self.result()
