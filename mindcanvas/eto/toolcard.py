"""The settings of the running command, in the panel (ask.py says which). They use the controls the Properties tab
uses: a check box for yes and no, segments for a few choices, a list for many, a box for a number or a name, a button
for a step. A value that can't be used keeps its text and says why; the command goes on with the old one.

    show(card)      from ask.py, each time the command waits. True when the panel shows it.
    tell(msg)       the last thing the command said, at the bottom of the panel

The controls are made once for a command and only get new values while it runs."""

import re

import Eto.Forms as forms

from .. import ask, launch, styles, theme
from . import kit

MAX_STYLES = 4
FOCUS_S = 0.05
CHAR_W, INNER_W = 6.2, 262      # about a letter of a name; what fits beside each other
PAIR_CHARS = 16                 # a button this long still fits beside another one
SEGMENT_CHARS = 30              # more letters than this don't fit side by side


def to_rhino():
    """What is typed next belongs to the view again."""
    launch.focus()


def prompt(card):
    """The prompt as the panel says it: the style in brackets and the Enter hint are for the command line, as the panel
    has the style list and a button for Enter."""
    return re.sub(r" (\[[^\]]*\]|\(Enter (when done|to finish)\))", "", card.prompt)


class Rows(kit.Drawn):
    """A list with every choice in view; the current one is marked."""

    def __init__(self, labels, now, fn):
        self.rh = theme.num("size.menu_row")
        super(Rows, self).__init__(None, self.rh * max(1, len(labels)))
        self.labels, self.now, self.fn = labels, now, fn

    def set(self, labels, now):
        if labels != self.labels:
            self.labels = labels
            self.control.Height = int(self.rh * max(1, len(labels)))
        self.now = now
        self.redraw()

    def where(self, x, y):
        return int(y / self.rh)

    def paint(self, g, w, h):
        over = self.where(*self.at) if self.hover else -1
        s = theme.num("icon.size.small")
        for i, t in enumerate(self.labels):
            y = i * self.rh
            if i == over:
                kit.rounded(g, 0, y + 1, w, self.rh - 2, theme.num("radius.control"), theme.rgba("color.surface.hover"))
            on = i == self.now
            if on:
                kit.icon(g, "check", w - s - 8, y + 0.5 * (self.rh - s), s, theme.rgba("color.text.primary"))
            kit.text(g, t, "body_strong" if on else "body", theme.rgba("color.text.primary"), 9, y, w - s - 26, self.rh)

    def click(self, x, y):
        i = self.where(x, y)
        if 0 <= i < len(self.labels):
            self.fn(i)

    def _key(self, s, e):
        step = {forms.Keys.Up: -1, forms.Keys.Down: 1}.get(e.Key)
        if step and self.on:
            e.Handled = True
            i = (self.now if self.now is not None else -1) + step
            if 0 <= i < len(self.labels):
                self.fn(i)


def named(name, control, width):
    """A setting's name beside its control, or above it when both don't fit in the panel."""
    if len(name) * CHAR_W + 8 + width <= INNER_W:
        return kit.named(name, control)
    return kit.stack(kit.label(name), control, spacing=3)


# -- one control for each kind of setting -------------------------------------------------------------------------
class Item(object):
    """A setting. load(option) puts a new state in; fn is what a change does."""

    def __init__(self, o):
        self.o = o

    def use(self, v):
        ask.use(self.o.name, v)
        to_rhino()

    def focus(self):
        pass


def use(name, v):
    ask.use(name, v)
    to_rhino()


class CheckItem(Item):
    def __init__(self, o):
        super(CheckItem, self).__init__(o)
        self.ctl = kit.Check(o.label, o.current(), self.use)
        self.control = self.ctl.control

    def load(self, o):
        self.o = o
        self.ctl.set(o.current())


class SegmentsItem(Item):
    def __init__(self, o):
        super(SegmentsItem, self).__init__(o)
        self.ctl = kit.Segments(self.options(o), self.now(o), self.use)
        self.control = kit.stack(kit.label(o.label), self.ctl.control, spacing=3)

    @staticmethod
    def options(o):
        return [(False, o.number.off), (True, o.number.on)] if o.kind == "toggle" else list(enumerate(o.labels))

    @staticmethod
    def now(o):
        return o.current()

    def load(self, o):
        self.o = o
        self.ctl.set(self.now(o))


class ChoiceItem(Item):
    def __init__(self, o):
        super(ChoiceItem, self).__init__(o)
        self.ctl = kit.Choice(list(enumerate(o.labels)), o.current(), self.use, kit.FIELD + 30)
        self.control = named(o.label, self.ctl.control, kit.FIELD + 30)

    def load(self, o):
        self.o = o
        self.ctl.set(list(enumerate(o.labels)), o.current())


class RowsItem(Item):
    def __init__(self, o):
        super(RowsItem, self).__init__(o)
        self.ctl = Rows(o.labels, o.current(), self.use)
        self.control = self.ctl.control

    def load(self, o):
        self.o = o
        self.ctl.set(o.labels, o.current())


class BoxItem(Item):
    """A number, a length or a text."""

    def __init__(self, o):
        super(BoxItem, self).__init__(o)
        text = o.kind == "text" and o.check_text is None        # a text with a check holds sizes: it lines up like the numbers
        w = kit.FIELD + (30 if o.kind == "text" else 0)
        self.ctl = kit.Field(lambda: self.o.shown(), self.write, width=w, hint=o.hint, align="left" if text else "right")
        self.ctl.on_enter = to_rhino
        self.control = kit.stack(named(o.label, self.ctl.control, w), self.ctl.note, spacing=2)

    def write(self, t):
        ask.typed(self.o.name, t)

    def load(self, o):
        self.o = o
        self.ctl.load()

    def focus(self):
        self.ctl.box.Focus()
        self.ctl.box.SelectAll()


class StyleItem(Item):
    """Styles as rows with their layers: the one in use, then the ones this model uses most; the list has them all."""

    def __init__(self, o, panel):
        super(StyleItem, self).__init__(o)
        self.panel, self.kind = panel, styles.kind_styles(o.look.split(":", 1)[1])
        self.rows = []
        if self.kind is not None:
            for _ in range(MAX_STYLES):
                r = kit.StyleRow("", "", [], None)
                r.control.Visible = False
                self.rows.append(r)
        self.all = kit.Choice(list(enumerate(o.labels)), o.current(), self.use, kit.FIELD + 90)
        if self.rows:
            self.control = kit.stack(kit.label(o.label, "section", "color.text.muted"), *([r.control for r in self.rows] +
                                     [kit.named("All styles", self.all.control)]), spacing=5)
        else:
            self.control = named(o.label, self.all.control, kit.FIELD + 90)

    def load(self, o):
        self.o = o
        self.all.set(list(enumerate(o.labels)), o.current())
        if not self.rows:
            return
        lib, ks, now = self.panel.lib, self.kind, o.values[o.current()] if o.values and o.current() is not None else None
        used = self.panel.usage()
        order = [now] if now else []
        for n in sorted((x for x in used if x in o.values), key=lambda x: -used[x]) + o.values:
            if n not in order:
                order.append(n)
        order = order[:MAX_STYLES]
        for r, n in zip(self.rows, order + [None] * MAX_STYLES):
            if n is None:
                r.control.Visible = False
                continue
            r.name, r.selected = n, n == now
            r.bands = ks.bands(lib, n)
            r.picture = None if r.bands else ks.picture(lib, n, 104, 72)
            r.fact = styles.show_inches(sum(b[1] for b in r.bands)) if r.bands else ""
            r.control.ToolTip = n
            r.fn = lambda i=o.values.index(n): self.use(i)
            r.control.Visible = True
            r.redraw()


def item(o, panel):
    if o.kind == "toggle":
        yes = (str(o.number.off).lower(), str(o.number.on).lower()) in (("no", "yes"), ("off", "on"))
        return CheckItem(o) if yes else SegmentsItem(o)
    if o.kind == "list":
        if o.look == "rows":
            return RowsItem(o)
        if o.look and o.look.startswith("style:"):
            return StyleItem(o, panel)
        if o.look in ("tools", "names"):
            from . import toolgrid
            return (toolgrid.ToolsItem if o.look == "tools" else toolgrid.NamesItem)(o, lambda v: use(o.name, v))
        return SegmentsItem(o) if 1 < len(o.labels) <= 4 and sum(len(s) for s in o.labels) <= SEGMENT_CHARS else ChoiceItem(o)
    return BoxItem(o)


# -- the card --------------------------------------------------------------------------------------------------------
class ToolCard(object):
    def __init__(self, panel):
        self.panel, self.key, self.items, self.card, self.timer = panel, None, [], None, None
        self.control = forms.Panel()
        self.undo = kit.Button("Undo", ask.undo, tip="Take the last one back")
        self.end = kit.Button("Done", self.finish)
        self.note = kit.label("", "note", "color.text.muted", wrap=246)

    def finish(self):
        c = self.card
        if c is not None and c.enter:
            ask.enter(c)
        else:
            launch.stop()
        to_rhino()

    @staticmethod
    def shape(card):
        """What the controls depend on. The same shape only needs new values."""
        return (card.title, card.undo, bool(card.note), card.asks is not None and card.prompt) + tuple(
            (o.name, o.kind, o.look, o.label, tuple(o.labels) if o.kind == "list" and not o.look and len(o.labels) <= 4 else None)
            for o in card.options)

    def load(self, card):
        """True when the controls are new ones."""
        self.card = card
        k = self.shape(card)
        fresh = k != self.key
        if fresh:
            self.key = k
            self.build(card)
        for it in self.items:
            o = card.option(it.o.name)
            if o is not None:
                it.load(o)
        self.note.Text = card.note or ""
        self.end.set_text((card.go or "Done") if card.enter else "Stop")
        if card.asks is not None:
            self.answer.load()
            self.answer.box.Focus()
            self.answer.box.SelectAll()
        elif card.focus:
            self.soon()
        return fresh

    def soon(self):
        """The cursor goes to the box that was typed for, once the prompt waits: Rhino takes the keyboard when a prompt starts."""
        if self.timer is None:
            self.timer = forms.UITimer()
            self.timer.Interval = FOCUS_S
            self.timer.Elapsed += lambda s, e: self.cursor()
        self.timer.Start()

    def cursor(self):
        self.timer.Stop()
        card = self.card
        if card is None or not card.focus or not ask.waiting():
            return
        for it in self.items:
            if it.o.name == card.focus:
                self.panel.form.Focus()
                it.focus()

    def build(self, card):
        parts, acts = [], []
        self.items = []
        if card.note:
            parts.append(self.note)
        if card.asks is not None:
            self.answer = kit.Field(lambda: self.card.asks, self._answer, width=0, align="left")
            self.answer.on_enter = self._answered
            self.sent = False
            parts += [self.answer.control, self.answer.note]
        for o in card.options:
            if o.kind == "action":
                acts.append(o)
                continue
            it = item(o, self.panel)
            if o.tip:
                it.control.ToolTip = o.tip
            self.items.append(it)
            parts.append(it.control)
        if acts and parts:
            parts.append(kit.divider())
        while acts:                             # two side by side when both words are short
            n = 2 if len(acts) > 1 and max(len(o.label) for o in acts[:2]) <= PAIR_CHARS else 1
            parts.append(kit.row(*[(kit.Button(o.label, (lambda n=o.name: self.press(n)), tip=o.tip).control, True) for o in acts[:n]]))
            del acts[:n]
        if parts:
            parts.append(kit.divider())
        parts.append(kit.row(*([(self.undo.control, True)] if card.undo else []) + [(self.end.control, True)]))
        self.control.Content = kit.stack(*parts)

    def press(self, name):
        ask.use(name)
        to_rhino()

    def _answer(self, t):
        self.sent = ask.answer(t)

    def _answered(self):
        if not self.sent:
            ask.enter(self.card)                # Enter on the text that was there
        self.sent = False
        to_rhino()


def show(card):
    from . import workspace
    needs = bool(card.options) or card.asks is not None
    p = workspace.current()
    if p is None:
        if not needs:
            return True                         # nothing to set: the prompt in the command line is enough
        p = workspace.open_for_tool()
    p.show_tool(card)
    return True


def tell(msg):
    from . import workspace
    p = workspace.current()
    if p is not None:
        p.status.Text = msg
