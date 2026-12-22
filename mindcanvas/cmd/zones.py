"""MCZones (WZ): several wall types in one wall, with lines between them that can step.

Click a wall at the height where one wall type stops and another starts, or type the height (2', 2'-6", 30"). The
part under the line gets the active lower style; the part above it stays what the wall was. A click on a line that
is there moves it. Options:

    LowerStyle     the style the next click puts below the line        At       type a height instead of clicking
    Step           move a stretch of a line up or down: two places along the wall, then the height
    Level          make a line level again
    PartStyle      another style for the part you click
    Joint          what finishes the next lines: Ledge, ShadowGap, None        LineJoint   the same for a line that is there
    Shift          move a part out (+) or in (-)
    WindowIn       a window that crosses a line sits in the part above or below it
    Remove         take a line away; the part above it reaches down
    SaveStyle      save the wall's parts as one wall style
    Undo           take back the last change
"""

import scriptcontext

from .. import ask, launch, library, meta, safe, units
from ..viewport import ghost
from ..zones import edit, model
from . import pick, ui

RI = ask
STICKY = "mindcanvas.zones.style"
JOINTS = ("Ledge", "ShadowGap", "None")
JOINT_KEYS = ("ledge", "gap", "none")
FIRST = ("Ext - Limestone Veneer / 2x6 Wood", "Ext - Rammed Earth, 18\" Solid")


def fmt(v):
    return units.format_inches(v)


def lower_style(lib):
    names = lib.assemblies("wall")
    n = scriptcontext.sticky.get(STICKY)
    if n in names:
        return n
    return next((x for x in FIRST if x in names), names[0] if names else None)


def typed_check(text):
    if text:
        try:
            units.parse_typed(text)
        except ValueError:
            raise ValueError("'{}' is not a height. Try 2', 2'-6\" or 30\".".format(text))


def typed_height(text):
    try:
        return units.parse_typed(text)
    except ValueError:
        raise model.ZoneError("'{}' is not a height. Try 2', 2'-6\" or 30\".".format(text))


class Preview(object):
    """The zone lines of the wall under the mouse and the one a click would make."""

    def __init__(self, session):
        self.s = session
        self.at = None              # (Wall, station, height, line index or None)
        self.xy = None
        self.look = None
        self.mode = "split"         # split | line | part | height
        self.walls = {}

    def refresh(self):
        self.walls = {}
        self.at = None
        self.tgts = ghost.targets(self.s.doc, self.s.lib, ("wall",))

    def wall(self, driver):
        k = str(driver.Id)
        if k not in self.walls:
            self.walls[k] = edit.Wall(self.s.doc, self.s.lib, self.s.doc.Objects.FindId(driver.Id))
        return self.walls[k]

    def pick(self, vp, xy, fine=False):
        hit = ghost.hit(self.s.doc, self.tgts, vp, xy)
        if hit is None:
            return None
        w = self.wall(hit[0].driver)
        st, h = w.station(hit[1]), w.height_of(hit[1])
        return w, w.snap_station(st, fine), h, w.line_at(st, h)

    def on_mouse_move(self, sender, e):
        try:
            p = e.WindowPoint
            self.xy = (p.X, p.Y)
            self.at = self.pick(e.Viewport, self.xy)
        except Exception as ex:
            self.at = None
            print("Mind Canvas wall zones: {}".format(ex))

    def planned(self):
        """(lines as they will be, the text beside the mouse)."""
        w, st, h, line = self.at
        if self.mode == "part":
            i = w.part_at(st, h)
            return w.drawn(), [w.name(i), "part {} of {}".format(i + 1, len(w.raw) + 1)]
        if self.mode == "line" or line is not None:
            i = line if line is not None else 0
            if not w.raw:
                return [], ["This wall has one style"]
            return w.drawn(), ["Line at " + fmt(w.heights(st)[i]), "{} below, {} above".format(w.name(i), w.name(i + 1))]
        v = w.snap_height(h, st, style=self.s.style)
        try:
            raw, i = model.add(w.raw, self.s.style, v, w.height, st)
        except model.ZoneError as ex:
            return w.drawn(), [str(ex)]
        return w.drawn(raw), [fmt(v), "{} below".format(self.s.style), "{} above".format(w.name(w.part_at(st, v)))]

    def on_draw(self, sender, e):
        try:
            if self.at is None:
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
            print("Mind Canvas wall zones: {}".format(ex))


class Session(object):
    def __init__(self):
        self.doc, self.lib = ui.doc(), library.get()
        self.style = lower_style(self.lib)
        self.joint = "ledge"
        self.undo = []
        self.edits = 0
        self.p = Preview(self)
        self.p.refresh()
        self.last = None               # id of the wall worked on: typed heights are for it

    # -- helpers ---------------------------------------------------------------------------------------
    def done(self, w, r, what):
        self.last = w.id
        self.p.refresh()
        self.doc.Views.Redraw()
        if r is None:
            ui.say("Nothing to change.")
            return
        self.edits += 1
        ui.say("{} in {:.2f}s.".format(what, r.seconds))
        for m in r.warnings:
            ui.say("  note: " + m)

    def commit(self, w, raw, what, label="wall zones"):
        before = (w.id, w.style, dict(w.params))
        r = edit.commit(w, raw, label)
        if r is not None:
            self.undo.append(before)
        self.done(w, r, what)

    def attempt(self, fn, *args):
        try:
            return fn(*args)
        except (model.ZoneError, safe.EditFailed) as ex:
            ui.say(str(ex))
            self.p.refresh()
        return None

    def current(self):
        """The wall a typed value is for: the one last worked on, else the one under the mouse."""
        if self.last:
            d = self.doc.Objects.FindId(safe._guid(self.last))
            if d is not None and not d.IsDeleted:
                return edit.Wall(self.doc, self.lib, d)
        return self.p.at[0] if self.p.at else None

    def getter(self, prompt, text=True):
        gp = launch.stoppable(RI.Custom.GetPoint())
        gp.SetCommandPrompt(prompt)
        gp.AcceptNothing(True)
        gp.PermitObjectSnap(False)
        if text:
            gp.AcceptString(True)
        gp.MouseMove += self.p.on_mouse_move
        gp.DynamicDraw += self.p.on_draw
        return gp

    def hit(self, gp):
        w = gp.Point2d()
        return self.p.pick(gp.View().ActiveViewport, (w.X, w.Y)) or self.p.at

    def ask(self, prompt, mode="part", text=False):
        """A click on a wall: (Wall, station, height, line), or a typed string; None = Enter / Esc."""
        self.p.mode = mode
        try:
            while True:
                gp = self.getter(prompt, text)
                res = gp.Get()
                if res == RI.GetResult.String:
                    return gp.StringResult()
                if res != RI.GetResult.Point:
                    return None
                h = self.hit(gp)
                if h is not None:
                    return h
                ui.say("Click on a wall.")
        finally:
            self.p.mode = "split"

    def ask_line(self, prompt):
        """(Wall, station, line index): a click on or near a line; with one line in the wall any click will do."""
        while True:
            h = self.ask(prompt, "line")
            if h is None:
                return None
            w, st, z, i = h
            if not w.raw:
                ui.say("That wall has one style. Click it to split it first.")
                continue
            if i is None:
                i = min(range(len(w.raw)), key=lambda k: abs(w.heights(st)[k] - z))
            return w, st, i

    def ask_height(self, prompt, w, i, st=None):
        """A height in inches for a line of wall w: typed, or clicked on any wall."""
        a = self.ask(prompt, "part", True)
        if a is None:
            return None
        if isinstance(a, str):
            return typed_height(a)
        return w.snap_height((a[0].base - w.base) / w.s + a[2], st, style=w.name(i))

    # -- the edits -----------------------------------------------------------------------------------------
    def split(self, w, st, h):
        if h < model.MIN_ZONE:
            raise model.ZoneError("Click higher up on the wall in a 3D view or an elevation, or type a height such as 2'.")
        raw, i = model.add(w.raw, self.style, h, w.height, st, joint=self.joint,
                           align="exterior" if self.joint == "gap" else "interior")
        self.commit(w, raw, "'{}' up to {}".format(self.style, fmt(h)), "split wall by height")

    def move(self, w, st, i):
        h = self.ask_height("New height of the line (click or type, Enter to leave it)", w, i, st)
        if h is not None:
            raw = model.move(w.raw, i, st, h, w.length, w.height, all_=True)
            self.commit(w, raw, "Line moved to {}".format(fmt(h)), "move wall zone line")

    def step(self):
        q = self.ask_line("Click the line where the step starts")
        if q is None:
            return
        w, a, i = q
        r = self.ask("Click where the step ends", "part")
        if r is None:
            return
        if r[0].id != w.id:
            raise model.ZoneError("Both places have to be on the same wall.")
        b = r[1]
        h = self.ask_height("Height of the line between them (click or type)", w, i, 0.5 * (a + b))
        if h is not None:
            raw = model.step(w.raw, i, a, b, h, w.length, w.height)
            self.commit(w, raw, "Stepped to {}".format(fmt(h)), "step wall zone line")

    def level(self):
        q = self.ask_line("Click the line to make level, at the height it should keep")
        if q is not None:
            w, st, i = q
            h = w.heights(st)[i]
            raw = model.step(w.raw, i, 0.0, w.length, h, w.length, w.height)
            self.commit(w, raw, "Level at {}".format(fmt(h)), "level wall zone line")

    def part_style(self):
        q = self.ask("Click the part to give another style")
        if q is None:
            return
        w, st, h, _ = q
        i = w.part_at(st, h)
        n = ui.pick_from_list("Mind Canvas - Wall zones", "Style of this part", self.lib.assemblies("wall"), w.name(i))
        if not n or n == w.name(i):
            return
        if i < len(w.raw):
            self.commit(w, model.change(w.raw, i, style=n), "Now '{}'".format(n), "wall zone style")
        else:
            self.undo.append((w.id, w.style, dict(w.params)))
            from .. import styles
            keep = {"zones": w.raw} if w.raw and w.params.get("zones") is None else {}
            if keep:
                edit.change(w, keep, "wall zone style")
            rs = styles.assign(self.doc, self.lib, [self.doc.Objects.FindId(w.driver.Id)], n)
            self.done(w, rs[0] if rs else None, "Now '{}'".format(n))

    def line_joint(self):
        k = ask.pick("What finishes the line", JOINTS, JOINTS[JOINT_KEYS.index(self.joint)], labels=[ask.words(j) for j in JOINTS])
        if k is None:
            return
        q = self.ask_line("Click the line to finish with {}".format(ask.words(JOINTS[k]).lower()))
        if q is not None:
            w, st, i = q
            self.commit(w, model.change(w.raw, i, joint=JOINT_KEYS[k]), "Joint: " + ask.words(JOINTS[k]).lower(), "wall zone joint")

    def shift(self):
        q = self.ask("Click the part to move out or in")
        if q is None:
            return
        w, st, h, _ = q
        i = w.part_at(st, h)
        if i >= len(w.raw):
            raise model.ZoneError("The wall's own part stays on its line. Shift the part next to it, or use Location line in the panel.")
        now = fmt(units.parse_length(w.raw[i].get("shift", 0) or 0))
        t = ask.text("How many inches out (+) or in (-)", now)
        if t is None or t == now:
            return
        try:
            v = (-1.0 if t.startswith("-") else 1.0) * units.parse_length(t.lstrip("+-"))
        except (ValueError, ZeroDivisionError):
            raise model.ZoneError("'{}' is not a distance. Try 2, 1-1/2 or -3 (inches).".format(t))
        if abs(v) > 48:
            raise model.ZoneError("A part moves up to 4' out or in.")
        self.commit(w, model.change(w.raw, i, shift=v or None), "Shifted {}".format(fmt(v)), "shift wall zone")

    def window_in(self):
        o = pick.one(self.doc, "Click a window or door that crosses a zone line", ("opening",))
        if o is None:
            return
        from ..openings import core
        host = core.host_of(self.doc, o)
        if host is None or meta.get(host, meta.TYPE) != "wall":
            return
        w = edit.Wall(self.doc, self.lib, host)
        lower = str(meta.params(o).get("zone", "")).lower() != "lower"
        edit.lead(w, o, lower)
        self.edits += 1
        self.p.refresh()
        ui.say("Its frame now lines up with the {} part. Run WindowIn again for the other one.".format("lower" if lower else "upper"))

    def remove(self):
        q = self.ask_line("Click the line to take away")
        if q is not None:
            w, st, i = q
            raw, gone = model.remove(w.raw, i)
            self.commit(w, raw, "'{}' taken out".format(gone["style"]), "remove wall zone")

    def save(self):
        q = self.ask("Click the wall whose parts become one style")
        if q is None:
            return
        w = q[0]
        before = (w.id, w.style, dict(w.params))
        n = edit.save_style(w)
        self.undo.append(before)
        self.edits += 1
        self.lib = library.get()
        self.p.refresh()
        ui.say("Saved as '{}'. Rename it in the Styles tab.".format(n))

    def take_back(self):
        if not self.undo:
            ui.say("Nothing to take back.")
            return
        i, style, prm = self.undo.pop()
        d = self.doc.Objects.FindId(safe._guid(i))
        if d is None:
            return
        from .. import engine
        with safe.edit(self.doc, "Mind Canvas: take back", [d.Id], self.lib):
            engine.rebuild_as(self.doc, d, style, prm, self.lib)
        self.p.refresh()
        self.doc.Views.Redraw()

    def typed(self, text):
        w = self.current()
        if w is None:
            raise model.ZoneError("Point at the wall first, then type the height.")
        st = self.p.at[1] if self.p.at and self.p.at[0].id == w.id else 0.0
        self.split(w, st, typed_height(text))

    # -- the loop --------------------------------------------------------------------------------------------
    def run(self):
        if not self.p.tgts:
            ui.say("There are no walls in this model yet. Draw one with MCDrawWall.")
            return ui.Result.Nothing
        if self.style is None:
            ui.say("There are no wall styles in the library.")
            return ui.Result.Failure
        ds = [d for d in pick.props.selected(self.doc) if meta.get(d, meta.TYPE) == "wall"]
        if len(ds) == 1:
            self.last = str(ds[0].Id)
        self.doc.Objects.UnselectAll()
        while True:
            gp = self.getter("Click a wall where '{}' should stop, or type the height (Enter to finish)".format(self.style))
            acts = {}
            add = lambda key, label, fn: acts.__setitem__(gp.AddOption(key, label=label), fn)
            i_low = ui.add_option_style(gp, self.lib, "wall", self.style, "LowerStyle", label="Style below the line")
            i_joint = ui.add_option_list(gp, "Joint", JOINTS, JOINT_KEYS.index(self.joint), label="New lines end in a")
            i_at = ui.add_option_text(gp, "At", "", label="Split at (2', 2'-6\")", check=typed_check)
            add("Step", "Step a line", self.step)
            add("Level", "Make a line level", self.level)
            add("PartStyle", "Style of a part", self.part_style)
            add("LineJoint", "Joint of a line", self.line_joint)
            add("Shift", "Move a part in or out", self.shift)
            add("WindowIn", "Window in a part", self.window_in)
            add("Remove", "Take a line away", self.remove)
            add("SaveStyle", "Save as one style", self.save)
            if self.undo:
                gp.AcceptUndo(True)
            res = gp.Get()
            if res == RI.GetResult.Undo:
                self.attempt(self.take_back)
            elif res == RI.GetResult.String:
                self.attempt(self.typed, gp.StringResult())
            elif res == RI.GetResult.Option:
                k = gp.OptionIndex()
                if k == i_joint:
                    self.joint = JOINT_KEYS[gp.Option().CurrentListOptionIndex]
                elif k == i_low:
                    self.style = self.lib.assemblies("wall")[gp.Option().CurrentListOptionIndex]
                    scriptcontext.sticky[STICKY] = self.style
                elif k == i_at:
                    if ui.option_text(gp):
                        self.attempt(self.typed, ui.option_text(gp))
                elif k in acts:
                    self.attempt(acts[k])
            elif res == RI.GetResult.Point:
                h = self.hit(gp)
                if h is None:
                    ui.say("Click on a wall.")
                    continue
                w, st, z, i = h
                if i is not None:
                    self.attempt(self.move, w, st, i)
                else:
                    self.attempt(self.split, w, st, w.snap_height(z, st, style=self.style))
            else:
                break
        return ui.Result.Success if self.edits else ui.Result.Cancel

def run():
    return Session().run()
