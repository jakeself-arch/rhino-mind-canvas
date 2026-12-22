"""MCDrawWall (W): draw walls with the active style, one after the other, until Esc.

The panel has the curve tools (curvetools.py): lines, arc, circle, ellipse, rectangle, polygon, smooth curve, control points,
picking a curve, and Rhino's other curve commands. One click switches, also in the middle of a wall: what is drawn so far is
kept, or its first point is the first point of the new tool. Under the tools are the settings of the wall: Style, Height,
Location (which line of the wall you draw) and Flip; they stay when the tool changes. With curves selected, W turns them into
walls instead (MCWall)."""

import scriptcontext
import Rhino

from .. import ask, curves, docutil, geo, launch, library, meta, units
from ..kinds import wall as wallkind
from . import chain, curvetools, snapping, ui
from .wall import REF_OPTIONS, STICKY

RI = ask
G = Rhino.Geometry
TOOLS = STICKY + ".tools"           # how each tool was used last
STOP, AGAIN = "stop", "again"


class WallSettings(object):
    def __init__(self, doc, lib):
        self.doc, self.lib = doc, lib
        self.st = dict(scriptcontext.sticky.get(STICKY) or {})
        self.flip = bool(self.st.get("flip", False))
        self.name = None
        self.use(ui.current_assembly(lib, "wall", doc))

    def use(self, name):
        if not name or name == self.name:
            return False
        asm = self.lib.assembly(name)
        first = self.name is None
        self.name = name
        if first:
            self.height = ui.length_option(units.parse_length(self.st.get("height", asm.get("default_height", "10'"))), self.doc)
        self.reference = asm.get("default_reference", self.st.get("reference", "center"))
        return True

    def style_changed(self):
        """Another style became active (a click in the panel) while the tool is on."""
        changed = self.use(ui.current_assembly(self.lib, "wall", self.doc))
        launch.drawing_with(self.name)
        return changed

    def options(self, gp):
        self.i_style = ui.add_option_style(gp, self.lib, "wall", self.name)
        ui.add_option_double(gp, "Height", self.height)
        self.i_ref = ui.add_option_list(gp, "Location", REF_OPTIONS, wallkind.REFERENCES.index(self.reference), label="Location line")
        self.opt_flip = RI.Custom.OptionToggle(self.flip, "No", "Yes")
        ui.add_option_toggle(gp, "Flip", self.opt_flip, label="Finish on the other side")

    def picked(self, gp):
        i = gp.OptionIndex()
        if i == self.i_style:
            ui.style_option(gp, self.lib, "wall")
            self.style_changed()
        elif i == self.i_ref:
            self.reference = wallkind.REFERENCES[gp.Option().CurrentListOptionIndex]
        self.flip = bool(self.opt_flip.CurrentValue)
        if units.to_inches(self.doc, self.height.CurrentValue) < 1.0:
            ui.say("A wall needs a height above zero.")
            self.height.CurrentValue = units.to_model(self.doc, 120.0)
        return True

    def params(self):
        return {"height": round(units.to_inches(self.doc, self.height.CurrentValue), 4), "reference": self.reference,
                "flip": self.flip, "lod": self.st.get("lod", "detail")}

    def band(self):
        from ..viewport import ghost
        return ghost.WallBand(self.doc, self.lib, self.name, self.params())

    def remember(self):
        self.st = self.params()
        scriptcontext.sticky[STICKY] = dict(self.st)


class WallTools(WallSettings):
    """The settings of a wall with the curve tools on top. now: the tool; ways: how each one draws."""

    def __init__(self, doc, lib):
        super(WallTools, self).__init__(doc, lib)
        kept = scriptcontext.sticky.get(TOOLS) or {}
        self.now = curvetools.TOOLS[0]                              # W starts with lines, whatever was drawn last
        self.ways = dict(kept.get("ways") or {})
        self.sides = RI.Custom.OptionInteger(int(kept.get("sides", 6)), 3, 60)
        self.degree = RI.Custom.OptionInteger(int(kept.get("degree", 3)), 1, 11)
        self.corner = ui.length_option(kept.get("corner", 0.0), doc)
        self.corner.lo = 0.0
        self.radius = {}                                            # by tool, as typed; gone when W ends
        self.keep = RI.Custom.OptionToggle(bool(kept.get("keep", False)), "No", "Yes")
        self.command = self.i_command = self.i_other = self.i_way = self.i_radius = None

    def way(self):
        return self.now.way(self.ways.get(self.now.name))

    def radius_text(self, t):
        """What a radius box takes: nothing, or a length."""
        if not str(t).strip():
            return None
        try:
            v = units.parse_length(t)
        except (ValueError, ZeroDivisionError):
            raise ValueError(ask.LENGTH_HINT)
        if v < 1.0:
            raise ValueError("A radius is at least 1\".")
        return v

    def options(self, gp):
        names = [t.name for t in curvetools.TOOLS]
        self.i_tool = ui.add_option_list(gp, "Tool", names, names.index(self.now.name), labels=[t.label for t in curvetools.TOOLS],
                                         label="Draw with", look="tools")
        way, self.i_way, self.i_radius, self.i_command, self.i_other = self.way(), None, None, None, None
        if len(self.now.ways) > 1:
            self.i_way = ui.add_option_list(gp, "Way", [w.name for w in self.now.ways], self.now.ways.index(way),
                                            labels=[w.label for w in self.now.ways], label="Drawn by")
        for b in way.boxes if way is not None else ():
            if b == "Radius":
                self.i_radius = ui.add_option_text(gp, "Radius", self.radius.get(self.now.name, ""), check=self.radius_text,
                                                   tip="Leave it empty and the mouse sets it.", hint="by mouse")
            elif b == "Sides":
                gp.AddOptionInteger("Sides", self.sides)
            elif b == "Degree":
                gp.AddOptionInteger("Degree", self.degree, tip="How tight the curve follows its points: 1 is straight, 3 is usual.")
            elif b == "CornerRadius":
                ui.add_option_double(gp, "CornerRadius", self.corner, tip="0 for square corners.")
        if self.now.name == "Pick":
            ui.add_option_toggle(gp, "KeepCurve", self.keep, label="Keep the curve too")
        if self.now.name == "Rhino":
            self.i_command = ui.add_option_list(gp, "Command", [n for n, _, _ in curvetools.RHINO], self.command,
                                                labels=[l for _, l, _ in curvetools.RHINO], label="Rhino's commands", look="names")
            self.i_other = ui.add_option_text(gp, "Other", "", label="Another command", check=self.other_text,
                                              tip="The name of any Rhino command that draws a curve.", hint="its name")
        super(WallTools, self).options(gp)

    @staticmethod
    def other_text(t):
        if str(t).strip() and curvetools.script(t) is None:
            raise ValueError("Type the name of a Rhino command, like Conic.")

    def picked(self, gp):
        """True: draw the preview again. chain.OTHER: another tool, or another way to draw with this one."""
        i = gp.OptionIndex()
        if i == self.i_tool:
            t = curvetools.TOOLS[gp.Option().CurrentListOptionIndex]
            same, self.now = t is self.now, t
            return not same and chain.OTHER
        if i == self.i_way:
            w = self.now.ways[gp.Option().CurrentListOptionIndex]
            same = w is self.way()
            self.ways[self.now.name] = w.name
            return not same and chain.OTHER
        if i == self.i_radius:
            self.radius[self.now.name] = ui.option_text(gp)
            return True
        if i == self.i_command:
            self.command = gp.Option().CurrentListOptionIndex
            return chain.OTHER
        if i == self.i_other:
            self.typed = ui.option_text(gp)
            return chain.OTHER
        return super(WallTools, self).picked(gp)

    def values(self):
        s = units.inch_scale(self.doc)
        r = self.radius_text(self.radius.get(self.now.name, "")) if "Radius" in self.way().boxes else None
        view = self.doc.Views.ActiveView
        axes = snapping._axes(view.ActiveViewport.ConstructionPlane()) if view is not None else ((1.0, 0.0), (0.0, 1.0))
        return curvetools.Values(s, self.doc.ModelAbsoluteTolerance, r * s if r else None, int(self.sides.CurrentValue),
                                 self.corner.CurrentValue, int(self.degree.CurrentValue), axes)

    def curve_band(self):
        from ..viewport import curveband
        return curveband.CurveBand(self.doc, self.lib, self.name, self.params(), self.way(), self.values())

    def remember(self):
        super(WallTools, self).remember()
        self.remember_tools()

    def remember_tools(self):
        scriptcontext.sticky[TOOLS] = {"ways": dict(self.ways), "sides": int(self.sides.CurrentValue), "degree": int(self.degree.CurrentValue),
                                       "corner": units.to_inches(self.doc, self.corner.CurrentValue), "keep": bool(self.keep.CurrentValue)}


def no(why):
    """Why a click or a curve doesn't work: in the view, in the panel and in the command history."""
    from ..viewport import overlay
    text = str(why)[:1].upper() + str(why)[1:].rstrip(". ") + "."
    overlay.say(text, True)
    ask.tell(text)


class WallLoop(chain.Loop):
    """Walls drawn with one tool after the other until Esc."""

    def __init__(self, doc, lib, settings):
        super(WallLoop, self).__init__(doc, lib, "wall")
        self.s = settings
        self.used = {}                          # wall id: the curve it was made of (geometry, attributes)

    # -- building ----------------------------------------------------------------------------------------------------
    def wall(self, curve):
        r = self.add(curve, self.s.name, self.s.params())
        if r is not None:
            self.s.remember()
        return r

    def failed(self, why):
        no(why)

    def undo(self):
        """The last wall goes; the curve it was made of comes back."""
        doc, there = self.doc, list(self.made)
        super(WallLoop, self).undo()
        for i in there:
            if i not in self.made and str(i) in self.used:
                docutil.in_model(doc, doc.Objects.AddCurve(*self.used.pop(str(i))))
                doc.Views.Redraw()

    # -- the loop ------------------------------------------------------------------------------------------------------
    def draw(self):
        first = None
        try:
            while True:
                launch.drawing_with(self.s.name)
                name = self.s.now.name
                if name == "Pick":
                    first = self.pick()
                elif name == "Rhino":
                    first = self.rhino()
                elif name == "Lines" and self.s.way().make is None:
                    first = self.lines(first)
                else:
                    first = self.shape(first)
                if first is STOP:
                    return self.result()
                first = None if first is AGAIN else first
        finally:
            self.s.remember_tools()

    def lines(self, first):
        """Straight pieces and arcs, as chain.Loop.run draws them."""
        from ..viewport import ghost
        band, closed, how = chain.points(self.doc, self.s.band(), "wall", self.s, first)
        if how == chain.UNDO:
            self.undo()
            return AGAIN
        if len(band.points) >= 2:
            self.wall(ghost.path(band.points, band.mids, closed))
        if how == chain.OTHER:
            return band.points[0] if len(band.points) == 1 else AGAIN
        return AGAIN if how == chain.DONE else STOP

    def shape(self, first):
        """One wall with a tool from curvetools. Returns the point that the next tool starts with, AGAIN or STOP."""
        doc, s = self.doc, self.s
        band = s.curve_band()
        if first is not None:
            band.points.append(first)
        snap = snapping.Snapper(doc)
        while True:
            way, pts = band.way, band.points
            n, need = len(pts), way.need(band.values)
            gp = launch.stoppable(RI.Custom.GetPoint())
            gp.SetCommandPrompt(way.prompts[min(n, len(way.prompts) - 1)] + (" (Enter to finish)" if way.free and n >= 2 else ""))
            gp.AcceptNothing(True)
            gp.AcceptUndo(True)
            i_close = gp.AddOption("Close", label="Close the loop") if way.free and n >= 3 else -1
            s.options(gp)
            if n:
                gp.SetBasePoint(pts[-1], True)
            snap.attach(gp, band, pts)
            res = gp.Get()
            if res == RI.GetResult.Point:
                p = snap.point(gp)
                if way.free:
                    if n >= 3 and not chain._far(doc, p, pts[0]):
                        if self.finish(band, True):
                            return AGAIN
                    elif not n or chain._far(doc, p, pts[-1]):
                        pts.append(p)
                    continue
                if n and not chain._far(doc, p, pts[-1]):
                    continue                            # the same place twice
                try:
                    got = band.made(pts + [p])
                    band.sweep = getattr(got, "sweep", None)
                    if n + 1 < need:
                        pts.append(p)
                        continue
                    if got.curve is None:
                        continue                        # no size yet
                    if self.fits(band, got.curve):
                        self.wall(got.curve)
                        return AGAIN
                except curvetools.CantDraw as ex:
                    no(ex)
            elif res == RI.GetResult.Undo:
                if not n:
                    self.undo()
                    return AGAIN
                pts.pop()
            elif res == RI.GetResult.Option:
                if gp.OptionIndex() == i_close:
                    if self.finish(band, True):
                        return AGAIN
                    continue
                again = s.picked(gp)
                if again == chain.OTHER:
                    if way.free and n >= 2:
                        self.finish(band)
                        return AGAIN
                    return pts[0] if n else AGAIN
                if again:
                    band = self.again(band)
            elif res == RI.GetResult.Nothing:
                if n == 0:
                    return STOP
                if way.free and n >= 2:
                    if self.finish(band):
                        return AGAIN
                elif not way.free:
                    ui.say("{}, or press Esc.".format("Click once more" if need - n == 1 else "Click {} more times".format(need - n)))
                else:
                    ui.say("Pick at least 2 points, or press Esc.")
            elif res == RI.GetResult.CustomMessage and str(gp.CustomMessage()) == launch.STYLE:
                if s.style_changed():
                    band = self.again(band)
            else:                                       # Esc, another tool, or Rhino closes: nothing clicked is lost
                if way.free and n >= 2:
                    self.finish(band)
                return STOP

    def again(self, band):
        """The same clicks with other settings."""
        new = self.s.curve_band()
        new.points, new.xy, new.sweep = band.points, band.xy, band.sweep
        return new

    def fits(self, band, curve):
        why = band.fault(curve)
        if why is not None:
            no(why[0])
        return why is None

    def finish(self, band, ring=False):
        """Build a free curve. False, with the reason in the view, when it can't be a wall like this: the points stay."""
        try:
            c = band.way.make(band.points, band.values, ring).curve
        except curvetools.CantDraw as ex:
            no(ex)
            return False
        return c is not None and self.fits(band, c) and self.wall(c) is not None

    # -- curves that are there -------------------------------------------------------------------------------------------
    def convert(self, o, z=None, keep=False, back=True):
        """A wall on a curve of the model. The curve is used up, unless the wall can't be built or keep is on. back: Undo gives
        it back."""
        doc = self.doc
        tol = doc.ModelAbsoluteTolerance
        g = o.Geometry
        c = curves.flatten(g, g.GetBoundingBox(True).Min.Z if z is None else z, tol)
        if c is None:
            no("This curve is upright, so it has no line on the floor for a wall")
            return False
        if self.wall(curves.plain(c, tol)) is None:
            return False                        # it said why
        if not keep:
            if back:
                self.used[str(self.made[-1])] = (g.DuplicateCurve(), o.Attributes.Duplicate())
            doc.Objects.Delete(o.Id, True)
        return True

    def pick(self):
        doc, s = self.doc, self.s
        while True:
            go = launch.stoppable(RI.Custom.GetObject())
            go.SetCommandPrompt("Click a curve to make it a wall")
            go.SubObjectSelect = False
            go.GroupSelect = False
            go.EnablePreSelect(False, True)
            go.AcceptNothing(True)
            go.AcceptUndo(True)
            go.SetCustomGeometryFilter(RI.Custom.GetObjectGeometryFilter(
                lambda o, geom, ci: isinstance(o.Geometry, G.Curve) and not meta.is_driver(o) and not meta.is_part(o)))
            s.options(go)
            res = go.Get()
            if res == RI.GetResult.Object:
                o = go.Object(0).Object()
                doc.Objects.UnselectAll()
                self.convert(o, keep=bool(s.keep.CurrentValue))
            elif res == RI.GetResult.Undo:
                self.undo()
            elif res == RI.GetResult.Option:
                if s.picked(go) == chain.OTHER:
                    return AGAIN
            elif res == RI.GetResult.CustomMessage and str(go.CustomMessage()) == launch.STYLE:
                s.style_changed()
            else:
                return STOP

    # -- Rhino's own commands ----------------------------------------------------------------------------------------------
    def rhino(self):
        doc, s = self.doc, self.s
        while True:
            s.typed, before = None, s.command
            go = launch.stoppable(RI.Custom.GetOption())
            go.SetCommandPrompt("Choose a Rhino command in the panel" + ("" if before is None else " (Enter for {} again)".format(
                curvetools.RHINO[before][1])))
            go.AcceptNothing(True)
            go.AcceptUndo(True)
            s.options(go)
            res = go.Get()
            if res == RI.GetResult.Option:
                if s.picked(go) == chain.OTHER:
                    if s.now.name != "Rhino":
                        return AGAIN
                    if go.OptionIndex() == s.i_other:
                        if s.typed:
                            self.command(curvetools.script(s.typed), s.typed)
                    else:
                        self.command(curvetools.RHINO[s.command][2], curvetools.RHINO[s.command][1])
            elif res == RI.GetResult.Nothing:
                if before is None:
                    return STOP
                self.command(curvetools.RHINO[before][2], curvetools.RHINO[before][1])
            elif res == RI.GetResult.Undo:
                self.undo()
            elif res == RI.GetResult.CustomMessage and str(go.CustomMessage()) == launch.STYLE:
                s.style_changed()
            else:
                return STOP

    def command(self, script, label):
        """Run a curve command of Rhino's; the curves it leaves become walls."""
        doc = self.doc
        view = doc.Views.ActiveView
        z = view.ActiveViewport.ConstructionPlane().OriginZ if view is not None else 0.0
        doc.Objects.UnselectAll()
        ask.during("Rhino's {}".format(label), "The steps are in the command line",
                   "This one is Rhino's own, so the wall comes when the curve is done.")
        serial = Rhino.DocObjects.RhinoObject.NextRuntimeSerialNumber
        try:
            with launch.inside():
                Rhino.RhinoApp.RunScript(script, False)
        except Exception as ex:
            no("Rhino could not run {}: {}".format(label, ex))
            return
        new = []
        for k in range(int(serial), int(Rhino.DocObjects.RhinoObject.NextRuntimeSerialNumber)):
            o = doc.Objects.Find(k)
            if o is not None and not o.IsDeleted and isinstance(o.Geometry, G.Curve) and not meta.is_part(o) and not meta.is_driver(o):
                new.append(o)
        doc.Objects.UnselectAll()
        if not new:
            ui.say("{} left no curve, so there is no new wall.".format(label))
        bad = sum(1 for o in new if not self.convert(o, z, back=False))
        if bad:
            ui.say("The curve is still there, so you can change it and use Pick." if bad == 1 else
                   "{} curves are still there, so you can change them and use Pick.".format(bad))


def selected_curves(doc, closed=False):
    """Plain curves in the selection (nothing Rhino Mind made)."""
    out = [o for o in doc.Objects.GetSelectedObjects(False, False)
           if isinstance(o.Geometry, Rhino.Geometry.Curve) and not meta.is_driver(o) and not meta.is_part(o)]
    return [o for o in out if o.Geometry.IsClosed] if closed else out


def run():
    doc = ui.doc()
    if selected_curves(doc):
        from . import wall
        return wall.run()
    lib = library.get()
    s = WallTools(doc, lib)
    if s.name is None:
        ui.say("There are no wall styles yet. MCLibrary shows where they come from.")
        return ui.Result.Cancel
    doc.Objects.UnselectAll()
    return WallLoop(doc, lib, s).draw()
