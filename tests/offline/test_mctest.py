"""MCTest (mindcanvas/cmd/test.py): refuses a model with anything in it, runs each listed script, goes on after one that
breaks, and saves the report. Plain Python 3: python tests/offline/test_mctest.py"""
import contextlib
import os
import shutil
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(HERE, "fake"), ROOT]
import Rhino
said = []
Rhino.RhinoApp = types.SimpleNamespace(WriteLine=said.append, Version="8.35")
Rhino.Commands = types.SimpleNamespace(Result=types.SimpleNamespace(Success="ok", Cancel="cancel"))
clip = types.SimpleNamespace(Text="")
sys.modules["Eto"] = types.ModuleType("Eto")
sys.modules["Eto.Forms"] = sys.modules["Eto"].Forms = types.ModuleType("Eto.Forms")
sys.modules["Eto.Forms"].Clipboard = types.SimpleNamespace(Instance=clip)
sys.modules["scriptcontext"] = types.ModuleType("scriptcontext")
sys.modules["scriptcontext"].sticky = {}
import mindcanvas
live = sys.modules["mindcanvas.live"] = mindcanvas.live = types.ModuleType("mindcanvas.live")
live.quiet = contextlib.nullcontext
from mindcanvas import library
from mindcanvas.cmd import test, ui

names = test.scripts()
assert names[0] == "tests/test_ui.py" and all(os.path.isfile(os.path.join(ROOT, *n.split("/"))) for n in names), names
for n in names:
    s = open(os.path.join(ROOT, *n.split("/")), encoding="utf-8").read()
    assert "\ndef run(doc" in s and "\ndef say(" in s, n + " needs run(doc) and say()"

library.ROOT = TMP = tempfile.mkdtemp()
os.makedirs(os.path.join(TMP, "tests"))
for n, s in (("in_rhino.txt", "# list\ntests/a.py\ntests/b.py\n\ntests/a.py\ntests/c.py\n"),
             ("a.py", "def say(m): pass\ndef run(doc, captures=True):\n    assert not captures and not doc.Objects.Count\n    say('fine')\n    doc.Objects.add()\n    doc.Objects.hidden = 2\n"),
             ("b.py", "def say(m): pass\ndef run(doc):\n    assert not doc.Objects.Count\n    say('one')\n    raise ValueError('no such wall')\n"),
             ("c.py", "import os\ndef say(m): pass\ndef run(doc):\n    t = open(os.path.join(os.path.dirname(os.path.dirname(__file__)), 'test-report.txt')).read()\n"
                      "    return not doc.Objects.Count and 'no such wall' in t and t.endswith('Stopped in tests/c.py.\\n')\n")):
    open(os.path.join(TMP, "tests", n), "w").write(s)


class Objects(list):
    hidden = 0
    Count = property(lambda self: len(self) + self.hidden)
    def GetObjectList(self, s): return list(self) + ["hidden"] * self.hidden
    def add(self): self.append(1)
    def Delete(self, o, quiet, ignore_modes=False):
        if o == "hidden":
            assert ignore_modes
            self.hidden -= 1
        else:
            self.remove(o)


class Table(list):
    Count = property(len)
    def Delete(self, i): self.remove(i) if isinstance(i, str) else self.pop(i)
    def GetKey(self, i): return self[i]


closed = []
notes = Table(["mindcanvas\\levels", "MindCanvas\\current.wall", "client", "mindcanvas.sheets\\settings"])
doc = types.SimpleNamespace(Path="", Objects=Objects([1]), Strings=notes, NamedViews=Table(["Plan", "Section"]), NamedConstructionPlanes=Table(["L1"]),
                            Views=types.SimpleNamespace(GetPageViews=lambda: [types.SimpleNamespace(Close=lambda: closed.append(1))]))
ui.doc = lambda: doc
Rhino.DocObjects = types.SimpleNamespace(ObjectEnumeratorSettings=types.SimpleNamespace)
assert test.run() == "cancel" and doc.Objects == [1] and "Nothing was touched" in said[-1]
doc.Objects.pop()
doc.Path = "house.3dm"
assert test.run() == "cancel"
doc.Path = ""
assert test.run() == "ok"
assert closed and notes == ["client"] and not doc.NamedViews and not doc.NamedConstructionPlanes     # each script starts clean
out = open(os.path.join(TMP, "test-report.txt")).read()
assert out == clip.Text and "8.35" in out.split("\n")[0]
assert "OK    tests/a.py" in out and "  fine" in out and "LOOK  tests/b.py" in out and "no such wall" in out and "OK    tests/c.py" in out
assert out.rstrip().endswith("Needs a look: tests/b.py.") and out.count("tests/a.py (") == 1, out
shutil.rmtree(TMP, ignore_errors=True)
print("test_mctest: OK")
