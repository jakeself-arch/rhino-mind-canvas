"""The outline of a floor or roof and the line of a stair are not drawn and belong to the group of the parts, like a wall's, as long as
their sides are straight: handles change those. A curved line shows, since it is what changes the shape.
Plain Python 3: python tests/offline/test_unseen_lines.py"""
import types

import livedoc as ld

L = ld.Live()
doc, engine, meta = L.doc, L.engine, L.meta
from mindcanvas import docutil, grouping, kinds, outline, pathlines, shell

G = ld.G
STYLES = {"floor": "Floor - 2x10 Wood Joists, Plywood", "roof": "Roof - Low Slope Membrane / 2x10 Joists", "stair": "Stair - Concrete"}
BOX = [(40, 0), (60, 0), (60, 16), (40, 16), (40, 0)]
FLIGHT = [(40, 0), (55, 0)]


class Bent(G.PolylineCurve):
    """A curve that isn't made of straight sides."""

    def TryGetPolyline(self):
        return False, None

    def DuplicateCurve(self):
        return Bent([G.Point3d(p) for p in self.P])
    Duplicate = DuplicateCurve


def build(ctx):
    from mindcanvas.components.base import Part
    return [Part(ctx.curve.Duplicate(), "Wood Framing", role="solid") for _ in range(3)]


for k in STYLES:
    mod = kinds.get(k)
    mod.make_context = lambda doc, lib, d, name, prm: types.SimpleNamespace(
        curve=d.Geometry, base_z=0.0, height=9.0, warnings=[], warn=lambda s: None, material_layer=lambda m: 0, openings=[])
    mod.build = build
engine.home_layer = lambda doc, o: 0
ld.fd.Attrs.GetUserStrings = lambda a: types.SimpleNamespace(AllKeys=list(a.d))
hidden = lambda: set(pathlines._state()["conduit"].ids) if pathlines._state()["conduit"] is not None and pathlines._state()["conduit"].Enabled else set()


def make(kind, line):
    d = doc.Objects.add(line)
    engine.create(doc, d, STYLES[kind], {})
    L.idle()
    return d.Id


pts = lambda xy: [G.Point3d(x, y, 0) for x, y in xy]
there = lambda i: doc.Objects.FindId(i) is not None and not doc.Objects.FindId(i).IsDeleted
for kind in STYLES:
    xy = FLIGHT if kind == "stair" else BOX
    # -- straight: a click takes parts and line, and nobody sees the line -----------------------------------------------------------------------------------
    i = make(kind, G.PolylineCurve(pts(xy)))
    parts = meta.parts_of(doc, i)
    assert str(i) in hidden(), (kind, "still drawn")
    assert set(str(o.Id) for o in L.group(parts[0])) == set(str(o.Id) for o in parts) | set([str(i)]), kind
    L.click(parts[0])
    L.move(2, 3)
    assert L.ends(i)[0] == (42, 3) and L.picked() == [i] and len(meta.parts_of(doc, i)) == 3, kind
    assert L.undo() and L.ends(i)[0] == (40, 0), kind
    L.click(meta.parts_of(doc, i)[0])
    L.copy(0, 30)
    new = [d for d in meta.all_drivers(doc, kind) if d.Id != i]
    assert len(new) == 1 and L.ends(new[0])[0] == (40, 30) and len(L.parts(new[0])) == 3 and str(new[0].Id) in hidden(), kind
    # -- Delete takes the line too, one Undo brings all of it back ---------------------------------------------------------------------------------------------
    L.click(L.parts(new[0])[0])
    L.delete()
    assert not there(new[0].Id) and not meta.parts_of(doc, new[0].Id) and len(meta.parts_of(doc, i)) == 3, kind
    assert L.undo() and there(new[0].Id) and len(meta.parts_of(doc, new[0].Id)) == 3, kind
    assert L.redo() and not there(new[0].Id), kind
    # -- the line alone (SelCrv, Delete) isn't the floor --------------------------------------------------------------------------------------------------------------
    doc.Objects.UnselectAll()
    doc.Objects.Select(i)
    L.delete()
    assert there(i) and len(meta.parts_of(doc, i)) == 3, kind

    # -- curved: it shows, and it stays when the parts are deleted ---------------------------------------------------------------------------------------------------
    b = make(kind, Bent(pts([(x, y + 60) for x, y in xy])))
    assert str(b) not in hidden() and str(i) in hidden(), kind
    L.click(meta.parts_of(doc, b)[0])
    L.delete()
    assert there(b) and not meta.is_driver(doc.Objects.FindId(b)), kind

    # -- a line that becomes curved shows from then on ------------------------------------------------------------------------------------------------------------------
    j = make(kind, G.PolylineCurve(pts([(x, y + 90) for x, y in xy])))
    assert str(j) in hidden()
    L.command("Edit", lambda: doc.Objects.Replace(j, Bent(pts([(x, y + 90) for x, y in xy]))))
    assert str(j) not in hidden() and there(j), kind

    # -- a model from an older version: the line is not in the group and drawn, until the model opens here -----------------------------------------------------------------------
    d = doc.Objects.FindId(i)
    a = d.Attributes.Duplicate()
    a.RemoveFromAllGroups()
    doc.Objects.ModifyAttributes(d, a, True)
    pathlines._state()["ids"].clear()
    builds = dict(engine.BUILDS)
    shell.regroup()
    assert str(i) in hidden() and str(i) in set(str(o.Id) for o in L.group(meta.parts_of(doc, i)[0])) and engine.BUILDS == builds, kind

many = G.PolylineCurve(pts([(k, k * k / 9.0) for k in range(outline.MAX_EDGES + 1)] + [(0, 90), (0, 0)]))
assert str(make("floor", many)) not in hidden(), "no handles on so many sides, so the line shows"
print("OK")
