"""Count and measure the single bricks and joints inside the light brick meshes of a wall (components/brickmesh.py)."""

import json
from collections import Counter

import Rhino

from mindcanvas import meta, units

G = Rhino.Geometry


def roles(doc, driver_id, layer=None):
    """Counter of a wall's parts by role; a brick mesh counts as the bricks and joints it holds."""
    out = Counter()
    for o in meta.parts_of(doc, driver_id):
        if layer is not None and meta.get(o, meta.LAYER) != layer:
            continue
        held = meta.get(o, meta.EXTRA_PREFIX + "units")
        if held:
            for role, (n, _, _) in json.loads(held).items():
                out[role] += n
        else:
            out[meta.get(o, meta.ROLE)] += 1
    return out


class Piece(object):
    """One brick, joint or weep: its role (what it is exactly is known to the mesh only), box and volume."""

    def __init__(self, role, layer, box, volume):
        self.role, self.layer, self.box, self.volume = role, layer, box, volume


def pieces(doc, driver_id, *kinds):
    """The Pieces of a wall. kinds: "brick", "weep", "mortar_head" (joints that show their front only: the box is
    the whole joint), "mortar" (bed joints and the other head joints)."""
    s = units.inch_scale(doc)
    out = []
    for o in meta.parts_of(doc, driver_id):
        role = meta.get(o, meta.ROLE)
        if not meta.get(o, meta.EXTRA_PREFIX + "units"):
            continue
        depth = meta.get(o, meta.EXTRA_PREFIX + "depth")
        kind = "mortar_head" if depth else role.split("_")[0]
        if kind not in kinds:
            continue
        layer = meta.get(o, meta.LAYER)
        for faces in (_fronts(o.Geometry, float(depth) * s) if depth else _solids(o.Geometry)):
            box = G.BoundingBox([G.Point3d(*p) for f in faces for p in f])
            out.append(Piece(role, layer, box, _volume(faces)))
    return out


def _faces(m):
    pts = [(p.X, p.Y, p.Z) for p in m.Vertices.ToPoint3dArray()]
    for f in m.Faces:
        yield [pts[i] for i in ((f.A, f.B, f.C, f.D) if f.IsQuad else (f.A, f.B, f.C))]


def _solids(m):
    """The mesh lists the faces of one solid after the other: a solid is complete when all its edges are paired."""
    now, edges = [], Counter()
    for f in _faces(m):
        now.append(f)
        for a, b in zip(f, f[1:] + f[:1]):
            if edges[(b, a)]:
                edges[(b, a)] -= 1
                if not edges[(b, a)]:
                    del edges[(b, a)]
            else:
                del edges[(b, a)]
                edges[(a, b)] += 1
        if not edges:
            yield now
            now = []
    assert not now, "a solid of the mesh is open"


def _fronts(m, depth):
    from mindcanvas.components import brickmesh
    for f in _faces(m):
        u, v = [f[1][i] - f[0][i] for i in (0, 1, 2)], [f[2][i] - f[0][i] for i in (0, 1, 2)]
        n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        k = depth / sum(x * x for x in n) ** 0.5
        yield brickmesh.prism(f, tuple(-x * k for x in n))


def _volume(faces):
    from mindcanvas.components import brickmesh
    return abs(brickmesh.Unit(faces, None, None).volume())
