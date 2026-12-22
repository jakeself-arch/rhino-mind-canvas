"""A stand-in Rhino document for the offline tests: enough of the object table, document text and undo for
engine.build, safe.edit, styles and wallnet. Walls are analysed for real (against fake/Rhino); instead of
solids each layer "bakes" one stand-in part. FAIL holds driver ids whose build raises."""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("MINDCANVAS_HOME", os.path.join(tempfile.gettempdir(), "mindcanvas-tests-{}".format(os.getpid())))     # never the user's own folder
sys.path[:0] = [os.path.join(HERE, "fake"), os.path.join(HERE, "..", "..")]
import types

import System
import Rhino

sys.modules.setdefault("scriptcontext", types.SimpleNamespace(sticky={}))
G = Rhino.Geometry


class Doc(object):
    pass


class Attrs(object):
    def __init__(self, d=None):
        self.d, self.LayerIndex, self.groups = dict(d or {}), 0, []

    def GetGroupList(self):
        return list(self.groups) or None

    def AddToGroup(self, i):
        self.groups.append(i)

    def GetUserString(self, k):
        return self.d.get(k)

    def SetUserString(self, k, v):
        if v is None:
            self.d.pop(k, None)
        else:
            self.d[k] = v

    def DeleteUserString(self, k):
        self.d.pop(k, None)

    def RemoveFromAllGroups(self):
        del self.groups[:]

    def Duplicate(self):
        a = Attrs(self.d)
        a.LayerIndex, a.groups = self.LayerIndex, list(self.groups)
        return a


_serial = [0]


class Obj(object):
    def __init__(self, geom, attrs=None, id_=None):
        self.Id = id_ or System.Guid()
        self.Geometry, self.Attributes, self.IsDeleted = geom, attrs or Attrs(), False
        self.bump()

    def bump(self):
        _serial[0] += 1
        self.RuntimeSerialNumber = _serial[0]


class Objects(object):
    def __init__(self):
        self.d, self.selected = {}, []

    def FindId(self, i):
        o = self.d.get(str(i))
        return None if o is None or o.IsDeleted else o

    def FindByUserString(self, k, v, exact):
        return [o for o in self.d.values() if not o.IsDeleted and o.Attributes.GetUserString(k) == v]

    def add(self, geom, attrs=None):
        o = Obj(geom, attrs)
        self.d[str(o.Id)] = o
        return o

    def AddCurve(self, geom, attrs=None):
        return self.add(geom, attrs).Id

    def Replace(self, i, geom):
        o = self.FindId(i)
        n = Obj(geom, o.Attributes, o.Id)
        self.d[str(i)] = n
        return True

    def ModifyAttributes(self, o, attrs, quiet):
        o = o if isinstance(o, Obj) else self.FindId(o)
        self.d[str(o.Id)].Attributes = attrs
        return True

    def Delete(self, o, quiet):
        o = o if isinstance(o, Obj) else self.FindId(o)
        if o is None:
            return False
        o.IsDeleted = True
        return True

    def Select(self, i, on=True):
        self.selected.append(str(i))

    def UnselectAll(self):
        del self.selected[:]

    def GetSelectedObjects(self, a, b):
        return [self.d[i] for i in self.selected if not self.d[i].IsDeleted]


class Strings(object):
    def __init__(self):
        self.d = {}

    def GetValue(self, s, e):
        return self.d.get((s, e))

    def SetString(self, s, e, v):
        self.d[(s, e)] = v

    def Delete(self, s, e):
        self.d.pop((s, e), None)


class Groups(object):
    def __init__(self):
        self.rows = []

    def __iter__(self):
        return iter(self.rows)

    def FindName(self, name):
        for g in self.rows:
            if g.Name == name and not g.IsDeleted:
                return g
        return None

    def Add(self, name):
        self.rows.append(types.SimpleNamespace(Name=name, Index=len(self.rows), IsDeleted=False))
        return len(self.rows) - 1

    def Delete(self, i):
        self.rows[i].IsDeleted = True
        return True

    def GroupObjectCount(self, i):
        d = Rhino.RhinoDoc.ActiveDoc
        return len([o for o in d.Objects.d.values() if not o.IsDeleted and i in (o.Attributes.GetGroupList() or [])])


class FakeDoc(object):
    RuntimeSerialNumber = 1
    ModelAbsoluteTolerance = 0.001 / 12
    ModelUnitSystem = "ft"
    UndoActive = RedoActive = False

    def __init__(self):
        self.Objects, self.Strings = Objects(), Strings()
        self.records, self.open, self.custom = [], None, []

        self.Layers = types.SimpleNamespace(Count=0)
        self.Groups = Groups()
        self.Views = types.SimpleNamespace(ActiveView=None, Redraw=lambda: None)

    def BeginUndoRecord(self, label):
        if self.open:
            return 0
        self.open = label
        self.records.append(label)
        return len(self.records)

    def EndUndoRecord(self, n):
        assert n and self.open, "an undo record was closed twice"
        self.open = None
        return True

    def AddCustomUndoEvent(self, desc, fn, tag=None):
        self.custom.append((fn, tag))
        return True


FAIL = set()
BUILT = []


def install():
    """A document as ActiveDoc and the stand-in build steps. Returns (doc, engine, library, meta)."""
    doc = FakeDoc()
    Rhino.RhinoDoc = types.SimpleNamespace(ActiveDoc=doc, FromRuntimeSerialNumber=lambda n: doc)
    lines = []
    Rhino.RhinoApp = types.SimpleNamespace(WriteLine=lines.append, lines=lines)
    from mindcanvas import docutil, engine, kinds, library, meta
    from mindcanvas.kinds import wall
    for m in (docutil,):
        m.ensure_layer = lambda d, *a: 0
        m.ensure_driver_layer = lambda d: 0

    def build(ctx):
        did = str(ctx.driver_id) if hasattr(ctx, "driver_id") else None
        if FAIL and any(f in FAIL for f in (did, ctx.assembly_name)):
            raise ValueError("The test made this wall fail")
        return [types.SimpleNamespace(layer_name=b.name, role="solid", material=b.spec.get("material"), geometry=None,
                                      block=None, extra={}) for b in ctx.bands]

    def bake(d, ctx, part, driver_id, g):
        a = Attrs({meta.KIND: "part", meta.DRIVER: str(driver_id), meta.LAYER: part.layer_name})
        return d.Objects.add(None, a).Id
    real = wall.make_context

    def make_context(d, lib, obj, asm, prm):
        ctx = real(d, lib, obj, asm, prm)
        ctx.driver_id = obj.Id
        BUILT.append(str(obj.Id))
        return ctx
    wall.build, wall.make_context, engine._bake = build, make_context, bake
    engine._place_opening_lines = lambda d, c: None
    engine._follow_masses = lambda d, c: None
    engine._follow_wall_mass = lambda d, c, i: None
    return doc, engine, library, meta


def curve(*xy):
    return G.PolylineCurve([G.Point3d(x, y, 0) for x, y in xy])


def wall(doc, engine, asm, *xy, **prm):
    o = doc.Objects.add(curve(*xy))
    prm.setdefault("height", 108)
    engine.create(doc, o, asm, prm)
    return doc.Objects.FindId(o.Id)


def parts(doc, meta, d):
    return [p.Attributes.GetUserString(meta.LAYER) for p in meta.parts_of(doc, d.Id)]
