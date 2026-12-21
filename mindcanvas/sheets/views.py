"""A drawing's linework: its cut, camera and style -> the MCDrawing engine -> diff.Items on paper.

The camera is an off-screen viewport, so no view of the model changes and a hidden or small window makes no
difference. Lines are measured from the frame's origin and rounded there, so the part of a drawing that
didn't change gives the same lines again.
"""

import System
import Rhino

from .. import library, meta, units
from ..drawing import pipeline, styles
from ..drawing import scene as scenemod
from . import diff

G = Rhino.Geometry
D = Rhino.DocObjects

BASE = [(192, "1/16\" = 1'-0\""), (96, "1/8\" = 1'-0\""), (48, "1/4\" = 1'-0\""), (24, "1/2\" = 1'-0\""),
        (16, "3/4\" = 1'-0\""), (8, "1-1/2\" = 1'-0\""), (4, "3\" = 1'-0\"")]
BEYOND_IN = {"elevation": 120.0, "section": 120.0, "interior": 72.0}     # farther behind: the lighter pen
LAYER = {"cut": "Cut", "cut_inner": "Cut layers", "cut_hatch": "Cut hatch", "silhouette": "Outline", "edge": "Edges",
         "junction": "Edges", "hidden": "Hidden", "entourage": "People and plants"}
FILL = {"white": "White fill", "black": "Black fill", "grey": "Grey fill"}


def style(scale, lib=None):
    """The drawing style of a sheet drawing at this ratio: the preset of the nearest scale, laid over with
    library/styles/sheets.json."""
    lib = lib or library.get()
    scale = float(scale)
    base = min(BASE, key=lambda b: (abs(_log(b[0]) - _log(scale)), b[0]))
    data = styles._resolve(lib, base[1])
    for name in ("Sheet", "Sheet {:g}".format(scale)):
        if lib.style(name) is not None:
            data = styles._merge(data, lib.style(name))
    data["scale"], data["abstract"] = scale, False
    data.pop("_comment", None)
    st = styles.Style("Sheet {:g}".format(scale), data)
    return st


def _log(x):
    import math
    return math.log(max(x, 1e-6))


# -- cut and camera -------------------------------------------------------------------------------------------
def P(t):
    return G.Point3d(t[0], t[1], t[2])


def V(t):
    return G.Vector3d(t[0], t[1], t[2])


def clips(d):
    """[(plane, role)]: a plane keeps the side its normal points to."""
    out = []
    z = V(d.z)
    if d.cut:
        out.append((G.Plane(P(d.origin), -z), "cut"))
    if d.depth > 0:
        out.append((G.Plane(P(d.world(0, 0, -d.depth)), z), "depth"))
    return out


def viewport_info(d, box):
    """Parallel projection onto the crop, with the whole model (box corners) between its near and far plane."""
    ws = [d.local(p)[2] for p in box]
    c = d.crop
    size = max(c[2] - c[0], c[3] - c[1])
    front = max(max(ws), 0.0) + 0.1 * size
    back = min(min(ws), -d.depth, 0.0) - 0.1 * size
    vi = D.ViewportInfo()
    vi.ChangeToParallelProjection(True)
    vi.UnlockCamera()
    vi.UnlockFrustumSymmetry()
    cam = d.world(0.5 * (c[0] + c[2]), 0.5 * (c[1] + c[3]), front)
    vi.SetCameraLocation(P(cam))
    vi.SetCameraDirection(-V(d.z))
    vi.SetCameraUp(V(d.y))
    hw, hh = 0.505 * (c[2] - c[0]), 0.505 * (c[3] - c[1])          # a little more than the crop, which clips exactly
    near = 0.02 * size
    if not vi.SetFrustum(-hw, hw, -hh, hh, near, near + front - back):
        raise RuntimeError("the drawing's area is not usable")
    px = pixels(d)
    vi.SetScreenPort(0, px.Width, px.Height, 0, 0, 1)
    return vi, P(d.world(0.5 * (c[0] + c[2]), 0.5 * (c[1] + c[3]), 0.0 if d.cut else min(0.0, front)))


def pixels(d):
    c = d.crop
    w, h = c[2] - c[0], c[3] - c[1]
    k = 1600.0 / max(w, h)
    return System.Drawing.Size(max(16, int(w * k)), max(16, int(h * k)))


class _View(object):
    """What the engine needs of a view."""

    def __init__(self, vp):
        self.ActiveViewport = vp


def camera(d, box):
    """An off-screen viewport that looks at the drawing."""
    vi, target = viewport_info(d, box)
    vp = Rhino.Display.RhinoViewport()
    vp.Size = pixels(d)
    if not vp.SetViewProjection(vi, True):
        raise RuntimeError("Rhino could not set the drawing's camera")
    vp.SetCameraTarget(target, False)
    return _View(vp)


def _through_view(doc, d, box, run):
    """The same through the active view, put back afterwards: for the case that the off-screen viewport is
    refused."""
    view = next(iter(doc.Views.GetStandardRhinoViews() or []), None)
    if view is None:
        raise RuntimeError("Rhino has no model view to draw with")
    vp = view.ActiveViewport
    vi, target = viewport_info(d, box)
    vp.PushViewProjection()
    try:
        vp.SetViewProjection(vi, True)
        vp.SetCameraTarget(target, False)
        return run(_View(vp))
    finally:
        vp.PopViewProjection()


# -- linework -------------------------------------------------------------------------------------------------
def draw(doc, d, box, lib=None):
    """([diff.Item], warnings). box = the corner points of the model."""
    st = style(d.scale, lib)
    c = d.crop
    window = [P(d.world(u, v, w)) for u in (c[0], c[2]) for v in (c[1], c[3]) for w in (0.0,)]

    def run(view):
        return pipeline.make(doc, view, st, window=window, clips=clips(d), anchor=P(d.origin))
    try:
        dwg = run(camera(d, box))
    except pipeline.Cancelled:
        raise
    except Exception as first:
        try:
            dwg = _through_view(doc, d, box, run)
        except Exception:
            raise first
    return items(dwg, d, units.inch_scale(doc)) + swings(doc, d), list(dwg.warnings)


def items(dwg, d, inch):
    """A model2d.Drawing as diff.Items: inches on paper from the frame's origin, clipped to the crop."""
    ax, ay = dwg.anchor
    k = 1.0 / 25.4
    s = 1.0 / (d.scale * inch)
    crop = tuple(v * s for v in d.crop)
    T = lambda pts: [((x - ax) * k, (y - ay) * k) for x, y in pts]
    out = []
    lo, hi, ref = dwg.depths
    far = BEYOND_IN.get(d.kind)
    start = ref if d.cut else lo

    def curve(layer, pts, closed=False):
        q = T(pts)
        if closed and q and q[0] != q[-1]:
            q.append(q[0])
        if len(q) < 2:
            return
        if diff.inside(q, crop, 1e-6):
            out.append(diff.Item(diff.LOOP if closed else diff.LINE, layer, q))
        else:
            for part in diff.clip_line(q, crop):
                out.append(diff.Item(diff.LINE, layer, part))

    for pts, cls, dn in dwg.lines:
        layer = LAYER.get(cls, "Edges")
        if far and layer in ("Edges", "Outline") and lo + dn * (hi - lo) - start > far * inch:
            layer = "Beyond"
        curve(layer, pts)
    for r in dwg.painter_regions():
        layer = FILL.get(r.spec.get("fill", "white"))
        loops = [diff.clip_loop(T(lp), crop) for lp in r.loops if len(lp) >= 4]
        if layer and loops and loops[0]:
            out.append(diff.Item(diff.FILL, layer, loops=[lp for lp in loops if lp]))
        for pl in r.hatch:
            curve("Cut hatch", pl)
        if not r.ground and not r.small and r.spec.get("inner", True):
            for lp in r.loops:
                curve("Cut layers", lp, True)
    for pts, _ in dwg.ground:
        curve("Cut", pts)
    for lp in dwg.outlines:
        curve("Cut", lp, True)
    for pts in dwg.cut_lines:
        curve("Cut", pts)
    return out


def swings(doc, d):
    """Door swings: lines on the floor that the engine leaves out. Plans show them."""
    parent_plan = d.kind == "plan" or (d.kind == "detail" and abs(d.z[2]) > 0.99 and d.cut)
    if not parent_plan:
        return []
    out = []
    s = 1.0 / (d.scale * units.inch_scale(doc))
    crop = tuple(v * s for v in d.crop)
    skip = scenemod.Scene(doc)
    for o in doc.Objects.FindByUserString(meta.ROLE, "swing", True) or []:
        if o.IsDeleted or not isinstance(o.Geometry, G.Curve) or skip._skip_layer(o.Attributes.LayerIndex):
            continue
        pts = _polyline(o.Geometry, doc.ModelAbsoluteTolerance)
        q = [d.local((p.X, p.Y, p.Z)) for p in pts]
        if not q or q[0][2] > 0 or (d.depth > 0 and q[0][2] < -d.depth):
            continue
        for part in diff.clip_line([(u * s, v * s) for u, v, _ in q], crop):
            out.append(diff.Item(diff.LINE, "Door swings", part))
    return out


def _polyline(crv, tol):
    ok, pl = crv.TryGetPolyline()
    if ok:
        return list(pl)
    ok, arc = crv.TryGetArc()
    if ok:
        n = 24
        return [arc.PointAt(arc.AngleDomain.ParameterAt(i / float(n))) for i in range(n + 1)]
    pc = crv.ToPolyline(tol, 0.05, 0.0, 0.0)
    return list(pc.ToPolyline()) if pc else [crv.PointAtStart, crv.PointAtEnd]
