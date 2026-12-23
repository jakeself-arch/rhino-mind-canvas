"""A stand-in Rhino that behaves while somebody works in it: clicks take whole groups, Move, Copy, Mirror and Delete
raise the events Rhino raises, live mode follows on Idle, and Undo and Redo go through records. On top of fakedoc.

    L = livedoc.Live()                 a document, live mode on
    L.click(id)   L.move(dx, dy)   L.copy(dx, dy)   L.transform(matrix, copy)   L.delete()     what a user does
    L.undo()   L.redo()   L.idle()
    v = L.view("top" | "front")        a parallel view: 20 pixels to a foot, the model's origin at (400, 300)
    v.on = object                      what a pick finds there (Rhino's pick leaves out what is selected already)
    L.press(v, a) L.drag(v, b) L.release(v)      the mouse, in model feet (x, y of a top view; x, z of a front view)
"""
import types

import fakedoc as fd
import fakeinput as fi

import Rhino
import System

G = Rhino.Geometry


class Event(object):
    def __init__(self):
        self.fns = []

    def __iadd__(self, fn):
        self.fns.append(fn)
        return self

    def __isub__(self, fn):
        self.fns.remove(fn)
        return self

    def __call__(self, *a):
        for fn in list(self.fns):
            fn(*a)


# -- geometry that can be moved ------------------------------------------------------------------------------
def _next_kink(self, cont, t0, t1):
    at = 0.0
    for s, a, b, L in list(self._segs())[1:]:
        if s > t0 + 1e-9 and s < t1 - 1e-9:
            return True, s
    return False, 0.0


def _curve_transform(self, xf):
    for p in self.P:
        p.Transform(xf)
    return True


G.PolylineCurve.GetNextDiscontinuity = _next_kink
G.PolylineCurve.Transform = _curve_transform
G.PolylineCurve.Duplicate = G.PolylineCurve.DuplicateCurve
G.PolylineCurve.PointAtNormalizedLength = lambda self, t: self.PointAt(t * self.GetLength())
G.LineCurve = lambda a, b: G.PolylineCurve([a, b])
G.Curve = G.PolylineCurve


def matrix(rows):
    x = G.Transform([list(r) for r in rows])
    m = x.m
    x.Determinant = (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                     + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
    x.M22 = m[2][2]
    for i in range(3):
        for j in range(3):
            setattr(x, "M{}{}".format(i, j), m[i][j])
    return x


def shift(dx=0.0, dy=0.0, dz=0.0):
    return matrix([[1, 0, 0, dx], [0, 1, 0, dy], [0, 0, 1, dz], [0, 0, 0, 1]])


def mirror_x(x):
    """Across the plane x = const."""
    return matrix([[-1, 0, 0, 2 * x], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])


def turn90(cx=0.0, cy=0.0):
    return matrix([[0, -1, 0, cx + cy], [1, 0, 0, cy - cx], [0, 0, 1, 0], [0, 0, 0, 1]])


def scale(sx=1.0, sy=1.0, sz=1.0, o=(0.0, 0.0, 0.0)):
    return matrix([[sx, 0, 0, o[0] * (1 - sx)], [0, sy, 0, o[1] * (1 - sy)], [0, 0, sz, o[2] * (1 - sz)], [0, 0, 0, 1]])


class Spot(object):
    """Stands for a part's solid: one point of it."""

    def __init__(self, p):
        self.p = G.Point3d(p)

    def Duplicate(self):
        return Spot(self.p)

    def Transform(self, xf):
        return self.p.Transform(xf)


class Conduit(object):
    """Rhino asks a conduit about the objects of its id filter; about every object when the filter is empty."""
    Enabled, ids = False, ()

    def SetObjectIdFilter(self, ids):
        self.ids = set(str(i) for i in ids)


# -- the document --------------------------------------------------------------------------------------------------
class Obj(fd.Obj):
    doc = None

    @property
    def Document(self):
        return Obj.doc

    @property
    def Visible(self):
        return True

    def IsSelected(self, sub=False):
        return 1 if str(self.Id) in Obj.doc.Objects.selected and not self.IsDeleted else 0


def _valid(p):
    q = G.Point3d(p)
    q.IsValid = True
    return q


class Objects(fd.Objects):
    """Every change can be undone. Objects are never changed in place."""

    def __init__(self, live):
        fd.Objects.__init__(self)
        self.live = live

    def _put(self, i, new, event=None):
        i = str(i)
        old = self.d.get(i)
        self.live.log(lambda: self._set(i, old), lambda: self._set(i, new))
        self.d[i] = new
        if new is None or new.IsDeleted:
            if i in self.selected:
                self.selected.remove(i)
        return old

    def _set(self, i, o):
        """Undo / redo of one change, with its events."""
        if o is None:                       # an object that was not there yet
            o = Obj(self.d[i].Geometry, self.d[i].Attributes, self.d[i].Id)
            o.IsDeleted = True
        was, self.d[i] = self.d.get(i), o
        D = Rhino.RhinoDoc
        there, now = was is not None and not was.IsDeleted, o is not None and not o.IsDeleted
        if there and now and was.Geometry is not o.Geometry:
            D.ReplaceRhinoObject(None, types.SimpleNamespace(Document=self.live.doc, ObjectId=o.Id, OldRhinoObject=was, NewRhinoObject=o))
        elif there and not now:
            if i in self.selected:
                self.selected.remove(i)
            D.DeleteRhinoObject(None, types.SimpleNamespace(TheObject=was, ObjectId=was.Id))
        elif now and not there:
            D.UndeleteRhinoObject(None, types.SimpleNamespace(TheObject=o, ObjectId=o.Id))

    def add(self, geom, attrs=None):
        o = Obj(geom, attrs)
        self._put(o.Id, o)
        Rhino.RhinoDoc.AddRhinoObject(None, types.SimpleNamespace(TheObject=o, ObjectId=o.Id))
        return o

    def Replace(self, i, geom):
        o = self.FindId(i)
        n = Obj(geom, o.Attributes, o.Id)
        keep = str(i) in self.selected
        self._put(i, n)
        assert keep == (str(i) in self.selected)
        Rhino.RhinoDoc.DeleteRhinoObject(None, types.SimpleNamespace(TheObject=o, ObjectId=o.Id))     # Rhino raises both
        Rhino.RhinoDoc.ReplaceRhinoObject(None, types.SimpleNamespace(Document=self.live.doc, ObjectId=o.Id, OldRhinoObject=o, NewRhinoObject=n))
        return True

    def ModifyAttributes(self, o, attrs, quiet):
        o = self.FindId(o.Id if hasattr(o, "Attributes") else o)
        n = Obj(o.Geometry, attrs, o.Id)
        n.RuntimeSerialNumber = o.RuntimeSerialNumber
        self._put(o.Id, n)
        return True

    def Delete(self, o, quiet):
        o = self.FindId(o.Id if hasattr(o, "Attributes") else o)
        if o is None:
            return False
        n = Obj(o.Geometry, o.Attributes, o.Id)
        n.IsDeleted, n.Was = True, o.RuntimeSerialNumber
        self._put(o.Id, n)
        Rhino.RhinoDoc.DeleteRhinoObject(None, types.SimpleNamespace(TheObject=o, ObjectId=o.Id))
        return True

    def Undelete(self, serial):
        for i, o in self.d.items():
            if o.IsDeleted and getattr(o, "Was", None) == serial:
                n = Obj(o.Geometry, o.Attributes, o.Id)
                self._put(i, n)
                Rhino.RhinoDoc.UndeleteRhinoObject(None, types.SimpleNamespace(TheObject=n, ObjectId=n.Id))
                return True
        return False

    def Select(self, i, on=True):
        assert self.FindId(i) is not None, "selected an object that isn't there"
        if str(i) not in self.selected:
            self.selected.append(str(i))
        Rhino.RhinoDoc.SelectObjects(None, None)

    def UnselectAll(self):
        del self.selected[:]
        Rhino.RhinoDoc.DeselectAllObjects(None, None)

    def _at(self, o):
        """Where a pick met an object, when the view says so (L.points)."""
        p = getattr(o.Geometry, "p", None) if self.live.points else None
        return types.SimpleNamespace(IsValid=False) if p is None else _valid(p)

    def PickObjects(self, pc):
        out = []
        for o in pc.View.on if isinstance(pc.View.on, (list, tuple)) else [pc.View.on]:
            if o is not None:
                o = self.FindId(o.Id)
                if str(o.Id) in self.selected:
                    continue
                out.append(types.SimpleNamespace(Object=lambda o=o: o, SelectionPoint=lambda o=o: self._at(o)))
        return out


class Doc(fd.FakeDoc):
    def __init__(self, live):
        fd.FakeDoc.__init__(self)
        self.live = live
        self.Objects = Objects(live)
        self.UndoRecordingEnabled = True
        self.UndoActive = self.RedoActive = False

    def BeginUndoRecord(self, label):
        if self.open or not self.UndoRecordingEnabled:
            return 0
        self.records.append(label)
        self.live.undos.append((label, []))
        del self.live.redos[:]
        self.open = label
        self.live.tell_undo("IsBeginRecording")
        return len(self.records)

    def EndUndoRecord(self, n):
        assert n and self.open, "an undo record was closed twice"
        if self.live.tells_before_end:
            self.live.tell_undo("IsBeforeEndRecording")
        self.open = None
        self.live.tell_undo("IsEndRecording")
        return True

    def AddCustomUndoEvent(self, desc, fn, tag=None):
        if self.live.replay is not None:        # inside undo or redo: it goes to the other side
            self.live.replay.append((desc, fn, tag))
        elif self.open and self.live.ties:
            self.live.undos[-1][1].append((desc, fn, tag))
        return True

    @property
    def CurrentUndoRecordSerialNumber(self):
        return len(self.records) if self.open else 0


class Live(object):
    # What Rhino 8 did on the laptop (0.2.0-test.19): it tells before a record ends, and a record made on Idle is never tied to the one before.
    tells_before_end = True
    ties = False
    points = False              # a pick has no point of its own

    def __init__(self, live_mode=True):
        self.undos, self.redos, self.replay = [], [], None
        doc, self.engine, self.library, self.meta = fd.install()
        self.doc = Obj.doc = Doc(self)
        fi.install()
        E = ("ReplaceRhinoObject", "DeleteRhinoObject", "AddRhinoObject", "UndeleteRhinoObject", "SelectObjects", "DeselectObjects",
             "DeselectAllObjects", "BeforeTransformObjects", "ModifyObjectAttributes", "BeginOpenDocument", "EndOpenDocument", "CloseDocument")
        Rhino.RhinoDoc = types.SimpleNamespace(ActiveDoc=self.doc, FromRuntimeSerialNumber=lambda n: self.doc, **dict((e, Event()) for e in E))
        self.said = []
        Rhino.RhinoApp = types.SimpleNamespace(WriteLine=self.said.append, Idle=Event(), RunScript=self.run_script)
        self.busy = False
        Rhino.Commands = types.SimpleNamespace(
            Result=types.SimpleNamespace(Success=0, Cancel=1, Failure=2),
            Command=types.SimpleNamespace(InCommand=lambda: self.busy, EndCommand=Event(), UndoRedo=Event()))
        Rhino.UI = types.SimpleNamespace(MouseButton=types.SimpleNamespace(Left="left", Right="right"), MouseCallback=object)
        Rhino.Display = types.SimpleNamespace(DisplayPipeline=types.SimpleNamespace(DrawForeground=Event()), DisplayConduit=Conduit,
                                              PointStyle=types.SimpleNamespace(RoundSimple=0))
        Rhino.Input.Custom.PickContext = lambda: types.SimpleNamespace(SetPickTransform=lambda x: None, UpdateClippingPlanes=lambda: None)
        Rhino.Input.Custom.PickStyle = types.SimpleNamespace(PointPick=0)
        Rhino.Input.Custom.PickMode = types.SimpleNamespace(Shaded=0, Wireframe=1)
        G.Intersect = types.SimpleNamespace(Intersection=types.SimpleNamespace(LineLine=line_line))
        self._bake()
        import scriptcontext
        scriptcontext.sticky.clear()
        self.lib = self.library.get()
        from mindcanvas import live, selection
        selection.enable()
        self.live = live
        if live_mode:
            live.enable()

    def _bake(self):
        """Real groups, a part for every window and door, and lines that follow their windows."""
        engine, meta = self.engine, self.meta
        from mindcanvas import grouping
        from mindcanvas.kinds import wall
        real = wall.build

        def build(ctx):
            out = real(ctx)
            for op in ctx.openings:
                out.append(types.SimpleNamespace(layer_name="Window", role="frame", material="Aluminum", geometry=None, block=None,
                                                 extra={"opening": str(op.id)}, op=op))
            return out

        def bake(d, ctx, part, driver_id, g):
            a = fd.Attrs({meta.KIND: "part", meta.DRIVER: str(driver_id), meta.LAYER: part.layer_name})
            for k, v in part.extra.items():
                a.SetUserString(meta.EXTRA_PREFIX + k, v)
            a.AddToGroup(grouping.group_of(d, part, driver_id, g))
            op = getattr(part, "op", None)
            c = ctx.curve
            return d.Objects.add(Spot(op.pt(0, 0, op.z0) if op else c.PointAt(0.5 * c.GetLength())), a).Id
        wall.build, engine._bake = build, bake

        def lines(d, ctx):
            for op in ctx.openings:
                new, old = op.driver_line(), op.obj.Geometry
                if new.PointAtStart.DistanceTo(old.PointAtStart) > 1e-6 or new.PointAtEnd.DistanceTo(old.PointAtEnd) > 1e-6:
                    with self.live.quiet():
                        d.Objects.Replace(op.id, new)
        engine._place_opening_lines = lines

    # -- undo -------------------------------------------------------------------------------------------------------
    def log(self, back, again):
        if self.replay is None and self.doc.open:
            self.undos[-1][1].append((back, again))

    def tell_undo(self, what):
        Rhino.Commands.Command.UndoRedo(None, types.SimpleNamespace(**dict(dict.fromkeys(
            ("IsBeginUndo", "IsEndUndo", "IsBeginRedo", "IsEndRedo", "IsBeginRecording", "IsBeforeEndRecording", "IsEndRecording"), False), **{what: True})))

    def _play(self, src, dst, i, flag):
        if not src:
            return False
        label, steps = src.pop()
        out = []
        setattr(self.doc, flag, True)
        word = "Undo" if i == 0 else "Redo"
        say = lambda k: self.tell_undo(k + word)
        say("IsBegin")
        try:
            for st in reversed(steps) if i == 0 else steps:
                if len(st) == 3:
                    self.replay = more = []
                    st[1](None, types.SimpleNamespace(Document=self.doc, CreatedByRedo=i == 1, Tag=st[2], ActionDescription=st[0]))
                    self.replay = None
                    out += more
                else:
                    st[i]()
                    out.append(st)
        finally:
            setattr(self.doc, flag, False)
        say("IsEnd")
        dst.append((label, out[::-1] if i == 0 else out))
        return True

    def undo(self):
        """Ctrl+Z once, and the Idle after it."""
        ok = self._play(self.undos, self.redos, 0, "UndoActive")
        self.idle()
        return ok

    def redo(self):
        ok = self._play(self.redos, self.undos, 1, "RedoActive")
        self.idle()
        return ok

    def run_script(self, text, echo=False):
        if text.strip() == "_Undo":
            return self._play(self.undos, self.redos, 0, "UndoActive")
        if text.strip() == "_Redo":
            return self._play(self.redos, self.undos, 1, "RedoActive")
        raise AssertionError(text)

    # -- the user ----------------------------------------------------------------------------------------------------
    def idle(self):
        for _ in range(4):
            Rhino.RhinoApp.Idle(None, None)

    def group(self, o):
        """What Rhino selects when o is clicked: everything in its last group."""
        gs = o.Attributes.GetGroupList()
        if not gs:
            return [o]
        return [x for x in self.doc.Objects.d.values() if not x.IsDeleted and gs[-1] in (x.Attributes.GetGroupList() or [])]

    def click(self, i, add=False):
        o = self.doc.Objects.FindId(getattr(i, "Id", i))
        if not add:
            self.doc.Objects.UnselectAll()
        for x in self.group(o):
            self.doc.Objects.Select(x.Id)

    def picked(self):
        from mindcanvas import props
        return [d.Id for d in props.selected(self.doc)]

    def command(self, name, fn):
        """A Rhino command: one undo record, EndCommand, then Idle."""
        n = self.doc.BeginUndoRecord(name)
        self.busy = True
        try:
            fn()
        finally:
            self.busy = False
            self.doc.EndUndoRecord(n)
        Rhino.Commands.Command.EndCommand(None, None)
        self.idle()

    def transform(self, xf, copy=False, name="Move"):
        def go():
            sel = [self.doc.Objects.FindId(i) for i in list(self.doc.Objects.selected)]
            Rhino.RhinoDoc.BeforeTransformObjects(None, types.SimpleNamespace(
                Transform=xf, ObjectsWillBeCopied=copy, Objects=sel, ObjectCount=len(sel)))
            new = {}
            for o in sel:
                g = o.Geometry.Duplicate()
                g.Transform(xf)
                if copy:
                    a = o.Attributes.Duplicate()
                    was = a.GetGroupList() or []
                    a.RemoveFromAllGroups()
                    for k in was:                       # copies get groups of their own
                        if k not in new:
                            new[k] = self.doc.Groups.Add("Group{:02d}".format(len(self.doc.Groups.rows)))
                        a.AddToGroup(new[k])
                    self.doc.Objects.add(g, a)
                else:
                    self.doc.Objects.Replace(o.Id, g)
        self.command(name, go)

    def move(self, dx=0.0, dy=0.0, dz=0.0):
        self.transform(shift(dx, dy, dz))

    def copy(self, dx=0.0, dy=0.0, dz=0.0):
        self.transform(shift(dx, dy, dz), True, "Copy")

    def delete(self):
        self.command("Delete", lambda: [self.doc.Objects.Delete(self.doc.Objects.FindId(i), True) for i in list(self.doc.Objects.selected)])

    # -- walls ---------------------------------------------------------------------------------------------------------
    def wall(self, asm, *xy, **prm):
        return fd.wall(self.doc, self.engine, asm, *xy, **prm)

    def window(self, w, station, width=24, height=48, sill=36, type_="Window - Fixed"):
        op, _ = self.engine.add_opening(self.doc, self.fresh(w), type_, {"width": width, "height": height, "sill": sill, "station": station})
        return op

    def fresh(self, o):
        return self.doc.Objects.FindId(getattr(o, "Id", o))

    def ends(self, o):
        return [(round(p.X, 3), round(p.Y, 3)) for p in self.fresh(o).Geometry.P]

    def params(self, o):
        return self.meta.params(self.fresh(o))

    def walls(self):
        return self.meta.all_drivers(self.doc, "wall")

    def windows(self):
        return self.meta.all_drivers(self.doc, "opening")

    def parts(self, o):
        return self.meta.parts_of(self.doc, self.fresh(o).Id)

    # -- the mouse -------------------------------------------------------------------------------------------------------
    def view(self, which="top"):
        return View(self.doc, which)

    def _mouse(self, v, p, button="left", shift=False, ctrl=False, gumball=False):
        x, y = v.pixels(p)
        return types.SimpleNamespace(View=v, ViewportPoint=types.SimpleNamespace(X=x, Y=y), MouseButton=button, ShiftKeyDown=shift,
                                     CtrlKeyDown=ctrl, IsOverGumball=lambda: gumball, Cancel=False)

    def press(self, v, p, **keys):
        from mindcanvas.viewport import overlay
        e = self._mouse(v, p, **keys)
        overlay.on_down(e)
        return e.Cancel

    def drag(self, v, p, **keys):
        from mindcanvas.viewport import overlay
        overlay.on_move(self._mouse(v, p, **keys))
        got = overlay.state()["press"]
        return got["drag"] if got else None

    def release(self, v, p=(0, 0)):
        from mindcanvas.viewport import overlay
        e = self._mouse(v, p)
        overlay.on_up(e)
        self.idle()
        return e.Cancel


def line_line(a, b):
    """Closest parameters of two lines (lengths along a, since tests use unit axes)."""
    u, v, w = a.b - a.a, b.b - b.a, a.a - b.a
    A, B, C, D, E = u * u, u * v, v * v, u * w, v * w
    d = A * C - B * B
    if abs(d) < 1e-12:
        return False, 0.0, 0.0
    return True, (B * E - C * D) / d, (A * E - B * D) / d


class Line(object):
    def __init__(self, a, b):
        self.a, self.b = G.Point3d(a), G.Point3d(b)
        self.From, self.To = self.a, self.b

    @property
    def Direction(self):
        return self.b - self.a

    def PointAt(self, t):
        return self.a + self.Direction * t


G.Line = Line


class View(object):
    PX = 20.0

    def __init__(self, doc, which):
        self.Document, self.which, self.on = doc, which, None
        self.ActiveViewport = self
        self.Id = self.ActiveViewportID = which
        self.Size = types.SimpleNamespace(Width=800, Height=600)
        self.DisplayMode = types.SimpleNamespace(ShadedPipelineRequired=True)
        self.CameraDirection = G.Vector3d(0, 0, -100) if which == "top" else G.Vector3d(0, 100, 0)
        self.CameraLocation = G.Point3d(0, 0, 100) if which == "top" else G.Point3d(0, -100, 0)
        self.IsParallelProjection = True
        self.drawn = 0

    def Redraw(self):
        self.drawn += 1

    def pixels(self, p):
        return 400 + self.PX * p[0], 300 - self.PX * p[1]

    def GetPickTransform(self, p):
        return None

    def GetFrustumLine(self, x, y):
        a, b = (x - 400) / self.PX, (300 - y) / self.PX
        if self.which == "top":
            return True, Line(G.Point3d(a, b, -500), G.Point3d(a, b, 500))      # Rhino's runs from far to near
        return True, Line(G.Point3d(a, 500, b), G.Point3d(a, -500, b))

    def WorldToClient(self, p):
        x, y = self.pixels((p.X, p.Y if self.which == "top" else p.Z))
        return types.SimpleNamespace(X=x, Y=y)

    def GetWorldToScreenScale(self, p):
        return True, self.PX
