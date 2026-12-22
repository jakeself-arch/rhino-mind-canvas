"""The "Wall types by height" part of the wall's properties: one row for each line between two wall types, top first,
with its height, the style under it and how it is finished. Shows for one wall that is split by height (MCZones)."""

from .. import props, units
from ..zones import edit, model
from . import kit

MAX = 4
JOINTS = [("ledge", "Ledge"), ("gap", "Gap"), ("none", "None")]


class Row(object):
    def __init__(self, owner):
        self.owner, self.i = owner, 0
        self.height = kit.Field(self.read, self.write)
        self.style = kit.Choice([], None, self.set_style)
        self.joint = kit.Segments(JOINTS, "ledge", self.set_joint)
        self.control = kit.stack(kit.named("Line at", self.height.control), self.height.note, self.style.control, self.joint.control,
                                 spacing=5)
        self.control.Visible = False

    def zone(self):
        return model.parse(self.owner.wall.raw)[self.i]

    def read(self):
        w = self.owner.wall
        if w is None or self.i >= len(w.raw):
            return ""
        hs = [min(h, w.height) for s, h in self.zone().line.steps if s < w.length - 1e-6]
        return units.format_inches(hs[0]) if len(hs) == 1 else None

    def write(self, text):
        w = self.owner.fresh()
        try:
            h = units.parse_typed(text)
        except ValueError:
            raise ValueError("Try a height like 2', 2'-6\" or 30\".")
        z = model.parse(w.raw)[self.i]
        at = next((s for s, v in z.line.steps if v < w.height), 0.0)
        # a stepped line keeps its steps: its first stretch gets the height, the others move with it
        self.owner.do(model.move(w.raw, self.i, at + 0.5, h, w.length, w.height, all_=True), "Line at " + units.format_inches(h))

    def set_style(self, v):
        self.owner.attempt(lambda w: model.change(w.raw, self.i, style=v), "Now " + v)

    def set_joint(self, v):
        self.owner.attempt(lambda w: model.change(w.raw, self.i, joint=v), "Joint: " + dict(JOINTS)[v].lower())

    def show(self, i, names):
        self.i = i
        z = self.zone()
        self.height.load()
        self.style.set([(n, n) for n in names], z.style)
        self.joint.set(z.joint)
        if not self.control.Visible:
            self.control.Visible = True


class ZoneRows(object):
    def __init__(self, section, heading):
        self.section, self.wall = section, None
        self.rows = [Row(self) for _ in range(MAX)]
        self.control = kit.stack(kit.divider(), heading, *[r.control for r in self.rows])
        self.control.Visible = False

    def refresh(self, ds):
        self.wall = None
        if len(ds) == 1 and (props.settings(self.section.lib, ds[0]).get("zones")):
            try:
                w = edit.Wall(ds[0].Document, self.section.lib, ds[0])
                model.parse(w.raw)
                self.wall = w
            except Exception:
                self.wall = None
        on = self.wall is not None
        if self.control.Visible != on:
            self.control.Visible = on
        if not on:
            return
        names = self.section.lib.assemblies("wall")
        n = len(self.wall.raw)
        for k, r in enumerate(self.rows):
            if k < n:
                r.show(n - 1 - k, names)
            elif r.control.Visible:
                r.control.Visible = False

    def fresh(self):
        """The wall as it is now (it may have changed since the rows were filled)."""
        d = self.section.drivers()[0]
        return edit.Wall(d.Document, self.section.lib, d)

    def do(self, raw, what):
        w = self.fresh()
        r = edit.commit(w, raw)
        self.section.panel.done(self.section.ids, [r] if r is not None else [], what)

    def attempt(self, change, what):
        self.section.panel.attempt(lambda: self.do(change(self.fresh()), what))
