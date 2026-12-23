"""Floor layer builders. Every band of a floor is horizontal: band.d_ext = top z, band.d_int =
bottom z (model units). Components (layer "component"):

    solid, membrane   slab over the boundary (option inset: inches inward, e.g. ceilings; with
                      walls along the boundary the inset follows each wall's interior face)
    void              nothing
    joists            rim + joists (design), + blocking / bridging + cavity fill (detail)
    deck              composite metal deck (ribs across the joists) + concrete in its flutes

Schematic LOD: every layer is a plain slab (joists: one framing slab).
"""

import Rhino

from .. import geo, hgeo, pieces, profiles, units
from ..components import framing as wallframing
from ..components.base import Part
from . import joists as jmod
from . import truss

G = Rhino.Geometry


def layout(ctx, band):
    cache = ctx.__dict__.setdefault("_mc_joists", {})
    if band.index not in cache:
        cache[band.index] = jmod.JoistLayout(ctx, band)
    return cache[band.index]


def region_curve(ctx, inset=0.0):
    if inset > ctx.tol:
        return geo.offset(ctx.curve, -inset, ctx.tol)
    return ctx.curve


def _area_in2(ctx, crv):
    amp = G.AreaMassProperties.Compute(crv)
    return amp.Area / (ctx.s * ctx.s) if amp else 0.0


def slab(ctx, z0, z1, inset=0.0):
    crv = region_curve(ctx, inset)
    regions = G.Brep.CreatePlanarBreps(crv, ctx.tol) or []
    return [geo.extrude_region(r, z0, z1 - z0, ctx.tol) for r in regions], crv


def edge_slab(ctx, z0, z1, poly, dists):
    """Slab over the boundary polygon (CCW) with every edge moved inward by its own distance
    (joins: ceilings and finish floors stop at the walls along each edge)."""
    pts = hgeo.offset_edges(poly, [-d for d in dists])
    crv = G.PolylineCurve([G.Point3d(x, y, 0) for x, y in pts + [pts[0]]])
    regions = G.Brep.CreatePlanarBreps(crv, ctx.tol) or []
    return [geo.extrude_region(r, z0, z1 - z0, ctx.tol) for r in regions], crv


def solid(ctx, band):
    if band.index in getattr(ctx, "absorbed", {}):
        return []          # a concrete topping poured with the deck flutes (see deck)
    o = ctx.options(band)
    joined = getattr(ctx, "join_insets", {}).get(band.index)
    if joined is not None:
        breps, crv = edge_slab(ctx, band.d_int, band.d_ext, *joined)
    else:
        breps, crv = slab(ctx, band.d_int, band.d_ext, ctx.u(o.get("inset", 0) or 0))
    extra = {"area": round(_area_in2(ctx, crv), 2)}
    role = o.get("role") or ("membrane" if band.component == "membrane" else "solid")
    return [Part(b, band.material, role=role, extra=dict(extra)) for b in breps]


# -- joists -------------------------------------------------------------------------------------
def joists(ctx, band):
    lay = layout(ctx, band)
    if ctx.lod == "schematic":
        breps, crv = slab(ctx, band.d_int, band.d_ext)
        return [Part(b, lay.material, role="framing") for b in breps]
    kit = pieces.Kit(ctx, "MC Floor", "the floor")
    for p in _rim(ctx, lay):
        kit.put(p)
    _joists(ctx, lay, kit)
    if ctx.lod == "detail":
        _cavity(ctx, lay, _blocking(ctx, lay, kit), kit)
    return kit.parts()


def _rim(ctx, lay):
    z0, z1 = lay.z0, lay.z1
    L_in = round(ctx.curve.GetLength() / ctx.s, 4)
    if lay.metal:
        solids = wallframing._channel(ctx, 0.0, -lay.leg, z0, z1, lay.t, "int")
        member = lay.name("rim", lay.rim_name)
        return [Part(b, lay.rim_material, role="rim_joist", extra={"length": L_in, "member": member}) for b in solids]
    out = []
    member = lay.name("rim", lay.rim_name)
    for i in range(lay.plies):
        for b in ctx.solids(-i * lay.ply_t, -(i + 1) * lay.ply_t, z0, z1):
            out.append(Part(b, lay.rim_material, role="rim_joist", extra={"length": L_in, "member": member}))
    return out


def _joists(ctx, lay, kit):
    s, member = ctx.s, lay.name("joist", lay.joist_name)
    short = lay.joist_name.replace('"', "in")
    if lay.joist.get("type") == "truss":
        p, hw, z = lay.joist, 0.5 * lay.w, lay.z0
        head = "MC Truss {} [{}]".format(short, "x".join("{:g}".format(v) for v in truss.sizes(p).values()))

        def make(L_in):
            return [hgeo.prism_xz([(x * s, y * s) for x, y in poly], -hw, hw, ctx.tol) for _, poly in truss.members(L_in, p)]
    else:
        loops, z = profiles.build(lay.joist, s), lay.z0 + lay.t + 0.5 * lay.D
        plane = G.Plane(G.Point3d(0, 0, 0), G.Vector3d.YAxis, G.Vector3d.ZAxis)       # extrudes along +x
        head = "MC Joist {} [{}]".format(short, wallframing._dims(lay.joist))

        def make(L_in):
            return geo.extrude_profile(loops[0], plane, L_in * s)
    for y, x0, x1 in lay.joists:
        L_in = round((x1 - x0) / s, 4)
        kit.add("{} L{:.4f}".format(head, L_in), lambda L=L_in: make(L), lay.frame.xform, (x0, y, z), lay.material, "joist",
                {"length": L_in, "member": member})


def _blocking(ctx, lay, kit):
    """Rows of blocking between joists (wood: joist stock; metal: C pieces + a flat strap under the bottom flanges).
    Returns the world plan rectangles of the blocks."""
    rows = lay.rows() if lay.opt("blocking", True) else []
    w, D, s = lay.w, lay.D, ctx.s
    z0 = lay.z0 + lay.t
    member = lay.name("blocking", lay.joist_name)
    rects = []
    pad = ctx.u(1.0 / 16) if lay.metal else 0.0
    head = "MC Blocking {} [{}]".format(lay.joist_name.replace('"', "in"), wallframing._dims(lay.joist))
    if lay.metal:
        loops = profiles.build(lay.joist, s)
        plane = G.Plane(G.Point3d(0, 0, 0), -G.Vector3d.XAxis, G.Vector3d.ZAxis)   # extrudes along +y

    def make(L):
        if not lay.metal:
            return hgeo.prism_xz([(-0.5 * w, 0), (0.5 * w, 0), (0.5 * w, D), (-0.5 * w, D)], 0.0, L, ctx.tol)
        b = geo.extrude_profile(loops[0], plane, L)
        b.Translate(G.Vector3d(0, 0, 0.5 * D))
        return b

    for x in rows:
        pairs = lay.neighbors(x, 0.5 * w)
        for ya, yb in pairs:
            L = (yb - ya) - w - 2 * pad
            if L < ctx.u(2):
                continue
            L_in = round(L / s, 4)
            kit.add("{} L{:.4f}".format(head, L_in), lambda L=L: make(L), lay.frame.xform, (x, ya + 0.5 * w + pad, z0), lay.material,
                    "blocking", {"length": L_in, "member": member}, group="blocking")
            hw = 0.5 * w + ctx.u(1.0 / 16)
            rects.append(G.PolylineCurve([lay.frame.world(xx, yy) for xx, yy in (
                (x - hw, ya), (x + hw, ya), (x + hw, yb), (x - hw, yb), (x - hw, ya))]))
        if lay.metal and pairs and lay.sys.get("strap"):
            _straps(ctx, lay, kit, x, pairs, z0)
    return rects


def _straps(ctx, lay, kit, x, pairs, z0):
    sp, w = ctx.lib.profile(lay.sys["strap"]), lay.w
    sw, st = ctx.u(sp["width"]), ctx.u(sp["depth"])
    runs = []
    for ya, yb in pairs:
        if runs and abs(runs[-1][1] - ya) < 1e-9:
            runs[-1][1] = yb
        else:
            runs.append([ya, yb])
    for ya, yb in runs:
        L = yb - ya + w
        L_in = round(L / ctx.s, 4)
        kit.add("MC Strap {:g}x{:g} L{:.4f}".format(sw / ctx.s, st / ctx.s, L_in),
                lambda L=L: hgeo.prism_xz([(-0.5 * sw, -st), (0.5 * sw, -st), (0.5 * sw, 0), (-0.5 * sw, 0)], 0.0, L, ctx.tol),
                lay.frame.xform, (x, ya - 0.5 * w, z0), lay.material, "bridging",
                {"length": L_in, "member": lay.name("strap", lay.sys["strap"])}, group="straps")


def _cavity(ctx, lay, block_rects, kit):
    """Insulation between the joists and the blocking: one object."""
    fill = lay.opts.get("cavity_fill")
    if not fill or not lay.joists:
        return
    depth = min(ctx.u(lay.opts.get("fill_depth") or 1e6), lay.D)
    z0 = lay.z0 + lay.t
    outer = G.PolylineCurve([lay.frame.world(x, y) for x, y in lay.inner + [lay.inner[0]]])
    cutters = lay.plan_rects(ctx.u(0.25)) + list(block_rects)
    try:
        found = G.Curve.CreateBooleanDifference(outer, cutters, ctx.tol) or []
    except Exception:
        found = []
    if not found:
        ctx.warn("Cavity fill between the joists failed; skipped.")
        return
    for crv in found:
        a = _area_in2(ctx, crv) if crv.IsClosed else 0.0
        if a < 4.0:
            continue
        ok, pl = crv.TryGetPolyline()
        pts = [lay.frame.local(p) for p in pl] if ok else []
        if not pts:                                                  # curved: no two are alike
            for r in G.Brep.CreatePlanarBreps(crv, ctx.tol) or []:
                kit.put(Part(geo.extrude_region(r, z0, depth, ctx.tol), fill, role="insulation", extra={"area": round(a, 2)}))
            continue
        x, y = min(p.X for p in pts), min(p.Y for p in pts)
        poly = hgeo.ccw([(p.X - x, p.Y - y) for p in pts[:-1]])
        k = min(range(len(poly)), key=lambda i: (round(poly[i][0] + poly[i][1], 5), round(poly[i][0], 5)))
        poly = poly[k:] + poly[:k]                                    # the same outline has the same name wherever it starts
        kit.add("MC Floor Fill #{}".format(pieces.tag([(px / ctx.s, py / ctx.s) for px, py in poly], depth / ctx.s, fill)),
                lambda poly=poly: hgeo.prism_plan(poly, 0.0, depth, ctx.tol), lay.frame.xform, (x, y, z0), fill, "insulation",
                {"area": round(a, 2)}, group="fill")


# -- composite metal deck -----------------------------------------------------------------------
def deck(ctx, band):
    o = ctx.options(band)
    fill = o.get("fill", "Concrete")
    if ctx.lod == "schematic":
        breps, crv = slab(ctx, band.d_int, band.d_ext)
        return [Part(b, fill or band.material, role="deck_fill") for b in breps]
    p = ctx.lib.profile(o.get("profile", "1-1/2\" Composite Deck, 20 ga"))
    u = ctx.u
    h = band.thickness
    P, wb, wt, t = u(p["pitch"]), u(p["bottom"]), u(p["top"]), u(p["t"])
    s = 0.5 * (P - wb - wt)
    if abs(u(p["depth"]) - h) > ctx.tol * 10:
        ctx.warn("Deck layer is {} thick but the {} ribs are {} deep.".format(
            units.format_inches(h / ctx.s), o.get("profile"), units.format_inches(units.parse_length(p["depth"]))))
    frame = hgeo.Frame(ctx.jdir)
    poly = hgeo.ccw(ctx.local_poly(frame))
    xa, ya, xb, yb = hgeo.bbox(poly)
    z0 = band.d_int
    path, fills = [], []
    x = xa
    while x < xb + P:
        path += [(x, z0), (x + wb, z0), (x + wb + s, z0 + h - t), (x + wb + s + wt, z0 + h - t)]
        fills.append([(x - s, z0 + h), (x, z0 + t), (x + wb, z0 + t), (x + wb + s, z0 + h)])
        x += P
    steel = hgeo.thicken(path, t, 1)
    under, over = path, steel[len(path):][::-1]                 # the steel's lower and upper side
    z_top = getattr(ctx, "deck_top", {}).get(band.index)        # one pour: flutes + the topping above
    if z_top is not None:
        fills = [(over, [(over[0][0], z_top), (over[-1][0], z_top)])]
    else:
        fills = [(f, [f[0], f[-1]]) for f in fills]

    def clip(low, high):
        pl = hgeo.clip_halfplane(list(low) + list(high)[::-1], lambda q: q[0] - xa)
        return hgeo.clip_halfplane(pl, lambda q: xb - q[0]) if pl else pl

    if hgeo.is_rect(poly, ctx.tol):
        breps = [hgeo.prism_xz(clip(under, over), ya, yb, ctx.tol)]
        shapes = [f for f in (clip(*f) for f in fills) if f and len(f) >= 3 and abs(hgeo.area(f)) > (ctx.u(0.05)) ** 2]
        fill_breps = [hgeo.prism_xz(f, ya, yb, ctx.tol) for f in shapes]
    else:
        breps = hgeo.band_over(poly, under, over, ctx.tol)
        fill_breps = [hgeo.band_over(poly, low, high, ctx.tol) for low, high in fills]
        if not breps or None in fill_breps:
            ctx.warn("Deck could not be trimmed to the boundary; built as slabs.")
            b1, _ = slab(ctx, z0, z0 + t)
            b2, _ = slab(ctx, z0 + t, band.d_ext if z_top is None else z_top)
            return [Part(b, band.material, role="deck") for b in b1] + [Part(b, fill, role="deck_fill") for b in b2 if fill]
        fill_breps = [b for bs in fill_breps for b in bs]
    out = []
    area = round(_area_in2(ctx, ctx.curve), 2)
    if None in breps or None in fill_breps:
        ctx.warn("A piece of the floor could not be built and was left out: deck.")
    for b in breps:
        if b is not None:
            b.Transform(frame.xform)
            out.append(Part(b, band.material, role="deck", extra={"area": area, "member": o.get("profile")}))
    if fill:
        for b in fill_breps:
            if b is not None:
                b.Transform(frame.xform)
                out.append(Part(b, fill, role="deck_fill"))
    return out


BUILDERS = {
    "solid": solid,
    "membrane": solid,
    "void": lambda ctx, band: [],
    "joists": joists,
    "framing": joists,
    "deck": deck,
}


def build_band(ctx, band):
    fn = BUILDERS.get(band.component)
    if fn is None:
        raise KeyError("Unknown floor component '{}'. Known: {}".format(band.component, ", ".join(sorted(BUILDERS))))
    return fn(ctx, band)
