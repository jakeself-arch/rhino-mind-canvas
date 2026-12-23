"""Walls with several wall types in Rhino. Run it in a NEW, EMPTY file (it stops if there is anything in the model):

    _RunPythonScript, choose this file

It builds house corners with a stone, brick, concrete or earth base whose top steps along the wall, with windows across
the line, and checks at a few thousand places that the wall holds exactly one thing there, the right one, and nothing
where a window is. It makes the edits MCZones makes, checks that a refused edit leaves the wall as it was, compares the
time of a wall with and without a base, and leaves two corners standing to look at. The report goes to the command
history and to zones_test.log in the plugin folder.
"""

import os
import random
import sys
import time

import Rhino

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mindcanvas import docutil, engine, library, meta, units
from mindcanvas.zones import edit, model

G = Rhino.Geometry
LOG = os.path.join(ROOT, "zones_test.log")
WOOD, STONE = "Ext - 2x6 Wood, Fiber Cement", "Ext - Limestone Veneer / 2x6 Wood"
BRICK, EARTH, CONCRETE = "Ext - Brick Veneer / 2x6 Wood", 'Ext - Rammed Earth, 18" Solid', 'Ext - Concrete, 10"'
PART = "Int - 2x4 Wood Partition"
H = 108.0
CORNER = ((0, 11), (0, 0), (-14, 0))          # feet; the outside is on the left of the line
STEPS = [[0, 54], [180, 30]]
OPEN = ((60, 40, 40, 54), (236, 60, 60, 20))  # station, width, height, sill: on the line, and across it
SIDING = {"component": "siding", "name": "Siding (exterior)", "options": {"style": "Board and Batten 1x10", "face": "exterior"}}
problems = []


def say(msg):
    Rhino.RhinoApp.WriteLine(msg)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(msg + "\n")


def bad(msg):
    problems.append(msg)
    say("  PROBLEM: " + msg)


def closed(g):
    if isinstance(g, G.Mesh):
        return g.IsValid and g.IsClosed
    return g.IsValid and (g.ToBrep() if isinstance(g, G.Extrusion) else g).IsSolid


def strip(o):
    """A light head joint: only its front is there, open on purpose (components/brickmesh.py)."""
    return meta.get(o, meta.ROLE) == "mortar_head" and bool(meta.get(o, meta.EXTRA_PREFIX + "depth"))


def holds(g, p, tol):
    if isinstance(g, G.Mesh):
        # many bricks in one mesh: a ray along an edge between two can miscount, so places close by have to agree
        return all(g.IsPointInside(G.Point3d(p.X + a * tol, p.Y + b * tol, p.Z + c * tol), tol, True)
                   for a, b, c in ((0, 0, 0), (1.3, 2.1, -1.7), (-2.3, 0.9, 1.1)))
    return (g.ToBrep() if isinstance(g, G.Extrusion) else g).IsPointInside(p, tol, True)


def wall(doc, lib, pts, zones, openings=(), style=WOOD, x0=0.0, height=H, **prm):
    """(driver id, seconds of the last build). pts in feet."""
    f = units.inch_scale(doc) * 12.0
    c = G.PolylineCurve([G.Point3d((x0 + x) * f, y * f, 0) for x, y in pts])
    i = doc.Objects.AddCurve(c)
    p = dict(prm, height=height, reference="core_exterior", lod="detail")
    if zones:
        p["zones"] = zones
    r = engine.create(doc, doc.Objects.FindId(i), style, p, lib)
    for st, w, h, sill in openings:
        _, r = engine.add_opening(doc, doc.Objects.FindId(i), "Window - Fixed", {"station": st, "width": w, "height": h, "sill": sill}, None, lib)
    for m in r.warnings:
        say("    note: " + m)
    return i, r.seconds


def solids(doc, wid):
    """[(object, geometry, box)] of a wall's parts, blocks as the solids in them."""
    out = []
    for o in meta.parts_of(doc, wid):
        gs = [o.Geometry]
        if isinstance(o, Rhino.DocObjects.InstanceObject):
            gs = []
            for q in o.InstanceDefinition.GetObjects():
                g = q.Geometry.Duplicate()
                g.Transform(o.InstanceXform)
                gs.append(g)
        out += [(o, g, g.GetBoundingBox(True)) for g in gs]
    return out


def at(rows, p, tol):
    return [o for o, g, b in rows if b.Contains(p) and not strip(o) and holds(g, p, tol)]


def check(doc, lib, wid, label, n=700):
    """Closed parts; one thing at a place, and none where a window is; the base up to the line and not above it."""
    rows = solids(doc, wid)
    for o, g, b in rows:
        if not strip(o) and not closed(g):
            bad("{}: a {} ({}) is not closed".format(label, meta.get(o, meta.ROLE), doc.Layers[o.Attributes.LayerIndex].Name))
    s, tol = units.inch_scale(doc), doc.ModelAbsoluteTolerance
    w = edit.Wall(doc, lib, doc.Objects.FindId(wid))
    crv = w.info.curve
    L = crv.GetLength()
    rnd = random.Random(5)
    lo, hi = w.info.y_int - 0.5 * s, max([w.info.y_ext] + [w._ext(z) for z in w.raw]) + 0.5 * s
    twice, filled = [], 0
    ops = w.openings()
    for _ in range(n):
        ok, t = crv.LengthParameter(rnd.uniform(s, L - s))
        p, v = crv.PointAt(t), crv.TangentAt(t)
        d, z = rnd.uniform(lo, hi), rnd.uniform(1.0, H - 4)
        q = G.Point3d(p.X - v.Y * d, p.Y + v.X * d, w.base + z * s)
        got = at(rows, q, 4 * tol)
        if sum(meta.get(o, meta.EXTRA_PREFIX + "opening") is None for o in got) > 1:      # a window's own parts touch
            twice.append("{} at {:.1f}, {:.1f} in. up, {:.2f} out".format("/".join(sorted(str(meta.get(o, meta.ROLE)) for o in got)), w.station(q), z, d / s))
        filled += bool(got)
        st = w.station(q)
        for a, wd, sill, h, door in ops:
            inside = abs(st - a) < 0.5 * wd - 4 and sill + 4 < z < sill + h - 4
            if inside and any(meta.get(o, meta.EXTRA_PREFIX + "opening") is None for o in got):
                bad("{}: a {} is in the window at {:.0f}, {:.0f} in. up".format(label, meta.get(got[0], meta.ROLE), st, z))
    if twice:
        bad("{}: {} of {} places hold two things ({})".format(label, len(twice), n, ", ".join(sorted(set(twice))[:3])))
    if filled < 0.3 * n:
        bad("{}: the wall is mostly empty ({} of {} places)".format(label, filled, n))
    for i, z in enumerate(w.raw):
        mine = [b.Max.Z for o, g, b in rows if meta.get(o, meta.EXTRA_PREFIX + "zone") == z["style"]]
        top = max(v for _, v in model.Line(z["line"]).steps) * s + w.base
        if not mine:
            bad("{}: nothing of {} was built".format(label, z["style"]))
        elif max(mine) > top + 0.75 * s:
            bad("{}: {} reaches {:.1f} in. above its line".format(label, z["style"], (max(mine) - top) / s))
    return len(rows)


def edits(doc, lib):
    """What MCZones does, one after the other, on one wall."""
    wid, _ = wall(doc, lib, ((0, 0), (24, 0)), None, ((144, 48, 48, 30),))
    W = lambda: edit.Wall(doc, lib, doc.Objects.FindId(wid))
    parts = lambda: sorted(str(o.Id) for o in meta.parts_of(doc, wid))
    w = W()
    raw, i = model.add([], STONE, 24.0, w.height)
    edit.commit(w, raw)
    if [round(v) for v in W().heights(10)] != [24]:
        bad("split: the line is at {}".format(W().heights(10)))
    w = W()
    edit.commit(w, model.step(w.raw, 0, 60, 120, 48.0, w.length, w.height))
    w = W()
    if [round(w.heights(st)[0]) for st in (30, 90, 200)] != [24, 48, 24]:
        bad("step: {}".format(w.raw))
    check(doc, lib, wid, "after a step", 300)
    edit.commit(w, model.change(w.raw, 0, style=BRICK, joint="gap", align="exterior"))
    check(doc, lib, wid, "brick with a shadow gap", 300)
    was, before = parts(), W().raw
    try:
        edit.commit(W(), [{"style": "No such wall", "line": 24}])
        bad("a wall style that doesn't exist was taken")
    except model.ZoneError:
        pass
    if parts() != was or W().raw != before:
        bad("a refused edit changed the wall")
    w = W()
    edit.commit(w, model.move(w.raw, 0, 90, 36.0, w.length, w.height, all_=True))
    w = W()
    if [round(w.heights(st)[0]) for st in (30, 90, 200)] != [12, 36, 12]:
        bad("moving a line with its steps: {}".format(w.raw))
    edit.commit(w, model.step(w.raw, 0, 0.0, w.length, 30.0, w.length, w.height))
    name = edit.save_style(W())
    other, _ = wall(doc, lib, ((0, -20), (10, -20)), None, (), name)
    if len(edit.Wall(doc, lib, doc.Objects.FindId(other)).raw) != 1:
        bad("a wall drawn with a saved style has no base")
    check(doc, lib, other, "a saved style on another wall", 300)
    edit.commit(W(), [])
    if W().raw or any(meta.get(o, meta.EXTRA_PREFIX + "zone") == BRICK for o in meta.parts_of(doc, wid)):
        bad("the line was taken out and the base is still there")
    check(doc, lib, wid, "one style again", 300)


def views(doc):
    return [v for v in doc.Views.GetStandardRhinoViews()]


def picking(doc, lib):
    """What a click of MCZones finds in the views that are open: from above anywhere on a wall, else on its face. Then a
    base for two walls as one step."""
    from mindcanvas.cmd import zones
    a, _ = wall(doc, lib, ((0, 0), (24, 0)), None, ())
    b, _ = wall(doc, lib, ((0, 20), (24, 20)), None, ())
    s = units.inch_scale(doc)
    walls = zones.Walls(doc, lib)
    if walls.bad or len(walls.rows) != 2:
        bad("MCZones reads {} of 2 walls".format(len(walls.rows)))
    seen = 0
    for v in views(doc):
        vp = v.ActiveViewport
        if vp.Name not in ("Top", "Perspective"):
            continue
        vp.ZoomExtents()
        v.Redraw()
        seen += 1
        for wid in (a, b):
            w = edit.Wall(doc, lib, doc.Objects.FindId(wid))
            for st in (12, 0.5 * w.length, w.length - 12):
                ok, t = w.info.curve.LengthParameter(st * s)
                p, d = w.info.curve.PointAt(t), w.info.curve.TangentAt(t)
                mid = 0.5 * (w.info.y_int + w.info.y_ext)
                up = 0.0 if vp.Name == "Top" else w.info.height - 6 * s
                xy = vp.WorldToClient(G.Point3d(p.X - d.Y * mid, p.Y + d.X * mid, w.base + up))
                got = walls.under(vp, (xy.X, xy.Y))
                if got is None or got.id != str(wid):
                    bad("{} view: a click on a wall finds {}".format(vp.Name, "nothing" if got is None else "another one"))
        far = vp.WorldToClient(G.Point3d(12 * 12 * s, 10 * 12 * s, 0))
        if vp.Name == "Top" and walls.under(vp, (far.X, far.Y)) is not None:
            bad("Top view: a click beside the walls finds one")
    say("Clicks on walls tried in {} view(s)".format(seen))
    both = [edit.Wall(doc, lib, doc.Objects.FindId(i)) for i in (a, b)]
    edit.commit_all(both, lambda w: edit.based(w, STONE, 24.0), "wall base")
    for i in (a, b):
        if [round(v) for v in edit.Wall(doc, lib, doc.Objects.FindId(i)).heights(10)] != [24]:
            bad("a base for two walls at once: one has none")
    check(doc, lib, a, "a base for two walls", 300)


def clear(doc):
    from mindcanvas import live
    with live.quiet():
        for o in list(doc.Objects):
            doc.Objects.Delete(o, True)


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
    say("Wall types by height, Rhino {}".format(Rhino.RhinoApp.Version))
    t0 = time.time()

    _, plain = wall(doc, lib, CORNER, None, OPEN)
    say("Corner of one wall type: {:.2f} s".format(plain))
    clear(doc)
    for style, joint, align in ((STONE, "ledge", "interior"), (BRICK, "ledge", "interior"), (CONCRETE, "gap", "exterior"), (EARTH, "gap", "exterior")):
        z = [{"style": style, "line": STEPS, "joint": joint, "align": align}]
        wid, sec = wall(doc, lib, CORNER, z, OPEN)
        n = check(doc, lib, wid, style)
        say("{:36s} {:5.2f} s  {:4d} parts".format(style, sec, n))
        clear(doc)

    # two walls and a partition that meet with bases of different heights
    a, _ = wall(doc, lib, ((0, 12), (0, 0)), [{"style": STONE, "line": 24}])
    b, _ = wall(doc, lib, ((0, 0), (-14, 0)), [{"style": STONE, "line": 42}])
    c, _ = wall(doc, lib, ((-7, 0.3), (-7, 11)), None, (), PART)
    s, tol = units.inch_scale(doc), doc.ModelAbsoluteTolerance
    rows = solids(doc, a) + solids(doc, b) + solids(doc, c)
    rnd = random.Random(3)
    twice = 0
    for x, y in ((0, 0), (-7, 0)):
        for _ in range(500):
            p = G.Point3d((x * 12 + rnd.uniform(-14, 14)) * s, (y * 12 + rnd.uniform(-14, 14)) * s, rnd.uniform(2, H - 4) * s)
            twice += len(at(rows, p, 4 * tol)) > 1
    if twice:
        bad("where walls meet, {} of 1000 places hold two things".format(twice))
    clear(doc)

    edits(doc, lib)
    clear(doc)
    picking(doc, lib)
    clear(doc)

    # two to look at
    wall(doc, lib, CORNER, [{"style": STONE, "line": STEPS}], OPEN, extras=[SIDING])
    wall(doc, lib, CORNER, [{"style": EARTH, "line": [[0, 36], [84, 66], [180, 36]], "joint": "gap", "align": "exterior"}], OPEN, x0=22.0,
         extras=[SIDING])
    doc.Views.Redraw()
    say("{} in {:.0f} s. Report: {}".format("ALL GOOD" if not problems else "{} PROBLEM(S)".format(len(problems)), time.time() - t0, LOG))
    return not problems


if __name__ == "__main__":
    run(Rhino.RhinoDoc.ActiveDoc)
