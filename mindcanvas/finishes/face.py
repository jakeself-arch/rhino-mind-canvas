"""The two faces of a wall as siding and trim see them: runs in inches, openings, the line of the top.

    of(ctx, "exterior" | "interior")   -> Face

A face lies on the wall's outer layer, or, where siding covers the whole exterior, on what is behind the
wall's own cladding (the siding takes its place: `replaced`). Its ends come from the wall's joins:
at an L both walls' faces meet in one corner (convex or concave), a wall that ends on this one (T)
splits the run with two inside corners, or leaves a hole when it is lower than this wall.
"""

import math

from .. import geo, meta, units
from . import field
from .trimplan import Open

FACES = ("exterior", "interior")
CASING_LAP = 0.25          # a casing covers this much of a frame set back in the wall
FRAME_LAP = 0.75           # ... and of a frame flush with the face
CLEAR = 0.375              # joint between siding and a unit without a casing

def specs(params, component, face):
    """The wall's finish extras of one kind on one face."""
    return [e for e in (params.get("extras") or []) if isinstance(e, dict) and e.get("component") == component
            and (e.get("options") or {}).get("face", "exterior") == face]


def covered(params):
    """Siding covers the exterior from bottom to top (one zone, or several that meet)."""
    z = 0.0
    zones = []
    for e in specs(params, "siding", "exterior"):
        o = e.get("options") or {}
        try:
            a = units.parse_length(o.get("from") or 0)
            b = units.parse_length(o["to"]) if o.get("to") is not None else 1e9
        except (TypeError, ValueError):
            return False
        zones.append((a, b))
    for a, b in sorted(zones):
        if a > z + 0.01:
            return False
        z = max(z, b)
    return z >= 1e8


def replaced(rows, params):
    """True when siding takes the place of the wall's own cladding. rows: [(component, name)] from the
    exterior. The cladding is a plain layer with an air gap behind it, or called siding."""
    if len(rows) < 2 or not covered(params) or rows[0][0] not in ("solid", "siding_backing"):
        return False
    words = str(rows[0][1] or "").lower()
    return rows[1][0] == "void" or "siding" in words or "cladding" in words


def _info_offset(info, face):
    """Offset of a wall's face line from its driver (model units), from its joins.find.WallInfo."""
    if face == "interior":
        return info.int
    rows = [(b[2], b[1]) for b in info.bands]
    first = max(info.bands, key=lambda b: b[3])
    return first[4] if replaced(rows, meta.params(info.obj)) else info.ext


def _ctx_offset(ctx, face):
    if face == "interior":
        return ctx.bands[-1].d_int
    return ctx.bands[0].d_int if getattr(ctx, "cladding_replaced", False) else ctx.bands[0].d_ext


class Corner(object):
    """Where two walls' faces meet: plan point (model units), outward vector, kind and the other face."""
    __slots__ = ("point", "out", "kind", "info", "face")

    def __init__(self, point, out, kind, info, face):
        self.point, self.out, self.kind, self.info, self.face = point, out, kind, info, face


def _outward(side, face):
    n = side.n
    return n if face == "exterior" else (-n[0], -n[1])


def l_corner(a, d, face, other, on):
    """Corner of wall side `a` (its face at offset d) with end `on` of wall `other`."""
    from ..joins import plan
    b = other.side(on)
    sa, sb = plan.corner_sides(a, b)
    if sa == 0 or sb == 0:
        return None
    inner = (sa > 0) == (face == "exterior")
    g = "exterior" if (sb > 0) == inner else "interior"
    X = a.line(d).meet(b.line(_info_offset(other, g)))
    if X is None:
        return None
    return Corner(X, field.miter(_outward(a, face), _outward(b, g)), "concave" if inner else "convex", other, g)


def _t_corner(a, d, face, host, h):
    """Corner of a wall ending on the side of `host` (h: the host's Side there)."""
    from ..joins import plan
    sg = plan.t_sigma(a, h)
    if sg == 0:
        return None
    g = "exterior" if sg > 0 else "interior"
    X = a.line(d).meet(h.line(_info_offset(host, g)))
    if X is None:
        return None
    return Corner(X, field.miter(_outward(a, face), _outward(h, g)), "concave", host, g)


class Face(object):
    def __init__(self, name):
        self.name = name
        self.runs = []             # field.Run, in inches
        self.base = 0.0            # the wall's base (inches, world): what heights are measured from
        self.z0 = self.z1 = 0.0    # bottom of the face (a cladding may hang lower) and top of the wall
        self.tops = []             # per run: [(u, z)], above z1 in a gable
        self.holes = []            # per run: rectangles where lower walls end on this face
        self.opens = []            # per run: [trimplan.Open]
        self.offset = 0.0          # the face line's offset from the driver, model units
        self.partners = set()

    def level(self, i):
        return max(z for _, z in self.tops[i]) - min(z for _, z in self.tops[i]) < 0.01


# -- plan line --------------------------------------------------------------------------------------------
def _points(crv, s):
    """(points in inches, indices that only facet a curve) of a plan curve."""
    ok, pl = crv.TryGetPolyline()
    if ok:
        return [(p.X / s, p.Y / s) for p in pl], set()
    segs = list(crv.DuplicateSegments() or []) or [crv]
    pts, smooth = [], set()
    last = None
    for c in segs:
        ok, pl = c.TryGetPolyline()
        if not ok:
            pc = c.ToPolyline(s / 8.0, math.radians(6), 0.0, 0.0)
            pl = list(pc.ToPolyline()) if pc is not None else [c.PointAtStart, c.PointAtEnd]
        q = [(p.X / s, p.Y / s) for p in pl]
        if last is not None and geo.G.Vector3d.VectorAngle(last, c.TangentAtStart) < 0.02:
            smooth.add(len(pts) - 1)
        base = len(pts) - 1 if pts else 0
        smooth.update(range(base + 1, base + len(q) - 1))
        pts += q[1:] if pts else q
        last = c.TangentAtEnd
    if crv.IsClosed and geo.G.Vector3d.VectorAngle(last, segs[0].TangentAtStart) < 0.02:
        smooth.add(0)
    return pts, smooth


def _tidy(pts, smooth, closed):
    out, keep = [], set()
    for i, p in enumerate(pts):
        if out and math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) < 0.02:
            continue
        if i in smooth:
            keep.add(len(out))
        out.append(p)
    if closed and len(out) > 1 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) < 0.02:
        out.pop()
    return out, keep


def _cut_ends(pts, start, end):
    """Move the ends of an open point list to the corners found for them."""
    if start is not None:
        pts[0] = start
    if end is not None:
        pts[-1] = end
    return pts


class _Split(object):
    """A wall ending on this face over its whole height."""

    def __init__(self, u0, u1, a, b):
        self.u0, self.u1, self.a, self.b = u0, u1, a, b      # a, b: (point, outward vector) left, right


def _paths(pts, smooth, closed, start, end, splits):
    """field.Paths of a face, cut where other walls end on it."""
    if not splits:
        return [field.Path(pts, closed, smooth, start, end)]
    whole = field.Path(pts, closed, smooth, start, end)
    ring = list(whole.pts) + ([whole.pts[0]] if closed else [])
    us = [0.0]
    for a, b in zip(ring, ring[1:]):
        us.append(us[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    L = us[-1]
    splits = sorted(splits, key=lambda s: s.u0)
    out = []

    def piece(u0, first, u1, last):
        if u1 - u0 < 0.05:
            return
        P, sm = [first[0]], set()
        lap = 1 if u1 > L + 1e-6 else 0
        for k in range(lap + 1):
            for i, u in enumerate(us[:-1] if closed else us):
                if u0 + 0.02 < u + k * L < u1 - 0.02:
                    if i in whole.smooth:
                        sm.add(len(P))
                    P.append(ring[i])
        P.append(last[0])
        out.append(field.Path(P, False, sm, first[1], last[1]))

    left = lambda sp: (sp.a[0], (sp.a[1][0], sp.a[1][1], "concave"))
    right = lambda sp: (sp.b[0], (sp.b[1][0], sp.b[1][1], "concave"))
    if closed:
        for sp, nx in zip(splits, splits[1:] + [None]):
            if nx is None:
                piece(sp.u1, right(sp), splits[0].u0 + L, left(splits[0]))
            else:
                piece(sp.u1, right(sp), nx.u0, left(nx))
        return out
    piece(0.0, (whole.pts[0], start), splits[0].u0, left(splits[0]))
    for sp, nx in zip(splits, splits[1:]):
        piece(sp.u1, right(sp), nx.u0, left(nx))
    piece(splits[-1].u1, right(splits[-1]), L, (whole.pts[-1], end))
    return out


# -- top line -----------------------------------------------------------------------------------------------
def top_line(f, L, step=8.0, tol=0.02):
    """[(u, z)] of a piecewise linear function f(u) on 0..L. A break between two samples is solved from
    the slopes at both ends of the interval, so it lands exactly on a ridge or an eave."""
    n = max(4, int(math.ceil(L / step)))
    h = L / float(n)
    pts = [(0.0, f(0.0))]
    e = 0.05 * h
    for i in range(n):
        a, b = i * h, (i + 1) * h
        za, zb = pts[-1][1], f(b)
        if any(abs(f(a + t * h) - za - (zb - za) * t) > 0.2 * tol for t in (0.25, 0.5, 0.75)):
            m0, m1 = (f(a + e) - za) / e, (zb - f(b - e)) / e
            if abs(m0 - m1) > 1e-6:
                u = (zb - za + m0 * a - m1 * b) / (m0 - m1)
                if a + 1e-3 < u < b - 1e-3:
                    pts.append((u, za + m0 * (u - a)))
        pts.append((b, zb))
    out = [pts[0]]
    for p, q in zip(pts[1:], pts[2:]):              # points on a straight stretch go
        (u0, z0) = out[-1]
        if abs(z0 + (q[1] - z0) * (p[0] - u0) / (q[0] - u0) - p[1]) > 0.1 * tol:
            out.append(p)
    return out + [pts[-1]]


def _tops(ctx, face, run, z1):
    """Top line of a run: the wall's top, or the underside of the roof over it where that is higher."""
    flat = [(0.0, z1), (run.length, z1)]
    J = getattr(ctx, "joins", None)
    if J is None or not J.roofs:
        return flat
    from ..joins import find
    s = ctx.s
    rcs = [r for r in J.roofs if not (face == "interior" and getattr(r, "ceiling_bands", None))]
    if not rcs:
        return flat

    def z(u):
        x, y = run.world(min(max(u, 0.02), run.length - 0.02), 0.05)
        best = z1
        for rc in rcs:
            q = find.zb_at(rc, (x * s, y * s))
            if q is not None:
                best = max(best, q / s)
        return best

    top = top_line(z, run.length)
    return top if max(v for _, v in top) - z1 > 1.0 else flat


# -- openings -----------------------------------------------------------------------------------------------
def opening(ctx, op, face, u):
    """trimplan.Open of an openings.core.Opening whose center is at u on a run."""
    s = ctx.s
    W, z0, z1 = op.W / s, op.z0 / s, op.z1 / s
    hw, zb, zt, stool = 0.5 * W - FRAME_LAP, z0 + FRAME_LAP, z1 - FRAME_LAP, None
    clear = (0.5 * W + CLEAR, z0 - CLEAR, z1 + CLEAR)
    if face == "exterior":
        if op.y_ext - op.y_fe > 0.125 * s:
            hw, zb, zt = 0.5 * W - CASING_LAP, z0 + CASING_LAP, z1 - CASING_LAP
    else:
        tr = op.t.get("trim") or {}
        liner = units.parse_length(tr.get("liner") or 0)
        rx, rz0, rz1 = op.rx / s, op.rz0 / s, op.rz1 / s
        if liner > 0 and op.y_fi - op.y_int >= 0.125 * s:
            st = units.parse_length(tr["stool"]) if (not op.door and tr.get("stool")) else 0.0
            hw, zb, zt = rx - liner, rz0 + st, rz1 - liner
            stool = (rz0, st) if st else None
        clear = (rx, rz0, rz1)
    return Open(u, hw, zb, zt, clear, op.door, stool, str(op.id))


# -- the whole face ------------------------------------------------------------------------------------------
def _infos(ctx):
    """(this wall's WallInfo, all of them)."""
    from ..joins import find
    walls = [w for w in find.wall_infos(ctx.doc, ctx.lib) if w.main]     # of a wall with zones: its own style
    me = next((w for w in walls if w.id == getattr(ctx, "driver_id", None)), None)
    return me, walls


def _ends(ctx, me, walls, d, face):
    """{"start" / "end": Corner} of the driver's ends."""
    from ..joins import find
    out = {}
    snap, gap = ctx.u(find.SNAP_IN), ctx.u(1)
    for name in me.ends():
        if name not in ctx.joins.ends:
            continue
        r = find.resolve_end(me, name, walls, snap, gap)
        if r is None:
            continue
        a = me.side(name)
        c = l_corner(a, d, face, r[1], r[2]) if r[0] == "L" else _t_corner(a, d, face, r[1], r[2])
        if c is not None:
            out[name] = c
    return out


def _joining(ctx, me, walls, face):
    """[(other wall, its Side, this wall's Side)] of the walls that end on this face."""
    from ..joins import find, plan
    out = []
    snap, gap = ctx.u(find.SNAP_IN), ctx.u(1)
    for w in walls:
        if w.id == me.id or not me.z_overlap(w, gap):
            continue
        for on in w.ends():
            b = w.side(on)
            h, t, La, Lb = me.side_at(b.P)
            if not (h.int - snap <= h.offset_of(b.P) <= h.ext + snap):
                continue
            r = find.resolve_end(w, on, walls, snap, gap)
            if r is None or r[0] != "T" or r[1].id != me.id:
                continue
            if (plan.t_sigma(b, h) > 0) == (face == "exterior"):
                out.append((w, b, h))
    return out


def of(ctx, name):
    """The face `name` of a wall being built. Raises geo.GeometryError when it has no usable line."""
    from ..joins import find
    F = Face(name)
    s = ctx.s
    F.offset = d = _ctx_offset(ctx, name)
    crv = geo.offset(ctx.curve, d, ctx.tol)
    closed = ctx.curve.IsClosed
    pts, smooth = _points(crv, s)
    pts, smooth = _tidy(pts, smooth, closed)
    if len(pts) < 2:
        raise geo.GeometryError("The wall is too short for siding or trim.")
    band = ctx.bands[0] if name == "exterior" else ctx.bands[-1]
    lo, hi = ctx.z_range(band)
    F.base = ctx.base_z / s
    F.z0, F.z1 = (lo if name == "exterior" else ctx.base_z) / s, hi / s
    if ctx.region is not None:
        F.z0 = min(F.z0, ctx.base_z / s)

    ends, joining = {}, []
    if getattr(ctx, "joins", None) is not None:
        with find.session():
            me, walls = _infos(ctx)
            if me is not None:
                ends = _ends(ctx, me, walls, d, name)
                joining = _joining(ctx, me, walls, name)
    inch = lambda p: (p[0] / s, p[1] / s)
    c0, c1 = ends.get("start"), ends.get("end")
    pts = _cut_ends(pts, inch(c0.point) if c0 else None, inch(c1.point) if c1 else None)
    e0 = (c0.out[0], c0.out[1], c0.kind) if c0 else None
    e1 = (c1.out[0], c1.out[1], c1.kind) if c1 else None
    if name == "exterior":                 # the exterior is left of the driver: walk it backwards
        pts.reverse()
        n = len(pts)
        smooth = set(n - 1 - i for i in smooth)
        e0, e1 = e1, e0
    for c in ends.values():
        F.partners.add(c.info.id)

    flat = field.Run(pts + ([pts[0]] if closed else []), [(0.0, 0.0)] * (len(pts) + (1 if closed else 0)))
    splits, partial = [], []
    for w, b, h in joining:
        ab = []
        for g in FACES:
            X = h.line(d).meet(b.line(_info_offset(w, g)))
            if X is not None:
                p = inch(X)
                ab.append((flat.project(*p)[0], p, field.miter(_outward(h, name), _outward(b, g))))
        if len(ab) < 2:
            continue
        ab.sort(key=lambda q: q[0])
        a, b2 = ab
        if closed and b2[0] - a[0] > 0.5 * flat.length:      # across the seam
            a, b2 = b2, (a[0] + flat.length, a[1], a[2])
        F.partners.add(w.id)
        if w.z0 / s <= F.z0 + 1.0 and w.z1 / s >= F.z1 - 1.0:
            splits.append(_Split(a[0], b2[0], (a[1], a[2]), (b2[1], b2[2])))
        else:
            partial.append((a[1], b2[1], w.z0 / s, w.z1 / s))
    for path in _paths(pts, smooth, closed, e0, e1, splits):
        F.runs += path.runs()

    for run in F.runs:
        F.tops.append(_tops(ctx, name, run, F.z1))
        hs = []
        for p, q, za, zb in partial:
            (u0, y0), (u1, y1) = run.project(*p), run.project(*q)
            if abs(y0) < 1.0 and abs(y1) < 1.0 and u1 > 0 and u0 < run.length:
                hs.append((u0, u1, za, zb))
        F.holes.append(hs + _other_zones(ctx, name, run, d))
        F.opens.append([])
    for op in ctx.openings:
        o = op.plane.Origin
        n = op.plane.YAxis
        x, y = (o.X + n.X * d) / s, (o.Y + n.Y * d) / s
        best = None
        for i, run in enumerate(F.runs):
            u, off = run.project(x, y)
            if -1.0 < u < run.length + 1.0 and (best is None or abs(off) < best[0]):
                best = (abs(off), i, u)
        if best is not None and best[0] < 2.0 + op.sag / s:
            F.opens[best[1]].append(opening(ctx, op, name, best[2]))
    return F


def _other_zones(ctx, name, run, d):
    """Where other wall types of the same wall have a face of their own: [(u0, u1, z0, z1)] siding and trim leave
    free. A part whose face lies in the same plane (a shared gypsum board) is no hole."""
    Z = ctx.zoned
    if Z is None:
        return []
    from .. import geo
    s = ctx.s
    out = []
    for i, (c, reg) in enumerate(zip(Z.zones, Z.regions)):
        if c is None or c is ctx:
            continue
        zone = Z.setup.zones[i] if i < len(Z.setup.zones) else None
        free = zone.gap if zone is not None and zone.joint == "gap" and name == "exterior" else 0.0     # its shadow gap
        own = c.bands[0].d_ext if name == "exterior" else c.bands[-1].d_int
        if name == "interior" and abs(own - d) < ctx.u(1.0 / 16):
            continue
        for q in reg.strips:
            us = []
            crv = ctx.curve
            for at in (q.s0 + ctx.tol, q.s1 - ctx.tol):
                ok, t = crv.LengthParameter(min(max(at, 0.0), crv.GetLength()))
                f = geo.frame_at(crv, t)
                p = f.Origin + f.YAxis * d
                u, y = run.project(p.X / s, p.Y / s)
                us.append((u, abs(y)))
            if any(y > 2.0 for _, y in us):
                pts = [run.project((f2.Origin + f2.YAxis * d).X / s, (f2.Origin + f2.YAxis * d).Y / s)
                       for f2 in _frames(ctx, q.s0, q.s1)]
                us = [(u, 0.0) for u, y in pts if abs(y) < 2.0]
                if len(us) < 2:
                    continue
            a, b = min(u for u, _ in us) - ctx.tol / s, max(u for u, _ in us) + ctx.tol / s
            pad = ctx.u(12) / s
            near = abs(d) / s + 1.0                 # a corner of the line is this far from the corner of the face
            a = a - pad if a < near else a
            b = b + pad if b > run.length - near else b
            if b > 0 and a < run.length:
                out.append((a, b, q.z0 / s - (1.0 if q.on_base else 0.0), q.z1 / s + (1.0 if q.on_top else free)))
    return out


def _frames(ctx, s0, s1, n=24):
    """Frames along a stretch of the wall's line, with one just before and just after every corner in it."""
    from .. import geo
    crv = ctx.curve
    at = [s0 + (s1 - s0) * i / n for i in range(n + 1)]
    for t in geo.kink_parameters(crv):
        k = crv.GetLength(geo.G.Interval(crv.Domain.T0, t))
        at += [v for v in (k - ctx.tol, k + ctx.tol) if s0 <= v <= s1]
    for v in at:
        ok, t = crv.LengthParameter(min(max(v, 0.0), crv.GetLength()))
        yield geo.frame_at(crv, t)


def connected(doc, lib, driver_id, face):
    """[(driver id, face)] of the walls whose faces run on around the corners from this one."""
    from ..joins import find
    s = units.inch_scale(doc)
    out, todo = [], [(str(driver_id), face)]
    with find.session():
        walls = [w for w in find.wall_infos(doc, lib) if w.main]
        by = dict((w.id, w) for w in walls)
        while todo:
            k = todo.pop(0)
            if k in out or k[0] not in by:
                continue
            out.append(k)
            w = by[k[0]]
            for name in w.ends():
                r = find.resolve_end(w, name, walls, find.SNAP_IN * s, s)
                if r is not None and r[0] == "L":
                    c = l_corner(w.side(name), _info_offset(w, k[1]), k[1], r[1], r[2])
                    if c is not None:
                        todo.append((c.info.id, c.face))
    return out
