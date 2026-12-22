"""The box that opens on a dimension's number. Type 12' 6", 12 6 or 150" and press Enter; Esc puts it back.
While you type, the wall's new place shows as an outline (nothing is rebuilt until Enter). A value that can't
be used keeps the box open and says why. Clicking somewhere else applies what you typed, like Enter."""

import Eto.Drawing as drawing
import Eto.Forms as forms
import Rhino

from .. import enums, launch, library, theme
from . import kit
from . import widgets as w

HINT = "Enter applies, Esc cancels"
_open = {"box": None}


class DimBox(object):
    def __init__(self, doc, view, label):
        from ..viewport import overlay
        self.doc, self.view, self.label, self.overlay = doc, view, label, overlay
        self.lib = library.get()
        self.done = False
        self.field = kit.Field(lambda: label.text, self.write, width=150, height=30, align="left", on_text=self.typed)
        self.note = kit.label(HINT, "note", "color.text.muted", wrap=190)
        self.form = forms.Form()
        self.form.WindowStyle = enums.none(forms.WindowStyle)
        self.form.ShowInTaskbar = False
        self.form.Minimizable = self.form.Maximizable = self.form.Resizable = False
        self.form.Topmost = False
        self.form.BackgroundColor = kit.tok("color.surface.panel")
        self.form.Content = kit.stack(self.field.control, self.note, spacing=4, padding=6)
        self.field.box.KeyDown += self._key
        self.form.Shown += lambda s, e: self._shown()
        self.form.LostFocus += lambda s, e: self._left()
        self.form.Closed += lambda s, e: self._closed()

    def show(self, at=None):
        self.field.load()
        st = self.overlay.state()
        st["edit"], st["hover"] = self.label, None
        at = at or forms.Mouse.Position
        self.form.Owner = w.owner()
        self.form.Location = drawing.Point(int(at.X) - 70, int(at.Y) - 18)
        self.form.Show()
        self.view.Redraw()

    def _shown(self):
        self.field.box.Focus()
        self.field.box.SelectAll()

    def typed(self, text):
        """A light outline of the result; only plan numbers are worked out here."""
        from ..viewport import dims
        polys, why = dims.preview(self.doc, self.lib, self.label, text)
        self.note.Text = why or HINT
        self.overlay.state()["preview"] = polys
        self.view.Redraw()

    def write(self, text):
        from ..viewport import dims
        try:
            msg = dims.commit(self.doc, self.lib, self.label, text)
        except Exception as ex:
            self.note.Text = str(ex)
            raise
        self.close()
        if msg:
            self.overlay.say(msg)

    def _key(self, s, e):
        if e.Key == forms.Keys.Escape:
            e.Handled = True
            self.close()
        elif e.Key == forms.Keys.Enter and self.field.box.Text.strip() == self.field.loaded:
            e.Handled = True
            self.close()

    def _left(self):
        """Another window has the focus: apply what was typed, or just close when it can't be."""
        if self.done:
            return
        launch.later(self._apply_or_close)

    def _apply_or_close(self):
        if self.done:
            return
        if self.field.box.Text.strip() not in ("", self.field.loaded):
            self.field.commit()
            if self.field.error:
                self.overlay.say(self.field.error, True)
        self.close()

    def close(self):
        if not self.done:
            self.done = True
            self.field.busy = True          # the text box's own LostFocus has nothing left to do
            self.form.Close()

    def _closed(self):
        self.done = True
        if _open["box"] is self:
            _open["box"] = None
        st = self.overlay.state()
        st["edit"], st["preview"], st["dirty"] = None, [], True
        try:
            self.overlay.keep(self.doc, self.label.driver_id)
            self.doc.Views.Redraw()
            Rhino.RhinoApp.SetFocusToMainWindow()
        except Exception:
            pass                            # the model is closing


def close():
    """The model closes or the UI goes off: drop the box without applying it."""
    b = _open["box"]
    if b is not None:
        b.close()


def open_at_mouse(doc, view, label):
    close()
    b = _open["box"] = DimBox(doc, view, label)
    b.show()
    return b
