"""Pieces of an assembly as block instances: looked up before they are built, and many small ones in one object.

    kit = Kit(ctx, "MC Roof", "the roof")
    kit.add(name, make, at, material, role, extra, layer)               a piece of its own
    kit.add(..., group=face)                                            shares one object with the others of its group
    parts = kit.parts()

`name` must say everything that shapes the piece (its block goes by it), so a piece the model already has costs a
lookup: make() -> Brep(s) only runs for a new one. A piece that can't be built is left out and the assembly says which.
A grouped object carries what its pieces have in common, mc.x.count, the lengths and areas added up, and mc.x.members = [[member, inches, how many]]
for the cut list (schedule.py)."""

import hashlib

import Rhino

from .components.base import Part

G = Rhino.Geometry


def tag(*vals):
    """Short hash of numbers and strings, numbers to 1/10000."""
    def norm(v):
        if isinstance(v, float):
            return round(v, 4) + 0.0                    # no -0.0
        return [norm(x) for x in v] if isinstance(v, (list, tuple)) else v
    return hashlib.md5(repr(norm(list(vals))).encode("utf-8")).hexdigest()[:10]


def _list(made):
    return [b for b in (made if isinstance(made, (list, tuple)) else [made]) if b is not None]


class Kit(object):
    def __init__(self, ctx, prefix, what):
        self.ctx, self.prefix, self.what = ctx, prefix, what
        self._ready = []            # Parts, and the groups at the place of their first piece
        self._groups = {}
        self._blocks = {}
        self._solids = {}
        self._failed = {}

    # -- one block --------------------------------------------------------------------------------------------------
    def find(self, name):
        """Index of a block the model has, else None."""
        idef = self.ctx.doc.InstanceDefinitions.Find(name)
        return None if idef is None or idef.IsDeleted else idef.Index

    def make(self, name, make, role):
        """The solids of a piece ([]: it can't be built, and the assembly says so)."""
        if name in self._failed:
            return []
        try:
            out = _list(make())
            why = ""
        except Exception as ex:
            out, why = [], " ({})".format(ex)
        if not out:
            self._failed[name] = True
            self.failed(role, why)
        return out

    def failed(self, role, why=""):
        self.ctx.warn("A piece of {} could not be built and was left out: {}{}.".format(self.what, role.replace("_", " "), why))

    def block(self, name, make, material, role):
        """Index of the block `name`, built only when the model doesn't have it. None: it can't be built."""
        if name not in self._blocks:
            idx = self.find(name)
            if idx is None:
                geoms = self.make(name, make, role)
                idx = self.ctx.block(name, geoms, material) if geoms else None
            self._blocks[name] = idx
        return self._blocks[name]

    # -- pieces -------------------------------------------------------------------------------------------------------
    def add(self, name, make, base, at, material, role, extra=None, layer=None, group=None):
        """base: the frame the piece is laid out in (Transform); at: (x, y, z) in it. Pieces of a group share the
        base, the role, the material and the layer."""
        extra = dict(extra or {})
        if group is None:
            idx = self.block(name, make, material, role)
            if idx is not None:
                self.put(Part(material=material, role=role, block=idx, xform=base * G.Transform.Translation(*at),
                              extra=extra, layer_name=layer))
            return
        key = (group, role, material, layer)
        if key not in self._groups:
            self._groups[key] = (base, [])
            self._ready.append(key)
        self._groups[key][1].append((name, make, at, extra))

    def put(self, part):
        self._ready.append(part)

    def parts(self):
        out = []
        for r in self._ready:
            p = self._group(r) if isinstance(r, tuple) else r
            if p is not None:
                out.append(p)
        return out

    def _group(self, key):
        _, role, material, layer = key
        base, items = self._groups[key]
        s = self.ctx.s
        if len(items) > 1:
            x0, y0, z0 = [min(i[2][k] for i in items) for k in range(3)]
        else:
            x0, y0, z0 = items[0][2]
        rel = [(n, m, (at[0] - x0, at[1] - y0, at[2] - z0), e) for n, m, at, e in items]
        place = base * G.Transform.Translation(x0, y0, z0)
        if len(rel) == 1:
            idx = self.block(rel[0][0], rel[0][1], material, role)
            return None if idx is None else Part(material=material, role=role, block=idx, xform=place, extra=rel[0][3], layer_name=layer)
        name = "{} {} x{} #{}".format(self.prefix, role.replace("_", " "), len(rel), tag([(n, [v / s for v in at]) for n, _, at, _ in rel]))
        idx = self._blocks.get(name)
        if idx is None:
            idx = self.find(name)
        if idx is None:
            whole, good = True, []
            for n, make, at, e in rel:
                if n not in self._solids:                       # another group may have it already
                    self._solids[n] = self.make(n, make, role)
                whole = whole and bool(self._solids[n])
                for b in self._solids[n]:
                    b = b.DuplicateBrep()
                    b.Translate(G.Vector3d(*at))
                    good.append(b)
            if not good:
                return None
            # a group that lost a piece gets another name, so the full one is tried again next time
            idx = self.ctx.block(name if whole else name + " part", good, material)
        self._blocks[name] = idx
        return Part(material=material, role=role, block=idx, xform=place, extra=_sum([e for _, _, _, e in rel]), layer_name=layer)


def _sum(extras):
    out = dict((k, v) for k, v in extras[0].items() if all(e.get(k) == v for e in extras))      # what they have in common
    out["count"] = len(extras)
    for k in ("length", "area"):
        if any(k in e for e in extras):
            out[k] = round(sum(e.get(k, 0) for e in extras), 4)
    out.pop("member", None)
    named = [e for e in extras if e.get("member")]
    if named:
        rows = {}
        for e in named:
            k = (e["member"], e.get("length", 0))
            rows[k] = rows.get(k, 0) + 1
        out["members"] = [[m, L, n] for (m, L), n in sorted(rows.items())]
        if len(set(m for m, _ in rows)) == 1:
            out["member"] = named[0]["member"]
    return out
