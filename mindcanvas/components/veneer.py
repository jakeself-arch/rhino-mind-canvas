"""Brick veneer accessories: through-wall flashing, shelf angles, soft joints. Ties are not modeled.

Every masonry layer builds its own accessories from its options (so per-wall layer stacks work):
    base   "ledge" (default) | "shelf_angle" | false | {support: ledge | shelf_angle | none,
           angle: auto | "L4x4x3/8", material "Flashing", thickness 1/32, upturn 8,
           slope 1/2 (drop across the air space), drip 3/8 (past the brick face),
           top: {"soft_joint": "3/8", "angle": "auto"} - soft joint + shelf angle above the veneer}
           Only for brick whose exposed face is the exterior.

The brick's exposed face (exterior or interior, see masonry.exposed_side), the air space and the
backup (first solid layer behind the brick) are found from ctx.bands.
An assembly extra with component "veneer_base" does the same for every masonry layer (or the one named by
option "veneer") with the extra's options; the layers then skip their own.
LOD: flashing at detail, shelf angles from design up.
"""

import copy
import math

import Rhino

from .. import geo, units
from . import masonry
from .base import Component, Part, register

G = Rhino.Geometry


class Stack(object):
    """Brick, air space and backup positions for one masonry band, in the veneer's own
    offsets (masonry.Veneer: positive = toward the exposed face)."""

    def __init__(self, ctx, vb):
        self.vb = vb
        v = self.v = masonry.layout(ctx, vb)
        sg = self.sign = v.sign
        behind = sorted([b for b in ctx.bands if (b.index - vb.index) * sg > 0], key=lambda b: b.index * sg)
        self.backup = None
        for b in behind:
            if b.component != "void" and b.thickness > ctx.tol:
                self.backup = b
                break
        self.y_face = v.y_face
        self.y_back = v.y_face - v.D
        self.y_bk = self.near(self.backup) if self.backup else None

    def near(self, b):
        """Offset of the face of band b that looks toward the brick."""
        return b.d_ext if self.sign > 0 else -b.d_int

    @property
    def gap(self):
        return None if self.y_bk is None else self.y_back - self.y_bk


# -- base: flashing, shelf angle, soft joint --------------------------------
def thicken(path, t):
    """Polygon of a sheet of thickness t lying on the LEFT of a (y, z) polyline."""
    segs = []
    for (y0, z0), (y1, z1) in zip(path, path[1:]):
        dy, dz = y1 - y0, z1 - z0
        l = math.hypot(dy, dz)
        segs.append((-dz / l, dy / l))
    offs = []
    for i, (y, z) in enumerate(path):
        if i == 0:
            n, k = segs[0], t
        elif i == len(path) - 1:
            n, k = segs[-1], t
        else:
            a, b = segs[i - 1], segs[i]
            n = (a[0] + b[0], a[1] + b[1])
            ln = math.hypot(*n)
            n = (n[0] / ln, n[1] / ln)
            k = t / max(0.2, n[0] * b[0] + n[1] * b[1])
        offs.append((y + n[0] * k, z + n[1] * k))
    return list(path) + offs[::-1]


def _angles(lib):
    out = []
    for name, p in lib.data["profiles"].items():
        if p.get("type") == "angle" and p.get("family") == "steel_angle":
            out.append((units.parse_length(p["a"]), name, p))
    return sorted(out, key=lambda c: (c[0], c[1]))


def _angle(ctx, st, choice):
    lib = ctx.lib
    if choice and choice != "auto":
        return choice, lib.profile(choice)
    cands = _angles(lib)
    if not cands:
        raise ValueError("no steel_angle profiles in the library")
    s = ctx.s
    need = (st.y_back - st.y_bk + st.v.D * 2.0 / 3.0) / s
    most = (st.y_face - st.y_bk) / s - 0.25
    fits = [c for c in cands if need - 1e-6 <= c[0] <= most + 1e-6]
    if fits:
        return fits[0][1], fits[0][2]
    bigger = [c for c in cands if c[0] >= need - 1e-6]
    pick = bigger[0] if bigger else cands[-1]
    ctx.warn("Shelf angle: no angle gives 2/3 bearing within the brick face; using {}.".format(pick[1]))
    return pick[1], pick[2]


def _support(ctx, st, o, zl, support, material, angle_choice=None):
    detail = ctx.lod == "detail"
    tf = ctx.u(o.get("thickness", "1/32"))
    crv = st.v.curve
    parts = []
    length_in = round(geo.offset(crv, st.y_face, ctx.tol).GetLength() / ctx.s, 3)
    if support == "shelf_angle":
        name, p = _angle(ctx, st, angle_choice or o.get("angle", "auto"))
        a, b, t = [ctx.u(p[k]) for k in ("a", "b", "t")]
        zt = zl - tf
        yh = st.y_bk
        poly = [(yh, zt), (yh + a, zt), (yh + a, zt - t), (yh + t, zt - t), (yh + t, zt - b), (yh, zt - b)]
        mat = o.get("angle_material", "Steel Angle")
        for s_ in masonry.profile_solids(ctx, poly, crv):
            parts.append(Part(s_, mat, role="shelf_angle", extra={"profile": name, "length": length_in}))
    elif support not in ("ledge", "none"):
        ctx.warn("Veneer base: unknown support '{}'.".format(support))
    if detail:
        up, rise = ctx.u(o.get("upturn", 8)), ctx.u(o.get("slope", "1/2"))
        drip = ctx.u(o.get("drip", "3/8"))
        zf = zl - tf
        path = [(st.y_bk, zl + up), (st.y_bk, zf + rise), (st.y_back, zf),
                (st.y_face + drip - ctx.u(0.25), zf), (st.y_face + drip, zf - ctx.u(0.25))]
        if st.gap < rise * 1.5:
            path = [path[0], (st.y_bk, zf)] + path[3:]
        for s_ in masonry.profile_solids(ctx, thicken(path, tf), crv):
            parts.append(Part(s_, material, role="flashing", extra={"length": length_in}))
    return parts


def _soft_joint(ctx, st, o, top, material):
    g = ctx.u(top.get("soft_joint", "3/8"))
    zt = st.v.courses[-1].top if st.v.courses else st.v.z1
    crv = st.v.curve
    parts = []
    if ctx.lod == "detail":
        yf = st.y_face
        seal = [(yf - ctx.u(0.375), zt), (yf - ctx.u(0.0625), zt), (yf - ctx.u(0.0625), zt + g),
                (yf - ctx.u(0.375), zt + g)]
        for s_ in masonry.profile_solids(ctx, seal, crv):
            parts.append(Part(s_, top.get("sealant", "Sealant"), role="sealant"))
        rw = ctx.u(top.get("rod", "1/2"))
        cy, cz = yf - ctx.u(0.375) - rw * 0.5, zt + g * 0.5
        rod = [(cy + 0.5 * rw * math.cos(a), cz + 0.5 * g * 0.98 * math.sin(a))
               for a in [i * math.pi / 8 for i in range(16)]]
        for s_ in masonry.profile_solids(ctx, rod, crv):
            parts.append(Part(s_, top.get("backer", "Backer Rod"), role="backer_rod"))
    name, p = _angle(ctx, st, top.get("angle", "auto"))
    zl = zt + g + ctx.u(p["t"]) + ctx.u(o.get("thickness", "1/32"))
    return parts + _support(ctx, st, o, zl, "shelf_angle", material, name)


def _feet(ctx, v):
    """[(curve in the veneer's direction, z)]: the foot of every strip of a wall zone's brick."""
    from ..zones import build as zones
    rows = []
    for q in v.region.strips:
        if rows and abs(rows[-1][1] - q.s0) < ctx.tol and abs(rows[-1][2] - q.z0) < ctx.tol:
            rows[-1][1] = q.s1
        else:
            rows.append([q.s0, q.s1, q.z0])
    out = []
    for s0, s1, z in rows:
        c = zones.piece(ctx, s0, s1, clad=True).curve
        if v.sign < 0:
            c = c.DuplicateCurve()
            c.Reverse()
        out.append((c, z))
    return out


def build_base(ctx, vb, o, material=None):
    if ctx.lod == "schematic":
        return []
    st = Stack(ctx, vb)
    if st.sign < 0:
        return []   # interior-exposed brick: no flashing / shelf angle
    if st.backup is None:
        ctx.warn("{}: no backup layer behind the brick; no flashing.".format(vb.name))
        return []
    material = o.get("material", material or "Flashing")
    support = str(o.get("support", "ledge")).lower()
    if st.v.region is None:
        parts = _support(ctx, st, o, st.v.z0, support, material)
    else:                       # a wall zone: along the foot of every strip
        parts = []
        for c, z in _feet(ctx, st.v):
            s2 = copy.copy(st)
            s2.v = copy.copy(st.v)
            s2.v.curve = c
            parts += _support(ctx, s2, o, z, support, material)
    doors = [mo for mo in st.v.mos if mo.op.door or mo.op.open_bottom]
    if doors:   # base flashing / shelf angle stop at door openings
        from ..openings import core as openings
        cutters = [mo.op.cutter(ctx, -mo.hx, mo.hx, min(st.v.z0, mo.op.rz0) - ctx.u(24), mo.op.rz1) for mo in doors]
        cut = []
        for p in parts:
            for g in openings.subtract(ctx, [p.geometry], cutters, "the veneer base"):
                cut.append(Part(g, p.material, role=p.role, extra=dict(p.extra)))
        parts = cut
    top = o.get("top")
    if top and st.v.region is None:
        parts += _soft_joint(ctx, st, o, top if isinstance(top, dict) else {"soft_joint": "3/8"}, material)
    return parts


def _opts(value, key=None):
    if isinstance(value, dict):
        return value
    if key and isinstance(value, str):
        return {key: value}
    return {}


def accessories(ctx, band):
    """The base owned by a masonry layer (skipped when an assembly extra provides it)."""
    extras = set(e.get("component") for e in ctx.assembly.get("extras", []))
    o = ctx.options(band)
    out = []
    base = o.get("base", "ledge")
    if base and "veneer_base" not in extras:
        out += build_base(ctx, band, _opts(base, "support"))
    return out


@register
class BrickTies(Component):
    """Ties are not modeled. The name stays, so assemblies saved with this extra still load and build."""
    name = "brick_ties"

    def build(self, ctx, band):
        return []


@register
class VeneerBase(Component):
    """Assembly extra: flashing / shelf angle under every exterior-exposed masonry layer."""
    name = "veneer_base"

    def build(self, ctx, band):
        o = ctx.options(band)
        out = []
        for vb in masonry.masonry_bands(ctx, o.get("veneer")):
            out += build_base(ctx, vb, o, band.material)
        return out
