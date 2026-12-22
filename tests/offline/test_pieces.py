"""Pieces of floors and roofs (mindcanvas/pieces.py): a rebuild makes nothing the model already has, a moved assembly
uses the same blocks, small pieces share an object without changing the schedules, and a piece that can't be built is
named while the rest stands. Plain Python 3: python tests/offline/test_pieces.py"""
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import assembly_cases as ac
import partsdoc as pd

doc, lib = pd.install()
from mindcanvas import engine, hgeo, meta, pieces, schedule


def driver(kind, name, line, **prm):
    return pd.driver(doc, kind, name, line, closed=True, **prm)


def solids(fn):
    pd.STATS.clear()
    out = fn()
    return pd.STATS.get("solid", 0), out


# -- a rebuild looks its blocks up
roof = driver("roof", ac.SHINGLE, ac.BOX, base_offset=108)
first, r = solids(lambda: engine.build(doc, roof.Id, lib))
n = len(doc.InstanceDefinitions.items)
again, r2 = solids(lambda: engine.build(doc, roof.Id, lib))
assert again < first and len(doc.InstanceDefinitions.items) == n and len(r2.part_ids) == len(r.part_ids) < 125 and not r2.warnings, (first, again, r2, r2.warnings)
print("roof: {} objects, {} solids made the first time, {} after that".format(len(r.part_ids), first, again))

# -- moved and raised: the same blocks
moved = driver("roof", ac.SHINGLE, [(x + 41, y - 13) for x, y in ac.BOX], base_offset=171)
engine.build(doc, moved.Id, lib)
assert len(doc.InstanceDefinitions.items) == n, [d.Name for d in doc.InstanceDefinitions.items[n:]]
floor = driver("floor", "Floor - 2x10 Wood Joists, Plywood", ac.BOX)
engine.build(doc, floor.Id, lib)
n = len(doc.InstanceDefinitions.items)
engine.build(doc, driver("floor", "Floor - 2x10 Wood Joists, Plywood", [(x - 50, y + 7) for x, y in ac.BOX], base_offset=120).Id, lib)
assert len(doc.InstanceDefinitions.items) == n

# -- the cut list counts every piece in a shared object
rows = dict(((r["role"], r["length"]), (r["count"], round(r["total_ft"], 1))) for r in schedule.framing_members(doc, [roof.Id]))
assert rows[("bird_block", "1'-10 1/2\"")] == (26, 48.8) and rows[("bird_block", "1'-9 3/4\"")] == (4, 7.2), rows
assert rows[("lookout", '9-3/4"')] == (20, 16.2) and rows[("rafter", "12'-6 15/16\"")] == (32, 402.5), rows
rows = collections.Counter()
for r in schedule.framing_members(doc, [floor.Id]):
    rows[r["role"]] += r["count"]
assert rows == {"joist": 22, "blocking": 42, "rim_joist": 1}, rows

# -- one piece can't be built: it is named, the others are there, and it is tried again
real, bad = hgeo.prism_xz, []


def broken(pts, y0, y1, tol):
    w = max(p[0] for p in pts) - min(p[0] for p in pts)
    if abs(w - 1.5 / 12) < 1e-6 and abs(y1 - y0 - 21.75 / 12) < 1e-6:            # the short bird blocks
        bad.append(1)
        return None
    return real(pts, y0, y1, tol)


doc.InstanceDefinitions = pd.Definitions()
hgeo.prism_xz = broken
r = engine.build(doc, roof.Id, lib)
hgeo.prism_xz = real
assert bad and r.warnings == ["A piece of the roof could not be built and was left out: bird block."], r.warnings
assert len(r.part_ids) == len(r2.part_ids)
made = [d for d in doc.InstanceDefinitions.items if "bird block" in d.Name]
assert made and all(d.Name.endswith(" part") and len(d.geoms) == 13 for d in made), [(d.Name, len(d.geoms)) for d in made]
r = engine.build(doc, roof.Id, lib)
made = [d for d in doc.InstanceDefinitions.items if "bird block" in d.Name and not d.Name.endswith(" part")]
assert not r.warnings and made and all(len(d.geoms) == 15 for d in made), r.warnings

# -- names: tiny differences are the same piece, real ones are not
assert pieces.tag([0.1, -0.0]) == pieces.tag([0.10000001, 0.0]) != pieces.tag([0.1002, 0.0])
print("OK")
