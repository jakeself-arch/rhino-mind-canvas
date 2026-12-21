"""The house starter (MCHouse, MCView) without Rhino: python tests/offline/test_house.py
What a file gets, running it twice, a file that already holds the user's things, changed heights, undo, the views' cut
planes, the two commands, and a .3dm written and read back with rhino3dm (python -m pip install rhino3dm; without
it only the first part runs)."""
import json
import os
import re
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path[:0] = [os.path.join(HERE, "fake"), ROOT]

try:                                                         # before mindcanvas: its modules keep Rhino's classes
    import rhino3dm as r3
    import house_doc as hd
    hd.install()
except ImportError:
    r3 = None

from mindcanvas import library                               # noqa: E402
from mindcanvas.house import ledger, spec                    # noqa: E402

lib, cfg = library.Library(), spec.config()
ran, failed = [], []


def test(fn):
    try:
        fn()
    except Exception:
        import traceback
        print("FAIL {}\n{}".format(fn.__name__, traceback.format_exc()))
        failed.append(fn.__name__)
    ran.append(fn.__name__)


def near(a, b, tol=1e-3):
    return abs(a - b) <= tol


def refused(fn, *words):
    try:
        fn()
    except spec.SpecError as ex:
        assert all(w in str(ex) for w in words), str(ex)
        return
    raise AssertionError("should have been refused")


# == the list, no document ================================================================================================
def heights_add_up():
    s = spec.make(cfg, lib)
    z = dict((l["name"], l["z"]) for l in s.levels)
    assert [l["name"] for l in s.levels] == ["Grade", "Level 1", "Level 2", "Roof plate"]
    assert z["Level 1"] == 0 and near(z["Level 2"], 121.125 + 18 + 23.0 / 32) and near(z["Roof plate"], z["Level 2"] + 121.125)
    one = spec.make(cfg, lib, {"stories": 1, "ceiling": "12'", "grade": -18})
    assert [(l["name"], l["z"]) for l in one.levels] == [("Grade", -18.0), ("Level 1", 0.0), ("Roof plate", 145.125)]
    three = spec.make(cfg, lib, {"stories": 3, "ceilings": {"2": 96}, "floor": "Floor - 2x10 Wood Joists, Plywood"})
    assert near(three.levels[2]["z"], 121 + 9.25 + 1.5) and near(three.levels[3]["z"] - three.levels[2]["z"], 97 + 10.75), "its board is 1/2 in"


def everything_named_is_in_the_library():
    s = spec.make(cfg, lib)
    assert not s.missing and set(s.styles) == {"wall", "floor", "roof", "stair"}
    for d in s.dimensions[:-1]:
        assert d["scale"] == spec.scale_of(lib)(d["name"]) and d["name"] in lib.data["styles"]
    assert s.dimensions[-1]["scale"] == 1.0 and s.current_dimension in [d["name"] for d in s.dimensions]
    for n in ('Floor - Slab on Grade, 4"', "Int - 2x6 Wood Partition"):
        for l in lib.assembly(n)["layers"]:
            assert l["material"] in lib.data["materials"], l
    assert 'Floor - Slab on Grade, 4"' not in spec.framed_floors(lib)
    source = "".join(open(os.path.join(ROOT, "mindcanvas", "drawing", f), encoding="utf-8").read() for f in ("sectioncut.py", "pipeline.py"))
    assert 'NAME_KEY = "mc.section"' in source and 'CLIP_KEY = "mc.clip"' in source


def bad_values_are_refused_with_a_sentence():
    refused(lambda: spec.make(cfg, lib, {"stories": 4}), "1 to 3")
    refused(lambda: spec.make(cfg, lib, {"ceilings": {"1": 2}}), "6' to 40'")
    refused(lambda: spec.make(cfg, lib, {"ceiling": "tall"}), "not a length")
    refused(lambda: spec.make(cfg, lib, {"floor": 'Floor - Slab on Grade, 4"'}), "no framing")
    refused(lambda: spec.make(spec.merge(cfg, {"dimensions": {"scales": ["1/3\""]}}), lib), "drawing scale")
    refused(lambda: spec.make(spec.merge(cfg, {"layers": {"A::B": {"color": [0, 0, 0], "print": 0.1}}}), lib), "no parent")


def heights_are_read_the_way_people_type_them():
    for text, v in (("9", 108), ("9.5", 114), ("9'-1 1/8\"", 109.125), ("9'1.125\"", 109.125), ("109.125\"", 109.125), ("-8\"", -8), ("-0'-8\"", -8)):
        assert near(spec.typed(text), v), (text, spec.typed(text))
    refused(lambda: spec.typed("nine"))
    for v in (109.125, -8.0, 0.0, 121.71875, 6.5):
        assert near(spec.typed(spec.show(v)), v), spec.show(v)


def your_own_values_lie_over_the_shipped_ones():
    d = tempfile.mkdtemp()
    with open(os.path.join(d, spec.FILE), "w") as f:
        json.dump(cfg, f)
    spec.keep({"levels": {"stories": 1}}, d)
    spec.keep({"levels": {"ceilings": {"1": "11'"}}}, d)
    mine = spec.config(d)
    assert mine["levels"]["stories"] == 1 and mine["levels"]["ceilings"] == {"1": "11'"} and mine["levels"]["grade"] == cfg["levels"]["grade"]
    assert spec.make(mine, lib).levels[-1]["z"] == 133.125
    spec.keep({"levels": {"ceiling": "12'"}}, d)
    assert spec.make(spec.config(d), lib).levels[-1]["z"] == 145.125, "one height for all is over the single ones"
    mine_dir, had = os.path.join(d, "own", "library"), getattr(library, "USER_DIR", None)       # as MCGetUpdates keeps it
    library.USER_DIR = mine_dir
    try:
        assert spec.keep({"levels": {"stories": 3}}) == os.path.join(mine_dir, spec.USER_FILE)
        assert spec.config()["levels"]["stories"] == 3 and not os.path.exists(os.path.join(library.LIBRARY_DIR, spec.USER_FILE))
    finally:
        if had is None:
            del library.USER_DIR
        else:
            library.USER_DIR = had


def the_ledger_tells_whose_a_thing_is():
    L = ledger.Ledger()
    assert L.step("a", 1, None) == "add" and L.step("a", 1, {"x": 1}) == "yours"
    L.note("a", 1, {"x": 1.0})
    L = ledger.Ledger(L.text())
    assert L.step("a", 1, {"x": 1.0004}) == "keep" and L.step("a", 2, {"x": 1.0}) == "update"
    assert L.step("a", 2, {"x": 1.1}) == "yours" and L.step("a", 2, None) == "gone" and L.step("a", 2, None, True) == "add"
    assert ledger.Ledger("not json").new and ledger.Ledger("[1]").new


def upper_floor_lands_on_its_level():
    """The level of the second story is where the floor built on the walls below has its top."""
    import System
    import Rhino
    from mindcanvas.kinds import floor as floorkind
    G = Rhino.Geometry
    doc = types.SimpleNamespace(ModelAbsoluteTolerance=0.001 / 12, ModelUnitSystem="ft", RuntimeSerialNumber=1, Objects=types.SimpleNamespace(
        FindByUserString=lambda *a: []))
    s = spec.make(cfg, lib)
    pts = [(0, 0), (0, 20), (30, 20), (30, 0), (0, 0)]
    for z, prm, name, bottom in ((s.levels[1]["z"], {"base_offset": s.levels[1]["wall"]}, cfg["current_styles"]["floor"], None),
                                 (s.levels[2]["z"], {"reference": "top"}, cfg["current_styles"]["floor"], None),
                                 (s.levels[1]["z"], {}, 'Floor - Slab on Grade, 4"', -4 - 1.0 / 32)):
        obj = types.SimpleNamespace(Id=System.Guid(), Geometry=G.PolylineCurve([G.Point3d(x, y, z / 12) for x, y in pts]))
        ctx = floorkind.make_context(doc, lib, obj, name, prm)
        assert not ctx.warnings, ctx.warnings
        if bottom is not None:
            assert near(ctx.base_z * 12, bottom) and near(ctx.bands[0].d_ext * 12, 0)
        else:
            assert near(ctx.bands[0].d_ext * 12, s.levels[2]["z"]), "the floor's top is not on Level 2"
            assert near(floorkind.framing_band(ctx).d_int * 12, s.levels[1]["wall"]), "its joists don't bear on the plates"


def the_ceiling_is_as_high_as_asked():
    """Finish floor to the bottom of the board under the trusses, in the floor the plugin builds, for every truss."""
    import System
    import Rhino
    from mindcanvas.kinds import floor as floorkind
    G = Rhino.Geometry
    doc = types.SimpleNamespace(ModelAbsoluteTolerance=0.001 / 12, ModelUnitSystem="ft", RuntimeSerialNumber=1, Objects=types.SimpleNamespace(
        FindByUserString=lambda *a: []))
    if not hasattr(G.Plane, "WorldXY"):
        G.Plane.WorldXY = G.Plane()
    assert [d for d, _ in spec.trusses(lib)] == [18, 20, 22, 24]
    for ceiling in (120, 144):
        for depth, name in spec.trusses(lib):
            s = spec.make(cfg, lib, {"ceiling": ceiling, "floor": name})
            one, two = s.levels[1:3]
            assert s.styles["floor"] == name and near(two["z"] - one["z"], ceiling + 0.5 + 0.625 + depth + 23.0 / 32)
            obj = types.SimpleNamespace(Id=System.Guid(), Geometry=G.PolylineCurve([G.Point3d(x, y, 0) for x, y in ((0, 0), (0, 20), (30, 20), (30, 0), (0, 0))]))
            ctx = floorkind.make_context(doc, lib, obj, name, {"base_offset": one["wall"]})
            assert not ctx.warnings and near(ctx.base_z * 12 - 0.5, ceiling), (ctx.warnings, ctx.base_z * 12)
            from mindcanvas.floors import build
            lay = build.layout(ctx, floorkind.framing_band(ctx))
            assert lay.joist_name == '{:g}" Open Web Truss'.format(depth) and lay.rim_name == '1-1/8" x {:g}" Rim Board'.format(depth), lay.rim_name
            assert not ctx.warnings and near(lay.spacing * 12, 24) and not lay.rows()


def a_truss_is_a_few_clean_solids():
    from mindcanvas.floors import truss

    def crosses(a, b, c, d):
        side = lambda p, q, r: (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0

    for depth in (18, 20, 22, 24):
        p = lib.profile('{}" Open Web Truss'.format(depth))
        for length in (2, 14, 25, 61.3, 144, 237.75, 288, 420):
            parts = truss.members(length, p)
            assert len(parts) <= 5
            for what, poly in parts:
                xs, zs = [q[0] for q in poly], [q[1] for q in poly]
                assert min(xs) >= -1e-9 and max(xs) <= length + 1e-9 and min(zs) >= 0 and max(zs) <= depth, (what, length)
                n = len(poly)
                edges = [(poly[i], poly[(i + 1) % n]) for i in range(n)]
                assert all(abs(a[0] - b[0]) + abs(a[1] - b[1]) > 0.05 for a, b in edges), (what, length)
                assert not any(crosses(*(edges[i] + edges[j])) for i in range(n) for j in range(i + 1, n)), (what, length)
            if length > 60:
                poly = dict(parts)["webs"]
                assert min(q[1] for q in poly) == 1.5 and max(q[1] for q in poly) == depth - 1.5, "the webs reach both chords"
                feet = sorted(q[0] for q in poly if q[1] == 1.5)
                assert max(b - a for a, b in zip(feet, feet[1:])) <= 30, "panels no longer than 30 in"


for t in (the_ceiling_is_as_high_as_asked, a_truss_is_a_few_clean_solids, heights_add_up, everything_named_is_in_the_library, bad_values_are_refused_with_a_sentence, heights_are_read_the_way_people_type_them,
          your_own_values_lie_over_the_shipped_ones, the_ledger_tells_whose_a_thing_is, upper_floor_lands_on_its_level):
    test(t)

if r3 is None:
    print("{} of {} passed. The document tests were skipped: they need rhino3dm.".format(len(ran) - len(failed), len(ran)))
    sys.exit(1 if failed else 0)

# == in a document ===========================================================================================================
from mindcanvas import engine, house                         # noqa: E402
from mindcanvas.house import apply, sheets, views            # noqa: E402

sheets.tools = lambda: None         # the sheets have their own test: test_house_sheets.py

FT = 12.0


def fresh(unit="Millimeters"):
    doc = hd.install(unit)
    return doc


def run(doc, choices=None, **kw):
    rep = apply.run(doc, lib, cfg, choices, **kw)
    assert not rep.problems, rep.problems
    return rep


def layer(doc, path):
    return doc.Layers[doc.Layers.FindByFullPath(path, -1)]


def an_empty_file_gets_everything():
    doc = fresh()
    ports = doc.state()["viewports"]
    rep = run(doc)
    assert rep.fresh and doc.ModelUnitSystem == "Feet" and doc.PageUnitSystem == "Inches" and doc.ModelDistanceDisplayMode == "FeetInches"
    assert doc.ModelSpaceAnnotationScalingEnabled and doc.LayoutSpaceAnnotationScalingEnabled
    assert len(rep["add"]) == 2 + 14 + 4 + 5 + 10 and not rep["yours"]
    assert [round(c.Plane.OriginZ * 12, 3) for c in doc.NamedConstructionPlanes] == [-8, 0, 139.844, 260.969]
    assert views.names(doc) == ["Plan - Level 1", "Plan - Level 2", "Plan - Roof", "Elevation - East", "Elevation - North", "Elevation - South",
                                "Elevation - West", "Section - A", "Section - B", "3D"]
    assert near(layer(doc, "Site::Property line").PlotWeight, 0.5) and tuple(layer(doc, "Site::Planting").PlotColor)[:3] == (0, 0, 0)
    assert layer(doc, "Reference").PlotWeight == -1 and layer(doc, "Cut planes").PlotWeight == -1
    assert doc.Linetypes[layer(doc, "Site::Property line").LinetypeIndex].Name == "Property line"
    d = doc.DimStyles[doc.DimStyles.CurrentIndex]
    assert d.Name == "1/4\" = 1'-0\"" and near(d.TextHeight * 12 * d.DimensionScale, 4.5), "3/32 in on paper is 4 1/2 in at quarter scale"
    assert doc.state()["viewports"] == ports, "the viewports should show what they showed"
    assert not doc.Objects.d, "a new house file has no objects in it"
    from mindcanvas.cmd import ui
    assert ui.current_assembly(lib, "wall", doc) == cfg["current_styles"]["wall"]
    assert house.wall_height(doc) == 121.125 and engine.UNASSIGNED


def twice_changes_nothing():
    doc = fresh()
    run(doc)
    before = doc.state()
    for _ in range(2):
        rep = run(doc)
        assert not (rep["add"] or rep["update"] or rep["yours"] or rep["gone"] or rep.removed) and not rep.fresh
        assert doc.state() == before


def a_file_you_work_in_keeps_your_things():
    doc = fresh("Inches")
    doc.Objects.add(None)
    mine = hd.Real(r3.Layer())
    mine.Name, mine.Color, mine.PlotWeight = "Furniture", (200, 10, 10, 255), 0.7
    doc.Layers.Add(mine)
    vp = doc.Views.views[1].ActiveViewport
    doc.NamedViews.Add("3D", vp.Id)
    my_view = views.read(doc, "3D")
    doc.NamedConstructionPlanes.Add("Level 1", hd.Plane(hd.G.Point3d(5, 5, 36)))
    doc.Strings.SetString("mindcanvas", "current.wall", "Int - 2x4 Wood Partition")
    current = doc.DimStyles.CurrentIndex
    rep = run(doc)
    assert sorted(rep["yours"]) == ["cplane:Level 1", "layer:Furniture", "view:3D"] and not rep.fresh
    assert doc.ModelUnitSystem == "Inches" and doc.ModelDistanceDisplayMode == "Decimal" and not doc.ModelSpaceAnnotationScalingEnabled
    assert apply.scaling_off(doc) and doc.DimStyles.CurrentIndex == current
    assert tuple(layer(doc, "Furniture").Color)[:3] == (200, 10, 10) and views.read(doc, "3D") == my_view
    assert len([l for l in doc.Layers if l.Name == "Furniture"]) == 1
    assert doc.NamedConstructionPlanes[doc.NamedConstructionPlanes.Find("Level 1")].Plane.OriginZ == 36
    assert near(doc.NamedConstructionPlanes[doc.NamedConstructionPlanes.Find("Level 2")].Plane.OriginZ, 139.844)
    assert doc.Strings.GetValue("mindcanvas", "current.wall") == "Int - 2x4 Wood Partition"
    before = doc.state()
    run(doc)
    assert doc.state() == before


def what_you_change_or_delete_stays_that_way():
    doc = fresh()
    run(doc)
    layer(doc, "Site").Color = (1, 2, 3, 255)
    doc.NamedViews.Delete("Section - B")
    doc.NamedConstructionPlanes.Delete("Grade")
    rep = run(doc)
    assert rep["yours"] == ["layer:Site"] and rep["gone"] == ["cplane:Grade", "view:Section - B"] and not rep["add"]
    assert "Section - B" not in views.names(doc)
    rep = run(doc, restore=True)
    assert rep["add"] == ["cplane:Grade", "view:Section - B"] and rep["yours"] == ["layer:Site"] and not rep["gone"]


def changed_heights_move_the_levels_and_the_plans():
    doc = fresh()
    run(doc)
    top = doc.Views.views[0]
    views.show(doc, "Plan - Level 2", top)
    views.show(doc, "Plan - Level 1", top)
    z = views.cut_of(doc, "Plan - Level 2").ClippingPlaneGeometry.Plane.OriginZ * 12
    rep = run(doc, {"ceilings": {"1": 132}})
    assert "cplane:Level 2" in rep["update"] and "view:Plan - Level 2" in rep["update"] and "cplane:Level 1" not in rep["update"]
    assert near(views.cut_of(doc, "Plan - Level 2").ClippingPlaneGeometry.Plane.OriginZ * 12, z + 12, 0.01)
    assert near(house.levels(doc)[2]["z"], 151.844)
    rep = run(doc)
    assert not rep["update"], "the file remembers its heights"
    rep = run(doc, {"stories": 1})
    assert rep.removed == ["cplane:Level 2", "view:Plan - Level 2"] and views.cut_of(doc, "Plan - Level 2") is None
    assert views.cut_of(doc, "Plan - Level 1") is not None and "Plan - Level 2" not in views.names(doc)
    rep = run(doc, {"stories": 2})
    assert "cplane:Level 2" in rep["add"] and "view:Plan - Level 2" in rep["add"]


def the_truss_you_pick_is_the_next_floor():
    from mindcanvas.cmd import ui
    doc = fresh()
    run(doc)
    assert ui.current_assembly(lib, "floor", doc) == 'Floor - 18" Open Web Truss, OSB'
    run(doc, {"floor": 'Floor - 24" Open Web Truss, OSB'})
    assert ui.current_assembly(lib, "floor", doc) == 'Floor - 24" Open Web Truss, OSB' and near(house.levels(doc)[2]["z"], 145.844)
    ui.set_current_assembly("floor", 'Floor - Slab on Grade, 4"', doc)                          # picked by hand, for the ground floor
    run(doc, {"floor": 'Floor - 20" Open Web Truss, OSB'})
    assert ui.current_assembly(lib, "floor", doc) == 'Floor - Slab on Grade, 4"' and near(house.levels(doc)[2]["z"], 141.844)


def one_undo_takes_it_back_and_redo_brings_it():
    doc = fresh()
    doc.NamedConstructionPlanes.Add("Mine", hd.Plane())
    empty, before = doc.state(), None
    run(doc)
    full = doc.state()
    assert len(doc.undo_events) == 1, "one undo step"
    doc.undo()
    after = doc.state()
    for k in ("cplanes", "views", "text", "settings", "current", "viewports"):        # Rhino takes the tables back itself
        assert after[k] == empty[k], (k, after[k], empty[k])
    doc.undo()
    again = doc.state()
    for k in ("cplanes", "text", "settings", "current", "viewports"):
        a, b = again[k], full[k]
        assert a == b or sorted(map(str, a)) == sorted(map(str, b)), (k, a, b)
    assert sorted(v[0] for v in again["views"]) == sorted(v[0] for v in full["views"])
    rep = run(doc)
    assert not (rep["add"] or rep["update"] or rep["yours"] or rep["gone"])


def undo_of_changed_heights():
    doc = fresh()
    run(doc)
    before = doc.state()
    run(doc, {"stories": 1})
    doc.undo()
    after = doc.state()
    assert after["text"] == before["text"] and sorted(after["cplanes"]) == sorted(before["cplanes"])
    assert "Plan - Level 2" in views.names(doc)


def nothing_is_touched_when_a_value_is_wrong():
    doc = fresh()
    before = doc.state()
    refused(lambda: apply.run(doc, lib, cfg, {"stories": 9}))
    assert doc.state() == before and not doc.undo_events


def one_thing_that_fails_does_not_stop_the_rest():
    doc = fresh()
    real, doc.Layers.Modify = doc.Layers.Modify, lambda l, i, q: False if l.Name == "Massing" else real(l, i, q)
    rep = apply.run(doc, lib, cfg)
    assert len(rep.problems) == 1 and "Massing" in rep.problems[0] and "view:3D" in rep["add"]


# -- views -----------------------------------------------------------------------------------------------------------------------
def plans_cut_once_and_only_their_viewport():
    doc = fresh()
    run(doc)
    top, persp, front = doc.Views.views[:3]
    views.show(doc, "Plan - Level 2", top)
    cut = views.cut_of(doc, "Plan - Level 2")
    p = cut.ClippingPlaneGeometry.Plane
    assert near(p.OriginZ * 12, 139.844 + 48, 0.01) and p.Normal.Z == -1 and cut.ids == [top.ActiveViewport.Id]
    assert cut.Attributes.LayerIndex == doc.Layers.FindByFullPath("Cut planes", -1) and cut.Attributes.d["mc.clip"] == "cut"
    assert top.ActiveViewport.DisplayMode == "MC Section" and top.ActiveViewport.direction().Z == -1
    for v in (top, persp):
        assert near(v.ActiveViewport.ConstructionPlane().OriginZ * 12, 139.844, 0.01), "every flat drawing plane goes to the level"
    assert front.ActiveViewport.ConstructionPlane().OriginZ == 0
    assert house.wall_height(doc) == 121.125
    views.show(doc, "Plan - Level 1", top)
    assert cut.ids == [] and len(doc.Objects.d) == 2, "the other plan's cut lets go"
    views.show(doc, "Plan - Level 2", top)
    assert len(doc.Objects.d) == 2 and cut.ids == [top.ActiveViewport.Id]
    views.show(doc, "Elevation - North", top)
    assert cut.ids == [] and len(doc.Objects.d) == 2 and near(top.ActiveViewport.direction().Y, -1)
    assert near(top.ActiveViewport.ConstructionPlane().ZAxis.Y, 1), "an elevation draws on an upright plane that faces you"
    views.show(doc, "3D", top)
    assert near(top.ActiveViewport.ConstructionPlane().OriginZ * 12, 139.844, 0.01), "3D stays on the level you were on"


def the_next_wall_takes_the_height_of_its_level():
    doc = fresh()
    run(doc, {"ceilings": {"2": 96}})
    sticky = sys.modules["scriptcontext"].sticky
    from mindcanvas.cmd import roof, wall
    sticky[wall.STICKY] = {"height": 120, "flip": True}
    views.show(doc, "Plan - Level 2", doc.Views.ActiveView)
    assert sticky[wall.STICKY] == {"height": 97.125, "flip": True} and sticky[roof.STICKY]["base_offset"] == 97.125
    views.show(doc, "Plan - Roof", doc.Views.ActiveView)
    assert sticky[wall.STICKY]["height"] == 97.125 and house.wall_height(doc) is None


def a_section_follows_its_plane():
    doc = fresh()
    run(doc)
    hd.driver(doc, "wall", cfg["current_styles"]["wall"], {"height": 121.125}, (100, 50, 0), (140, 50, 0))
    hd.driver(doc, "wall", cfg["current_styles"]["wall"], {"height": 121.125}, (140, 50, 0), (140, 80, 0))
    view = doc.Views.views[2]
    views.show(doc, "Section - A", view)
    cut = views.cut_of(doc, "Section - A").ClippingPlaneGeometry
    assert near(cut.Plane.OriginX, 120) and near(cut.Plane.OriginY, 65) and near(cut.Plane.Normal.Y, 1), "through the middle of the house"
    assert near(view.ActiveViewport.direction().Y, 1) and near(view.ActiveViewport.target.X, 120)
    cut.Plane = hd.Plane(hd.G.Point3d(130, 60, 5), hd.G.Vector3d(0, 1, 0), hd.G.Vector3d(0, 0, 1))      # turned by hand: looks along +X
    views.show(doc, "Section - A", view)
    assert near(view.ActiveViewport.direction().X, 1) and len(views.planes(doc)) == 2, "both sections have their plane now"
    assert views.cut_of(doc, "Section - B").ids == []
    before = doc.state()
    rep = run(doc)
    assert doc.state() == before and not rep.problems


def your_own_view_is_opened_as_you_saved_it():
    doc = fresh()
    run(doc)
    view = doc.Views.views[1]
    hd.driver(doc, "wall", cfg["current_styles"]["wall"], {"height": 121.125}, (0, 0, 0), (40, 0, 0))
    vp = view.ActiveViewport
    vp.ChangeToPerspectiveProjection(True, 50)
    vp.SetCameraLocations(hd.G.Point3d(3, 3, 3), hd.G.Point3d(-30, -20, 9))
    doc.NamedViews.Add("3D", vp.Id)
    mine = views.read(doc, "3D")
    vp.SetCameraLocations(hd.G.Point3d(0, 0, 0), hd.G.Point3d(50, 50, 50))
    views.show(doc, "3D", view)
    c = vp.cam
    assert [round(v * 12, 1) for v in (c.X, c.Y, c.Z)] == [round(v, 1) for v in mine["at"]]
    assert run(doc)["yours"] == ["view:3D"]


def a_deleted_cut_is_not_made_again_and_other_sections_are_named():
    doc = fresh()
    run(doc)
    view = doc.Views.ActiveView
    views.show(doc, "Plan - Level 1", view)
    doc.Objects.Delete(views.cut_of(doc, "Plan - Level 1").Id, True)
    a = hd.Attrs()
    a.d = {"mc.section": "MC Section 1", "mc.clip": "cut"}
    doc.Objects.AddClippingPlane(hd.Plane(), 1, 1, [view.ActiveViewport.Id], a)
    notes = views.show(doc, "Plan - Level 1", view)
    assert views.cut_of(doc, "Plan - Level 1") is None and notes == ["MC Section 1 also cuts this viewport."]


# -- the commands ----------------------------------------------------------------------------------------------------------------------
class Script(object):
    """What the user does on the command line: an option's name, ("text", ...), "" for Enter, "Esc"."""

    def __init__(self, *steps):
        self.steps, self.asked = list(steps), []

    def install(self):
        import Rhino
        script = self
        R = types.SimpleNamespace(Option="option", Nothing="nothing", String="string", Cancel="cancel")

        class Get(object):
            def __init__(self):
                self.names, self.lists, self.chosen, self.text = [], {}, None, None

            def SetCommandPrompt(self, s): script.asked.append(s)
            def SetDefaultString(self, s): self.default = s
            def AcceptNothing(self, on): pass

            def AddOption(self, name):
                assert re.match(r"^[A-Za-z][A-Za-z0-9]*$", name), "not a name Rhino takes: " + name
                assert name not in self.names, name + " twice"
                self.names.append(name)
                return len(self.names)

            def AddOptionList(self, name, values, current):
                i = self.AddOption(name)
                self.lists[i] = values
                return i

            def Get(self):
                step = script.steps.pop(0)
                if step == "":
                    return R.Nothing
                if step == "Esc":
                    return R.Cancel
                name, _, value = step.partition("=")
                self.chosen = self.names.index(name) + 1
                self.value = self.lists[self.chosen].index(value) if value else 0
                return R.Option

            def GetLiteralString(self):
                step = script.steps.pop(0)
                self.text = step
                return R.Cancel if step == "Esc" else R.String if step else R.Nothing

            def StringResult(self): return self.text
            def OptionIndex(self): return self.chosen
            def Option(self): return types.SimpleNamespace(CurrentListOptionIndex=self.value)

        from mindcanvas.cmd import house as h, setup, ui, view as v
        for m in (h, v):
            m.RI = types.SimpleNamespace(GetResult=R, Custom=types.SimpleNamespace(GetOption=Get, GetString=Get))
        ui.Result = types.SimpleNamespace(Success="ok", Cancel="cancel", Failure="failure")
        h.ui, v.ui = ui, ui
        setup.run = lambda: engine.setup_document(ui.doc())
        self.lines = Rhino.RhinoApp.lines
        ui.say = self.lines.append
        return h, v


def the_commands():
    doc = fresh()
    s = Script("")
    h, v = s.install()
    assert h.run() == "ok" and near(doc.ModelAbsoluteTolerance, 0.001 / 12, 1e-9)
    assert any("added 2 linetypes, 14 layers, 4 levels, 5 dimension styles, 10 views" in l for l in s.lines), s.lines
    doc.undo()
    assert doc.ModelAbsoluteTolerance == 0.01, "undo takes MCSetup's tolerance back too"
    doc = fresh()
    s = Script("Ceilings=12ft", "OneCeiling", "Level1", "ten", "10", "FloorTruss=24in", "Stories=3", "Grade", "-1'-6\"", "")
    h, v = s.install()
    assert h.run() == "ok"
    assert [round(l["z"], 2) for l in house.levels(doc)] == [-18, 0, 145.84, 315.69, 460.81], house.levels(doc)
    from mindcanvas.cmd import wall
    assert sys.modules["scriptcontext"].sticky[wall.STICKY]["height"] == 121.125, "the first wall has Level 1's height"
    s = Script("Level3")
    h, v = s.install()
    assert v.run() == "ok" and near(house.level_at(doc, 315.6875)["z"], 315.6875)
    s = Script("Stories=1", "Esc")
    h, v = s.install()
    before = doc.state()
    assert h.run() == "cancel" and doc.state() == before
    s = Script("SaveTemplate")                      # it holds a cut plane by now
    h, v = s.install()
    assert h.run() == "ok" and not doc.templates and any("Only an empty file" in l for l in s.lines)
    doc = fresh()
    s = Script("SectionA")
    h, v = s.install()
    assert v.run() == "cancel" and "HS makes them" in s.lines[-1]


def sheets_come_with_a_new_house_only():
    """When MCHouse makes sheets: in a new file, in one he works in when he asks, and again when the levels moved."""
    calls, have = [], []
    old = sheets.tools, sheets.make, sheets.drawings

    def make(doc, cfg, progress):
        calls.append(len(house.levels(doc)))
        have[:] = [1]
        return ["A-101 Level 1 plan"], [], True
    sheets.tools, sheets.make, sheets.drawings = lambda: True, make, lambda doc: list(have)

    def hs(doc, *steps):
        del calls[:]
        s = Script(*steps)
        assert s.install()[0].run() == "ok"
        return len(calls), s.lines
    try:
        doc = fresh()
        n, said = hs(doc, "")
        assert n == 1 and "Sheets: A-101 Level 1 plan." in said and any("SH then fills them" in l for l in said)
        assert hs(doc, "")[0] == 0, "nothing changed: the sheets are left alone"
        assert hs(doc, "Ceilings=12ft", "")[0] == 1, "the plans follow the levels"
        assert hs(doc, "Sheets=No", "Ceilings=10ft", "")[0] == 0 and hs(doc, "Ceilings=12ft", "")[0] == 0, "No is remembered"
        del have[:]
        doc = fresh("Inches")
        doc.Objects.add(None)
        assert hs(doc, "")[0] == 0, "a file he works in gets none by itself"
        assert hs(doc, "Sheets=Yes", "")[0] == 1 and hs(doc, "")[0] == 0
        del have[:]
        doc = fresh()

        def broken(*a):
            raise RuntimeError("Rhino could not make a layout")
        sheets.make = broken
        n, said = hs(doc, "")
        assert any("could not be made: Rhino could not make a layout" in l for l in said) and house.levels(doc)
    finally:
        sheets.tools, sheets.make, sheets.drawings = old


def every_view_has_an_option_name():
    from mindcanvas.cmd import view
    doc = fresh()
    run(doc, {"stories": 3})
    names = [view.option_name(n) for n in views.names(doc)]
    assert names == ["Level1", "Level2", "Level3", "RoofPlan", "East", "North", "South", "West", "SectionA", "SectionB", "Model3D"], names


def the_template_is_saved_once_and_asks_before_replacing():
    import Rhino
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, apply.TEMPLATE)
    for steps, saves in ((["SaveTemplate"], 1), (["SaveTemplate", "No"], 0), (["SaveTemplate", "Yes"], 1)):
        doc = fresh()
        Rhino.ApplicationSettings = types.SimpleNamespace(FileSettings=types.SimpleNamespace(TemplateFolder=folder))
        h, v = Script(*steps).install()
        assert h.run() == "ok" and len(doc.templates) == saves, (steps, doc.templates)
    # a new file made from the template: HS finds everything in place, and the file still counts as set up
    f = r3.File3dm.Read(path)
    raw = f.Strings.GetValue("mindcanvas", "house")
    assert not ledger.Ledger(raw).new
    check_file(f)


# -- the file -------------------------------------------------------------------------------------------------------------------------------
def check_file(f):
    s = spec.make(cfg, lib)
    assert f.Settings.ModelUnitSystem == r3.UnitSystem.Feet and f.Settings.PageUnitSystem == r3.UnitSystem.Inches
    assert near(f.Settings.ModelAbsoluteTolerance * 12, 0.001, 1e-6) and len(f.Objects) == 0
    layers = dict((l.FullPath, l) for l in f.Layers)
    assert sorted(layers) == sorted(["Default", "MindCanvas", "MindCanvas::_Drivers"] + [l["path"] for l in s.layers] if "MindCanvas" in layers
                                    else ["Default"] + [l["path"] for l in s.layers])
    for l in s.layers:
        r = layers[l["path"]]
        assert list(r.Color)[:3] == l["color"] and tuple(r.PlotColor)[:3] == (0, 0, 0) and near(r.PlotWeight, l["print"]), l
        assert (f.Linetypes[r.LinetypeIndex].Name if r.LinetypeIndex >= 0 else None) == l["linetype"], l
    styles = dict((d.Name, d) for d in f.DimStyles)
    T = r3.DimensionStyle
    for d in s.dimensions:
        r = styles[d["name"]]
        assert r.DimensionScale == d["scale"] and near(r.TextHeight * 12, 3.0 / 32) and r.LengthResolution == 4 and r.UnitSystem == r3.UnitSystem.Feet
        assert r.DimensionLengthDisplay == T.LengthDisplay.FeetAndInches and r.ArrowType1 == r.ArrowType2 == T.ArrowType.Tick
        assert r.Font.QuartetName == "Arial" and r.DimTextLocation == T.TextLocation.AboveDimLine
    assert len(styles) == len(s.dimensions) + 1
    assert [(c.Name, round(c.Plane.Origin.Z * 12, 3)) for c in [f.NamedConstructionPlanes[i] for i in range(len(f.NamedConstructionPlanes))]] == [(l["name"], round(l["z"], 3)) for l in s.levels]
    found = dict((v.Name, v.Viewport) for v in f.NamedViews)
    assert sorted(found) == sorted(v["name"] for v in s.views)
    for v in s.views:
        r = found[v["name"]]
        assert r.IsValid and r.IsParallelProjection == (v["kind"] != "3d")
        d = hd.G.Vector3d(r.CameraDirection)
        d.Unitize()
        w = hd.G.Vector3d(*v["dir"])
        w.Unitize()
        assert near(d * w, 1) and (v["kind"] == "3d" or near(r.CameraX.X, v["x"][0]) and near(r.CameraX.Y, v["x"][1])), v["name"]
    assert json.loads(f.Strings.GetValue("mindcanvas", "levels")) == s.levels


def written_to_a_file_and_read_back():
    doc = fresh()
    engine.setup_document(doc)
    run(doc)
    path = os.path.join(tempfile.mkdtemp(), "house.3dm")
    assert doc.save(path)
    f = r3.File3dm.Read(path)
    check_file(f)
    print("  the file: {} layers, {} dimension styles, {} views, {} levels, {:.0f} KB".format(
        len(f.Layers), len(f.DimStyles), len(f.NamedViews), len(f.NamedConstructionPlanes), os.path.getsize(path) / 1024.0))


for t in (an_empty_file_gets_everything, twice_changes_nothing, a_file_you_work_in_keeps_your_things, what_you_change_or_delete_stays_that_way,
          changed_heights_move_the_levels_and_the_plans, the_truss_you_pick_is_the_next_floor, one_undo_takes_it_back_and_redo_brings_it, undo_of_changed_heights,
          nothing_is_touched_when_a_value_is_wrong, one_thing_that_fails_does_not_stop_the_rest, plans_cut_once_and_only_their_viewport,
          the_next_wall_takes_the_height_of_its_level, a_section_follows_its_plane, your_own_view_is_opened_as_you_saved_it,
          a_deleted_cut_is_not_made_again_and_other_sections_are_named, the_commands, sheets_come_with_a_new_house_only, every_view_has_an_option_name,
          the_template_is_saved_once_and_asks_before_replacing, written_to_a_file_and_read_back):
    test(t)
print("{} of {} passed".format(len(ran) - len(failed), len(ran)))
sys.exit(1 if failed else 0)
