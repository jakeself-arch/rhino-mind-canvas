"""Light brick: every brick and joint of a wall, merged into one mesh per material.

masonry.py and veneer.py lay out the same bricks, joints and ties either way. With the layer option
build = "separate" each becomes an object of its own (a 20' x 10' wall: about 2,600). With "light"
(the default) they become `Unit`s, and `parts()` merges them:

    Brick       one closed solid per brick, all in one mesh object
    Mortar      the head and bed joints, one mesh object
    Weep Vent, Brick Tie   one mesh object each
    + the soldiers / rowlocks / their joints at an opening: one mesh per material, tagged with it

The bricks keep their size, place, joints and depth, so elevations and sections stay true. Every flat
face has points of its own (unwelded), which gives crisp shading and lets line drawings find the edges.

Most bricks are alike and courses repeat, so `mesh()` makes each shape once, copies it along its row, and
copies each distinct row up the wall. Everything down to `mesh()`
is plain Python (tests/offline/test_light_brick.py).
"""

import math

from .base import Part

BUILDS = ("light", "separate")
DEFAULT_BUILD = "light"        # when neither the layer nor the wall says
TIE_SIDES = 4                  # wires are 3/16" thick: square is enough
RING_STEPS = 6


class LightError(Exception):
    """A light mesh could not be made; masonry.py then builds separate bricks."""


def wanted(options):
    b = str(options.get("build") or DEFAULT_BUILD).lower()
    return b != "separate"


# -- units: closed solids as lists of flat faces ------------------------------------------------------
class Unit(object):
    """One brick, joint, weep or tie. faces: flat polygons of (x, y, z), counter-clockwise seen from
    outside; volume / area in model units."""

    __slots__ = ("faces", "material", "role", "extra", "area")

    def __init__(self, faces, material, role, extra=None, area=0.0):
        self.faces, self.material, self.role = faces, material, role
        self.extra = extra or {}
        self.area = area

    def volume(self):
        o = self.faces[0][0]
        v = 0.0
        for f in self.faces:
            a = _sub(f[0], o)
            for p, q in zip(f[1:], f[2:]):
                b, c = _sub(p, o), _sub(q, o)
                v += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
                      + a[2] * (b[0] * c[1] - b[1] * c[0]))
        return v / 6.0


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def prism(base, vec):
    """Faces of a flat polygon [(x, y, z)] carried along vec."""
    n = [0.0, 0.0, 0.0]
    for p, q in zip(base, base[1:] + base[:1]):
        n[0] += (p[1] - q[1]) * (p[2] + q[2])
        n[1] += (p[2] - q[2]) * (p[0] + q[0])
        n[2] += (p[0] - q[0]) * (p[1] + q[1])
    if n[0] * vec[0] + n[1] * vec[1] + n[2] * vec[2] < 0:
        base = base[::-1]
    tip = [(p[0] + vec[0], p[1] + vec[1], p[2] + vec[2]) for p in base]
    k = len(base)
    return ([base[::-1], tip]
            + [[base[i], base[(i + 1) % k], tip[(i + 1) % k], tip[i]] for i in range(k)])


def framed(o, X, Y, poly, h):
    """Faces of a plan polygon [(x, y)] in the frame o, X, Y (Rhino points / vectors), h tall."""
    ox, oy, oz, a, b, c, d = o.X, o.Y, o.Z, X.X, X.Y, Y.X, Y.Y      # read once: each one is a trip to Rhino
    return prism([(ox + a * x + c * y, oy + b * x + d * y, oz) for x, y in poly], (0.0, 0.0, h))


def section(o, X, Y, z, poly_yz, w):
    """Faces of a (y, z) polygon at the frame's origin (its heights measured from z), w long along X."""
    ox, oy, c, d = o.X, o.Y, Y.X, Y.Y
    return prism([(ox + c * y, oy + d * y, z + q) for y, q in poly_yz], (X.X * w, X.Y * w, 0.0))


def tube(rings, closed=False):
    """Faces of a strip through rings of four points (front bottom, back bottom, back top, front top),
    left to right seen from the front."""
    out = []
    pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if closed else [])
    for a, b in pairs:
        for i in range(4):
            j = (i + 1) % 4
            out.append([a[i], a[j], b[j], b[i]])
    if not closed:
        out += [list(rings[0])[::-1], list(rings[-1])]
    u = Unit(out, None, None)
    return out if u.volume() >= 0 else [f[::-1] for f in out]


# -- ties -----------------------------------------------------------------------------------------------
def _bar(p, q, r, sides=TIE_SIDES):
    """A straight wire from p to q."""
    d = _sub(q, p)
    L = math.sqrt(sum(x * x for x in d))
    if L < 1e-9:
        return []
    d = tuple(x / L for x in d)
    a = (0.0, 0.0, 1.0) if abs(d[2]) < 0.9 else (1.0, 0.0, 0.0)
    u = (d[1] * a[2] - d[2] * a[1], d[2] * a[0] - d[0] * a[2], d[0] * a[1] - d[1] * a[0])
    k = math.sqrt(sum(x * x for x in u))
    u = tuple(x / k for x in u)
    v = (d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0])
    ring = []
    for i in range(sides):
        t = 2 * math.pi * (i + 0.5) / sides
        c, s = r * math.cos(t), r * math.sin(t)
        ring.append(tuple(p[m] + u[m] * c + v[m] * s for m in range(3)))
    return prism(ring, tuple(x * L for x in d))


def _ring(cx, cy, cz, R, r):
    """A flat wire eye around the vertical axis through (cx, cy)."""
    rings = []
    for i in range(RING_STEPS):
        t = -2 * math.pi * i / RING_STEPS
        c, s = math.cos(t), math.sin(t)
        P = lambda q, z: (cx + q * c, cy + q * s, cz + z)
        rings.append([P(R + r, -r), P(R - r, -r), P(R - r, r), P(R + r, r)])
    return tube(rings, closed=True)


def tie_solids(gap, emb, screw, wire):
    """The adjustable tie of veneer.tie_geometry with square wires: [faces], inches, same frame."""
    r = 0.5 * wire * math.sqrt(math.pi / 2)        # a square with the wire's cross section
    t = 0.105
    out = [prism([(-0.625, 0, 0.5), (0.625, 0, 0.5), (0.625, 0, 3.5), (-0.625, 0, 3.5)], (0, t, 0)),
           _bar((0, t + 0.12, 2.75), (0, -screw, 2.75), 0.11),
           _bar((0, t, 2.75), (0, t + 0.12, 2.75), 0.25, 6)]
    eye = max(0.3, min(0.75, gap * 0.4))
    yp = eye + 0.22
    for x in (-0.5, 0.5):
        out += [_bar((x, t, 1.25), (x, eye, 1.25), r), _ring(x, yp, 1.25, 0.22, 0.5 * wire * 0.9),
                _bar((x, yp, -0.7 * r), (x, yp, 1.85), r), _bar((x, yp, 0), (x, emb, 0), r)]
    out.append(_bar((-0.5 - 0.7 * r, emb, 0), (0.5 + 0.7 * r, emb, 0), r))
    return [f for f in out if f]


def placed(faces, o, X, Y, s):
    """Faces in inches -> model units on the frame o, X, Y (Z up)."""
    ox, oy, oz, a, b, c, d = o.X, o.Y, o.Z, X.X, X.Y, Y.X, Y.Y
    return [[(ox + (a * x + c * y) * s, oy + (b * x + d * y) * s, oz + z * s) for x, y, z in f]
            for f in faces]


# -- merging ---------------------------------------------------------------------------------------------
class Row(object):
    """The solids of one distinct row (lists of faces, heights from its own bottom) and every height it
    stands at."""

    __slots__ = ("solids", "zs")

    def __init__(self, solids, z):
        self.solids, self.zs = solids, [z]

    @property
    def faces(self):
        return [f for b in self.solids for f in b]


class Bunch(object):
    """What becomes one mesh object."""

    def __init__(self, material, role, extra, rows, tally):
        self.material, self.role, self.extra, self.rows, self.tally = material, role, extra, rows, tally

    def faces(self):
        """Every face in place."""
        for r in self.rows:
            for z in r.zs:
                for f in r.faces:
                    yield [(x, y, q + z) for x, y, q in f]

    def counts(self):
        """(faces, points) of the finished mesh."""
        n = sum(_quads(f) * len(r.zs) for r in self.rows for f in r.faces)
        return n, sum(len(f) * len(r.zs) for r in self.rows for f in r.faces)


def _quads(f):
    return 1 if len(f) <= 4 else len(f) - 2


def _key(solid, o, eps):
    return tuple(tuple(int(round((p[i] - o[i]) / eps)) for i in (0, 1, 2)) for f in solid for p in f)


def rows(units, eps):
    """Units -> Rows: units standing at one height are a row; equal rows are kept once."""
    levels = {}
    for u in units:
        z = min(p[2] for f in u.faces for p in f)
        levels.setdefault(int(round(z / eps)), []).append((z, u))
    out, seen = [], {}
    for k in sorted(levels):
        z = levels[k][0][0]
        solids = [[[(p[0], p[1], p[2] - z) for p in f] for f in u.faces] for _, u in levels[k]]
        key = tuple(_key(b, (0.0, 0.0, 0.0), eps) for b in solids)
        r = seen.get(key)
        if r is None:
            r = seen[key] = Row(solids, z)
            out.append(r)
        else:
            r.zs.append(z)
    return out


def tally(units, s):
    """{role: [count, cubic inches, square inches]} for MCSchedule."""
    out = {}
    for u in units:
        t = out.setdefault(u.role, [0, 0.0, 0.0])
        t[0] += 1
        t[1] += abs(u.volume()) / s ** 3
        t[2] += u.area / s ** 2
    return dict((k, [n, round(v, 3), round(a, 3)]) for k, (n, v, a) in out.items())


NAMES = {"weep": "weep", "brick_tie": "brick_tie"}


def bunches(units, s):
    """Units -> Bunches, one per material (and opening). s: model units per inch."""
    groups, order = {}, []
    for u in units:
        kind = "mortar" if u.role.startswith("mortar") else NAMES.get(u.role, "brick")
        k = (u.material, kind, u.extra.get("opening"))
        if k not in groups:
            groups[k] = []
            order.append(k)
        groups[k].append(u)
    out = []
    for k in order:
        us = groups[k]
        material, kind, opening = k
        roles = set(u.role for u in us)
        extra = {"units": tally(us, s)}
        for key in us[0].extra:                       # what all of them share (opening, embed)
            if all(u.extra.get(key) == us[0].extra[key] for u in us):
                extra[key] = us[0].extra[key]
        role = roles.pop() if opening and len(roles) == 1 else kind
        out.append(Bunch(material, role, extra, rows(us, 1e-4 * s), extra["units"]))
    return out


# -- to Rhino ----------------------------------------------------------------------------------------------
def mesh(bunch, eps):
    """The Rhino mesh of a Bunch (eps: what counts as the same place, 1/10000 in.). Raises LightError when Rhino hands back something incomplete."""
    import Rhino
    import System
    G = Rhino.Geometry
    shapes, rows_ = {}, []
    for r in bunch.rows:
        row = _join(G, System, [_brick(G, System, shapes, b, eps) for b in r.solids])
        for z in r.zs:
            rows_.append(_moved(G, row, 0.0, 0.0, z))
    if not rows_:
        raise LightError("no bricks")
    big = _join(G, System, rows_)
    want = bunch.counts()
    if (big.Faces.Count, big.Vertices.Count) != want:
        raise LightError("the mesh has {} of {} faces".format(big.Faces.Count, want[0]))
    if big.Normals.Count != big.Vertices.Count:
        big.Normals.ComputeNormals()
    if not big.IsClosed:
        raise LightError("the mesh is not closed")
    return big


def _moved(G, m, x, y, z):
    c = m.DuplicateMesh()
    c.Translate(G.Vector3d(x, y, z))
    return c


def _join(G, System, meshes):
    """One mesh of many in one call (appending one by one copies the growing mesh every time)."""
    if len(meshes) > 1:
        meshes[0].Append(System.Array[G.Mesh](meshes[1:]))
    return meshes[0]


def _brick(G, System, shapes, solid, eps):
    """A copy of the solid's shape, moved to its place. Shapes start at their first point."""
    o = solid[0][0]
    k = _key(solid, o, eps)
    if k not in shapes:
        shapes[k] = _shape(G, System, [[_sub(p, o) for p in f] for f in solid])
    return _moved(G, shapes[k], *o)


def _shape(G, System, faces):
    m = G.Mesh()
    m.Vertices.UseDoublePrecisionVertices = True
    add, tri = m.Vertices.Add, m.Faces.AddFace
    n = nf = 0
    ngons = []
    for f in faces:
        for x, y, z in f:
            add(float(x), float(y), float(z))
        k = len(f)
        if k == 4:
            tri(n, n + 1, n + 2, n + 3)
            nf += 1
        else:
            for i in range(1, k - 1):
                tri(n, n + i, n + i + 1)
            if k > 4:
                ngons.append((list(range(n, n + k)), list(range(nf, nf + k - 2))))
            nf += k - 2
        n += k
    for v, fs in ngons:                           # a five-sided end reads as one face
        ints = System.Array[System.Int32]
        m.Ngons.AddNgon(G.MeshNgon.Create(ints(v), ints(fs)))
    m.Normals.ComputeNormals()
    return m


def parts(units, s):
    """Units -> Parts (all of them, or LightError)."""
    try:
        return [Part(mesh(b, 1e-4 * s), b.material, role=b.role, extra=b.extra) for b in bunches(units, s)]
    except LightError:
        raise
    except Exception as ex:
        raise LightError(str(ex))
