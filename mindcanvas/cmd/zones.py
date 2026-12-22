"""MCZones (WZ): give walls a base of another wall type, like stone under siding.

With walls selected they get it at once. Else click walls, in any view, plan too: each gets the base with the style and the
height that the panel shows. A wall that has one gets that style and height; steps in its line stay. Undo takes back the last
one. The walls stay selected, and the panel shows their parts: everything else is done there (eto/zonerows.py) or by dragging the
lines in the view (viewport/shapes.py).
"""

import scriptcontext

from .. import ask, launch, library, meta, safe, units
from ..viewport import ghost
from ..zones import edit, model
from . import pick, ui

G = ghost.G
RI = ask
NEAR_PX = 8                             # a click this close to a wall in plan still means that wall
FLAT = 0.94                             # looking down at more than this (cosine): the plan decides


def fmt(v):
    return units.format_inches(v)


def shown(doc, d):
    """Can this wall be seen? Its own line never is, so its parts decide."""
    return d.Visible or any(o.Visible for o in meta.parts_of(doc, d.Id))


class Walls(object):
    """The walls of the model, to point at: from above anywhere on the wall, else on its faces."""

    def __init__(self, doc, lib):
        self.doc, self.lib, self.rows, self.bad, self.faces = doc, lib, {}, 0, {}
        for d in meta.all_drivers(doc, "wall"):
            if not d.IsDeleted and shown(doc, d):
                self._read(d)

    def _read(self, d):
        try:
            self.rows[str(d.Id)] = edit.Wall(self.doc, self.lib, d)
        except Exception as ex:
            self.bad += 1
            print("Mind Canvas: a wall can't be read ({})".format(ex))

    def changed(self, ids):
        """These have other parts now (where they stand and how high they are stays)."""
        for i in ids:
            self.rows.pop(i, None)
            d = self.doc.Objects.FindId(safe._guid(i))
            if d is not None and not d.IsDeleted:
                self._read(d)

    def under(self, vp, xy):
        """The edit.Wall under a point of the screen, or None."""
        ok, ray = vp.GetFrustumLine(float(xy[0]), float(xy[1]))
        if not ok:
            return None
        d = ray.Direction
        if abs(d.Z) > FLAT * d.Length:
            return self._from_above(vp, ray)
        for i, w in self.rows.items():
            if i not in self.faces:
                try:
                    self.faces[i] = ghost.Target(self.doc, self.lib, w.driver)
                except Exception as ex:
                    self.faces[i] = None
                    print("Mind Canvas: the faces of a wall can't be read ({})".format(ex))
        got = ghost.hit(self.doc, [t for i, t in self.faces.items() if t is not None and i in self.rows], vp, xy)
        return None if got is None else self.rows[str(got[0].driver.Id)]

    def _from_above(self, vp, ray):
        """Two storeys lie over each other in plan: the one on the construction plane is meant, else the upper one."""
        best = None
        try:
            level = vp.ConstructionPlane().OriginZ
        except Exception:
            level = 0.0
        for w in self.rows.values():
            p = ray.From + ray.Direction * ((w.base - ray.From.Z) / ray.Direction.Z)
            crv = w.info.curve
            ok, u = crv.ClosestPoint(G.Point3d(p.X, p.Y, crv.PointAtStart.Z))
            if not ok:
                continue
            q, v = crv.PointAt(u), crv.TangentAt(u)
            dx, dy = p.X - q.X, p.Y - q.Y
            side, out = v.X * dy - v.Y * dx, (dx * dx + dy * dy) ** 0.5     # + = the outside; out: how far off the line
            lo, hi = w.info.y_int, w.outer()
            along = max(0.0, out * out - side * side) ** 0.5                # past an end of the wall
            miss = max(lo - side, side - hi, along, 0.0)
            on = w.base - 1e-6 <= level < w.base + w.info.height
            key = (miss, not on, -w.base)
            if miss <= NEAR_PX / _pixels(vp, q) and (best is None or key < best[0]):
                best = (key, w)
        return best[1] if best else None


def _pixels(vp, p):
    r = vp.GetWorldToScreenScale(p)
    r = r[1] if isinstance(r, tuple) else r
    return r if r and r > 1e-9 else 1.0


class Preview(object):
    """The base the wall under the mouse would get."""

    def __init__(self, session):
        self.s, self.wall, self.xy, self.plan, self.look = session, None, None, None, None

    def on_mouse_move(self, sender, e):
        try:
            p = e.WindowPoint
            self.xy = (p.X, p.Y)
            self.wall = self.s.walls.under(e.Viewport, self.xy)
        except Exception as ex:
            self.wall = None
            self.s.trouble(ex)

    def planned(self):
        """(polylines, text) for the wall under the mouse."""
        w, s = self.wall, self.s
        key = (w.id, s.style, s.height)
        if self.plan is None or self.plan[0] != key:
            try:
                raw = edit.based(w, s.style, s.height)
                got = w.drawn(raw) + w.foot(), ["{} up to {}".format(s.style, fmt(s.height)), "Click to add it" if not w.raw else "Click to change its base"]
            except model.ZoneError as ex:
                got = w.foot(), [str(ex)]
            self.plan = (key, got)
        return self.plan[1]

    def on_draw(self, sender, e):
        try:
            if self.wall is None:
                return
            if self.look is None:
                from ..finishes import preview
                self.look = preview.colors()
            line, halo, width, wider = self.look
            paths, text = self.planned()
            for col, wd in ((halo, width + wider), (line, width + 1)):
                if col is None:
                    continue
                for p in paths:
                    for a, b in zip(p, p[1:]):
                        e.Display.DrawLine(a, b, col, wd)
            if self.xy is not None:
                ghost._tag(e.Display, e.Viewport, text, self.xy)
        except Exception as ex:
            self.s.trouble(ex)


class Session(object):
    def __init__(self):
        self.doc, self.lib = ui.doc(), library.get()
        self.style, self.height = edit.last(self.lib)
        self.undo, self.ids = [], []            # what each step changed: [(id, params)]; the walls worked on
        self.note = self.walls = None
        self.faults = set()

    # -- saying it where it is seen
    def tell(self, text, error=False):
        """In the view, in the panel and in the command line."""
        from ..viewport import overlay
        self.note = text
        overlay.say(text, error)

    def trouble(self, ex):
        """Something went wrong while the mouse moved: said once."""
        if str(ex) not in self.faults:
            self.faults.add(str(ex))
            self.tell("This wall can't be read: {}".format(ex), True)

    # -- the work
    def give(self, walls):
        """The base for these walls, as one step."""
        before = [(w.id, dict(w.params)) for w in walls]
        try:
            rs = edit.commit_all(walls, lambda w: edit.based(w, self.style, self.height), "wall base")
        except (model.ZoneError, safe.EditFailed) as ex:
            self.tell(str(ex), True)
            return False
        if self.walls is not None:
            self.walls.changed([w.id for w in walls])
        self.ids += [w.id for w in walls if w.id not in self.ids]
        edit.remember(self.style, self.height)
        if not rs:
            self.tell("It has that base already.")
            return True
        self.undo.append(before)
        warn = [m for r in rs for m in r.warnings]
        self.tell("{} up to {}.{}".format(self.style, fmt(self.height), " " + warn[0] if warn else ""))
        for m in warn[1:]:
            ui.say("  note: " + m)
        self.doc.Views.Redraw()
        return True

    def take_back(self):
        if not self.undo:
            return
        from .. import engine
        todo = [(self.doc.Objects.FindId(safe._guid(i)), prm) for i, prm in self.undo.pop()]
        todo = [(d, prm) for d, prm in todo if d is not None and not d.IsDeleted]
        try:
            with safe.edit(self.doc, "Mind Canvas: take back", [d.Id for d, _ in todo], self.lib):
                for d, prm in todo:
                    engine.rebuild_as(self.doc, d, meta.get(d, meta.ASSEMBLY), prm, self.lib)
        except safe.EditFailed as ex:
            self.tell(str(ex), True)
            return
        if self.walls is not None:
            self.walls.changed([str(d.Id) for d, _ in todo])
        self.tell("Taken back.")
        self.doc.Views.Redraw()

    def finish(self):
        """The walls stay selected, so the panel shows their parts."""
        if not self.ids:
            return ui.Result.Nothing
        pick.keep(self.doc, [safe._guid(i) for i in self.ids])
        launch.later(show_parts)
        return ui.Result.Success

    def run(self):
        if self.style is None:
            self.tell("There are no wall styles in the library.", True)
            return ui.Result.Failure
        ds = [d for d in pick.props.selected(self.doc) if meta.get(d, meta.TYPE) == "wall"]
        if ds:
            walls = [edit.Wall(self.doc, self.lib, d) for d in ds]
            plain = [w for w in walls if not w.raw]
            self.ids = [w.id for w in walls]
            if plain:
                self.style = edit.usual_style(self.lib, self.style, set(w.style for w in plain)) or self.style
                self.give(plain)
            else:
                self.tell("The parts of this wall are in the panel." if len(ds) == 1 else "The parts of these walls are in the panel.")
            return self.finish()
        self.walls = Walls(self.doc, self.lib)
        if not self.walls.rows:
            self.tell("{} walls can't be read. Run MCUpdate and try again.".format(self.walls.bad) if self.walls.bad
                      else "There are no walls to click yet. Draw one first (W).", True)
            return ui.Result.Nothing
        p = Preview(self)
        while True:
            gp = launch.stoppable(RI.Custom.GetPoint())
            gp.SetCommandPrompt("Click walls to give them a base (Enter to finish)")
            gp.AcceptNothing(True)
            gp.AcceptString(True)
            gp.PermitObjectSnap(False)
            gp.MouseMove += p.on_mouse_move
            gp.DynamicDraw += p.on_draw
            i_h = ui.add_option_text(gp, "Height", fmt(self.height), label="Up to", check=edit.typed_height)
            i_s = ui.add_option_style(gp, self.lib, "wall", self.style)
            if self.undo:
                gp.AcceptUndo(True)
            gp.Note(self.note or "Works in every view. Drag its line afterwards, or change the parts here.")
            res = gp.Get()
            if res == RI.GetResult.Undo:
                self.take_back()
            elif res == RI.GetResult.String:
                self.set_height(gp.StringResult())
            elif res == RI.GetResult.Option:
                if gp.OptionIndex() == i_s:
                    self.style = self.lib.assemblies("wall")[gp.Option().CurrentListOptionIndex]
                elif gp.OptionIndex() == i_h:
                    self.set_height(ui.option_text(gp))
                edit.remember(self.style, self.height)
            elif res == RI.GetResult.Point:
                q = gp.Point2d()
                w = self.walls.under(gp.View().ActiveViewport, (q.X, q.Y))
                if w is None:
                    self.tell("There is no wall there. Click on a wall.", True)
                elif self.give([w]):
                    p.wall = p.plan = None              # as it was: read again when the mouse moves
            else:
                break
        return self.finish()

    def set_height(self, text):
        try:
            self.height = edit.typed_height(text)
        except ValueError as ex:
            self.tell(str(ex), True)


def show_parts():
    """The panel, at the parts of the selected walls."""
    try:
        from ..eto import workspace
        workspace.open_panel("properties")
    except ImportError:                 # no windows here
        pass


def run():
    return Session().run()
