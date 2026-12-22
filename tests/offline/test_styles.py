"""Styles saved in the model, safe edits and undo (mindcanvas/styles.py, safe.py, library overlay), against a
stand-in document. Plain Python 3: python tests/offline/test_styles.py"""
import json
import types

import fakedoc as fd

doc, engine, library, meta = fd.install()
from mindcanvas import safe, styles, asmedit
from mindcanvas.cmd import ui

W = "Ext - 2x6 Wood, Fiber Cement"
P = "Int - 2x4 Wood Partition"
lib = library.get()
shipped = json.dumps(lib.assembly(W), sort_keys=True)


def raises(exc, fn, word=""):
    try:
        fn()
    except exc as ex:
        assert word.lower() in str(ex).lower(), str(ex)
        return str(ex)
    raise AssertionError("no " + exc.__name__)


a = fd.wall(doc, engine, W, (0, 0), (0, 14))
b = fd.wall(doc, engine, W, (0, 14), (20, 14))
p = fd.wall(doc, engine, P, (10, 0), (10, 14))
assert len(fd.parts(doc, meta, a)) == 6

# -- reading
assert [f for f, t, n in styles.bands(lib, W)] == ["Finish", "Air", "Sheathing", "Sheathing", "Structure", "Finish"]
assert abs(styles.thickness(lib, P) - 4.5) < 1e-6
assert styles.show_inches(5.5) == '5 1/2"' and styles.show_inches(0.3125) == '5/16"' and styles.show_inches(4) == '4"'
assert abs(styles.parse_inches("5 1/2") - 5.5) < 1e-9
for bad in ("0", "x", "-2", "90", ""):
    raises(styles.StyleError, lambda: styles.parse_inches(bad))
assert styles.usage(doc) == {W: 2, P: 1}

# -- one edit updates every wall with the style, in one undo step, and the library files stay
engine.SECONDS.clear()
styles.GUESS_SECONDS = 0.01
n = len(doc.records)
c = styles.set_thickness(doc, lib, W, 5, 0.75)
assert len(doc.records) == n + 1 and doc.open is None and c.count == 2 and not c.waiting
assert "2 walls" in c.message()
assert abs(styles.bands(lib, W)[5][1] - 0.75) < 1e-9 and lib.is_model_entry(W) and styles.changed_here(lib, W)
assert json.dumps(lib.shipped(W), sort_keys=True) == shipped
assert library.Library().assembly(W)["layers"][5]["thickness"] == "1/2"
raw = styles.key_of_model(doc)
assert W in json.loads(raw)

# -- undo / redo of the table
fn, tag = doc.custom[-1]
assert tag == ""
fn(None, types.SimpleNamespace(Document=doc, Tag=tag))
library.get()
assert not lib.is_model_entry(W) and abs(styles.bands(lib, W)[5][1] - 0.5) < 1e-9
fn, tag = doc.custom[-1]
fn(None, types.SimpleNamespace(Document=doc, Tag=tag))
library.get()
assert styles.key_of_model(doc) == raw and lib.is_model_entry(W)

# -- a failed rebuild puts the style and every wall back
before = (styles.key_of_model(doc), fd.parts(doc, meta, a), fd.parts(doc, meta, b))
fd.FAIL.add(str(b.Id))
msg = raises(safe.EditFailed, lambda: styles.add_layer(doc, lib, W), "Nothing changed")
fd.FAIL.clear()
assert (styles.key_of_model(doc), fd.parts(doc, meta, a), fd.parts(doc, meta, b)) == before, msg
assert doc.open is None and len(styles.bands(lib, W)) == 6

# -- layers
c = styles.add_layer(doc, lib, W)
assert len(styles.bands(lib, W)) == 7 and len(fd.parts(doc, meta, a)) == 7
styles.set_layer_name(doc, lib, W, 6, "Paneling")
raises(styles.StyleError, lambda: styles.set_layer_name(doc, lib, W, 6, "Gypsum"), "already")
raises(styles.StyleError, lambda: styles.set_layer_name(doc, lib, W, 6, "  "))
for f in styles.FUNCTIONS:
    styles.set_function(doc, lib, W, 6, f)
    assert styles.bands(lib, W)[6][0] == f, (f, styles.bands(lib, W)[6])
    m = styles.model_of(lib, W)
    assert sum(1 for i in range(7) if m.resolved(i).get("core")) == 1
styles.set_function(doc, lib, W, 6, "Structure")
styles.set_function(doc, lib, W, 4, "Insulation")             # the core moves to the other structure layer
assert styles.model_of(lib, W).resolved(6).get("core")
raises(styles.StyleError, lambda: styles.set_function(doc, lib, W, 6, "Finish"), "only structure")
raises(styles.StyleError, lambda: styles.remove_layer(doc, lib, W, 6), "only structure")
styles.remove_layer(doc, lib, W, 0)
assert len(styles.bands(lib, W)) == 6
styles.reset(doc, lib, W)
assert not styles.changed_here(lib, W) and len(fd.parts(doc, meta, a)) == 6
assert styles.key_of_model(doc) == ""

# -- a wall's own layer settings follow a renamed layer
prm = meta.params(a)
prm["overrides"] = {"Framing": {"spacing": 24}}
meta.write_driver(doc, a, "wall", W, prm)
styles.set_layer_name(doc, lib, W, 4, "Studs")
assert meta.params(doc.Objects.FindId(a.Id))["overrides"] == {"Studs": {"spacing": 24}}
styles.reset(doc, lib, W)

# -- many walls: the style changes at once, the walls wait for Update
styles.GUESS_SECONDS = 5.0
engine.SECONDS.clear()
n_built = len(fd.BUILT)
c = styles.set_thickness(doc, lib, W, 5, 1.0)
assert c.waiting == 2 and len(fd.BUILT) == n_built and len(styles.pending(doc, W)) == 2
assert "still to update" in c.message()
assert len(styles.update(doc, lib)) >= 2 and not styles.pending(doc)
styles.GUESS_SECONDS = 0.01

# -- duplicate, rename, delete, detach, assign
new = styles.duplicate(doc, lib, P)
assert new == P + " copy" and lib.assembly(new)["based_on"] == P
c = styles.rename(doc, lib, new, "Closet wall")
assert "Closet wall" in lib.data["assemblies"] and new not in lib.data["assemblies"]
raises(styles.StyleError, lambda: styles.rename(doc, lib, "Closet wall", P), "already")
styles.assign(doc, lib, [p], "Closet wall")
p = doc.Objects.FindId(p.Id)
assert meta.get(p, meta.ASSEMBLY) == "Closet wall"
raises(styles.StyleError, lambda: styles.delete(doc, lib, "Closet wall"), "used by 1 wall")
raises(styles.StyleError, lambda: styles.delete(doc, lib, P), "library")
n_built = len(fd.BUILT)
ui.set_current_assembly("wall", "Closet wall", doc)
styles.rename(doc, lib, "Closet wall", "Pantry")
p = doc.Objects.FindId(p.Id)
assert meta.get(p, meta.ASSEMBLY) == "Pantry" and ui.current_assembly(lib, "wall", doc) == "Pantry"
assert len(fd.BUILT) == n_built                                # a name needs no rebuild
d = styles.detach(doc, lib, [p])
assert d == "Pantry (detached)" and meta.get(doc.Objects.FindId(p.Id), meta.ASSEMBLY) == d
styles.delete(doc, lib, "Pantry")
assert "Pantry" not in lib.data["assemblies"]

# -- unreadable tables never stop a model from opening
for raw in ("{broken", "[]", '{"X": 3, "Y": {"kind": "wall", "layers": []}}'):
    doc.Strings.SetString("mindcanvas", "styles", raw)
    assert library.get().assembly(W)["kind"] == "wall" and "Y" not in lib.data["assemblies"]
assert any("could not be read" in x for x in fd.Rhino.RhinoApp.lines)
doc.Strings.Delete("mindcanvas", "styles")
library.get()

# -- the old assembly editor saves a model's style into the model
styles.duplicate(doc, lib, P, "Mine")
m = asmedit.AssemblyModel(lib, "Mine")
m.set_thickness_in(0, 0.625)
assert m.save_as("Mine") == "this model" and abs(styles.bands(lib, "Mine")[0][1] - 0.625) < 1e-9
assert not lib.is_user_entry("assemblies", "Mine")

# -- a failing handler is switched off, and comes back
calls = []
def boom():
    calls.append(1)
    raise RuntimeError("x")
for _ in range(20):
    safe.guard("test", boom)
assert len(calls) == safe.MAX_ERRORS and safe.failing("test")
safe.reset()
assert not safe.failing("test") and safe.guard("test", lambda: 5) == 5
print("test_styles: OK")
