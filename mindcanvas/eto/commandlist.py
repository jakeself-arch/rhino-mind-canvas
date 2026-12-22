"""The Commands tab: every Rhino Mind command with its short key and what it does, in groups. A click starts it;
typing in the box on top narrows the list. It reads uicommands, like the search and the toolbar."""

from .. import launch, theme, uicommands
from . import kit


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


class CommandRows(kit.Drawn):
    """The list, in one control. Its height follows from what is in it."""

    def __init__(self, tab):
        super(CommandRows, self).__init__(None, 200)
        self.tab, self.groups = tab, []
        self.places, self.laid = [], None       # (top, height, command or None, text, lines, key width)

    def set(self, groups):
        if groups != self.groups:
            self.groups, self.laid = groups, None
            self.redraw()

    def layout(self, g, w):
        y, out = 0.0, []
        for title, cmds in self.groups:
            out.append((y, 28.0, None, title, [], 0.0))
            y += 28.0
            for c in cmds:
                kw = g.MeasureString(kit.font("key"), c.key).Width + 12 if c.key else 0.0
                ls = lines(g, c.about, "note", w - 18)
                h = 26.0 + 17.0 * len(ls) + 6.0
                out.append((y, h, c, c.name, ls, kw))
                y += h
            y += 8.0
        self.places, self.laid = out, w
        if abs(self.control.Height - y) > 1:
            self.control.Height = int(max(40.0, y))

    def where(self, x, y):
        for i, p in enumerate(self.places):
            if p[0] <= y < p[0] + p[1]:
                return i
        return -1

    def paint(self, g, w, h):
        if self.laid != w:
            self.layout(g, w)
        if not self.groups:
            kit.text(g, "No command matches that.", "body", theme.rgba("color.text.muted"), 0, 0, w, 30)
            return
        over, on = self.where(*self.at) if self.hover else -1, launch.tool()
        for i, (y, rh, c, name, ls, kw) in enumerate(self.places):
            if c is None:
                f = theme.font("section")
                kit.text(g, name.upper() if f.capitals else name, "section", theme.rgba("color.text.muted"), 0, y + 4, w, 24)
                continue
            if i == over or c.command == on:
                kit.rounded(g, 0, y, w, rh - 2, theme.num("radius.control"), theme.rgba("color.surface.hover"))
            kit.text(g, name, "body_strong", theme.rgba("color.text.primary"), 9, y + 4, w - kw - 26, 20)
            if kw:
                kh = theme.num("size.key_hint")
                kit.rounded(g, w - 8 - kw, y + 5, kw, kh, theme.num("radius.small") * 0.8, None, theme.rgba("color.line.key_hint"))
                kit.text(g, c.key, "key", theme.rgba("color.text.secondary"), w - 8 - kw, y + 5, kw, kh, "center")
            for k, s in enumerate(ls):
                kit.text(g, s, "note", theme.rgba("color.text.muted"), 9, y + 24 + 17 * k, w - 14, 17)

    def click(self, x, y):
        i = self.where(x, y)
        if i >= 0 and self.places[i][2] is not None:
            launch.command(self.places[i][2].command)


class CommandsTab(object):
    def __init__(self, panel):
        from . import search
        self.panel, self.installed = panel, search.installed()
        self.box = kit.Field(lambda: "", lambda t: None, width=0, hint="Type to narrow the list", align="left", on_text=lambda t: self.refresh())
        self.box.on_enter = self.first
        self.rows = CommandRows(self)
        self.control = kit.stack(self.box.control, self.rows.control)

    def refresh(self):
        self.rows.set(uicommands.grouped(self.installed, self.box.box.Text or ""))

    def first(self):
        """Enter starts the first one left in the list."""
        found = uicommands.search(self.box.box.Text or "", self.installed) if (self.box.box.Text or "").strip() else []
        if found:
            launch.command(found[0].command)
