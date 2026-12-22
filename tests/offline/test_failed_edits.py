"""A change that can't be built leaves the assembly as it was, whoever asks for it: a new style, a whole set of settings
(MCMatch, Undo in the panel) or one setting, and whether it fails before or after the old parts are gone.
Plain Python 3: python tests/offline/test_failed_edits.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import assembly_cases as ac
import partsdoc as pd

doc, lib = pd.install()
from mindcanvas import engine, kinds, library, meta

CASES = [("floor", "Floor - 2x10 Wood Joists, Plywood", ac.BOX, True, {}, {"base_offset": 12}),
         ("roof", ac.SHINGLE, ac.BOX, True, {"base_offset": 108}, {"pitch": 9}),
         ("stair", "Stair - Concrete", [(0, 0), (15, 0)], False, {"height": 120, "width": 42}, {"width": 48}),
         ("curtain_wall", "CW - Captured, Aluminum 2-1/2 x 6", [(0, 0), (20, 0)], False, {"height": 120}, {"height": 132})]


def look(i):
    d = doc.Objects.FindId(i)
    return meta.get(d, meta.TYPE), meta.get(d, meta.ASSEMBLY), meta.params(d), len(meta.parts_of(doc, i))


for kind, name, line, closed, prm, other in CASES:
    d = pd.driver(doc, kind, name, line, closed=closed, **prm)
    engine.build(doc, d.Id, lib)
    i, was, ids = d.Id, look(d.Id), set(str(o.Id) for o in meta.parts_of(doc, d.Id))
    style = [n for n in lib.assemblies(kind) if n != name][-1]
    now = lambda: doc.Objects.FindId(i)
    edits = {"a style": lambda: engine.set_assembly(doc, now(), style, lib),
             "a match": lambda: engine.rebuild_as(doc, now(), style, dict(prm, **other), lib),
             "a setting": lambda: engine.update_params(doc, now(), other, lib)}
    mod = kinds.get(kind)
    build, follow = mod.build, engine._follow_masses
    fails = [0]

    def once(*a):                                   # the parts are new already when this one breaks
        fails[0] += 1
        if fails[0] == 1:
            raise RuntimeError("late")
        return follow(*a)

    for what, fn in edits.items():
        for when in ("early", "late"):
            fails[0] = 0
            if when == "early":
                mod.build = lambda ctx: 1 / 0
            else:
                engine._follow_masses = once
            try:
                fn()
            except (ZeroDivisionError, RuntimeError):
                pass
            else:
                raise AssertionError("{}: {} did not fail {}".format(kind, what, when))
            finally:
                mod.build, engine._follow_masses = build, follow
            assert look(i) == was, (kind, what, when, look(i)[:3], was[:3])
            if when == "early":
                assert set(str(o.Id) for o in meta.parts_of(doc, i)) == ids, "the old parts were never touched"
            else:
                ids = set(str(o.Id) for o in meta.parts_of(doc, i))
    for bad in ("No such style",):
        try:
            engine.set_assembly(doc, now(), bad, lib)
        except Exception:
            pass
        assert look(i) == was
    for fn in edits.values():                       # and they all work
        fn()
    assert look(i)[1] == style and all(look(i)[2][k] == v for k, v in other.items()), look(i)[:3]
print("OK")
