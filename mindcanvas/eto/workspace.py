"""The Rhino Mind panel: one window at the right of the view with three tabs.

Properties    what you can change on what is selected: its style, its own settings, and for a window or door
              the distances to the walls beside it. Nothing selected: what each tool draws next.
Styles        the styles of a kind (styles.style_kinds): the active one, how many assemblies use each, and an
              editor for their layers. One edit updates everything that uses the style.
Commands      every command with its key and what it does; a click starts it (commandlist.py).

While a command runs, Properties shows its settings (toolcard.py).

Built for speed: the controls of a kind are made once and only get new values when the selection changes; the
panel looks at the selection on Idle, when selection.serial() moved; nothing is rebuilt before a value is
entered. An error is a sentence at the bottom of the panel, never a dialog, and the model stays as it was.

    open_panel("properties" | "styles" | "commands")     current()     close()     follow()  (from shell's Idle)
    act("edit_style" | "detach" | "change_type")          the right-click menu's actions
"""

import Eto.Drawing as drawing
import Eto.Forms as forms
import Rhino
import scriptcontext

from .. import enums, launch, library, meta, props, runs, safe, selection, styles, theme, timing, units, updater, wallnet
from . import kit
from . import widgets as w

PLACE = "mindcanvas.workspace.place"
WIDTH = 300
INNER = WIDTH - 50
MAX_STYLES = 5
LOCATION = [("center", "Center"), ("exterior_face", "Ext. face"), ("interior_face", "Int. face")]
_open = {"panel": None}


def _doc():
    return Rhino.RhinoDoc.ActiveDoc


def _section(s):
    return kit.label(s, "section", "color.text.muted")


def _note(s):
    return kit.label(s, "note", "color.text.muted", wrap=INNER)


# -- one setting ---------------------------------------------------------------------------------------------
class Setting(object):
    """A props.Field of the selected assemblies of one kind, as the control that fits it."""

    def __init__(self, section, field):
        self.section, self.field = section, field
        self.value, self.mixed = None, False
        t = field.type
        self.box = None
        if t in ("assembly", "choice"):
            self.ctl = kit.Choice([], None, self.set, kit.FIELD + 30)
            self.control = kit.named(field.label, self.ctl.control)
        elif t == "bool":
            self.ctl = kit.Check(field.label, False, self.set)
            self.control = self.ctl.control
        else:
            self.box = kit.Field(self.shown, self.typed)
            self.control = kit.stack(kit.named(field.label, self.box.control), self.box.note, spacing=2)

    def shown(self):
        if self.mixed or self.value is None:
            return None
        return units.format_inches(self.value) if self.field.type == "length" else "{:g}".format(self.value)

    def load(self, ds):
        self.value, self.mixed = props.common(self.section.lib, ds, self.field)
        if self.box is not None:
            self.box.load()
        elif self.field.type == "bool":
            self.ctl.set(None if self.mixed else bool(self.value))
        else:
            vals = self.choices()
            if self.value is not None and self.value not in vals:
                vals.append(self.value)
            show = (lambda v: v) if self.field.type == "assembly" else props.label
            self.ctl.set([(v, show(v)) for v in vals], None if self.mixed else self.value)

    def choices(self):
        if self.field.type != "assembly":
            return list(self.field.choices)
        if self.section.kind == "opening":
            from ..openings import core
            return core.type_names(self.section.lib)
        return self.section.lib.assemblies(self.section.kind)

    def typed(self, text):
        try:
            v = units.parse_length(text) if self.field.type == "length" else float(text)
        except ValueError:
            raise ValueError("Try a length like 8', 7-6 or 92 1/2 (inches)." if self.field.type == "length"
                             else "Try a number, like 6.")
        self.section.apply(self.field, round(v, 4))

    def set(self, v):
        self.section.panel.attempt(lambda: self.section.apply(self.field, v))


# -- what is selected -----------------------------------------------------------------------------------------------
class Section(object):
    """The settings of one kind. Made once, then bound to whatever is selected."""

    def __init__(self, panel, kind, door=False):
        self.panel, self.kind, self.door, self.ids = panel, kind, door, []
        self.settings, self.parts = [], []
        self.build()
        self.control = kit.stack(*self.parts, spacing="space.between_controls")

    @property
    def lib(self):
        return self.panel.lib

    def drivers(self):
        doc = _doc()
        out = []
        for i in self.ids:
            d = doc.Objects.FindId(i)
            if d is not None and not d.IsDeleted:
                out.append(d)
        return out

    def apply(self, field, value):
        ds = self.drivers()
        if ds:
            rs = props.apply(_doc(), self.lib, ds, field, value, self.panel.snap)
            self.panel.done(self.ids, rs, field.label)

    def add(self, *controls):
        self.parts.extend(controls)

    def fields(self, skip=()):
        for f in props.fields(self.kind):
            if f.key in skip or (f.doors_only and not self.door):
                continue
            s = Setting(self, f)
            self.settings.append(s)
            self.add(s.control)

    def actions(self):
        acts = props.ACTIONS.get(self.kind, [])
        for i in range(0, len(acts), 2):
            self.add(kit.row(*[(kit.Button(s, (lambda c=c: launch.command(c))).control, True) for s, c in acts[i:i + 2]]))

    def build(self):
        if styles.kind_styles(self.kind) is not None:
            self.style_part()
            self.add(kit.divider(), _section("This " + props.kind_name(self.kind)))
            self.fields(skip=("assembly",))
        else:
            self.fields()
        self.actions()

    # the style: the current one first, then the active one and others in use
    def style_part(self):
        self.rows = []
        self.add(_section("Style"))
        for _ in range(MAX_STYLES):
            r = kit.StyleRow("", "", [], None)
            r.control.Visible = False
            self.rows.append(r)
        self.add(kit.stack(*[r.control for r in self.rows], spacing=5))
        self.add(kit.row((kit.Button("Edit style", lambda: self.panel.edit_style()).control, True),
                         (kit.Button("All styles", lambda: self.panel.show_styles(self.kind)).control, True)))
        self.add(kit.row((kit.Button("Pick style", lambda: launch.command("MCPickStyle"),
                                     tip="Click another one to copy its style (PS)").control, True),
                         (kit.Button("Detach", lambda: self.panel.detach(), tip="Give this one a style of its own").control, True)))

    def load_styles(self, ds):
        doc, lib, ks = _doc(), self.lib, styles.kind_styles(self.kind)
        now = []
        for d in ds:
            n = meta.get(d, meta.ASSEMBLY)
            if n not in now:
                now.append(n)
        names = ks.names(lib)
        order = [n for n in now if n in names]
        act = ks.active(doc, lib)
        used = self.panel.usage()
        for n in ([act] if act else []) + sorted(used, key=lambda x: -used[x]) + names:
            if n in names and n not in order:
                order.append(n)
        order = order[:MAX_STYLES]
        for r, n in zip(self.rows, order + [None] * MAX_STYLES):
            if n is None:
                if r.control.Visible:
                    r.control.Visible = False
                continue
            r.name, r.bands, r.selected = n, ks.bands(lib, n), n in now
            r.picture = None if r.bands else ks.picture(lib, n, 104, 72)
            r.fact = styles.show_inches(sum(b[1] for b in r.bands)) if r.bands else ""
            r.control.ToolTip = n
            r.fn = lambda n=n: self.give(n)
            if not r.control.Visible:
                r.control.Visible = True
            r.redraw()

    def give(self, name):
        def go():
            rs = styles.kind_styles(self.kind).assign(_doc(), self.lib, self.drivers(), name)
            self.panel.done(self.ids, rs, "Now " + name)
        self.panel.attempt(go)

    def bind(self, ds):
        self.ids = [d.Id for d in ds]
        self.refresh(ds)

    def refresh(self, ds=None):
        ds = ds or self.drivers()
        if not ds:
            return
        if hasattr(self, "rows"):
            self.load_styles(ds)
        for s in self.settings:
            s.load(ds)

    def title(self, ds):
        n = len(ds)
        t = props.kind_name(self.kind) if n == 1 else props.kind_label(self.kind, n)
        names = sorted(set(meta.get(d, meta.ASSEMBLY) or "" for d in ds))
        return t[:1].upper() + t[1:], names[0] if len(names) == 1 else "{} styles".format(len(names))


class Dims(object):
    """What the temporary dimensions measure to, and whether they show."""

    def __init__(self, panel):
        from ..viewport import overlay
        self.overlay = overlay
        self.seg = kit.Segments([("faces", "To faces"), ("centers", "To centerlines")], "faces", self.mode)
        self.chk = kit.Check("Show them when I select a wall", True, self.show)
        self.control = kit.stack(kit.divider(), _section("Temporary dimensions"), self.seg.control, self.chk.control,
                                 _note("Click a number in the view and type 12' 6\", 12 6 or 150\". A lock holds a distance when walls move."))

    def mode(self, v):
        set_dims(mode=v)

    def show(self, v):
        set_dims(on=v)

    def refresh(self):
        st = self.overlay.state()
        self.seg.set(st["dims_mode"])
        self.chk.set(bool(st["dims_on"]))


def set_dims(mode=None, on=None):
    """Switch what the temporary dimensions measure to / whether they show (MCMeasureTo, MCTempDims)."""
    from ..viewport import overlay
    st = overlay.state()
    if mode is not None:
        st["dims_mode"] = mode
    if on is not None:
        st["dims_on"] = bool(on)
        if on and st["hooks"] is None:
            overlay.enable(st["handles"] or not st.get("off"), st["labels"] or not st.get("off"))
    st["dirty"] = True
    p = current()
    if p is not None:
        p.dims.refresh()


class WallSection(Section):
    def build(self):
        self.style_part()
        self.add(kit.divider(), _section("This wall"))
        self.length = kit.Field(self.read_length, self.write_length)
        self.length_row = kit.stack(kit.named("Length", self.length.control), self.length.note, spacing=2)
        self.add(self.length_row)
        self.fields(skip=("assembly", "reference", "flip"))
        self.loc = kit.Segments(LOCATION, "center", self.set_location)
        self.loc_all = kit.Choice([(r, props.label(r)) for r in props.wallkind.REFERENCES], "center", self.set_location)
        self.add(kit.label("Location line"), self.loc.control, self.loc_all.control)
        self.add(kit.Button("Flip wall", lambda: launch.command("MCFlip"), tip="Swap the finish side (FP)").control)
        from . import zonerows
        self.zones = zonerows.ZoneRows(self, _section("Wall types by height"))
        self.add(self.zones.control)
        self.actions()

    def set_location(self, v):
        f = [f for f in props.fields("wall") if f.key == "reference"][0]
        self.panel.attempt(lambda: self.apply(f, v))

    def _wall(self):
        ds = self.drivers()
        x = wallnet.find(wallnet.net(_doc(), self.lib), ds[0].Id) if len(ds) == 1 else None
        return x if x is not None and x.count() == 1 and not x.curved else None

    def read_length(self):
        x = self._wall()
        return units.format_inches(x.run(0).L) if x is not None else ""

    def write_length(self, text):
        doc = _doc()
        walls = wallnet.net(doc, self.lib)
        mv = runs.set_length(walls, self.ids[0], units.parse_typed(text), wallnet.pairs(wallnet.locks(doc, walls)))
        self.panel.done(self.ids, wallnet.apply(doc, self.lib, mv, "wall length"), "Length")

    def refresh(self, ds=None):
        super(WallSection, self).refresh(ds)
        ds = ds or self.drivers()
        if not ds:
            return
        one = self._wall() is not None
        if self.length_row.Visible != one:
            self.length_row.Visible = one
        if one:
            self.length.load()
        f = [f for f in props.fields("wall") if f.key == "reference"][0]
        v, mixed = props.common(self.lib, ds, f)
        core = str(v).startswith("core")
        self.loc.set(None if mixed else v)
        self.loc_all.set([(r, props.label(r)) for r in f.choices], None if mixed else v)
        self.loc.control.Visible, self.loc_all.control.Visible = not core, core
        self.zones.refresh(ds)


class OpeningSection(Section):
    def build(self):
        self.add(_section("This door" if self.door else "This window"))
        self.fields()
        self.sides = []
        for side, name in ((-1, "To the left"), (1, "To the right")):
            f = kit.Field((lambda s=side: self.read_side(s)), (lambda t, s=side: self.write_side(s, t)))
            self.sides.append(f)
            self.add(kit.stack(kit.named(name, f.control), f.note, spacing=2))
        self.snap = kit.Check("Snap heads to the brick coursing", True, self.set_snap)
        self.add(self.snap.control)
        self.actions()

    def set_snap(self, v):
        self.panel.snap = v
        self.snap.set(v)

    def _dims(self):
        doc = _doc()
        ds = self.drivers()
        if len(ds) != 1:
            return {}
        walls = wallnet.net(doc, self.lib)
        at = wallnet.opening_run(doc, self.lib, ds[0], walls)
        if at is None:
            return {}
        # left and right as seen from outside: the run's direction has the exterior on its left
        flip = -1 if at[0].hi + at[0].lo < 0 else 1
        return dict((-d.side * flip, d) for d in runs.opening_dims(walls, at[0], at[1], at[2]))

    def read_side(self, side):
        d = self._dims().get(side)
        return units.format_inches(max(0.0, d.value)) if d is not None else ""

    def write_side(self, side, text):
        from .. import engine
        doc = _doc()
        d = self._dims().get(side)
        if d is None:
            raise ValueError("Select one window or door in a wall.")
        op = self.drivers()[0]
        st = wallnet.slide_opening(doc, self.lib, op, d, units.parse_typed(text))
        with safe.edit(doc, "Mind Canvas: move opening", props.watched(doc, [op]), self.lib):
            r = engine.update_opening(doc, op, {"station": st}, lib=self.lib)
        self.panel.done(self.ids, [r], "Position")

    def refresh(self, ds=None):
        super(OpeningSection, self).refresh(ds)
        for f in self.sides:
            f.load()


class Nothing(object):
    """Nothing selected: what each tool draws next."""

    def __init__(self, panel):
        self.panel, self.rows = panel, []
        parts = [_note("Click something in the view. This panel only shows what you can change on it."),
                 _section("Drawing with")]
        for ks in styles.style_kinds():
            c = kit.Choice([], None, (lambda n, k=ks: self.activate(k, n)), WIDTH - 130)
            parts.append(kit.row((kit.label(ks.title), True), c.control))
            self.rows.append((ks, c))
        parts.append(kit.row((kit.Button("Styles", lambda: panel.show("styles")).control, True),
                             (kit.Button("Commands", lambda: panel.pick("commands"), tip="Every command and its key").control, True)))
        parts.append(kit.divider())
        self.version = kit.label("", "note", "color.text.muted")
        parts.append(kit.row((self.version, True), kit.Button("Updates", lambda: launch.command("MCGetUpdates"), 96, "Get a newer version or go back").control))
        self.control = kit.stack(*parts)

    def activate(self, ks, name):
        ks.activate(_doc(), self.panel.lib, name)
        self.refresh()

    def refresh(self):
        for ks, c in self.rows:
            c.set([(n, n) for n in ks.names(self.panel.lib)], ks.active(_doc(), self.panel.lib))
        if not self.version.Text:
            v = (updater.running() or {}).get("version")
            self.version.Text = "Version {}".format(v) if v else "Version unknown"


# -- the Styles tab ----------------------------------------------------------------------------------------------------
class StyleCard(kit.StyleRow):
    """A style in the list: its layers, name and facts, with Edit and Make active."""

    def __init__(self, tab, name, fact, bands, active, picture):
        super(StyleCard, self).__init__(name, fact, bands, None, selected=active, picture=picture, big=True)
        self.tab, self.active = tab, active
        self.badge = "Active" + (" for " + tab.kind.draws_with if tab.kind.draws_with else "") if active else ""
        self.control.Height = 116

    def boxes(self, w):
        half = 0.5 * (w - 26)
        return [(10, 78, w - 20 if self.active else half, 29, "Edit")] + ([] if self.active else [(16 + half, 78, half, 29, "Make active")])

    def where(self, x, y):
        for i, (a, b, bw, bh, _) in enumerate(self.boxes(self.control.Width)):
            if a <= x <= a + bw and b <= y <= b + bh:
                return i
        return -1

    def paint(self, g, w, h):
        super(StyleCard, self).paint(g, w, h)
        over = self.where(*self.at) if self.hover else -1
        for i, (x, y, bw, bh, s) in enumerate(self.boxes(w)):
            t = "control.button.{}.".format("pressed" if over == i and self.down else "hover" if over == i else "normal")
            kit.face(g, x, y, bw, bh, t[:-1])
            kit.text(g, s, "note", theme.rgba(t + "text"), x, y, bw, bh, "center")

    def click(self, x, y):
        if self.where(x, y) == 1:
            self.tab.activate(self.name)
        else:
            self.tab.edit(self.name)


class LayerRow(object):
    """One layer of the style being edited: what it does, its name, its thickness."""

    def __init__(self, editor, i):
        self.editor, self.i = editor, i
        self.sw = kit.Swatch("Finish", self.menu)
        self.name = kit.Field(lambda: self.band()[2], lambda t: editor.change(styles.set_layer_name, i, t), width=0, align="left")
        self.t = kit.Field(lambda: styles.show_inches(self.band()[1]), lambda t: editor.change(styles.set_thickness, i, styles.parse_inches(t)), width=70)
        self.x = kit.Icon("close", lambda: editor.attempt(styles.remove_layer, i), "Remove this layer", size=24, framed=False, small=True)
        self.control = kit.stack(kit.row(self.sw.control, (self.name.control, True), self.t.control, self.x.control, spacing=4),
                                 self.name.note, self.t.note, spacing=1)

    def band(self):
        b = styles.bands(self.editor.lib, self.editor.name)
        return b[self.i] if self.i < len(b) else ("Finish", 0.0, "")

    def load(self):
        f = self.band()[0]
        self.sw.set(f, f + ". Click to change what this layer does.")
        self.name.load()
        self.t.load()

    def menu(self):
        ed, i = self.editor, self.i
        now, n = self.band()[0], len(styles.bands(ed.lib, ed.name))
        items = [(f, "", (lambda f=f: ed.attempt(styles.set_function, i, f)), f == now, False) for f in styles.FUNCTIONS]
        m = styles.model_of(ed.lib, ed.name)
        items += [None, ("Material: {}".format(m.field(i, "material") or "none"), "", lambda: ed.pick_material(i), False, False)]
        if i:
            items.append(("Move toward the exterior", "", lambda: ed.attempt(styles.move_layer, i, i - 1), False, False))
        if i < n - 1:
            items.append(("Move toward the interior", "", lambda: ed.attempt(styles.move_layer, i, i + 1), False, False))
        kit.popup(self.sw.control, items)


class StyleEditor(object):
    """The layers of one style, in the tab."""

    def __init__(self, tab, name):
        self.tab, self.panel, self.name = tab, tab.panel, name
        self.rows, self.count = [], -1
        self.title = kit.Field(lambda: self.name, self.rename, width=0, align="left")
        self.strip = kit.Strip([])
        self.total, self.used = kit.label("", align="right"), kit.label("", tone="color.text.secondary", align="right")
        self.layers = forms.Panel()
        self.active = kit.Button("Make active", lambda: tab.activate(self.name, stay=True))
        self.reset = kit.Button("Reset", self.do_reset, tip="Back to the library's version of this style")
        self.delete = kit.Button("Delete", self.do_delete, danger=True)
        back = kit.Button("All styles", tab.back)
        self.control = kit.stack(
            back.control, kit.label("Style name"), self.title.control, self.title.note, self.strip.control,
            kit.named("Total thickness", self.total), kit.named("Used by", self.used), kit.divider(),
            kit.label("Layers", "body_strong"), _note("Exterior side first. Thickness in inches, like 5 1/2. Click a color to change what the layer does."),
            self.layers,
            kit.Button("Add a layer", lambda: self.attempt(styles.add_layer), add=True).control, kit.divider(),
            kit.row((self.active.control, True), (kit.Button("Duplicate", self.duplicate).control, True)),
            kit.row((self.reset.control, True), (self.delete.control, True)),
            kit.row((kit.Button("Save to library", self.to_library, tip="Offer this style in every model").control, True),
                    (kit.Button("More options", self.more, tip="The full assembly editor").control, True)))
        self.load()

    @property
    def lib(self):
        return self.panel.lib

    def load(self):
        b = styles.bands(self.lib, self.name)
        self.strip.set(b)
        self.total.Text = styles.show_inches(sum(x[1] for x in b))
        n = self.panel.usage().get(self.name, 0)
        self.used.Text = props.kind_label(self.tab.kind.kind, n) if n else "Nothing yet"
        if len(b) != self.count:
            self.count = len(b)
            self.rows = [LayerRow(self, i) for i in range(len(b))]
            self.layers.Content = kit.stack(*[r.control for r in self.rows], spacing=5)
        self.title.load()
        for r in self.rows:
            r.load()
        self.active.enable(self.tab.kind.active(_doc(), self.lib) != self.name)
        self.reset.enable(styles.changed_here(self.lib, self.name))
        self.delete.enable(self.lib.is_model_entry(self.name) and not styles.changed_here(self.lib, self.name))

    def change(self, fn, *args):
        """An edit from a text box: it raises, so the box can show why."""
        c = fn(_doc(), self.lib, self.name, *args)
        self.panel.after_style(c, self.tab.kind.kind)

    def attempt(self, fn, *args):
        self.panel.attempt(lambda: self.change(fn, *args))

    def rename(self, text):
        c = styles.rename(_doc(), self.lib, self.name, text)
        self.name = c.name
        self.tab.editing = c.name
        self.panel.after_style(c, self.tab.kind.kind, "Renamed to {}.".format(c.name))

    def duplicate(self):
        def go():
            new = styles.duplicate(_doc(), self.lib, self.name)
            self.tab.edit(new)
            self.panel.say("Made {}.".format(new))
        self.panel.attempt(go)

    def do_reset(self):
        self.attempt(styles.reset)

    def do_delete(self):
        def go():
            styles.delete(_doc(), self.lib, self.name)
            self.panel.say("Deleted {}. Undo brings it back.".format(self.name))
            self.tab.back()
        self.panel.attempt(go)

    def to_library(self):
        def go():
            styles.save_to_library(self.lib, self.name)
            self.panel.say("{} is now in the library for every model.".format(self.name))
        self.panel.attempt(go)

    def more(self):
        self.panel.attempt(lambda: self.tab.kind.open_editor(_doc(), self.lib, self.name))

    def pick_material(self, i):
        from ..cmd import ui
        m = styles.model_of(self.lib, self.name)
        pick = ui.pick_from_list("Rhino Mind", "Material of this layer", m.materials(), m.field(i, "material"))
        if pick:
            self.attempt(styles.set_material, i, pick)


class StylesTab(object):
    def __init__(self, panel):
        self.panel = panel
        self.kind = styles.style_kinds()[0]
        self.editing, self.editor, self.key = None, None, None
        self.kinds = kit.Choice([(k.kind, k.title) for k in styles.style_kinds()], self.kind.kind, self.set_kind)
        self.body = forms.Panel()
        self.control = kit.stack(self.kinds.control, self.body)

    def set_kind(self, k):
        self.kind = styles.kind_styles(k) or self.kind
        self.editing = None
        self.refresh()

    def edit(self, name):
        if not self.kind.editable(self.panel.lib, name):
            self.panel.attempt(lambda: self.kind.open_editor(_doc(), self.panel.lib, name))
            return
        self.editing = name
        self.refresh()

    def back(self):
        self.editing = None
        self.refresh()

    def activate(self, name, stay=False):
        self.kind.activate(_doc(), self.panel.lib, name)
        self.panel.say("{} is now what {} draws with.".format(name, self.kind.draws_with or "the tool"))
        self.refresh()

    def new(self):
        def go():
            act = self.kind.active(_doc(), self.panel.lib)
            new = styles.duplicate(_doc(), self.panel.lib, act, "New " + props.kind_name(self.kind.kind) + " style")
            self.edit(new)
            self.panel.say("Made a copy of {} to edit.".format(act))
        self.panel.attempt(go)

    def refresh(self):
        lib = self.panel.lib
        self.kinds.set([(k.kind, k.title) for k in styles.style_kinds()], self.kind.kind)
        if self.editing is not None and self.editing in lib.data["assemblies"]:
            if self.editor is None or self.editor.name != self.editing:
                self.editor = StyleEditor(self, self.editing)
                self.key = None
                self.body.Content = self.editor.control
            else:
                self.editor.load()
            return
        self.editing = self.editor = None
        names = self.kind.names(lib)
        used, act = self.panel.usage(), self.kind.active(_doc(), lib)
        key = (self.kind.kind, tuple(names), act, tuple(used.get(n, 0) for n in names), lib.version)
        if key == self.key:
            return
        self.key = key
        parts = [_note("The active style is what the tool draws with. Edit a style once and everything using it updates.")]
        for n in sorted(names, key=lambda n: (n != act, -used.get(n, 0), n)):
            b = self.kind.bands(lib, n)
            fact = " \u00b7 ".join(x for x in (self.kind.summary(lib, n), props.kind_label(self.kind.kind, used[n]) if used.get(n) else "") if x)
            parts.append(StyleCard(self, n, fact, b, n == act, None if b else self.kind.picture(lib, n, 208, 56)).control)
        if any(self.kind.bands(lib, n) for n in names):
            parts.append(kit.Button("New style from the active one", self.new, add=True).control)
            parts.append(Legend().control)
        self.body.Content = kit.stack(*parts)


class Legend(kit.Drawn):
    """The colors of the layer types."""

    keyboard = False

    def __init__(self):
        super(Legend, self).__init__(None, 40)

    def paint(self, g, w, h):
        x, y = 0.0, 2.0
        for f in styles.FUNCTIONS:
            tw = g.MeasureString(kit.font("note"), f).Width
            if x + 16 + tw > w:
                x, y = 0.0, y + 19
            g.FillRectangle(kit.color(theme.layer(f)), x, y + 2, 11.0, 11.0)
            g.DrawRectangle(kit.pen(theme.rgba("color.line.swatch")), x, y + 2, 11.0, 11.0)
            kit.text(g, f, "note", theme.rgba("color.text.secondary"), x + 16, y, tw + 2, 15)
            x += 16 + tw + 12


# -- the window ---------------------------------------------------------------------------------------------------------------
class Panel(object):
    def __init__(self):
        self.lib = library.get()
        self.snap = True
        self.sections = {}              # (kind, door) -> Section, kept
        self.shown = None
        self.busy = False
        self.seen = self.model = self.place = None
        self._usage = (None, {})
        self.dims = Dims(self)
        self.nothing = Nothing(self)
        self.styles = StylesTab(self)
        from . import commandlist, toolcard
        self.commands, self.toolcard = commandlist.CommandsTab(self), toolcard.ToolCard(self)
        self.tool = self.before = None          # the card of the running command; the tab to go back to after it
        self.for_tool = False                   # opened by a command: it closes with it
        self.tab = "properties"
        self.tabs = kit.Tabs([("properties", "Properties"), ("styles", "Styles"), ("commands", "Commands")], self.tab, self.pick)
        self.title, self.sub = kit.label("", "title", wrap=INNER - 40), kit.label("", "note", "color.text.muted", wrap=INNER - 40)
        from . import menu
        self.more = kit.Icon("more", lambda: menu.popup(_doc(), self.more.control), "Actions")
        self.head = kit.row((kit.stack(self.title, self.sub, spacing=1), True), self.more.control)
        self.body = forms.Panel()
        self.props = kit.stack(self.head, kit.divider(), self.body, self.dims.control)
        self.holder = forms.Panel()
        self.holder.Padding = drawing.Padding(16, 12)
        self.scroll = forms.Scrollable()
        self.scroll.Border = enums.none(forms.BorderType)
        self.scroll.ExpandContentHeight = False
        self.scroll.BackgroundColor = kit.tok("color.surface.panel")
        self.scroll.Content = self.holder
        self.fixed = forms.Panel()              # what stays in place above the part that scrolls
        self.fixed.Padding = drawing.Padding(16, 12, 16, 4)
        self.fixed.Content = self.commands.top
        self.fixed.Visible = False
        self.update = kit.Button("", self.do_update, strong=True)
        self.update_holder = forms.Panel()
        self.update_holder.Padding = drawing.Padding(16, 6)
        self.update_holder.Content = self.update.control
        self.update_holder.Visible = False
        self.status = kit.label("", "note", "color.text.secondary", wrap=INNER)
        foot = forms.Panel()
        foot.Padding = drawing.Padding(16, 6, 16, 10)
        foot.Content = self.status
        t = forms.TableLayout()
        for c, tall in ((self.tabs.control, False), (self.fixed, False), (self.scroll, True), (self.update_holder, False), (kit.divider(), False), (foot, False)):
            r = forms.TableRow()
            r.ScaleHeight = tall
            r.Cells.Add(forms.TableCell(c, True))
            t.Rows.Add(r)
        f = self.form = forms.Form()
        f.Title = "Rhino Mind"
        f.WindowStyle = forms.WindowStyle.Utility
        f.ShowInTaskbar = f.Minimizable = f.Maximizable = False
        f.Resizable = True
        f.BackgroundColor = kit.tok("color.surface.panel")
        f.MinimumSize = drawing.Size(WIDTH, 320)
        f.Size = drawing.Size(WIDTH + 16, 720)
        f.Content = t
        f.Closed += lambda s, e: self._closed()

    # -- the model -------------------------------------------------------------------------------
    def usage(self):
        """{style: how many use it}, counted again only when the model changed."""
        doc = _doc()
        k = (doc.RuntimeSerialNumber, selection.model_serial()) if doc is not None else None
        if self._usage[0] != k or not selection.is_on():
            self._usage = (k, styles.usage(doc) if doc is not None else {})
        return self._usage[1]

    def follow(self):
        """On Idle: look again when the selection or the model changed."""
        s = selection.serial()
        if s == self.seen or self.busy or launch.busy():
            return
        self.seen = s
        self.refresh()

    def refresh(self):
        doc = _doc()
        if doc is None:
            return
        self.lib = library.get()
        with timing.span("selection to panel"):
            self._pending()
            if self.tab == "styles":
                self.styles.refresh()
            elif self.tab == "commands":
                self.commands.refresh()
            elif self.tool is not None:
                self._tool()
            else:
                self._properties(doc)
        timing.done("click to panel")

    def _properties(self, doc):
        groups = props.by_kind(props.selected(doc))
        if not groups:
            self.title.Text, self.sub.Text = "Nothing selected", ""
            self.nothing.refresh()
            self._put(self.nothing.control, "none")
            self.more.control.Visible = False
        else:
            kind, ds = groups[0]
            door = kind == "opening" and any(props.is_door(self.lib, d) for d in ds)
            sec = self.sections.get((kind, door))
            if sec is None:
                cls = {"wall": WallSection, "opening": OpeningSection}.get(kind, Section)
                sec = self.sections[(kind, door)] = cls(self, kind, door)
            sec.bind(ds)
            self.title.Text, self.sub.Text = sec.title(ds)
            if len(groups) > 1:
                self.sub.Text += ". Also selected: " + ", ".join(props.kind_label(k, len(x)) for k, x in groups[1:])
            self._put(sec.control, (kind, door))
            self.more.control.Visible = True
        self.dims.refresh()
        show = not groups or groups[0][0] in ("wall", "opening")
        if self.dims.control.Visible != show:
            self.dims.control.Visible = show

    # -- the running command
    def show_tool(self, card):
        """A command waits: its settings are what the panel shows (ask.py)."""
        first, self.tool = self.tool is None, card
        if first:
            self.before = self.tab
            self.lib = library.get()
        if self.toolcard.load(card) and self.tab != "properties":
            self.show("properties")
        else:
            self._tool()

    def _tool(self):
        from . import toolcard
        self.title.Text, self.sub.Text = self.tool.title, toolcard.prompt(self.tool)
        self._put(self.toolcard.control, "tool")
        for c in (self.more.control, self.dims.control):
            if c.Visible:
                c.Visible = False

    def tool_changed(self):
        """A command started or ended (launch.py)."""
        if self.tab == "commands":
            self.seen = None                    # the last used ones changed
        if self.tool is None:
            return
        self.tool = None
        if launch.tool() is not None:
            return                              # the next one brings its own card
        if self.for_tool:
            launch.later(self.form.Close)
            return
        if self.before not in (None, self.tab) and self.tab == "properties":
            self.show(self.before)
        self.seen = None

    def _put(self, control, key):
        if key != self.shown:
            self.shown = key
            self.body.Content = control

    def _pending(self):
        n = len(styles.pending(_doc()))
        if n:
            self.update.set_text("Update {}".format(props.kind_label("wall", n)))
        if self.update_holder.Visible != bool(n):
            self.update_holder.Visible = bool(n)

    # -- doing things --------------------------------------------------------------------------------
    def attempt(self, fn):
        """Run an edit; what goes wrong is a sentence in the panel."""
        self.busy = True
        try:
            fn()
        except Exception as ex:
            self.say(str(ex) or type(ex).__name__)
            self.seen = None
        finally:
            self.busy = False

    def done(self, ids, results, what):
        """After an edit: keep the selection, show the new values, say what happened."""
        doc = _doc()
        selection.select(doc, ids, add=True)
        doc.Views.Redraw()
        warns = [m for r in results or [] for m in r.warnings]
        secs = sum(r.seconds for r in results or [])
        self.say("{}. Rebuilt {} in {:.2f}s.{}".format(what, len(results or []), secs, " " + warns[0] if warns else ""))
        for m in warns[1:]:
            Rhino.RhinoApp.WriteLine("  warning: " + m)
        self.seen = None

    def after_style(self, change, kind, text=None):
        _doc().Views.Redraw()
        self.say(text or change.message(kind))
        for r in change.results:
            for m in r.warnings:
                Rhino.RhinoApp.WriteLine("  warning: " + m)
        self.seen = None

    def do_update(self):
        def go():
            rs = styles.update(_doc(), self.lib)
            _doc().Views.Redraw()
            self.say("Updated {} in {:.1f}s.".format(props.kind_label("wall", len(rs)), sum(r.seconds for r in rs)))
            self.seen = None
        self.attempt(go)

    def say(self, msg):
        self.status.Text = msg
        Rhino.RhinoApp.WriteLine("Mind Canvas: " + msg)

    # -- tabs and actions ---------------------------------------------------------------------------------
    def pick(self, tab):
        """A click on a tab."""
        self.show(tab)
        if tab == "commands":
            self.commands.ready()

    def scroll_to(self, top, bottom):
        """Bring this part of what scrolls into view."""
        y, h = self.scroll.ScrollPosition.Y, self.scroll.ClientSize.Height
        top, bottom = top - 6, bottom + 18
        new = max(0, top) if top < y else bottom - h if bottom > y + h else y
        if int(new) != y:
            self.scroll.ScrollPosition = drawing.Point(0, int(new))

    def show(self, tab):
        self.tab = tab
        self.tabs.set(tab)
        if self.fixed.Visible != (tab == "commands"):
            self.fixed.Visible = tab == "commands"
        self.holder.Content = {"properties": self.props, "styles": self.styles.control, "commands": self.commands.control}[tab]
        if self.tool is None:
            self.for_tool = False               # looked at for its own sake: it stays
        self.refresh()

    def show_styles(self, kind, name=None):
        self.styles.kind = styles.kind_styles(kind) or self.styles.kind
        self.styles.editing = name
        self.show("styles")

    def edit_style(self):
        ds = props.selected(_doc())
        if not ds:
            self.say("Select a wall first.")
            return
        kind, name = meta.get(ds[0], meta.TYPE), meta.get(ds[0], meta.ASSEMBLY)
        ks = styles.kind_styles(kind)
        if ks is None:
            self.say("A {} has no styles to edit here.".format(props.kind_name(kind)))
        elif ks.editable(self.lib, name):
            self.show_styles(kind, name)
        else:
            self.attempt(lambda: ks.open_editor(_doc(), self.lib, name))

    def detach(self):
        def go():
            groups = props.by_kind(props.selected(_doc()))
            if not groups:
                raise ValueError("Select a wall first.")
            ids = [d.Id for d in groups[0][1]]
            new = styles.detach(_doc(), self.lib, groups[0][1])
            self.done(ids, [], "Detached")
            self.say("Detached. This one now has its own style, {}, so edits to the original skip it.".format(new))
        self.attempt(go)

    # -- the window -----------------------------------------------------------------------------------------
    def open(self):
        self.form.Owner = w.owner()
        loc = scriptcontext.sticky.get(PLACE)
        if loc:
            self.form.Location, self.form.Size = drawing.Point(*loc[:2]), drawing.Size(*loc[2:])
        else:
            self._right_of_view()
        self.form.Show()

    def _right_of_view(self):
        """First time: against the right edge of the view area, as tall as it."""
        try:
            views = [v.ScreenRectangle for v in _doc().Views]
            k = float(self.form.Owner.Screen.LogicalPixelSize) or 1.0
            right, top, bottom = max(r.Right for r in views) / k, min(r.Top for r in views) / k, max(r.Bottom for r in views) / k
            self.form.Size = drawing.Size(WIDTH + 16, int(max(420, bottom - top)))
            self.form.Location = drawing.Point(int(right - WIDTH - 16), int(top))
        except Exception:
            pass

    def _closed(self):
        b = self.form.Bounds
        scriptcontext.sticky[PLACE] = (b.X, b.Y, b.Width, b.Height)
        if _open["panel"] is self:
            _open["panel"] = None
            launch.on_change("panel", None)


def current():
    return _open["panel"]


def open_panel(tab=None):
    p = _open["panel"]
    if p is None:
        from .. import shell
        shell.follow()
        p = _open["panel"] = Panel()
        launch.on_change("panel", p.tool_changed)
        p.show(tab or "properties")
        p.open()
    else:
        p.form.BringToFront()
        if tab and tab != p.tab:
            p.show(tab)
        p.seen = None
    return p


def open_for_tool():
    """The panel for a command that has settings to show, when you had it closed. It closes with the command."""
    p = open_panel("properties")
    p.for_tool = True
    return p


def close():
    p = _open["panel"]
    if p is not None:
        p.form.Close()


def follow():
    p = _open["panel"]
    if p is not None:
        safe.guard("panel", p.follow)


def forget():
    """The model closed or another one opened."""
    p = _open["panel"]
    if p is not None:
        p.seen, p._usage, p.styles.key, p.styles.editing = None, (None, {}), None, None


def act(name):
    p = open_panel()
    if name == "edit_style":
        p.edit_style()
    elif name == "detach":
        p.detach()
    elif name == "change_type":
        p.show("properties")
        p.say("Choose another type in the first box.")
