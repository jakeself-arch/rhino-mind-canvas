"""The last used and kept commands (mindcanvas/shortlist.py) between sessions. Plain Python 3: python tests/offline/test_shortlist.py"""
import json
import os
import sys
import tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
os.environ["MINDCANVAS_HOME"] = HOME = os.path.join(tempfile.mkdtemp(), "home")
from mindcanvas import shortlist as s

FILE = os.path.join(HOME, "shortlist.json")
again = lambda: s._now.update(home=None)            # Rhino closed and opened
assert s.recent() == [] and s.kept() == []
for n in ("MCStair", "MCDrawWall", "MCCommands", "MCStair", "MCStair"):
    s.used(n)
assert s.recent() == ["MCStair", "MCDrawWall"]
assert not os.path.exists(FILE), "nothing is written while a command starts"
s.save()
again()
assert s.recent() == ["MCStair", "MCDrawWall"]
s.toggle("MCSiding"), s.toggle("MCTrim"), s.toggle("MCSiding")
again()
assert s.kept() == ["MCTrim"] and s.recent() == ["MCStair", "MCDrawWall"]
for i in range(20):
    s.used("MC{}".format(i))
assert len(s.recent()) == s.MOST and s.recent()[0] == "MC19"
s.put_back(["MCStair"])
s.save()
assert json.load(open(FILE)) == {"recent": ["MCStair"], "kept": ["MCTrim"]}
for broken in ("", "[1, 2]", '{"recent": 5, "kept": null}', "{"):
    with open(FILE, "w") as f:
        f.write(broken)
    again()
    assert s.recent() == [] and s.kept() == [], broken
# a folder that can't be written: it counts until Rhino closes
os.environ["MINDCANVAS_HOME"] = os.path.join(FILE, "no")
s.toggle("MCTrim")
assert s.kept() == ["MCTrim"]
print("test_shortlist: OK")
