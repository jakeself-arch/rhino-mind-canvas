"""The cabinet window (MCCabinets): a run drawn as an elevation (cabinets/elevation.py).

Click a cabinet: choose what it is, type its width (Enter; "equal" or empty shares the run again), Hold keeps
it exactly where it is. Drag a placed cabinet along the run (Shift: hold it there). Equalize drops every
typed width. Above: what the wall cabinets of the whole run are, open shelves too; Shelves: how many
above each other. Keys: left / right arrow the next cabinet, Enter its width, Del back to an equal one,
Ctrl+Z / Ctrl+Y. The model follows each finished change, one undo step each."""

import Eto.Drawing as drawing
import Eto.Forms as forms
import Rhino

from .. import library, meta
from ..cabinets import catalog as cat
from ..cabinets import edit
from ..cabinets import elevation, look
from ..kinds import cabinet as cabkind
from . import cabinetview
from . import widgets as w

_OPEN = []


def _later(fn):
    def _once(sender, e):
        Rhino.RhinoApp.Idle -= _once
        try:
            fn()
        except Exception as ex:
            print("Mind Canvas cabinet window: {}".format(ex))
    Rhino.RhinoApp.Idle += _once


class CabinetWindow(object):
    def __init__(self, doc, driver, lib=None, width=1000, height=430):
        self.doc, self.lib, self.id = doc, lib or library.get(), driver.Id
        self._quiet = self._closed = self._waiting = False
        self.ctl = self._controller(width, height)
        self.applied = self.ctl.params
        self.serial = self._stamp()
        self._build(width, height)
        self.refresh()

    # -- the model ----------------------------------------------------------------------------------
    def driver(self):
        d = self.doc.Objects.FindId(self.id)
        return None if d is None or d.IsDeleted else d

    def _stamp(self):
        """Changes when the run changes in the model (its line, settings or style)."""
        d = self.driver()
        if d is None:
            return None
        g = d.Geometry
        return (meta.get(d, meta.PARAMS), meta.get(d, meta.ASSEMBLY), tuple(round(v, 6) for p in (g.PointAtStart, g.PointAtEnd)
                                                                         for v in (p.X, p.Y, p.Z)), round(g.GetLength(), 6))

    def _controller(self, width, height):
        d = self.driver()
        prm = meta.params(d)
        ctx = edit.context(self.doc, self.lib, d)
        near = cabkind.nearby_openings(self.doc, d.Geometry, ctx.base_z, ctx.s) if ctx.run.st["openings"] else []
        return elevation.Controller(cabkind.points(d.Geometry, ctx.s, ctx.tol), prm, ctx.style, near, width, height)

    def follow(self):
        """Something else changed the run (a handle, Properties, Undo): show it as it is now."""
        if self._closed or self._waiting or self.ctl.drag is not None:
            return
        now = self._stamp()
        if now == self.serial:
            return
        if now is None:
            return self.form.Close()
        old = self.ctl
        try:
            self.ctl = self._controller(old.W, old.H)
        except Exception as ex:
            old.status, old.error = str(ex), True
            self.serial = now
            return self.refresh()
        self.ctl.sel = old.sel
        self.view.ctl, self.applied, self.serial = self.ctl, self.ctl.params, now
        self.refresh()

    def push(self):
        """Give the model the window's run (on the next Idle, once for quick edits)."""
        if self._waiting:
            return
        self._waiting = True
        _later(self._apply)

    def _apply(self):
        self._waiting = False
        d = self.driver()
        if self._closed or d is None or self.ctl.params == self.applied:
            return
        c = self.ctl
        try:
            with edit.undo(self.doc, "cabinets"):
                r = edit.commit(self.doc, self.lib, d, dict(c.params))
            self.applied = c.params
            if not c.error and r.warnings:
                c.status = r.warnings[0]
        except Exception as ex:
            c.undo()
            c.status, c.error = str(ex), True
        self.serial = self._stamp()
        self.doc.Views.Redraw()
        self.refresh()

    # -- layout ----------------------------------------------------------------------------------------
    def _build(self, width, height):
        self.view = cabinetview.ElevationView(self.ctl, self.on_view, self.on_width_clicked, width, height)
        self.lb_run = w.label("", bold=True)
        self.dd_type = w.dropdown([""], 0, self.on_type, 210)
        self.tb_width = w.textbox("", None, 80)
        self.tb_width.KeyDown += self._width_key
        self.tb_width.LostFocus += lambda s, e: self.on_width()
        self.ck_hold = w.checkbox("Hold in place", False, self.on_hold)
        self.dd_run = w.dropdown([r.capitalize() for r in cat.RUN_NAMES], 0, self.on_run, 110)
        self.tb_widest = w.entry("", self.on_widest, 70)
        self.above = [t.key for t in cat.fills(cat.UPPER)]
        self.dd_above = w.dropdown([cat.label(k) for k in self.above], 0, self.on_above, 170)
        self.tb_shelves = w.entry("", self.on_shelves, 50)
        self.dd_dims = w.dropdown(["Off", "Plan", "Elevation", "Both"], 0, self.on_dims, 95)
        self.lb_status = w.label("", wrap=True)
        top = w.rows((self.lb_run, None, w.label("Run"), self.dd_run, w.label("Widest"), self.tb_widest,
                      w.label("Dimensions"), self.dd_dims, w.button("Equalize", self.on_equalize),
                      w.button("Style...", self.on_style)),
                     (w.label("Above"), self.dd_above, w.label("Shelves (0 = auto)"), self.tb_shelves, None))
        bottom = w.rows((w.label("Cabinet"), self.dd_type, w.label("Width"), self.tb_width, w.button("Equal", self.on_equal),
                         self.ck_hold, w.button("Clear", self.on_clear), None,
                         w.button("Undo", self.on_undo), w.button("Redo", self.on_redo), w.button("Close", self.close)),
                        self.lb_status)
        root = forms.TableLayout()
        root.Rows.Add(forms.TableRow(forms.TableCell(top, True)))
        root.Rows.Add(forms.TableRow(forms.TableCell(self.view.control, True)))
        root.Rows[1].ScaleHeight = True
        root.Rows.Add(forms.TableRow(forms.TableCell(bottom, True)))
        self.form = forms.Form()
        self.form.Title = "Mind Canvas - Cabinets"
        self.form.Resizable = True
        self.form.MinimumSize = drawing.Size(760, 360)
        self.form.Size = drawing.Size(width + 20, height + 150)
        self.form.Content = root
        self.form.Closed += self._closed_evt
        self._idle = lambda s, e: self.follow()

    def refresh(self):
        c = self.ctl
        self._quiet = True
        try:
            st = c.run.st
            self.lb_run.Text = c.summary()
            self.dd_run.SelectedIndex = cat.RUN_NAMES.index(st["run"])
            self.dd_dims.SelectedIndex = cat.DIMS.index(st["dims"])
            self.tb_widest.Text = elevation.fmt(st["max_width"])
            self.dd_above.Enabled = bool(st["uppers"])
            self.dd_above.SelectedIndex = self.above.index(st["upper_fill"]) if st["upper_fill"] in self.above else -1
            self.tb_shelves.Text = str(st["shelf_count"])
            i = c.info()
            on = i is not None
            for ctrl in (self.dd_type, self.tb_width, self.ck_hold):
                ctrl.Enabled = on
            self.types = [t[0] for t in i["types"]] if on else []
            self.dd_type.DataStore = [t[1] for t in i["types"]] if on else ["Click a cabinet"]
            self.dd_type.SelectedIndex = self.types.index(i["type"]) if on and i["type"] in self.types else 0
            self.tb_width.Text = i["width"] if on else ""
            self.ck_hold.Checked = bool(on and i["pin"])
            self.lb_status.Text = c.status or ("" if on else "Click a cabinet to change it, or its width to type a new one.")
            self.lb_status.TextColor = cabinetview._c(look.color("error" if c.error else "muted"))
        finally:
            self._quiet = False
        self.view.redraw()

    # -- handlers ------------------------------------------------------------------------------------------
    def on_view(self, edited):
        if edited:
            self.push()
        self.refresh()

    def _do(self, fn, *args):
        if self._quiet or self._closed:
            return
        if fn(*args):
            self.push()
        self.refresh()

    def on_type(self):
        if not self._quiet and 0 <= self.dd_type.SelectedIndex < len(self.types):
            self._do(self.ctl.set_type, self.types[self.dd_type.SelectedIndex])

    def on_width_clicked(self):
        if self.ctl.unit() is not None:
            self.tb_width.Focus()
            self.tb_width.SelectAll()

    def _width_key(self, sender, e):
        if e.Key == forms.Keys.Enter:
            e.Handled = True
            self.on_width()
            self.view.control.Focus()

    def on_width(self):
        i = self.ctl.info()
        if self._quiet or i is None or self.tb_width.Text.strip() == i["width"]:
            return
        self._do(self.ctl.set_width, self.tb_width.Text)

    def on_equal(self):
        self._do(self.ctl.set_width, "")

    def on_hold(self):
        self._do(self.ctl.set_pin, bool(self.ck_hold.Checked))

    def on_clear(self):
        self._do(self.ctl.remove)

    def on_equalize(self):
        self._do(self.ctl.equalize)

    def on_undo(self):
        self._do(self.ctl.undo)

    def on_redo(self):
        self._do(self.ctl.redo)

    def on_run(self):
        if self._quiet:
            return
        name = cat.RUN_NAMES[self.dd_run.SelectedIndex]

        def fn():
            def change(p):
                out = dict((k, v) for k, v in p.items() if k not in edit.PRESET_KEYS)
                out["run"] = name
                return out
            return self.ctl.edit(change)
        self._do(fn)

    def on_widest(self):
        if not self._quiet and self.tb_widest.Text.strip() != elevation.fmt(self.ctl.run.st["max_width"]):
            self._do(self.ctl.set, "max_width", self.tb_widest.Text.strip())

    def on_above(self):
        if not self._quiet and self.dd_above.SelectedIndex >= 0:
            self._do(self.ctl.set, "upper_fill", self.above[self.dd_above.SelectedIndex])

    def on_shelves(self):
        t = self.tb_shelves.Text.strip()
        if not self._quiet and t != str(self.ctl.run.st["shelf_count"]):
            self._do(self.ctl.set, "shelf_count", t or None)

    def on_dims(self):
        if not self._quiet:
            v = cat.DIMS[self.dd_dims.SelectedIndex]
            self._do(self.ctl.set, "dims", None if v == "none" else v)

    def on_style(self):
        from . import cabinetstyle
        d = self.driver()
        if d is not None:
            cabinetstyle.open_editor(self.doc, self.lib, drivers=[d])

    # -- window ----------------------------------------------------------------------------------------------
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
        self.view.control.Focus()


def open_editor(doc, driver, lib=None):
    for ed in list(_OPEN):
        if ed.id == driver.Id and not ed._closed:
            ed.form.BringToFront()
            return ed
    ed = CabinetWindow(doc, driver, lib)
    ed.show()
    return ed
