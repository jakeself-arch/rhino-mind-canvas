"""Light brick in Rhino, against the brick of older versions (tests/old_brick.py: every brick, joint and tie an
object of its own). Run it in a NEW, EMPTY file (it stops if there is anything in the model):

    _RunPythonScript, choose this file

It builds a wall and a small house both ways and reports objects, build time and redraw time of both. It checks that
the bricks are closed and hold the same volume, that MCLightBrick turns an old wall into a light one, changes only the
bricks and keeps them when something fails, and that elevation and section drawings come out the same. It leaves two
walls standing side by side: the old brick on the left, the light one on the right. The report goes to the command
history and to light_brick_test.log in the plugin folder.
"""

import contextlib
import math
import os
import runpy
import sys
import time

import System
import Rhino

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mindcanvas import brickswap, docutil, engine, library, meta, units

G = Rhino.Geometry
LOG = os.path.join(ROOT, "light_brick_test.log")
BRICK = "Ext - Brick Veneer / 2x6 Wood"
WINDOW, DOOR = "Window - Fixed", "Door - Hollow Metal"
OLD = runpy.run_path(os.path.join(HERE, "old_brick.py"))["building"]
FRAMES = 24
problems = []


def say(msg):
    Rhino.RhinoApp.WriteLine(msg)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(msg + "\n")


def bad(msg):
    problems.append(msg)
    say("  PROBLEM: " + msg)


def way(build):
    """Walls built inside `with way("old")` get their brick the way older versions made it."""
    return OLD() if build == "old" else contextlib.nullcontext()


def add(doc, lib, pts, build, height=120.0):
    """(driver id, seconds) of a brick wall through points in feet."""
    f = units.inch_scale(doc) * 12.0
    c = G.PolylineCurve([G.Point3d(x * f, y * f, 0) for x, y in pts])
    prm = {"height": height, "lod": "detail"}
    with way(build):
        r = engine.create(doc, doc.Objects.FindId(doc.Objects.AddCurve(c)), BRICK, prm, lib)
    for w in r.warnings:
        if "mesh" in w.lower():
            bad(w)
    return r.driver_id, r.seconds


def house(doc, lib, build):
    """36' x 24' with eight windows and a door; seconds of one rebuild with everything in it."""
    from mindcanvas.openings import core
    wid, _ = add(doc, lib, [(0, 0), (0, 24), (36, 24), (36, 0), (0, 0)], build, 8 / 3.0 * 41)
    host = lambda: doc.Objects.FindId(wid)
    with way(build):
        return wid, _openings(doc, lib, core, wid, host)


def _openings(doc, lib, core, wid, host):
    for st in (6, 18, 30, 42, 54, 68, 76.5, 94):
        core.create(doc, host(), WINDOW, {"station": st * 12, "width": 36, "height": 40, "sill": 39.625}, None, lib)
    core.create(doc, host(), DOOR, {"station": 86 * 12, "width": 36, "height": 84}, None, lib)
    return engine.build(doc, wid, lib).seconds


def clear(doc):
    from mindcanvas import live
    with live.quiet():
        for o in list(doc.Objects):
            doc.Objects.Delete(o, True)


def perspective(doc):
    v = doc.Views.Find("Perspective", False) or doc.Views.ActiveView
    v.ActiveViewport.DisplayMode = Rhino.Display.DisplayModeDescription.FindByName("Shaded")
    return v


def turning(doc):
    """Milliseconds per picture while the view turns around the model (shaded, 1400 x 800)."""
    v = perspective(doc)
    vp = v.ActiveViewport
    vp.ChangeToPerspectiveProjection(True, 35.0)
    vp.ZoomExtents()
    size = System.Drawing.Size(1400, 800)
    v.CaptureToBitmap(size).Dispose()              # the first one makes the display meshes
    t = time.time()
    for _ in range(FRAMES):
        vp.Rotate(2 * math.pi / FRAMES, G.Vector3d.ZAxis, vp.CameraTarget)
        v.CaptureToBitmap(size).Dispose()
    return 1000.0 * (time.time() - t) / FRAMES


def volumes(doc, wid):
    """{brick | mortar | weep: model units cubed}, measured from the geometry itself. Head joints that show only
    their front count as what they stand for: front times depth."""
    out, defs = {}, {}
    vol = lambda g: abs(G.VolumeMassProperties.Compute(g.ToBrep() if isinstance(g, G.Extrusion) else g).Volume)
    for o in brickswap.old_parts(doc, wid):
        role = meta.get(o, meta.ROLE)
        if role == "brick_tie":
            continue
        if isinstance(o, Rhino.DocObjects.InstanceObject):
            i = o.InstanceDefinition.Index
            if i not in defs:
                defs[i] = sum(vol(q.Geometry) for q in o.InstanceDefinition.GetObjects())
            v = defs[i]
        elif meta.get(o, meta.EXTRA_PREFIX + "depth"):
            v = G.AreaMassProperties.Compute(o.Geometry).Area * float(meta.get(o, meta.EXTRA_PREFIX + "depth")) * units.inch_scale(doc)
        else:
            v = vol(o.Geometry)
        k = role.split("_")[0]
        out[k] = out.get(k, 0.0) + v
    return out


def box_of(doc, wid):
    b = G.BoundingBox.Empty
    for o in brickswap.old_parts(doc, wid):
        if meta.get(o, meta.ROLE) == "brick_tie":
            continue
        b.Union(o.Geometry.GetBoundingBox(True))
    return b


def check_meshes(doc, wid, label):
    n = faces = 0
    for o in brickswap.old_parts(doc, wid):
        g = o.Geometry
        if not isinstance(g, G.Mesh):
            if isinstance(o, Rhino.DocObjects.InstanceObject):
                bad("{}: an old {} is left".format(label, meta.get(o, meta.ROLE)))
            continue
        n, faces = n + 1, faces + g.Faces.Count
        if not g.IsValid or g.IsClosed == bool(meta.get(o, meta.EXTRA_PREFIX + "depth")):
            bad("{}: the {} mesh is {}".format(label, meta.get(o, meta.ROLE), "closed" if g.IsClosed else "not closed"))
        if meta.get(o, meta.ROLE) == "brick_tie":
            bad("{}: a tie was modeled".format(label))
    return n, faces


def compare(doc, lib, label, make):
    """Build it both ways and put the numbers side by side."""
    got = {}
    for build in ("old", "light"):
        clear(doc)
        wid, secs = make(build)
        t = time.time()
        total = len(meta.parts_of(doc, wid))
        got[build] = dict(secs=secs, objects=len(brickswap.old_parts(doc, wid)), total=total, turn=turning(doc),
                          vol=volumes(doc, wid), box=box_of(doc, wid))
        say("{:<8} {:<9} {:>6} brick objects ({} in the wall)  built in {:6.2f} s  {:6.1f} ms per picture{}".format(
            label, build, got[build]["objects"], total, secs, got[build]["turn"],
            "" if build == "old" else "  {} mesh faces".format(check_meshes(doc, wid, label)[1])))
    a, b = got["old"], got["light"]
    say("{:<8} built {:.1f} times as fast, turns {:.1f} times as fast".format(
        label, a["secs"] / max(b["secs"], 1e-3), a["turn"] / max(b["turn"], 1e-3)))
    tol = units.inch_scale(doc) / 16
    if a["box"].Min.DistanceTo(b["box"].Min) > tol or a["box"].Max.DistanceTo(b["box"].Max) > tol:
        bad("{}: the light brick does not stand where the old brick stood".format(label))
    for k, v in a["vol"].items():
        if abs(b["vol"].get(k, 0.0) - v) > 0.002 * v:
            bad("{}: the volume of the {} differs by {:.2f} %".format(label, k, 100 * (b["vol"].get(k, 0.0) / v - 1)))


def swapping(doc, lib):
    """MCLightBrick on a wall from an older model: only bricks change; a failure half way leaves the old ones."""
    clear(doc)
    wid, _ = add(doc, lib, [(8, 0), (0, 0)], "old", 64.0)
    drv = lambda: doc.Objects.FindId(wid)
    ids = lambda: set(str(o.Id) for o in meta.parts_of(doc, wid))
    start = ids()
    if [str(d.Id) for d in brickswap.walls(doc)] != [str(wid)]:
        bad("the old wall is not recognized")
    bake, count = engine._bake, [0]

    def fails(*a):
        count[0] += 1
        if count[0] == 2:
            raise ValueError("a test failure")
        return bake(*a)

    engine._bake = fails
    try:
        r = brickswap.swap(doc, lib, drv())
    finally:
        engine._bake = bake
    if r.changed or ids() != start:
        bad("a failed change did not leave the old bricks in place")
    r = brickswap.swap(doc, lib, drv())
    if not r.changed:
        bad("MCLightBrick: {}".format(r.problem))
    say("Changing a wall that was there: {} objects -> {} in {:.2f} s".format(r.before, r.after, r.seconds))
    check_meshes(doc, wid, "changed wall")
    if brickswap.walls(doc):
        bad("the changed wall still counts as an old one")


def drawings(doc, lib):
    """An elevation and two wall sections of the same wall both ways, one through bricks and one down the middle of
    a head joint: the same bricks and joints cut, the same length of lines."""
    from mindcanvas.drawing import pipeline, sectioncut, styles
    st = styles.get("1-1/2", lib)
    f = units.inch_scale(doc) * 12.0
    pieces = runpy.run_path(os.path.join(HERE, "brickparts.py"))["pieces"]
    got, joint = {}, None
    for build in ("light", "old"):
        for what in ("elevation", "bricks", "joint"):
            clear(doc)
            wid, _ = add(doc, lib, [(6, 0), (0, 0)], build, 40.0)
            if joint is None:
                joint = min((p.box.Center.X for p in pieces(doc, wid, "mortar_head")), key=lambda x: abs(x - 3 * f))
            v = doc.Views.Find("Front", False) or doc.Views.ActiveView
            v.ActiveViewport.SetProjection(Rhino.Display.DefinedViewportProjection.Front, "Front", False)
            v.ActiveViewport.ZoomExtents()
            if what != "elevation":
                x = joint if what == "joint" else joint + units.to_model(doc, 1.5)
                sectioncut.make(doc, doc.Objects.FindId(wid), G.Point3d(x, 0, f), v, name="light brick test", depth_in=12.0, style=st)
            t = time.time()
            d = pipeline.make(doc, v, st, False, False)
            cut = sum(1 for r in d.regions if r.material.startswith(("Brick -", "Mortar")))
            got[(build, what)] = _ink(d), cut
            say("Drawing  {:<6} {:<10} {:.0f} mm of lines, {} bricks and joints cut ({:.1f} s)".format(
                build, what, got[(build, what)][0], cut, time.time() - t))
    for what in ("elevation", "bricks", "joint"):
        (new, n), (old, m) = got[("light", what)], got[("old", what)]
        if n != m:
            bad("the section through the {} cuts {} bricks and joints, {} before".format(what, n, m))
        if what != "joint" and abs(new - old) > 0.1 * old:       # (there, a cut joint covers lines behind it)
            bad("{}: the drawing has {:.0f} % of the lines it had".format(what, 100 * new / max(old, 1e-9)))


def _ink(d):
    """Length of the model edges in a drawing, paper mm."""
    out = 0.0
    for ln in d.lines:
        if ln[1] in ("edge", "silhouette"):
            out += sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(ln[0], ln[0][1:]))
    return out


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
    say("Light brick test, Rhino {}".format(Rhino.RhinoApp.Version))
    t0 = time.time()
    compare(doc, lib, "Wall", lambda b: add(doc, lib, [(20, 0), (0, 0)], b))
    compare(doc, lib, "House", lambda b: house(doc, lib, b))
    for name, fn in (("changing walls", swapping), ("drawings", drawings)):
        try:
            fn(doc, lib)
        except Exception as ex:
            bad("{} stopped: {}".format(name, ex))
    clear(doc)
    add(doc, lib, [(8, 0), (0, 0)], "old", 64.0)
    add(doc, lib, [(18, 0), (10, 0)], "light", 64.0)
    perspective(doc).ActiveViewport.ZoomExtents()
    doc.Views.Redraw()
    say("{} in {:.0f} s. Report: {}".format("ALL GOOD" if not problems else "{} PROBLEM(S)".format(len(problems)),
                                            time.time() - t0, LOG))
    return not problems


if __name__ == "__main__":
    run(Rhino.RhinoDoc.ActiveDoc)
