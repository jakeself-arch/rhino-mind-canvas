"""Cabinets (kind 'cabinet', MCCabinet / MCCabinetPiece / MCCabinets / MCCabinetStyle / MCCabinetDim).

Run inside Rhino in an EMPTY, unsaved document (it is cleared):

    import sys, runpy
    ROOT = r"C:\\Users\\jakob\\Desktop\\BAC\\Rhino Mind Canvas"
    sys.path.insert(0, ROOT) if ROOT not in sys.path else None
    from mindcanvas import dev; dev.reload_all()
    runpy.run_path(ROOT + r"\\tests\\test_cabinets.py")["run"](__rhino_doc__)

Covers every block a closed Brep, all runs and corners, every style, every open shelf type, typed sizes, a refused edit, the
wall and window a run finds by itself, dimensions, shared blocks, handles, tiles and how long a kitchen takes
(printed). captures=True writes docs/captures/cabinets_rhino.png. The layout, the windows' logic and the
geometry are also checked offline: python tests/offline/test_cabinets.py, test_cabinet_ui.py
"""

import os
import runpy
import time

import Rhino

from mindcanvas import docutil, engine, laylink, library, meta, props, units
from mindcanvas.cabinets import catalog as cat
from mindcanvas.cabinets import edit

G = Rhino.Geometry
HERE = os.path.dirname(os.path.abspath(__file__))
WHITE, OAK = "Cabinet - Shaker White", "Cabinet - Flat White Oak"
KITCHEN = [{"id": "a", "type": "fridge", "at": 10}, {"id": "b", "type": "sink", "at": 200}, {"id": "c", "type": "dishwasher", "at": 228},
           {"id": "d", "type": "range", "at": 262}, {"id": "e", "type": "drawers", "at": 290}]


def say(*a):
    print(" ".join(str(x) for x in a))


def _line(doc, pts, ox=0.0, oy=0.0):
    """A line through points in inches."""
    P = [G.Point3d(units.to_model(doc, x + ox), units.to_model(doc, y + oy), 0) for x, y in pts]
    oid = doc.Objects.AddCurve(G.LineCurve(P[0], P[1]) if len(P) == 2 else G.PolylineCurve(P))
    return doc.Objects.FindId(oid)


def _check(doc, r, name):
    """Every part is an instance of a block of closed Breps, or a dimension."""
    parts = meta.parts_of(doc, r.driver_id)
    assert parts, name + ": no parts"
    n = dims = 0
    for o in parts:
        if isinstance(o.Geometry, G.LinearDimension):
            dims += 1
            continue
        idef = o.InstanceDefinition
        assert idef.Name.startswith("MC Cabinet"), idef.Name
        for m in idef.GetObjects():
            g = m.Geometry
            assert isinstance(g, G.Brep) and g.IsValid and g.IsSolid, "{}: {} has a part that is not a closed Brep".format(name, idef.Name)
            n += 1
    bad = [w for w in r.warnings if "could not be built" in w or "failed" in w]
    assert not bad, bad
    say("  {}: {} instances, {} Breps, {} dimensions, {:.2f}s".format(name, len(parts) - dims, n, dims, r.seconds))
    return parts


def _bbox(doc, driver_id):
    bb = G.BoundingBox.Empty
    for o in meta.parts_of(doc, driver_id):
        if not isinstance(o.Geometry, G.LinearDimension):
            bb.Union(o.Geometry.GetBoundingBox(True))
    return bb


def run(doc, clear=True, captures=True):
    assert not doc.Path, "test_cabinets clears the document: run it in an empty, unsaved model"
    if clear:
        for o in list(doc.Objects):
            doc.Objects.Delete(o, True)
        docutil.purge_unused_blocks(doc)
    engine.setup_document(doc)
    lib = library.get(force_reload=True)
    inch = lambda v: units.to_inches(doc, v)
    fields = dict((f.key, f) for f in props.fields("cabinet"))
    t0 = time.time()

    # an L kitchen, the first time (makes its blocks) and again (shares them)
    L = [(0, 0), (0, 132), (168, 132)]
    a = _line(doc, L)
    ra = engine.create(doc, a, WHITE, {"run": "kitchen", "pieces": KITCHEN}, lib)
    _check(doc, ra, "L kitchen")
    n_blocks = sum(1 for d in doc.InstanceDefinitions if d is not None and not d.IsDeleted)
    b = _line(doc, L, ox=400)
    prm = [dict(p) for p in KITCHEN]
    rb = engine.create(doc, b, WHITE, {"run": "kitchen", "pieces": prm}, lib)
    _check(doc, rb, "the same kitchen again")
    assert sum(1 for d in doc.InstanceDefinitions if d is not None and not d.IsDeleted) == n_blocks, "the second kitchen made new blocks"
    bb = _bbox(doc, a.Id)
    assert abs(inch(bb.Max.Z) - 90) < 0.01 and abs(inch(bb.Min.Z)) < 0.01, "heights {:.3f} {:.3f}".format(inch(bb.Min.Z), inch(bb.Max.Z))
    assert abs(inch(bb.Min.X)) < 0.01 and abs(inch(bb.Max.Y) - 132) < 0.01, "the backs are not on the line"

    # every preset, corner and style
    for i, name in enumerate(cat.RUN_NAMES):
        _check(doc, engine.create(doc, _line(doc, [(0, 0), (120, 0)], ox=i * 160, oy=-300), OAK, {"run": name}, lib), name)
    for i, c in enumerate(cat.CORNERS):
        for j, pts in enumerate(([(0, 0), (120, 0), (120, -120)], [(0, 0), (120, 0), (120, 120)])):
            _check(doc, engine.create(doc, _line(doc, pts, ox=i * 220, oy=-600 - j * 300), WHITE, {"run": "kitchen", "corner": c}, lib),
                   "{} corner, {}".format(c, "inside" if j == 0 else "outside"))
    for i, name in enumerate(lib.assemblies("cabinet")):
        r = engine.create(doc, _line(doc, [(0, 0), (126, 0)], ox=i * 160, oy=-1300), name, {"run": "kitchen", "pieces": [
            {"id": "x", "type": "glass", "row": "upper", "at": 110}, {"id": "y", "type": "drawers", "at": 15}]}, lib)
        _check(doc, r, name)

    # every open shelf type, straight and around a corner
    shelf = ("open", "cubbies", "drawer_open", "legs", "floating", "bracket", "hanging", "frame", "plate_rack", "tall_open", "frame_tall")
    for i, key in enumerate(shelf):
        low = cat.BASE in cat.type_of(key).rows
        for j, pts in enumerate(([(0, 0), (96, 0)], [(0, 0), (96, 0), (96, -96)])):
            r = engine.create(doc, _line(doc, pts, ox=i * 160, oy=-1700 - j * 300), WHITE,
                              {"run": "base", "base_fill": key} if low else {"run": "shelves", "upper_fill": key}, lib)
            _check(doc, r, "{}, {}".format(key, "corner" if j else "straight"))

    # typed sizes; a value that cannot be built changes nothing
    d = lambda: doc.Objects.FindId(b.Id)
    props.apply(doc, lib, [d()], fields["length"], 330.0)
    assert abs(inch(d().Geometry.GetLength()) - 330) < 1e-3
    props.apply(doc, lib, [d()], fields["upper_height"], 42.0)
    assert abs(inch(_bbox(doc, b.Id).Max.Z) - 96) < 0.01
    n, was = len(meta.parts_of(doc, b.Id)), meta.params(d())
    try:
        props.apply(doc, lib, [d()], fields["length"], 5.0)
        raise AssertionError("a 5 inch kitchen was built")
    except AssertionError:
        raise
    except Exception as ex:
        say("  refused: {}".format(ex))
    assert len(meta.parts_of(doc, b.Id)) == n and meta.params(d()) == was

    # style: switch, detach, dimensions on and off
    r = edit.set_style(doc, lib, [d()], OAK)[0]
    _check(doc, r, "switched to oak")
    edit.detach(doc, lib, d(), {"pull": "bar", "front_material": "Cabinet Wood - Walnut"})
    assert edit.is_detached(d()) and lib.assembly(OAK)["pull"] == "edge"
    r = edit.change(doc, lib, d(), {"dims": "both"})
    parts = _check(doc, r, "with dimensions")
    dims = [o.Geometry for o in parts if isinstance(o.Geometry, G.LinearDimension)]
    assert dims and all(g.NumericValue > 0 for g in dims)
    assert any(abs(inch(g.NumericValue) - 162) < 0.01 or abs(inch(g.NumericValue) - 132) < 0.01 or abs(inch(g.NumericValue) - 198) < 0.01
               for g in dims), sorted(set(round(inch(g.NumericValue), 2) for g in dims))
    edit.change(doc, lib, d(), {"dims": None})

    # a wall with a window: the run finds both
    walls = lib.assemblies("wall")
    w = engine.create(doc, _line(doc, [(0, 0), (240, 0)], oy=600), walls[0], {"height": 108}, lib)
    from mindcanvas.openings import core
    wins = [n for n in core.type_names(lib) if core.merged_type(lib, n).get("category") != "door"]
    engine.add_opening(doc, doc.Objects.FindId(w.driver_id), wins[0], {"width": 36, "height": 42, "sill": 42},
                       doc.Objects.FindId(w.driver_id).Geometry.PointAtNormalizedLength(0.5), lib)
    from mindcanvas.viewport import cabinets as view
    lines = [(0, 590), (240, 590)]
    P = [G.Point3d(units.to_model(doc, x), units.to_model(doc, y), 0) for x, y in lines]
    side = view.Walls(doc, lib).side(P[0], P[1])
    assert side == "right", "the cabinets would stand in the wall ({})".format(side)
    k = _line(doc, lines)
    r = engine.create(doc, k, WHITE, {"run": "kitchen", "side": side}, lib)
    _check(doc, r, "under a window")
    run_ = edit.context(doc, lib, doc.Objects.FindId(k.Id)).run
    assert not [u for u in run_.cabinets("upper") if u.x0 < 120 < u.x1], "a wall cabinet stands in front of the window"

    # handles, hover label, assembly layer, tiles
    from mindcanvas.viewport import shapes
    sh = shapes.shape_of(doc, lib, doc.Objects.FindId(k.Id))
    assert sh is not None and sh.handle("length") is not None and sh.lines
    made = laylink.ensure_layers(doc, lib)
    assert ("cabinet", WHITE) in made
    c = _line(doc, [(0, 0), (120, 0)], oy=900)
    note = laylink.convert(doc, c, "cabinet", WHITE)
    assert meta.get(doc.Objects.FindId(c.Id), meta.TYPE) == "cabinet", note
    from mindcanvas.eto import tiles
    out = os.path.join(os.environ.get("TEMP", HERE), "mc_cabinet_tiles")
    if not os.path.isdir(out):
        os.makedirs(out)
    for name in lib.assemblies("cabinet"):
        p = os.path.join(out, name.replace(" ", "_") + ".png")
        tiles.render_png(lib, "cabinet", name, p)
        assert os.path.getsize(p) > 500, "empty tile " + name

    if captures:
        cap = runpy.run_path(os.path.join(HERE, "capture.py"))["capture"]
        say("  capture: " + cap(doc, "cabinets_rhino", box=_bbox(doc, a.Id)))
    say("test_cabinets OK ({:.1f}s)".format(time.time() - t0))
