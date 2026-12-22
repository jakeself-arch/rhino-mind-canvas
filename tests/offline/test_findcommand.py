"""Finding a command by plain words (mindcanvas/findcommand.py): what an architect would type, typos, and what the list shows
before anything is typed. Plain Python 3: python tests/offline/test_findcommand.py"""
import ast
import os
import re
import sys
import time
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, ROOT)
from mindcanvas import findcommand as f, uicommands as u


# the commands that other modules add, read from their files as those need Rhino
def added(name):
    with open(os.path.join(ROOT, "mindcanvas", *name.split("/")), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and (getattr(n.func, "id", "") == "C" or getattr(n.func, "attr", "") == "Command"):
            if all(isinstance(a, ast.Constant) for a in n.args):
                kw = dict((k.arg, k.value.value) for k in n.keywords if isinstance(k.value, ast.Constant))
                yield u.Command(*[a.value for a in n.args], kinds=("cabinet",) if any(k.arg == "kinds" for k in n.keywords) else None, **kw)
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "COMMANDS":
            for row in ast.literal_eval(n.value):
                yield u.Command(*row[:4], words=row[4])


for path in ("cabinets/edit.py", "sheets/panel.py", "finishes/panel.py"):
    new = list(added(path))
    assert len(new) >= 2, path
    for c in new:
        (u.register_tool if c.icon else u.register)(c)

scripts = sorted(x[:-3] for x in os.listdir(os.path.join(ROOT, "commands")) if x.startswith("MC") and x.endswith(".py"))
groups = u.grouped(scripts)
every = [c.command for _, cs in groups for c in cs]
assert len(every) == len(set(every)) and set(every) == set(scripts) - set(u.HIDDEN) | {"_Dim"}
assert "More" not in [t for t, _ in groups], "a command has no group: " + str(groups[-1])
missing = [n for n in every if n not in f.WORDS]
assert not missing, "findcommand.WORDS says nothing about {}".format(missing)
assert not [n for n in f.WORDS if n not in every], "words for a command that is gone"
says = {}
for n, s in f.WORDS.items():
    assert ";" in s and re.match(r"^[a-z0-9 ;-]+$", s), n
    for p in s.split(";")[1:]:
        k = frozenset(f.stem(t) for t in f.tokens(p) if t not in f.SKIP)
        assert k, (n, p)
        assert says.setdefault(k, n) == n, "{!r} is said for both {} and {}".format(p.strip(), says[k], n)


def names(q, **k):
    return [c.command for c in u.search(q, scripts, **k)]


# every phrase finds its command first, and every command can be found by its name and by its key
bad = []
for n, s in f.WORDS.items():
    for p in s.split(";")[1:]:
        got = names(p)[:1]
        if got != [n]:
            bad.append((p.strip(), n, got))
for _, cs in groups:
    for c in cs:
        for q in (c.name, c.name.lower(), c.key or c.name, c.command):
            if names(q)[:1] != [c.command]:
                bad.append((q, c.command, names(q)[:1]))
assert not bad, "\n".join(map(str, bad))

# what an architect would type: the first result
FIRST = """
brick: MCLightBrick | brick wall: MCDrawWall | split wall: MCSplit | split a wall by height: MCZones | wall split by height: MCZones
elevation: MCView | cut a section: MCSectionCut | cutting sections: MCSectionCut | how do I cut a section: MCSectionCut
doors: MCOpening | add a window: MCOpening | put in a door: MCOpening | place windows: MCOpening | change the window size: MCEditOpening
window width: MCEditOpening | make the wall taller: MCEdit | change wall height: MCEdit | raise a wall: MCEdit | stairs: MCStair
add stairs: MCStair | roof pitch: MCEditRoof | steeper roof: MCEditRoof | overhangs: MCEditRoof | joist spacing: MCEditFloor
turn the joists: MCEditFloor | concrete slab: MCDrawFloor | glass wall: MCDrawCurtain | storefront: MCDrawCurtain | mullions: MCCurtainGrid
kitchen: MCCabinet | kitchen cabinets: MCCabinet | bookshelf: MCCabinet | move the sink: MCCabinetPiece | fridge: MCCabinetPiece
baseboards: MCTrim | crown molding: MCTrim | window trim: MCTrim | board and batten: MCSiding | cedar shingles: MCSiding
wall types: MCStyles | insulation: MCStyles | new wall type: MCStyles | change the wall type: MCSetAssembly | stone base: MCZones | add a base: MCZones | round wall: MCDrawWall | circle: MCDrawWall
stone at the bottom of a wall: MCZones | plinth: MCZones | floor plan: MCView | north elevation: MCView | see the first floor: MCView
print: MCPrintCheck | title block: MCSheets | sheets: MCSheets | door schedule: MCAddDrawing | interior elevations: MCAddDrawing
line weights: MCDisplaySetup | measure: _Dim | dimension: _Dim | dimension the kitchen: MCCabinetDim | hide the dimensions: MCTempDims
centerline: MCMeasureTo | corner: MCJoin | clean up a corner: MCJoin | flip the door: MCFlip | door opens the wrong way: MCFlip
trees: MCEntourage | people: MCEntourage | remove a wall: MCDelete | erase: MCDelete | new house: MCHouse | ceiling height: MCHouse
add a level: MCHouse | square footage: MCSchedule | how much brick: MCLightBrick | excel: MCSchedule | update: MCGetUpdates | slow: MCTiming
stud spacing: MCFraming | 2x6 studs: MCFraming | curved wall: MCDrawWall | arc wall: MCDrawWall | draw walls with curves: MCDrawWall | curve to wall: MCWall | lines into walls: MCWall | eyedropper: MCPickStyle
copy settings: MCMatch | change scale: MCEditDrawing | hatch: MCDisplaySetup | toolbar is gone: MCUI | help: MCCommands
w: MCDrawWall | wall: MCDrawWall | op: MCOpening | sp: MCSplit | wz: MCZones | roof: MCDrawRoof | floor: MCDrawFloor
""".replace("\n", " | ")
bad = []
for pair in FIRST.split("|"):
    if pair.strip():
        q, want = [x.strip() for x in pair.split(":")]
        if names(q)[:1] != [want]:
            bad.append((q, want, names(q)[:4]))
assert not bad, "\n".join(map(str, bad))

# the first three hold it too
for q, want in (("brick", "MCStyles"), ("elevation", "MCAddDrawing"), ("section", "MCAddDrawing"), ("split", "MCZones"), ("height", "MCEdit"),
                ("stone", "MCStyles"), ("window", "MCEditOpening"), ("door", "MCEditOpening"), ("schedule", "MCAddDrawing")):
    assert want in names(q)[:5], (q, want, names(q)[:6])

# letters wrong, missing, swapped or not typed yet
for q, want in (("sectoin", "MCSectionCut"), ("elevaton", "MCView"), ("windwo", "MCOpening"), ("dor", "MCOpening"), ("kichen", "MCCabinet"),
                ("stiar", "MCStair"), ("baseboad", "MCTrim"), ("shiplpa", "MCSiding"), ("splt wall", "MCSplit"), ("cut a secton", "MCSectionCut"),
                ("dimenson", "_Dim"), ("curtian wall", "MCDrawCurtain"), ("muntions", "MCCurtainGrid"), ("elev", "MCView"), ("kitc", "MCCabinet"),
                ("wal", "MCDrawWall"), ("joi", "MCJoin"), ("shedule", "MCSchedule"), ("cabnet", "MCCabinet"), ("crwon", "MCTrim")):
    assert names(q)[0] == want, (q, want, names(q)[:4])
assert names("zzqx") == [] and names("railing qqq") == [] and names("???") == []
assert f.off_by("sectoin", "section", 2) == 1 and f.off_by("abc", "xyz", 1) == 2

# every keystroke on the way keeps finding it from the third letter on
for q, want in (("section", "MCSectionCut"), ("kitchen", "MCCabinet"), ("window", "MCOpening"), ("stair", "MCStair"), ("siding", "MCSiding")):
    for i in range(3, len(q) + 1):
        assert want in names(q[:i])[:3], (q[:i], names(q[:i])[:4])

# what is selected and what was used last tip the balance only between equals
assert names("change", kind="roof")[0] == "MCEditRoof" and names("wall", kind="roof")[0] == "MCDrawWall"
assert "MCEditStair" in names("settings", kind="stair")[:2] and names("settings", kind="stair") != names("settings")

# -- the list -----------------------------------------------------------------------------------------------------------
F = f.Finder(groups)
heads = lambda: [v for w, v in F.rows if w == "head"]
F.show()
assert heads() == ["All commands"] and [v[:2] for w, v in F.rows if w == "fold"] == [(t, len(cs)) for t, cs in groups]
assert len(F.rows) < 10 and [c.command for c in F.found] == every and F.at == -1
F.show(recent=["MCStair", "MCDrawWall"], kept=["MCSiding", "MCDrawWall", "MCGone"], kind="wall", title="For this wall")
assert heads() == ["For this wall", "Kept on top", "Last used", "All commands"]
cs = [v.command for w, v in F.rows if w == "command"]
assert len(cs) == len(set(cs)) and cs[-3:] == ["MCSiding", "MCDrawWall", "MCStair"] and len(cs) == f.TOP + 3
assert [c.command for c in F.found][:len(cs)] == cs and sorted(c.command for c in F.found) == sorted(every)
assert {"MCEdit", "MCSplit", "MCZones"} <= set(cs[:f.TOP]) and "MCDelete" not in cs[:f.TOP]
F.step(1)
assert F.at == 2 and F.rows[2][0] == "command"
F.step(-5)
assert F.at == 2                                            # the head above can't be marked
F.step(200)
assert F.rows[F.at][0] == "fold"
F.fold("Draw")
F.show()
assert sum(w == "command" for w, _ in F.rows) == len(groups[0][1])
F.fold("Change")
F.show()
assert [v[0] for w, v in F.rows if w == "fold" and v[2]] == ["Change"]
F.show("cut a section", recent=["MCStair"])
assert F.at == 0 and [v.command for _, v in F.rows] == names("cut a section") == [c.command for c in F.found]
F.show("wall")
F.step(2)
F.show("wall")
assert F.at == 2                                            # a refresh keeps the mark
F.show("cut a sectio")
assert F.at == 0
F.show("zzqx")
assert F.rows[0][0] == "note" and F.found == [] and F.at == -1 and F.step(1) == -1

t = time.time()
for q in ("wall", "sectoin", "how do i change the height of a wall") * 10:
    names(q)
ms = (time.time() - t) / 30 * 1000
assert ms < 30, "a letter typed takes {:.0f} ms".format(ms)
print("test_findcommand: OK, {:.1f} ms for a search".format(ms))
