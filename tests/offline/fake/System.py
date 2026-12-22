import uuid
class Guid(object):
    Empty = None
    def __init__(self, s=None): self.s = str(s or uuid.uuid4())
    @staticmethod
    def NewGuid(): return Guid()
    def __str__(self): return self.s
    def __eq__(self, o): return str(self) == str(o)
    def __hash__(self): return hash(self.s)
class Array(object):
    def __class_getitem__(cls, t): return list
String, Object, Double = str, object, float
import types as _t
class _PointF(object):
    def __init__(self, x=0.0, y=0.0): self.X, self.Y = float(x), float(y)
class _Color(object):
    @staticmethod
    def FromArgb(*a): return a
Drawing = _t.SimpleNamespace(PointF=_PointF, Point=_PointF, Color=_Color)
class _Lists(object):
    def __getitem__(self, t): return type("List", (list,), {"Add": list.append})
Collections = _t.SimpleNamespace(Generic=_t.SimpleNamespace(List=_Lists()))
class Enum(object):
    @staticmethod
    def Parse(enum, name): return "{}.{}".format(getattr(enum, "name", enum), name)
