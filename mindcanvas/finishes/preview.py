"""The style under the mouse in MCSiding / MCTrim: which wall face it points at, and the pattern's lines
(or the outline of the trim) on it. Nothing is built; a face's lines are worked out once and kept."""

import Rhino

from .. import geo, meta
from ..viewport import ghost
from . import build, edit, field, picture, styles, trimplan

G = Rhino.Geometry


ORANGE = (255, 120, 0)              # the look of the other placing previews without the UI's design tokens


def colors():
    """(line, halo, line width, halo width) for what is about to be made: the design tokens' (theme.py) when the
    UI is there, else the look of the other placing previews."""
    try:
        from .. import theme
        from ..viewport import overlay
        c = overlay.colors()
        return (ghost._c(c[theme.get("canvas.preview.color")]), ghost._c(c["halo"]),
                int(theme.num("canvas.preview.width")), int(round(2 * theme.num("canvas.halo_width"))))
    except Exception:
        return ghost._c(ORANGE), None, 1, 0


def side_of(target, vp, xy, point):
    """"exterior" / "interior": the side of a wall the eye is on."""
    crv = target.curve
    ok, t = crv.ClosestPoint(G.Point3d(point.X, point.Y, crv.PointAtStart.Z))
    n = geo.frame_at(crv, t).YAxis                      # toward the exterior
    ok, ray = vp.GetFrustumLine(float(xy[0]), float(xy[1]))
    if ok:
        d = ray.To - ray.From
        if d.Length > 0:
            d.Unitize()
            look = d * n
            # GetFrustumLine runs from the near to the far plane on some projections, back on others
            if d * vp.CameraDirection < 0:
                look = -look
            if abs(look) > 0.02:
                return "exterior" if look < 0 else "interior"
            # a plan: the side of the wall's middle the mouse is on
            ok2, tt = Rhino.Geometry.Intersect.Intersection.LinePlane(ray, geo.horizontal_plane(crv.PointAtStart.Z))
            if ok2:
                p = ray.PointAt(tt)
                return "exterior" if (p - crv.PointAt(t)) * n > 0 else "interior"
    return "exterior"


class Preview(object):
    """style: the name shown (None: outline only). limits: (from, to) heights in inches above the base."""

    def __init__(self, doc, lib, type_):
        self.doc, self.lib, self.type = doc, lib, type_
        self.style, self.limits, self.spread = None, (0.0, None), False
        self.record = None              # an unsaved version of the style, while it is edited
        self.profiles = {}              # ... and profiles drawn for it
        self.look = None
        self.current = None             # (Target, face, point)
        self.xy = None
        self._cache = {}
        self.tgts = ghost.targets(doc, lib, ("wall",))

    def refresh(self):
        """After an edit: the walls stand where they stood, only the lines on them are worked out again."""
        self._cache = {}

    def params(self, hit):
        """The settings of the wall pointed at, as they are now."""
        o = edit._obj(self.doc, hit[0].driver.Id)
        return meta.params(o) if o is not None else {}

    def pick(self, vp, xy):
        """(Target, face, point) under a screen point, or None."""
        hit = ghost.hit(self.doc, self.tgts, vp, xy)
        if hit is None:
            return None
        return hit[0], side_of(hit[0], vp, xy, hit[1]), hit[1]

    def height(self, hit):
        """Inches above the wall's base of the point pointed at."""
        s = Rhino.RhinoMath.UnitScale(Rhino.UnitSystem.Inches, self.doc.ModelUnitSystem)
        return max(0.0, (hit[2].Z - hit[0].z0) / s)

    def on_mouse_move(self, sender, e):
        try:
            p = e.WindowPoint
            self.xy = (p.X, p.Y)
            self.current = self.pick(e.Viewport, self.xy)
        except Exception as ex:
            self.current = None
            print("Mind Canvas siding / trim preview: {}".format(ex))

    # -- the lines ---------------------------------------------------------------------------------------
    def lines(self, driver_id, face):
        """Polylines (world points) of the current style on a wall face."""
        key = (driver_id, face, self.style, self.limits, id(self.record))
        if key not in self._cache:
            try:
                self._cache[key] = face_lines(self.doc, self.lib, driver_id, face, self.type, self.style,
                                              self.limits, self.record, self.profiles)
            except Exception as ex:
                print("Mind Canvas siding / trim preview: {}".format(ex))
                self._cache[key] = []
        return self._cache[key]

    def on_draw(self, sender, e):
        try:
            if self.current is None:
                return
            tg, face, _ = self.current
            if self.look is None:
                self.look = colors()
            line, halo, width, wider = self.look
            segs = self.lines(str(tg.driver.Id), face)
            if halo is not None and len(segs) < 400:
                for a, b in segs:
                    e.Display.DrawLine(a, b, halo, width + wider)
            for a, b in segs:
                e.Display.DrawLine(a, b, line, width if len(segs) < 400 else 1)
            if self.xy is not None:
                has = edit.style_at(self.params(self.current), edit.COMPONENTS[self.type], face, self.height(self.current))
                txt = [self.style or "", "{} face".format(face)]
                if has:
                    txt.append("has {}".format(has))
                ghost._tag(e.Display, e.Viewport, txt, self.xy)
        except Exception as ex:
            print("Mind Canvas siding / trim preview: {}".format(ex))


def face_lines(doc, lib, driver_id, face, type_, style, limits=(0.0, None), record=None, profiles=None):
    """[(world point, world point)] for a style on a wall face, laid out without building it."""
    from ..kinds import wall as wallkind
    o = edit._obj(doc, driver_id)
    prm = meta.params(o)
    view = styles.library_of(doc, lib)
    if profiles:
        t = styles.table(doc)
        t["profiles"].update(profiles)
        view = styles.with_table(lib, t)
    if record is None and style:
        record = styles.record(view, style)
    # the wall as it will be, so the preview sits where the siding goes
    if type_ == "siding":
        after = edit.with_siding(prm, face, style, limits[0], limits[1]) if style else prm
    else:
        after = edit.with_trim(prm, face, style) if style else prm
    ctx = wallkind.make_context(doc, lib, o, meta.get(o, meta.ASSEMBLY), after)
    L = build.layout(ctx, face)
    s = ctx.s
    out = []

    def add(run, segs, y):
        for (u0, z0), (u1, z1) in segs:
            us = [u0] + [u for u in run.us[1:-1] if min(u0, u1) < u < max(u0, u1)] + [u1]
            if u1 < u0:
                us[1:-1] = us[1:-1][::-1]
            pts = []
            for u in us:
                x, yy = run.world(u, y)
                f = (u - u0) / (u1 - u0) if u1 != u0 else 0.0
                pts.append((x, yy, z0 + (z1 - z0) * f))
            if u1 == u0:
                pts = [pts[0][:2] + (z0,), pts[0][:2] + (z1,)]
            for a, b in zip(pts, pts[1:]):
                out.append((G.Point3d(a[0] * s, a[1] * s, a[2] * s), G.Point3d(b[0] * s, b[1] * s, b[2] * s)))

    if not style:                          # only the outline of the face
        for i, run in enumerate(L.face.runs):
            add(run, picture.outline(field.Region(0.0, run.length, L.face.z0, L.face.tops[i], L.face.holes[i])), 1.0)
        return out
    if type_ == "siding":
        z = next((z for z in L.zones if z.name == style and z.lo <= (limits[0] or 0.0) + 0.01), None)
        if z is None:
            return out
        z.style = styles.siding(record)
        for i, run in enumerate(L.face.runs):
            r = build.region(L, i, z)
            y = z.style["thickness"] + 0.05
            add(run, picture.outline(r) + picture.pattern_lines(run, r, z.style, build.origin(L, z)), y)
        return out
    st = styles.trim(view, record) if record else {}
    for i, run in enumerate(L.face.runs):
        F = L.face
        P = trimplan.plan(run, F.z0, F.tops[i][0][1], st, F.opens[i], F.holes[i], F.level(i),
                          lift=(F.tops[i][0][1], F.tops[i][-1][1]))
        segs = []
        for m in P.members:
            segs += member_edges(run, m)
        add(run, segs, 1.0)
    return out


def member_edges(run, m):
    """The outline of a trim member seen from the front, as a box in (u, z)."""
    us, zs = [], []
    for x, y, z in m.solid.pts:
        us.append(run.project(x, y)[0])
        zs.append(z)
    a, b, c, d = min(us), max(us), min(zs), max(zs)
    return [((a, c), (b, c)), ((b, c), (b, d)), ((b, d), (a, d)), ((a, d), (a, c))]
