"""The house starter in Rhino itself (MCHouse, MCView). tests/offline/test_house.py checks the rules without Rhino.

Run inside Rhino in an EMPTY, unsaved document (it is set up as a house): tests/run_house_test.py, or

    import sys, runpy
    ROOT = r"C:\\Users\\jakob\\Desktop\\BAC\\Rhino Mind Canvas"
    sys.path.insert(0, ROOT) if ROOT not in sys.path else None
    from mindcanvas import dev; dev.reload_all()
    runpy.run_path(ROOT + r"\\tests\\test_house.py")["run"](__rhino_doc__)

Undo, Redo and SaveTemplate are not in here: they need the command line. docs/HOUSE.md has them as steps.
"""

import os
import tempfile
import time

import Rhino

from mindcanvas import docutil, engine, house, library, live, meta
from mindcanvas.house import apply, sheets, spec, views

G = Rhino.Geometry
FAILS = []


def say(*a):
    print(" ".join(str(x) for x in a))


def check(cond, label):
    say(("ok   " if cond else "FAIL ") + label)
    if not cond:
        FAILS.append(label)


def near(a, b, tol=0.01):
    return abs(a - b) <= tol


def _wall(doc, lib, pts, height):
    a = Rhino.DocObjects.ObjectAttributes()
    crv = G.PolylineCurve([G.Point3d(x, y, z) for x, y, z in pts])
    return engine.create(doc, doc.Objects.FindId(doc.Objects.Add(crv, a)), spec.config()["current_styles"]["wall"],
                         {"height": height, "lod": "schematic"}, lib)


def truss_floors(doc, lib, levels):
    """Every truss depth, one house; the starter's own stays in the model, on the walls of Level 1."""
    one, two = levels[1:3]
    for depth, name in reversed(spec.trusses(lib)):
        z = one["z"] / 12.0
        crv = G.PolylineCurve([G.Point3d(x, y, z) for x, y in ((0, 0), (0, 24), (36, 24), (36, 0), (0, 0))])
        t = time.time()
        r = engine.create(doc, doc.Objects.FindId(doc.Objects.Add(crv, Rhino.DocObjects.ObjectAttributes())), name,
                          {"base_offset": one["wall"]}, lib)
        took, parts = time.time() - t, meta.parts_of(doc, r.driver_id)
        joists = [o for o in parts if meta.get(o, meta.ROLE) == "joist"]
        defs = dict((o.InstanceDefinition.Index, o.InstanceDefinition) for o in joists)
        solids = [m.Geometry for d in defs.values() for m in d.GetObjects()]
        check(not r.warnings, "{}: no warnings {}".format(name, r.warnings or ""))
        check(len(joists) == 17 and len(solids) == 5 * len(defs), "{:g} in: 17 trusses at 24 in, 5 solids each ({}, {})".format(
            depth, len(joists), len(solids)))
        check(all(isinstance(g, G.Brep) and g.IsValid and g.IsSolid for g in solids), "{:g} in: closed solids".format(depth))
        box = G.BoundingBox.Empty
        for o in parts:
            box.Union(o.Geometry.GetBoundingBox(True))
        if depth == spec.trusses(lib)[0][0]:
            check(near(box.Max.Z * 12, two["z"]), "its top is Level 2 ({:.3f} in, {:.3f} in)".format(box.Max.Z * 12, two["z"]))
            check(near(box.Min.Z * 12, one["z"] + one["ceiling"] + 0.5), "its ceiling is {} over the finish floor".format(spec.show(one["ceiling"])))
        else:
            with live.quiet():
                for o in parts + [doc.Objects.FindId(r.driver_id)]:
                    doc.Objects.Delete(o, True)
        say("{:g} in trusses: {} parts in {:.2f} s".format(depth, len(parts), took))


def empty_sheets(doc, cfg):
    """MCHouse's sheets in a new file: every drawing has its place and scale, and no lines yet."""
    t = time.time()
    new, notes, empty = sheets.make(doc, cfg)
    say("{} empty sheets in {:.2f} s: {}".format(len(new), time.time() - t, ", ".join(new)))
    check(empty and [n.split()[0] for n in new] == ["A-001", "A-101", "A-102", "A-103", "A-201", "A-202"], "a sheet for each plan and the elevations")
    check(not notes, "nothing to report {}".format(notes or ""))
    book = sheets.tools()[2].read(doc)
    ds = [e for e in book.entries.values() if not e.d.table]
    check(len(ds) == 7 and all(e.d.scale == 48 and not e.lines for e in ds), "7 drawings at 1/4\", empty ({})".format(
        [(e.d.title, e.d.scale, len(e.lines)) for e in ds]))
    check(apply.is_empty(doc), "the file still counts as a new one")
    t = time.time()
    check(not sheets.make(doc, cfg)[0] and len(doc.Views.GetPageViews()) == 6, "a second time adds none ({:.2f} s)".format(time.time() - t))


def full_sheets(doc, cfg):
    """The same sheets once there is a house."""
    t = time.time()
    new, notes, empty = sheets.make(doc, cfg)
    say("the sheets with a house in {:.2f} s, new: {}".format(time.time() - t, ", ".join(new)))
    for n in notes:
        say("  note: " + n)
    book = sheets.tools()[2].read(doc)
    ds = [e for e in book.entries.values() if not e.d.table]
    check(not empty and "A-301" in [n.split()[0] for n in new], "it adds the building sections")
    check(all(e.lines for e in ds), "every drawing has lines now {}".format([e.d.title for e in ds if not e.lines] or ""))
    check(len([d for d in book.drawings if d.kind == "section"]) == 2, "two sections, the ones MCView opens")
    numbers = [p.sheet.number for p in book.pages]
    check(len(set(numbers)) == len(numbers), "no sheet is there twice ({})".format(", ".join(numbers)))


def undone(doc, before):
    """What Undo does: Rhino takes the document text back first, then calls the starter's own undo."""
    import types
    before["after"] = dict((k, doc.Strings.GetValue(apply.SECTION, k)) for k in apply.TEXTS)
    apply._record(doc, before)
    import scriptcontext
    held = scriptcontext.sticky[apply.UNDO_KEY]
    tag = next(k for k, v in held.items() if v is before and k == str(len(held)))
    for k in apply.TEXTS:
        apply._put_text(doc, k, before["texts"][k])
    apply._on_undo(None, types.SimpleNamespace(Document=doc, Tag=tag))
    left = [v.Name for v in doc.NamedViews] + [c.Name for c in doc.NamedConstructionPlanes]
    check(not left, "Undo takes the views and construction planes along {}".format(left or ""))


def run(doc, lib=None):
    del FAILS[:]
    assert not doc.Path and not docutil.object_count(doc), "test_house needs an empty, unsaved model"
    for b in list(doc.InstanceDefinitions):         # left by a test before this one (MCTest)
        if not b.IsDeleted:
            doc.InstanceDefinitions.Delete(b.Index, True, True)
    lib, cfg = lib or library.get(), spec.config()
    engine.setup_document(doc)

    t = time.time()
    before = apply.snapshot(doc)
    rep = apply.run(doc, lib, cfg, before=before)
    say("set up in {:.2f} s".format(time.time() - t))
    for p in rep.problems:
        check(False, p)
    check(not rep["yours"], "nothing was there before ({})".format(rep["yours"]))
    check(str(doc.ModelUnitSystem) == "Feet" and str(doc.ModelDistanceDisplayMode) == "FeetInches", "feet, shown as feet and inches")
    check(near(doc.ModelAbsoluteTolerance * 12, 0.001, 1e-6), "tolerance 0.001 in ({} ft)".format(doc.ModelAbsoluteTolerance))
    check(apply.is_empty(doc), "no objects in a new house file")
    d = doc.DimStyles.FindName("1/4\" = 1'-0\"")
    check(d is not None and near(d.TextHeight * 12 * d.DimensionScale, 4.5), "3/32 in text at quarter scale")
    check(d is not None and doc.DimStyles.Current.Id == d.Id, "the quarter-scale style is current")

    t = time.time()
    rep = apply.run(doc, lib, cfg)
    changed = rep["add"] + rep["update"] + rep["yours"] + rep["gone"] + rep.removed
    check(not changed, "a second run changes nothing {}({:.2f} s)".format("{} ".format(changed) if changed else "", time.time() - t))

    has_sheets = sheets.tools() is not None         # they come with the drawing set tools
    if has_sheets:
        empty_sheets(doc, cfg)

    # the file keeps it all: write a copy and read it back
    path = os.path.join(tempfile.mkdtemp(), "house.3dm")
    o = Rhino.FileIO.FileWriteOptions()
    o.SuppressDialogBoxes = True
    check(doc.Write3dmFile(path, o), "a copy was written")
    f = Rhino.FileIO.File3dm.Read(path)
    names = [x.Name for x in f.AllDimStyles]
    check(all(s["name"] in names for s in rep.spec.dimensions), "the dimension styles are in the file ({})".format(", ".join(names)))
    for x in f.AllDimStyles:
        if x.Name == d.Name:
            check(near(x.TextHeight, d.TextHeight, 1e-5) and near(x.DimensionScale, 48), "and kept their sizes")
    names = [x.Name for x in f.AllNamedViews]
    check(all(v["name"] in names for v in rep.spec.views), "the {} views are in the file".format(len(rep.spec.views)))
    f.Dispose()

    # draw on Level 1 and Level 2, open the views
    view = next(v for v in doc.Views.GetStandardRhinoViews() if v.ActiveViewport.Name == "Top")
    doc.Views.ActiveView = view
    vp, levels = view.ActiveViewport, house.levels(doc)
    for l in levels[1:3]:
        views.show(doc, "Plan - " + l["name"], view)
        check(near(vp.ConstructionPlane().OriginZ * 12, l["z"]), "{}: you draw at {}".format(l["name"], spec.show(l["z"])))
        check(near(house.wall_height(doc) or 0, l["wall"]), "{}: walls are {}".format(l["name"], spec.show(l["wall"])))
        z = l["z"] / 12.0
        _wall(doc, lib, [(0, 0, z), (0, 24, z), (36, 24, z), (36, 0, z), (0, 0, z)], l["wall"])
    truss_floors(doc, lib, levels)
    cuts = lambda: [o.Attributes.GetUserString(views.NAME_KEY) for o in views.planes(doc)
                    if any(i == vp.Id for i in o.ClippingPlaneGeometry.ViewportIds())]
    check(cuts() == ["Plan - Level 2"], "only the open plan's cut works in this view ({})".format(cuts()))
    check(str(vp.DisplayMode.EnglishName) == "MC Section", "drawn in MC Section")
    for name in views.names(doc):
        t = time.time()
        views.show(doc, name, view)
        box = views.model_box(doc)
        check(cuts() == ([name] if name.startswith(("Plan - Level", "Section")) else []) and vp.IsVisible(box),
              "{} opens and shows the house ({:.2f} s)".format(name, time.time() - t))
    n = len(views.planes(doc))
    for name in views.names(doc):
        views.show(doc, name, view)
    check(len(views.planes(doc)) == n == 4, "opening the views again adds no planes ({})".format(n))
    rep = apply.run(doc, lib, cfg)
    changed = rep["add"] + rep["update"] + rep["yours"] + rep["gone"] + rep.removed
    check(not changed and not rep.problems, "HS in a file with a house in it changes nothing ({})".format(changed))

    rep = apply.run(doc, lib, cfg, {"ceilings": {"1": 132}})
    cut = views.cut_of(doc, "Plan - Level 2").ClippingPlaneGeometry.Plane.OriginZ * 12
    check(near(house.levels(doc)[2]["z"], levels[2]["z"] + 12) and near(cut, levels[2]["z"] + 12 + 48),
          "a higher ceiling on Level 1 lifts Level 2 and its plan")
    if has_sheets:
        full_sheets(doc, cfg)
    undone(doc, before)
    say("{} checks failed".format(len(FAILS)))
    return not FAILS
