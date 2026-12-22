"""The wall under the mouse while a curve tool draws it (cmd/curvetools.py): both faces along the curve, worked out from close
samples of the line, so a round wall shows as round and a bend it can't follow shows at once, with the reason in the label."""

import math

import Rhino

from .. import curves, geo, theme
from . import ghost, shapes

G = Rhino.Geometry
FREE = 48                       # samples on a free curve while it moves
TICKS = 10


class CurveBand(ghost.WallBand):
    """points: the clicks so far. way and values: what is being drawn (curvetools.Way, Values)."""

    def __init__(self, doc, lib, assembly, params, way, values):
        super(CurveBand, self).__init__(doc, lib, assembly, params)
        self.way, self.values = way, values
        self.last = None                    # (mouse, Look) of the last picture
        self.sweep = None

    def made(self, pts):
        self.values.sweep = self.sweep
        return self.way.make(pts, self.values)

    def faces_from(self, crv):
        """(lo, hi): how far the faces lie from the curve in its own direction (left positive)."""
        side = self.side()
        if crv.IsClosed and crv.ClosedCurveOrientation(G.Vector3d.ZAxis) == G.CurveOrientation.CounterClockwise:
            side = -side
        a, b = side * self.y_int, side * self.y_ext
        return min(a, b), max(a, b), side

    def fault(self, crv, free=curves.FREE):
        """(sentence, (x, y)) when this wall can't follow the curve."""
        if crv.TryGetPolyline()[0]:
            return None
        lo, hi, _ = self.faces_from(crv)
        tol = self.doc.ModelAbsoluteTolerance
        return curves.fault(curves.rows(crv, tol, free), lo, hi, crv.IsClosed, tol, self.s)

    def look(self, mouse):
        """What to draw with the mouse at a point. Kept while the mouse stays: Rhino draws more often than it moves."""
        if self.last is not None and self.last[0].DistanceTo(mouse) < 1e-12 and self.last[2] == len(self.points):
            return self.last[1]
        p = mouse if not self.points else G.Point3d(mouse.X, mouse.Y, self.points[0].Z)
        out = Look()
        try:
            m = self.made(self.points + [p])
            self.sweep = getattr(m, "sweep", None)
            out.guides, out.text = m.guides, m.text
            if m.curve is not None:
                self._faces(m.curve, out)
        except Exception as ex:
            out.why = str(ex)
        self.last = (mouse, out, len(self.points))
        return out

    def _faces(self, crv, out):
        tol = self.doc.ModelAbsoluteTolerance
        z = crv.PointAtStart.Z
        out.closed = crv.IsClosed
        if crv.TryGetPolyline()[0]:
            f = self.faces_of(geo.orient_driver(crv))
            if f is None:
                out.line = shapes.pts(crv)
            else:
                out.strips = [f]
            return
        lo, hi, side = self.faces_from(crv)
        pieces = curves.rows(crv, tol, FREE)
        got = curves.fault(pieces, lo, hi, out.closed, tol, self.s)
        if got is not None:
            out.why, out.spot = got[0], G.Point3d(got[1][0], got[1][1], z)
        at = lambda r, d: G.Point3d(*(r.off(d) + (z,)))
        left = curves.LEFT_IN * self.s
        for piece in pieces:
            out.strips.append(([at(r, side * self.y_ext) for r in piece], [at(r, side * self.y_int) for r in piece]))
            run = []
            for a, b in zip(piece, piece[1:]):              # the part of the line that bends too much
                if curves.pinched(a, b, lo, hi, left):
                    run = run or [at(a, 0.0)]
                    run.append(at(b, 0.0))
                elif run:
                    out.bad.append(run)
                    run = []
            if run:
                out.bad.append(run)

    def label_of(self, look):
        out = [t for t in (look.text,) if t]
        out.append(self.assembly)
        if look.why:
            out = [look.why[:1].upper() + look.why[1:].rstrip(".")] + out
        elif not self.points:
            out.append("{} thick, {} high, location {}".format(shapes.fmt((self.y_ext - self.y_int) / self.s), shapes.fmt(self.height / self.s),
                                                               ghost.props_label(self.params.get("reference", "center"))))
        return out

    def on_draw(self, sender, e):
        try:
            disp, look = e.Display, self.look(e.CurrentPoint)
            ink, thin = ghost._c(ghost._ink()), ghost._c(ghost._ink(), 140)
            fill = ghost._c(ghost._ink(), int(255 * theme.num("canvas.preview.fill_alpha")))
            up = G.Vector3d(0, 0, self.height)
            for ext, itr in look.strips:
                if len(ext) == len(itr) and not look.bad:
                    for i in range(len(ext) - 1):
                        disp.DrawPolygon([ext[i], ext[i + 1], itr[i + 1], itr[i]], fill, True)
                disp.DrawPolyline(ext, ink, 3)
                disp.DrawPolyline(itr, ink, 1)
                step = max(1, (len(ext) - 1) // TICKS) if len(ext) > TICKS else 1
                for a, b in self.ticks(ext[::step], itr):
                    disp.DrawLine(a, b, ink, 1)
                for face in (ext, itr):
                    disp.DrawPolyline([p + up for p in face], thin, 1)
            if look.strips and not look.closed:
                for f, i in ((look.strips[0], 0), (look.strips[-1], -1)):
                    disp.DrawLine(f[0][i], f[1][i], ink, 1)
                    for p in (f[0][i], f[1][i]):
                        disp.DrawLine(p, p + up, thin, 1)
            if look.line:
                disp.DrawPolyline(look.line, ink, 2)
            for a, b in look.guides:
                disp.DrawLine(G.Point3d(a), G.Point3d(b), thin, 1)
            if look.why:
                from . import overlay
                black = ghost._c(overlay.colors()["structure"])
                for run in look.bad:
                    disp.DrawPolyline(run, black, 5)
            if self.xy is not None:
                ghost._tag(disp, e.Viewport, self.label_of(look), self.xy)
        except Exception as ex:
            print("Mind Canvas wall preview: {}".format(ex))


class Look(object):
    """strips: (exterior face, interior face) per piece without a corner. bad: parts of the line that bend too much. why: the
    reason this can't be built."""

    def __init__(self):
        self.strips, self.bad, self.guides, self.line, self.text, self.why, self.spot, self.closed = [], [], [], None, None, None, None, False
