"""The drawn elevation of the cabinet window (eto/cabinets.py): what it shows and how it reacts.

Plain Python: `Controller` holds a run's params, solves it (cabinets/layout.py), answers mouse, key and
typed edits with undo, and `picture()` returns drawing instructions the Eto view (and the tests'
Pillow view) paints. Units inches, screen pixels with y down. The legs of a run around corners are
unfolded side by side.

    ("rect", x, y, w, h, fill or None, line or None, width, dashed)
    ("line", x1, y1, x2, y2, color, width, dashed)
    ("text", x, y, string, color, align, bold)       align left | center | right; y = top of the text
"""

from . import catalog as cat
from . import layout, look, pieces, shapes, shelving
from . import style as cabstyle

FLOOR_PX, TOP_PX, SIDE_PX = 58, 34, 26
UNDO = 100


def fmt(v):
    return layout.fmt(v)


class Controller(object):
    """points = the run's line (inches), params = its driver params, openings = windows and doors
    near it, style = its style (cabstyle.effective)."""

    def __init__(self, points, params, style, openings=(), width=900, height=420):
        self.points, self.openings, self.style = points, list(openings), style
        self.params = dict(params)
        self.run = layout.solve(points, self.params, self.openings)
        self.W, self.H = width, height
        self.sel = None                     # (row, center along the path) of the selected cabinet
        self.hover = None
        self.drag = None                    # {"unit", "at", "run", "params", "error"}
        self.status = ""
        self.error = False
        self.version = 0
        self.undo_stack, self.redo_stack = [], []

    # -- geometry ------------------------------------------------------------------------------
    @property
    def shown(self):
        return self.drag["run"] if self.drag and self.drag.get("run") else self.run

    def top(self):
        st = self.run.st
        tops = [u.z1 for u in self.run.units] + [c.z1 for c in self.run.corners] + [36.0]
        tops += [st["ceiling"]] if any(u.type == "hanging" for u in self.run.units) else []
        return max(tops) + (self.style["crown"] if st["uppers"] else 0)

    def scale(self):
        w = max(self.run.path.L, 1.0)
        return max(0.2, min((self.W - 2 * SIDE_PX - 40) / w, (self.H - FLOOR_PX - TOP_PX) / self.top()))

    def x(self, u):
        s = self.scale()
        return 0.5 * (self.W - 40 - self.run.path.L * s) + u * s

    def y(self, z):
        return self.H - FLOOR_PX - z * self.scale()

    def u_of(self, px):
        return (px - self.x(0.0)) / self.scale()

    def z_of(self, py):
        return (self.H - FLOOR_PX - py) / self.scale()

    def box(self, u, run=None):
        """(x, y, w, h) of a cabinet on the screen."""
        run = run or self.shown
        a = run.path.legs[u.leg].start + u.x0
        s = self.scale()
        return self.x(a), self.y(u.z1), u.width * s, (u.z1 - u.z0) * s

    def resize(self, w, h):
        self.W, self.H = max(200, w), max(160, h)

    # -- selection -------------------------------------------------------------------------------------
    def unit(self, sel=None):
        """The selected cabinet in the present layout."""
        sel = sel or self.sel
        if not sel:
            return None
        u = self.run.unit_at(sel[1], sel[0])
        return u

    def select(self, u):
        self.sel = (u.row, self.run.path.legs[u.leg].start + u.mid) if u is not None else None

    def hit(self, px, py):
        """("unit" | "width", cabinet) under a point: on the cabinet, or on its width under / over it."""
        for u in self.run.units:
            if u.strip:
                continue
            x, y, w, h = self.box(u, self.run)
            if not x <= px <= x + w:
                continue
            if y <= py <= y + h:
                return "unit", u
            ly = self.y(0) + 4 if u.row == cat.BASE else self.y(self._row_top()) - 20
            if ly <= py <= ly + 18:
                return "width", u
        return None

    def _row_top(self):
        return max([u.z1 for u in self.run.units] or [0]) + (self.style["crown"] if self.run.st["uppers"] else 0)

    # -- edits ------------------------------------------------------------------------------------------------
    def edit(self, fn, done=""):
        """Apply fn(params) -> params; refused (status, nothing changed) when the run cannot be laid
        out with it. Returns True when it changed something."""
        try:
            new = fn(self.params)
            run = layout.solve(self.points, new, self.openings)
        except (layout.LayoutError, ValueError) as ex:
            self.status, self.error = str(ex), True
            return False
        if new == self.params:
            self.status, self.error = done, False
            return False
        self.undo_stack.append(self.params)
        del self.undo_stack[:-UNDO]
        self.redo_stack = []
        self._take(new, run)
        self.status, self.error = done or (run.warnings[0] if run.warnings else ""), False
        return True

    def _take(self, params, run):
        self.params, self.run = params, run
        self.version += 1

    def _back(self, a, b):
        if not a:
            return False
        new = a.pop()
        b.append(self.params)
        self._take(new, layout.solve(self.points, new, self.openings))
        self.status, self.error = "", False
        return True

    def undo(self):
        return self._back(self.undo_stack, self.redo_stack)

    def redo(self):
        return self._back(self.redo_stack, self.undo_stack)

    def _on(self, fn, done=""):
        u = self.unit()
        if u is None:
            self.status, self.error = "Click a cabinet first.", True
            return False
        return self.edit(lambda p: fn(p, u), done)

    def set_type(self, type_):
        return self._on(lambda p, u: pieces.set_type(p, self.run, u, type_))

    def set_width(self, text):
        """Typed width; empty or "equal" = share the run equally."""
        t = str(text).strip().lower()
        w = None if t in ("", "equal", "=") else text
        return self._on(lambda p, u: pieces.set_width(p, self.run, u, w))

    def set_pin(self, on):
        return self._on(lambda p, u: pieces.set_pin(p, self.run, u, on))

    def remove(self):
        return self._on(lambda p, u: pieces.remove(p, self.run, u))

    def equalize(self):
        return self.edit(lambda p: pieces.equalize(p), "Every cabinet shares the run equally.")

    def set(self, key, value):
        """A setting of the whole run (None = its default)."""
        def fn(p):
            out = dict(p)
            if value is None or value == "":
                out.pop(key, None)
            else:
                out[key] = value
            return out
        return self.edit(fn)

    # -- mouse and keys ------------------------------------------------------------------------------------------
    def mouse_down(self, px, py):
        """Returns "width" when a width was clicked (the window then puts the cursor in its box)."""
        h = self.hit(px, py)
        self.select(h[1] if h else None)
        self.status, self.error = "", False
        if h is None:
            return None
        if h[0] == "unit" and h[1].piece is not None and not h[1].piece.get("auto"):
            self.drag = {"unit": h[1], "px": px, "moved": False, "run": None, "params": None}
        return h[0]

    def mouse_move(self, px, py, shift=False):
        if self.drag is None:
            h = self.hit(px, py)
            new = (h[1].row, h[1].index) if h else None
            changed, self.hover = new != self.hover, new
            return changed
        d = self.drag
        if not d["moved"] and abs(px - d["px"]) < 4:
            return False
        d["moved"] = True
        u = d["unit"]
        at = self.run.path.legs[u.leg].start + u.mid + (px - d["px"]) / self.scale()
        at = min(max(round(at), 0.0), self.run.path.L)
        try:
            new = pieces.move(self.params, self.run, u, self.run.path.to_drawn(at), True if shift else None)
            d["run"], d["params"] = layout.solve(self.points, new, self.openings), new
            d["at"] = at
        except (layout.LayoutError, ValueError) as ex:
            self.status, self.error = str(ex), True
        return True

    def mouse_up(self, px, py):
        d, self.drag = self.drag, None
        if d is None or not d["moved"] or d["params"] is None:
            return False
        ok = self.edit(lambda p: d["params"])
        if ok:
            self.sel = (d["unit"].row, d["at"])
            got = [u for u in self.run.units if u.piece and u.piece["id"] == d["unit"].piece["id"]]
            if got:
                self.select(got[0])
        return ok

    def cancel(self):
        self.drag = None

    def step(self, n):
        """Select the next (previous) cabinet of the row."""
        us = self.run.cabinets(self.sel[0] if self.sel else None)
        if not us:
            return
        cur = self.unit()
        i = next((k for k, u in enumerate(us) if u is cur), -1 if n > 0 else 0)
        self.select(us[(i + n) % len(us)])

    # -- what the window's fields show ---------------------------------------------------------------------------------
    def info(self):
        """(title, width text, is equal, is pinned, [(type key, label)], type key) of the selection."""
        u = self.unit()
        if u is None:
            return None
        return {"title": cat.label(u.type), "width": fmt(u.width), "equal": u.equal,
                "pin": bool(u.piece and u.piece["pin"]), "types": [(t.key, t.label) for t in cat.types_for(u.row)],
                "type": u.type, "auto": bool(u.piece and u.piece.get("auto"))}

    def summary(self):
        return layout.describe(self.run)


# -- pictures ---------------------------------------------------------------------------------------------
def _front_ops(f, style, X, Y, s, C):
    """A door or drawer front: its outline, its panel and its pull."""
    out = [("rect", X(f.x0), Y(f.z1), f.w * s, f.h * s, None, C.ink, 1.0, False)]
    look = style["front"]
    if f.kind not in ("door", "pullout") and style["drawer_front"] == "slab":
        look = "slab"
    r = style["rail"] if look != "slab" else 0.75
    if (look != "slab" or f.glass) and f.w > 2 * r + 1.5 and f.h > 2 * r + 1 and r * s >= 1.5:
        a, b, c, d = f.x0 + r, f.x1 - r, f.z0 + r, f.z1 - r
        out.append(("rect", X(a), Y(d), (b - a) * s, (d - c) * s, None, C.ink, 0.75, False))
        if f.glass:
            out.append(("line", X(a + 0.2 * (b - a)), Y(c + 0.45 * (d - c)), X(a + 0.6 * (b - a)), Y(c + 0.8 * (d - c)), C.muted, 0.75, False))
        elif look == "raised" and s * (b - a) > 14:
            i = 1.25
            out.append(("rect", X(a + i), Y(d - i), (b - a - 2 * i) * s, (d - c - 2 * i) * s, None, C.ink, 0.75, False))
        elif look == "beaded" and s > 1.2:
            i = 0.4
            out.append(("rect", X(a + i), Y(d - i), (b - a - 2 * i) * s, (d - c - 2 * i) * s, None, C.ink, 0.5, False))
        elif look == "beadboard" and f.kind == "door":
            n = max(2, int(round((b - a) / 2.0)))
            if (b - a) / n * s >= 3:
                out += [("line", X(a + k * (b - a) / n), Y(d), X(a + k * (b - a) / n), Y(c), C.ink, 0.5, False) for k in range(1, n)]
        elif look == "louver" and f.kind == "door":
            n = max(1, int(round((d - c) / 1.75)))
            if 1.75 * s >= 3:
                out += [("line", X(a), Y(c + k * (d - c) / n), X(b), Y(c + k * (d - c) / n), C.ink, 0.5, False) for k in range(1, n)]
    for solid in shapes.pull(f, style, 0.0)[:2 if style["pull"] != "bar" else 1]:
        if solid[0] == "box":
            x0, x1, _, _, z0, z1 = solid[1:]
            if style["pull"] == "bar" or z1 - z0 > 0.2:
                out.append(("rect", X(x0), Y(z1), max(1.0, (x1 - x0) * s), max(1.0, (z1 - z0) * s), C.ink, None, 0, False))
        elif solid[0] == "cyl" and solid is not None:
            x, _, z = solid[1]
            out.append(("rect", X(x) - max(1.0, 0.5 * s), Y(z) - max(1.0, 0.5 * s), max(2.0, s), max(2.0, s), C.ink, None, 0, False))
        elif solid[0] == "prism":
            out.append(("rect", X(solid[3]), Y(max(p[1] for p in solid[2][0])), (solid[4] - solid[3]) * s, max(1.5, 0.9 * s), C.ink, None, 0, False))
    return out


def unit_ops(u, st, style, X, Y, s, C):
    """A cabinet in elevation; X(inches from its left), Y(height)."""
    w = u.width
    toe = shapes.toe_height(style, u.z0)
    out = []
    body = lambda a, b: out.append(("rect", X(0), Y(b), w * s, (b - a) * s, C.paper, C.ink, 1.0, False))
    t = u.type
    if not u.strip and cat.type_of(t).boards:
        return out                              # board_ops draws them, for the whole run
    if u.strip:
        body(toe if u.row == cat.BASE else u.z0, u.z1)
        return out
    slot = cat.type_of(t).slot
    if t in ("range", "dishwasher", "undercounter", "hood", "gap", "knee"):
        z0, z1 = shapes.slot_heights(u, st, style) if slot else (u.z0, u.z1)
        out.append(("rect", X(0), Y(z1), w * s, (z1 - z0) * s, C.wash, C.muted, 1.0, True))
        if t != "knee":
            out.append(("line", X(0), Y(z0), X(w), Y(z1), C.soft, 1.0, False))
            out.append(("line", X(0), Y(z1), X(w), Y(z0), C.soft, 1.0, False))
        return out
    g = [("doors", u.z0 + toe, u.z1, u.row == cat.UPPER)]
    a, b = shapes.slot_heights(u, st, style) if slot in ("fridge", "oven") else (0, 0)
    if t == "fridge":
        g = [("doors", b, u.z1, True)] if u.z1 - b >= cat.MIN_CABINET else []
    elif t == "oven":
        g = [("drawer", toe, a, False)] + ([("doors", b, u.z1, True)] if u.z1 - b >= cat.MIN_CABINET else [])
    elif t == "pantry":
        cut = st["upper_bottom"]
        g = [("doors", toe, cut, False), ("doors", cut, u.z1, True)] if u.z1 - cut >= 15 and cut - toe >= 24 else [("doors", toe, u.z1, False)]
    elif t not in ("doors",):
        g = [(t, u.z0 + toe, u.z1, u.row == cat.UPPER)]
    if t == "legs":
        P, A, z = shelving.POST, shelving.APRON, shelving.low_shelf(u.z1)
        for x in (0, w - P):
            out.append(("rect", X(x), Y(u.z1 - A), P * s, (u.z1 - A) * s, C.paper, C.ink, 1.0, False))
        out.append(("rect", X(0), Y(u.z1), w * s, A * s, C.paper, C.ink, 1.0, False))
        out.append(("rect", X(P), Y(z + shelving.BOARD_T), (w - 2 * P) * s, shelving.BOARD_T * s, C.paper, C.ink, 1.0, False))
        return out
    body(0 if t == "fridge" else u.z0 + toe, u.z1)
    if toe and t != "fridge" and style["toe"] in ("recessed", "plinth"):
        out.append(("rect", X(0), Y(toe), w * s, toe * s, C.wash, C.ink, 0.75, False))
    elif toe and style["toe"] == "legs" and t != "fridge":
        for x in (0.75, w - 2.75):
            out.append(("rect", X(x), Y(toe), 2 * s, toe * s, C.paper, C.ink, 0.75, False))
    if slot in ("fridge", "oven"):
        i, j = shapes.slot_sides(u)
        out.append(("rect", X(i), Y(b), (j - i) * s, (b - a) * s, C.wash, C.muted, 1.0, True))
    if t in ("open", "tall_open"):
        return out + _box_ops(w, u.z0 + toe, u.z1, st, X, Y, s, C)
    if t in ("cubbies", "plate_rack"):
        holes = shelving.cubby_holes(w, u.z0 + toe, u.z1, st["shelf_count"]) if t == "cubbies" else [
            (0.75, w - 0.75, a, b) for a, b in shelving.plate_rows(u.z0 + toe, u.z1)]
        for x0, x1, z0, z1 in holes:
            out.append(("rect", X(x0), Y(z1), (x1 - x0) * s, (z1 - z0) * s, C.wash, C.ink, 0.75, False))
            if t == "plate_rack" and shelving.DOWEL * s >= 3:
                out += [("line", X(x), Y(z1), X(x), Y(z0), C.ink, 0.75, False) for x in shelving.dowels(w)]
        return out
    if t == "drawer_open":
        cut = u.z1 - shelving.drawer_height(style, u.z1 - u.z0 - toe)
        out += _box_ops(w, u.z0 + toe, cut, st, X, Y, s, C)
        g = [("drawer", cut, u.z1, False)]
    for kind, z0, z1, high in g:
        for f in shapes.fronts(kind, 0, w, z0, z1, style, high)[0]:
            out += _front_ops(f, style, X, Y, s, C)
    return out


def _box_ops(w, z0, z1, st, X, Y, s, C):
    """The inside of an open box with its shelves."""
    n = shapes.shelf_count(z1 - z0, 12.0, st["shelf_count"])
    out = [("rect", X(0.75), Y(z1 - 0.75), (w - 1.5) * s, (z1 - z0 - 1.5) * s, C.wash, C.ink, 0.75, False)]
    for k in range(1, n + 1):
        z = z0 + (z1 - z0) * k / (n + 1.0)
        out.append(("line", X(0.75), Y(z), X(w - 0.75), Y(z), C.ink, 1.5, False))
    return out


def board_ops(run, style, x, y, s, C):
    """Shelves of boards with their supports; x(inches along the run), y(height)."""
    out = []
    for t, row, chain, us in shelving.groups(run):
        zs, h = shelving.unit_levels(us[0], run.st, style)
        z0, z1 = us[0].z0, us[0].z1
        for q in chain:
            o = run.path.legs[q.leg].start
            tube = shelving.TUBE if t.key.startswith("frame") else 0.0
            for z in zs:
                out.append(("rect", x(o + q.x0 + tube), y(z + h), (q.x1 - q.x0 - 2 * tube) * s, max(2.0, h * s), C.paper, C.ink, 1.0, False))
            if t.key == "floating":
                continue
            for v in shelving.supports(run, q, t.key, row):
                if t.key == "bracket":
                    out += [("rect", x(o + v - 0.5), y(z), max(2.0, s), min(6.0, z - z0 + 6.0) * s, C.ink, None, 0, False) for z in zs]
                else:
                    a, b = (zs[0] - 0.75, max(run.st["ceiling"], z1)) if t.key == "hanging" else (z0, z1)
                    out.append(("rect", x(o + v) - max(1.0, 0.375 * s), y(b), max(2.0, 0.75 * s), (b - a) * s, C.ink, None, 0, False))
    return out


def picture(ctl):
    C = look.Colors()
    run, st, style, s = ctl.shown, ctl.run.st, ctl.style, ctl.scale()
    out = [("rect", 0, 0, ctl.W, ctl.H, C.paper, None, 0, False)]
    y0 = ctl.y(0)
    out.append(("line", ctl.x(0) - 14, y0, ctl.x(run.path.L) + 14, y0, C.ink, 1.5, False))
    for leg, a, b, z0, z1 in layout._openings(run.path, ctl.openings) if st["openings"] else []:
        o = run.path.legs[leg].start
        out.append(("rect", ctl.x(o + a), ctl.y(z1), (b - a) * s, (z1 - z0) * s, None, C.muted, 1.0, True))
    for c in run.corners:
        if c.kind in ("outside", "shelf"):
            continue
        v = run.path.legs[c.i + 1].start
        d = (style["toe_height"] if c.row == cat.BASE else 0)
        out.append(("rect", ctl.x(v - c.size), ctl.y(c.z1), 2 * c.size * s, (c.z1 - c.z0 - d) * s, C.paper, C.ink, 1.0, False))
        m = c.depth                                         # the part hidden behind the other leg
        out.append(("rect", ctl.x(v - m), ctl.y(c.z1), 2 * m * s, (c.z1 - c.z0 - d) * s, C.wash, C.muted, 0.75, True))
        out.append(("text", ctl.x(v), ctl.y(0.5 * (c.z0 + c.z1)) - 7, "corner", C.muted, "center", False))
    sel = None if ctl.drag else ctl.unit()
    out += board_ops(run, style, ctl.x, ctl.y, s, C)
    for u in run.units:
        x, y, w, h = ctl.box(u, run)
        X = lambda v, x=x: x + v * s
        out += unit_ops(u, st, style, X, ctl.y, s, C)
        moving = ctl.drag and ctl.drag["moved"] and u.piece and u.piece["id"] == ctl.drag["unit"].piece["id"]
        if ctl.hover == (u.row, u.index) and u is not sel and not ctl.drag:
            out.append(("rect", x, y, w, h, None, C.hover, 2.0, False))
        if u.piece is not None and u.piece["pin"] and not u.piece.get("auto"):
            out.append(("rect", x + 0.5 * w - 5, y + 5, 10, 10, C.held, C.ink, 1.0, False))
        if u is sel or moving:
            out.append(("rect", x, y, w, h, None, C.selected, 2.0, False))
    # counters and crown
    if st["counter"] and st["base"]:
        z = st["base_height"]
        for chain in shapes.stretches(run, lambda u: u.strip or cat.type_of(u.type).counter, cat.BASE,
                                      lambda c: c.z1 < z + 1e-3):
            for q in chain:
                a = run.path.legs[q.leg].start
                out.append(("rect", ctl.x(a + q.x0), ctl.y(z + style["counter_thickness"]), (q.x1 - q.x0) * s,
                            max(1.5, style["counter_thickness"] * s), C.paper, C.ink, 1.0, False))
    # widths: they can be clicked and typed over
    top = ctl.y(ctl._row_top())
    for u in run.units:
        if u.strip:
            continue
        x, y, w, h = ctl.box(u, run)
        yy = y0 + 5 if u.row == cat.BASE else top - 19
        col = C.selected if u is sel else (C.ink if not u.equal else C.measure)
        t = fmt(u.width)
        if w >= 6.0 * len(t):
            out.append(("text", x + 0.5 * w, yy, t, col, "center", u is sel or not u.equal))
        for e in (x, x + w):
            ya, yb = (y0, y0 + 9) if u.row == cat.BASE else (top - 9, top)
            out.append(("line", e, ya, e, yb, C.measure, 1.0, False))
    a, b, yy = ctl.x(0), ctl.x(run.path.L), y0 + 27
    out.append(("line", a, yy, b, yy, C.measure, 1.0, False))
    out += [("line", e, yy - 4, e, yy + 4, C.measure, 1.0, False) for e in (a, b)]
    out.append(("text", 0.5 * (a + b), yy + 3, fmt(run.path.L), C.measure, "center", True))
    # heights at the right
    zs = {0.0}
    if st["base"]:
        zs.add(st["base_height"] + (style["counter_thickness"] if st["counter"] else 0))
    if st["uppers"]:
        zs.update((st["upper_bottom"], st["upper_bottom"] + st["upper_height"]))
        shelf = [u for u in run.row(cat.UPPER) if not u.strip and cat.type_of(u.type).boards]
        if shelf:
            zs.update(shelving.unit_levels(shelf[0], st, style)[0])
    zs = sorted(zs)
    xr = b + 12
    out.append(("line", xr, ctl.y(zs[-1]), xr, y0, C.measure, 1.0, False))
    for z in zs:
        out.append(("line", xr - 4, ctl.y(z), xr + 4, ctl.y(z), C.measure, 1.0, False))
    for z0, z1 in zip(zs, zs[1:]):
        if (z1 - z0) * s > 14:
            out.append(("text", xr + 6, ctl.y(0.5 * (z0 + z1)) - 7, fmt(z1 - z0), C.measure, "left", False))
    return out


def style_picture(definition, color=None, width=168, height=92):
    """A style's picture: a drawer over a pair of doors in its look (color = its finish, rgb). With the design
    guide's tokens a black line drawing with a chip of the finish in the corner, else tinted with it."""
    C = look.Colors()
    style = cabstyle.merged(definition)
    st = layout.settings({"run": "base"})
    u = layout.Unit(cat.BASE, 0, 0.0, 36.0, "door_drawer", 0.0, st["base_height"], st["base_depth"])
    chip = look.number("swatch.material_chip")
    edge = 16.0 if height > 60 else 4.0
    s = min((width - edge) / 36.0, (height - edge) / st["base_height"])
    x0, y0 = 0.5 * (width - 36.0 * s), 0.5 * (height + st["base_height"] * s)
    if s < 1.2:                                  # a list's small swatch: the rails and pulls stay readable
        style = dict(style, rail=max(style["rail"], 2.0 / s), pull_length=max(style["pull_length"], 5.0))
    ops = unit_ops(u, st, style, lambda v: x0 + v * s, lambda z: y0 - z * s, s, C)
    if color and chip is None:
        tint = tuple(int(round(255 - 0.55 * (255 - c))) for c in color)
        ops = [o[:5] + (tint,) + o[6:] if o[0] == "rect" and o[5] == C.paper else o for o in ops]
    elif color:
        ops.append(("rect", width - chip - 1, height - chip - 1, chip, chip, tuple(color), C.ink, 1.0, False))
    return [("rect", 0, 0, width, height, C.paper, None, 0, False)] + ops
