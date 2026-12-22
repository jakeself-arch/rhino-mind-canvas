"""Giving walls a base (MCZones) the way it is used in Rhino: clicks in plan, anywhere on the wall, in a 3D view, with
walls selected first, and settings changed in the panel. Each of the first five checks failed with the command as it was
in 0.2.0-test.18, where the tool often seemed to do nothing. Plain Python 3: python tests/offline/test_wall_parts.py"""
import types

import fakedoc as fd
import fakeinput as fi

doc, engine, library, meta = fd.install()
fi.install()
import Rhino

G = Rhino.Geometry
said = []
Rhino.RhinoApp.WriteLine = said.append


# -- the bits of Rhino that a click on a wall in 3D needs: its mid surface and a ray
class Surface(object):
    def __init__(self, c, up):
        self.P, self.z0, self.z1 = [(p.X, p.Y) for p in c.P], c.P[0].Z, c.P[0].Z + up.Z


def curve_brep(rc, b, tol):
    a, d, out = rc.a, rc.d, []
    for (x0, y0), (x1, y1) in zip(b.P, b.P[1:]):
        ux, uy = x1 - x0, y1 - y0
        den = d.X * uy - d.Y * ux
        if abs(den) < 1e-9:
            continue
        t = ((x0 - a.X) * uy - (y0 - a.Y) * ux) / den
        k = ((a.X + d.X * t - x0) * ux + (a.Y + d.Y * t - y0) * uy) / (ux * ux + uy * uy)
        if 0 <= k <= 1 and b.z0 <= a.Z + d.Z * t <= b.z1:
            out.append(G.Point3d(a.X + d.X * t, a.Y + d.Y * t, a.Z + d.Z * t))
    return True, [], out


def translate(self, v):
    self.P = [G.Point3d(p.X + v.X, p.Y + v.Y, p.Z + v.Z) for p in self.P]
    return True


fd.Obj.Visible = True
G.PolylineCurve.Translate = translate
G.PolylineCurve.PointAtNormalizedLength = lambda self, t: self.PointAt(t * self.GetLength())
G.PolylineCurve.GetNextDiscontinuity = lambda self, c, a, b: (False, 0.0)
G.Surface = types.SimpleNamespace(CreateExtrusion=Surface)
G.Brep = types.SimpleNamespace(CreateFromSurface=lambda s: s)
G.LineCurve = lambda ln: types.SimpleNamespace(a=ln.From, d=ln.Direction)
G.Intersect = types.SimpleNamespace(Intersection=types.SimpleNamespace(CurveBrep=curve_brep))
fi.Camera.CameraLocation = property(lambda s: G.Point3d(0, -1000 * s.s, 1000 * s.c))

from mindcanvas import launch, safe
from mindcanvas.cmd import pick, zones
from mindcanvas.viewport import overlay

lib = library.get()
FC, LS, RE = "Ext - 2x6 Wood, Fiber Cement", "Ext - Limestone Veneer / 2x6 Wood", "Ext - Rammed Earth, 18\" Solid"
obj = lambda i: doc.Objects.FindId(i)
raw = lambda i: meta.params(obj(i)).get("zones")
shown, kept, later = [], [], []
overlay.say = lambda text, error=False: shown.append((text, error))
pick.keep = lambda d, ids: kept.append([str(i) for i in ids])
launch.later = later.append
chosen = []
pick.props.selected = lambda d: [obj(i) for i in chosen]


def wall(a, b, style=FC, **params):
    i = doc.Objects.AddCurve(G.PolylineCurve([G.Point3d(a[0], a[1], 0), G.Point3d(b[0], b[1], 0)]))
    engine.create(doc, obj(i), style, dict({"height": 108}, **params), lib)
    return i


def play(*steps):
    del shown[:], kept[:], later[:], said[:]
    fi.script(*steps)
    r = zones.run()
    assert not fi.Getter.steps, fi.Getter.steps
    return r


def base(i):
    z = raw(i)
    return (z[0]["style"], z[0]["line"]) if z else None


M = fi.Mouse
w, w2 = wall((3, 0), (-3, 0)), wall((3, 2), (-3, 2))

# 1. a click in plan, where a wall is as high as it is anywhere
play((0, 0), "enter")
assert base(w) == (LS, [[0.0, 24.0]]) and raw(w2) is None, (raw(w), shown)
assert kept == [[str(w)]] and len(later) == 1, "the wall stays selected and the panel shows its parts"
# 2. ... anywhere on the wall: its path line is hidden, so nobody can aim at it
play((0, 1.5), "undo", (0, 1.95), "undo", "enter")
assert raw(w2) is None and [t for t, e in shown if e] == [], shown
play((2.9, 1.5), "enter")
assert base(w2) == (LS, [[0.0, 24.0]]), shown
# 3. a height typed in the panel, after the mouse left the wall to get there
play(("Height", "3'"), M((1, 1.6), click=False), M((9, 9), click=False), ("Height", "2'-6\""), (1, 1.6), "enter")
assert base(w2) == (LS, [[0.0, 30.0]]), raw(w2)
# 4. ... or brushed another wall on the way: only a clicked wall changes
was = raw(w), raw(w2)
play(M((0, 0), click=False), M((0, 2), click=False), ("Height", "4'"), "enter")
assert (raw(w), raw(w2)) == was
# 5. a wall that can't be read is said, not left out in silence
real = zones.edit.Wall
zones.edit.Wall = lambda *a: (_ for _ in ()).throw(ValueError("odd"))
play()
assert "2 walls can't be read" in shown[0][0] and shown[0][1], shown
zones.edit.Wall = real

# what is wrong is said in the view and in the panel, not only in the command line
play(("Height", "2'"), (0, 9), "enter")
assert shown[-1] == ("There is no wall there. Click on a wall.", True) and fi.CARDS[-1].note == shown[-1][0]
for bad in ("abc", "1\""):
    try:
        play(("Height", bad), "enter")
        assert False, bad
    except ValueError:
        pass
# a style: the next bases get it, and a wall that has one gets the new style with its steps kept
prm = dict(meta.params(obj(w)), zones=[{"style": LS, "line": [[0.0, 24.0], [30.0, 48.0]], "joint": "gap"}])
engine.rebuild_as(doc, obj(w), FC, prm, lib)
play(("Style", RE), ("Height", "3'"), (0, 0), "enter")
assert raw(w)[0]["style"] == RE and raw(w)[0]["line"] == [[0.0, 36.0], [30.0, 60.0]] and raw(w)[0]["joint"] == "gap", raw(w)
play("enter")
assert fi.CARDS[-1].option("Height").shown() == "3'-0\"" or fi.CARDS[-1].option("Height").shown() == "3'", "the last ones are remembered"
# the preview shows on the wall under the mouse and says what a click does
play(M((0, 1.7), click=False), "enter")
tags = [a for n, a in fi.DRAWN if n == "DrawLine"]
assert tags, "nothing is drawn"
# the wall's own style as a base is refused in words
play(("Style", FC), (0, 1.7), "enter")
assert "Pick another style" in shown[-1][0] and shown[-1][1] and raw(w2) == was[1]
zones.edit.remember(LS, 24.0)

# in a 3D view too
w3 = wall((3, 5), (-3, 5))
Rhino.fake_view = fi.Camera(tilt=60)
play((0, 4.8, 8), "enter")                      # above the wall in front of it
assert base(w3) == (LS, [[0.0, 24.0]]), (raw(w3), shown)
Rhino.fake_view = fi.VIEW
# two storeys over each other in plan: the one on the construction plane
up = wall((3, 5), (-3, 5), base_offset=120)
Rhino.fake_view = fi.Camera(plane_z=10.0)
play((0, 5), "enter")
assert base(up) == (LS, [[0.0, 24.0]]), shown
Rhino.fake_view = fi.VIEW

# walls selected first: they get their base at once, as one step, and nothing has to be clicked
a, b, c = wall((3, 8), (-3, 8)), wall((3, 10), (-3, 10)), wall((3, 12), (-3, 12), LS)
chosen[:] = [a, b, w]
before = raw(w)
steps, edits = safe.edit, []


def counted(*x, **k):
    edits.append(x[1])
    return steps(*x, **k)


safe.edit = counted
play()
assert base(a) == base(b) == (LS, [[0.0, 24.0]]) and raw(w) == before and len(edits) == 1, (raw(a), edits)
assert kept == [[str(a), str(b), str(w)]] and len(later) == 1 and not fi.PROMPTS
safe.edit = steps
chosen[:] = [c]                                 # a limestone wall gets another stone
play()
assert raw(c)[0]["style"] == RE, raw(c)
play()                                          # nothing twice
assert len(raw(c)) == 1 and "in the panel" in shown[-1][0]
chosen[:] = []
print("test_wall_parts: OK")
