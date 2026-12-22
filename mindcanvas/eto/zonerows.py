"""The "Split by height" part of a wall's properties: a wall made of several wall types, one above the other.

    one type            a button that puts a base under it: one click, and the wall has one
    several             a small drawing of the wall and a card for each part, top first. Click a part to change its style and
                        its height below, drag a line in the drawing, add a step or another part
    several walls       the same for all of them when their parts agree

What is used less (joint, in and out, level again, windows across the line, saving as a style) opens with "More".
The edits are zones/edit.py; the places in the drawing are zones/sketch.py.
"""

import Eto.Drawing as drawing
import Eto.Forms as forms

from .. import styles, theme, units
from ..zones import edit, model, sketch
from . import kit

WIDE = 240                      # text that wraps
JOINTS = [("ledge", "Ledge"), ("gap", "Gap"), ("none", "None")]
TALL, LOW = 118, 64             # the drawing's height


def fmt(v):
    return units.format_inches(v)


class Picture(kit.Drawn):
    """The wall seen from outside. A click picks a part, a line or a step can be dragged."""

    def __init__(self, owner):
        super(Picture, self).__init__(None, TALL, "The wall from outside. Drag a line to move it.")
        self.owner, self.grip, self.raw, self.text = owner, None, None, ""

    def box(self, w=None, h=None):
        """(sketch, x, y) as large as fits, in true proportion while the wall is not too long."""
        W, H = (self.control.Width if w is None else w) - 3.0, (self.control.Height if h is None else h) - 3.0
        wall = self.owner.wall
        ww = max(0.35 * W, min(W, H * wall.length / wall.height))
        return sketch.Sketch(wall, ww, H, self.raw), 0.5 * (W - ww) + 1.0, 1.0

    def where(self, x, y):
        if self.owner.wall is None:
            return None
        k, x0, y0 = self.box()
        return k.at(x - x0, y - y0)

    def paint(self, g, w, h):
        k, x0, y0 = self.box(w, h)
        ink, wash, sheet = kit.tok("color.line.swatch"), kit.tok("color.surface.track"), kit.tok("color.surface.panel")
        over = self.grip or (self.where(*self.at) if self.hover else None)
        parts = k.parts()
        for i, boxes in enumerate(parts):
            for a, b, c, d in boxes:
                g.FillRectangle(sheet if i == len(parts) - 1 else wash, float(x0 + a), float(y0 + b), float(c - a), float(d - b))
        thin = drawing.Pen(ink, 1.0)
        for a, b, c, d in k.windows():
            g.FillRectangle(sheet, float(x0 + a), float(y0 + b), float(c - a), float(d - b))
            g.DrawRectangle(thin, float(x0 + a), float(y0 + b), float(c - a), float(d - b))
        for i, pts in enumerate(k.lines()):
            hot = over is not None and over[0] != "part" and over[1] == i
            p = drawing.Pen(kit.tok("color.state.focus") if hot else ink, 2.0 if hot else 1.0)
            for (a, b), (c, d) in zip(pts, pts[1:]):
                g.DrawLine(p, float(x0 + a), float(y0 + b), float(x0 + c), float(y0 + d))
        g.DrawRectangle(thin, float(x0), float(y0), float(k.W), float(k.H))
        mark = kit.pen(theme.rgba("control.row.selected.line"), theme.pen("line.selected"))
        for ax, ay, bx, by in outline(parts[self.owner.sel] if self.owner.sel < len(parts) else []):
            g.DrawLine(mark, float(x0 + ax), float(y0 + ay), float(x0 + bx), float(y0 + by))
        if self.text:
            f = kit.font("note")
            m = g.MeasureString(f, self.text)
            tx = min(max(x0 + 2, self.at[0] - 0.5 * m.Width), x0 + k.W - m.Width - 6)
            ty = self.at[1] - m.Height - 10 if self.at[1] > m.Height + 12 else self.at[1] + 10
            kit.rounded(g, tx, ty, m.Width + 8, m.Height + 4, theme.num("radius.small"), theme.rgba("color.surface.panel"),
                        theme.rgba("color.line.divider"))
            g.DrawText(f, kit.tok("color.text.primary"), float(tx + 4), float(ty + 2), self.text)

    # -- the mouse
    def _press(self, s, e):
        super(Picture, self)._press(s, e)
        at = self.where(*self.at)
        if self.down and at is not None and at[0] != "part":
            self.grip, self.start = at, self.at

    def _move(self, s, e):
        if not (self.grip and self.down):
            self._drop()
            return super(Picture, self)._move(s, e)
        self.at = (float(e.Location.X), float(e.Location.Y))
        self.drag(e.Modifiers == forms.Keys.Shift)
        self.redraw()

    def _drop(self):
        if self.grip is not None or self.text:
            self.grip, self.raw, self.text = None, None, ""
            self.redraw()

    def drag(self, fine=False):
        what, i, n = self.grip
        self.raw = None
        k, x0, y0 = self.box()
        x, y = min(max(self.at[0] - x0, 0.0), k.W), min(max(self.at[1] - y0, 0.0), k.H)
        try:
            self.raw = k.dragged(self.grip, x, y, fine)
            q = edit.stretches(self.owner.wall, i, self.raw)[n]
            self.text = fmt(q.h) if what == "line" else fmt(k.from_left(q.a))
        except model.ZoneError as ex:
            self.text = str(ex) if len(str(ex)) < 34 else "It can't go there"

    def _release(self, s, e):
        if not self.down:
            return self._drop()
        grip, raw = self.grip, self.raw
        self._set(down=False)
        self._drop()
        e.Handled = True
        if raw is not None:
            what, i, n = grip
            h = edit.stretches(self.owner.wall, i, raw)[n].h
            if len(self.owner.section.ids) > 1:                         # alike, so their lines are level
                self.owner.change(lambda w: edit.lifted(w, w.raw, i, h), "Line at " + fmt(h))
            else:
                self.owner.change(lambda w: raw, "Line at " + fmt(h) if what == "line" else "Step moved")
        elif grip is None or self.text == "":
            x, y = float(e.Location.X), float(e.Location.Y)
            k, x0, y0 = self.box()
            if 0 <= y - y0 <= k.H and 0 <= x - x0 <= k.W:
                self.owner.pick(k.part_at(x - x0, y - y0))

    def _key(self, s, e):
        """Up and down go from part to part."""
        d = {forms.Keys.Up: 1, forms.Keys.Down: -1}.get(e.Key)
        if d:
            e.Handled = True
            self.owner.pick(min(max(self.owner.sel + d, 0), len(self.owner.wall.raw)))


def outline(boxes):
    """The edges around boxes that stand side by side: what they share is left out."""
    out = []
    for n, (a, b, c, d) in enumerate(boxes):
        for x, m in ((a, n - 1), (c, n + 1)):
            nb = next((q for j, q in enumerate(boxes) if j != n and abs((q[2] if m < n else q[0]) - x) < 0.01), None)
            spans = [(b, d)] if nb is None else [(b, min(d, nb[1])), (max(b, nb[3]), d)]
            out += [(x, u, x, v) for u, v in spans if v - u > 0.01]
        out += [(a, b, c, b), (a, d, c, d)]
    return out


class ZoneRows(object):
    def __init__(self, section, heading):
        self.section, self.heading, self.wall, self.walls = section, heading, None, None
        self.sel, self.more, self.made, self.cross = 0, False, None, []
        self.of = None                      # the walls the choice of a part belongs to
        self.fields, self.cards = [], []
        self.holder = forms.Panel()
        self.control = kit.stack(kit.divider(), heading, self.holder)
        self.picture = Picture(self)

    # -- what shows
    def refresh(self, ds):
        lib = self.section.lib
        ids = [str(d.Id) for d in ds]
        if ids != self.of:
            self.of, self.sel = ids, 0
        self.wall, self.cross = None, []
        try:
            raws = [edit.raw_of(lib, d) for d in ds]
            if not any(raws):
                return self.put(("none", len(ds) > 1), self.none)
            if edit.alike(raws) is None:
                return self.put(("differ", not all(raws)), self.differ)
            self.wall = edit.Wall(ds[0].Document, lib, ds[0])
            model.parse(self.wall.raw)
        except Exception as ex:
            print("Mind Canvas: a wall's parts can't be read ({})".format(ex))
            self.wall = None
            return self.put(("bad",), lambda: [self.words("The parts of this wall can't be read. Run MCUpdate and try again.")])
        n = len(self.wall.raw)
        self.sel = min(self.sel, n)
        self.spans = edit.stretches(self.wall, self.sel) if self.sel < n else []
        if self.more and self.sel < n and len(ds) == 1:
            self.cross = edit.crossing(self.wall, self.sel)
        self.put(("parts", n, self.sel, len(self.spans), self.more, len(ds) > 1, bool(self.cross)), self.parts)
        self.load()

    def put(self, key, build):
        """Other controls only when other ones are needed: the rest of the time their values change."""
        if key != self.made:
            self.fields, self.cards = [], []
            content = kit.stack(*build(), spacing="space.between_controls")
            self.holder.Content = content
            self.made = key

    def words(self, s):
        return kit.label(s, "note", "color.text.muted", wrap=WIDE)

    def none(self):
        many = self.made_many()
        return [self.words("Put stone, brick or any other wall type under {}.".format("these walls" if many else "this one")),
                kit.Button("Add a base", self.add_base, add=True, tip="A wall type along the foot of the wall (WZ)").control]

    def differ(self):
        out = [self.words("These walls have different parts. Select one of them to change its parts.")]
        if not all(edit.raw_of(self.section.lib, d) for d in self.section.drivers()):
            out.append(kit.Button("Add a base to the rest", self.add_base, add=True).control)
        return out

    def made_many(self):
        return len(self.section.ids) > 1

    def parts(self):
        n, i = len(self.wall.raw), self.sel
        for k in range(n, -1, -1):
            self.cards.append((k, kit.StyleRow("", "", [], lambda k=k: self.pick(k))))
        out = [self.picture.control, kit.stack(*[c.control for _, c in self.cards], spacing=5)]
        self.style = kit.Choice([], None, self.set_style)
        out.append(kit.named("Style", self.style.control))
        self.style.control.Width = 200
        if i < n:
            out += self.lines()
            two = [(kit.Button("Remove", self.remove, tip="Take this part away: the one above it reaches down").control, True)]
            if not self.made_many():
                two.insert(0, (kit.Button("Add a step", self.add_step, tip="The line goes up or down along the wall").control, True))
            out.append(kit.row(*two))
        out.append(kit.row((kit.Button("Add a part", self.add_part, add=True, tip="Another wall type above the top line").control, True),
                           (kit.Button("Less" if self.more else "More", self.toggle, tip="Joint, in and out, windows, saving it as a style").control, True)))
        if self.more:
            out += self.extras()
        return out

    def field(self, name, read, write):
        f = kit.Field(read, write)
        self.fields.append(f)
        return [kit.stack(kit.named(name, f.control), f.note, spacing=2)]

    def lines(self):
        """The height of the part; with steps, one for each stretch from left to right."""
        qs = self.spans
        if len(qs) == 1:
            return self.field("Up to", lambda: self.height(0), lambda t: self.set_height(0, t))
        k0 = sketch.Sketch(self.wall, 100, 100)
        out = [self.words("Its height from left to right, seen from outside")]
        for k in sorted(range(len(qs)), key=lambda k: -k if k0.mirrored else k):
            name = kit.label("")
            f = kit.Field(lambda k=k: self.height(k), lambda t, k=k: self.set_height(k, t), width=84)
            f.name = (name, k)
            self.fields.append(f)
            shut = kit.Icon("close", lambda k=k: self.unstep(k), tip="Take this step out", framed=False, small=True)
            out.append(kit.stack(kit.row((name, True), f.control, shut.control), f.note, spacing=2))
        return out

    def extras(self):
        i, out = self.sel, []
        if i < len(self.wall.raw):
            self.joint = kit.Segments(JOINTS, "ledge", self.set_joint)
            out += [kit.label("Joint on top"), self.joint.control]
            out += self.field("Out (+) or in (-)", lambda: fmt(self.zone().shift), self.set_shift)
            if len(self.spans) > 1:
                out.append(kit.Button("Make it level", self.level).control)
            if self.cross:
                self.side = kit.Segments([(False, "Part above"), (True, "Part below")], False, self.set_side)
                out += [kit.label("Windows on the line sit in"), self.side.control]
        if not self.made_many():
            out.append(kit.Button("Save as one style", self.save, tip="A wall style with these parts, for other walls").control)
        return out

    def load(self):
        w, lib = self.wall, self.section.lib
        for k, c in self.cards:
            name = w.name(k)
            c.name, c.bands, c.selected = name, styles.bands(lib, name), k == self.sel
            c.control.ToolTip = name
            hs = [q.h for q in edit.stretches(w, k)] if k < len(w.raw) else [w.height]
            c.fact = fmt(max(hs)) if len(set(hs)) == 1 else "steps"
            c.redraw()
        self.style.set([(n, n) for n in lib.assemblies("wall")], w.name(self.sel))
        for f in self.fields:
            if getattr(f, "name", None):
                lab, k = f.name
                q, s = self.spans[k], sketch.Sketch(w, 100, 100)
                a, b = sorted((s.from_left(q.a), s.from_left(q.b)))
                lab.Text = "{} to {}".format(fmt(a), fmt(b))
            f.load()
        if self.more and self.sel < len(w.raw):
            self.joint.set(self.zone().joint)
            if self.cross:
                now = set(low for _, _, low in self.cross)
                self.side.set(now.pop() if len(now) == 1 else None)
        wide = self.picture.control.Width
        h = int(min(TALL, max(LOW, (wide if wide > 50 else WIDE) * w.height / w.length)))      # no width yet: it was just made
        if abs(self.picture.control.Height - h) > 1:
            self.picture.control.Height = h
        self.picture.redraw()

    def zone(self):
        return model.parse(self.wall.raw)[self.sel]

    def height(self, k):
        if self.wall is None or k >= len(self.spans):
            return ""
        return "top" if self.spans[k].h >= self.wall.height else fmt(self.spans[k].h)

    # -- what is done
    def pick(self, i):
        if i != self.sel:
            self.sel = i
            self.section.panel.seen = None          # it fills again on the next idle

    def toggle(self):
        self.more = not self.more
        self.section.panel.seen = None

    def fresh(self):
        """The walls as they are now (they may have changed since the controls were filled)."""
        return [edit.Wall(d.Document, self.section.lib, d) for d in self.section.drivers()]

    def do(self, change, what):
        """change(wall) -> its new zones, for every wall selected, as one step. Raises with a sentence."""
        self.section.panel.done(self.section.ids, edit.commit_all(self.fresh(), change), what)

    def change(self, change, what):
        self.section.panel.attempt(lambda: self.do(change, what))

    def add_base(self):
        def go():
            walls = [w for w in self.fresh() if not w.raw]
            style, h = edit.last(self.section.lib)
            style = edit.usual_style(self.section.lib, style, set(w.style for w in walls)) or style
            rs = edit.commit_all(walls, lambda w: edit.based(w, style, min(h, 0.5 * w.height)), "wall base")
            edit.remember(style, h)
            self.sel = 0
            self.section.panel.done(self.section.ids, rs, "{} up to {}".format(style, fmt(h)))
        self.section.panel.attempt(go)

    def add_part(self):
        def go():
            walls, at = self.fresh(), []

            def one(w):
                raw, i = edit.another(w, edit.usual_style(self.section.lib, None, set([w.style, w.raw[-1]["style"]])))
                at.append(i)
                return raw
            rs = edit.commit_all(walls, one, "wall part")
            self.sel = at[0]
            self.section.panel.done(self.section.ids, rs, "One more part. Pick its style and height")
        self.section.panel.attempt(go)

    def set_style(self, v):
        def go():
            rs = edit.restyle(self.fresh(), self.sel, v)
            if self.sel == 0:
                edit.remember(v, edit.last(self.section.lib)[1])
            self.section.panel.done(self.section.ids, rs, "Now " + v)
        self.section.panel.attempt(go)

    def set_height(self, k, text):
        i, one = self.sel, len(self.spans) == 1
        top = str(text).strip().lower() == "top"
        if one and top:
            raise ValueError("The line has to be below the top of the wall.")
        h = model.TOP if top else edit.typed_height(text, self.wall.height)
        q = self.spans[k]
        if one:
            self.do(lambda w: edit.lifted(w, w.raw, i, h), "Up to " + fmt(h))
            if i == 0:
                edit.remember(self.wall.raw[0]["style"], h)
        else:
            self.do(lambda w: model.move(w.raw, i, 0.5 * (q.a + q.b), h, w.length, w.height), "Up to " + (h if top else fmt(h)))

    def add_step(self):
        self.change(lambda w: edit.stepped(w, self.sel), "A step. Drag it, or type its height")

    def unstep(self, k):
        self.change(lambda w: edit.unstepped(w, self.sel, k), "Step taken out")

    def level(self):
        self.change(lambda w: edit.level(w, self.sel), "Level")

    def remove(self):
        i = self.sel
        self.change(lambda w: model.remove(w.raw, i)[0], "Part taken away")

    def set_joint(self, v):
        self.change(lambda w: model.change(w.raw, self.sel, joint=v), "Joint: " + dict(JOINTS)[v].lower())

    def set_shift(self, text):
        v = edit.typed_shift(text)
        self.do(lambda w: model.change(w.raw, self.sel, shift=v or None), "Moved " + fmt(v))

    def set_side(self, low):
        def go():
            w = self.fresh()[0]
            rs = edit.lead(w, [o for o, _, was in edit.crossing(w, self.sel) if was != low], low)
            self.section.panel.done(self.section.ids, rs, "Windows sit in the part " + ("below" if low else "above"))
        self.section.panel.attempt(go)

    def save(self):
        def go():
            n = edit.save_style(self.fresh()[0])
            self.section.panel.done(self.section.ids, [], "Saved as '{}'. Rename it in the Styles tab".format(n))
        self.section.panel.attempt(go)
