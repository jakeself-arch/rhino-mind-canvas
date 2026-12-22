"""The Commands tab: find a command by what it does. A search box that stays on top, what fits the selection, the commands you
keep and the last ones used, and all others in groups that open one at a time. findcommand.py decides what shows, for this list
and for Ctrl+K."""

import os

import Eto.Forms as forms
import Rhino

from .. import findcommand, launch, library, props, selection, shortlist, theme, uicommands
from . import kit

HINT = "Find a command"
PIN = 26.0                      # the + of a row


def installed():
    folder = os.path.join(library.ROOT, "commands")
    try:
        return [f[:-3] for f in os.listdir(folder) if f.startswith("MC") and f.endswith(".py")]
    except OSError:
        return []


def finder():
    return findcommand.Finder(uicommands.grouped(installed()))


def show(find, text):
    """Lay a finder out with what is selected, kept and used last."""
    doc = Rhino.RhinoDoc.ActiveDoc
    groups = props.by_kind(selection.drivers(doc)) if doc is not None else []
    kind, n = (groups[0][0], len(groups[0][1])) if groups else (None, 0)
    title = "For {} {}".format("this" if n == 1 else "these", props.kind_name(kind, n)) if kind else None
    find.show(text, launch.recent(), shortlist.kept(), kind, title)


def lines(g, s, style, w):
    """s broken into lines that fit w."""
    f, out, now = kit.font(style), [], ""
    for word in s.split():
        t = (now + " " + word).strip()
        if now and g.MeasureString(f, t).Width > w:
            out.append(now)
            now = word
        else:
            now = t
    return out + [now] if now else out


def key_width(g, c):
    return g.MeasureString(kit.font("key"), c.key).Width + 12 if c.key else 0.0


class Rows(kit.Drawn):
    """The list, in one control. Its height follows from what is in it."""

    keyboard = False                            # the keys belong to the search box

    def __init__(self, tab):
        super(Rows, self).__init__(None, 200)
        self.tab, self.places, self.laid = tab, [], None        # places: (top, height, lines of the description, key width)

    def set(self):
        self.laid = None
        self.redraw()

    def layout(self, g, w):
        y, out, f = 0.0, [], self.tab.find
        group = False                           # inside an open group, or a result: with what it does
        for what, v in f.rows:
            ls, kw = [], 0.0
            if what == "head":
                y += 8.0 if out else 0.0
                h = 26.0
            elif what == "fold":
                h, group = theme.num("size.menu_row"), True
            elif what == "note":
                ls = lines(g, v, "note", w - 10)
                h = 17.0 * len(ls) + 16.0
            elif f.text or group:
                kw, ls = key_width(g, v), lines(g, v.about, "note", w - 18)
                h = 32.0 + 17.0 * len(ls)
            else:
                kw, h = key_width(g, v), 32.0
            out.append((y, h, ls, kw))
            y += h
        self.places, self.laid = out, w
        if abs(self.control.Height - y) > 1:
            self.control.Height = int(max(40.0, y))

    def where(self, x, y):
        """(row, True on its +)."""
        for i, p in enumerate(self.places):
            if p[0] <= y < p[0] + p[1]:
                right = self.control.Width - 8 - (p[3] + 4 if p[3] else 0)
                return i, i < len(self.tab.find.rows) and self.tab.find.rows[i][0] == "command" and right - PIN <= x < right and y < p[0] + 32
        return -1, False

    def _move(self, s, e):
        old = self.where(*self.at)
        super(Rows, self)._move(s, e)
        i, pin = self.where(*self.at)
        if (i, pin) == old and self.hover:
            return
        f = self.tab.find
        if f.usable(i) and i != f.at:
            f.at = i
            self.redraw()
        tip = ""
        if f.usable(i) and f.rows[i][0] == "command":
            c = f.rows[i][1]
            tip = c.about if not pin else "Let it go from the top" if c.command in shortlist.kept() else "Keep on top"
        if (self.control.ToolTip or "") != tip:
            self.control.ToolTip = tip

    def paint(self, g, w, h):
        if self.laid != w:
            self.layout(g, w)
        f, on, kept = self.tab.find, launch.tool(), shortlist.kept()
        ink, muted = theme.rgba("color.text.primary"), theme.rgba("color.text.muted")
        over = self.where(*self.at) if self.hover else (-1, False)
        for i, ((what, v), (y, rh, ls, kw)) in enumerate(zip(f.rows, self.places)):
            if what == "head":
                kit.text(g, v.upper() if theme.font("section").capitals else v, "section", muted, 0, y + 2, w, 22)
                continue
            if what == "note":
                for k, s in enumerate(ls):
                    kit.text(g, s, "note", muted, 9, y + 8 + 17 * k, w - 9, 17)
                continue
            if i == f.at or what == "command" and v.command == on:
                kit.rounded(g, 0, y, w, rh - 2, theme.num("radius.control"), theme.rgba("color.surface.hover"))
            if what == "fold":
                s = theme.num("icon.size.small")
                kit.text(g, v[0], "body_strong", ink, 9, y, w - 70, rh - 2)
                kit.text(g, str(v[1]), "note", muted, w - 60, y, 30, rh - 2, "right")
                kit.icon(g, "shut" if v[2] else "open", w - s - 8, y + 0.5 * (rh - 2 - s), s, muted)
                continue
            kit.text(g, v.name, "body_strong" if ls else "body", ink, 9, y + (4 if ls else 5), w - kw - 26 - PIN, 20)
            if kw:
                kh = theme.num("size.key_hint")
                kit.rounded(g, w - 8 - kw, y + 6, kw, kh, theme.num("radius.small") * 0.8, None, theme.rgba("color.line.key_hint"))
                kit.text(g, v.key, "key", theme.rgba("color.text.secondary"), w - 8 - kw, y + 6, kw, kh, "center")
            if i == over[0]:
                s = theme.num("icon.size.small")
                kit.icon(g, "close" if v.command in kept else "add", w - 12 - (kw + 4 if kw else 0) - 0.5 * (PIN + s) + 4, y + 15 - 0.5 * s, s,
                         ink if over[1] else muted)
            for k, s in enumerate(ls):
                kit.text(g, s, "note", muted, 9, y + 24 + 17 * k, w - 14, 17)

    def click(self, x, y):
        i, pin = self.where(x, y)
        if pin:
            shortlist.toggle(self.tab.find.rows[i][1].command)
            self.tab.refresh()
        else:
            self.tab.use(i)


class CommandsTab(object):
    def __init__(self, panel):
        self.panel, self.find = panel, finder()
        self.box = kit.SearchField(HINT, "Ctrl K", self.typed, self.key)
        self.rows = Rows(self)
        self.top, self.control = self.box.control, self.rows.control

    def refresh(self):
        show(self.find, self.box.text())
        self.rows.set()

    def typed(self, t):
        self.refresh()
        self.panel.scroll_to(0, 0)

    def ready(self):
        """The cursor in the box, so the next letter is a search."""
        self.box.focus()

    def key(self, k):
        """A key the box passes on. True when it did something."""
        K = forms.Keys
        if k in (K.Down, K.Up, K.PageDown, K.PageUp):
            self.find.step({K.Down: 1, K.Up: -1, K.PageDown: 6, K.PageUp: -6}[k])
            self.rows.redraw()
            self.follow()
        elif k == K.Enter:
            self.use(self.find.at)
        elif k == K.Escape:
            if self.box.text():
                self.box.clear()
            else:
                launch.focus()
        else:
            return False
        return True

    def follow(self):
        """The marked row stays in view."""
        i = self.find.at
        if 0 <= i < len(self.rows.places):
            y, h = self.rows.places[i][:2]
            self.panel.scroll_to(0 if i <= 1 else y, y + h)

    def use(self, i):
        if not self.find.usable(i):
            return
        what, v = self.find.rows[i]
        if what == "fold":
            self.find.fold(v[0])
            self.refresh()
            self.find.at = next((k for k, r in enumerate(self.find.rows) if r[0] == "fold" and r[1][0] == v[0]), -1)
            return
        self.box.clear()                        # the next search starts afresh
        launch.command(v.command)
