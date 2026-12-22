"""MCAddDrawing: one more drawing on the sheets.

    Section     two points for the line, then the side it looks to
    Interior    the same in a room: one storey high, as deep as you say
    Detail      a rectangle over part of a drawing on a sheet
    Elevation, Plan, Roof, Schedule      the ones the set doesn't have
    FromCut     a cut made with MCSectionCut or MCView
"""

import Rhino
import scriptcontext

from .. import ask, units
from ..sheets import levels as lv
from ..sheets import refresh, setup, store, watch
from ..sheets.model import Drawing
from . import sheetui, ui

RI = ask
G = Rhino.Geometry
WHAT = ["Section", "Interior", "Detail", "Elevation", "Plan", "Roof", "Schedule", "FromCut"]
LABELS = ["Section", "Interior elevation", "Detail", "Exterior elevation", "Plan", "Roof plan", "Schedule", "From a section cut"]
STICKY = "mindcanvas.adddrawing"


def run():
    doc = ui.doc()
    go = RI.Custom.GetOption()
    last = scriptcontext.sticky.get(STICKY, "Section")
    go.SetCommandPrompt("Drawing to add <{}>".format(last))
    go.AcceptNothing(True)
    ui.add_option_list(go, "What", WHAT, WHAT.index(last) if last in WHAT else 0, labels=LABELS, look="rows")
    go.EnterText("Add this one")
    r = go.Get()
    if r == RI.GetResult.Option:
        what = WHAT[go.Option().CurrentListOptionIndex]
    elif r == RI.GetResult.Nothing:
        what = last
    else:
        return ui.Result.Cancel
    scriptcontext.sticky[STICKY] = what
    facts = refresh.Facts(doc, say=ui.say)
    book = store.read(doc)
    d = {"Section": _line, "Interior": _line, "Detail": _detail}.get(what, _missing)(doc, what, book, facts)
    if d is None:
        return ui.Result.Cancel
    title = sheetui.ask_text("Title", d.title)
    if title is None:
        return ui.Result.Cancel
    d.title = title
    made = setup.add(doc, d, facts=facts)
    watch.enable()
    book = store.read(doc)
    if made.report.failed:
        sheetui.tell(made.report)
        return ui.Result.Failure
    ui.say("{} is {}, at {}.".format(d.title, sheetui.place_text(book, d.id), refresh.scale_text(d)))
    for m in made.notes:
        ui.say("  " + m)
    return ui.Result.Success


def _next(book, base, kinds):
    n = sum(1 for d in book.drawings if d.kind in kinds)
    from ..sheets.marks import letter
    return "{} {}".format(base, letter(n))


def _line(doc, what, book, facts):
    interior = what == "Interior"
    gp = RI.Custom.GetPoint()
    gp.SetCommandPrompt("Start of the line" if not interior else "Start of the line, in the room in front of the wall")
    if gp.Get() != RI.GetResult.Point:
        return None
    a = gp.Point()
    gp = RI.Custom.GetPoint()
    gp.SetCommandPrompt("End of the line")
    gp.SetBasePoint(a, True)
    gp.DrawLineFromPoint(a, True)
    if gp.Get() != RI.GetResult.Point:
        return None
    b = gp.Point()
    if ((b.X - a.X) ** 2 + (b.Y - a.Y) ** 2) ** 0.5 < 6.0 * facts.inch:
        ui.say("The line is too short." if a.DistanceTo(b) < 6.0 * facts.inch else
               "The line has no length in plan. Draw it in a plan or top view.")
        return None
    depth = RI.Custom.OptionDouble(float(scriptcontext.sticky.get(STICKY + ".depth", 12.0)), 0.0, 1000.0)
    gp = RI.Custom.GetPoint()
    gp.SetCommandPrompt("Click the side it looks to")
    if interior:
        ui.add_option_double(gp, "DepthFeet", depth, label="How deep it looks")
    while True:
        r = gp.Get()
        if r == RI.GetResult.Option:
            continue
        if r != RI.GetResult.Point:
            return None
        break
    s = gp.Point()
    if (b.X - a.X) * (s.Y - a.Y) - (b.Y - a.Y) * (s.X - a.X) < 0:
        a, b = b, a                                    # it looks to the left of the line
    L = lv.level_of(facts.levels, a.Z, 24.0 * facts.inch)
    z = a.Z if interior else (L.z if L else a.Z)
    ends = ((a.X, a.Y, z), (b.X, b.Y, z))
    if interior:
        scriptcontext.sticky[STICKY + ".depth"] = depth.CurrentValue
        d = Drawing(kind="interior", title=_next(book, "Interior elevation", ("interior",)), depth=depth.CurrentValue * 12.0 * facts.inch,
                    source={"type": "line", "v": lv.room_height(facts.levels, z, facts.box, facts.inch)})
    else:
        d = Drawing(kind="section", title=_next(book, "Section", ("section",)), source={"type": "line"})
    d.ends = ends
    return d


def _detail(doc, what, book, facts):
    ui.say("Drag a rectangle over part of a drawing on a sheet.")
    e, r = sheetui.region_on_drawing(doc, book)
    if e is None:
        if r:
            ui.say(r)
        return None
    d = lv.region(e.d, r, "Detail at {}".format(e.d.title.lower()))
    return d


def _missing(doc, what, book, facts):
    if facts.box is None:
        ui.say("There is nothing to draw yet.")
        return None
    if what == "Roof":
        return lv.roof_plan(facts.box)
    if what == "Elevation":
        names = [lv.SIDES[k][0] for k in lv.SIDE_ORDER]
        pick = ui.pick_from_list("Mind Canvas - Elevation", "Which side of the house (north is +Y)", names)
        return lv.side(lv.SIDE_ORDER[names.index(pick)], facts.levels[0].z) if pick else None
    if what == "Plan":
        names = [L.name for L in facts.levels]
        pick = ui.pick_from_list("Mind Canvas - Plan", "Which level", names) if len(names) > 1 else names[0]
        if not pick:
            return None
        h = sheetui.ask_text("Cut height above the floor", units.format_inches(store.settings(doc)["plan_cut"]))
        return lv.plan(facts.levels[names.index(pick)], facts.inch, units.parse_length(h)) if h else None
    if what == "Schedule":
        have = set(d.source.get("table") for d in book.drawings)
        ks = [k for k in facts.kinds.values() if k.key not in have and facts.items.get(k.key)]
        if "index" not in have:
            names = ["Sheet index"] + [k.title for k in ks]
        else:
            names = [k.title for k in ks]
        pick = ui.pick_from_list("Mind Canvas - Schedule", "Which schedule to add", names)
        if not pick:
            return None
        key = "index" if pick == "Sheet index" else next(k.key for k in ks if k.title == pick)
        return setup._table(key, pick)
    names = []
    for o in doc.Objects.FindByObjectType(Rhino.DocObjects.ObjectType.ClipPlane) or []:
        n = o.Attributes.GetUserString("mc.section")
        if n and n not in names and abs(o.ClippingPlaneGeometry.Plane.Normal.Z) < 0.01:
            names.append(n)
    pick = ui.pick_from_list("Mind Canvas - Section", "Which cut to draw", sorted(names))
    return Drawing(kind="section", title=pick.replace(" - ", " "), source={"type": "clip", "name": pick}) if pick else None
