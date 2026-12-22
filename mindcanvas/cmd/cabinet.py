"""MCCabinet: draw a run of cabinets along a wall, or turn selected lines into runs.

Click along the wall (the line is the back of the cabinets), Enter ends the run. The cabinets
divide the run equally while you draw; windows, doors and corners are taken into account. They stand
on the room side of the nearest wall by themselves, Flip turns them over.

Options: Run (Kitchen, Base, Wall, Tall, Vanity, Island, Bookcase, Shelves, Bench: sizes and what the equal
cabinets are), Style, Above (what the wall cabinets are: Doors, Glass, or open shelves such as Floating,
Bracket, Hanging, Frame, Cubbies, PlateRack), Widest (no equal cabinet gets wider), Count (0 = as many as Widest asks for),
Dimensions (Off, Plan, Elevation, Both), Flip, Undo, Select (existing lines). The command stays on for
the next run; Enter or Esc ends it. Everything can be changed afterwards: the Properties fields, the
handles, MCCabinetPiece, MCCabinets, MCCabinetStyle."""

import Rhino
import scriptcontext

from .. import ask, docutil, engine, library, meta, units
from ..cabinets import catalog as cat
from ..cabinets import edit
from ..cabinets import layout
from ..kinds import cabinet as cabkind
from ..viewport import cabinets as view
from . import ui

RI = ask
G = Rhino.Geometry
FIRST_STYLE = "Cabinet - Shaker White"
STICKY = "mindcanvas.cabinet.settings"
RUN_OPTIONS = [r.capitalize() for r in cat.RUN_NAMES]
ABOVE = [t.key for t in cat.fills(cat.UPPER)]
ABOVE_OPTIONS = [cat.option(k) for k in ABOVE]
DIM_OPTIONS = ["Off", "Plan", "Elevation", "Both"]


def active_style(doc, lib):
    """The style the next run gets: the last one used, in a new model FIRST_STYLE."""
    chosen = scriptcontext.sticky.get(ui.LAST_ASSEMBLY + cabkind.KIND) or doc.Strings.GetValue(ui.DOC_SECTION, "current." + cabkind.KIND)
    if not chosen and FIRST_STYLE in lib.assemblies(cabkind.KIND):
        return FIRST_STYLE
    return ui.current_assembly(lib, cabkind.KIND, doc)


class Settings(object):
    """What the next run is made of; remembered for the session."""

    def __init__(self, doc, lib):
        st = scriptcontext.sticky.get(STICKY, {})
        self.doc = doc
        self.run = st.get("run") if st.get("run") in cat.RUNS else "kitchen"
        self.dims = st.get("dims") if st.get("dims") in cat.DIMS else "none"
        self.style = active_style(doc, lib)
        self.widest = None          # None = the run's own
        self.above = None           # None = the run's own
        self.count = 0
        self.flip = False

    def params(self):
        out = {"run": self.run}
        if self.widest and abs(self.widest - self.usual()) > 1e-4:
            out["max_width"] = round(self.widest, 4)
        if self.has_above() and self.above and self.above != self.usual_above():
            out["upper_fill"] = self.above
        if self.count:
            out["count"] = self.count
        if self.dims != "none":
            out["dims"] = self.dims
        return out

    def usual(self):
        return cat.RUNS[self.run].get("max_width", cat.SETTINGS["max_width"])

    def has_above(self):
        return cat.RUNS[self.run].get("uppers", cat.SETTINGS["uppers"])

    def usual_above(self):
        return cat.RUNS[self.run].get("upper_fill", cat.SETTINGS["upper_fill"])

    def save(self):
        scriptcontext.sticky[STICKY] = {"run": self.run, "dims": self.dims}

    def add_options(self, gp):
        """Add the options to a getter; returns read(option index) -> True when it was one of them."""
        opt_w = ui.length_option(self.widest or self.usual(), self.doc)
        opt_n = RI.Custom.OptionInteger(int(self.count), 0, 200)
        opt_f = RI.Custom.OptionToggle(self.flip, "No", "Yes")
        i_run = ui.add_option_list(gp, "Run", RUN_OPTIONS, cat.RUN_NAMES.index(self.run))
        i_style = ui.add_option_style(gp, library.get(), cabkind.KIND, self.style, names=edit.style_names(library.get()))
        i_above = -1
        if self.has_above():
            i_above = ui.add_option_list(gp, "Above", ABOVE_OPTIONS, ABOVE.index(self.above or self.usual_above()), label="Above the counter")
        i_w = ui.add_option_double(gp, "Widest", opt_w, label="Widest cabinet")
        i_n = ui._idx(gp.AddOptionInteger("Count", opt_n, label="Equal cabinets (0 = auto)"))
        i_dim = ui.add_option_list(gp, "Dimensions", DIM_OPTIONS, cat.DIMS.index(self.dims))
        i_flip = ui.add_option_toggle(gp, "Flip", opt_f, label="On the other side of the line")

        def read(oi):
            if oi == i_run:
                self.run = cat.RUN_NAMES[gp.Option().CurrentListOptionIndex]
                self.widest = self.above = None
            elif oi == i_above:
                self.above = ABOVE[gp.Option().CurrentListOptionIndex]
            elif oi == i_style:
                self.style = edit.style_names(library.get())[gp.Option().CurrentListOptionIndex]
                ui.set_current_assembly(cabkind.KIND, self.style, self.doc)
            elif oi == i_w:
                v = units.to_inches(self.doc, opt_w.CurrentValue)
                if cat.MIN_CABINET <= v <= 120:
                    self.widest = v
                else:
                    ui.say("A cabinet is between 6\" and 10' wide.")
            elif oi == i_n:
                self.count = opt_n.CurrentValue
            elif oi == i_dim:
                self.dims = cat.DIMS[gp.Option().CurrentListOptionIndex]
            elif oi == i_flip:
                self.flip = bool(opt_f.CurrentValue)
            else:
                return False
            self.save()
            return True
        return read


def draw(doc, lib, s, walls):
    """Pick the corners of one run with its cabinets showing. Returns (points, side), "select", or None."""
    points = []
    while True:
        ghost = view.RunGhost(doc, s.style, s.params(), walls)
        ghost.points, ghost.flip = points, s.flip
        gp = RI.Custom.GetPoint()
        n = len(points)
        gp.SetCommandPrompt("Start of the cabinets, along the wall (Enter to finish)" if n == 0 else
                            ("Next point" if n == 1 else "Next corner (Enter builds the run)"))
        gp.AcceptNothing(n != 1)
        read = s.add_options(gp)
        i_undo = gp.AddOption("Undo", label="Drop the last point") if n else -1
        i_sel = gp.AddOption("Select", label="From lines") if n == 0 else -1
        if n:
            gp.SetBasePoint(points[-1], True)
            gp.Constrain(G.Plane(points[0], G.Vector3d.ZAxis), False)
        gp.MouseMove += ghost.on_mouse_move
        gp.DynamicDraw += ghost.on_draw
        res = gp.Get()
        if res == RI.GetResult.Option:
            oi = gp.OptionIndex()
            if oi == i_undo:
                points.pop()
            elif oi == i_sel:
                return "select"
            else:
                read(oi)
            continue
        if res == RI.GetResult.Point:
            p = gp.Point()
            if points:
                p = G.Point3d(p.X, p.Y, points[0].Z)
                if p.DistanceTo(points[-1]) <= doc.ModelAbsoluteTolerance * 10:
                    continue
            points.append(p)
            continue
        if res == RI.GetResult.Nothing and n >= 2:
            return points, ghost.side(points)
        return None


def lines_of(objs):
    """The selected objects that can become runs."""
    return [o for o in objs if isinstance(o.Geometry, G.Curve) and not meta.is_driver(o)
            and not o.Attributes.GetUserString(meta.DRIVER)]


def convert(doc, lib, s, curves, walls):
    """Lines -> runs. Each one that cannot be a run is left as it was, with the reason."""
    n = 0
    for c in curves:
        crv = c.Geometry
        try:
            pts = cabkind.points(crv, 1.0, doc.ModelAbsoluteTolerance)
            z = crv.PointAtStart.Z
            ghost = view.RunGhost(doc, s.style, s.params(), walls)
            ghost.flip = s.flip
            side = ghost.side([G.Point3d(p[0], p[1], z) for p in pts])
            build(doc, lib, s, c, side)
            n += 1
        except Exception as ex:
            ui.say("Mind Canvas: {}".format(ex))
    return n


def build(doc, lib, s, obj, side):
    prm = dict(s.params(), side=side)
    edit.context(doc, lib, obj, prm, s.style)           # raises before the line becomes a driver
    r = engine.create(doc, obj, s.style, prm, lib)
    ctx = edit.context(doc, lib, doc.Objects.FindId(obj.Id))
    ui.report(r, layout.describe(ctx.run) + ":")
    return r


def select(doc):
    go = RI.Custom.GetObject()
    go.GeometryFilter = Rhino.DocObjects.ObjectType.Curve
    go.SetCommandPrompt("Select lines along the walls")
    go.EnablePreSelect(True, True)
    if go.GetMultiple(1, 0) != RI.GetResult.Object:
        return []
    out = lines_of([go.Object(i).Object() for i in range(go.ObjectCount)])
    doc.Objects.UnselectAll()
    return out


def run():
    doc = ui.doc()
    lib = library.get()
    if not engine.tolerance_ok(doc):
        ui.say("Mind Canvas: model tolerance is too coarse for cabinet detail. Run MCSetup first.")
    if not edit.style_names(lib):
        ui.say("No cabinet styles in library/assemblies.")
        return ui.Result.Cancel
    s = Settings(doc, lib)
    walls = view.Walls(doc, lib)
    chosen = lines_of(doc.Objects.GetSelectedObjects(False, False) or [])
    if chosen:
        doc.Objects.UnselectAll()
        n = convert(doc, lib, s, chosen, walls)
        doc.Views.Redraw()
        return ui.Result.Success if n else ui.Result.Failure
    made = 0
    while True:
        got = draw(doc, lib, s, walls)
        if got is None:
            break
        if got == "select":
            made += convert(doc, lib, s, select(doc), walls)
        else:
            pts, side = got
            crv = G.LineCurve(pts[0], pts[1]) if len(pts) == 2 else G.PolylineCurve(pts)
            oid = docutil.in_model(doc, doc.Objects.AddCurve(crv))
            try:
                build(doc, lib, s, doc.Objects.FindId(oid), side)
                made += 1
            except Exception as ex:
                doc.Objects.Delete(oid, True)
                ui.say("Mind Canvas: {}".format(ex))
        s.flip = False
        doc.Views.Redraw()
    if made:
        ui.set_current_assembly(cabkind.KIND, s.style, doc)
    return ui.Result.Success if made else ui.Result.Cancel
