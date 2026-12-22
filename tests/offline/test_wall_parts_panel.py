"""The "Split by height" part of a wall's properties (eto/zonerows.py), run as it is on stand-in controls: a base with one
click, parts picked, restyled, moved, stepped and taken out, in the drawing and in the boxes. Plain Python 3:
python tests/offline/test_wall_parts_panel.py [folder for pictures]"""
import os
import sys
import types

import finishdoc as fd
import fakeeto

doc, lib = fd.install()
fakeeto.install()
import Rhino

G = fd.G
said = []
Rhino.RhinoApp.WriteLine = said.append
Rhino.RhinoMath = types.SimpleNamespace(UnitScale=lambda a, b: 1.0 / 12)
Rhino.UI = types.SimpleNamespace(MouseCallback=object)
fd.Obj.RuntimeSerialNumber = 1
fd.Obj.Visible = True
fd.Obj.Document = property(lambda self: doc)
doc.Views = types.SimpleNamespace(Redraw=lambda: None, RedrawEnabled=True)

from mindcanvas import meta, props, safe, styles
from mindcanvas.zones import edit, joints, model
joints.build = lambda ctx: []
from mindcanvas.eto import kit, zonerows

FC, RE, LS = "Ext - 2x6 Wood, Fiber Cement", "Ext - Rammed Earth, 18\" Solid", "Ext - Limestone Veneer / 2x6 Wood"
obj = lambda i: doc.Objects.FindId(i)
raw = lambda i: meta.params(obj(i)).get("zones")
lines = lambda i: [z["line"] for z in raw(i) or []]
PICTURES = sys.argv[1] if len(sys.argv) > 1 else None


class Panel(object):
    """What the section uses of eto/workspace.py's panel."""
    seen, message, edits = 1, "", 0

    def attempt(self, fn):
        try:
            fn()
        except Exception as ex:
            self.message, self.seen = str(ex), None

    def done(self, ids, results, what):
        self.message, self.seen = what, None
        self.edits += 1


class Section(object):
    def __init__(self):
        self.panel, self.lib, self.ids = Panel(), lib, []

    def drivers(self):
        return [obj(i) for i in self.ids]


sec = Section()
rows = zonerows.ZoneRows(sec, kit.label("Split by height", "section", "color.text.muted"))
win = fakeeto.Window(rows.control, 268)


def select(*ids):
    sec.ids = list(ids)
    idle()


def idle():
    """The panel fills again after a change."""
    rows.refresh(sec.drivers())
    win.layout()
    sec.panel.seen = 1


def press(text):
    win.click(win.drawn(text))
    idle()


def shot(name):
    if PICTURES:
        win.picture(3).save(os.path.join(PICTURES, name + ".png"))


a = fd.add_wall(doc, lib, (20, 0), (0, 0), height=120)
b = fd.add_wall(doc, lib, (20, 10), (0, 10), height=120)
c = fd.add_wall(doc, lib, (20, 20), (0, 20), height=120)
w1 = fd.add_opening(doc, lib, a, "Window - Fixed", 120, width=36, height=60, sill=30)

# a wall of one type says what the tool is for and has one button: that was hidden before
select(a)
shot("1")
assert any(t.startswith("Put stone, brick") for t in win.texts()) and "Add a base" in win.texts(), win.texts()
press("Add a base")
assert lines(a) == [[[0.0, 24.0]]] and raw(a)[0]["style"] == LS and sec.panel.edits == 1, (raw(a), sec.panel.message)
assert [c.name for _, c in rows.cards] == [FC, LS] and rows.sel == 0 and [c.selected for _, c in rows.cards] == [False, True]
shot("2")
# its height: feet as everywhere, a number past the top of the wall means inches, nonsense stays in the box with a sentence
win.type(rows.fields[0], "3"); idle()
assert lines(a) == [[[0.0, 36.0]]] and rows.fields[0].box.Text == "3'-0\""
win.type(rows.fields[0], "30"); idle()
assert lines(a) == [[[0.0, 30.0]]], lines(a)
win.type(rows.fields[0], "tall")
assert lines(a) == [[[0.0, 30.0]]] and "not a height" in rows.fields[0].error
win.type(rows.fields[0], "11'"); assert "below the top" in rows.fields[0].error, rows.fields[0].error
idle()
rows.fields[0].box.Text = rows.fields[0].loaded; rows.fields[0].load()
# another style for the base, picked from the list
win.click(rows.style)
fakeeto.MENUS[-1].pick(RE); idle()
assert raw(a)[0]["style"] == RE and "Now " + RE == sec.panel.message
# the upper part is the wall's own style
win.click(rows.cards[0][1]); idle()
assert rows.sel == 1 and rows.style.value == FC and not rows.fields
win.click(rows.style)
fakeeto.MENUS[-1].pick(LS); idle()
assert meta.get(obj(a), meta.ASSEMBLY) == LS and raw(a)[0]["style"] == RE
win.click(rows.style); fakeeto.MENUS[-1].pick(FC); idle()

# the drawing: a click picks the part, a drag moves the line, over its window and back in bounds
pic = rows.picture
k, x0, y0 = pic.box()
win.click(pic, x0 + 5, y0 + k.y(10)); idle()
assert rows.sel == 0
assert k.at(5, k.y(30)) == ("line", 0, 0) and k.at(5, k.y(80)) == ("part", 1)
win.drag(pic, (x0 + 5, y0 + k.y(30)), (x0 + 5, y0 + k.y(48))); idle()
assert abs(lines(a)[0][0][1] - 48) < 2.5, lines(a)
was = raw(a)
win.drag(pic, (x0 + 5, y0 + k.y(lines(a)[0][0][1])), (x0 + 5, y0 - 40)); idle()        # past the top: nothing
assert raw(a) == was
win.type(rows.fields[0], "24\""); idle()
# a step: one button, then a box for each stretch, left to right as seen from outside; the step can be dragged
press("Add a step")
assert len(lines(a)[0]) == 2 and lines(a)[0][1][1] == 36, lines(a)
assert [f.box.Text for f in rows.fields] == ([fmt for fmt in ("3'-0\"", "2'-0\"")] if pic.box()[0].mirrored else ["2'-0\"", "3'-0\""])
shot("3")
k, x0, y0 = pic.box()
st = lines(a)[0][1][0]
win.drag(pic, (x0 + k.x(st), y0 + k.y(30)), (x0 + k.x(st - 40), y0 + k.y(30))); idle()
assert abs(lines(a)[0][1][0] - (st - 40)) < 3, (st, lines(a))
high = next(f for f in rows.fields if f.box.Text == "3'-0\"")
win.type(high, "top"); idle()
assert lines(a)[0][1][1] == "top" and any(f.box.Text == "top" for f in rows.fields)
win.type(next(f for f in rows.fields if f.box.Text == "top"), "4'"); idle()
assert lines(a)[0][1][1] == 48
# less common things open below
assert "Joint on top" not in win.texts()
press("More")
assert "Joint on top" in win.texts() and "Windows on the line sit in" in win.texts(), win.texts()
shot("4")
win.click(rows.joint, rows.joint.control.Width * 0.5); idle()
assert raw(a)[0]["joint"] == "gap" and raw(a)[0]["align"] == "exterior"
win.type(rows.fields[-1], "-1-1/2"); idle()
assert raw(a)[0]["shift"] == -1.5
win.type(rows.fields[-1], "0"); idle()
assert "shift" not in raw(a)[0]
win.click(rows.side, rows.side.control.Width * 0.8); idle()
assert meta.params(obj(w1)).get("zone") == "lower" and rows.side.value is True
win.click(rows.side, 5); idle()
assert "zone" not in meta.params(obj(w1))
press("Save as one style")
assert "only hold level lines" in sec.panel.message
press("Make it level")
assert len(lines(a)[0]) == 1
# a third part above, then out again; every part has its card
press("Add a part")
assert len(raw(a)) == 2 and rows.sel == 1 and len(rows.cards) == 3, (raw(a), sec.panel.message)
assert raw(a)[1]["style"] not in (RE, FC) and lines(a)[1][0][1] > lines(a)[0][0][1]
shot("5")
press("Remove")
assert len(raw(a)) == 1
n = meta.get(obj(a), meta.ASSEMBLY)
press("Save as one style")
assert meta.get(obj(a), meta.ASSEMBLY) != n and raw(a) is None and len(rows.cards) == 2, sec.panel.message
press("Less")
win.click(rows.cards[1][1]); idle()
press("Remove")
assert raw(a) == [] and "Add a base" in win.texts()

# several walls: one click, one step, and then they change together; walls that differ say so
edits, real = [], safe.edit
edit.safe = types.SimpleNamespace(edit=lambda *x, **q: (edits.append(x[1]), real(*x, **q))[1], EditFailed=safe.EditFailed)
select(b, c)
assert any("under these walls" in t for t in win.texts())
press("Add a base")
assert lines(b) == lines(c) and len(raw(b)) == 1 and len(edits) == 1, edits
win.type(rows.fields[0], "2'-6\""); idle()
assert lines(b) == lines(c) == [[[0.0, 30.0]]] and len(edits) == 2 and "Add a step" not in win.texts()
k, x0, y0 = rows.picture.box()
win.drag(rows.picture, (x0 + 5, y0 + k.y(30)), (x0 + 5, y0 + k.y(42))); idle()
assert lines(b) == lines(c) and lines(b)[0][0][1] > 36
select(a, b)
assert any("different parts" in t for t in win.texts()) and "Add a base to the rest" in win.texts()
press("Add a base to the rest")
assert len(raw(a)) == 1 and lines(b)[0][0][1] > 36

# a wall whose own parts can't be read says so, and the rest of the panel goes on
prm = dict(meta.params(obj(c)), zones=[{"line": "x"}])
meta.write_driver(doc, obj(c), "wall", FC, prm)
select(c)
assert any("can't be read" in t for t in win.texts())
print("test_wall_parts_panel: OK")

# in its place among the wall's properties, right under the styles, for a wall that was never split
import mindcanvas.eto.workspace as ws
from mindcanvas import launch
ws._doc = lambda: doc
sec.panel.lib, sec.panel.snap, sec.panel.usage = lib, True, lambda: styles.usage(doc)
whole = ws.WallSection(sec.panel, "wall")
d = fd.add_wall(doc, lib, (20, 40), (0, 40), height=120)
whole.bind([obj(d)])
win = fakeeto.Window(whole.control, 268)
words = win.texts()
assert words.index("STYLE") < words.index("SPLIT BY HEIGHT") < words.index("Add a base") < words.index("THIS WALL"), words
win.click(win.drawn("Add a base"))
whole.refresh()
win.layout()
assert len(raw(d)) == 1 and "Up to" in win.texts()
shot("6")
print("in the wall's properties: OK")
