"""Design tokens (mindcanvas/theme.py). Plain Python 3: python tests/offline/test_theme.py"""
import json
import os
import re
import sys
import tempfile
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, ROOT)
from mindcanvas import theme

# every token the code asks for by name exists, built in and in design/tokens.json when there is one
names = set()
for folder, _, files in os.walk(os.path.join(ROOT, "mindcanvas")):
    for f in files:
        if f.endswith(".py") and f != "theme.py":
            s = open(os.path.join(folder, f), encoding="utf-8").read()
            names |= set((m[0], m[1]) for m in re.findall(r'theme\.(rgba|rgb|num|pen|font|icon|get)\("([a-z0-9_.]+)"\)', s))
for path in (theme.FILE, theme.FALLBACK):
    theme.reload(path)
    for fn, n in sorted(names):
        getattr(theme, fn)(n)
    for n in theme.get("icon.path"):
        assert all(0 <= v <= 24 for st in theme.icon(n) for p in st for v in p), n
    assert not theme.warnings, theme.warnings

theme.reload(theme.FALLBACK)
assert theme.rgb("color.state.selected") == (236, 0, 140) and theme.rgba("color.surface.scrim")[3] == 71
assert theme.rgba("control.field.read_only.line") is None
assert theme.pen("line.divider") == (1.0, (1.0, 2.0)) and theme.pen("line.focus") == (2.0, ())
assert theme.font("title").strong and theme.font("body").px == 13 and theme.view_font(True) == "Segoe UI Semibold"
assert theme.canvas((157, 163, 170))["structure"] == (20, 20, 20) and theme.canvas((30, 30, 30))["structure"] == (255, 255, 255)
assert theme.strokes("M3 9H21M3 9V15") == [[(3, 9), (21, 9)], [(3, 9), (3, 15)]]
assert theme.strokes("M6 3L18 11.5L9 18Z")[0][-1] == (6, 3)

# a damaged or partial file: the built-in values step in, with a warning
p = os.path.join(tempfile.mkdtemp(), "t.json")
d = json.load(open(theme.FALLBACK, encoding="utf-8"))
d["ink"]["magenta"], d["size"]["tool"] = "#010203", 50
del d["radius"]
d["ink"]["yellow"] = "sunny"
d["ink"]["cyan"] = "{ink.cyan}"
json.dump(d, open(p, "w"))
theme.reload(p)
assert theme.rgb("color.state.selected") == (1, 2, 3) and theme.num("size.tool") == 50
assert theme.num("radius.card") == 10 and theme.rgb("color.state.locked") == (255, 242, 0) and theme.layer("Sheathing") == (0, 174, 239)
assert len(theme.warnings) == 3
open(p, "w").write("{broken")
theme.reload(p)
assert theme.rgb("color.state.selected") == (236, 0, 140) and theme.warnings
theme.reload()
print("test_theme: OK ({} tokens in use)".format(len(names)))
