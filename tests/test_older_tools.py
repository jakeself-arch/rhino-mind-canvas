"""Floors, roofs, curtain walls and stairs in Rhino. Run it in a NEW, EMPTY file (it stops if there is anything in the
model):

    _RunPythonScript, choose this file

It builds the 100 assemblies that tests/offline/golden holds a record of and compares what Rhino made with that record:
closed solids, their box, and the number, volume, length and area of every kind of piece. Then it drags every handle of a
floor, two roofs, three stairs and a curtain wall with a door, checks that what is built is what showed, and that a change
that can't be built leaves everything as it was. It times the previews, and checks which of their lines are hidden. The report goes to the command history and to
older_tools_test.log in the plugin folder.
"""

import json
import os
import runpy
import sys
import time

import Rhino

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mindcanvas import docutil, engine, grouping, library, meta, pathlines, units
from mindcanvas.openings import core
from mindcanvas.roofs import lines as rooflines
from mindcanvas.viewport import curtain, overlay, shapes, stairs

G = Rhino.Geometry
LOG = os.path.join(ROOT, "older_tools_test.log")
CASES = os.path.join(HERE, "offline", "assembly_cases.py")
GOLDEN = os.path.join(HERE, "offline", "golden")
SLOW_MS = 25.0          # a preview slower than this can't keep up with the mouse
FACETS = "arcs are facets here"         # the stand-in's, when this runs outside Rhino
problems = []


def say(msg):
    Rhino.RhinoApp.WriteLine(msg)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(msg + "\n")


def bad(msg):
    problems.append(msg)
    say("  PROBLEM: " + msg)


def curve(doc, line, closed):
    f = units.inch_scale(doc) * 12.0
    if hasattr(line, "cx"):
        import math
        at = [math.radians(line.start + line.turn * line.sweep * k) for k in (0.0, 0.5, 1.0)]
        p = [G.Point3d((line.cx + line.r * math.cos(a)) * f, (line.cy + line.r * math.sin(a)) * f, 0) for a in at]
        if line.sweep >= 360:
            c = G.ArcCurve(G.Circle(G.Point3d(line.cx * f, line.cy * f, 0), line.r * f))
            if line.turn < 0:
                c.Reverse()
            return c
        return G.ArcCurve(G.Arc(p[0], p[1], p[2]))
    pts = [G.Point3d(x * f, y * f, 0) for x, y in line]
    return G.PolylineCurve(pts + [pts[0]] if closed else pts)


def place(doc, lib, kind, name, line, prm, closed=False):
    """(driver id, BuildResult)."""
    i = doc.Objects.AddCurve(curve(doc, line, closed))
    meta.write_driver(doc, doc.Objects.FindId(i), kind, name, prm)            # engine.create would add its own defaults
    return i, engine.build(doc, i, lib)


def gone(doc, i):
    core_ids = [o.Id for o in core.hosted(doc, i)]
    engine.delete_parts(doc, i)
    for x in core_ids + [i]:
        doc.Objects.Delete(doc.Objects.FindId(x), True)


def pieces(doc, i):
    """[(object, solid)], blocks as the solids in them."""
    out = []
    for o in meta.parts_of(doc, i):
        if isinstance(o, Rhino.DocObjects.InstanceObject):
            for q in o.InstanceDefinition.GetObjects():
                g = q.Geometry.Duplicate()
                g.Transform(o.InstanceXform)
                out.append((o, g))
        else:
            out.append((o, o.Geometry))
    return out


def solid(g):
    if isinstance(g, G.Mesh):
        return g.IsValid and g.IsClosed
    return g.IsValid and (g.ToBrep() if isinstance(g, G.Extrusion) else g).IsSolid


def box(doc, polys):
    """[x0, y0, z0, x1, y1, z1] in feet of lists of points."""
    f = units.inch_scale(doc) * 12.0
    ps = [p for poly in polys for p in poly]
    return [fn(getattr(p, a) for p in ps) / f for fn in (min, max) for a in "XYZ"]


def corners(solids):
    return [[b.Min, b.Max] for b in (g.GetBoundingBox(True) for _, g in solids)]


def apart(a, b):
    return max(abs(x - y) for x, y in zip(a, b)) * 12.0


def tally(doc, i, solids):
    """As in tests/offline/partsdoc.Built.tally."""
    s3, out = units.inch_scale(doc) ** 3, {}
    row = lambda o: out.setdefault("{} | {}".format(meta.get(o, meta.ROLE), meta.get(o, meta.MATERIAL)), [0, 0.0, 0.0, 0.0])
    num = lambda o, k: json.loads(meta.get(o, meta.EXTRA_PREFIX + k) or "0")
    for o, g in solids:
        r = row(o)
        r[0] += 1
        mp = G.VolumeMassProperties.Compute(g)
        r[1] += abs(mp.Volume) / s3 if mp is not None else 0.0
    for o in meta.parts_of(doc, i):
        r = row(o)
        members = num(o, "members")
        r[2] += sum(n * L for _, L, n in members) if members else num(o, "length")
        r[3] += num(o, "area")
    return out


def compare(doc, i, was, loose):
    """What is different from the record, in words. loose: a curved stair, which the record has with straight facets."""
    solids = pieces(doc, i)
    out = ["a {} is not a closed solid".format(meta.get(o, meta.ROLE)) for o, g in solids if not solid(g)][:3]
    d = apart(box(doc, corners(solids)), was["box"])
    if d > (1.0 if loose else 0.03):
        out.append("its box is {:.2f}\" off".format(d))
    now = tally(doc, i, solids)
    for k in sorted(set(now) | set(was["tally"])):
        a, b = was["tally"].get(k), now.get(k)
        if a is None or b is None:
            out.append("{}: {}".format(k, "missing" if b is None else "not in the record"))
            continue
        for what, x, y, off in zip(("pieces", "cubic inches", "inches long", "square inches"), a, b, (0, 0.02 if loose else 0.002, 0.001, 0.001)):
            if abs(x - y) > max(off * abs(x), 0 if what == "pieces" else 0.1):
                out.append("{}: {:.2f} {}, was {:.2f}".format(k, y, what, x))
    return out


def recorded(doc, lib, cases):
    for group, fn in cases["ALL"].items():
        with open(os.path.join(GOLDEN, group + ".json")) as f:
            was = json.load(f)
        n, objects, first, again, slow = 0, 0, 0.0, 0.0, ("", 0.0)
        for case, (kind, name, line, prm, closed) in fn().items():
            try:
                i, r = place(doc, lib, kind, name, line, prm, closed)
            except Exception as ex:
                bad("{} / {}: {}".format(group, case, ex))
                continue
            diff = compare(doc, i, was[case], kind == "stair" and hasattr(line, "cx"))
            for d in diff[:4]:
                bad("{} / {}: {}".format(group, case, d))
            left = [w for w in r.warnings if "left out" in w or "could not" in w and FACETS not in w]
            for w in left[:2]:
                bad("{} / {}: {}".format(group, case, w))
            two = engine.build(doc, i, lib)
            n, objects, first, again = n + 1, objects + len(meta.parts_of(doc, i)), first + r.seconds, again + two.seconds
            slow = max(slow, (case, r.seconds), key=lambda c: c[1])
            gone(doc, i)
        say("{}: {} built, {} objects, {:.3f} s each, {:.3f} s when the model has its blocks. Slowest: {}, {:.2f} s".format(
            group.replace("_", " "), n, objects, first / max(n, 1), again / max(n, 1), slow[0], slow[1]))


# -- handles ----------------------------------------------------------------------------------------------------------------
def drags(doc, lib, label, i):
    """Every handle: what is built is what showed."""
    s, times = units.inch_scale(doc), []
    find = lambda: doc.Objects.FindId(i)
    first = shapes.BUILDERS[meta.get(find(), meta.TYPE)](doc, lib, find())
    for key in [h.key for h in first.handles]:
        sh = shapes.shape_of(doc, lib, find())
        h = sh.handle(key) if sh is not None else None
        if h is None:                                   # a leg or a line that isn't there any more
            continue
        h.at(0.0, False)
        t0 = time.time()
        for k in range(5):
            drag = h.at(0.0 if h.click else (3.0 + k) * s, False)
        times.append((time.time() - t0) * 200.0)
        if not drag.changes:
            bad("{}: the {} handle doesn't do anything: {}".format(label, key, drag.text))
            continue
        old = apart(box(doc, corners(pieces(doc, i))), box(doc, sh.outline))
        try:
            overlay.apply(doc, i, drag.changes, h.label)
        except Exception as ex:
            bad("{}: {}: {}".format(label, key, ex))
            continue
        now = shapes.shape_of(doc, lib, find())
        if now is None or apart(box(doc, now.outline), box(doc, drag.ghost)) > 0.1:
            bad("{}: {} isn't built the way it showed".format(label, key))
        elif apart(box(doc, corners(pieces(doc, i))), box(doc, now.outline)) > old + 1.0:
            bad("{}: after {} its pieces aren't where its lines are".format(label, key))
    say("{}: {} handles, {:.1f} ms a move of the mouse".format(label, len(first.handles), sum(times) / max(len(times), 1)))
    if times and max(times) > SLOW_MS:
        bad("{}: a handle takes {:.0f} ms a move".format(label, max(times)))


def refuses(doc, lib, label, i, changes):
    find = lambda: doc.Objects.FindId(i)
    look = lambda: (json.dumps(meta.params(find()), sort_keys=True), round(find().Geometry.GetLength(), 6), len(meta.parts_of(doc, i)))
    was = look()
    for c in changes:
        try:
            engine.update_params(doc, find(), c, lib)
            bad("{}: {} was built".format(label, c))
        except Exception:
            pass
        if look() != was:
            bad("{}: {} left something behind".format(label, c))
            return


def handles(doc, lib, cases):
    box_, ell = cases["BOX"], cases["ELL"]
    todo = [("Floor", "floor", "Floor - 2x10 Wood Joists, Plywood", ell, {}, True, [{"edge": [0, -300.0]}, {"reference": "nowhere"}]),
            ("Gable roof", "roof", cases["SHINGLE"], box_, {"base_offset": 108}, True, [{"edge": [0, -300.0]}, {"shape": "dome"}]),
            ("Shed roof", "roof", cases["SHED"], box_, {"base_offset": 108}, True, [{"edge": [1, -400.0]}]),
            ("Straight stair", "stair", "Stair - Concrete", [(0, 0), (15, 0)], {"height": 120, "width": 42}, False, [{"reach": [0, -500]}, {"style": "glass"}]),
            ("L stair", "stair", "Stair - Open Wood Treads", [(0, 0), (16, 0), (16, 9)], {"height": 120, "width": 42, "side": "right", "landings": [70]},
             False, [{"width": 400}]),
            ("Curved stair", "stair", "Stair - Concrete", cases["Arc"](0, 0, 12, 0, 90, 1), {"height": 120, "width": 42, "side": "right"}, False, [{"width": 200}]),
            ("Curtain wall", "curtain_wall", "CW - Captured, Aluminum 2-1/2 x 6", [(0, 0), (20, 0)], {"height": 160, "transoms": [36]}, False,
             [{"spacing": 0}, {"reach": [0, -900]}, {"move_line": [0, 5]}])]
    for label, kind, name, line, prm, closed, wrong in todo:
        i, r = place(doc, lib, kind, name, line, prm, closed)
        refuses(doc, lib, label, i, wrong)
        drags(doc, lib, label, i)
        gone(doc, i)
    # a door stays in its bay
    i, r = place(doc, lib, "curtain_wall", "CW - Captured, Aluminum 2-1/2 x 6", [(0, 0), (20, 0)], {"height": 120})
    doors = [n for n in core.type_names(lib, "door") if "Aluminum" in n]
    op, _ = engine.add_opening(doc, doc.Objects.FindId(i), doors[0], {"station": 90.0}, None, lib)
    oid = op.Id
    overlay.apply(doc, i, shapes.shape_of(doc, lib, doc.Objects.FindId(i)).handle("line1").at(25 * units.inch_scale(doc), False).changes)
    st = float(meta.params(doc.Objects.FindId(oid)).get("station", 0))
    if abs(st - 102.5) > 0.6:
        bad("the door of a curtain wall is at {:.1f}\" and not in the middle of its bay (102.5\")".format(st))
    gone(doc, i)


def lines(doc, lib, cases):
    """The outline of a floor or roof and the line of a stair are hidden and go with their parts; a curved one shows and stays."""
    on = pathlines.is_on()
    pathlines.enable(doc)
    box_, circle = cases["BOX"], cases["Arc"](0, 0, 9, 0, 360, 1)
    floor, stair = "Floor - 2x10 Wood Joists, Plywood", "Stair - Concrete"
    for label, kind, name, line, prm, closed, hidden in (
            ("floor", "floor", floor, box_, {}, True, True), ("roof", "roof", cases["SHINGLE"], box_, {"base_offset": 108}, True, True),
            ("stair", "stair", stair, [(0, 0), (15, 0)], {"height": 120, "width": 42}, False, True), ("round floor", "floor", floor, circle, {}, False, False)):
        i, r = place(doc, lib, kind, name, line, prm, closed)
        together = set(grouping.groups_in(doc.Objects.FindId(i).Attributes)) & set(grouping.groups_in(meta.parts_of(doc, i)[0].Attributes))
        if pathlines.is_hidden(i) != hidden or bool(together) != hidden:
            bad("the line of a {} is {}".format(label, "still drawn" if hidden else "hidden, and nothing else can change its shape"))
        engine.delete_parts(doc, i)
        engine.release(doc, i, lib)
        o = doc.Objects.FindId(i)
        left = o is not None and not o.IsDeleted
        if left == hidden:
            bad("deleting a {} {}".format(label, "leaves its line" if left else "takes a line that shows"))
        if left:
            doc.Objects.Delete(o, True)
    if not on:
        pathlines.disable()


def previews(doc, lib, cases):
    f, tol = units.inch_scale(doc) * 12.0, doc.ModelAbsoluteTolerance
    L = curve(doc, [(0, 0), (16, 0), (16, 9)], False)
    wide = curve(doc, [(0, 0), (60, 0), (60, 40)], False)
    ell = [(x * f, y * f) for x, y in cases["ELL"]]
    for label, fn in (("stair", lambda: stairs.look(doc, lib, L, "Stair - Concrete", {"height": 120, "width": 42, "side": "right"})[0]),
                      ("curtain wall, 100 feet", lambda: curtain.look(doc, lib, wide, "CW - Captured, Aluminum 2-1/2 x 6", {"height": 160})[0]),
                      ("roof", lambda: rooflines.of_style(lib, cases["SHINGLE"], {}, ell, 9 * f, units.inch_scale(doc), tol).lines())):
        t0 = time.time()
        for _ in range(10):
            got = fn()
        ms = (time.time() - t0) * 100.0
        say("Preview of a {} being drawn: {:.1f} ms".format(label, ms))
        if not got:
            bad("no preview of a {}".format(label))
        if ms > SLOW_MS:
            bad("the preview of a {} takes {:.0f} ms".format(label, ms))


def run(doc):
    del problems[:]
    if docutil.object_count(doc):
        Rhino.RhinoApp.WriteLine("This test needs a new, empty file. Nothing was changed.")
        return False
    if os.path.exists(LOG):
        os.remove(LOG)
    engine.setup_document(doc)
    lib = library.get(force_reload=True)
    cases = runpy.run_path(CASES)
    say("Floors, roofs, curtain walls and stairs, Rhino {}".format(Rhino.RhinoApp.Version))
    t0 = time.time()
    recorded(doc, lib, cases)
    previews(doc, lib, cases)
    handles(doc, lib, cases)
    lines(doc, lib, cases)
    doc.Views.Redraw()
    say("{} in {:.0f} s. Report: {}".format("ALL GOOD" if not problems else "{} PROBLEM(S)".format(len(problems)), time.time() - t0, LOG))
    return not problems


if __name__ == "__main__":
    run(Rhino.RhinoDoc.ActiveDoc)
