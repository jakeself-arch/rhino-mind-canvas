"""Drawing sets in Rhino itself. tests/offline/test_sheets.py checks the rules without Rhino.

Run it in a NEW, EMPTY file (it stops if there is anything in the model): _RunPythonScript, choose this file.

It builds a small house, makes the set, changes the model and the sheets, and checks what comes out: details and
scales, line weights, layers in the model views, only changed drawings drawn again, callouts that follow, marks,
hand edits and the check before printing. Every sheet is saved as a picture and all of them as one PDF, in the
folder the report names. The house and its set stay open to look at.

Undo needs the command line; docs/SHEETS.md has it as a step.
"""

import os
import sys
import tempfile
import time

import clr
import Rhino
import System

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mindcanvas import docutil, engine, library, units
from mindcanvas.openings import core
from mindcanvas.sheets import board, check, edit, refresh, setup, snapshot, store, watch

G = Rhino.Geometry
WALL, INSIDE = "Ext - 2x6 Wood, Fiber Cement", "Int - 2x4 Wood Partition"
WINDOW, DOOR, INNER = "Window - Casement", "Door - Hollow Metal", "Door - Wood Flush"
FAILS = []


def say(*a):
    print(" ".join(str(x) for x in a))


def ok(cond, label):
    say(("ok   " if cond else "FAIL ") + label)
    if not cond:
        FAILS.append(label)
    return bool(cond)


def house(doc, lib):
    """36' x 24', two floors, seven windows, three doors."""
    f = units.inch_scale(doc) * 12.0

    def wall(style, pts, z, h):
        crv = G.PolylineCurve([G.Point3d(x * f, y * f, z * f) for x, y in pts])
        return engine.create(doc, doc.Objects.FindId(doc.Objects.AddCurve(crv)), style, {"height": h * 12.0, "lod": "schematic"}, lib).driver_id
    ring = ((0, 0), (0, 24), (36, 24), (36, 0), (0, 0))         # west, north, east, south: a wall each, as MCDrawWall makes them
    out = []
    for z, h, holes in ((0, 9.0, (((WINDOW, 6),), ((WINDOW, 10), (WINDOW, 26)), ((WINDOW, 12),), ((DOOR, 16),))),
                        (10.0, 8.0, (((WINDOW, 12),), ((WINDOW, 16),), (), ((WINDOW, 6),)))):
        for i, side in enumerate(holes):
            w = wall(WALL, ring[i:i + 2], z, h)
            for t, at in side:
                core.create(doc, doc.Objects.FindId(w), t, {"station": at * 12.0}, None, lib)
            engine.build(doc, w, lib)
            out.append(w)
    p = wall(INSIDE, ((16, 0.6), (16, 23.4)), 0, 9.0)
    core.create(doc, doc.Objects.FindId(p), INNER, {"station": 6 * 12.0}, None, lib)
    engine.build(doc, p, lib)
    a = Rhino.DocObjects.ObjectAttributes()
    for z in (-1.0, 9.0, 18.0):
        doc.Objects.AddBox(G.Box(G.Plane.WorldXY, G.Interval(-0.5 * f, 36.5 * f), G.Interval(-0.5 * f, 24.5 * f), G.Interval(z * f, (z + 1.0) * f)), a)
    return out


def _bitmap(settings):
    """ViewCapture.CaptureToBitmap(ViewCaptureSettings). Called by name Python picks the other one, for a view."""
    for m in clr.GetClrType(Rhino.Display.ViewCapture).GetMethods():
        if m.Name == "CaptureToBitmap" and m.IsStatic:
            return m.Invoke(None, System.Array[System.Object]([settings]))


def pictures(doc, folder):
    pdf = Rhino.FileIO.FilePdf.Create()
    for p in store.read(doc).pages:
        s = Rhino.Display.ViewCaptureSettings(p.view, 150)
        s.OutputColor = Rhino.Display.ViewCaptureSettings.ColorMode.PrintColor
        bmp = _bitmap(s)
        if bmp is not None:
            bmp.Save(os.path.join(folder, p.sheet.number + ".png"))
            bmp.Dispose()
        s = Rhino.Display.ViewCaptureSettings(p.view, 300)
        s.OutputColor = Rhino.Display.ViewCaptureSettings.ColorMode.PrintColor
        pdf.AddPage(s)
    pdf.Write(os.path.join(folder, "set.pdf"))


def look(doc, book):
    """What Rhino made of it."""
    for e in book.entries.values():
        n = len(e.cells) if e.d.table else len(e.lines)
        ok(n > 0, "{}: {} {}".format(e.d.title, n, "cells" if e.d.table else "lines"))
        if e.d.kind in ("plan", "elevation", "section"):
            ok(len(set(weight(doc, o) for o in e.lines)) > 1, "{}: more than one line weight".format(e.d.title))
    ok(not doc.LayoutSpaceAnnotationScalingEnabled, "texts in the details print at their own size")
    lost = [e.d.title for e in book.entries.values() for o in list(e.lines) + list(e.symbols) + list(e.cells.values())
            if o.Attributes.Space != Rhino.DocObjects.ActiveSpace.ModelSpace]
    ok(not lost, "the drawings lie in the model, where their details look {}".format(sorted(set(lost)) or ""))
    away = []
    for e in book.entries.values():
        c, m = e.d.board_crop(), 0.01 * units.inch_scale(doc) * e.d.scale
        for o in e.lines:
            b = o.Geometry.GetBoundingBox(True)
            if b.Min.X < c[0] - m or b.Min.Y < c[1] - m or b.Max.X > c[2] + m or b.Max.Y > c[3] + m:
                away.append(e.d.title)
    ok(not away, "every line and fill lies on its own drawing {}".format(sorted(set(away)) or ""))
    for p in book.pages:
        for pl in p.sheet.placed:
            o, e = p.details[pl.detail], book.entries.get(pl.drawing)
            if e is None:
                continue
            r = store.detail_ratio(doc, o)
            ok(r is not None and abs(r / e.d.scale - 1.0) < 0.001, "{} on {}: scale 1:{:.2f}, drawn at 1:{:g}".format(
                e.d.title, p.sheet.number, r or 0.0, e.d.scale))
            ok(o.DetailGeometry.IsProjectionLocked, "{} on {}: the detail is locked".format(e.d.title, p.sheet.number))
    boards = [L for L in doc.Layers if not L.IsDeleted and L.FullPath.startswith(store.ROOT)]
    ok(boards, "the drawings have layers of their own ({})".format(len(boards)))
    for v in doc.Views.GetStandardRhinoViews():
        top = [L for L in boards if "::" not in L.FullPath]
        ok(all(not L.PerViewportIsVisible(v.ActiveViewport.Id) for L in top), "the {} view of the model doesn't show them".format(v.ActiveViewport.Name))
    texts = [o for e in book.entries.values() for o in list(e.cells.values()) + e.symbols if isinstance(o.Geometry, G.TextEntity)]
    bad = [board.plain(o) for o in texts if "##" in board.plain(o)]
    ok(not bad, "no text field is without a value {}".format(bad[:3] or ""))


def weight(doc, o):
    a = o.Attributes
    by_layer = a.PlotWeightSource == Rhino.DocObjects.ObjectPlotWeightSource.PlotWeightFromLayer
    return round(doc.Layers[a.LayerIndex].PlotWeight if by_layer else a.PlotWeight, 2)


def run(doc):
    del FAILS[:]
    if docutil.object_count(doc):
        say("This test needs a new, empty file. Nothing was changed.")
        return False
    engine.setup_document(doc)
    lib = library.get(force_reload=True)
    outer = house(doc, lib)
    f = units.inch_scale(doc) * 12.0

    t = time.time()
    made = setup.make(doc)
    say("Set of {} sheets, {} drawings: {:.1f} s".format(len(made.pages), len(made.drawings), time.time() - t))
    for n in made.notes:
        say("  note: " + n)
    ok(not made.report.failed, "every drawing worked {}".format(made.report.failed or ""))
    book = store.read(doc)
    say("  " + ", ".join("{} {}".format(p.sheet.number, p.sheet.title) for p in book.pages))
    look(doc, book)

    t = time.time()
    rep = refresh.run(doc)
    ok(not rep.drawn, "a refresh with nothing changed draws nothing ({:.1f} s) {}".format(time.time() - t, rep.drawn or ""))

    # a hand edit, then a change of the model on one side
    e = next(x for x in store.read(doc).entries.values() if x.d.title == "North elevation")
    note = Rhino.DocObjects.ObjectAttributes()
    note.LayerIndex = e.lines[0].Attributes.LayerIndex
    b = e.lines[0].Geometry.GetBoundingBox(True).Center
    mine = doc.Objects.Add(G.LineCurve(b, b + G.Vector3d(2 * f, f, 0)), note)
    tag = next((o for x in store.read(doc).entries.values() for o in x.symbols if store.text(o, store.KEY).startswith("tag|window")), None)
    at = None
    if ok(tag is not None, "windows have tags"):
        doc.Objects.Transform(tag.Id, G.Transform.Translation(f, f, 0), True)
        at = doc.Objects.FindId(tag.Id).Geometry.GetBoundingBox(True).Center
    south = outer[3]                    # the section that looks north cuts it away
    core.create(doc, doc.Objects.FindId(south), WINDOW, {"station": 28 * 12.0}, None, lib)
    engine.build(doc, south, lib)
    old = refresh.state_of(doc)
    say("  out of date: {} of {}".format(len([k for k in old.values() if k]), len(old)))
    t = time.time()
    rep = refresh.run(doc)
    say("Refresh after one new window: {:.1f} s, {}".format(time.time() - t, rep.text()))
    ok(rep.drawn, "the new window is drawn")
    ok(rep.same, "drawings that don't show it are left alone")
    ok(doc.Objects.FindId(mine) is not None and not doc.Objects.FindId(mine).IsDeleted, "a line drawn by hand on a drawing stays")
    if at is not None:
        now = doc.Objects.FindId(tag.Id)
        ok(now is not None and now.Geometry.GetBoundingBox(True).Center.DistanceTo(at) < 0.02 * f, "a tag moved by hand stays where it was put")

    # sheet numbers and callouts
    p = next(x for x in store.read(doc).pages if x.sheet.number.startswith("A-3"))
    p.view.PageName = "A-309 Building sections"
    refresh.relink(doc)
    says = [o.Attributes.GetUserString("Sheet") for x in store.read(doc).entries.values() for o in x.symbols]
    ok(any("A-309" in str(s) for s in says), "callouts say the new sheet number")
    edit.renumber(doc)
    ok(any(x.sheet.number == "A-301" for x in store.read(doc).pages), "renumbering brings A-301 back")

    # marks
    facts = refresh.Facts(doc)
    kind = facts.kinds["door"]
    item = facts.items["door"][0]
    edit.set_mark(doc, facts, kind, item, "D7")
    refresh.run(doc, only=[])
    sched = next(x for x in store.read(doc).entries.values() if x.d.title.lower().startswith("door"))
    ok("D7" in [board.plain(o) for o in sched.cells.values() if isinstance(o.Geometry, G.TextEntity)], "a typed mark is in the door schedule")

    # a sheet that Undo closed and Redo forgot (Undo itself needs the command line)
    p = next(x for x in store.read(doc).pages if x.sheet.number == "A-101")
    name, count = p.view.PageName, len(store.read(doc).pages)
    store.note_undone(doc, [p.view])
    with watch.quiet():
        p.view.Close()
    ok(len(store.read(doc).pages) == count - 1, "a closed layout is gone")
    rep = refresh.run(doc, only=[])
    b = store.read(doc)
    back = [x for x in b.pages if x.view.PageName == name]
    ok(len(back) == 1 and len(b.pages) == count and rep.back == [name], "it comes back once {}".format(rep.notes or ""))
    if back:
        ok(len(back[0].sheet.placed) == len(p.sheet.placed) and back[0].symbols, "with its drawing, title and title block")
        for pl in back[0].sheet.placed:
            ok(abs(pl.scale / b.entries[pl.drawing].d.scale - 1.0) < 0.001, "at its scale")

    issues = check.run(snapshot.take(doc))
    for i in issues:
        say("  {}: {}".format(i.level, i.message))
    ok(not [i for i in issues if i.level == check.STOP], "the check before printing finds nothing that has to be fixed")

    folder = tempfile.mkdtemp(prefix="mind_canvas_sheets_")
    try:
        pictures(doc, folder)
        say("Pictures and set.pdf are in " + folder)
    except Exception as ex:
        ok(False, "saving pictures and a PDF: {}".format(ex))
    watch.enable()
    doc.Views.Redraw()
    say("ALL GOOD" if not FAILS else "{} PROBLEM(S): {}".format(len(FAILS), "; ".join(FAILS)))
    return not FAILS


if __name__ == "__main__":
    run(Rhino.RhinoDoc.ActiveDoc)
