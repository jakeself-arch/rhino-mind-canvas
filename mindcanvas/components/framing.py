"""Framed walls: wood or cold-formed steel studs, plates/tracks, corners,
blocking/bridging and cavity insulation.

Layer options (overridable per wall; lengths in inches):
    system        framing system in library/framing: "wood" | "metal"
    stud          stud profile; default: the system's stud matching the layer
                  thickness (by nominal size, 2x4 <-> 3-5/8", 2x6 <-> 6"),
                  else the nearest smaller one
    spacing       stud spacing on center (default 16)
    cavity_fill   insulation material between the members (detail LOD), or null
    fit           "stud" (default): the layer thickness follows the stud depth;
                  "layer": keep the assembly thickness
    gauge                              metal: 20 | 18 | 16
    deflection_track, deflection_gap   metal: deep-leg top track, studs cut short
    bridging_spacing                   metal: cold-rolled channel rows (0 = none)
    blocking, double_end_studs         wood

Studs sit on the band centerline: at each end, every `spacing` from the start
of each run between corners, and in corner sets at every kink. Square corners
get a full corner (wood: end stud + flat corner stud + backer; metal: two
studs, webs toward the corner); oblique corners get a stud on each side.
stud_stations(ctx, band) gives their distances along ctx.curve.

Joins (mindcanvas/joins): at a joined wall end the centerline, plates and tracks run to the join
cut (an L's primary wall runs through to the other wall's outer core face, the secondary stops at
the primary's inner core face; a T's joining wall stops at the host's core). Backer studs are
added where other walls join this one (ctx.joins.backers).

Openings (ctx.openings): studs the rough opening displaces are dropped; grid studs inside it
become cripples (above the header, and under the sill of windows), so the layout continues on
the same grid. Wood: king + jack (trimmer) each side, built-up header on the jacks (plies on
edge, size from the system's "header" table by span; plywood spacer or rigid insulation fills
the wall depth), flat rough sill (sill_plates). Metal: two boxed jamb studs each side (toe to
toe), head track + box header (two C's at the wall faces closed by a top track) or L-header
(header_type "L": two angles lapping the top track), sill track. Bottom plates / tracks are cut
out of door openings; cavity fill and bridging skip the framed opening.

Wall zones (mindcanvas/zones): where the layer covers only a part of the wall (ctx.region), plates and tracks run
along the strips it covers, with a stud on each side of every step, and each stud reaches from its strip's bottom
plate to its top plate. An opening that goes on into the part above has no header here, one that goes on below no
sill (Opening.open_top / open_bottom).
"""

import math
import re

import Rhino

from ..joins import plan as jplan
from .. import geo, profiles, units
from ..openings import core as openings
from ..openings import geom as opgeom
from .base import Component, Part, register

G = Rhino.Geometry
FIT_IN = 1.0 / 64
DEFAULT_SYSTEM = "wood"
SQUARE_TOL = math.radians(2.0)


# -- member selection ---------------------------------------------------
def _gauge(value):
    if value is None:
        return None
    m = re.search(r"\d+", str(value))
    return int(m.group()) if m else None


def _family(lib, family, gauge=None):
    """[(depth_in, name, definition)] of a profile family, shallowest first."""
    out = []
    for name, p in lib.data["profiles"].items():
        if family and p.get("family") == family and (gauge is None or p.get("gauge") == gauge):
            out.append((units.parse_length(p.get("depth", 0)), name, p))
    return sorted(out, key=lambda c: (c[0], c[1]))


def select_stud(lib, system, opts, thickness_in):
    """(profile name, definition, warning or None) for a framing layer."""
    name = opts.get("stud")
    if name:
        for cand in (name, re.sub(r"\s+Wood Stud$", "", name)):
            if cand in lib.data["profiles"]:
                return cand, lib.data["profiles"][cand], None
        lib.profile(name)  # raises a clear "not found"
    fam = system.get("stud_family")
    gauge = _gauge(opts.get("gauge", system.get("gauge"))) if system.get("type") == "metal" else None
    cands = _family(lib, fam, gauge)
    msg = None
    if not cands and gauge is not None:
        cands = _family(lib, fam)
        msg = "No {} ga studs in the library; using another gauge.".format(gauge)
    if not cands:
        raise ValueError("Framing system has no '{}' stud profiles.".format(fam))
    T = thickness_in
    exact = [c for c in cands if abs(c[0] - T) < FIT_IN]
    if exact:
        return exact[0][1], exact[0][2], msg
    # same nominal size as a stud of another system that fits exactly (2x6 -> 6")
    nominal = None
    for sysdef in lib.data["framing"].values():
        for d, _, p in _family(lib, sysdef.get("stud_family")):
            if abs(d - T) < FIT_IN and p.get("nominal") is not None:
                nominal = p.get("nominal")
    same = [c for c in cands if nominal is not None and c[2].get("nominal") == nominal]
    if same:
        return same[0][1], same[0][2], msg
    below = [c for c in cands if c[0] <= T + FIT_IN]
    pick = below[-1] if below else cands[0]
    return pick[1], pick[2], "Framing layer is {} thick; using {} ({} deep).".format(
        units.format_inches(T), pick[1], units.format_inches(pick[0]))


def _companion(lib, stud, family):
    """Track / deflection track matching a metal stud (nominal + gauge)."""
    for _, name, p in _family(lib, family):
        if p.get("nominal") == stud.get("nominal") and p.get("gauge") == stud.get("gauge"):
            return name, p
    for _, name, p in _family(lib, family):
        if p.get("nominal") == stud.get("nominal"):
            return name, p
    return None, None


# -- layout ---------------------------------------------------------------
def _turn(a, b):
    """Signed plan angle (radians) from direction a to direction b."""
    return math.atan2(a.X * b.Y - a.Y * b.X, a.X * b.X + a.Y * b.Y)


def _area(curve):
    amp = G.AreaMassProperties.Compute(curve)
    return amp.Area if amp else 0.0


class _Stud(object):
    """kind: end | corner | field | king | jack | jamb | cripple; opf: the _OpFrame of an
    opening member."""
    __slots__ = ("seg", "s", "facing", "kind", "opf", "run")

    def __init__(self, seg, s, facing, kind, opf=None):
        self.seg, self.s, self.facing, self.kind, self.opf = seg, s, facing, kind, opf
        self.run = None


class _OpFrame(object):
    """Framing of one opening: x0, x1 = rough opening (along the framing centerline from the
    opening center), the z-range left unfilled by cavity insulation, member elevations."""

    def __init__(self, op, seg, sc, x0, x1):
        self.op, self.seg, self.sc, self.x0, self.x1 = op, seg, sc, x0, x1
        self.open_top = op.open_top
        self.head_top = op.rz1          # cripples above start here
        self.sill_bottom = op.rz0       # cripples below end here (windows)
        self.jack_top = op.rz1

    @property
    def door(self):
        return self.op.door or self.op.open_bottom


class Run(object):
    """A stretch of the wall with one bottom and one top: what plates, tracks and studs follow. ctx: the context
    limited to it. low: too low for studs."""

    def __init__(self, ctx, s0, s1, z0, z1):
        self.ctx, self.s0, self.s1, self.z0, self.z1 = ctx, s0, s1, z0, z1
        self.zb, self.zt = z0, z1                 # between the plates / tracks
        self.low = False


class Layout(object):
    """Member sizes and stud positions of one framing band (cached per build)."""

    def __init__(self, ctx, band):
        self.ctx, self.band = ctx, band
        self.runs = self._runs()
        self.slices = self._slices()
        self.rules = self._corner_rules()
        ctx = self.ctx
        o = self.opts = ctx.options(band)
        self.system_name = o.get("system") or DEFAULT_SYSTEM
        self.sys = ctx.lib.framing_system(self.system_name)
        self.metal = self.sys.get("type") == "metal"
        self.material = self.sys.get("material") or band.material
        self.stud_name, self.stud, msg = select_stud(ctx.lib, self.sys, o, band.thickness / ctx.s)
        if msg:
            ctx.warn(msg)
        w_in, d_in = profiles.size(self.stud)
        self.w, self.D = w_in * ctx.s, d_in * ctx.s
        self.spacing = ctx.u(o.get("spacing", self.sys.get("spacing", 16)))
        if self.spacing < 2 * self.w:
            ctx.warn("Stud spacing too small; using {}.".format(units.format_inches(4 * w_in)))
            self.spacing = 4 * self.w
        self.center = _centerline(ctx, band.d_mid)
        self.length_in = self.center.GetLength() / ctx.s
        self._split()
        self._place()
        self._steps()
        self._posts()
        self._backers()
        self.ops = self._openings()

    def opt(self, key, default=None):
        return self.opts.get(key, self.sys.get(key, default))

    def name(self, role, profile):
        return self.sys.get("names", {}).get(role, "{profile}").format(profile=profile)

    def _split(self):
        c = self.center
        kinks = geo.kink_parameters(c)
        seam = c.IsClosed and abs(_turn(c.TangentAtEnd, c.TangentAtStart)) > math.radians(1.0)
        if c.IsClosed and kinks and not seam:
            c = c.DuplicateCurve()
            c.ChangeClosedCurveSeam(kinks[0])
            kinks = geo.kink_parameters(c)
            seam = True
        ts = [c.Domain.T0] + kinks + [c.Domain.T1]
        self.segs = [c.Trim(G.Interval(a, b)) for a, b in zip(ts[:-1], ts[1:])]
        n = len(self.segs)
        self.starts = [("end", 0.0)] * n
        self.ends = [("end", 0.0)] * n
        joints = [(i, i + 1) for i in range(n - 1)]
        if c.IsClosed:
            if seam:
                joints.append((n - 1, 0))
            else:
                self.starts[0] = self.ends[-1] = ("loop", 0.0)
        for a, b in joints:
            th = abs(_turn(self.segs[a].TangentAtEnd, self.segs[b].TangentAtStart))
            if abs(th - math.pi / 2) < SQUARE_TOL:
                kind = ("square", 1.0)
            else:
                kind = ("oblique", min(math.tan(th / 2), 4.0))
            self.ends[a] = kind
            self.starts[b] = kind

    def _place(self):
        w, D, sp = self.w, self.D, self.spacing
        three = self.sys.get("corner") == "three_stud"
        double = bool(self.opt("double_end_studs", False))
        self.studs = []
        for i, seg in enumerate(self.segs):
            Ls = seg.GetLength()
            fixed = []
            st, k = self.starts[i]
            if st == "end":
                fixed.append((0.5 * w, 1, "end"))
                if double:
                    fixed.append((1.5 * w, 1, "end"))
            elif st == "square":
                fixed.append((-0.5 * D + 0.5 * w, 1, "corner"))
                if three:
                    fixed.append((0.5 * D + 0.5 * w, 1, "corner"))
            elif st == "oblique":
                fixed.append((0.5 * D * k + 0.5 * w, 1, "corner"))
            else:
                fixed.append((0.0, 1, "field"))
            et, k = self.ends[i]
            if et == "end":
                fixed.append((Ls - 0.5 * w, -1, "end"))
                if double:
                    fixed.append((Ls - 1.5 * w, -1, "end"))
            elif et == "square":
                fixed.append((Ls - 0.5 * D - 0.5 * w, -1, "corner"))
            elif et == "oblique":
                fixed.append((Ls - 0.5 * D * k - 0.5 * w, -1, "corner"))
            kept = []
            for f in fixed:
                if all(abs(f[0] - g[0]) > 0.5 * w for g in kept):
                    kept.append(f)
            if len(kept) < len(fixed):
                self.ctx.warn("A wall run is too short for its end/corner studs.")
            lo = min(f[0] for f in kept)
            hi = Ls if et == "loop" else max(f[0] for f in kept)
            blocked = [f[0] for f in kept] + ([Ls] if et == "loop" else [])
            n = 1
            while n * sp < Ls - 1e-9:
                s = n * sp
                n += 1
                if lo < s < hi and all(abs(s - b) >= w - 1e-9 for b in blocked):
                    kept.append((s, 1, "field"))
            for s, facing, kind in sorted(kept):
                self.studs.append(_Stud(i, s, facing, kind))

    # -- wall zones ----------------------------------------------------------------
    def _runs(self):
        from ..zones import build as zones
        ctx, band = self.ctx, self.band
        rows = zones.strips(ctx, band)
        if rows is None:
            z0, z1 = ctx.z_range(band)
            return [Run(ctx, None, None, z0, z1)]
        return [Run(zones.piece(ctx, q.s0, q.s1), q.s0, q.s1, q.z0, q.z1) for q in rows]

    def run_at(self, point):
        """The Run over a plan point, None where the layer has nothing."""
        if len(self.runs) == 1 and self.runs[0].s0 is None:
            return self.runs[0]
        crv = self.ctx.curve
        ok, t = crv.ClosestPoint(G.Point3d(point.X, point.Y, crv.PointAtStart.Z))
        s = crv.GetLength(G.Interval(crv.Domain.T0, t)) if t - crv.Domain.T0 > 1e-12 else 0.0
        for r in self.runs:
            if r.s0 - 1e-9 <= s <= r.s1 + 1e-9:
                return r
        return None

    def run_of(self, st):
        """The Run a stud stands in: at a step, the one on its own side."""
        if getattr(st, "run", None) is not None:
            return st.run
        return self.run_at(self.frame(st, self.center.PointAtStart.Z).Origin)

    def _slices(self):
        """[(centerline, z0, z1)] where the wall joined to this one changes with the height, so that this one stops
        at different lengths (joins.geom.slabs). The layout is made for the longest; _spans cuts it."""
        from ..joins import geom as jgeom
        ctx, d = self.ctx, self.band.d_mid
        J = getattr(ctx, "joins", None)
        if J is None or not J.slices or ctx.curve.IsClosed:
            return []
        self.ctx = jgeom.longest(ctx, d, dict((n, (r.z0, r.z1)) for n, r in (("start", self.runs[0]), ("end", self.runs[-1]))))
        z0, z1 = min(r.z0 for r in self.runs), max(r.z1 for r in self.runs)
        return [(jgeom.centerline(c, d), za, zb) for c, za, zb in jgeom.slabs(ctx, z0, z1)]

    def _corner_rules(self):
        """Heights where the layer stands on one side of a corner of the wall only: [(corner, z0, z1, after, offset,
        sign)] (zones.build.Corner.rule)."""
        from ..zones import build as zones
        return [(c,) + r for _, c in zones.corners(self.ctx) for r in c.rule(self.ctx.zone_ids)]

    def _spans(self, point, za, zb, near=0.25):
        """The heights in za..zb where the layer reaches a plan point on its centerline (within `near` stud widths)."""
        rows = [(za, zb)]
        for c, z0, z1, after, off, sign in self.rules:
            n = jplan.left(c.b if after else c.a)
            x, y = point.X - c.P[0], point.Y - c.P[1]
            reach = 2.0 * max(abs(v) for q in c.full if q is not None for v in q)
            if math.hypot(x, y) < reach and sign * (x * n[0] + y * n[1] - off) > 1e-6:
                rows = _minus(rows, z0, z1)
        if self.slices:
            rows = [q for a, b in rows for q in self._sliced(point, a, b, near)]
        return rows

    def _sliced(self, point, za, zb, near):
        out = []
        for crv, z0, z1 in self.slices:
            p = G.Point3d(point.X, point.Y, crv.PointAtStart.Z)
            ok, t = crv.ClosestPoint(p)
            a, b = max(za, z0), min(zb, z1)
            if b - a > 1e-9 and crv.PointAt(t).DistanceTo(p) <= near * self.w:
                if out and abs(out[-1][1] - a) < 1e-9:
                    out[-1] = (out[-1][0], b)
                else:
                    out.append((a, b))
        return out

    def _posts(self):
        """A stud where the wall stops at some heights and runs on at others."""
        w = self.w
        ends = [q for crv, _, _ in self.slices for q in ((crv.PointAtStart, 1), (crv.PointAtEnd, -1))]
        d, z = self.band.d_mid, self.center.PointAtStart.Z
        for c, _, _, after, off, _ in self.rules:              # its own run ends at the other run's offset `off`
            own, other = c.line(not after, d), c.line(after, off)
            s = jplan.intersect(own.p, own.v, other.p, other.v)
            if s is not None and (s < 0) == after:              # (past the corner its corner studs do)
                q = own.at(s)
                ends.append((G.Point3d(q[0], q[1], z), -1 if after else 1))
        for P, side in ends:
            seg, sc = self._seg_station(P)
            x = sc + side * 0.5 * w
            if sc < 1e-6 or sc > self.segs[seg].GetLength() - 1e-6:
                continue
            # it takes the place of a field stud, or of an end stud that would stand past this height's end
            self.studs = [q for q in self.studs if q.seg != seg or abs(q.s - x) >= w - 1e-9
                          or q.kind != "field" and (x - q.s) * side < 1e-9]
            if all(q.seg != seg or abs(q.s - x) >= w - 1e-9 for q in self.studs):
                self.studs.append(_Stud(seg, x, side, "end"))
        self.studs.sort(key=lambda q: (q.seg, q.s))

    def _steps(self):
        """An end stud on each side of every step, and no studs where the layer has nothing."""
        if self.runs[0].s0 is None:
            return
        crv, w = self.ctx.curve, self.w
        z = self.center.PointAtStart.Z
        L = crv.GetLength()
        eps = 2 * self.ctx.tol
        self.studs = [st for st in self.studs if self.run_of(st) is not None]
        new = []
        for r in self.runs:
            for s, side in ((r.s0, 1), (r.s1, -1)):
                if s <= eps and not crv.IsClosed or s >= L - eps and not crv.IsClosed:
                    continue
                ok, t = crv.LengthParameter(min(max(s, 0.0), L))
                seg, sc = self._seg_station(crv.PointAt(t))
                Ls = self.segs[seg].GetLength()
                if sc < self.D or sc > Ls - self.D:
                    continue                      # at a corner: its own studs do
                if any(abs(op.s - s) < op.rx + 3 * w and op.rz0 < r.z1 and op.rz1 > r.z0 for op in self.ctx.openings):
                    continue                      # in or next to an opening: its jamb studs do
                x = sc + side * 0.5 * w
                self.studs = [q for q in self.studs if q.seg != seg or abs(q.s - x) >= w - 1e-9 or q.kind != "field"]
                if all(q.seg != seg or abs(q.s - x) >= w - 1e-9 for q in self.studs + new):
                    st = _Stud(seg, x, side, "end")
                    st.run = r
                    new.append(st)
        self.studs = sorted(self.studs + new, key=lambda q: (q.seg, q.s))

    def _backers(self):
        """Extra studs where other walls join this one (joins: L corner backer, T backers):
        field studs within a stud width give way; a backer next to an end / corner stud is
        dropped."""
        J = getattr(self.ctx, "joins", None)
        if J is None or not J.backers:
            return
        w = self.w
        z = self.center.PointAtStart.Z
        for bk in J.backers:
            p = bk.point(self.band.d_mid, w)
            if p is None:
                continue
            seg, sc = self._seg_station(G.Point3d(p[0], p[1], z))
            Ls = self.segs[seg].GetLength()
            if sc < 0.5 * w - 1e-9 or sc > Ls - 0.5 * w + 1e-9:
                continue
            near = [st for st in self.studs if st.seg == seg and abs(st.s - sc) < w - 1e-9]
            if any(st.kind != "field" for st in near):
                continue
            self.studs = [st for st in self.studs if st not in near] + [_Stud(seg, sc, 1, "corner")]
        self.studs.sort(key=lambda st: (st.seg, st.s))

    # -- openings --------------------------------------------------------------------
    def _seg_station(self, point):
        best = None
        for i, seg in enumerate(self.segs):
            ok, t = seg.ClosestPoint(point)
            d = seg.PointAt(t).DistanceTo(point)
            if best is None or d < best[0]:
                s = seg.GetLength(G.Interval(seg.Domain.T0, t)) if t - seg.Domain.T0 > 1e-12 else 0.0
                best = (d, i, s)
        return best[1], best[2]

    def _openings(self):
        """Drop the studs an opening displaces (the layout grid is kept: studs inside the
        rough opening become cripples) and add its jamb members: wood king + jack studs,
        metal two boxed jamb studs (toe to toe) each side."""
        ctx = self.ctx
        out = []
        w = self.w
        z = self.center.PointAtStart.Z
        inch = ctx.u(1.5)
        for op in ctx.openings:
            if op.zone_z is not None and (op.rz0 > op.zone_z[1] - inch or op.rz1 < op.zone_z[0] + inch):
                continue                          # it only touches this part's edge
            o = op.plane.Origin
            seg, sc = self._seg_station(G.Point3d(o.X, o.Y, z))
            opf = _OpFrame(op, seg, sc, -op.rx, op.rx)
            x0, x1 = opf.x0, opf.x1
            lo, hi = x0 - 2.5 * w + 1e-9, x1 + 2.5 * w - 1e-9
            keep, crip = [], []
            for st in self.studs:
                x = st.s - sc
                if st.seg != seg or not (lo < x < hi):
                    keep.append(st)
                    continue
                if st.kind not in ("field",):
                    ctx.warn("Opening '{}' is too close to a wall end, corner or another opening "
                             "for its framing.".format(op.name))
                    keep.append(st)
                    continue
                if x0 + 0.5 * w - 1e-9 <= x <= x1 - 0.5 * w + 1e-9:
                    crip.append(x)
            if self.metal:
                members = [(x0 - 0.5 * w, -1, "jamb"), (x0 - 1.5 * w, 1, "jamb"),
                           (x1 + 0.5 * w, 1, "jamb"), (x1 + 1.5 * w, -1, "jamb")]
            else:
                members = [(x0 - 0.5 * w, 1, "jack"), (x0 - 1.5 * w, 1, "king"),
                           (x1 + 0.5 * w, -1, "jack"), (x1 + 1.5 * w, -1, "king")]
            members += [(x, 1, "cripple") for x in crip]
            for x, facing, kind in members:
                keep.append(_Stud(seg, sc + x, facing, kind, opf))
            self.studs = sorted(keep, key=lambda st: (st.seg, st.s))
            out.append(opf)
        return out

    def extents(self, st, zb, zt):
        """[(z0, z1)] pieces of a stud between the plates/tracks (zb, zt)."""
        opf = st.opf
        if opf is None or st.kind in ("king", "jamb"):
            return [(zb, zt)]
        if st.kind == "jack":
            return [(zb, zt if opf.open_top else min(opf.jack_top, zt))]
        if opf.open_top:
            return [] if opf.door else [(zb, opf.sill_bottom)]
        out = [(opf.head_top, zt)]
        if not opf.door:
            out.insert(0, (zb, opf.sill_bottom))
        return out

    def _in_wall_of(self, opf, p):
        """False for a bay straight across the room, in another side of the same wall."""
        seg = self.segs[opf.seg]
        ok, t = seg.ClosestPoint(p)
        return seg.PointAt(t).DistanceTo(p) <= self.D

    def exclusions(self, crv):
        """z-ranges a cavity piece (plan curve) must leave empty: the framed opening."""
        amp = G.AreaMassProperties.Compute(crv)
        if amp is None or not self.ops:
            return []
        c = amp.Centroid
        out = []
        for opf in self.ops:
            x = opf.op.local(c)[0]
            if opf.x0 - 1e-9 < x < opf.x1 + 1e-9 and self._in_wall_of(opf, c):
                out.append((None if opf.door else opf.sill_bottom, 1e9 if opf.open_top else opf.head_top))
        return out

    def frame(self, stud, z):
        """Plane at a stud: origin on the centerline at z, X along the wall
        (flipped for studs facing back), Y toward the exterior."""
        seg = self.segs[stud.seg]
        Ls = seg.GetLength()
        sc = min(max(stud.s, 0.0), Ls)
        ok, t = seg.NormalizedLengthParameter(sc / Ls if Ls > 0 else 0.0)
        f = geo.frame_at(seg, t, z)
        o = f.Origin + f.XAxis * (stud.s - sc)
        if stud.facing < 0:
            return G.Plane(o, -f.XAxis, -f.YAxis)
        return G.Plane(o, f.XAxis, f.YAxis)

    def points(self):
        z = self.center.PointAtStart.Z
        return [self.frame(st, z).Origin for st in self.studs]

    def cavity_pieces(self):
        """Closed plan curves of the cavity between the members (cached)."""
        if hasattr(self, "_pieces"):
            return self._pieces
        ctx, band = self.ctx, self.band
        tol = ctx.tol
        d_hi, d_lo = band.d_mid + 0.5 * self.D, band.d_mid - 0.5 * self.D
        eps = max(ctx.u(1.0 / 16), tol * 20)
        cutters = []
        if ctx.curve.IsClosed:
            a, b = geo.offset(ctx.curve, d_hi, tol), geo.offset(ctx.curve, d_lo, tol)
            outer, inner = (a, b) if _area(a) > _area(b) else (b, a)
            cutters.append(inner)
        elif _joined(ctx):
            from ..joins import geom as jgeom
            outer = jgeom.outline(ctx, d_hi, d_lo)
        else:
            outer = geo.band_outline_open(ctx.curve, d_hi, d_lo, tol)
        z = self.center.PointAtStart.Z
        hw, hd = 0.5 * self.w, 0.5 * self.D + eps
        for st in self.studs:
            f = self.frame(st, z)
            pts = [f.PointAt(x, y) for x, y in ((-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd), (-hw, -hd))]
            cutters.append(G.PolylineCurve(pts))
        res = G.Curve.CreateBooleanDifference(outer, cutters, tol)
        min_area = self.D * ctx.u(0.25)
        self._pieces = [c for c in (res or []) if c.IsClosed and _area(c) > min_area]
        return self._pieces


def _joined(ctx):
    J = getattr(ctx, "joins", None)
    return J is not None and bool(J.ends) and not ctx.curve.IsClosed


def _centerline(ctx, d):
    """Centerline of a framing band; at joined wall ends it runs to the join cut (joins)."""
    if _joined(ctx):
        from ..joins import geom as jgeom
        return jgeom.centerline(ctx, d)
    return geo.offset(ctx.curve, d, ctx.tol)


def layout(ctx, band):
    cache = ctx.__dict__.setdefault("_mc_framing", {})
    if band.index not in cache:
        cache[band.index] = Layout(ctx, band)
    return cache[band.index]


def stud_stations(ctx, band):
    """Sorted distances (model units, along ctx.curve from its start) of every stud."""
    crv = ctx.curve
    t0 = crv.Domain.T0
    out = []
    for p in layout(ctx, band).points():
        ok, t = crv.ClosestPoint(p)
        out.append(crv.GetLength(G.Interval(t0, t)) if t - t0 > 1e-12 else 0.0)
    return sorted(out)


# -- geometry helpers ---------------------------------------------------
def _dims(defn):
    vals = []
    for k in ("width", "depth", "flange", "lip", "t"):
        if k in defn:
            vals.append("{:g}".format(round(units.parse_length(defn[k]), 4)))
    return "x".join(vals)


def _channel(ctx, d_hi, d_lo, z_lo, z_hi, t, opening):
    """U-channel following the curve. Outer section [d_lo, d_hi] x [z_lo, z_hi];
    opening: up | down | ext | int. Boolean of two band solids, else 3 pieces."""
    tol = ctx.tol
    e = max(d_hi - d_lo, z_hi - z_lo)
    ci = [d_lo + t, d_hi - t, z_lo + t, z_hi - t]
    ci[{"up": 3, "down": 2, "ext": 1, "int": 0}[opening]] += e if opening in ("up", "ext") else -e
    if _joined(ctx):
        from ..joins import geom as jgeom
        outer = jgeom.band_solids(ctx, d_hi, d_lo, z_lo, z_hi, notch=False)
    else:
        outer = geo.band_solids(ctx.curve, d_hi, d_lo, z_lo, z_hi - z_lo, tol)
    try:
        crv = ctx.curve
        if not crv.IsClosed:
            reach = ctx.joins.reach if _joined(ctx) else 0.0
            crv = crv.Extend(G.CurveEnd.Both, 2 * e + reach, G.CurveExtensionStyle.Line) or crv
        cut = geo.band_solids(crv, ci[1], ci[0], ci[2], ci[3] - ci[2], tol)
        res = G.Brep.CreateBooleanDifference(outer, cut, tol)
        if res and len(res) == len(outer):
            return list(res)
    except Exception:
        pass
    ctx.warn("Channel built from separate web and legs (Boolean failed).")
    if opening == "up":
        rects = [(d_hi, d_lo, z_lo, z_lo + t), (d_hi, d_hi - t, z_lo + t, z_hi), (d_lo + t, d_lo, z_lo + t, z_hi)]
    elif opening == "down":
        rects = [(d_hi, d_lo, z_hi - t, z_hi), (d_hi, d_hi - t, z_lo, z_hi - t), (d_lo + t, d_lo, z_lo, z_hi - t)]
    elif opening == "int":
        rects = [(d_hi, d_hi - t, z_lo, z_hi), (d_hi - t, d_lo, z_lo, z_lo + t), (d_hi - t, d_lo, z_hi - t, z_hi)]
    else:
        rects = [(d_lo + t, d_lo, z_lo, z_hi), (d_hi, d_lo + t, z_lo, z_lo + t), (d_hi, d_lo + t, z_hi - t, z_hi)]
    out = []
    for a, b, za, zb in rects:
        out += ctx.solids(a, b, za, zb)
    return out


STUD_ROLES = {"king": "king_stud", "jack": "jack_stud", "jamb": "jamb_stud", "cripple": "cripple"}


def _studs(ctx, lay):
    """Every stud between the plates / tracks of its run; opening members get their own lengths."""
    loops = profiles.build(lay.stud, ctx.s)
    member = lay.name("stud", lay.stud_name)
    blocks = {}
    out = []
    for st in lay.studs:
        run = lay.run_of(st)
        if run is None or run.low:
            continue
        at = lay.frame(st, lay.center.PointAtStart.Z).Origin
        for za, zz in [q for a, b in lay.extents(st, run.zb, run.zt) for q in lay._spans(at, a, b)]:
            if zz - za < ctx.u(1):
                continue
            L_in = round((zz - za) / ctx.s, 4)
            idx = blocks.get(L_in)
            if idx is None:
                bname = "MC Stud {} [{}] L{:.4f}".format(lay.stud_name.replace('"', "in"), _dims(lay.stud), L_in)
                idx = ctx.block(bname, [geo.extrude_profile(loops[0], G.Plane.WorldXY, L_in * ctx.s)], lay.material)
                blocks[L_in] = idx
            xf = G.Transform.PlaneToPlane(G.Plane.WorldXY, lay.frame(st, za))
            out.append(Part(material=lay.material, role=STUD_ROLES.get(st.kind, "stud"), block=idx, xform=xf,
                            extra={"length": L_in, "member": member, "position": st.kind}))
    return out


def _run(ctx, lay, solids, material, role, member, run=None):
    n = lay.length_in if run is None or run.s0 is None else (run.s1 - run.s0) / ctx.s
    extra = {"length": round(n, 4), "member": member}
    return [Part(s, material, role=role, extra=extra) for s in solids]


def _minus(spans, lo, hi):
    out = []
    for a, b in spans:
        if hi <= a or lo >= b:
            out.append((a, b))
            continue
        if lo > a:
            out.append((a, lo))
        if hi < b:
            out.append((hi, b))
    return out


def _cavity(ctx, lay, limits, rows=None, cut_material=None, cut_member=None):
    """Fill between the members; limits(run) -> (zb, zt); rows(zb, zt) -> z-intervals filled with
    blocking instead. Bays inside an opening skip its framed zone.
    Falls back to one continuous fill band."""
    fill = lay.opts.get("cavity_fill")
    if not fill and not rows:
        return []
    out = []
    try:
        pieces = lay.cavity_pieces()
        if not pieces:
            raise geo.GeometryError("no cavity pieces")
    except Exception as ex:
        if fill:
            ctx.warn("Cavity fill between studs failed ({}); filled as one band.".format(ex))
            band = lay.band
            for r in lay.runs:
                if r.low:
                    continue
                zb, zt = limits(r)
                solids = r.ctx.solids(band.d_mid + 0.5 * lay.D, band.d_mid - 0.5 * lay.D, zb, zt)
                out += [Part(s, fill, role="insulation") for s in _cut_ops(ctx, lay, solids, "the insulation")]
        return out
    spans_of = {}
    for r in lay.runs:
        zb, zt = limits(r)
        cuts = sorted(c for c in (rows(zb, zt) if rows else ()) if zb < c[0] < c[1] < zt)
        base, z = [], zb
        for c0, c1 in cuts:
            base.append((z, c0))
            z = c1
        base.append((z, zt))
        spans_of[id(r)] = zb, base, cuts
    for crv in pieces:
        r = lay.runs[0]
        if r.s0 is not None:
            amp = G.AreaMassProperties.Compute(crv)
            r = lay.run_at(amp.Centroid) if amp is not None else None
        if r is None or r.low:
            continue
        zb, base, cuts = spans_of[id(r)]
        regions = G.Brep.CreatePlanarBreps(crv, ctx.tol)
        if not regions:
            continue
        reg = regions[0]
        run_in = round(_area(crv) / lay.D / ctx.s, 4)
        spans, mycuts = list(base), list(cuts)
        for lo, hi in lay.exclusions(crv):
            lo = zb - 1.0 if lo is None else lo
            spans = _minus(spans, lo, hi)
            mycuts = [c for c in mycuts if c[1] <= lo or c[0] >= hi]
        for c0, c1 in mycuts:
            out.append(Part(geo.extrude_region(reg, c0, c1 - c0, ctx.tol), cut_material, role="blocking",
                            extra={"length": run_in, "member": cut_member}))
        if fill:
            if lay.slices or lay.rules:
                amp = G.AreaMassProperties.Compute(crv)
                spans = [q for a, b in spans for q in lay._spans(amp.Centroid, a, b, 0.05)]
            for z0, z1 in spans:
                if z1 - z0 > ctx.u(0.5):
                    out.append(Part(geo.extrude_region(reg, z0, z1 - z0, ctx.tol), fill, role="insulation",
                                    extra={"area": round(run_in * (z1 - z0) / ctx.s, 2)}))
    return out


# -- openings: headers, sills, tracks ---------------------------------------------
def _header_member(ctx, lay, span, fallback):
    sizes = (lay.sys.get("header") or {}).get("sizes") or []
    pick = None
    for sp, name in sizes:
        if units.parse_length(sp) * ctx.s >= span - ctx.tol:
            pick = name
            break
    if pick is None:
        pick = sizes[-1][1] if sizes else fallback
        if sizes:
            ctx.warn("Opening wider than the largest header in the '{}' header table; using {}.".format(
                lay.system_name, pick))
    return pick, ctx.lib.profile(pick)


def _sweep_parts(ctx, op, poly, xa, xb, material, role, member):
    extra = {"length": round((xb - xa) / ctx.s, 4), "member": member, "opening": str(op.id)}
    return [Part(b, material, role=role, extra=dict(extra)) for b in opgeom.sweep(ctx, op, poly, xa, xb)]


def _rect_yz(y0, y1, z0, z1):
    return [(y0, z0), (y1, z0), (y1, z1), (y0, z1)]


def _channel_yz(y_hi, y_lo, z_lo, z_hi, t, opening):
    """U section in (y, z); opening up | down."""
    pts = [(y_lo, z_lo), (y_hi, z_lo), (y_hi, z_hi), (y_hi - t, z_hi), (y_hi - t, z_lo + t),
           (y_lo + t, z_lo + t), (y_lo + t, z_hi), (y_lo, z_hi)]
    if opening == "down":
        pts = [(y, z_lo + z_hi - z) for y, z in reversed(pts)]
    return pts


def _cut_ops(ctx, lay, solids, what):
    """Every framed opening cut out."""
    cutters = [opf.op.cutter(ctx, opf.x0, opf.x1, opf.op.rz0, opf.op.rz1) for opf in lay.ops]
    return openings.subtract(ctx, solids, cutters, what) if cutters else solids


def _cut_doors(ctx, lay, solids, z_lo, z_hi):
    """Cut plates / tracks out of door openings (between the jambs)."""
    if lay.runs[0].s0 is not None:
        return _cut_ops(ctx, lay, solids, "a plate")       # a window can reach a plate at a zone line
    cutters = [opf.op.cutter(ctx, opf.x0, opf.x1, z_lo - ctx.u(1), z_hi + ctx.u(0.25))
               for opf in lay.ops if opf.door]
    return openings.subtract(ctx, solids, cutters, "a bottom plate") if cutters else solids


def _top_at(lay, op, name="zt"):
    """The lowest top (between the plates) over an opening."""
    if lay.runs[0].s0 is None:
        return getattr(lay.runs[0], name)
    here = [r for r in lay.runs if r.s1 > op.s - op.rx + 1e-9 and r.s0 < op.s + op.rx - 1e-9 and r.z1 > op.rz0]
    return min([getattr(r, name) for r in here] or [max(getattr(r, name) for r in lay.runs)])


def _sill_here(op, lay):
    """This part holds the sill of an opening (and is not a door)."""
    return not op.door and not op.open_bottom


def _wood_openings(ctx, band, lay):
    """Built-up header (plies on edge sized by the span, plywood spacer or rigid insulation to
    fill the wall depth) over the jacks, and a flat rough sill under windows."""
    parts = []
    w = lay.w
    d_hi, d_lo = band.d_mid + 0.5 * lay.D, band.d_mid - 0.5 * lay.D
    for opf in lay.ops:
        op = opf.op
        x0, x1 = opf.x0, opf.x1
        zt = _top_at(lay, op)
        opf.open_top = opf.open_top or op.zone_z is not None and op.rz1 > zt - ctx.u(1)
        name, prof = _header_member(ctx, lay, x1 - x0, "2x10")
        pw_in, hd_in = profiles.size(prof)
        pw, hd = pw_in * ctx.s, hd_in * ctx.s
        zh0 = op.rz1
        zh1 = min(zh0 + hd, zt)
        if zh1 - zh0 < hd - ctx.tol and not opf.open_top:
            ctx.warn("Header over '{}' cut down to {} to fit under the top plates.".format(
                op.name, units.format_inches((zh1 - zh0) / ctx.s)))
        opf.jack_top, opf.head_top = zh0, zh1
        n = max(1, int((lay.D + 1e-6 * ctx.s) / pw))
        rem = lay.D - n * pw
        if n == 2 and rem > ctx.u(0.125):
            layers = [("header", d_hi - pw, d_hi), ("header_spacer", d_lo + pw, d_hi - pw), ("header", d_lo, d_lo + pw)]
        else:
            layers = [("header", d_hi - (i + 1) * pw, d_hi - i * pw) for i in range(n)]
            if rem > ctx.u(0.125):
                layers.append(("header_insulation", d_lo, d_lo + rem))
        member = lay.name("header", name)
        mats = {"header": lay.material, "header_spacer": lay.opt("header_spacer", "Plywood Sheathing"),
                "header_insulation": lay.opt("header_insulation", "Rigid Insulation XPS")}
        if zh1 - zh0 > ctx.tol and not opf.open_top:
            for role, ya, yb in layers:
                parts += _sweep_parts(ctx, op, _rect_yz(ya, yb, zh0, zh1), x0 - w, x1 + w, mats[role], role, member)
        if _sill_here(op, lay):
            ns = max(1, int(lay.opt("sill_plates", 1)))
            opf.sill_bottom = op.rz0 - ns * w
            for j in range(ns):
                parts += _sweep_parts(ctx, op, _rect_yz(d_lo, d_hi, op.rz0 - (j + 1) * w, op.rz0 - j * w),
                                      x0, x1, lay.material, "rough_sill", lay.name("plate", lay.stud_name))
    return parts


def _c_points(prof):
    crv = profiles.build(prof, 1.0)[0]
    pts = [crv.Point(i) for i in range(crv.PointCount)]
    if pts[0].DistanceTo(pts[-1]) < 1e-9:
        pts = pts[:-1]
    return [(p.X, p.Y) for p in pts]


def _metal_openings(ctx, band, lay, t, leg, track_name, deflection):
    """Head track over the opening with a box header (two C's toe to toe at the wall faces,
    closed by a top track) or an L-header (two angles lapping the top track), sill track
    under windows. Jambs are the boxed studs added by the layout."""
    parts = []
    w = lay.w
    d_hi, d_lo = band.d_mid + 0.5 * lay.D + t, band.d_mid - 0.5 * lay.D - t
    tmember = lay.name("track", track_name)
    for opf in lay.ops:
        op = opf.op
        x0, x1 = opf.x0, opf.x1
        z1, zt = _top_at(lay, op, "z1"), _top_at(lay, op)
        opf.open_top = opf.open_top or op.zone_z is not None and op.rz1 > zt - ctx.u(1)
        if opf.open_top:
            _metal_sill(ctx, lay, opf, parts, d_hi, d_lo, leg, t, tmember)
            continue
        htype = str(lay.opt("header_type", (lay.sys.get("header") or {}).get("type", "box"))).lower()
        if htype == "l" and deflection:
            ctx.warn("L-headers need a plain top track; using a box header with the deflection track.")
            htype = "box"
        name, prof = _header_member(ctx, lay, x1 - x0, '8" Metal Stud, 16 ga')
        hd, f, tc = ctx.u(prof["depth"]), ctx.u(prof["flange"]), ctx.u(prof["t"])
        zr = op.rz1
        parts += _sweep_parts(ctx, op, _channel_yz(d_hi, d_lo, zr, zr + leg, t, "up"), x0, x1,
                              lay.material, "head_track", tmember)
        member = lay.name("header", name)
        if htype == "l":
            ang = [(d_hi + tc, z1 + tc), (d_hi + tc - f, z1 + tc), (d_hi + tc - f, z1), (d_hi, z1),
                   (d_hi, z1 + tc - hd), (d_hi + tc, z1 + tc - hd)]
            mid = band.d_mid
            for poly in (ang, [(2 * mid - y, z) for y, z in reversed(ang)]):
                parts += _sweep_parts(ctx, op, poly, x0 - 2 * w - ctx.u(6), x1 + 2 * w + ctx.u(6),
                                      lay.material, "header", member + " L-Header")
            opf.head_top = zr + t
        else:
            zc0 = zr + t
            zc1 = min(zc0 + hd, zt - t)
            if zc1 - zc0 < hd - ctx.tol:
                ctx.warn("Box header over '{}' does not fit under the top track.".format(op.name))
            zc = 0.5 * (zc0 + zc1)
            s = ctx.s
            cpts = _c_points(prof)
            fh = units.parse_length(prof["flange"]) * 0.5
            y_e, y_i = d_hi - t, d_lo + t
            ext = [(y_e - (px + fh) * s, zc + py * s) for px, py in cpts]
            inn = [(y_i + (px + fh) * s, zc + py * s) for px, py in reversed(cpts)]
            for poly in (ext, inn):
                parts += _sweep_parts(ctx, op, poly, x0, x1, lay.material, "header", member)
            parts += _sweep_parts(ctx, op, _channel_yz(d_hi, d_lo, zc1 + t - leg, zc1 + t, t, "down"), x0, x1,
                                  lay.material, "head_track", tmember)
            opf.head_top = zc1 + t
        opf.jack_top = opf.head_top
        _metal_sill(ctx, lay, opf, parts, d_hi, d_lo, leg, t, tmember)
    return parts


def _metal_sill(ctx, lay, opf, parts, d_hi, d_lo, leg, t, member):
    op = opf.op
    if _sill_here(op, lay):
        parts += _sweep_parts(ctx, op, _channel_yz(d_hi, d_lo, op.rz0 - leg, op.rz0, t, "down"), opf.x0, opf.x1,
                              lay.material, "sill_track", member)
        opf.sill_bottom = op.rz0 - t


def _solid_run(ctx, lay, r, d_hi, d_lo, member):
    """A stretch too low for studs: solid blocking."""
    r.low = True
    solids = _cut_ops(ctx, lay, r.ctx.solids(d_hi, d_lo, r.z0, r.z1), "a low part")
    return [Part(s, lay.material, role="blocking", extra={"length": round(lay.length_in, 4), "member": member}) for s in solids]


# -- systems ----------------------------------------------------------------
def _wood(ctx, band, lay, z0, z1):
    pt = lay.w
    nb = int(lay.opt("bottom_plates", 1))
    nt = int(lay.opt("top_plates", 2))
    d_hi, d_lo = band.d_mid + 0.5 * lay.D, band.d_mid - 0.5 * lay.D
    member = lay.name("plate", lay.stud_name)
    parts = []
    for r in lay.runs:
        z0, z1 = r.z0, r.z1
        r.zb, r.zt = z0 + nb * pt, z1 - nt * pt
        if r.zt - r.zb < 4 * pt:
            if r.s0 is None:
                raise geo.GeometryError("Wall too short for wood framing.")
            parts += _solid_run(ctx, lay, r, d_hi, d_lo, lay.name("blocking", lay.stud_name))
            continue
        for j in range(nb):
            solids = _cut_doors(ctx, lay, r.ctx.solids(d_hi, d_lo, z0 + j * pt, z0 + (j + 1) * pt), z0, z0 + nb * pt)
            parts += _run(ctx, lay, solids, lay.material, "plate", member, r)
        for j in range(nt):
            solids = r.ctx.solids(d_hi, d_lo, z1 - (j + 1) * pt, z1 - j * pt)
            if r.s0 is not None:
                solids = _cut_ops(ctx, lay, solids, "a plate")
            parts += _run(ctx, lay, solids, lay.material, "plate", member, r)
    parts += _wood_openings(ctx, band, lay)
    parts += _studs(ctx, lay)
    if ctx.lod == "detail":
        mid = lambda zb, zt: [(0.5 * (zb + zt) - 0.5 * pt, 0.5 * (zb + zt) + 0.5 * pt)]
        parts += _cavity(ctx, lay, lambda r: (r.zb, r.zt), mid if lay.opt("blocking", False) else None, lay.material,
                         lay.name("blocking", lay.stud_name))
    return parts


def _metal(ctx, band, lay, z0, z1):
    lib = ctx.lib
    t = ctx.u(lay.stud.get("t", 0.0346))
    d_hi, d_lo = band.d_mid + 0.5 * lay.D + t, band.d_mid - 0.5 * lay.D - t
    tname, track = _companion(lib, lay.stud, lay.sys.get("track_family"))
    leg = ctx.u(track["flange"]) if track else ctx.u(1.25)
    tname = tname or "Track"
    parts = []
    deflection = bool(lay.opt("deflection_track", False))
    for r in lay.runs:
        z0, z1 = r.z0, r.z1
        if r.s0 is not None and z1 - z0 < ctx.u(14):
            parts += _solid_run(ctx, lay, r, d_hi, d_lo, lay.name("blocking", lay.stud_name))
            continue
        parts += _tracks(ctx, lay, r, d_hi, d_lo, t, leg, tname, deflection)
        if r.zt - r.zb < ctx.u(12):
            raise geo.GeometryError("Wall too short for metal framing.")
    parts += _metal_openings(ctx, band, lay, t, leg, tname, deflection)
    parts += _studs(ctx, lay)
    if ctx.lod == "detail":
        parts += _cavity(ctx, lay, lambda r: (r.zb, r.z1 - t))
        sp = ctx.u(lay.opt("bridging_spacing", 0) or 0)
        crc_name = lay.sys.get("bridging")
        if sp > 0 and crc_name:
            crc = lib.profile(crc_name)
            h, c, tc = ctx.u(crc["depth"]), ctx.u(crc["flange"]), ctx.u(crc["t"])
            for r in lay.runs:
                if r.low:
                    continue
                cutters = [opf.op.cutter(ctx, opf.x0, opf.x1, (r.zb - ctx.u(1)) if opf.door else opf.sill_bottom,
                                         r.z1 if opf.open_top else opf.head_top) for opf in lay.ops]
                zr = r.zb + sp
                while zr + h < r.zt - ctx.u(6):
                    solids = _channel(r.ctx, band.d_mid + 0.5 * c, band.d_mid - 0.5 * c, zr - 0.5 * h, zr + 0.5 * h, tc, "int")
                    parts += _run(ctx, lay, openings.subtract(ctx, solids, cutters, "bridging"),
                                  lay.material, "bridging", lay.name("bridging", crc_name), r)
                    zr += sp
    return parts


def _tracks(ctx, lay, r, d_hi, d_lo, t, leg, tname, deflection):
    """Bottom and top track of a run; sets what is left between them."""
    lib, z0, z1 = ctx.lib, r.z0, r.z1
    cut = (lambda q: _cut_ops(ctx, lay, q, "a track")) if r.s0 is not None else (lambda q: q)
    bottom = _cut_doors(ctx, lay, _channel(r.ctx, d_hi, d_lo, z0, z0 + leg, t, "up"), z0, z0 + leg)
    parts = _run(ctx, lay, bottom, lay.material, "track", lay.name("track", tname), r)
    zt = z1 - t
    if deflection:
        dname, dtrack = _companion(lib, lay.stud, lay.sys.get("deflection_family"))
        dleg = ctx.u(dtrack["flange"]) if dtrack else ctx.u(2.0)
        gap = min(ctx.u(lay.opt("deflection_gap", 0.75)), dleg - ctx.u(0.5))
        parts += _run(ctx, lay, cut(_channel(r.ctx, d_hi, d_lo, z1 - dleg, z1, t, "down")), lay.material,
                      "track", lay.name("track", dname or "Deflection Track"), r)
        zt = z1 - t - gap
    else:
        parts += _run(ctx, lay, cut(_channel(r.ctx, d_hi, d_lo, z1 - leg, z1, t, "down")), lay.material, "track",
                      lay.name("track", tname), r)
    r.zb, r.zt = z0 + t, zt
    return parts


@register
class Framing(Component):
    name = "framing"

    def layer_thickness(self, lib, spec, opts):
        """Inches the layer should be (the chosen stud's depth), or None to keep it."""
        if opts.get("fit", "stud") != "stud":
            return None
        system = lib.framing_system(opts.get("system") or DEFAULT_SYSTEM)
        T = units.parse_length(spec.get("thickness", 0))
        _, stud, _ = select_stud(lib, system, opts, T)
        d = profiles.size(stud)[1]
        return d if abs(d - T) > 1e-6 else None

    def build(self, ctx, band):
        lay = layout(ctx, band)
        z0, z1 = ctx.z_range(band)
        if ctx.lod == "schematic":
            solids = openings.cut(ctx, ctx.solids(band.d_ext, band.d_int, z0, z1), band, z0)
            return [Part(s, lay.material, role="framing") for s in solids]
        return (_metal if lay.metal else _wood)(ctx, band, lay, z0, z1)
