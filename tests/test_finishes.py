"""Siding and trim in Rhino. Run it in a NEW, EMPTY file (it stops if there is anything in the model):

    _RunPythonScript, choose this file

or from the development tools: runpy.run_path(ROOT + r"\\tests\\test_finishes.py")["run"](__rhino_doc__).

It builds a small gabled house, with a partition, a door and windows, puts every siding pattern and trim style
on it, checks that each piece is closed and fits, takes edits back, and times it all. It leaves three houses
standing in different styles to look at. The report goes to the command history and to finishes_test.log in
the plugin folder.
"""

import os
import sys
import time

import Rhino

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mindcanvas import docutil, engine, library, meta, units
from mindcanvas.finishes import build, edit, styles
from mindcanvas.openings import core

G = Rhino.Geometry
LOG = os.path.join(ROOT, "finishes_test.log")
WOOD, PART = "Ext - 2x6 Wood, Fiber Cement", "Int - 2x4 Wood Partition"
ROOF = "Roof - Asphalt Shingle / 2x8 Rafters, Vented Attic"
H = 109.0
problems = []


def say(msg):
    Rhino.RhinoApp.WriteLine(msg)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(msg + "\n")


def bad(msg):
    problems.append(msg)
    say("  PROBLEM: " + msg)


def house(doc, lib, x0, L=28.0, D=18.0):
    """Four walls, a partition, openings and a gable roof, x0 feet to the right. Returns the wall ids."""
    s = units.inch_scale(doc) * 12.0
    P = lambda x, y, z=0.0: G.Point3d((x0 + x) * s, y * s, z * s)

    def wall(a, b, asm):
        i = doc.Objects.AddCurve(G.LineCurve(P(*a), P(*b)))
        engine.create(doc, doc.Objects.FindId(i), asm, {"height": H, "reference": "core_exterior"}, lib)
        return str(i)

    ids = [wall((0, 0), (0, D), WOOD), wall((0, D), (L, D), WOOD), wall((L, D), (L, 0), WOOD), wall((L, 0), (0, 0), WOOD)]
    part = wall((12, 0.2), (12, D - 0.2), PART)
    for w, kind, at in ((3, "Window - Casement", 60), (3, "Door - Wood Flush", 150), (3, "Window - Fixed", 270),
                        (2, "Window - Casement", 60), (2, "Window - Casement", 156), (1, "Window - Double Hung", 100)):
        engine.add_opening(doc, doc.Objects.FindId(doc_id(ids[w])), kind, {"station": at}, None, lib)
    engine.add_opening(doc, doc.Objects.FindId(doc_id(part)), "Door - Wood Flush", {"station": 70}, None, lib)
    pts = [P(0, 0), P(0, D), P(L, D), P(L, 0), P(0, 0)]              # the plate line
    i = doc.Objects.AddCurve(G.PolylineCurve(pts))
    engine.create(doc, doc.Objects.FindId(i), ROOF, {"base_offset": H, "shape": "gable", "ridge": "long", "pitch": 7}, lib)
    return ids, part


def doc_id(i):
    import System
    return System.Guid(str(i))


def check(doc, wall_id, name):
    """Every siding / trim part of a wall is closed and has a volume; returns how many and their faces."""
    n = faces = 0
    for o in meta.parts_of(doc, wall_id):
        t = meta.get(o, meta.EXTRA_PREFIX + build.TAG)
        if not t:
            continue
        g = o.Geometry
        n += 1
        if isinstance(g, G.Mesh):
            faces += g.Faces.Count
            ok = g.IsValid and g.IsClosed
            if t.startswith("trimset"):
                bad("{}: a trim piece ({}) stayed a mesh".format(name, meta.get(o, meta.EXTRA_PREFIX + "profile")))
        else:
            faces += g.Faces.Count
            ok = g.IsValid and g.IsSolid
        if not ok:
            bad("{}: a {} piece is not closed".format(name, t.split("|")[0]))
    return n, faces


def run(doc, log=None):
    global LOG
    LOG = log or LOG
    del problems[:]
    if docutil.object_count(doc):
        Rhino.RhinoApp.WriteLine("This test needs a new, empty file. Nothing was changed.")
        return False
    if os.path.exists(LOG):
        os.remove(LOG)
    engine.setup_document(doc)
    lib = library.get(force_reload=True)
    say("Siding and trim test, Rhino {}".format(Rhino.RhinoApp.Version))
    t0 = time.time()
    walls, part = house(doc, lib, 0.0)
    say("House built in {:.1f} s".format(time.time() - t0))
    out = [(w, "exterior") for w in walls]
    inside = [(w, "interior") for w in walls] + [(part, "exterior"), (part, "interior")]

    slow = 0.0
    for type_ in ("siding", "trim"):
        for name in styles.names(lib, type_):
            rec = styles.record(lib, name)
            tg = out if styles.default_face(rec) == "exterior" else inside
            try:
                r = edit.apply(doc, lib, tg, name)
            except Exception as ex:
                bad("{}: {}".format(name, ex))
                continue
            n = f = 0
            for w in sorted(set(i for i, _ in tg)):
                a, b = check(doc, doc_id(w), name)
                n, f = n + a, f + b
            slow = max(slow, r.seconds)
            say("{:34s} {:5.2f} s  {:4d} pieces  {:6d} faces  {} walls rebuilt{}".format(
                name, r.seconds, n, f, r.rebuilt, "  " + "; ".join(r.warnings) if r.warnings else ""))
    say("Slowest style change on the whole house: {:.2f} s".format(slow))

    # the siding reaches up into the gable
    edit.apply(doc, lib, out, "Lap - Bevel 6 in")
    s = units.inch_scale(doc)
    for w in (walls[0], walls[2]):
        top = max(o.Geometry.GetBoundingBox(True).Max.Z for o in meta.parts_of(doc, doc_id(w))
                  if (meta.get(o, meta.EXTRA_PREFIX + build.TAG) or "").startswith("siding")) / s
        if top < H + 36:
            bad("the siding stops at {:.1f} in. on a gable wall".format(top))
    # edit a style once: every wall follows; then Reset
    before = styles.raw(doc)
    r = edit.restyle(doc, lib, "Lap - Bevel 6 in", styles.edited(styles.record(lib, "Lap - Bevel 6 in"), {"board": "3-1/2"}))
    if r.walls != 4:
        bad("an edited style reached {} walls of 4".format(r.walls))
    edit.reset(doc, lib, "Lap - Bevel 6 in")
    if styles.raw(doc) != before:
        bad("Reset left something behind")
    # moving a window rebuilds the siding around it
    op = core.hosted(doc, doc_id(walls[3]))[0]
    engine.update_opening(doc, op, {"width": 60}, None, lib)
    check(doc, doc_id(walls[3]), "after widening a window")

    # three to look at
    edit.apply(doc, lib, out, "Lap - Bevel 6 in")
    edit.apply(doc, lib, out, "Shingles 16 in", H)
    edit.apply(doc, lib, out, "Exterior - Flat 5/4")
    edit.apply(doc, lib, inside, "Craftsman")
    for x, side, trim, inner in ((45.0, "Vertical Shiplap 1x6", "Exterior - Steel Surround", "Kerf Line"),
                                 (90.0, "Board and Batten 1x10", "Exterior - Kerf Line", "Steel Angle")):
        ws, p = house(doc, lib, x)
        o = [(w, "exterior") for w in ws]
        edit.apply(doc, lib, o, side)
        edit.apply(doc, lib, o, trim)
        edit.apply(doc, lib, [(w, "interior") for w in ws] + [(p, "exterior"), (p, "interior")], inner)
        for w in ws + [p]:
            check(doc, doc_id(w), side)
    doc.Views.Redraw()
    say("{} in {:.0f} s. Report: {}".format("ALL GOOD" if not problems else "{} PROBLEM(S)".format(len(problems)), time.time() - t0, LOG))
    return not problems


if __name__ == "__main__":
    run(Rhino.RhinoDoc.ActiveDoc)
