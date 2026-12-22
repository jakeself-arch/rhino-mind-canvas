"""The tool behind MCDrawFloor and MCDrawRoof: click inside a room and it gets one, click outside the walls to
pick corners. The outline under the mouse shows what a click makes; it stays on until Esc."""

import scriptcontext
import Rhino

from .. import ask, launch, library, meta, theme, units, wallnet
from . import chain, snapping, ui
from .drawwall import selected_curves

RI = ask
G = Rhino.Geometry
AREAS = ["Room", "Building"]
KEY = "mindcanvas.drawarea."


class Area(object):
    """The outline under the mouse."""

    def __init__(self, doc, lib, whole):
        self.doc, self.whole, self.s = doc, whole, units.inch_scale(doc)
        self.plans = wallnet.plans(doc, lib)
        self.region = self.xy = None
        self.shapes = {}

    def at(self, p):
        for plan in self.plans:
            r = plan.at((p.X / self.s, p.Y / self.s), self.whole)
            if r is not None:
                return r
        return None

    def outline(self, region):
        """(points of the closed outline in the model, base, top in inches)."""
        k = id(region)
        if k not in self.shapes:
            base, top = region.levels()
            pts = [G.Point3d(x * self.s, y * self.s, base * self.s) for x, y in region.boundary()]
            self.shapes[k] = (pts + [G.Point3d(pts[0])], base, top)
        return self.shapes[k]

    def on_mouse_move(self, sender, e):
        try:
            p = e.WindowPoint
            self.xy, self.region = (p.X, p.Y), self.at(e.Point)
        except Exception as ex:
            self.region = None
            print("Mind Canvas room preview: {}".format(ex))

    def on_draw(self, sender, e):
        from ..viewport import ghost, shapes
        try:
            if self.region is None or self.xy is None:
                return
            pts, base, top = self.outline(self.region)
            e.Display.DrawPolyline(pts, ghost._c(ghost._ink()), int(theme.num("canvas.preview.width")))
            from .. import rooms
            sf = abs(rooms.area([(p.X / self.s, p.Y / self.s) for p in pts[:-1]])) / 144.0
            ghost._tag(e.Display, e.Viewport, ["{:,.0f} sq ft".format(sf)], self.xy)
        except Exception as ex:
            print("Mind Canvas room preview: {}".format(ex))


def taken(doc, kind, pts, z, tol):
    """True when this outline already has a floor / roof on it."""
    a = G.BoundingBox(pts)
    for d in meta.all_drivers(doc, kind):
        b = d.Geometry.GetBoundingBox(True)
        if a.Min.DistanceTo(b.Min) < tol and a.Max.DistanceTo(b.Max) < tol:
            return True
    return False


def run(kind, label, params, curves_command, rooms=True):
    """params(base, top): the settings of one on walls from base to top (inches), or on picked corners (None)."""
    doc = ui.doc()
    if selected_curves(doc, closed=True):
        return curves_command()
    lib = library.get()
    name = ui.current_assembly(lib, kind, doc)
    if name is None:
        ui.say("There are no {} styles in the library.".format(label))
        return ui.Result.Cancel
    doc.Objects.UnselectAll()
    whole = not rooms or scriptcontext.sticky.get(KEY + kind) == 1
    area, loop = Area(doc, lib, whole), chain.Loop(doc, lib, label)
    while True:
        launch.drawing_with(name)
        gp = launch.stoppable(RI.Custom.GetPoint())
        gp.SetCommandPrompt("Click inside {}, or outside for the first corner".format("the walls" if whole else "a room"))
        gp.AcceptNothing(True)
        gp.AcceptUndo(True)
        i_style = ui.add_option_style(gp, lib, kind, name)
        i_area = ui.add_option_list(gp, "Area", AREAS, int(whole)) if rooms else -1
        i_corners = gp.AddOption("Corners", label="Pick corners")
        i_curves = gp.AddOption("SelectCurves", label="From curves")
        snap = snapping.Snapper(doc, lib, when=lambda: area.region is None)        # a first corner snaps, a click in a room doesn't
        gp.MouseMove += area.on_mouse_move
        snap.attach(gp, None)
        gp.DynamicDraw += area.on_draw
        res = gp.Get()
        first = None
        if res == RI.GetResult.Undo:
            loop.undo()
            continue
        if res == RI.GetResult.CustomMessage and str(gp.CustomMessage()) == launch.STYLE:
            name = ui.current_assembly(lib, kind, doc)
            continue
        if res == RI.GetResult.Option:
            i = gp.OptionIndex()
            if i == i_style:
                name = ui.style_option(gp, lib, kind)
            elif i == i_area:
                whole = area.whole = gp.Option().CurrentListOptionIndex == 1
                scriptcontext.sticky[KEY + kind] = int(whole)
            elif i == i_curves:
                return curves_command()
            if i != i_corners:
                continue
        elif res == RI.GetResult.Point:
            region = area.at(gp.Point())
            if region is not None:
                pts, base, top = area.outline(region)
                if taken(doc, kind, pts, base, area.s):
                    ui.say("There is already a {} here.".format(label))
                    continue
                loop.add(G.PolylineCurve(pts), name, params(base, top))
                continue
            first = snap.point(gp)
        else:
            return loop.result()
        band, closed, how = chain.points(doc, chain.Line(doc), label, first=first, need=3, ring=True)
        if len(band.points) >= 3 and how in (chain.DONE, chain.STOP):
            loop.add(band.curve(True), name, params(None, None))
        if how in (chain.STOP, "exit"):
            return loop.result()
