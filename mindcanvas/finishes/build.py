"""Siding and trim of a wall as Parts.

    attach(ctx, driver_obj)      in kinds/wall.make_context, before the openings are resolved: a cladding
                                 that siding replaces becomes `siding_backing` (builds nothing)
    fit_openings(ctx)            after they are resolved: flashing and stools that clear the finishes
    parts(ctx, component, face)  what components/finishes.py returns
    signature(...)               changes when more than the finish parts have to be rebuilt

Extras of a wall (params["extras"], at most one trim per face, siding in zones):
    {"component": "siding",  "name": "Siding (exterior)", "options": {"style", "face", "from", "to", "start"}}
    {"component": "trimset", "name": "Trim (interior)",   "options": {"style", "face"}}
`from` / `to`: heights above the wall's base; `start`: the height a course begins at (edit.py lines the
courses of a house up with it), without it the bottom of the wall.
"""

import Rhino

from .. import units
from ..components.base import Part
from . import face as faces
from . import field, patterns, styles, trimplan

G = Rhino.Geometry
TAG = "finish"                 # Part.extra key: "siding|exterior", "trimset|interior", ...
BACKING = "siding_backing"


def tag(component, face):
    return "{}|{}".format(component, face)


def _length(v, default=None):
    return default if v is None or v == "" else units.parse_length(v)


def usable(doc, lib, params):
    """The extras without the finishes whose style can't be used, and why: [message]."""
    view = styles.library_of(doc, lib)
    out, bad = [], []
    for e in params.get("extras") or []:
        if isinstance(e, dict) and e.get("component") in ("siding", "trimset"):
            try:
                styles.resolve(view, styles.style_of(view, e))
                o = e.get("options") or {}
                [_length(o.get(k), 0.0) for k in ("from", "to", "start")]
            except (styles.StyleError, KeyError, TypeError, ValueError) as ex:
                bad.append("{}: {}".format(e.get("name") or "Finish", ex))
                continue
        out.append(e)
    return out, bad


def attach(ctx, driver_obj):
    ctx.driver_id = str(driver_obj.Id)
    ctx.finishes = {}
    ctx.cladding_replaced = False
    if not any(isinstance(e, dict) and e.get("component") in ("siding", "trimset") for e in ctx.params.get("extras") or []):
        return
    good, bad = usable(ctx.doc, ctx.lib, ctx.params)
    for m in bad:
        ctx.warn(m)
    if bad:                                  # the wall builds as it would without them
        ctx.params = dict(ctx.params, extras=good)
    if faces.replaced([(b.component, b.name) for b in ctx.bands], ctx.params):
        ctx.bands[0].component = BACKING
        ctx.cladding_replaced = True


def _front(ctx):
    """How far siding stands in front of the wall's own face (inches), None without siding."""
    es = faces.specs(ctx.params, "siding", "exterior")
    if not es:
        return None
    view = styles.library_of(ctx.doc, ctx.lib)
    T = max(patterns.projection(styles.siding(styles.style_of(view, e))) for e in es)
    return T - (ctx.bands[0].thickness / ctx.s if ctx.cladding_replaced else 0.0)


def _casing(ctx, face):
    es = faces.specs(ctx.params, "trimset", face)
    if not es:
        return None
    view = styles.library_of(ctx.doc, ctx.lib)
    return styles.trim(view, styles.style_of(view, es[0])).get("casing")


def fit_openings(ctx):
    if not getattr(ctx, "finishes", None) and not (ctx.params.get("extras")):
        return
    front, ext, inn = _front(ctx), _casing(ctx, "exterior"), _casing(ctx, "interior")
    for op in ctx.openings:
        if ext:                              # the casing covers the head flashing and the pan's drip
            op.t["head_flashing"] = None
            op.t["sill_pan"] = None
        elif front is not None and front > 0:
            for k in ("head_flashing", "sill_pan"):
                if op.t.get(k):
                    op.t[k] = dict(op.t[k], drip=front + units.parse_length(op.t[k].get("drip", "3/8")))
        if inn and inn["window"] == "frame" and op.t.get("trim"):
            op.t["trim"] = dict(op.t["trim"], stool_projection=0)


def signature(doc, lib, params, bands, openings=True):
    """What of the rest of the wall depends on its finishes. bands: [(component, name)]; openings: the wall
    has windows or doors (their stools and flashing are fitted to the finishes)."""
    view = styles.library_of(doc, lib)
    good, _ = usable(doc, lib, params)
    p = dict(params, extras=good)
    if not openings:
        return faces.replaced(bands, p), None, None
    f = [round(patterns.projection(styles.siding(styles.style_of(view, e))), 4) for e in faces.specs(p, "siding", "exterior")]
    c = []
    for fc in faces.FACES:
        es = faces.specs(p, "trimset", fc)
        r = styles.style_of(view, es[0]).get("casing") if es else None
        c.append(None if not r else (fc == "interior" and r.get("window", "frame") == "frame"))
    return faces.replaced(bands, p), max(f) if f and c[0] is None else None, tuple(c)


# -- laying out a face ----------------------------------------------------------------------------------------
class Layout(object):
    """A face with the plan of its trim (one per run) and the siding zones on it."""

    def __init__(self, face, plans, zones):
        self.face, self.plans, self.zones = face, plans, zones


class Zone(object):
    def __init__(self, spec, style, name, lo, hi, start):
        self.spec, self.style, self.name = spec, style, name
        self.lo, self.hi, self.start = lo, hi, start        # inches above the wall's base


def zones_of(view, params, face):
    out = []
    for e in faces.specs(params, "siding", face):
        o = e["options"]
        out.append(Zone(e, styles.siding(styles.style_of(view, e)), o.get("style"), _length(o.get("from"), 0.0),
                        _length(o.get("to")), _length(o.get("start"))))
    return out


def layout(ctx, face):
    """Layout of one face of a wall (cached on the context)."""
    hit = ctx.finishes.get(face)
    if hit is not None:
        return hit
    view = styles.library_of(ctx.doc, ctx.lib)
    F = faces.of(ctx, face)
    es = faces.specs(ctx.params, "trimset", face)
    ts = styles.trim(view, styles.style_of(view, es[0])) if es and ctx.lod != "schematic" else None
    zones = zones_of(view, ctx.params, face)
    plans = []
    for i, run in enumerate(F.runs):
        top = F.tops[i]
        level = F.level(i)
        P = trimplan.plan(run, F.z0, F.z1 if not level else top[0][1], ts, F.opens[i], F.holes[i], level,
                          lift=(top[0][1], top[-1][1]))
        plans.append(P)
        for m in P.warnings:
            ctx.warn(m)
    if hasattr(ctx, "join_partners"):
        ctx.join_partners.update(p for p in F.partners if p != ctx.driver_id)
    out = ctx.finishes[face] = Layout(F, plans, zones)
    return out


def region(L, i, zone):
    """field.Region of a siding zone on run i of a Layout."""
    F, P = L.face, L.plans[i]
    lo = P.lo if zone.lo <= 0 else max(P.lo, F.base + zone.lo)
    cap = 1e9 if zone.hi is None else F.base + zone.hi
    if F.level(i):
        top = min(P.hi, cap)
    else:
        top = cap_line(F.tops[i], cap)
    return field.Region(P.u0, P.u1, lo, top, P.holes)


def cap_line(line, cap):
    """The top line cut off at a height."""
    out = [(line[0][0], min(line[0][1], cap))]
    for (a, za), (b, zb) in zip(line, line[1:]):
        if (za - cap) * (zb - cap) < 0:
            out.append((a + (b - a) * (cap - za) / (zb - za), cap))
        out.append((b, min(zb, cap)))
    return out


def origin(L, zone):
    """Where the boards of a zone start: a height for horizontal boards, None (centered) for upright ones."""
    if zone.style["direction"] == "vertical":
        return None
    return L.face.z0 if zone.start is None else L.face.base + zone.start


def solids(ctx, face, component):
    """[(Solid in inches, material, role, extra, layer name)] of one kind of finish on one face."""
    L = layout(ctx, face)
    out = []
    if component == "trimset":
        for P in L.plans:
            for m in P.members:
                x = {"length": round(m.length, 3), "profile": m.profile}
                out.append((m.solid, m.material, "trim", x, "Trim"))
        return out
    for z in L.zones:
        for i, run in enumerate(L.face.runs):
            r = region(L, i, z)
            S = field.cover(run, r, z.style, origin(L, z), ctx.lod)
            if S.faces:
                out.append((S, z.style["material"], "siding", {"area": round(r.area(), 1), "pattern": z.name}, "Siding"))
    return out


# -- to Rhino ---------------------------------------------------------------------------------------------------
def mesh(S, s, ngons=True):
    """Rhino mesh of a field.Solid; s: inches -> model units; ngons: the quads of one flat face show as one."""
    m = G.Mesh()
    m.Vertices.UseDoublePrecisionVertices = True
    add = m.Vertices.Add
    for x, y, z in S.pts:
        add(x * s, y * s, z * s)
    f = m.Faces.AddFace
    for q in S.faces:
        f(*q)
    m.Normals.ComputeNormals()
    if ngons:
        m.Ngons.AddPlanarNgons(0.002 * s)
    return m


def solid(S, s, tol):
    """A trim member as a Brep with flat faces (the mesh itself when that fails)."""
    from ..stairs import build as stairbuild
    return stairbuild.solid(mesh(S, s, False), tol)[0]


def parts(ctx, component, face, strict=False):
    """strict: raise when the finish can't be laid out, else the wall builds without it and says so."""
    try:
        found = solids(ctx, face, component)
    except Exception as ex:
        if strict:
            raise
        ctx.warn("The {} on the {} face could not be laid out ({}).".format(
            "siding" if component == "siding" else "trim", face, ex))
        return []
    out = []
    for S, material, role, extra, name in found:
        g = mesh(S, ctx.s) if component == "siding" else solid(S, ctx.s, ctx.tol)
        extra[TAG] = tag(component, face)
        out.append(Part(g, material, role=role, extra=extra, layer_name=name))
    return out


def finishes_of(ctx):
    """[(component, face)] of a wall's siding and trim, in the order wall.build makes them."""
    out = []
    for e in ctx.params.get("extras") or []:
        if isinstance(e, dict) and e.get("component") in ("siding", "trimset"):
            k = (e["component"], (e.get("options") or {}).get("face", "exterior"))
            if k not in out:
                out.append(k)
    return out


def from_spec(ctx, spec):
    """Parts of one extra: siding zones on one face are built with the first of them."""
    c, f = spec["component"], (spec.get("options") or {}).get("face", "exterior")
    same = faces.specs(ctx.params, c, f)
    return parts(ctx, c, f) if same and same[0] is spec else []
