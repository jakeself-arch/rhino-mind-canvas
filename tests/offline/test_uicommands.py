"""The UI's command table, search and menus. Plain Python 3: python tests/offline/test_uicommands.py"""
import json
import os
import re
import sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, ROOT)
from mindcanvas import theme, uicommands as u

scripts = set(f[:-3] for f in os.listdir(os.path.join(ROOT, "commands")) if f.startswith("MC") and f.endswith(".py"))
aliases = dict((k, v) for k, v in json.load(open(os.path.join(ROOT, "tools", "aliases.json"))).items() if not k.startswith("_"))
missing = [c.command for c in u.COMMANDS if c.command.startswith("MC") and c.command not in scripts]
missing += [i.command for k in u.ANY + (None,) for i in u.menu_for(k, {"door": True}) if i.command and i.command not in scripts]
assert not missing, "no script for " + ", ".join(sorted(set(missing)))
for c in u.COMMANDS + u.TOOLBAR:
    if c.key:
        assert aliases.get(c.key) in (c.command, "! _Dim" if c.command == "_Dim" else None), (c.key, c.command, aliases.get(c.key))
    assert c.name and c.about.endswith(".") and u"\u2014" not in c.about
keys = [c.key for c in u.COMMANDS if c.key]
assert len(keys) == len(set(keys)), "a key is used twice"
for c in u.TOOLBAR:
    theme.icon(c.icon)

first = lambda q, **k: u.search(q, scripts, **k)[0].command
assert first("w") == "MCDrawWall" and first("wall") == "MCDrawWall" and first("op") == "MCOpening"
assert first("door") == "MCOpening" and first("mullion").startswith("MC") and first("flip") == "MCFlip"
assert first("curtain wall") == "MCDrawCurtain" and first("sty") == "MCStyles" and first("eyedropper") == "MCPickStyle"
assert first("slow") == "MCTiming" and first("sp") == "MCSplit"
assert u.search("qqzz", scripts) == []
assert u.search("", scripts, ["MCStair"])[0].command == "MCStair"
allc = set(c.command for c in u.search("", scripts))
assert scripts - allc == set(u.HIDDEN) & scripts, scripts - allc
assert u.label("MCAssemblyEditor") == "Assembly editor"

m = [i.text for i in u.menu_for("wall", {"faces": False, "dims": False, "count": 3})]
assert "Measure to faces" in m and "Show temporary dimensions" in m and "Flip walls" in m and "Split at a point" not in m
assert m[-1] == "Delete" and all(u.menu_for(k)[-1].danger for k in u.ANY)
n = len(u.TOOLBAR)
u.register_tool(u.Command("Cabinet", "CB", "MCCabinet", "Lay out cabinets.", icon="cabinet", tool=True, kinds=("cabinet",)))
u.register_tool(u.Command("Cabinet", "CB", "MCCabinet", "Lay out cabinets along a wall.", icon="cabinet", tool=True, kinds=("cabinet",)))
assert len(u.TOOLBAR) == n + 1 and [c.command for c in u.TOOLBAR].index("MCCabinet") < [c.command for c in u.TOOLBAR].index("MCWallMass")
assert "Cabinet" in [i.text for i in u.menu_for("cabinet")] and first("cb") == "MCCabinet"
with open(os.path.join(ROOT, "docs", "COMMANDS.md"), encoding="utf-8") as f:
    told = f.read()
missing = [n for n in sorted(scripts) if not re.search(n + r"\b", told)]
assert not missing, "docs/COMMANDS.md says nothing about {}".format(missing)
print("test_uicommands: OK")
