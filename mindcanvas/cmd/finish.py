"""MCSiding and MCTrim: click wall faces to give them a siding or trim style.

The style's lines follow the mouse on the wall face under it (finishes/preview.py); a click builds them.
Walls selected beforehand get the active style at once. Options:

    Style      choose the active style           Pick     take it from a wall
    Edit       change the active style: every wall that uses it follows, or SaveAs a new one
    Detach     give a wall a style of its own    Remove   take it off
    Heights    siding on a part of the height (shakes in the gable, boards below)
    Extent     one wall, or all the walls that run on around the corners
    Undo       take back the last click

Typed lengths are checked (5-1/8, 1'-6", 0.5); a value that makes no sense says why and changes nothing.
"""

import copy

import Rhino
import scriptcontext

from .. import capture, library, meta, units
from ..finishes import edit, face as faces, preview, styles
from . import profilecapture, ui

RI = Rhino.Input
EXTENT = "mindcanvas.finish.connected"
PARTS = ("base", "casing", "head", "crown", "rail", "corner", "inside")
PART_LABELS = ("Base", "Casing", "Head", "Crown", "Rail", "OutsideCorner", "InsideCorner")
FIRST = {"siding": "Shiplap 1x6", "trim": "Kerf Line"}       # until you choose one
WORD = {"siding": "siding", "trim": "trim"}


def _stoppable(getter):
    """The UI's toolbar can stop this prompt and its Styles tab can change the style (launch.py, when it is there)."""
    try:
        from .. import launch
        return launch.stoppable(getter)
    except (ImportError, AttributeError):
        return getter


def _new_style(getter, res):
    """True when the prompt ended because another style was made active in the UI."""
    if res != getattr(RI.GetResult, "CustomMessage", None):
        return False
    from .. import launch
    return getter.CustomMessage() == launch.STYLE


def fmt(v):
    return units.format_inches(units.parse_length(v), 32)


def current(doc, lib, type_):
    """The active style of a type: the last one used in this session, else the model's, else the first."""
    view = styles.library_of(doc, lib)
    names = styles.names(view, type_)
    for n in (scriptcontext.sticky.get(ui.LAST_ASSEMBLY + type_), doc.Strings.GetValue(ui.DOC_SECTION, "current." + type_)):
        if n in names:
            return n
    return FIRST[type_] if FIRST[type_] in names else (names[0] if names else None)


def ask_text(prompt, default=""):
    gs = RI.Custom.GetString()
    gs.SetCommandPrompt(prompt)
    if default:
        gs.SetDefaultString(default)
    gs.AcceptNothing(True)
    res = gs.GetLiteralString()
    if res == RI.GetResult.String:
        return (gs.StringResult() or "").strip()
    if res == RI.GetResult.Nothing:
        return default
    return None


def ask_length(prompt, default):
    """A typed length in inches (a string as typed when it can't be read is refused), None when cancelled."""
    while True:
        t = ask_text(prompt, default)
        if t is None or t == "":
            return None if t is None else ""
        try:
            return units.parse_length(t)
        except (ValueError, ZeroDivisionError):
            ui.say("'{}' is not a length. Try 5-1/8, 0.5 or 1'-6\".".format(t))


class Session(object):
    def __init__(self, type_):
        self.doc, self.type = ui.doc(), type_
        self.lib = library.get()
        self.view = styles.library_of(self.doc, self.lib)
        self.p = preview.Preview(self.doc, self.lib, type_)
        self.p.style = current(self.doc, self.lib, type_)
        self.connected = bool(scriptcontext.sticky.get(EXTENT, False))
        self.undo = []
        self.edits = 0

    # -- helpers ---------------------------------------------------------------------------------------
    def set_style(self, name):
        self.p.style = name
        ui.set_current_assembly(self.type, name, self.doc)

    def changed(self):
        self.view = styles.library_of(self.doc, self.lib)
        self.p.refresh()
        self.doc.Views.Redraw()

    def tell(self, r, what):
        ui.say("{} {} wall{} in {:.2f}s.".format(what, r.walls, "" if r.walls == 1 else "s", r.seconds))
        for w in r.warnings:
            ui.say("  note: " + w)

    def do(self, what, fn, *args):
        """Run an edit; its message on a failure. Returns the Result or None."""
        try:
            r = fn(self.doc, self.lib, *args)
        except (edit.EditError, styles.StyleError) as ex:
            ui.say(str(ex))
            return None
        if isinstance(r, edit.Result):
            if r.before is not None:
                self.undo.append(r.before)
                self.edits += 1
            self.tell(r, what)
        self.changed()
        return r

    def targets(self, hit):
        t = (str(hit[0].driver.Id), hit[1])
        return faces.connected(self.doc, self.lib, *t) if self.connected else [t]

    def getter(self, prompt):
        gp = _stoppable(RI.Custom.GetPoint())
        gp.SetCommandPrompt(prompt)
        gp.AcceptNothing(True)
        gp.PermitObjectSnap(False)
        gp.MouseMove += self.p.on_mouse_move
        gp.DynamicDraw += self.p.on_draw
        return gp

    def hit(self, gp):
        w = gp.Point2d()
        return self.p.pick(gp.View().ActiveViewport, (w.X, w.Y)) or self.p.current

    def ask_face(self, prompt):
        """A click on a wall face, with only its outline showing. None: Enter / Esc."""
        style, self.p.style = self.p.style, None
        try:
            while True:
                gp = self.getter(prompt)
                if gp.Get() != RI.GetResult.Point:
                    return None
                h = self.hit(gp)
                if h is not None:
                    return h
                ui.say("Click on a wall.")
        finally:
            self.p.style = style

    # -- options -----------------------------------------------------------------------------------------
    def choose(self):
        n = ui.pick_from_list("Mind Canvas - {}".format(self.type.title()), "Style", styles.names(self.view, self.type), self.p.style)
        if n:
            self.set_style(n)

    def pick(self):
        h = self.ask_face("Click a wall face to use its {}".format(WORD[self.type]))
        if h is None:
            return
        n = edit.style_at(self.p.params(h), edit.COMPONENTS[self.type], h[1], self.p.height(h))
        if n is None:
            ui.say("There is no {} on that face.".format(WORD[self.type]))
        elif n not in styles.names(self.view, self.type):
            ui.say("The style '{}' is not in this model or the library.".format(n))
        else:
            self.set_style(n)
            ui.say("Now using '{}'.".format(n))

    def detach(self):
        h = self.ask_face("Click a wall face to give its {} a style of its own".format(WORD[self.type]))
        if h is None:
            return
        before = self.snapshot([str(h[0].driver.Id)])
        n = self.do("", edit.detach, [(str(h[0].driver.Id), h[1])], self.type, self.p.height(h))
        if n:
            self.undo.append(before)
            self.edits += 1
            self.set_style(n)
            ui.say("That wall now has its own style, '{}'. Edit changes only the walls that use it.".format(n))

    def snapshot(self, ids):
        return dict((i, meta.params(edit._obj(self.doc, i))) for i in ids), styles.raw(self.doc)

    def remove(self):
        h = self.ask_face("Click a wall face to take its {} off".format(WORD[self.type]))
        if h is None:
            return
        z = self.p.height(h) if self.type == "siding" and not self.connected else None
        self.do("Removed {} from".format(WORD[self.type]), edit.remove, self.targets(h), self.type, z)

    def heights(self):
        a = ask_length("Siding starts how high above the wall's base (Enter = the bottom)", "0")
        if a is None:
            return
        b = ask_length("Siding ends how high above the wall's base (Enter = the top)", "")
        if b is None:
            return
        a, b = a or 0.0, (None if b == "" else b)
        if a < 0 or (b is not None and b - a < 2.0):
            ui.say("The top must be at least 2\" above the bottom.")
            return
        self.p.limits = (a, b)

    def take_back(self):
        if not self.undo:
            ui.say("Nothing to take back.")
            return
        try:
            edit.restore(self.doc, self.lib, self.undo.pop())
        except (edit.EditError, styles.StyleError) as ex:
            ui.say(str(ex))
        self.changed()
        if self.p.style not in styles.names(self.view, self.type):
            self.set_style(current(self.doc, self.lib, self.type))

    # -- editing a style -----------------------------------------------------------------------------------
    def edit_style(self):
        """Change the active style. The wall under the mouse shows it as it will be; Enter updates the walls."""
        name = self.p.style
        rec = copy.deepcopy(styles.record(self.view, name))
        start = copy.deepcopy(rec)
        profiles = {}
        part = "base"
        try:
            while True:
                self.p.record, self.p.profiles = rec, profiles
                n = len(edit.users(self.doc, name))
                gp = self.getter("{}: {} (Enter to update {} wall{})".format(name, self.facts(rec, part), n, "" if n == 1 else "s"))
                acts = {}
                add = lambda label, fn: acts.__setitem__(gp.AddOption(label), fn)
                if self.type == "siding":
                    st = styles.siding(rec)
                    for key, label, lo, hi in styles.FIELDS[st["joint"]]:
                        add(label, lambda k=key, l=label: self.length_field(rec, k, l))
                    add("Material", lambda: self.material(rec))
                else:
                    i_part = ui.add_option_list(gp, "Part", PART_LABELS, PARTS.index(part))
                    if part != "inside":
                        add("Profile", lambda: self.profile(rec, part))
                        add("DrawnProfile", lambda: self.drawn(name, rec, part, profiles))
                    else:
                        add("Size", lambda: self.sub_field(rec, "inside", "size", "Inside corner size"))
                    if part in ("casing", "head") and rec.get("casing"):
                        add("Reveal", lambda: self.sub_field(rec, "casing", "reveal", "Reveal between jamb and casing"))
                        add("Corners", lambda: self.toggle(rec["casing"], "join", ("miter", "butt"), "Corners"))
                        add("WindowBottom", lambda: self.toggle(rec["casing"], "window", ("frame", "stool", "open"), "Window bottom"))
                    if part == "rail":
                        add("Height", lambda: self.sub_field(rec, "rail", "at", "Rail height"))
                    add("Off", lambda: self.off(rec, part))
                    add("Material", lambda: self.material(rec))
                i_as, i_lib, i_reset = gp.AddOption("SaveAs"), gp.AddOption("ToLibrary"), gp.AddOption("Reset")
                res = gp.Get()
                if res == RI.GetResult.Nothing:
                    break
                if res == RI.GetResult.Point:
                    continue
                if res != RI.GetResult.Option:
                    ui.say("'{}' stays as it was.".format(name))
                    return
                k = gp.OptionIndex()
                if self.type == "trim" and k == i_part:
                    part = PARTS[gp.Option().CurrentListOptionIndex]
                elif k in acts:
                    new = acts[k]()
                    if new is not None:
                        try:
                            styles.resolve(self.with_profiles(profiles), new)
                            rec = new
                        except styles.StyleError as ex:
                            ui.say(str(ex))
                elif k == i_as:
                    t = ask_text("Name of the new style", styles.free_name(self.view, name))
                    if t:
                        before = self.snapshot([])
                        new = self.do("", edit.new_style, t, rec, profiles)
                        if new:
                            self.undo.append(before)
                            self.edits += 1
                            self.set_style(new)
                            ui.say("Saved as '{}'. '{}' is unchanged.".format(new, name))
                    return
                elif k == i_lib:
                    if rec != start:
                        self.do("Updated '{}':".format(name), edit.restyle, name, rec, profiles)
                    path = self.do("", edit.save_to_library, name)
                    if path:
                        ui.say("'{}' is in the library now ({}).".format(name, path))
                    return
                elif k == i_reset:
                    self.do("Back to the library's '{}':".format(name), edit.reset, name)
                    return
            if rec != start:
                self.do("Updated '{}':".format(name), edit.restyle, name, rec, profiles)
        finally:
            self.p.record, self.p.profiles = None, {}

    def with_profiles(self, profiles):
        t = styles.table(self.doc)
        t["profiles"].update(profiles)
        return styles.with_table(self.lib, t)

    def facts(self, rec, part):
        if self.type == "siding":
            st = styles.siding(rec)
            show = lambda v: "/".join(fmt(x) for x in v) if isinstance(v, list) else fmt(v)
            return ", ".join("{} {}".format(label, show(st[key])) for key, label, _, _ in styles.FIELDS[st["joint"]])
        p = (rec.get("casing") or {}).get("head") if part == "head" else rec.get(part)
        if not p:
            return "no " + PART_LABELS[PARTS.index(part)].lower()
        if part == "head":
            return "head " + " + ".join(h["profile"].replace("Trim - ", "") for h in p)
        if part == "inside":
            return "inside corner {}".format(fmt(p.get("size", 0.75)))
        p = p if isinstance(p, dict) else {"profile": p}
        t = "{} {}".format(part, p.get("profile", "").replace("Trim - ", ""))
        if part == "casing":
            t += ", reveal {}, {}, window {}".format(fmt(p.get("reveal", 0.1875)), p.get("join", "miter"), p.get("window", "frame"))
        return t

    def length_field(self, rec, key, label):
        cur = styles.siding(rec)[key]
        many = isinstance(cur, list)
        t = ask_text(label + (" (several widths repeat: 5, 3, 7)" if many or key == "board" else ""),
                     ", ".join(fmt(v).strip('"') for v in cur) if many else fmt(cur).strip('"'))
        if not t:
            return None
        vals = [x.strip() for x in t.split(",") if x.strip()]
        if len(vals) > 1 and key != "board":
            ui.say("Type one length.")
            return None
        return styles.edited(rec, {key: vals if len(vals) > 1 else vals[0]})

    def material(self, rec):
        n = ui.pick_from_list("Mind Canvas - Material", "Material", sorted(self.lib.data["materials"]), rec.get("material"))
        return styles.edited(rec, {"material": n}) if n else None

    def _part(self, rec, part):
        """(a copy of the record, the dict of one part in it)."""
        out = copy.deepcopy(rec)
        if part == "head":
            c = out.setdefault("casing", {"profile": "Trim - Flat 1x4", "join": "butt"})
            c["join"] = "butt"
            if not c.get("head"):
                c["head"] = [{"profile": c["profile"]}]
            return out, c["head"][0]
        p = out.get(part)
        if not isinstance(p, dict):
            p = {"profile": p} if p else {}
            out[part] = p
        return out, p

    def set_profile(self, rec, part, profile):
        out, p = self._part(rec, part)
        p["profile"] = profile
        if part == "rail":
            p.setdefault("at", 36)
        return out

    def profile(self, rec, part):
        from .. import trims
        names = trims.profiles(self.view)
        cur = ((rec.get("casing") or {}).get("head") or [{}])[0] if part == "head" else rec.get(part) or {}
        n = ui.pick_from_list("Mind Canvas - Trim", "Profile for the {}".format(part), names,
                              cur.get("profile") if isinstance(cur, dict) else cur)
        return self.set_profile(rec, part, n) if n else None

    def drawn(self, name, rec, part, profiles):
        """A profile from a closed curve in the model: X out of the wall, Y up (casing: away from the opening)."""
        crvs = profilecapture.get_curves("Select the closed curve of the profile, drawn in its own section", closed_only=True)
        if not crvs:
            return None
        plane = self.doc.Views.ActiveView.ActiveViewport.ConstructionPlane()
        base = profilecapture.get_base("The point on the wall, at the {}".format(
            {"casing": "edge next to the opening", "head": "bottom", "base": "floor", "crown": "ceiling",
             "corner": "corner"}.get(part, "bottom")), crvs, plane)
        if base is None:
            return None
        try:
            d = capture.profile_definition(self.doc, crvs, plane, base, family="trim")
        except ValueError as ex:
            ui.say(str(ex))
            return None
        n, i = "{} - {}".format(name, part), 2
        taken = set(self.view.data["profiles"]) | set(profiles)
        while n in taken:
            n, i = "{} - {} {}".format(name, part, i), i + 1
        profiles[n] = d
        return self.set_profile(rec, part, n)

    def sub_field(self, rec, part, key, label):
        out, p = self._part(rec, part)
        v = ask_text(label, fmt(p.get(key, {"reveal": 0.1875, "at": 36, "size": 0.75}[key])).strip('"'))
        if not v:
            return None
        p[key] = v
        return out

    def toggle(self, d, key, values, label):
        """Next value of a setting of the casing. Works on a copy like the others."""
        rec = copy.deepcopy(self.p.record)
        c = rec["casing"]
        c[key] = values[(values.index(c.get(key, values[0])) + 1) % len(values)]
        ui.say("{}: {}".format(label, c[key]))
        return rec

    def off(self, rec, part):
        if part == "head":
            out = copy.deepcopy(rec)
            (out.get("casing") or {}).pop("head", None)
            return out
        return styles.edited(rec, {part: None})

    # -- the loop -------------------------------------------------------------------------------------------
    def preselected(self):
        ids = []
        for o in self.doc.Objects.GetSelectedObjects(False, False) or []:
            d = meta.driver_of(self.doc, o)
            if d is not None and meta.get(d, meta.TYPE) == "wall" and str(d.Id) not in ids:
                ids.append(str(d.Id))
        return ids

    def run(self):
        if self.p.style is None:
            ui.say("There are no {} styles in library/finishes.".format(self.type))
            return ui.Result.Failure
        ids = self.preselected()
        self.doc.Objects.UnselectAll()
        if ids:
            f = styles.default_face(styles.record(self.view, self.p.style))
            self.do("{} on".format(self.p.style), self.apply, [(i, f) for i in ids])
        elif not self.p.tgts:
            ui.say("There are no walls in this model yet. Draw one with MCWall.")
            return ui.Result.Nothing
        while True:
            lo, hi = self.p.limits
            part = "" if lo <= 0 and hi is None else ", {} to {}".format(fmt(lo), fmt(hi) if hi is not None else "the top")
            gp = self.getter("Click wall faces for '{}'{} (Enter to finish)".format(self.p.style, part))
            acts = {}
            add = lambda label, fn: acts.__setitem__(gp.AddOption(label), fn)
            add("Style", self.choose)
            add("Pick", self.pick)
            add("Edit", self.edit_style)
            add("Detach", self.detach)
            add("Remove", self.remove)
            if self.type == "siding":
                add("Heights", self.heights)
            i_ext = ui.add_option_list(gp, "Extent", ["OneWall", "AroundCorners"], 1 if self.connected else 0)
            if self.type == "trim":
                i_one = gp.AddOption("SingleProfile")
            if self.undo:
                gp.AcceptUndo(True)
            res = gp.Get()
            if res == RI.GetResult.Undo:
                self.take_back()
                continue
            if _new_style(gp, res):
                self.changed()
                self.p.style = current(self.doc, self.lib, self.type)
                continue
            if res == RI.GetResult.Option:
                k = gp.OptionIndex()
                if k == i_ext:
                    self.connected = gp.Option().CurrentListOptionIndex == 1
                    scriptcontext.sticky[EXTENT] = self.connected
                elif self.type == "trim" and k == i_one:
                    return "single"
                elif k in acts:
                    acts[k]()
                continue
            if res != RI.GetResult.Point:
                break
            h = self.hit(gp)
            if h is None:
                ui.say("Click on a wall.")
                continue
            self.do("{} on".format(self.p.style), self.apply, self.targets(h))
        return ui.Result.Success if self.edits else ui.Result.Cancel

    def apply(self, doc, lib, targets):
        lo, hi = self.p.limits
        return edit.apply(doc, lib, targets, self.p.style, lo, hi)
