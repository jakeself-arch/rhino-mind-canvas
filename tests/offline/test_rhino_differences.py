"""What the real Rhino does differently from the stand-ins here, found on the laptop. Run: python tests/offline/test_rhino_differences.py"""
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(HERE, "fake"), HERE, ROOT]

from mindcanvas import enums                    # noqa: E402
from mindcanvas.cabinets import build           # noqa: E402

files = [f for d in ("mindcanvas", "commands", "tools") for f in glob.glob(os.path.join(ROOT, d, "**", "*.py"), recursive=True)]
text = dict((os.path.relpath(f, ROOT), open(f, encoding="utf-8").read()) for f in files)

# an enum member called None can't be read by name in Rhino's Python: enums.none() does it
hits = [n for n, s in text.items() if re.search(r'getattr\([\w.]+, "None"\)', s) and "enums.none" not in s]
assert not hits, hits


class Has(object):
    pass


setattr(Has, "None", 7)
assert enums.none(Has) == 7

# the same pull in two runs: float noise at half a thousandth gives one block
a = [("box", 21.8625, 22.2625, -14.0, -13.6, 56.5, 62.5)]
b = [("box", 21.862500000000008, 22.262499999999996, -14.0, -13.6, 56.5, 62.5)]
assert build.key(a) == build.key(b)
assert build.key(a) != build.key([("box", 21.8645, 22.2625, -14.0, -13.6, 56.5, 62.5)])

# doc.Objects.Count counts deleted objects: tests that ask for an empty model use docutil.object_count
for f in glob.glob(os.path.join(ROOT, "tests", "test_*.py")):
    assert "doc.Objects.Count" not in open(f, encoding="utf-8").read(), f

# with redraw off Rhino takes a detail's scale as given: it goes in the units of the model
s = text[os.path.join("mindcanvas", "sheets", "layouts.py")]
assert "SetScale(d.scale * units.inch_scale(doc), doc.ModelUnitSystem" in s

# with a layout in front Rhino puts everything new on that sheet: what is added goes through docutil.in_model
for n, t in text.items():
    if n.endswith(("store.py", "preview.py", "docutil.py")) or not n.startswith("mindcanvas"):
        continue
    for m in re.finditer(r"doc\.Objects\.Add\w*\(", t):
        assert t[:m.start()].endswith("docutil.in_model(doc, "), (n, t[m.start():m.end() + 30])

# one solid cut in several places (a wall between its windows) is several regions, not one with holes
import sheet_doc                                  # noqa: E402,F401  (its Rhino)
from mindcanvas.drawing import cut             # noqa: E402
sq = lambda x, w: [(x, 0.0), (x + w, 0.0), (x + w, 1.0), (x, 1.0), (x, 0.0)]
assert len(cut.islands([sq(0, 5), sq(8, 3), sq(20, 2)])) == 3

# a window clears the insulation in its own side of a closed wall, not in the side across the room
import types                                      # noqa: E402
from mindcanvas.components import framing      # noqa: E402


class P(object):
    def __init__(self, x, y):
        self.X, self.Y, self.Z = x, y, 0.0

    def DistanceTo(self, q):
        return ((self.X - q.X) ** 2 + (self.Y - q.Y) ** 2) ** 0.5


south = types.SimpleNamespace(ClosestPoint=lambda p: (True, p.X), PointAt=lambda t: P(t, 0.0))
lay = types.SimpleNamespace(segs=[south], D=5.5)
assert framing.Layout._in_wall_of(lay, types.SimpleNamespace(seg=0), P(100.0, 0.5))
assert not framing.Layout._in_wall_of(lay, types.SimpleNamespace(seg=0), P(100.0, 288.0))

# Rhino undoes the document text before it calls a custom undo event: the state brings its own copy
s = text[os.path.join("mindcanvas", "house", "apply.py")]
assert 'before["after"]' in s and 'old.get("after")' in s
print("test_rhino_differences OK")
