"""The viewport overlay: drag handles and temporary dimensions of the selected assemblies, and hover labels.

Handles: select walls, curtain walls, windows / doors, floors or roofs (their curve or any part)
and arrows show on them (viewport/shapes.py). Drag an arrow: a ghost of the assembly follows with
a dimension tag; release to apply (one undo step), through the same code as the inspector
(engine.update_params / update_opening), so mass-driven walls and opening masses follow. Click the
arrow out of a wall's exterior face to flip it. Hold Shift for 1/8" steps. Dragging back to where
it started changes nothing.

Hover labels: rest the mouse on an assembly for a moment: it is outlined and a label shows its
assembly and main sizes.

Walls, windows and doors: a click selects just that one and a drag moves it (viewport/press.py), whether it was selected or
not. A window slides along its wall; a wall goes sideways with what is joined to it. The dots on a selected wall are its ends and
corners. With Shift or Ctrl held, over the gumball, or with several things selected the mouse is Rhino's.

Dimensions: one selected wall, window or door shows its distances to the walls around it
(viewport/dims.py); click a number to type a new one, click a lock to hold it.

Right-click an assembly for its actions (eto/menu.py); a right-drag still turns the view.

All are off while a Rhino command runs. enable(handles, labels, dims=) / disable() (MCHandles,
MCTempDims, MCUI, MCSetup). The display / mouse / Idle handlers live in scriptcontext.sticky and call this module
through sys.modules, so a dev reload takes effect without re-registering them.
"""

import sys
import time

import System
import Rhino
import scriptcontext

from .. import safe, theme

G = Rhino.Geometry
STATE_KEY = "mindcanvas.viewport"
MODULE = "mindcanvas.viewport.overlay"
ARROW_PX = 44           # arrow length on screen
HIT_PX = 11             # a click this close to an arrow's tip grabs it
REST_S = 0.35           # the mouse rests this long before the hover pick
MOVE_PX = 4
CATCH_PX = 10           # a dragged wall catches corners, lines and right angles this close
DOT_PX = 9              # a click this close to a dot grabs it
MAX_SHAPES = 16         # handles for at most this many selected assemblies
PARALLEL = 0.97         # arrows pointing (almost) at the camera are hidden
MESSAGE_S = 3.4         # how long a message stays


def _c(rgb, a=255):
    return System.Drawing.Color.FromArgb(a, rgb[0], rgb[1], rgb[2])


def colors(fresh=False):
    """theme.canvas for the viewport's background: "selected" (handles, previews), "measure" (hover,
    dimensions), "structure", "halo"."""
    st = state()
    if fresh or st.get("colors") is None:
        bg = (157, 163, 170)
        try:
            c = Rhino.ApplicationSettings.AppearanceSettings.ViewportBackgroundColor
            bg = (int(c.R), int(c.G), int(c.B))
        except Exception:
            pass
        st["colors"] = theme.canvas(bg)
    return st["colors"]


def _mod():
    return sys.modules.get(MODULE) or __import__(MODULE, fromlist=["x"])


def state():
    st = scriptcontext.sticky.get(STATE_KEY)
    if st is None:
        st = {"handles": False, "labels": False, "snap": True, "hooks": None, "mouse": None,
              "dirty": True, "shapes": [], "hot": None, "drag": None,
              "hover": None, "hover_view": None, "mouse_xy": None, "mouse_view": None,
              "moved_at": 0.0, "picked_xy": None, "pending": None, "press": None}
        scriptcontext.sticky[STATE_KEY] = st
    st.setdefault("press", None)
    if "dims" not in st:        # added by the new UI: a session started before a reload has none of it
        st.update(dims=[], dims_on=True, dims_mode="faces", dim_hot=None, edit=None, preview=[],
                  down=None, right=None, menu=True, message=None, colors=None, scale=1.0)
    return st


def is_on():
    st = scriptcontext.sticky.get(STATE_KEY)
    return bool(st and (st["handles"] or st["labels"]))


# -- registration -------------------------------------------------------------------------------
def enable(handles=True, labels=True, snap=None, dims=None):
    st = state()
    st["handles"], st["labels"] = bool(handles), bool(labels)
    if dims is not None:
        st["dims_on"] = bool(dims)
    for name in ("move", "down", "up", "draw", "idle", "hover"):
        safe.reset("viewport " + name)
    from .. import selection
    selection.enable()
    colors(True)
    st["off"] = False
    if snap is not None:
        st["snap"] = bool(snap)
    if st["hooks"] is None:
        draw = lambda s, e: _mod().on_draw(e)
        mark = lambda s, e: _mod().mark()
        idle = lambda s, e: _mod().on_idle()
        st["hooks"] = (draw, mark, idle)
        Rhino.Display.DisplayPipeline.DrawForeground += draw
        Rhino.RhinoDoc.SelectObjects += mark
        Rhino.RhinoDoc.DeselectObjects += mark
        Rhino.RhinoDoc.DeselectAllObjects += mark
        Rhino.RhinoDoc.ReplaceRhinoObject += mark
        Rhino.Commands.Command.EndCommand += mark
        Rhino.RhinoApp.Idle += idle
    if st["mouse"] is None:
        st["mouse"] = _make_mouse()
    st["mouse"].Enabled = True
    st["dirty"] = True
    _redraw()
    return st


def disable():
    st = scriptcontext.sticky.get(STATE_KEY)
    if st is None:
        return
    if st["hooks"] is not None:
        draw, mark, idle = st["hooks"]
        Rhino.Display.DisplayPipeline.DrawForeground -= draw
        Rhino.RhinoDoc.SelectObjects -= mark
        Rhino.RhinoDoc.DeselectObjects -= mark
        Rhino.RhinoDoc.DeselectAllObjects -= mark
        Rhino.RhinoDoc.ReplaceRhinoObject -= mark
        Rhino.Commands.Command.EndCommand -= mark
        Rhino.RhinoApp.Idle -= idle
        st["hooks"] = None
    if st["mouse"] is not None:
        st["mouse"].Enabled = False
    st.update(handles=False, labels=False, off=True)
    clear()
    _redraw()


def clear():
    """Forget everything that belongs to a model (it closes, another one opens)."""
    st = state()
    st.update(shapes=[], dims=[], hot=None, dim_hot=None, drag=None, press=None, hover=None, edit=None, preview=[], down=None,
              right=None, message=None, mouse_xy=None, mouse_view=None, hover_view=None, picked_xy=None, colors=None,
              dirty=True)


def say(text, error=False):
    """A short message in the view (and on the command line)."""
    if not text:
        return
    Rhino.RhinoApp.WriteLine("Mind Canvas: " + text)
    state()["message"] = (text, time.time() + MESSAGE_S, error)
    _redraw()


def _make_mouse():
    class _MindCanvasViewportMouse(Rhino.UI.MouseCallback):
        __namespace__ = "MindCanvasViewport"

        def OnMouseMove(self, e):
            _mod().guarded("move", e)

        def OnMouseDown(self, e):
            _mod().guarded("down", e)

        def OnMouseUp(self, e):
            _mod().guarded("up", e)

    return _MindCanvasViewportMouse()


def guarded(which, e=None):
    """A handler's work: an error in it is reported once and never reaches Rhino (safe.guard)."""
    fn = {"move": on_move, "down": on_down, "up": on_up, "draw": _draw}[which]
    return safe.guard("viewport " + which, fn, e)


def _redraw():
    doc = Rhino.RhinoDoc.ActiveDoc
    if doc is not None:
        doc.Views.Redraw()


def _busy():
    return Rhino.Commands.Command.InCommand()


# -- the selected assemblies' shapes ------------------------------------------------------------
def mark():
    state()["dirty"] = True


def refresh(doc=None):
    """Rebuild the handles of the selected assemblies (called on Idle after a selection change)."""
    from .. import library, props, timing
    from . import dims, shapes
    st = state()
    st["dirty"] = False
    doc = doc or Rhino.RhinoDoc.ActiveDoc
    out, labels = [], []
    if doc is not None and (st["handles"] or st["dims_on"]):
        ds = props.selected(doc)
        if ds:
            with timing.span("handles and dimensions", "{} selected".format(len(ds))):
                lib = library.get()
                if st["handles"]:
                    for d in ds[:MAX_SHAPES]:
                        sh = shapes.shape_of(doc, lib, d)
                        if sh is not None and (sh.handles or sh.dots):
                            out.append(sh)
                if st["dims_on"] and len(ds) == 1 and not st.get("off"):
                    labels = dims.build(doc, lib, ds[0], st["dims_mode"], _clicked_at(doc))
    st["shapes"], st["dims"] = out, labels
    st["hot"] = st["dim_hot"] = None
    return out


def _clicked_at(doc):
    """The last click as a plan point (inches): a wall with corners shows the dimensions of the segment that
    was clicked."""
    from .. import units
    down = state()["down"]
    if down is None:
        return None
    try:
        view, xy = down
        ray = _ray(view, xy)
        d = props_first(doc)
        if ray is None or d is None:
            return None
        z = d.Geometry.PointAtStart.Z
        dz = ray.Direction.Z
        if abs(dz) < 1e-9 * max(1.0, ray.Direction.Length):
            return None
        p = ray.PointAt((z - ray.From.Z) / dz)
        s = units.inch_scale(doc)
        return p.X / s, p.Y / s
    except Exception:
        return None


def props_first(doc):
    from .. import props
    ds = props.selected(doc)
    return ds[0] if ds else None


def on_idle():
    return safe.guard("viewport idle", _idle)


def _idle():
    st = state()
    if st["message"] is not None and time.time() > st["message"][1]:
        st["message"] = None
        _redraw()
    if st["drag"] is not None or st["press"] is not None:
        return
    if st["dirty"] and not _busy():
        refresh()
        _redraw()
    if st["labels"] and st["mouse_xy"] is not None and not _busy():
        if time.time() - st["moved_at"] >= REST_S and st["mouse_xy"] != st["picked_xy"]:
            st["picked_xy"] = st["mouse_xy"]
            view = st["mouse_view"]
            hov = safe.guard("viewport hover", hover_pick, view, st["mouse_xy"])
            if hov is not None or st["hover"] is not None:
                st["hover"], st["hover_view"] = hov, view
                if view is not None:
                    view.Redraw()


def hover_pick(view, xy):
    """The Shape of the assembly under a screen point (nearest to the camera), or None."""
    from .. import library
    from . import shapes
    d = driver_at(view, xy)
    if d is None or d.IsSelected(False):        # a selected one shows its handles and sizes already
        return None
    return shapes.shape_of(view.Document, library.get(), d) or _bare(view.Document, d)


def driver_at(view, xy):
    """The assembly under a screen point (nearest to the camera), or None. A wall gives way to the window or door that
    stands there. Rhino's pick leaves out what is selected, so selected walls, windows and doors are looked for by their shape."""
    from .. import library, meta, props
    from . import press
    if view is None:
        return None
    doc = view.Document
    vp = view.ActiveViewport
    x, y = xy
    pc = Rhino.Input.Custom.PickContext()
    pc.View = view
    pc.PickStyle = Rhino.Input.Custom.PickStyle.PointPick
    try:
        pc.PickMode = Rhino.Input.Custom.PickMode.Shaded if vp.DisplayMode.ShadedPipelineRequired \
            else Rhino.Input.Custom.PickMode.Wireframe
    except Exception:
        pass
    pc.SetPickTransform(vp.GetPickTransform(System.Drawing.Point(int(x), int(y))))
    ok, line = vp.GetFrustumLine(float(x), float(y))
    if ok:
        pc.PickLine = line
    pc.UpdateClippingPlanes()
    refs = doc.Objects.PickObjects(pc) or []
    cam, look = vp.CameraLocation, vp.CameraDirection
    depth = press._depth(cam, look)
    lib = library.get()
    best, shaped = None, {}
    for r in refs:
        o = r.Object()
        if o is None:
            continue
        d = props.assembly_of(doc, o)
        if d is None or d.IsDeleted:
            continue
        p = r.SelectionPoint()
        if p.IsValid:
            dist = depth(p)                         # nearest to the camera wins
        else:                                       # Rhino doesn't say where: the assembly's own shape does
            if d.Id not in shaped:
                shaped[d.Id] = _depth_of(doc, lib, d, o, line if ok else None, cam, look)
            dist = shaped[d.Id]
        if best is None or dist < best[0]:
            best = (dist, d)
    if ok:
        got = press.chosen(doc, lib, props.selected(doc)[:MAX_SHAPES], line, cam, look)
        if got is not None and (best is None or got[0] < best[0]):
            best = got
    if best is None:
        return None
    d = best[1]
    if meta.get(d, meta.TYPE) == "wall" and ok:
        d = press.unit(doc, lib, d, line, cam, look) or d
    return d


def _depth_of(doc, lib, d, o, line, cam, look):
    """How far away a picked assembly is when the pick has no point: where the mouse meets its wall, else the middle of the part."""
    from . import press
    got = press.chosen(doc, lib, [d], line, cam, look) if line is not None else None
    if got is not None:
        return got[0]
    try:
        return press._depth(cam, look)(o.Geometry.GetBoundingBox(True).Center)
    except Exception:
        return 1e30


def _bare(doc, d):
    from .. import library
    from . import shapes
    sh = shapes.Shape("other", d)
    sh.lines = shapes.label_lines(doc, library.get(), d)
    return sh


# -- screen math ----------------------------------------------------------------------------------
def tip(vp, h):
    """World point of a handle's arrow tip (ARROW_PX from its anchor on screen)."""
    return h.anchor + h.axis * (ARROW_PX / pixels_per_unit(vp, h.anchor))


def pixels_per_unit(vp, p):
    res = vp.GetWorldToScreenScale(p)
    ppu = res[1] if isinstance(res, tuple) else res
    return ppu if ppu and ppu > 1e-9 else 1.0


def visible(vp, h):
    cam = vp.CameraDirection
    L = cam.Length
    return L < 1e-12 or abs(cam * h.axis) / L < PARALLEL


def screen(vp, p):
    q = vp.WorldToClient(p)
    return q.X, q.Y


def handle_at(vp, shapes_, xy):
    """(shape, handle) whose arrow tip is nearest to the screen point (within HIT_PX), or None."""
    best = None
    for sh in shapes_:
        for h in sh.handles:
            if not visible(vp, h):
                continue
            tx, ty = screen(vp, tip(vp, h))
            dd = ((tx - xy[0]) ** 2 + (ty - xy[1]) ** 2) ** 0.5
            reach = HIT_PX
            if h.click:                         # a square button: all of it
                half = 0.5 * theme.num("size.flip_button") * state()["scale"]
                if max(abs(tx - xy[0]), abs(ty - xy[1])) <= half:
                    reach = max(reach, dd)
            if dd <= reach and (best is None or dd < best[0]):
                best = (dd, sh, h)
    return (best[1], best[2]) if best else None


def dot_at(vp, shapes_, xy):
    """(shape, dot) under the screen point, or None."""
    best = None
    for sh in shapes_:
        for q in sh.dots:
            x, y = screen(vp, q.point)
            dd = ((x - xy[0]) ** 2 + (y - xy[1]) ** 2) ** 0.5
            if dd <= DOT_PX and (best is None or dd < best[0]):
                best = (dd, sh, q)
    return (best[1], best[2]) if best else None


def axis_param(h, ray):
    """Distance (model units) along the handle's axis from its anchor to the point closest to the
    mouse ray; None when the ray runs (almost) along the axis."""
    axis = G.Line(h.anchor, h.anchor + h.axis)
    d = ray.Direction
    L = d.Length
    if L < 1e-12 or abs(d * h.axis) / L > 0.999:
        return None
    ok, a, b = Rhino.Geometry.Intersect.Intersection.LineLine(axis, ray)    # closest points (skew lines)
    return a if ok else None


def _ray(view, xy):
    ok, line = view.ActiveViewport.GetFrustumLine(float(xy[0]), float(xy[1]))
    return line if ok else None


# -- mouse ----------------------------------------------------------------------------------------
def _xy(e):
    p = e.ViewportPoint
    return (p.X, p.Y)


def on_move(e):
    st = state()
    xy = _xy(e)
    if st["press"] is not None:
        _press_move(e, st, xy)
        return
    dr = st["drag"]
    if dr is not None:
        ray = _ray(e.View, xy)
        a = axis_param(dr["handle"], ray) if ray is not None else None
        if a is not None:
            dr["drag"] = dr["handle"].at(a - dr["a0"], bool(e.ShiftKeyDown))
        dr["xy"] = xy
        e.View.Redraw()
        return
    if _busy():
        return
    if st["dims"]:
        from . import dims
        hot = dims.hit(str(e.View.ActiveViewportID), xy, st["dims"])
        if hot != st["dim_hot"]:
            st["dim_hot"] = hot
            e.View.Redraw()
    if st["handles"] and st["shapes"]:
        hit = handle_at(e.View.ActiveViewport, st["shapes"], xy) or dot_at(e.View.ActiveViewport, st["shapes"], xy)
        hot = hit[1] if hit else None
        if hot is not st["hot"]:
            st["hot"] = hot
            e.View.Redraw()
    if st["labels"]:
        old = st["mouse_xy"]
        st["mouse_xy"], st["mouse_view"] = xy, e.View
        if old is None or abs(old[0] - xy[0]) + abs(old[1] - xy[1]) > MOVE_PX:
            st["moved_at"] = time.time()
            if st["hover"] is not None and st["picked_xy"] is not None and \
                    abs(st["picked_xy"][0] - xy[0]) + abs(st["picked_xy"][1] - xy[1]) > MOVE_PX:
                st["hover"] = None
                e.View.Redraw()


def on_down(e):
    st = state()
    if _busy():
        return
    xy = _xy(e)
    if e.MouseButton == Rhino.UI.MouseButton.Right:
        st["right"] = (str(e.View.ActiveViewportID), xy, time.time())
        return
    if e.MouseButton != Rhino.UI.MouseButton.Left:
        return
    if st["dims"]:
        from . import dims
        hit = dims.hit(str(e.View.ActiveViewportID), xy, st["dims"])
        if hit is not None:
            e.Cancel = True
            view = e.View
            _later(lambda: _mod().press(view, hit[0], hit[1]))
            return
    st["down"] = (e.View, xy)
    if not st["handles"]:
        return
    hit = handle_at(e.View.ActiveViewport, st["shapes"], xy) if st["shapes"] else None
    if hit is None:
        _dot_down(e, st, xy) or _press_down(e, st, xy)
        return
    e.Cancel = True
    sh, h = hit
    ray = _ray(e.View, xy)
    a0 = axis_param(h, ray) if ray is not None else None
    st["drag"] = {"shape": sh, "handle": h, "a0": a0 if a0 is not None else 0.0, "view": e.View,
                  "xy": xy, "drag": h.at(0.0, False) if h.click else None}
    st["hover"] = None
    e.View.Redraw()


def on_up(e):
    st = state()
    if e.MouseButton == Rhino.UI.MouseButton.Right:
        _right_up(e)
        return
    if st["press"] is not None:
        _press_up(e, st)
        return
    dr = st["drag"]
    if dr is None:
        return
    e.Cancel = True
    st["drag"] = None
    drag = dr["drag"]
    if drag is not None and drag.changes:
        did = dr["shape"].driver.Id
        changes = dict(drag.changes)
        label = dr["handle"].label
        doc = e.View.Document
        _later(lambda: _mod().apply_drag(doc, did, changes, label))
    e.View.Redraw()


# -- pressing on a thing itself ---------------------------------------------------------------------
def _over_gumball(e):
    try:
        return bool(e.IsOverGumball())
    except Exception:               # before Rhino 8.8
        return False


def _hovered(st, view, xy):
    """What the hover pick already found here, so a click doesn't look twice."""
    h, at = st["hover"], st["picked_xy"]
    if h is None or at is None or st["hover_view"] is None or st["hover_view"].ActiveViewportID != view.ActiveViewportID \
            or abs(at[0] - xy[0]) + abs(at[1] - xy[1]) > MOVE_PX:
        return None
    d = view.Document.Objects.FindId(h.driver.Id)
    return None if d is None or d.IsDeleted else d


def _dot_down(e, st, xy):
    """The button goes down on an end or a corner of the selected wall."""
    from .. import library
    from . import press
    hit = dot_at(e.View.ActiveViewport, st["shapes"], xy) if st["shapes"] else None
    if hit is None:
        return False
    sh, q = hit
    doc, ray = e.View.Document, _ray(e.View, xy)
    d = doc.Objects.FindId(sh.driver.Id)
    body = press.dot(doc, library.get(), d, q.k, ray) if d is not None and ray is not None else None
    if body is None:
        return False
    e.Cancel = True
    st["press"] = {"id": d.Id, "xy": xy, "at": xy, "view": e.View, "drag": None, "body": body, "tried": True, "add": True}
    st["hover"] = None
    return True


def _press_down(e, st, xy):
    """The button goes down on a wall, window or door: this click is ours. Nothing happens until it moves or comes up."""
    from .. import library, props
    from . import press
    if e.ShiftKeyDown or e.CtrlKeyDown or _over_gumball(e):
        return
    doc = e.View.Document
    d = _hovered(st, e.View, xy) or driver_at(e.View, xy)
    if d is None or not press.takes(doc, library.get(), d):
        return
    some = props.selected(doc)
    if len(some) > 1 and any(x.Id == d.Id for x in some):
        return                      # several things move together: Rhino's own drag
    e.Cancel = True
    st["press"] = {"id": d.Id, "xy": xy, "at": xy, "view": e.View, "drag": None, "body": None, "tried": False}


def _press_move(e, st, xy):
    from .. import library
    from . import press
    p = st["press"]
    if e.View.ActiveViewportID != p["view"].ActiveViewportID:
        return
    if p["body"] is None:
        if p["tried"] or abs(p["xy"][0] - xy[0]) + abs(p["xy"][1] - xy[1]) <= MOVE_PX:
            return
        p["tried"] = True
        doc = e.View.Document
        d = doc.Objects.FindId(p["id"])
        vp = e.View.ActiveViewport
        ray = _ray(e.View, p["xy"])
        p["body"] = press.drag(doc, library.get(), d, ray, vp.CameraLocation, vp.CameraDirection) if d is not None else None
        if p["body"] is None:
            return
        st["hover"] = None
    ray = _ray(e.View, xy)
    reach = CATCH_PX / pixels_per_unit(e.View.ActiveViewport, p["body"].spot)
    got = p["body"].move(ray, bool(e.ShiftKeyDown), reach) if ray is not None else None
    if got is not None:
        p["drag"] = got
    p["at"] = xy
    e.View.Redraw()


def _press_up(e, st):
    p, st["press"] = st["press"], None
    e.Cancel = True
    doc, i, got = e.View.Document, p["id"], p["drag"]
    if got is not None and got.changes:
        changes, label = dict(got.changes), "{} {}".format(p["body"].label, p["body"].name.lower())
        _later(lambda: _mod().let_go(doc, i, changes, label))
    elif got is not None and got.blocked:
        say(got.text if got.text.endswith(".") else got.text + ", so it stayed where it was.")
    elif not p.get("add"):                      # a click on a dot changes nothing
        _later(lambda: _mod().pick(doc, i))
    e.View.Redraw()


def let_go(doc, driver_id, changes, label):
    apply_drag(doc, driver_id, changes, label)
    pick(doc, driver_id)


def pick(doc, driver_id):
    """A click on it: it is selected and nothing else."""
    from .. import selection
    selection.select(doc, [driver_id])
    state()["dirty"] = True
    doc.Views.Redraw()


def _right_up(e):
    """A right click (not a drag, which turns the view) on an assembly opens its actions."""
    st = state()
    r, st["right"] = st["right"], None
    xy = _xy(e)
    if r is None or _busy() or not st["menu"] or r[0] != str(e.View.ActiveViewportID) \
            or abs(r[1][0] - xy[0]) + abs(r[1][1] - xy[1]) > MOVE_PX or time.time() - r[2] > 0.6:
        return
    from .. import props, selection
    doc = e.View.Document
    hov = driver_at(e.View, xy)
    if hov is None:
        return                      # empty space: Rhino's own right click
    e.Cancel = True
    did = hov.Id
    picked = any(d.Id == did for d in props.selected(doc))

    def show():
        from ..eto import menu
        if not picked:
            selection.select(doc, [did])
            doc.Views.Redraw()
        menu.popup(doc)
    _later(show)


def keep(doc, driver_id):
    """The click on a number may have reached Rhino too and dropped the selection: take it back."""
    from .. import props, selection
    if not any(d.Id == driver_id for d in props.selected(doc)):
        selection.select(doc, [driver_id])


def press(view, label, what):
    """A click on a dimension: type a distance, or switch its lock."""
    from .. import library
    from . import dims
    doc = view.Document
    keep(doc, label.driver_id)
    if what == "lock":
        try:
            say(dims.toggle_lock(doc, library.get(), label))
        except Exception as ex:
            say(str(ex), True)
        state()["dirty"] = True
        return
    if label.locked:
        say("That distance is locked. Click its lock to free it first.")
        return
    if label.stuck:
        say(label.stuck)
        return
    from ..eto import dimbox
    dimbox.open_at_mouse(doc, view, label)


def _later(fn):
    def _once(sender, e):
        Rhino.RhinoApp.Idle -= _once
        try:
            fn()
        except Exception as ex:
            print("Mind Canvas: {}".format(ex))
    Rhino.RhinoApp.Idle += _once


# -- applying a drag ------------------------------------------------------------------------------
def _differs(a, b):
    from .. import units
    if isinstance(b, bool) or isinstance(a, bool):
        return bool(a) != bool(b)
    try:
        return abs(units.parse_length(a) - units.parse_length(b)) > 1.0 / 128
    except Exception:
        return a != b


def apply_drag(doc, driver_id, changes, label):
    """apply() for the mouse: a failure is a message, and the assembly stays as it was."""
    try:
        return apply(doc, driver_id, changes, label)
    except Exception as ex:
        say(str(ex), True)
        state()["dirty"] = True
        return None


def _stretch(doc, lib, d, changes, label):
    """A wall dragged longer or shorter at one end."""
    from .. import runs, selection, wallnet
    if abs(changes["by"]) < 1.0 / 128:
        return None
    rs = wallnet.apply(doc, lib, runs.stretch(wallnet.net(doc, lib), d.Id, changes["end"], changes["by"]), label)
    selection.select(doc, [d.Id], add=True)
    state()["dirty"] = True
    doc.Views.Redraw()
    return rs[0] if rs else None


def _reshape(doc, lib, d, changes, label):
    """A wall dragged by its body, an end or a corner."""
    from .. import selection, wallnet
    t0 = time.time()
    if "curve" in changes:
        rs, notes = [wallnet.recurve(doc, lib, d, changes["curve"], label)], []
    else:
        rs, notes = wallnet.apply(doc, lib, changes["move"], label), changes["move"].notes
    selection.select(doc, [d.Id], add=True)
    state()["dirty"] = True
    doc.Views.Redraw()
    Rhino.RhinoApp.WriteLine("Mind Canvas: {} ({:.2f}s)".format(label, time.time() - t0))
    for w in notes + [w for r in rs for w in r.warnings]:
        Rhino.RhinoApp.WriteLine("  warning: " + w)
    return rs[0] if rs else None


def apply(doc, driver_id, changes, label="Drag", snap=None):
    """Apply a drag's changes to one driver (one undo step) and keep it selected. Returns the
    BuildResult, or None when nothing changed."""
    from .. import engine, library, meta, props, safe, selection, timing, units
    from ..openings import core
    lib = library.get()
    d = doc.Objects.FindId(driver_id)
    if d is None or d.IsDeleted:
        return None
    if "end" in changes:
        return _stretch(doc, lib, d, changes, label)
    if "move" in changes or "curve" in changes:
        return _reshape(doc, lib, d, changes, label)
    cur = props.settings(lib, d)
    cur.update(meta.params(d))
    todo = dict((k, v) for k, v in changes.items() if _differs(cur.get(k), v))
    if not todo:
        return None
    if snap is None:
        snap = state()["snap"]
    t0 = time.time()
    with safe.edit(doc, "Mind Canvas: " + label, props.watched(doc, [d]), lib), timing.span("drag edit", label):
        if meta.get(d, meta.TYPE) == "opening":
            host = core.host_of(doc, d)
            if snap and host is not None and any(k in props.SNAP_KEYS for k in todo):
                full = dict((k, units.parse_length(cur[k])) for k in ("width", "height", "sill"))
                full.update((k, v) for k, v in todo.items() if k in full)
                out, delta = engine.snap_to_coursing(doc, host, meta.get(d, meta.ASSEMBLY), full, lib)
                if delta:
                    for k in ("height", "sill"):
                        if out.get(k) != full.get(k):
                            todo[k] = out[k]
            r = engine.update_opening(doc, d, todo, lib=lib)
        else:
            r = engine.update_params(doc, d, todo, lib)
    selection.select(doc, [driver_id], add=True)
    st = state()
    st["dirty"] = True
    doc.Views.Redraw()
    Rhino.RhinoApp.WriteLine("Mind Canvas: {} -> {} ({:.2f}s)".format(
        label, ", ".join(k if isinstance(v, (list, dict)) else "{} {}".format(k, v) for k, v in sorted(todo.items())), time.time() - t0))
    for w in getattr(r, "warnings", []) or []:
        Rhino.RhinoApp.WriteLine("  warning: " + w)
    return r


# -- drawing --------------------------------------------------------------------------------------
def _polys(disp, polys, rgb, width, a=255):
    col = _c(rgb, a)
    for p in polys:
        if len(p) >= 2:
            disp.DrawPolyline(p, col, int(round(width)))


def _tag(disp, lines, x, y, vp=None):
    """A dark label near screen (x, y): below right of it, kept inside the viewport."""
    if not lines:
        return
    from . import dims
    scale = state()["scale"]
    px = int(round(theme.num("type.style.note.px") * scale))
    font, strong = theme.view_font(False), theme.view_font(True)
    widths = [dims.measure(disp, ln, px, strong if i == 0 else font) for i, ln in enumerate(lines)]
    pad, gap = theme.num("canvas.message_label.side_padding") * scale, 5 * scale
    W, H = max(widths) + 2 * pad, len(lines) * px + gap * (len(lines) - 1) + 1.4 * pad
    if vp is not None:
        size = vp.Size
        if x + W > size.Width - 4:
            x = max(4, x - W - 36)             # to the left of the cursor
        if y + H > size.Height - 4:
            y = max(4, y - H - 28)             # above it
        x, y = max(4, x), max(4, y)
    dims._plate(disp, (x, y, W, H), theme.num("radius.small") * scale, theme.rgb("canvas.message_label.line"), 1.0,
                theme.rgb("canvas.message_label.fill"))
    ink = _c(theme.rgb("canvas.message_label.text"))
    yy = y + 0.7 * pad + 0.5 * px
    for i, (ln, w) in enumerate(zip(lines, widths)):
        disp.Draw2dText(ln, ink, G.Point2d(x + pad + 0.5 * w, yy), True, px, strong if i == 0 else font)
        yy += px + gap


_flips = {}


def _flip_picture(state_, icon, size, scale):
    """The flip button's fading square with its icon, made once per state and screen scale."""
    k = (state_, icon, size, scale)
    if k not in _flips:
        D = System.Drawing
        f = theme.face("control.flip." + state_, size, size)
        n = int(round(size * scale))
        b = D.Bitmap(n, n, D.Imaging.PixelFormat.Format32bppArgb)
        g = D.Graphics.FromImage(b)
        try:
            g.SmoothingMode = D.Drawing2D.SmoothingMode.AntiAlias
            g.ScaleTransform(float(scale), float(scale))
            br, c = D.SolidBrush(_c(f.rgb)), 0.5 * size
            g.FillRectangle(br, float(c - f.solid[0]), float(c - f.solid[1]), float(2 * f.solid[0]), float(2 * f.solid[1]))
            for x, y, r in f.dots:
                g.FillEllipse(br, float(c + x - r), float(c + y - r), float(2 * r), float(2 * r))
            px = theme.num("icon.size.control")
            q = px / 24.0
            p = D.Pen(_c(theme.rgb("control.flip.{}.text".format(state_))), float(theme.num("icon.stroke")))
            for st in theme.icon(icon):
                g.DrawLines(p, System.Array[D.PointF]([D.PointF(float(c - 0.5 * px + x * q), float(c - 0.5 * px + y * q)) for x, y in st]))
        finally:
            g.Dispose()
        _flips[k] = Rhino.Display.DisplayBitmap(b)
    return _flips[k]


def _flip_button(disp, vp, h, hot):
    """A click handle: a square button where its arrow would end. False when it can't be drawn as a picture."""
    try:
        size, scale = theme.num("size.flip_button"), state()["scale"]
        x, y = screen(vp, tip(vp, h))
        ax, ay = screen(vp, h.anchor)
        pic = _flip_picture("hover" if hot else "normal", "flip_across" if abs(x - ax) > abs(y - ay) else "flip_up_down", size, scale)
        disp.DrawBitmap(pic, int(x - 0.5 * size * scale), int(y - 0.5 * size * scale))
        return True
    except Exception as ex:
        if not state().get("no_pictures"):
            state()["no_pictures"] = True
            print("Mind Canvas flip button: {}".format(ex))
        return False


def _arrow(disp, vp, h, rgb, hot):
    if h.click and not state().get("no_pictures") and _flip_button(disp, vp, h, hot):
        return
    t = tip(vp, h)
    col = _c(rgb)
    head = 16.0 if hot else 12.0
    width = int(theme.num("canvas.handle_arrow.hot_width" if hot else "canvas.handle_arrow.width"))
    disp.DrawLine(h.anchor, t, col, width)
    disp.DrawArrowHead(t, h.axis, col, head, 0.0)
    if h.key == "move":          # slides both ways
        back = h.anchor - (t - h.anchor)
        disp.DrawLine(h.anchor, back, col, width)
        disp.DrawArrowHead(back, -h.axis, col, head, 0.0)
    disp.DrawPoint(h.anchor, Rhino.Display.PointStyle.RoundSimple, 6 if hot else 4, col)


def _dot(disp, p, rgb, hot):
    r = 7 if hot else 5
    disp.DrawPoint(p, Rhino.Display.PointStyle.RoundSimple, r + 2, _c(colors()["halo"]))
    disp.DrawPoint(p, Rhino.Display.PointStyle.RoundSimple, r, _c(rgb))


def on_draw(e):
    guarded("draw", e)


def _draw(e):
    st = state()
    disp = e.Display
    if disp.IsPrinting or disp.IsInViewCapture and not st.get("capture"):
        return                      # screenshots, prints and MCDrawing show the model only
    vp = e.Viewport
    scale = st["scale"] = float(disp.DpiScale or 1.0)
    c = colors()
    _messages(disp, vp, scale)
    dr = st["drag"]
    if dr is not None:
        if dr["view"].ActiveViewportID != vp.Id:
            return
        h = dr["handle"]
        _arrow(disp, vp, h, c["selected"], True)
        drag = dr["drag"]
        if drag is not None:
            _polys(disp, drag.ghost, c["selected"], theme.num("canvas.preview.width"))
            x, y = dr["xy"]
            _tag(disp, [drag.text], x + 18, y + 14, vp)
        return
    p = st["press"]
    if p is not None and p["drag"] is not None:
        if p["view"].ActiveViewportID == vp.Id:
            got = p["drag"]
            _polys(disp, got.ghost, c["structure"] if got.blocked else c["selected"], theme.num("canvas.preview.width"))
            _tag(disp, [got.text], p["at"][0] + 18, p["at"][1] + 14, vp)
        return
    if _busy():
        return
    if st["preview"]:
        _polys(disp, st["preview"], c["selected"], theme.num("canvas.preview.width"))
    if st["dims"]:
        from . import dims
        dims.draw(disp, vp, st["dims"], c, scale, st["dim_hot"], st["edit"])
    if st["handles"] and st["edit"] is None:
        for sh in st["shapes"]:
            for h in sh.handles:
                if visible(vp, h):
                    _arrow(disp, vp, h, c["selected"], h is st["hot"])
            for q in sh.dots:
                _dot(disp, q.point, c["selected"], q is st["hot"])
        if st["hot"] is not None and st["mouse_xy"] is not None and st["mouse_view"] is not None \
                and st["mouse_view"].ActiveViewportID == vp.Id:
            x, y = st["mouse_xy"]
            _tag(disp, [st["hot"].label + (" (click)" if getattr(st["hot"], "click", False) else " (drag)")], x + 18, y + 14, vp)
    hov = st["hover"]
    if st["labels"] and hov is not None and st["dim_hot"] is None and st["hover_view"] is not None \
            and st["hover_view"].ActiveViewportID == vp.Id and st["mouse_xy"] is not None:
        _polys(disp, hov.outline, c["measure"], theme.num("canvas.hover.width"))
        x, y = st["picked_xy"] or st["mouse_xy"]
        _tag(disp, hov.lines, x + 18, y + 14, vp)


def _messages(disp, vp, scale):
    """In the active view: which tool is on, and what just happened."""
    st = state()
    from .. import launch, uicommands
    doc = Rhino.RhinoDoc.ActiveDoc
    tool = launch.tool()
    if tool is None and st["message"] is None or doc is None or doc.Views.ActiveView is None \
            or doc.Views.ActiveView.ActiveViewportID != vp.Id:
        return
    from . import dims
    size, y = (vp.Size.Width, vp.Size.Height), None
    if tool is not None:
        c = uicommands.find(tool)
        y = dims.message(disp, "{}{}. Esc stops.".format(c.name if c else uicommands.label(tool),
                                                         launch.detail()), size, scale)
    if st["message"] is not None and time.time() <= st["message"][1]:
        dims.message(disp, st["message"][0], size, scale, y, st["message"][2])
