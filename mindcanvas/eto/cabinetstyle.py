"""The cabinet style window (MCCabinetStyle).

Left: the styles as pictures. Click one: it becomes the active style (the next MCCabinet uses it) and the
selected cabinets take it. Right: its look. Changing a value changes the style, and every run that uses
it follows. "Only these cabinets" detaches the selected runs first, so the change stays with them;
"Follow the style again" undoes that. Pick from... takes the style (and a detached look) of cabinets you
click. New... copies the look into a new style; Reset takes a style of the plugin back to how it came."""

import Eto.Drawing as drawing
import Eto.Forms as forms
import Rhino
import scriptcontext

from .. import library, meta, props, units
from ..cabinets import edit
from ..cabinets import style as cabstyle
from . import tiles
from . import widgets as w

TILE_W, TILE_H = 132, 84
COLS = 2
NEXT = (0, 120, 215)
PLAIN = (200, 200, 200)
PICK_KEY = "mindcanvas.cabinetstyle.pick"
SAME = "(same as the doors)"
_OPEN = []


def materials(lib, prefix):
    return sorted(m for m in lib.data["materials"] if m.startswith(prefix)
                  and not (prefix == "Cabinet " and m.startswith(("Cabinet Pull", "Cabinet Interior", "Cabinet Dimensions"))))


class CabinetStyleWindow(object):
    def __init__(self, doc, lib=None, name=None, drivers=()):
        from ..cmd import ui
        self.doc, self.lib = doc, lib or library.get()
        self.ids = [d.Id for d in drivers]
        ds = self.drivers()
        self.name = name or (meta.get(ds[0], meta.ASSEMBLY) if ds else ui.current_assembly(self.lib, edit.KIND, doc))
        self._quiet = self._closed = False
        self._seen = None
        self._build()
        self.refresh()

    def drivers(self):
        out = [self.doc.Objects.FindId(i) for i in self.ids]
        return [d for d in out if d is not None and not d.IsDeleted and meta.get(d, meta.TYPE) == edit.KIND]

    def detached(self):
        ds = self.drivers()
        return bool(ds) and all(edit.is_detached(d) for d in ds)

    def look(self):
        """The values shown: the selected detached run's own, else the style's."""
        if self.detached():
            return edit.style_of(self.lib, self.drivers()[0])
        return cabstyle.merged(self.lib.assembly(self.name))

    # -- layout --------------------------------------------------------------------------------------------
    def _build(self):
        self.tiles_panel = forms.Panel()
        scroll = forms.Scrollable()
        scroll.Content = self.tiles_panel
        scroll.Width = COLS * (TILE_W + 10) + 26
        scroll.Border = getattr(forms.BorderType, "None")
        self.fields = {}
        lay = forms.DynamicLayout()
        lay.Spacing = drawing.Size(6, 4)
        lay.Padding = drawing.Padding(6)
        self.lb_name = w.label("", bold=True)
        self.lb_who = w.label("", wrap=True)
        lay.AddRow(self.lb_name)
        lay.AddRow(self.lb_who)
        self.ck_only = w.checkbox("Only these cabinets", False, self.on_only)
        lay.AddRow(self.ck_only)
        grid = forms.DynamicLayout()
        grid.Spacing = drawing.Size(6, 4)
        for key, label, kind, choices in cabstyle.LABELS:
            if kind == "length":
                c = w.entry("", self._typed(key), 150)
            else:
                c = w.dropdown([""], 0, self._picked(key), 190)
            self.fields[key] = c
            grid.AddRow(w.label(label), c)
        lay.AddRow(grid)
        self.lb_status = w.label("", wrap=True)
        lay.AddRow(self.lb_status)
        lay.AddRow(None)
        right = forms.Panel()
        right.Content = lay
        self.bt_reset = w.button("Reset", self.on_reset)
        bottom = w.rows((w.button("New...", self.on_new), self.bt_reset, w.button("Pick from...", self.on_pick), None,
                         w.button("Close", self.close)))
        mid = forms.TableLayout()
        mid.Rows.Add(forms.TableRow(forms.TableCell(scroll, False), forms.TableCell(right, True)))
        mid.Rows[0].ScaleHeight = True
        root = forms.TableLayout()
        root.Rows.Add(forms.TableRow(forms.TableCell(mid, True)))
        root.Rows[0].ScaleHeight = True
        root.Rows.Add(forms.TableRow(forms.TableCell(bottom, True)))
        self.form = forms.Form()
        self.form.Title = "Mind Canvas - Cabinet Styles"
        self.form.Resizable = True
        self.form.Size = drawing.Size(690, 700)
        self.form.Content = root
        self.form.Closed += self._closed_evt
        self._idle = lambda s, e: self.follow()

    def _tiles(self):
        lay = forms.DynamicLayout()
        lay.Spacing = drawing.Size(6, 6)
        row = []
        for n in edit.style_names(self.lib):
            row.append(self._tile(n))
            if len(row) == COLS:
                lay.AddRow(*row)
                row = []
        if row:
            lay.AddRow(*(row + [None] * (COLS - len(row))))
        lay.AddRow(None)
        self.tiles_panel.Content = lay

    def _tile(self, name):
        view = forms.ImageView()
        view.Image = tiles.bitmap(self.lib, edit.KIND, name, TILE_W, TILE_H)
        view.Size = drawing.Size(TILE_W, TILE_H)
        frame = forms.Panel()
        frame.Padding = drawing.Padding(2)
        rgb = NEXT if name == self.name else PLAIN
        frame.BackgroundColor = drawing.Color.FromArgb(rgb[0], rgb[1], rgb[2], 255)
        frame.Content = view
        box = forms.StackLayout()
        box.Items.Add(forms.StackLayoutItem(frame))
        lb = w.label(name.replace("Cabinet - ", ""))
        lb.Width = TILE_W
        box.Items.Add(forms.StackLayoutItem(lb))
        view.MouseDown += lambda s, e: self.on_tile(name)
        lb.MouseDown += lambda s, e: self.on_tile(name)
        return box

    # -- state -> controls -----------------------------------------------------------------------------------
    def refresh(self, status="", error=False):
        self._quiet = True
        try:
            look, ds = self.look(), self.drivers()
            self._tiles()
            self.lb_name.Text = self.name.replace("Cabinet - ", "")
            users = sum(1 for d in edit.runs(self.doc, self.name) if not edit.is_detached(d))
            sel = "{} selected. ".format(props.kind_label(edit.KIND, len(ds)).capitalize()) if ds else ""
            self.lb_who.Text = sel + ("Detached: changes stay with them." if self.detached() else
                                      "Used by {}. Changes reach all of them.".format(props.kind_label(edit.KIND, users)))
            self.ck_only.Enabled = bool(ds)
            self.ck_only.Checked = self.detached()
            self.bt_reset.Enabled = edit.is_changed(self.lib, self.name)
            self.values = {}
            for key, _, kind, choices in cabstyle.LABELS:
                c, v = self.fields[key], look[key]
                if kind == "length":
                    c.Text = units.format_inches(v)
                    continue
                if kind == "material":
                    vals = materials(self.lib, choices)
                    shown = [cabstyle.finish_name(m) if key != "front_material" and key != "upper_material" else
                             m.replace("Cabinet ", "") for m in vals]
                    if key == "upper_material":
                        vals, shown = [None] + vals, [SAME] + shown
                    if v not in vals:
                        vals, shown = vals + [v], shown + [str(v)]
                else:
                    vals = list(choices)
                    shown = [cabstyle.NAMES.get(x, props.label(x)) if key == "front" else props.label(x) for x in vals]
                self.values[key] = vals
                c.DataStore = shown
                c.SelectedIndex = vals.index(v)
            self.lb_status.Text = status
            self.lb_status.TextColor = drawing.Color.FromArgb(*((215, 40, 40, 255) if error else (110, 114, 120, 255)))
        finally:
            self._quiet = False
        self._seen = self._stamp()

    def _stamp(self):
        return (getattr(self.lib, "version", None), tuple((str(d.Id), meta.get(d, meta.ASSEMBLY), meta.get(d, meta.PARAMS)) for d in self.drivers()))

    def follow(self):
        """The selection moved to other cabinets, or something else changed these."""
        if self._closed or self._quiet:
            return
        ds = [d for d in props.selected(self.doc) if meta.get(d, meta.TYPE) == edit.KIND]
        if ds and [d.Id for d in ds] != self.ids:
            self.ids = [d.Id for d in ds]
            self.name = meta.get(ds[0], meta.ASSEMBLY)
            self.refresh()
        elif self._stamp() != self._seen:
            ds = self.drivers()
            if ds:
                self.name = meta.get(ds[0], meta.ASSEMBLY)
            if self.name not in edit.style_names(self.lib):
                self.name = edit.style_names(self.lib)[0]
            self.refresh()

    # -- changes ----------------------------------------------------------------------------------------------
    def _run(self, label, fn, done=None):
        """fn() as one undo step; its message, or the reason it was refused, goes to the status line."""
        try:
            with edit.undo(self.doc, label):
                out = fn()
        except Exception as ex:
            self.refresh(str(ex), True)
            return None
        self.doc.Views.Redraw()
        n = len(out) if isinstance(out, list) else 0
        self.refresh(done or ("Updated {}.".format(props.kind_label(edit.KIND, n)) if n else ""))
        return out

    def _change(self, key, value):
        ds = self.drivers()
        if self.detached():
            self._run("cabinet look", lambda: [edit.detach(self.doc, self.lib, d, {key: value}) for d in ds])
        else:
            self._run("cabinet style", lambda: edit.edit_style(self.doc, self.lib, self.name, {key: value}))

    def _typed(self, key):
        def h():
            c = self.fields.get(key)
            if c is None or self._quiet or c.Text.strip() == units.format_inches(self.look()[key]):
                return
            self._change(key, c.Text.strip())
        return h

    def _picked(self, key):
        def h():
            c = self.fields.get(key)
            if c is None or self._quiet or not 0 <= c.SelectedIndex < len(self.values.get(key, [])):
                return
            v = self.values[key][c.SelectedIndex]
            if v != self.look()[key]:
                self._change(key, v)
        return h

    def on_tile(self, name):
        from ..cmd import ui
        self.name = name
        ui.set_current_assembly(edit.KIND, name, self.doc)
        ds = [d for d in self.drivers() if meta.get(d, meta.ASSEMBLY) != name or edit.is_detached(d)]
        if ds:
            self._run("cabinet style", lambda: edit.set_style(self.doc, self.lib, ds, name))
        else:
            self.refresh()

    def on_only(self):
        if self._quiet:
            return
        ds = self.drivers()
        if self.ck_only.Checked:
            self._run("detach cabinets", lambda: [edit.detach(self.doc, self.lib, d) for d in ds], "Detached. Changes stay with these cabinets.")
        else:
            self._run("attach cabinets", lambda: [edit.attach(self.doc, self.lib, d) for d in ds], "They follow the style again.")

    def on_new(self):
        ok, name = Rhino.UI.Dialogs.ShowEditBox("Mind Canvas - Cabinet Styles", "Name of the new style",
                                                self.name + " 2", False)
        if not ok or not name:
            return
        look, ds = self.look(), self.drivers()

        def fn():
            n = edit.new_style(self.doc, self.lib, self.name, name, look)
            self.name = n
            return edit.set_style(self.doc, self.lib, ds, n) if ds else None
        self._run("new cabinet style", fn, "Made '{}'.".format(name.strip()))

    def on_reset(self):
        self._run("reset cabinet style", lambda: edit.reset_style(self.doc, self.lib, self.name), "Back to how it came.")

    def on_pick(self):
        """Click other cabinets: the selected ones take their look (cmd/cabinetstyle.py)."""
        scriptcontext.sticky[PICK_KEY] = [str(i) for i in self.ids]
        if not Rhino.RhinoApp.RunScript("_MCCabinetStyle", False):
            scriptcontext.sticky.pop(PICK_KEY, None)

    # -- window ---------------------------------------------------------------------------------------------------
    def _closed_evt(self, sender, e):
        self._closed = True
        Rhino.RhinoApp.Idle -= self._idle
        if self in _OPEN:
            _OPEN.remove(self)

    def close(self):
        self.form.Close()

    def show(self):
        self.form.Owner = w.owner()
        _OPEN.append(self)
        Rhino.RhinoApp.Idle += self._idle
        self.form.Show()


def open_editor(doc, lib=None, name=None, drivers=()):
    """One window at a time; it follows the selection."""
    for ed in list(_OPEN):
        if not ed._closed:
            if drivers:
                ed.ids = [d.Id for d in drivers]
                ed.name = meta.get(drivers[0], meta.ASSEMBLY)
            if name:
                ed.name = name
            ed.refresh()
            ed.form.BringToFront()
            return ed
    ed = CabinetStyleWindow(doc, lib, name, drivers)
    ed.show()
    return ed
