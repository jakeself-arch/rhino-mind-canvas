"""The updates window (MCGetUpdates) and the quiet look once a day. What it shows and does is updater.Session; this
draws it. Downloads run on their own thread and a timer brings the result, so Rhino stays free and nothing is
installed without a click.

    open_window()     current()     close()
    watch()           from shell.enable: mark the toolbar when a new version waits, look for one once a day
"""

import Eto.Drawing as drawing
import Eto.Forms as forms

from .. import enums, theme, uicommands, updater
from . import kit
from . import widgets as w

WIDTH = 380
INNER = WIDTH - 40
UPDATE = uicommands.Command("Update ready", "", "MCGetUpdates", "A new version is ready. Click to see what changed.", icon="update")
_open = {"window": None, "timer": None, "left": None}       # left: an install that runs on after its window closed


class Window(object):
    def __init__(self, session=None):
        s = self.session = session or updater.Session()
        self.name, self.note = kit.label("", "title", wrap=INNER), kit.label("", "note", "color.text.muted", wrap=INNER)
        self.channel = kit.Segments([(c, updater.TITLES[c]) for c in ("main", "test")], s.channel, self.pick)
        self.headline, self.detail = kit.label("", "body_strong", wrap=INNER), kit.label("", "note", "color.text.secondary", wrap=INNER)
        self.list = forms.Scrollable()
        self.list.Border = enums.none(forms.BorderType)
        self.list.ExpandContentHeight = False
        self.list.BackgroundColor = kit.tok("color.surface.panel")
        self.main, self.back = kit.Button("", self.go, strong=True), kit.Button("", self.go_back)
        self.auto = kit.Check("Look for a new version once a day", updater.options()["auto"], self.set_auto)
        top = kit.stack(kit.label("Running now", "section", "color.text.muted"), self.name, self.note, self.channel.control,
                        kit.divider(), self.headline, self.detail)
        top.Padding = drawing.Padding(18, 14, 18, 6)
        foot = kit.stack(self.main.control, self.back.control, kit.divider(), self.auto.control)
        foot.Padding = drawing.Padding(18, 8, 18, 14)
        t = forms.TableLayout()
        for c, tall in ((top, False), (self.list, True), (foot, False)):
            r = forms.TableRow()
            r.ScaleHeight = tall
            r.Cells.Add(forms.TableCell(c, True))
            t.Rows.Add(r)
        f = self.form = forms.Form()
        f.Title = "Rhino Mind updates"
        f.WindowStyle = forms.WindowStyle.Utility
        f.ShowInTaskbar = f.Minimizable = f.Maximizable = False
        f.Resizable = True
        f.BackgroundColor = kit.tok("color.surface.panel")
        f.MinimumSize = drawing.Size(WIDTH, 360)
        f.Size = drawing.Size(WIDTH + 16, 560)
        f.Content = t
        f.Closed += lambda s, e: self.closed()
        self.timer = forms.UITimer()
        self.timer.Interval = 0.1
        self.timer.Elapsed += lambda s, e: self.tick()
        self.shown, self.gone = None, False
        self.refresh()

    # what it shows
    def refresh(self):
        s = self.session
        self.name.Text, self.note.Text = s.running_label(), s.running_note()
        self.channel.set(s.channel)
        self.channel.enable(not s.busy())
        self.headline.Text, self.detail.Text = s.headline(), s.detail()
        self.detail.Visible = bool(s.detail())
        for b, what in ((self.main, s.main_button()), (self.back, s.back_button())):
            if what:
                b.set_text(what[0])
            b.control.Visible = bool(what)
        changes = s.changes()
        if changes != self.shown:
            self.shown = changes
            self.list.Content = self._changes(changes)

    def _changes(self, changes):
        out = [kit.label("What changed", "section", "color.text.muted")] if changes else []
        for heading, lines in changes:
            if heading:
                out.append(kit.label(heading, "body_strong", wrap=INNER - 24))
            out += [kit.label(x, "body", "color.text.secondary", wrap=INNER - 24) for x in lines]
        c = kit.stack(*out)
        c.Padding = drawing.Padding(18, 6, 18, 6)
        return c

    # what it does
    def _do(self, fn, *args):
        try:
            fn(*args)
        except Exception as ex:
            self.session.state, self.session.message, self.session.release = "failed", "{}.".format(str(ex).rstrip(".")), None
        self.refresh()
        if self.session.busy():
            self.timer.Start()

    def pick(self, channel):
        self._do(self.session.set_channel, channel)

    def go(self):
        what = self.session.main_button()
        if what:
            self._do(what[1])

    def go_back(self):
        self._do(self.session.back)
        mark()

    def set_auto(self, on):
        updater.set_options(auto=bool(on))
        self.auto.set(bool(on))

    def tick(self):
        try:
            changed = self.session.tick()
        except Exception as ex:
            self.session.job = None
            self.session.state, self.session.message, changed = "failed", "{}.".format(str(ex).rstrip(".")), True
        if changed:
            if not self.gone:
                self.refresh()
            mark()
        if not self.session.busy():
            self.timer.Stop()
            if _open["left"] is self:
                _open["left"] = None

    def closed(self):
        """An install that runs goes on to its end (the timer stays); opening the window again shows it."""
        self.gone = True
        if self.session.busy():
            _open["left"] = self
        else:
            self.timer.Stop()
        if _open["window"] is self:
            _open["window"] = None

    def show(self):
        self.form.Owner = w.owner()
        self.form.Show()
        if self.session.busy():
            self.timer.Start()
        elif self.session.state == "start":
            self._do(self.session.look)


def current():
    return _open["window"]


def open_window():
    if _open["window"] is None:
        left, _open["left"] = _open["left"], None
        if left is not None:
            left.timer.Stop()
        try:
            _open["window"] = Window(left.session if left is not None else None)
            _open["window"].show()
        except Exception:                       # half a window is none: MCGetUpdates goes on in the command line
            half, _open["window"] = _open["window"], None
            if half is not None:
                half.timer.Stop()
            raise
    else:
        _open["window"].form.BringToFront()
    return _open["window"]


def close():
    """The UI goes off or Rhino closes."""
    if _open["window"] is not None:
        _open["window"].form.Close()
    if _open["timer"] is not None:
        _open["timer"].Stop()
        _open["timer"] = None


# -- once a day, quietly ---------------------------------------------------------------------------------------------
def mark():
    """A button at the end of the toolbar while a new version waits."""
    there = any(c.command == UPDATE.command for c in uicommands.TOOLBAR)
    if updater.waiting() and not there:
        uicommands.TOOLBAR.append(UPDATE)
    elif there and not updater.waiting():
        uicommands.TOOLBAR[:] = [c for c in uicommands.TOOLBAR if c.command != UPDATE.command]


def watch():
    mark()
    if _open["timer"] is not None or not updater.due():
        return
    job = updater.Job(lambda tell: updater.quiet_look())
    t = _open["timer"] = forms.UITimer()
    t.Interval = 0.25

    def tick():
        if job.poll(0.005):
            t.Stop()
            _open["timer"] = None
            mark()
    t.Elapsed += lambda s, e: tick()
    t.Start()
