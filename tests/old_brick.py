"""The brick walls that models made before the light brick hold: every brick and joint a block of its own, every
bed joint a solid, metal ties in the air space. The plugin doesn't build these any more. The tests do, to have
something to convert and to measure against:

    with old_brick.building():
        engine.create(...)
"""

import contextlib
import hashlib

import Rhino

from mindcanvas import geo, units
from mindcanvas.components import masonry, veneer
from mindcanvas.components.base import Part

G = Rhino.Geometry


def prism(local, h):
    """Extrusion of a closed polygon (list of (x, y)) from z = 0 up to h."""
    pts = [G.Point3d(x, y, 0) for x, y in local]
    pts.append(pts[0])
    pc = G.PolylineCurve(pts)
    ext = G.Extrusion.Create(pc, h, True)
    if ext is None:
        return None
    if ext.GetBoundingBox(True).Min.Z < -1e-9:
        ext = G.Extrusion.Create(pc, -h, True)
    return ext


class OldVeneer(masonry.Veneer):
    """masonry.Veneer (the layout is the same) with an object for every piece."""

    def __init__(self, ctx, band):
        super(OldVeneer, self).__init__(ctx, band)
        self._blocks = {}

    def parts(self):
        out = self._pieces()
        if self.ctx.lod == "detail":
            out += self._old_beds()
        return out

    def _bed_joint_units(self):
        return []

    def _block(self, material, local, h):
        s = self.ctx.s
        xs = [p[0] for p in local]
        ys = [p[1] for p in local]
        w, d = max(xs) - min(xs), max(ys) - min(ys)
        is_rect = len(local) == 4 and abs(masonry._area(local) - w * d) < 1e-9 * max(1.0, w * d)
        if is_rect:
            name = "MC {} {:.4f}x{:.4f}x{:.4f}".format(material, w / s, d / s, h / s)
            local = masonry._rect(min(xs), max(xs), min(ys), max(ys))
        else:
            key = ";".join("{:.4f},{:.4f}".format(x / s, y / s) for x, y in local) + "|{:.4f}".format(h / s)
            name = "MC {} P{}".format(material, hashlib.md5(key.encode("utf-8")).hexdigest()[:10])
        idx = self._blocks.get(name)
        if idx is None:
            idx = self.ctx.block(name, [prism(local, h)], material)
            self._blocks[name] = idx
        return idx

    def _part_local(self, origin, X, Y, local, h, material, role, buried=False):
        idx = self._block(material, local, h)
        plane = G.Plane(origin, X, Y)
        return Part(material=material, role=role, block=idx,
                    xform=G.Transform.PlaneToPlane(G.Plane.WorldXY, plane))

    def _old_beds(self):
        ctx = self.ctx
        out = []
        cache = {}
        face_len = geo.offset(self.curve, self.y_face, ctx.tol).GetLength() / ctx.s
        cutters = self._bed_cutters()
        from mindcanvas.openings import core as _openings
        for c in self.courses:
            if c.bed <= self.eps:
                continue
            key = (round(c.d, 9), round(c.bed, 9))
            if key not in cache:
                cache[key] = self._strip(self.y_face - self.recess, self.y_face - c.d, c.bed)
            solids = []
            for s in cache[key]:
                b = s.DuplicateBrep()
                b.Translate(G.Vector3d(0, 0, c.z))
                solids.append(b)
            if cutters:
                solids = _openings.subtract(ctx, solids, cutters, "a bed joint")
            for b in solids:
                out.append(Part(b, self.mortar, role="mortar_bed",
                                extra={"area": round(face_len * (c.bed + c.h) / ctx.s, 3)}))
        return out

    def _strip(self, y_a, y_b, h):
        """Solids of the strip y_a..y_b (veneer offsets) from z = 0 to h, stopped at join cuts."""
        ctx = self.ctx
        J = getattr(ctx, "joins", None)
        if J is not None and J.ends and not ctx.curve.IsClosed:
            from mindcanvas.joins import geom as jgeom
            return jgeom.band_solids(ctx, self.sign * y_a, self.sign * y_b, 0.0, h, notch=False)
        return geo.band_solids(self.curve, y_a, y_b, 0.0, h, ctx.tol)

    def _bed_cutters(self):
        ctx = self.ctx
        out = []
        for mo, xa, xb, za, zb in self._bed_cuts():
            y0, y1 = sorted((mo.wy(self.y_face + ctx.u(1)), mo.wy(self.y_face - self.D - ctx.u(1))))
            out.append(mo.op.cutter(ctx, xa, xb, za, zb, y0, y1))
        return out

    def _section_block(self, name, poly_yz, w, material):
        """Block: a (y, z) section extruded along X from 0 to w (local Y = veneer y - y_face)."""
        from mindcanvas.openings import geom as og
        key = "MC {} {} {}".format(material, name, hashlib.md5(
            (";".join("{:.4f},{:.4f}".format(y / self.ctx.s, z / self.ctx.s) for y, z in poly_yz)
             + "|{:.4f}".format(w / self.ctx.s)).encode("utf-8")).hexdigest()[:10])
        idx = self._blocks.get(key)
        if idx is None:
            b = og.extrude([G.Point3d(0, y, z) for y, z in poly_yz], G.Vector3d(w, 0, 0), self.ctx.tol)
            idx = self.ctx.block(key, [b], material)
            self._blocks[key] = idx
        return idx

    def _place_section(self, fr, poly_rel, z_ref, material, role):
        o, X, Y, l = fr[:4]
        idx = self._section_block(role, poly_rel, l, material)
        plane = G.Plane(G.Point3d(o.X, o.Y, z_ref), X, Y)
        return Part(material=material, role=role, block=idx, xform=G.Transform.PlaneToPlane(G.Plane.WorldXY, plane))


def _cyl(p0, p1, r):
    axis = p1 - p0
    h = axis.Length
    if h < 1e-9:
        return None
    return G.Cylinder(G.Circle(G.Plane(p0, axis), r), h).ToBrep(True, True)


def tie_geometry(s, gap, emb, screw, wire):
    """Adjustable eye & pintle tie, inches -> model units by s. Origin on the backup face at
    the bed joint centerline; X along the wall, Y toward the brick, Z up."""
    P = lambda x, y, z: G.Point3d(x * s, y * s, z * s)
    r = wire * 0.5 * s
    out = []
    plate_t = 0.105
    out.append(G.Box(G.Plane.WorldXY, G.Interval(-0.625 * s, 0.625 * s), G.Interval(0, plate_t * s),
                     G.Interval(0.5 * s, 3.5 * s)).ToBrep())
    out.append(_cyl(P(0, plate_t + 0.12, 2.75), P(0, -screw, 2.75), 0.11 * s))
    out.append(_cyl(P(0, plate_t, 2.75), P(0, plate_t + 0.12, 2.75), 0.25 * s))
    eye_y = max(0.3, min(0.75, gap * 0.4))
    ring_r = 0.22
    yp = eye_y + ring_r
    for x in (-0.5, 0.5):
        out.append(_cyl(P(x, plate_t, 1.25), P(x, eye_y, 1.25), r))
        tor = G.Torus(G.Plane(P(x, yp, 1.25), G.Vector3d.ZAxis), ring_r * s, r * 0.9)
        out.append(G.Brep.CreateFromSurface(tor.ToNurbsSurface()))
        out.append(_cyl(P(x, yp, 0), P(x, yp, 1.85), r))
        out.append(_cyl(P(x, yp, 0), P(x, emb, 0), r))
        out.append(G.Brep.CreateFromSphere(G.Sphere(P(x, yp, 0), r)))
        out.append(G.Brep.CreateFromSphere(G.Sphere(P(x, emb, 0), r)))
    out.append(_cyl(P(-0.5, emb, 0), P(0.5, emb, 0), r))
    return [g for g in out if g is not None]


def _framing(ctx, st):
    """The studs the ties are screwed to: the nearest framing layer behind the brick, else the core."""
    vb, sg = st.vb, st.sign
    behind = sorted([b for b in ctx.bands if (b.index - vb.index) * sg > 0], key=lambda b: b.index * sg)
    for test in (lambda b: b.component == "framing", lambda b: b.spec.get("core")):
        for b in behind:
            if test(b):
                return b
    return None


def _stations(ctx, framing, spacing):
    """Distances along ctx.curve (from its start) for tie columns."""
    crv = ctx.curve
    L = crv.GetLength()
    cands = None
    if framing is not None and framing.component == "framing":
        try:
            from mindcanvas.components.framing import stud_stations
            cands = list(stud_stations(ctx, framing))
        except Exception as e:  # framing missing or failed: fall back to 16" o.c.
            ctx.warn("Brick ties: stud stations unavailable ({}); using 16\" o.c.".format(e))
    if not cands:
        step = ctx.u(16)
        cands = [i * step for i in range(int(L / step) + 1)]
    t0 = crv.Domain.T0
    kinks = [crv.GetLength(G.Interval(t0, t)) for t in geo.kink_parameters(crv)]
    if crv.IsClosed:
        kinks += [0.0, L]
    clear = ctx.u(3)
    ok = []
    for s in sorted(cands):
        if not crv.IsClosed and (s < clear or s > L - clear):
            continue
        if any(abs(s - k) < clear for k in kinks):
            continue
        if not ok or s - ok[-1] > ctx.u(1):
            ok.append(s)
    chosen = []
    i = 0
    eps = ctx.u(0.05)
    while i < len(ok):
        if not chosen:
            chosen.append(ok[i])
            i += 1
            continue
        best = None
        k = i
        while k < len(ok) and ok[k] - chosen[-1] <= spacing + eps:
            best = k
            k += 1
        best = i if best is None else best
        chosen.append(ok[best])
        i = best + 1
    return chosen


def build_ties(ctx, vb, o, material=None):
    if ctx.lod != "detail":
        return []
    st = veneer.Stack(ctx, vb)
    v = st.v
    s = ctx.s
    material = o.get("material", material or "Brick Tie")
    if st.backup is None:
        ctx.warn("{}: no backup layer behind the brick; no ties.".format(vb.name))
        return []
    if st.gap < ctx.u(0.5):
        ctx.warn("{}: less than 1/2\" air space behind the brick; no ties.".format(vb.name))
        return []
    sv, sh, first = ctx.u(o.get("spacing_v", 16)), ctx.u(o.get("spacing_h", 24)), ctx.u(o.get("first", 16))
    cover = ctx.u(o.get("cover", "5/8"))
    wire = units.parse_length(o.get("wire", "3/16"))
    beds = [(c.z, c.z + c.bed) for c in v.courses[1:]]
    if not beds:
        return []
    top = v.courses[-1].top
    rows = []
    z = v.z0 + first
    while z < top - ctx.u(4):
        zb = min(beds, key=lambda b: abs(0.5 * (b[0] + b[1]) - z))
        zm = 0.5 * (zb[0] + zb[1])
        if not rows or zm - rows[-1] > ctx.tol:
            rows.append(zm)
        z += sv
    framing = _framing(ctx, st)
    stations = _stations(ctx, framing, sh)
    if not rows or not stations:
        return []
    if framing is not None:
        tip = st.near(framing) - ctx.u(0.75)
    else:
        tip = st.y_bk - ctx.u(1.5)
    gap_in = st.gap / s
    emb_in = (st.y_face - cover - st.y_bk) / s
    screw_in = (st.y_bk - tip) / s
    name = "MC {} g{:.4f} e{:.4f} s{:.4f} w{:.4f}".format(material, gap_in, emb_in, screw_in, wire)
    idx = ctx.block(name, tie_geometry(s, gap_in, emb_in, screw_in, wire), material)
    crv = ctx.curve
    sg = st.sign
    frames = []
    for sta in stations:
        ok, t = crv.LengthParameter(sta)
        if ok:
            frames.append(geo.frame_at(crv, t))
    # openings: no ties inside; an extra column beside each jamb if none is within 12"
    mos = v.mos
    extra = []
    for mo in mos:
        for sgn in (-1, 1):
            s_j = mo.op.s + sgn * (mo.hx + ctx.u(8))
            near = any(mo.hx + ctx.u(2) < sgn * (s - mo.op.s) <= mo.hx + ctx.u(12) for s in stations)
            if 0 < s_j < crv.GetLength() and not near:
                ok, t = crv.LengthParameter(s_j)
                if ok:
                    extra.append((geo.frame_at(crv, t), mo))

    def blocked(p):
        for mo in mos:
            x, y, z = mo.op.local(p)
            if -mo.hx - ctx.u(2) < x < mo.hx + ctx.u(2) and mo.z_support - ctx.u(1) < z < mo.head_top + ctx.u(2):
                return True
        return False

    stagger = bool(o.get("stagger", False))
    parts = []

    def tie(f, zr):
        p = f.Origin + f.YAxis * (sg * st.y_bk)
        p = G.Point3d(p.X, p.Y, zr)
        if blocked(p):
            return
        plane = G.Plane(p, f.XAxis * sg, f.YAxis * sg)
        parts.append(Part(material=material, role="brick_tie", block=idx,
                          xform=G.Transform.PlaneToPlane(G.Plane.WorldXY, plane),
                          extra={"embed": round(emb_in - gap_in, 3)}))

    for ri, zr in enumerate(rows):
        use = frames[ri % 2::2] if (stagger and len(frames) > 2) else frames
        for f in use:
            tie(f, zr)
        for f, mo in extra:
            if mo.z_support - ctx.u(4) < zr < mo.z_top + ctx.u(12):
                tie(f, zr)
    return parts


@contextlib.contextmanager
def building():
    """While this is open, walls get their old bricks (and ties) back."""
    was = masonry.Veneer, veneer.accessories

    def accessories(ctx, band):
        o = ctx.options(band).get("ties", True)
        return (build_ties(ctx, band, o if isinstance(o, dict) else {}) if o else []) + was[1](ctx, band)

    masonry.Veneer, veneer.accessories = OldVeneer, accessories
    try:
        yield
    finally:
        masonry.Veneer, veneer.accessories = was
