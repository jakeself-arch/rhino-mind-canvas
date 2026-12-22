"""Light brick: every brick and joint of a wall, merged into one mesh per material.

masonry.py lays out the bricks and joints as `Unit`s, and `parts()` merges them:

    Brick       one closed solid per brick, all in one mesh object
    Mortar      the bed joints, and the head joints that can be seen from more than one side: closed solids
    Head joints of a plain stretch of wall: only their front faces, one mesh object
    Weep Vent   one mesh object
    + the soldiers / rowlocks / their joints at an opening: one mesh per material, tagged with it

The bricks keep their size, place, joints and depth, so elevations and sections stay true. They are closed because
Rhino only fills the cut of a closed solid: without its back, a brick would lose its hatch in every section. A plain
head joint (role `mortar_head`) is a 3/8" strip with a brick on both sides, so its front is all anyone sees. It
carries its `depth` in inches, from which drawing/cut.py makes it whole again where a section goes through it.

Every flat face has points of its own (unwelded), which gives crisp shading and lets line drawings find the edges.
Most bricks are alike and courses repeat, so `mesh()` makes each shape once, copies it along its row, and
copies each distinct row up the wall. Everything down to `mesh()` is plain Python (tests/offline/test_light_brick.py).
"""

from .base import Part


class LightError(Exception):
    """The mesh could not be made. It is raised before anything in the model has changed."""


# -- units: closed solids as lists of flat faces ------------------------------------------------------
class Unit(object):
    """One brick, joint or weep. faces: flat polygons of (x, y, z), counter-clockwise seen from outside;
    volume / area in model units. front: plan direction (x, y) the unit faces when nothing but its front can
    be seen; only that face reaches Rhino then."""

    __slots__ = ("faces", "material", "role", "extra", "area", "front")

    def __init__(self, faces, material, role, extra=None, area=0.0, front=None):
        self.faces, self.material, self.role = faces, material, role
        self.extra = extra or {}
        self.area = area
        self.front = front

    def seen(self):
        """The faces that go into the mesh."""
        if self.front is None:
            return self.faces
        return [max(self.faces, key=lambda f: min(self._out(p) for p in f))]

    def depth(self):
        """How far the unit reaches behind its front."""
        ys = [self._out(p) for f in self.faces for p in f]
        return max(ys) - min(ys)

    def _out(self, p):
        return p[0] * self.front[0] + p[1] * self.front[1]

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

    def __init__(self, material, role, extra, rows, closed=True):
        self.material, self.role, self.extra, self.rows, self.closed = material, role, extra, rows, closed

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
        z = min(p[2] for f in u.faces for p in f)       # seen or not: the row stands on its bottom
        levels.setdefault(int(round(z / eps)), []).append((z, u))
    out, seen = [], {}
    for k in sorted(levels):
        z = levels[k][0][0]
        solids = [[[(p[0], p[1], p[2] - z) for p in f] for f in u.seen()] for _, u in levels[k]]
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


def bunches(units, s):
    """Units -> Bunches, one per material (and opening). s: model units per inch."""
    groups, order = {}, []
    for u in units:
        kind = "mortar" if u.role.startswith("mortar") else "weep" if u.role == "weep" else "brick"
        depth = None
        if u.front is not None:
            kind, depth = u.role, round(u.depth() / s, 4)
        k = (u.material, kind, u.extra.get("opening"), depth)
        if k not in groups:
            groups[k] = []
            order.append(k)
        groups[k].append(u)
    out = []
    for k in order:
        us = groups[k]
        material, kind, opening, depth = k
        roles = set(u.role for u in us)
        extra = {"units": tally(us, s)}
        if opening:
            extra["opening"] = opening
        if depth is not None:
            extra["depth"] = depth
        role = roles.pop() if opening and len(roles) == 1 else kind
        out.append(Bunch(material, role, extra, rows(us, 1e-4 * s), depth is None))
    return out


# -- to Rhino ----------------------------------------------------------------------------------------------
def mesh(bunch, eps, warn=None):
    """The Rhino mesh of a Bunch (eps: what counts as the same place, 1/10000 in.). Three ways to get there, fastest
    first; the next one is only tried when Rhino hands back something incomplete. LightError when none works."""
    import Rhino
    import System
    G = Rhino.Geometry
    want = bunch.counts()
    if not want[0]:
        raise LightError("no bricks came out")
    big, why = None, "no mesh"
    for way in (_in_rows, _one_by_one, _face_by_face):
        try:
            big = way(G, System, bunch, eps)
        except Exception as ex:
            big, why = None, str(ex) or type(ex).__name__
            continue
        if (big.Faces.Count, big.Vertices.Count) == want:
            break
        big, why = None, "the mesh has {} of {} faces".format(big.Faces.Count, want[0])
    if big is None:
        raise LightError("The {} mesh of a brick wall could not be made ({}).".format(bunch.material, why))
    if big.Normals.Count != big.Vertices.Count:
        big.Normals.ComputeNormals()
    if warn is not None and bunch.closed and not big.IsClosed:
        warn("The {} mesh is not closed; Rhino's sections may not fill it.".format(bunch.material))
    return big


def _in_rows(G, System, bunch, eps, join=None):
    shapes, rows_ = {}, []
    join = join or _join
    for r in bunch.rows:
        row = join(G, System, [_brick(G, System, shapes, b, eps) for b in r.solids])
        rows_ += [_moved(G, row, 0.0, 0.0, z) for z in r.zs]
    return join(G, System, rows_)


def _one_by_one(G, System, bunch, eps):
    def join(G, System, meshes):
        for m in meshes[1:]:
            meshes[0].Append(m)
        return meshes[0]
    return _in_rows(G, System, bunch, eps, join)


def _face_by_face(G, System, bunch, eps):
    return _shape(G, System, list(bunch.faces()))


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


def parts(units, s, warn=None):
    """Units -> Parts (all of them, or LightError)."""
    return [Part(mesh(b, 1e-4 * s, warn), b.material, role=b.role, extra=b.extra) for b in bunches(units, s)]
