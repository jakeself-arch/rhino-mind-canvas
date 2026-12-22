"""Cabinet solids -> Rhino. Each cabinet is a few block instances (one per material); cabinets of
the same size and style share their definitions, so a rebuild after an edit only makes the
sizes that are new and otherwise just places instances. A block's name carries a hash of everything
that shapes it."""

import hashlib

import Rhino

from .. import geo, hgeo
from ..components.base import Part
from ..openings import geom as opgeom
from ..stairs import build as sbuild
from . import dims as cabdims
from . import shapes

G = Rhino.Geometry
LAYER = "Cabinets"
DIM_MATERIAL = "Cabinet Dimensions"
AXES = {"x": lambda p, t: (t, p[0], p[1]), "y": lambda p, t: (p[0], t, p[1]), "z": lambda p, t: (p[0], p[1], t)}


def key(solids):
    """Hash of solids, to 1/1000 inch. The tiny push keeps a size that ends in half a thousandth (21.8625) from
    rounding up in one run and down in the next, which would give the same cabinet two blocks."""
    def norm(v):
        if isinstance(v, (float, int)):
            return "%.3f" % (round(v + 1e-7, 3) + 0.0)
        if isinstance(v, (list, tuple)):
            return [norm(x) for x in v]
        return v
    return hashlib.md5(repr([norm(s) for s in solids]).encode("utf-8")).hexdigest()[:10]


def brep(solid, s, tol):
    """One solid (shapes.py) as a closed Brep in model units."""
    P = lambda p: G.Point3d(p[0] * s, p[1] * s, p[2] * s)
    kind = solid[0]
    if kind == "box":
        x0, x1, y0, y1, z0, z1 = [v * s for v in solid[1:]]
        return geo.box(G.Plane.WorldXY, x0, x1, y0, y1, z0, z1)
    if kind == "prism":
        axis, loops, a, b = solid[1:]
        at = AXES[axis]
        rings = [[P(at(p, a)) for p in lp] for lp in loops]
        d = P(at((0.0, 0.0), b - a))
        vec = G.Vector3d(d.X, d.Y, d.Z)
        if len(rings) == 1:
            return opgeom.extrude(rings[0], vec, tol)
        flat = G.Brep.CreatePlanarBreps([opgeom._poly(r) for r in rings], tol)
        if not flat:
            return None
        out = flat[0].Faces[0].CreateExtrusion(G.LineCurve(G.Point3d(0, 0, 0), G.Point3d(vec.X, vec.Y, vec.Z)), True)
        if out is not None and out.SolidOrientation == G.BrepSolidOrientation.Inward:
            out.Flip()
        return out
    if kind == "cyl":
        p, q, r = P(solid[1]), P(solid[2]), solid[3] * s
        axis = q - p
        return G.Cylinder(G.Circle(G.Plane(p, axis), r), axis.Length).ToBrep(True, True)
    if kind == "poly":
        pts, faces = solid[1:]
        m = G.Mesh()
        for p in pts:
            m.Vertices.Add(p[0] * s, p[1] * s, p[2] * s)
        for f in faces:
            if len(f) == 4:
                m.Faces.AddFace(f[0], f[1], f[2], f[3])
            else:
                for a, b, c in ears(pts, f):
                    m.Faces.AddFace(a, b, c)
        return sbuild.solid(m, tol)[0]
    raise ValueError("Unknown solid '{}'".format(kind))


def ears(pts, f):
    """Triangles (indices) of a planar face, concave ones too (ears clipped)."""
    n = [0.0, 0.0, 0.0]
    for i in range(len(f)):
        a, b = pts[f[i - 1]], pts[f[i]]
        n[0] += (a[1] - b[1]) * (a[2] + b[2])
        n[1] += (a[2] - b[2]) * (a[0] + b[0])
        n[2] += (a[0] - b[0]) * (a[1] + b[1])
    cross = lambda o, a, b: [(a[(i + 1) % 3] - o[(i + 1) % 3]) * (b[(i + 2) % 3] - o[(i + 2) % 3])
                             - (a[(i + 2) % 3] - o[(i + 2) % 3]) * (b[(i + 1) % 3] - o[(i + 1) % 3]) for i in range(3)]
    side = lambda o, a, b: sum(c * m for c, m in zip(cross(o, a, b), n))
    idx, out = list(f), []
    while len(idx) > 3:
        for j in range(len(idx)):
            a, b, c = idx[j - 1], idx[j], idx[(j + 1) % len(idx)]
            if side(pts[a], pts[b], pts[c]) <= 1e-12:
                continue
            if any(side(pts[a], pts[b], pts[k]) >= -1e-12 and side(pts[b], pts[c], pts[k]) >= -1e-12
                   and side(pts[c], pts[a], pts[k]) >= -1e-12 for k in idx if k not in (a, b, c)):
                continue
            out.append((a, b, c))
            idx.pop(j)
            break
        else:
            break
    for k in range(1, len(idx) - 1):
        out.append((idx[0], idx[k], idx[k + 1]))
    return out


def plane(ctx, origin, X):
    return G.Plane(G.Point3d(origin[0] * ctx.s, origin[1] * ctx.s, ctx.base_z), G.Vector3d(X[0], X[1], 0),
                   G.Vector3d(-X[1], X[0], 0))


def _block(ctx, name, solids, material):
    """Index of the block definition `name`, made only when the model does not have it yet."""
    idef = ctx.doc.InstanceDefinitions.Find(name)
    if idef is not None and not idef.IsDeleted:
        return idef.Index
    geoms = []
    for solid in solids:
        try:
            b = brep(solid, ctx.s, ctx.tol)
        except Exception as ex:
            b = None
            ctx.warn("Cabinets: a piece of {} failed ({}).".format(name, ex))
        if b is not None:
            geoms.append(b)
        else:
            ctx.warn("Cabinets: a piece of {} could not be built.".format(name))
    if not geoms:
        return None
    return ctx.block(name, geoms, material)


def parts(ctx):
    """The Parts of a run (ctx.run, ctx.style from kinds/cabinet.py)."""
    run, style = ctx.run, ctx.style
    placed, warnings = shapes.run_solids(run, style)
    for w in warnings:
        ctx.warn(w)
    out = []
    for pl in placed:
        xf = G.Transform.PlaneToPlane(G.Plane.WorldXY, plane(ctx, pl.origin, pl.X))
        for role, solids in pl.groups.items():
            material = shapes.material_of(role, style, pl.row)
            r = "fixture" if role.startswith("=") else role
            name = "MC Cabinet {} {} #{}".format(pl.label, r, key(solids + [("scale", ctx.s)]))
            idx = _block(ctx, name, solids, material)
            if idx is None:
                continue
            extra = {"cabinet": pl.type or pl.label}
            if pl.index is not None:
                extra["unit"] = pl.index
            if pl.label == "counter":
                extra["area"] = round(sum(abs(hgeo.area(lp)) * (1 if i == 0 else -1) for i, lp in enumerate(solids[0][2])), 2)
            out.append(Part(material=material, role=r, block=idx, xform=xf, extra=extra, layer_name=LAYER))
    out += dimensions(ctx)
    return out


def dimensions(ctx):
    """Rhino dimensions in the model's current dimension style, when the run asks for them."""
    which = ctx.run.st["dims"]
    if which == "none":
        return []
    out = []
    s = ctx.s
    for d in cabdims.strings(ctx.run, ctx.style, which):
        a = G.Point3d(d.a[0] * s, d.a[1] * s, ctx.base_z + d.a[2] * s)
        X, Y = G.Vector3d(*d.X), G.Vector3d(*d.Y)
        uv = lambda p: G.Point2d(sum((p[i] - d.a[i]) * d.X[i] for i in range(3)) * s,
                                 sum((p[i] - d.a[i]) * d.Y[i] for i in range(3)) * s)
        dim = G.LinearDimension(G.Plane(a, X, Y), G.Point2d(0, 0), uv(d.b), uv(d.at))
        try:
            dim.DimensionStyleId = ctx.doc.DimStyles.Current.Id
        except Exception:
            pass                       # keeps the default style
        out.append(Part(dim, DIM_MATERIAL, role="dimension", layer_name="Dimensions", extra={"what": d.what}))
    return out
