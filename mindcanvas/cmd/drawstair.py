"""MCStair with nothing selected: draw stairs one after the other, each one shown with all its treads before you click.

The first point is the bottom. The line you draw is one side of the stair (Side), corners become landings, Arc makes a
curved flight. Its line has to be about as long as the stair: the tag counts risers and treads, and says so when nothing
fits. From a curve (FitCurve) takes one that is already there (cmd/stair.py). `Placing` is the same preview on such a curve."""

import scriptcontext
import Rhino

from .. import ask, library, units
from ..kinds import stair as stairkind
from . import chain, ui

RI = ask
G = Rhino.Geometry
SIDES = ["Left", "Right"]
STICKY = "mindcanvas.stair.settings"


def draw(e, doc, lib, curve, name, params, xy):
    """The stair on a curve and its tag. False when nothing fits (the tag says why)."""
    from ..viewport import ghost, stairs
    lines, got = stairs.look(doc, lib, curve, name, params)
    if lines is None:
        text = [got]
    else:
        ink = ghost._c(ghost._ink())
        for p in lines:
            e.Display.DrawPolyline(p, ink, 1)
        text = [stairkind.steps(got)] + got.warnings[:1]
    if xy is not None:
        ghost._tag(e.Display, e.Viewport, text, xy)
    return lines is not None


class Band(chain.Line):
    """The stair being drawn, up to the mouse."""

    def __init__(self, doc, lib, name, params):
        chain.Line.__init__(self, doc)
        self.lib, self.name, self.params = lib, name, params

    def on_draw(self, sender, e):
        from ..viewport import ghost, shapes
        if not self.points:
            return
        try:
            p = G.Point3d(e.CurrentPoint.X, e.CurrentPoint.Y, self.points[0].Z)
            mids = dict(self.mids)
            if self.through is not None:
                mids[len(self.points) - 1] = self.through
            pts = list(self.points)
            if p.DistanceTo(pts[-1]) > self.doc.ModelAbsoluteTolerance * 10:
                pts.append(p)
            if len(pts) < 2:
                return
            line = ghost.path(pts, mids)
            e.Display.DrawPolyline(shapes.pts(line), ghost._c(ghost._ink()), 2)
            draw(e, self.doc, self.lib, line, self.name, self.params, self.xy)
        except Exception as ex:
            print("Mind Canvas preview: {}".format(ex))


class Settings(object):
    """What the next stairs are like; the same names as in MCStair's options, kept for the next time."""

    def __init__(self, doc, lib):
        self.doc, self.lib, self.fit = doc, lib, False
        st = dict(scriptcontext.sticky.get(STICKY) or {})
        self.name = ui.current_assembly(lib, stairkind.KIND, doc)
        if self.name is None:
            return
        size = lambda key: ui.length_option(float(st.get(key, stairkind.DEFAULTS.get(key, 0.0))), doc)
        self.height, self.width, self.elevation = size("height"), size("width"), size("base_offset")
        self.floors = RI.Custom.OptionInteger(int(st.get("floors", 1)), 1, 100)
        self.landings = RI.Custom.OptionInteger(int(st.get("landing_count", 0)), 0, 50)
        self.riser = RI.Custom.OptionDouble(float(st.get("max_riser") or self._riser()), 4.0, 12.0)
        self.laps = float(st.get("laps", 1.0))
        self.side = SIDES.index(st["side"]) if st.get("side") in SIDES else 0

    def _riser(self):
        return float(self.lib.assembly(self.name).get("max_riser", stairkind.SETTINGS["max_riser"]))

    def style_changed(self):
        from .. import launch
        name = ui.current_assembly(self.lib, stairkind.KIND, self.doc)
        changed, self.name = name != self.name, name
        if changed:
            self.riser.CurrentValue = self._riser()
        launch.drawing_with(self.name)
        return changed

    def options(self, gp):
        self.i_style = ui.add_option_style(gp, self.lib, stairkind.KIND, self.name)
        ui.add_option_double(gp, "FloorHeight", self.height)
        ui.add_option_double(gp, "Width", self.width)
        self.i_side = ui.add_option_list(gp, "Side", SIDES, self.side, label="The line is its")
        ui._idx(gp.AddOptionInteger("Floors", self.floors))
        ui._idx(gp.AddOptionInteger("LandingsPerFloor", self.landings))
        ui.add_option_double(gp, "Elevation", self.elevation)
        ui.add_option_double(gp, "MaxRiserInches", self.riser, label="Highest riser")
        self.i_fit = gp.AddOption("FitCurve", label="From a curve")

    def picked(self, gp):
        i = gp.OptionIndex()
        if i == self.i_fit:
            self.fit = True
            return chain.OTHER
        if i == self.i_style:
            ui.style_option(gp, self.lib, stairkind.KIND)
            self.style_changed()
        elif i == self.i_side:
            self.side = gp.Option().CurrentListOptionIndex
        for opt, least, back in ((self.height, 12.0, "height"), (self.width, 12.0, "width")):
            if units.to_inches(self.doc, opt.CurrentValue) < least:
                ui.say("A stair needs a {} of at least 1'.".format(back))
                opt.CurrentValue = units.to_model(self.doc, stairkind.DEFAULTS[back])
        return True

    def params(self):
        inches = lambda opt: round(units.to_inches(self.doc, opt.CurrentValue), 4)
        out = {"height": inches(self.height), "width": inches(self.width), "base_offset": inches(self.elevation),
               "side": SIDES[self.side].lower()}
        if self.floors.CurrentValue > 1:
            out["floors"] = self.floors.CurrentValue
        if self.landings.CurrentValue > 0:
            out["landing_count"] = self.landings.CurrentValue
        if abs(self.riser.CurrentValue - self._riser()) > 1e-6:
            out["max_riser"] = round(self.riser.CurrentValue, 4)
        return out

    def band(self):
        return Band(self.doc, self.lib, self.name, self.params())

    def remember(self):
        scriptcontext.sticky[STICKY] = dict(self.params(), side=SIDES[self.side], max_riser=self.riser.CurrentValue, laps=self.laps,
                                            floors=self.floors.CurrentValue, landing_count=self.landings.CurrentValue)


# -- on a curve that is there -------------------------------------------------------------------------------------------
class Placing(object):
    """Where a stair goes on a curve, from where the mouse is: up from the nearer end, on the side the mouse is. Around a
    closed curve the first click is the start, the second one the way up."""

    def __init__(self, doc, lib, curve, name, params):
        self.doc, self.lib, self.curve, self.name, self.base = doc, lib, curve, name, dict(params)
        self.start = self.inside = self.xy = None

    def _side(self, p, flip):
        """The curve's side of the stair when the stair is where p is."""
        ok, t = self.curve.ClosestPoint(p)
        q, tan = self.curve.PointAt(t), self.curve.TangentAt(t)
        left = (tan.X * (p.Y - q.Y) - tan.Y * (p.X - q.X) > 0) != bool(flip)
        return "right" if left else "left"

    def _along(self, p):
        ok, t = self.curve.ClosestPoint(p)
        return round(units.to_inches(self.doc, self.curve.GetLength(G.Interval(self.curve.Domain.T0, t))), 4)

    def params(self, p):
        """The stair's settings with the mouse at p."""
        out = dict(self.base)
        if not self.curve.IsClosed:
            flip = p.DistanceTo(self.curve.PointAtEnd) < p.DistanceTo(self.curve.PointAtStart)
            return dict(out, flip=flip, side=self._side(p, flip))
        if self.start is None:
            return dict(out, start=self._along(p), side=self._side(p, False))
        L = units.to_inches(self.doc, self.curve.GetLength())
        flip = (self._along(p) - self.start) % L > 0.5 * L
        return dict(out, start=self.start, flip=flip, side=self.inside if not flip else {"left": "right", "right": "left"}[self.inside])

    def on_mouse_move(self, sender, e):
        p = e.WindowPoint
        self.xy = (p.X, p.Y)

    def on_draw(self, sender, e):
        try:
            draw(e, self.doc, self.lib, self.curve, self.name, self.params(e.CurrentPoint), self.xy)
        except Exception as ex:
            print("Mind Canvas preview: {}".format(ex))

    def pick(self):
        """(settings, True when landings are to be clicked too), or None after Esc. Enter: as the curve is drawn."""
        landings = RI.Custom.OptionToggle(False, "No", "Yes")
        while True:
            gp = RI.Custom.GetPoint()
            gp.SetCommandPrompt("Click a little further along, the way it goes UP" if self.start is not None else
                                "Click where it STARTS, on the side the stair goes (Enter = as drawn)" if self.curve.IsClosed else
                                "Click near its BOTTOM, on the side the stair goes (Enter = as drawn)")
            gp.AcceptNothing(True)
            ui.add_option_toggle(gp, "ClickLandings", landings, label="Click landings after this")
            gp.MouseMove += self.on_mouse_move
            gp.DynamicDraw += self.on_draw
            res = gp.Get()
            if res == RI.GetResult.Option:
                continue
            if res == RI.GetResult.Point:
                got = self.params(gp.Point())
                if self.curve.IsClosed and self.start is None:
                    self.start, self.inside = got["start"], got["side"]
                    continue
                return got, bool(landings.CurrentValue)
            if res == RI.GetResult.Nothing:
                return dict(self.base) if self.start is None else dict(self.base, start=self.start, side=self.inside), bool(landings.CurrentValue)
            return None


def run(fit):
    """fit(): builds on curves that are there."""
    doc, lib = ui.doc(), library.get()
    st = Settings(doc, lib)
    if st.name is None:
        ui.say("There are no stair styles in the library.")
        return ui.Result.Cancel
    doc.Objects.UnselectAll()
    loop = chain.Loop(doc, lib, "stair")
    r = loop.run("stair", st)
    return fit() if st.fit else r
