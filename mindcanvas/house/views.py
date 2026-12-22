"""The house's named views and their cut planes.

    show(doc, name, viewport)      open one: camera, drawing plane, cut, display. What MCView does.
    names(doc)                     the views this file has, in order

A cut plane is made the first time its view opens (a new file has no objects in it) and belongs to that view: opening
another one in the same viewport lets go of it. It is tagged like MCSectionCut's planes (mc.section = the view's name,
mc.clip = cut), so MCDrawing and the drawing set find it. A section looks where its plane looks: move or turn the plane
and open the section again. A plan's plane sits 4' above its level.
"""

import contextlib

import System
import Rhino

from .. import docutil, meta, units
from . import LEDGER, SECTION, ledger, levels

G = Rhino.Geometry
D = Rhino.DocObjects
NAME_KEY, CLIP_KEY = "mc.section", "mc.clip"    # drawing/sectioncut.py and drawing/pipeline.py (heavy to import; tested)
FAR_IN = 200 * 12.0             # how far outside the house the camera of a parallel view stands


def _pt(p, s):
    return G.Point3d(p[0] * s, p[1] * s, p[2] * s)


def _vec(v):
    return G.Vector3d(v[0], v[1], v[2])


def _list(p, s=1.0, n=4):
    return [round(float(v) / s, n) for v in (p.X, p.Y, p.Z)]


# -- named views -------------------------------------------------------------------------------------------------
def read(doc, name):
    i = doc.NamedViews.FindByName(name)
    if i < 0:
        return None
    v, s = doc.NamedViews[i].Viewport, units.inch_scale(doc)
    d = G.Vector3d(v.CameraDirection)
    d.Unitize()
    out = {"at": _list(v.CameraLocation, s, 2), "dir": _list(d), "up": _list(v.CameraUp), "parallel": bool(v.IsParallelProjection)}
    if out["parallel"]:
        out["width"] = round(float(v.FrustumWidth) / s, 1)
    return out


def in_ledger(led):
    return [k[5:] for k in sorted(led.made) if k.startswith("view:")]


def names(doc):
    """The views made by MCHouse that are still there: plans, elevations, sections, 3D."""
    led = ledger.Ledger(doc.Strings.GetValue(SECTION, LEDGER))
    order = {"plan": 0, "elevation": 1, "section": 2, "3d": 3}
    found = [(order.get(led.made["view:" + n]["want"].get("kind"), 9), led.made["view:" + n]["want"].get("plane_z", 0)
              if n.startswith("Plan") else 0, i, n) for i, n in enumerate(in_ledger(led)) if doc.NamedViews.FindByName(n) >= 0]
    return [f[-1] for f in sorted(found)]


def _plane(want, s):
    if want["kind"] in ("plan", "3d"):
        return G.Plane(G.Point3d(0, 0, want["plane_z"] * s), G.Vector3d(1, 0, 0), G.Vector3d(0, 1, 0))
    return G.Plane(G.Point3d(0, 0, 0), _vec(want["x"]), _vec(want["up"]))


def _aim(vp, want, box, s, direction=None):
    """Point a viewport at a box (model units) the way the view looks, and fit it."""
    d = G.Vector3d(direction) if direction is not None else _vec(want["dir"])
    d.Unitize()
    if want["kind"] == "3d":
        vp.ChangeToPerspectiveProjection(True, want["lens"])
        far = box.Min.DistanceTo(box.Max) * 1.2
    else:
        vp.ChangeToParallelProjection(True)
        far = FAR_IN * s
    c = box.Center
    vp.SetCameraLocations(c, c - d * far)
    vp.CameraUp = _vec(want["up"])
    vp.ZoomBoundingBox(box)


def _display(vp, name):
    from ..drawing import displaymode
    mode = Rhino.Display.DisplayModeDescription.FindByName(name) if name else None
    if mode is None and name == displaymode.NAME:
        mode = displaymode.ensure()
    if mode is not None:
        vp.DisplayMode = mode


def make_one(doc, vp, want):
    s = units.inch_scale(doc)
    _aim(vp, want, G.BoundingBox(_pt(want["box"][0], s), _pt(want["box"][1], s)), s)
    vp.SetConstructionPlane(_plane(want, s))
    _display(vp, want["display"])
    return doc.NamedViews.Add(want["name"], vp.Id) >= 0


def model_view(doc):
    """A viewport that isn't a sheet: the active one, else the first."""
    view = doc.Views.ActiveView
    if view is not None and not isinstance(view, Rhino.Display.RhinoPageView):
        return view
    return next(iter(doc.Views.GetStandardRhinoViews() or []), None)


@contextlib.contextmanager
def borrowed(doc):
    """A viewport to aim while named views are made; afterwards it shows what it showed before."""
    view = model_view(doc)
    if view is None:
        raise ValueError("Open a model viewport first")
    vp = view.ActiveViewport
    mode, plane, drawing = vp.DisplayMode, vp.GetConstructionPlane(), doc.Views.RedrawEnabled
    doc.Views.RedrawEnabled = False
    vp.PushViewProjection()
    try:
        yield vp
    finally:
        vp.PopViewProjection()
        vp.SetConstructionPlane(plane)
        if mode is not None:
            vp.DisplayMode = mode
        doc.Views.RedrawEnabled = drawing


def make(doc, wants):
    with borrowed(doc) as vp:
        for w in wants:
            make_one(doc, vp, w)
    doc.Views.Redraw()


# -- cut planes ------------------------------------------------------------------------------------------------------
def planes(doc, name=None):
    """The plugin's cut planes: of one view, or all."""
    out = []
    for o in doc.Objects.FindByObjectType(D.ObjectType.ClipPlane) or []:
        n = o.Attributes.GetUserString(NAME_KEY)
        if n and name in (None, n):
            out.append(o)
    return out


def _is_cut(o):
    return (o.Attributes.GetUserString(CLIP_KEY) or "cut") == "cut"


def cut_of(doc, name):
    return next((o for o in planes(doc, name) if _is_cut(o)), None)


def _read_cut(doc, name):
    o = cut_of(doc, name)
    if o is None:
        return None
    p, s = o.ClippingPlaneGeometry.Plane, units.inch_scale(doc)
    return {"at": _list(p.Origin, s, 2), "dir": _list(p.Normal)}


def model_box(doc):
    """The box of what the plugin built and drew (None: nothing yet). Cheap: the drivers, up to their height."""
    box, s = G.BoundingBox.Empty, units.inch_scale(doc)
    for d in meta.all_drivers(doc):
        b = d.Geometry.GetBoundingBox(True)
        if b.IsValid:
            p = meta.params(d)
            try:
                up = units.parse_length(p.get("base_offset", 0) or 0) + units.parse_length(p.get("height", 0) or 0)
            except ValueError:
                up = 0.0
            box.Union(b)
            box.Union(G.Point3d(b.Max.X, b.Max.Y, b.Max.Z + up * s))
    return box if box.IsValid else None


def _make_cut(doc, led, want, vp):
    """The view's cut plane, through the middle of the model (of the default house in an empty file)."""
    s = units.inch_scale(doc)
    box = model_box(doc) or G.BoundingBox(_pt(want["box"][0], s), _pt(want["box"][1], s))
    c, m, d = box.Center, 60.0 * s, _vec(want["dir"])
    half = 0.5 * max(box.Max.X - box.Min.X, box.Max.Y - box.Min.Y) + m
    if want["kind"] == "plan":
        plane = G.Plane(G.Point3d(c.X, c.Y, want["cut_z"] * s), d)
        size = (2 * half, 2 * half)
    else:
        x, z = _vec(want["x"]), G.Vector3d(0, 0, 1)
        plane = G.Plane(c, x, z)
        if plane.Normal * d < 0:                # the plane keeps what is on its normal's side
            plane = G.Plane(c, -x, z)
        size = (2 * half, box.Max.Z - box.Min.Z + 2 * m)
    a = D.ObjectAttributes()
    a.Name = want["name"]
    a.LayerIndex = docutil.ensure_layer(doc, want["cut_layer"], (236, 0, 140))
    a.SetUserString(NAME_KEY, want["name"])
    a.SetUserString(CLIP_KEY, "cut")
    add = lambda ids: docutil.in_model(doc, doc.Objects.AddClippingPlane(plane, size[0], size[1], System.Array[System.Guid](ids), a))
    oid = add([vp.Id] if vp is not None else [])
    if oid == System.Guid.Empty and vp is None:         # a plane that cuts no view: make it in one, then let go
        first = model_view(doc).ActiveViewport
        oid = add([first.Id])
        if oid != System.Guid.Empty:
            doc.Objects.FindId(oid).RemoveClipViewport(first, True)
    if oid == System.Guid.Empty:
        raise ValueError("the cut plane could not be added")
    led.note("cut:" + want["name"], {"cut_z": want["cut_z"]}, _read_cut(doc, want["name"]))
    doc.Strings.SetString(SECTION, LEDGER, led.text())
    return cut_of(doc, want["name"])


def make_sections(doc):
    """The planes of all building sections, the first time there is something to cut: through the middle of the model, and
    cutting no viewport until their view opens. The drawing set draws its sections along them."""
    from . import apply, sheets
    if model_box(doc) is None and apply.is_empty(doc):
        return
    led, new = ledger.Ledger(doc.Strings.GetValue(SECTION, LEDGER)), []
    for name in in_ledger(led):
        want = led.made["view:" + name]["want"]
        if want.get("kind") == "section" and "cut:" + name not in led.made and cut_of(doc, name) is None:
            _make_cut(doc, led, want, None)
            new.append(name)
    sheets.kept_apart(doc, new)


def update_cuts(doc, led, wants):
    """A plan's plane follows its level when the heights change, unless it was moved by hand."""
    s = units.inch_scale(doc)
    for w in wants:
        key = "cut:" + w["name"]
        if w["cut_z"] is None or not led.ours(key, _read_cut(doc, w["name"])):
            continue
        z = led.made[key]["want"].get("cut_z")
        if z is not None and abs(z - w["cut_z"]) > 1e-4:
            o = cut_of(doc, w["name"])
            if doc.Objects.Transform(o.Id, G.Transform.Translation(0, 0, (w["cut_z"] - z) * s), True) != System.Guid.Empty:
                led.note(key, {"cut_z": w["cut_z"]}, _read_cut(doc, w["name"]))


def drop_cuts(doc, led, wanted):
    for name in led.leftovers("cut:", wanted):
        if led.ours("cut:" + name, _read_cut(doc, name)):
            doc.Objects.Delete(cut_of(doc, name).Id, True)
        led.forget("cut:" + name)


def _clip_only(doc, name, vp):
    """`vp` is cut by this view's planes and by no other house view's. Returns the names of other plugin sections that
    still cut it (they belong to MCSectionCut)."""
    house, others = set(in_ledger(ledger.Ledger(doc.Strings.GetValue(SECTION, LEDGER)))), []
    for o in planes(doc):
        n = o.Attributes.GetUserString(NAME_KEY)
        on = any(i == vp.Id for i in o.ClippingPlaneGeometry.ViewportIds())
        if n == name and not on:
            o.AddClipViewport(vp, True)
        elif n != name and on:
            if n in house:
                o.RemoveClipViewport(vp, True)
            elif _is_cut(o):
                others.append(n)
    return others


# -- opening one --------------------------------------------------------------------------------------------------------
def _flat(plane):
    return abs(plane.ZAxis.Z) > 0.999


def _level_now(doc, vp):
    """The height the horizontal drawing planes are at, or None."""
    for p in [vp.ConstructionPlane()] + [v.ActiveViewport.ConstructionPlane() for v in doc.Views.GetStandardRhinoViews() or []]:
        if _flat(p):
            return p.OriginZ
    return None


def _level_plane(doc, z):
    """Every model viewport that draws on a horizontal plane draws at z from here on; its axes and grid stay."""
    for vp in [v.ActiveViewport for v in doc.Views.GetStandardRhinoViews() or []]:
        c = vp.GetConstructionPlane()
        p = c.Plane
        if _flat(p) and abs(p.OriginZ - z) > doc.ModelAbsoluteTolerance:
            p.Origin = G.Point3d(p.OriginX, p.OriginY, z)
            c.Plane = p
            vp.SetConstructionPlane(c)


def next_walls(level):
    """The next wall gets the height of the level you went to, and the next roof sits on it."""
    import scriptcontext
    from ..cmd import roof, wall
    if level and level.get("wall"):
        for key, name in ((wall.STICKY, "height"), (roof.STICKY, "base_offset")):
            st = dict(scriptcontext.sticky.get(key) or {})
            st[name] = float(level["wall"])
            scriptcontext.sticky[key] = st


def show(doc, name, view):
    """Open a house view in a model view. Returns notes for the user."""
    i = doc.NamedViews.FindByName(name)
    if i < 0:
        raise ValueError("There is no view called {}. MCHouse > Restore brings the views back".format(name))
    led = ledger.Ledger(doc.Strings.GetValue(SECTION, LEDGER))
    if (led.made.get("view:" + name) or {}).get("want", {}).get("kind") == "section":
        make_sections(doc)
        led = ledger.Ledger(doc.Strings.GetValue(SECTION, LEDGER))
    rec = led.made.get("view:" + name)
    vp, notes, s = view.ActiveViewport, [], units.inch_scale(doc)
    ours = rec is not None and led.ours("view:" + name, read(doc, name))
    height = _level_now(doc, vp)
    doc.NamedViews.Restore(i, vp)
    if rec is not None:
        want = rec["want"]
        plane = _plane(want, s)
        if want["kind"] == "3d" and height is not None:         # looking at the model doesn't change the level
            plane.Origin = G.Point3d(0, 0, height)
        vp.SetConstructionPlane(plane)
        cut = cut_of(doc, name)
        if cut is None and "cut:" + name not in led.made and want["cut_z"] is not None:
            cut = _make_cut(doc, led, want, vp)
        look = cut.ClippingPlaneGeometry.Plane.Normal if cut is not None and want["kind"] == "section" else None
        if ours or look is not None:
            box = model_box(doc)
            if box is not None:
                g = 60.0 * s
                box = G.BoundingBox(box.Min - G.Vector3d(g, g, g), box.Max + G.Vector3d(g, g, g))
                _aim(vp, want, box, s, look)
            elif look is not None:
                _aim(vp, want, G.BoundingBox(_pt(want["box"][0], s), _pt(want["box"][1], s)), s, look)
        if want["kind"] == "plan":
            _level_plane(doc, want["plane_z"] * s)
            next_walls(next((l for l in levels(doc) if l["name"] == want["level"]), None))
        _display(vp, want["display"])
    for n in _clip_only(doc, name, vp):
        notes.append("{} also cuts this viewport.".format(n))
    view.Redraw()
    return notes
