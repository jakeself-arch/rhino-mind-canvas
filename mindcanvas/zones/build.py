"""Zones in a wall build (called from kinds/wall.py).

    attach(ctx, driver_obj, place)   after the wall's own layers are placed: ctx.zoned = Zoned, the context of
                                     the wall's own style limited to what it covers
    build(ctx)                       the Parts of every zone and of the joints between them

A zone gets a context of its own (a copy of the wall's, with the zone's layers). Its `region` says what it covers;
BuildContext.z_range and openings.core.cut read it, framing and brick follow its strips. Layers that zones on each
other share move to a context whose region is the union of theirs.
"""

import copy
import json

from .. import geo, library, units
from ..components.base import LayerBand
from . import model

RAISE_IN = 1.5            # a shadow gap goes this deep: layers in front of it start above the gap


class Strip(object):
    """A stretch of a region in model units: s along ctx.curve, z world. on_base / on_top: it ends at the
    wall's base / top, where the layer options extend_bottom / extend_top and floors and roofs move it."""
    __slots__ = ("s0", "s1", "z0", "z1", "on_base", "on_top")

    def __init__(self, s0, s1, z0, z1, on_base, on_top):
        self.s0, self.s1, self.z0, self.z1, self.on_base, self.on_top = s0, s1, z0, z1, on_base, on_top

    def __repr__(self):
        return "<{:.3f}..{:.3f} x {:.3f}..{:.3f}{}{}>".format(self.s0, self.s1, self.z0, self.z1,
                                                              " base" if self.on_base else "", " top" if self.on_top else "")


class Region(object):
    def __init__(self, strips, length):
        self.strips, self.length = strips, length

    @property
    def z0(self):
        return min(q.z0 for q in self.strips)

    @property
    def z1(self):
        return max(q.z1 for q in self.strips)

    def at(self, s):
        """The strip over a station (the nearest one at a boundary), None where the region has nothing."""
        best = None
        for q in self.strips:
            d = max(q.s0 - s, s - q.s1, 0.0)
            if d <= 1e-6 * max(1.0, self.length) and (best is None or min(s - q.s0, q.s1 - s) > best[0]):
                best = (min(s - q.s0, q.s1 - s), q)
        return best[1] if best else None

    def over(self, a, b):
        """The strips that share some length with a..b."""
        return [q for q in self.strips if q.s1 > a + 1e-9 and q.s0 < b - 1e-9]

    def plain(self, eps):
        """One rectangle over the whole wall: nothing has to be cut to it."""
        q = self.strips[0]
        return len(self.strips) == 1 and q.s0 <= eps and q.s1 >= self.length - eps

    def with_ends(self, dz0, dz1):
        """The region with its strips at the wall's base lowered by dz0, those at its top raised by dz1."""
        if not dz0 and not dz1:
            return self
        return Region([Strip(q.s0, q.s1, q.z0 - (dz0 if q.on_base else 0.0), q.z1 + (dz1 if q.on_top else 0.0),
                             q.on_base, q.on_top) for q in self.strips], self.length)

    def key(self):
        return tuple((round(q.s0, 6), round(q.s1, 6), round(q.z0, 6), round(q.z1, 6)) for q in self.strips)


def reversed_(raw, curve):
    """True when the oriented curve runs against the wall's line as drawn."""
    L = raw.GetLength()
    ok, t = raw.LengthParameter(0.25 * L)
    P = raw.PointAt(t)
    ok, u = curve.ClosestPoint(P)
    s = curve.GetLength(geo.G.Interval(curve.Domain.T0, u)) if u - curve.Domain.T0 > 1e-12 else 0.0
    return s > 0.5 * L


def region(rows, length, base_z, height, s, flipped):
    """model.Strips (inches, as drawn) -> Region."""
    out = []
    for q in rows:
        a, b = q.s0 * s, q.s1 * s
        if flipped:
            a, b = length - b, length - a
        out.append(Strip(max(0.0, a), min(length, b), base_z + q.z0 * s, base_z + q.z1 * s,
                         q.z0 <= 1e-6, q.z1 * s >= height - 1e-6 * s))
    return Region(sorted(out, key=lambda q: q.s0), length) if out else None


# -- stacks ---------------------------------------------------------------------------------------------
def _core(st):
    """What makes two walls' structure the same: for studs the kind and the depth, whatever is between them."""
    out = []
    for sp, a, b in st:
        if sp.get("core"):
            o = sp.get("options") or {}
            what = (o.get("system"), o.get("stud")) if sp.get("component") == "framing" else json.dumps(o, sort_keys=True, default=str)
            out.append((sp.get("component"), sp.get("material"), what, round(a - b, 6)))
    return out


def stack(lib, zone, own, s_scale):
    """[(layer spec, d_ext, d_int)] of a zone, placed against the stack `own` of the wall's style.

    Two styles with the same studs are one framed wall: the studs and everything inside them are the wall's own,
    so they run through and the room sees one finish. Otherwise the faces named by zone.align line up."""
    from ..kinds import wall as wallkind
    try:
        asm = lib.assembly(zone.style)
    except library.LibraryError:
        raise model.ZoneError("There is no wall style called '{}'".format(zone.style))
    if asm.get("kind", "wall") != "wall":
        raise model.ZoneError("'{}' is not a wall style.".format(zone.style))
    st = wallkind.stack_offsets(lib, asm, {}, s_scale)
    if zone.align == "interior" and _core(st) and _core(st) == _core(own):
        i = min(n for n, q in enumerate(st) if q[0].get("core"))
        j = min(n for n, q in enumerate(own) if q[0].get("core"))
        d = own[j][1] - st[i][1]
        st = [(sp, a + d, b + d) for sp, a, b in st[:i]] + list(own[j:])
    else:
        if zone.align == "exterior":
            d = own[0][1] - st[0][1]
        else:
            d = own[-1][2] - st[-1][2]
        st = [(sp, a + d, b + d) for sp, a, b in st]
    if zone.shift:
        st = [(sp, a + zone.shift * s_scale, b + zone.shift * s_scale) for sp, a, b in st]
    return st


def zones_of(params, assembly):
    from . import of
    return model.parse(of(params, assembly))


class Setup(object):
    """What the zones of a wall are, before anything is built: shared by the build, the joins and the viewport.
    rows: the strips of each part (inches, as drawn), bottom to top; stacks, names, zones: the same order, the
    wall's own style last (its zone is None)."""

    def __init__(self, lib, assembly_name, params, own, length_in, height_in, s_scale, warn=None):
        self.zones = zones_of(params, lib.assembly(assembly_name))
        self.rows = model.strips(self.zones, length_in, height_in)
        self.names = [z.style for z in self.zones] + [assembly_name]
        over = params.get("overrides") or {}
        mine = [(dict(sp, options=dict(sp.get("options") or {}, **over[sp.get("name")])) if sp.get("name") in over else sp, a, b)
                for sp, a, b in own]
        self.stacks = [stack(lib, z, mine, s_scale) for z in self.zones]
        self.stacks.append(own)
        self.zones = self.zones + [None]

    def __len__(self):
        return len(self.rows)


# -- contexts --------------------------------------------------------------------------------------------
class Zoned(object):
    """ctx.zoned of a wall with zones. contexts: [(context, bands)] to build, the wall's own style last."""

    def __init__(self):
        self.setup = None
        self.contexts = []
        self.zones = []          # one context per part that covers anything (None else), in the order of setup
        self.regions = []


def _copy(ctx, name, bands, reg, params):
    c = copy.copy(ctx)
    c.assembly_name, c.assembly = name, ctx.lib.assembly(name)
    c.params = params
    c.bands = bands
    c.region = reg
    c.regions, c.reveals = {}, {}
    c.joins, c.join_partners = None, set()
    c.zoned = None
    c.finishes, c.cladding_replaced = {}, False
    c.openings = []
    for k in ("_mc_framing", "_mc_masonry"):
        c.__dict__.pop(k, None)
    return c


def _key(ctx, band):
    sp = dict((k, v) for k, v in band.spec.items() if k not in ("name", "options"))
    sp["options"] = ctx.options(band)
    return json.dumps(sp, sort_keys=True, default=str), round(band.d_ext, 6), round(band.d_int, 6), band.component


def attach(ctx, own):
    """Set ctx.zoned (and ctx.region) of a wall whose settings hold zones. `own`: its stack_offsets.
    A zone that can't be used leaves the wall in its own style, with a warning."""
    s = ctx.s
    L = ctx.curve.GetLength()
    try:
        st = Setup(ctx.lib, ctx.assembly_name, ctx.params, own, L / s, ctx.height / s, s)
    except (model.ZoneError, KeyError, ValueError) as ex:
        ctx.warn("Zones left out: {}".format(str(ex).strip("'\"")))
        return
    flipped = reversed_(ctx.raw_curve, ctx.curve)
    regs = [region(r, L, ctx.base_z, ctx.height, s, flipped) for r in st.rows]
    if len([r for r in regs if r is not None]) < 2 and regs[-1] is not None:
        return                                             # every line lies at the bottom: a plain wall
    Z = ctx.zoned = Zoned()
    Z.setup, Z.regions = st, regs
    base = dict((k, v) for k, v in ctx.params.items() if k not in ("layers", "overrides", "extras", "zones"))
    for i, (name, stk, reg) in enumerate(zip(st.names, st.stacks, regs)):
        if reg is None:
            Z.zones.append(None)
            continue
        if i == len(regs) - 1:
            c, ctx.region = ctx, reg
        else:
            c = _copy(ctx, name, [LayerBand(n, sp, a, b) for n, (sp, a, b) in enumerate(stk)], reg, dict(base))
        Z.zones.append(c)
    if regs[-1] is None:
        ctx.region = Region([], L)
    Z.extent = [b for c in Z.zones if c is not None for b in c.bands]
    faces = _faces(ctx, Z.zones)
    for i, c in enumerate(Z.zones):
        if c is not None:
            c.corner_bands = Z.extent                      # windows keep the same place in every part
            c.zone_list, c.zone_ids, c.zone_regions, c.zone_faces = Z.zones, (i,), regs, faces
    _shadow_gaps(ctx, Z)
    _share(ctx, Z)


def _shadow_gaps(ctx, Z):
    """A shadow gap: the front layers of the part above start above it (regions), a layer that is thicker is
    cut back there (reveals)."""
    st = Z.setup
    s = ctx.s
    L = ctx.curve.GetLength()
    flipped = reversed_(ctx.raw_curve, ctx.curve)
    for i, j, a, b, z in model.lines(st.rows):
        zone = st.zones[i]
        c = Z.zones[j]
        if zone is None or zone.joint != "gap" or c is None or zone.gap <= 0:
            continue
        g = zone.gap * s
        zz = ctx.base_z + z * s
        a, b = a * s, b * s
        if flipped:
            a, b = L - b, L - a
        solid = [q for q in c.bands if q.component != "void" and q.thickness > ctx.tol]
        front = max(q.d_ext for q in solid)
        depth = front - RAISE_IN * s
        for q in solid:
            if q.d_ext <= depth + ctx.tol:
                continue
            if q.d_int >= depth - ctx.tol or (q.component == "masonry" and q.d_ext >= front - ctx.tol):
                r = c.regions.get(q.index) or c.region
                c.regions[q.index] = Region(_raised(r.strips, a, b, zz, g), r.length)
            else:
                c.reveals.setdefault(q.index, []).append((a, b, zz, zz + g, max(depth, q.d_int)))


def _raised(strips, a, b, z, g):
    out = []
    for q in strips:
        if abs(q.z0 - z) > 1e-6 * max(1.0, abs(z)) or q.s1 <= a + 1e-9 or q.s0 >= b - 1e-9:
            out.append(q)
            continue
        for lo, hi, up in ((q.s0, max(q.s0, a), 0.0), (max(q.s0, a), min(q.s1, b), g), (min(q.s1, b), q.s1, 0.0)):
            if hi - lo > 1e-9:
                out.append(Strip(lo, hi, min(q.z0 + up, q.z1), q.z1, q.on_base and not up, q.on_top))
    return [q for q in out if q.z1 - q.z0 > 1e-9]


def _share(ctx, Z):
    """Give every layer that zones on each other have in common one context over all of them."""
    n = len(Z.zones)
    left = dict((i, list(c.bands)) for i, c in enumerate(Z.zones) if c is not None)
    owned = {}
    present = [i for i in range(n) if Z.zones[i] is not None]
    for k, i in enumerate(present):
        for band in list(left[i]):
            c = Z.zones[i]
            if band.component in ("void", "siding_backing") or band.index in c.regions or band.index in c.reveals:
                continue
            key = _key(c, band)
            chain = [(i, band)]
            for j in present[k + 1:]:
                d = Z.zones[j]
                m = next((q for q in left[j] if q.index not in d.regions and q.index not in d.reveals and _key(d, q) == key), None)
                if m is None or not _touch(Z.regions[chain[-1][0]], Z.regions[j]):
                    break
                chain.append((j, m))
            if len(chain) < 2:
                continue
            for j, q in chain:
                left[j].remove(q)
            top, q = chain[-1]
            owned.setdefault(tuple(j for j, _ in chain), []).append(q)
    out = []
    for i in present:
        out.append((Z.zones[i], left[i]))
    for chain, bands in owned.items():
        c = Z.zones[chain[-1]]
        rows = model.union([Z.setup.rows[j] for j in chain])
        reg = region(rows, ctx.curve.GetLength(), ctx.base_z, ctx.height, ctx.s, reversed_(ctx.raw_curve, ctx.curve))
        shared = _copy(c, c.assembly_name, c.bands, reg, c.params)
        shared.chain = shared.zone_ids = chain
        out.append((shared, bands))
    Z.contexts = out


def _touch(a, b):
    """Two regions stand on each other somewhere (they always meet where both exist)."""
    return any(p.s1 > q.s0 + 1e-6 and p.s0 < q.s1 - 1e-6 for p in a.strips for q in b.strips)


# -- openings ----------------------------------------------------------------------------------------------
def fit_openings(ctx, resolve):
    """The wall's openings as each context sees them. resolve(context) -> openings with that context's layers;
    ctx.openings (every opening of the wall) is resolved already. The unit is built once, by the part its head
    is in (or the lower one: opening setting "zone": "lower"); its frame stands where that part puts it."""
    Z = ctx.zoned
    own = {}
    for i, c in enumerate(Z.zones):
        if c is not None:
            own[i] = dict((str(o.id), o) for o in (ctx.openings if c is ctx else resolve(c)))
    Z.units = []
    lead = {}
    for op in ctx.openings:
        k = str(op.id)
        at = [i for i, c in enumerate(Z.zones) if c is not None and k in own[i] and _covers(Z.regions[i], op)]
        if not at:
            at = [max(i for i in own if k in own[i])]
        pick = at[0] if str(op.params.get("zone", "")).lower() == "lower" else at[-1]
        lead[k] = own[pick][k]
        Z.units.append((Z.zones[pick], own[pick][k]))
    for i, ops in own.items():
        for k, o in ops.items():
            if k in lead and o is not lead[k]:
                o.y_fe, o.y_fi = lead[k].y_fe, lead[k].y_fi
    for c, _ in Z.contexts:
        i = next((n for n, q in enumerate(Z.zones) if q is c), None)
        if i is None:
            i = c.chain[-1]
        c.zone_openings = [_clipped(ctx, c, o) for o in own[i].values() if _covers(c.region, o)]


def _covers(reg, op):
    return any(op.rz0 < q.z1 - 1e-9 and op.rz1 > q.z0 + 1e-9 for q in reg.over(op.s - op.rx, op.s + op.rx))


def _clipped(ctx, c, op):
    """The opening for one context: where it leaves the part at the bottom or the top."""
    o = copy.copy(op)
    here = c.region.over(op.s - op.rx, op.s + op.rx)
    o.zone_z = (min(q.z0 for q in here), max(q.z1 for q in here))
    inch = ctx.u(1)
    o.open_bottom = (not op.door) and op.rz0 < o.zone_z[0] + inch and not all(q.on_base for q in here)
    o.open_top = op.rz1 > min(q.z1 for q in here) - inch and not all(q.on_top for q in here)
    return o


# -- cutting to the region -----------------------------------------------------------------------------------
class Corner(object):
    """A corner of the wall's line at station s. a, b: unit directions of the runs before and after it; convex: the
    exterior is on its outer side. rows: [(z0, z1, zone before, zone after)], the heights where the zones on its two
    sides stay the same.

    Where two different zones meet, the lower one runs through to the far face of the other, which butts against it.
    Zones that share their studs are one framed wall inside: only what is in front of it (clad) meets that way, the
    rest goes round the corner on its miter."""

    def __init__(self, ctx, P, a, b, rows):
        from ..joins import plan
        self.P, self.a, self.b, self.rows = P, a, b, rows
        self.convex = plan.cross(a, b) < 0
        self.full, self.clad, self.cores = ctx.zone_faces
        self.pad = ctx.u(6)

    def one(self, i, j):
        """The two zones share their studs."""
        return self.cores[i] is not None and self.cores[i] == self.cores[j]

    def stop(self, me, other):
        """Where zone `me` stops, as an offset of the run that holds `other`."""
        ext, int_ = (self.clad if self.one(me, other) else self.full)[other]
        near, far = (int_, ext) if self.convex else (ext, int_)
        return far if me < other else near

    def split(self, i, j, ids, clad):
        """The layer (of zones `ids`) ends here where zone i stands before the corner and zone j after it."""
        return i is not None and j is not None and (i in ids) != (j in ids) and (clad or not self.one(i, j))

    def line(self, after, d):
        """The line at offset d of the run before / after the corner."""
        from ..joins import plan
        v = self.b if after else self.a
        return plan.Line(plan.add(self.P, plan.mul(plan.left(v), d)), v)

    def cut(self, ids, clad, at_end, before, after):
        """The EndCut of a piece that ends (at_end) or starts at the corner, with these zones before and after it."""
        from ..joins import plan
        big = 1e3 * self.pad
        side = plan.Side(self.P, self.a if at_end else self.b, 1 if at_end else -1, big, big, -big, -big)
        whole = lambda line: plan.EndCut(side, [plan.Zone(big, -big, line)], "L", "miter")
        if not self.split(before, after, ids, clad):
            return whole(plan.Line(self.P, plan.add(plan.left(self.a), plan.left(self.b))))
        here, there = (before, after) if at_end else (after, before)
        if here in ids:                              # the layer itself: up to where its zone stops
            return whole(self.line(at_end, self.stop(here, there)))
        # what is taken off the layer on this side: it keeps its share of the corner
        T = self.stop(there, here)
        ext, int_ = max(q[0] for q in self.full if q), min(q[1] for q in self.full if q)
        past = self.line(at_end, ext + self.pad if self.convex else int_ - self.pad)
        faces = (self.clad if self.one(here, there) else self.full)[there]
        keep = self.line(at_end, faces[1 if self.convex else 0])
        hi, lo = (past, keep) if self.convex else (keep, past)
        return plan.EndCut(side, [plan.Zone(big, T, hi), plan.Zone(T, -big, lo)], "L", "miter")

    def sheet(self, at_end, z):
        """The EndCut of a thin sheet at height z: closed against what stands just above or below it."""
        eps = 1e-3 * self.pad
        near = [r for r in self.rows if r[0] - eps <= z <= r[1] + eps and r[2] is not None and r[3] is not None]
        i, j = next((r[2:] for r in near if r[2] != r[3]), (0, 0))
        return self.cut((i if at_end else j,), True, at_end, i, j)

    def rule(self, ids, clad=False):
        """[(z0, z1, after, offset, sign)]: where a layer stands on one side only. A point p of it near the corner is
        its own when sign * (offset of p from the run `after` or before - offset) <= 0."""
        out = []
        for z0, z1, i, j in self.rows:
            if self.split(i, j, ids, clad):
                after = i in ids
                out.append((z0, z1, after, self.stop(i, j) if after else self.stop(j, i), 1 if self.convex else -1))
        return out


def is_clad(ctx, band):
    """In front of the framed wall: the layers outside the outermost air space, else the outermost one."""
    solid = [q for q in ctx.bands if q.component != "void" and q.thickness > ctx.tol]
    core = [q for q in solid if q.spec.get("core")]
    if not core or band.d_ext <= core[0].d_ext + ctx.tol:
        return False
    air = [q for q in ctx.bands if q.component == "void" and q.d_int >= core[0].d_ext - ctx.tol]
    return band.d_int >= air[0].d_ext - ctx.tol if air else band is solid[0]


def _faces(ctx, zones):
    """What Corner needs of every zone: (outermost, innermost offset) of all of it and of its cladding, and what its
    studs are."""
    full, clad, cores = [], [], []
    for c in zones:
        if c is None:
            for q in (full, clad, cores):
                q.append(None)
            continue
        ext, int_ = max(b.d_ext for b in c.bands), min(b.d_int for b in c.bands)
        full.append((ext, int_))
        clad.append((ext, min([b.d_int for b in c.bands if is_clad(c, b)] or [int_])))
        cores.append(tuple(_key(c, b) for b in c.bands if b.spec.get("core")) or None)
    return full, clad, cores


def corner(ctx, s):
    """The Corner at a station (cached), None where the wall runs straight."""
    from ..joins import plan
    G = geo.G
    crv = ctx.curve
    L = crv.GetLength()
    if not crv.IsClosed and (s <= ctx.tol or s >= L - ctx.tol):
        return None
    d = min(ctx.u(0.5), 0.01 * L)

    def tangent(at):
        if crv.IsClosed:
            at %= L
        ok, t = crv.LengthParameter(min(max(at, 0.0), L))
        v = crv.TangentAt(t)
        return plan.unit((v.X, v.Y))
    a, b = tangent(s - d), tangent(s + d)
    if abs(plan.cross(a, b)) < 0.02 and plan.dot(a, b) > 0:
        return None
    ok, t = crv.LengthParameter(min(max(s, 0.0), L))
    P = crv.PointAt(t)

    def column(at):
        at = at % L if crv.IsClosed else min(max(at, 0.0), L)
        out = [(q.z0, q.z1, i) for i, r in enumerate(ctx.zone_regions) if r is not None for q in [r.at(at)] if q is not None]
        return sorted(out)
    x, y = column(s - d), column(s + d)
    zs = sorted(set(v for col in (x, y) for q in col for v in q[:2]))
    rows = []
    for z0, z1 in zip(zs, zs[1:]):
        if z1 - z0 < 1e-9:
            continue
        i, j = [next((q[2] for q in col if q[0] <= 0.5 * (z0 + z1) <= q[1]), None) for col in (x, y)]
        rows.append((z0, z1, i, j))
    return Corner(ctx, (P.X, P.Y), a, b, rows)


def corners(ctx):
    """[(station, Corner)] of every corner where the zones on its two sides differ somewhere."""
    if ctx.region is None:
        return []
    G = geo.G
    crv = ctx.curve
    at = [crv.GetLength(G.Interval(crv.Domain.T0, k)) for k in geo.kink_parameters(crv)] + ([0.0] if crv.IsClosed else [])
    out = []
    for s in at:
        c = corner(ctx, s)
        if c is not None and any(r[2] != r[3] for r in c.rows):
            out.append((s, c))
    return out


def piece(ctx, s0, s1, reach=0.0, z=None, clad=False):
    """The context limited to a stretch of the wall: its curve trimmed, its joined ends kept where the stretch
    has them, cut at the wall's own corners as the zones meet there. reach: how far free ends of the wall run on
    (cutters). z: for a thin sheet at that height, closed against what stands just below or above it. clad: for
    layers in front of the framed wall (is_clad)."""
    from ..joins import find
    G = geo.G
    c = copy.copy(ctx)
    for k in ("_mc_framing", "_mc_masonry", "_mc_zone_pieces"):
        c.__dict__.pop(k, None)
    crv = ctx.curve
    L = crv.GetLength()
    eps = 2 * ctx.tol
    first, last = s0 <= eps, s1 >= L - eps
    if not (first and last):
        ok, t0 = crv.LengthParameter(max(s0, 0.0))
        ok, t1 = crv.LengthParameter(min(s1, L))
        t0 = crv.Domain.T0 if first else t0
        t1 = crv.Domain.T1 if last else t1
        crv = crv.Trim(G.Interval(t0, t1))
        if crv is None:
            raise geo.GeometryError("A stretch of a wall zone is too short.")
    J = getattr(ctx, "joins", None)
    K = find.Joins()
    if J is not None:
        K.notches, K.backers, K.z_top, K.roofs = J.notches, J.backers, J.z_top, J.roofs
    closed = ctx.curve.IsClosed
    for name, at_wall_end, s in (("start", first, s0), ("end", last, s1)):
        if at_wall_end and not closed:
            if reach:
                side = G.CurveEnd.Start if name == "start" else G.CurveEnd.End
                crv = crv.Extend(side, reach, G.CurveExtensionStyle.Line) or crv
            elif J is not None and name in J.ends:
                K.ends[name] = J.ends[name]
                if name in J.slices:
                    K.slices[name] = J.slices[name]
        elif not (first and last):
            q = corner(ctx, s)
            if q is None:
                continue
            at_end = name == "end"
            if z is not None:
                K.ends[name] = q.sheet(at_end, z)
                continue
            rows = [(r[0], r[1], q.cut(ctx.zone_ids, clad, at_end, r[2], r[3])) for r in q.rows]
            K.ends[name] = rows[0][2]
            if len(rows) > 1:
                far = 1e6
                K.slices[name] = [(rows[0][0] - far,) + rows[0][1:]] + rows[1:-1] + [(rows[-1][0], rows[-1][1] + far, rows[-1][2])]
    c.curve = crv
    c.joins = K
    return c


def gaps(reg, z0, z1, eps):
    """[(s0, s1, z0, z1)] of the box 0..length x z0..z1 a region does not cover."""
    out = []
    x = 0.0
    pad = 1e4 * max(1.0, eps)
    for q in reg.strips:
        if q.s0 > x + eps:
            out.append((x, q.s0, None, None))
        if q.z0 > z0 + eps:
            out.append((q.s0, q.s1, None, q.z0))
        if q.z1 < z1 - eps:
            out.append((q.s0, q.s1, q.z1, None))
        x = max(x, q.s1)
    if x < reg.length - eps:
        out.append((x, reg.length, None, None))
    merged = []
    for g in out:
        if merged and merged[-1][2:] == g[2:] and abs(merged[-1][1] - g[0]) < eps:
            merged[-1] = (merged[-1][0], g[1]) + g[2:]
        else:
            merged.append(g)
    return merged


def cutters(ctx, band):
    """Solids that cut a layer (built over the whole wall) down to what its zone covers."""
    reg = ctx.region_of(band)
    if reg is None:
        return []
    from ..joins import geom as jgeom
    m = ctx.u(1)
    z0, z1 = ctx.z_range(band)
    reach = ctx.u(120)
    out = []
    clad = is_clad(ctx, band)
    hi, lo = band.d_ext + m, band.d_int - m
    if any(c.rule(ctx.zone_ids, clad) for _, c in corners(ctx)):
        # where a zone ends at a corner, the other run's cutter takes this layer's share of the corner off too
        hi, lo = max(q[0] for q in ctx.zone_faces[0] if q) + m, min(q[1] for q in ctx.zone_faces[0] if q) - m

    def solid(s0, s1, za, zb, hi, lo):
        cache = ctx.__dict__.setdefault("_mc_zone_pieces", {})
        k = (round(s0, 7), round(s1, 7), clad)
        if k not in cache:
            cache[k] = piece(ctx, s0, s1, reach, clad=clad)
        return jgeom.band_solids(cache[k], hi, lo, za, zb, notch=False)

    if not reg.plain(2 * ctx.tol):
        for s0, s1, za, zb in gaps(reg, z0, z1, 2 * ctx.tol):
            out += solid(s0, s1, z0 - m if za is None else za, z1 + m if zb is None else zb, hi, lo)
    for s0, s1, za, zb, d in ctx.reveals.get(band.index, ()):
        out += solid(s0, s1, za, zb, band.d_ext + m, d)
    return out


def strips(ctx, band):
    """The strips of a layer in a zone (None: the layer covers the whole wall)."""
    reg = ctx.region_of(band)
    return None if reg is None else reg.strips


# -- building -------------------------------------------------------------------------------------------------
def build(ctx, layers, extras):
    """Parts of a wall with zones. layers(context, bands) and extras(context, specs) are kinds/wall's steps."""
    from . import joints
    from ..joins import geom as jgeom
    from ..openings import units as opening_units
    Z = ctx.zoned
    every = ctx.openings
    parts = []
    for c, bands in Z.contexts:
        if not c.region.strips:
            continue
        c.openings = c.zone_openings
        try:
            new = layers(c, bands)
            if getattr(c, "chain", None) is None:
                i = next(n for n, q in enumerate(Z.zones) if q is c)
                new += extras(c, c.assembly.get("extras", []))
                for p in new:
                    p.extra.setdefault("zone", Z.setup.names[i])
            new += _infill(c, bands)
        finally:
            if c is ctx:
                ctx.openings = every
        parts += new
    parts += extras(ctx, ctx.params.get("extras") or [])
    for c, op in Z.units:
        parts.extend(opening_units.build(c, op))
    parts += joints.build(ctx)
    _support(ctx, Z)
    return parts


def _infill(c, bands):
    """The wall's top filled up to a roof, by the layers that reach it."""
    from ..joins import geom as jgeom
    J = getattr(c, "joins", None)
    if J is None or not J.roofs:
        return []
    out = []
    for q in c.region.strips:
        if not q.on_top:
            continue
        for clad in (False, True):
            some = [b for b in bands if is_clad(c, b) == clad]
            if not some:
                continue
            p = piece(c, q.s0, q.s1, clad=clad)
            p.region = Region([Strip(0.0, q.s1 - q.s0, q.z0, q.z1, q.on_base, True)], q.s1 - q.s0)
            p.regions, p.reveals = {}, {}
            out += jgeom.roof_infill(p, some)
    return out


HEAVY = ("masonry", "strata")


def _support(ctx, Z):
    """Say when brick, stone or earth stands on a part that has nothing under it."""
    st = Z.setup
    for i, j, a, b, z in model.lines(st.rows):
        lo, up = Z.zones[i], Z.zones[j]
        if lo is None or up is None:
            continue
        for q in up.bands:
            if q.component not in HEAVY and "stone" not in str(q.material or "").lower():
                continue
            under = [p for p in lo.bands if p.component in HEAVY + ("solid",) and p.thickness > ctx.u(1)]
            got = sum(max(0.0, min(q.d_ext, p.d_ext) - max(q.d_int, p.d_int)) for p in under)
            if got < 0.66 * q.thickness:
                ctx.warn("The {} of '{}' has little or nothing under it at the zone line. It needs a ledge or a steel "
                         "angle; check it with your engineer.".format(q.name.lower(), up.assembly_name))
                break
