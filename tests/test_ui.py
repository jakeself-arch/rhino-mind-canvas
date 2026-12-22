"""The new UI against real Rhino: styles in the model, temporary dimensions, split, rooms, delete, undo, the windows.

Run inside Rhino in an EMPTY, unsaved document: _RunPythonScript, then pick tests/run_ui_test.py. It stops when
the model has anything in it. From the Rhino MCP, outside a command, the undo checks run too:

    import sys, runpy
    ROOT = r"C:\\Users\\jakob\\Desktop\\BAC\\Rhino Mind Canvas"
    sys.path.insert(0, ROOT) if ROOT not in sys.path else None
    from mindcanvas import dev; dev.reload_all()
    runpy.run_path(ROOT + r"\\tests\\test_ui.py")["run"](__rhino_doc__)

Every check prints ok or FAIL; a part that breaks is reported and the next one still runs.
"""

import time
import traceback

import Rhino

from mindcanvas import docutil, engine, library, live, meta, remove, safe, selection, styles, timing, units, wallnet

G = Rhino.Geometry
WOOD, PART = "Ext - 2x6 Wood, Fiber Cement", "Int - 2x4 Wood Partition"
FAILS = []


def say(*a):
    print(" ".join(str(x) for x in a))


def check(cond, label):
    say(("ok   " if cond else "FAIL ") + label)
    if not cond:
        FAILS.append(label)


def undone(doc, label, test):
    """Undo once and look. Inside a command (RunPythonScript) Rhino can't undo: the check is skipped there."""
    if Rhino.Commands.Command.InCommand():
        say("skip " + label + " (run this test outside a command to check it)")
        return False
    Rhino.RhinoApp.RunScript("_Undo", False)        # what Ctrl+Z runs; doc.Undo() leaves a record open behind it
    check(test(), label)
    return True


def _wall(doc, lib, a, b, style=WOOD, **prm):
    f = lambda v: units.to_model(doc, v * 12.0)
    prm.setdefault("height", 108)
    prm.setdefault("lod", "schematic")
    oid = doc.Objects.AddLine(G.Point3d(f(a[0]), f(a[1]), 0), G.Point3d(f(b[0]), f(b[1]), 0))
    engine.create(doc, doc.Objects.FindId(oid), style, prm, lib)
    return oid


def _fresh(doc, i):
    return doc.Objects.FindId(i)


def _clear(doc):
    with live.quiet():
        for o in list(doc.Objects.GetObjectList(Rhino.DocObjects.ObjectType.AnyObject)):
            doc.Objects.Delete(o, True)
    selection.touch_model()


def _house(doc, lib):
    ids = [_wall(doc, lib, a, b) for a, b in (((0, 0), (0, 14)), ((0, 14), (20, 14)), ((20, 14), (20, 0)), ((20, 0), (0, 0)))]
    return ids + [_wall(doc, lib, (10, 0), (10, 14), PART)]


def style_edits(doc, lib):
    ids = _house(doc, lib)
    was = styles.thickness(lib, WOOD)
    styles.set_thickness(doc, lib, WOOD, 0, 1.0, now=True)
    check(abs(styles.thickness(library.get(), WOOD) - was) > 1e-6, "a layer thickness typed once changes the style")
    check(all(meta.parts_of(doc, i) for i in ids), "every wall still has its parts")
    undone(doc, "one undo brings the style back", lambda: abs(styles.thickness(library.get(), WOOD) - was) < 1e-6)
    new = styles.detach(doc, library.get(), [_fresh(doc, ids[0])])
    check(meta.get(_fresh(doc, ids[0]), meta.ASSEMBLY) == new, "detach gives the wall a style of its own")


def dimensions(doc, lib):
    from mindcanvas.viewport import dims
    ids = _house(doc, lib)
    p = _fresh(doc, ids[4])
    labels = dims.build(doc, lib, p)
    check(len(labels) == 2, "a wall between two others shows two distances ({})".format([x.text for x in labels]))
    x0 = p.Geometry.PointAtStart.X
    say("     " + dims.commit(doc, lib, labels[0], "8' 6"))
    moved = abs(_fresh(doc, ids[4]).Geometry.PointAtStart.X - x0) / units.inch_scale(doc)
    check(abs(moved - abs(labels[0].dim.value - 102)) < 0.01, "typing 8' 6 moved the wall by the difference")
    undone(doc, "one undo puts it back", lambda: abs(_fresh(doc, ids[4]).Geometry.PointAtStart.X - x0) < 1e-9)
    x0 = _fresh(doc, ids[4]).Geometry.PointAtStart.X
    real = engine.build

    def broken(d, i, *a, **k):
        if str(i) == str(ids[4]):
            raise ValueError("this test broke the wall on purpose")
        return real(d, i, *a, **k)
    engine.build = broken
    many = engine._build_many
    engine._build_many = lambda *a: (_ for _ in ()).throw(ValueError("this test broke the wall on purpose"))
    try:
        dims.commit(doc, lib, dims.build(doc, lib, _fresh(doc, ids[4]))[0], "7'")
        check(False, "a failing rebuild is reported")
    except safe.EditFailed as ex:
        check("Nothing changed" in str(ex), "a failing rebuild says so: {}".format(ex))
    finally:
        engine.build, engine._build_many = real, many
    check(abs(_fresh(doc, ids[4]).Geometry.PointAtStart.X - x0) < 1e-9 and meta.parts_of(doc, ids[4]), "and the wall is where it was, with its parts")


def split_rooms_delete(doc, lib):
    ids = _house(doc, lib)
    a, b = wallnet.split(doc, lib, _fresh(doc, ids[1]), 96.0)
    check(meta.parts_of(doc, a) and meta.parts_of(doc, b), "split: both halves are built")
    selection.touch_model()
    s = units.inch_scale(doc)
    plan = wallnet.plans(doc, lib)[0]
    room, whole = plan.at((36.0, 36.0)), plan.at((36.0, 36.0), whole=True)
    check(room is not None and whole is not None and whole.area > room.area, "a room and the whole outline are found")
    pts = [G.Point3d(x * s, y * s, 0) for x, y in whole.boundary()]
    oid = doc.Objects.AddCurve(G.PolylineCurve(pts + [pts[0]]))
    engine.create(doc, _fresh(doc, oid), lib.assemblies("floor")[0], {"reference": "top", "base_offset": 0, "lod": "schematic"}, lib)
    check(len(meta.parts_of(doc, oid)) > 0, "the floor on that outline is built")
    n, notes = remove.delete(doc, [_fresh(doc, ids[4])], lib)
    check(n == 1 and not meta.parts_of(doc, ids[4]) and not notes, "delete takes the wall, its line and its parts")
    undone(doc, "one undo brings it back", lambda: bool(meta.parts_of(doc, ids[4])))


def windows(doc, lib):
    from mindcanvas import shell
    from mindcanvas.eto import kit, toolbar, workspace
    from mindcanvas.viewport import overlay
    was = shell.is_on()
    shell.enable()
    try:
        check(toolbar.is_open() and workspace.current() is not None, "the toolbar and the panel open")
        ids = _house(doc, lib)
        doc.Objects.Select(ids[4], True)
        selection.touch()
        t = time.time()
        workspace.current().follow()
        say("     the panel followed the selection in {:.0f} ms".format(1000 * (time.time() - t)))
        t = time.time()
        overlay.refresh(doc)
        say("     handles and dimensions took {:.0f} ms".format(1000 * (time.time() - t)))
        check(len(overlay.state()["dims"]) == 2, "the view shows its two distances")
        check(overlay._flip_picture("normal", "flip_across", 34.0, 1.0) is not None, "the flip button is drawn as a picture")
        check(kit.font("body") is not None and not __import__("mindcanvas.theme", fromlist=["x"]).warnings, "the design file loads without warnings")
        workspace.current().show("styles")
        workspace.current().show("properties")
    finally:
        shell.disable()
    check(not toolbar.is_open() and workspace.current() is None, "MCUI off closes both")
    if was:
        shell.enable()


def run(doc):
    del FAILS[:]
    if doc.Path or docutil.object_count(doc):
        say("This test clears the model. Open a new, empty one first (nothing was touched).")
        return False
    t0 = time.time()
    engine.setup_document(doc)
    for part in (style_edits, dimensions, split_rooms_delete, windows):
        say("-- " + part.__name__.replace("_", " "))
        _clear(doc)
        try:
            part(doc, library.get())
        except Exception:
            FAILS.append(part.__name__)
            say("FAIL {} stopped:\n{}".format(part.__name__, traceback.format_exc()))
    _clear(doc)
    say("{} in {:.1f}s".format("ALL OK" if not FAILS else "{} FAILED: {}".format(len(FAILS), "; ".join(FAILS)), time.time() - t0))
    return not FAILS
