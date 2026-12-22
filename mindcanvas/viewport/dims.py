"""Temporary dimensions: the distances around the selected wall, or from a window / door to the next walls.

Click a number to type a new distance (eto/dimbox.py): the wall moves, its corners and the walls ending on it
follow, and its windows keep their place. The lock beside a number holds that distance when walls move.

    build(doc, lib, driver, mode, near)     [Label] of one selected assembly
    draw(disp, vp, labels, ...)             lines, ticks, number and lock, in screen space
    hit(vp_id, xy, labels)                  (Label, "number" | "lock") under the mouse
    preview(doc, lib, label, text)          (polylines, message): what a typed value would do; nothing changes
    commit(doc, lib, label, text)           do it: one undo step. Raises with a sentence for the user

Finding the distances takes the walls from wallnet's cache, so a selection costs one pass over them.
"""

import Rhino
import System

from .. import engine, meta, runs, safe, theme, timing, units, wallnet

G = Rhino.Geometry
PF = System.Drawing.PointF


class Label(object):
    def __init__(self, driver_id, kind, dim, p, q, text, locked=None, lockable=False, stuck=None):
        self.driver_id, self.kind, self.dim = driver_id, kind, dim
        self.p, self.q, self.text = p, q, text
        self.locked, self.lockable = locked, lockable
        self.stuck = stuck              # why it can't be typed, or None
        self.rects = {}                 # viewport id -> (number rect, lock rect or None), from the last draw

    def __repr__(self):
        return "Label({} {})".format(self.kind, self.text)


def fmt(inches):
    return units.format_inches(inches)


# -- finding them --------------------------------------------------------------------------------------------
def pick_run(wall, near=None):
    """The segment a wall's dimensions belong to: the one clicked (near: a plan point in inches), else its
    longest."""
    rs = wall.runs()
    if not rs:
        return None
    if near is not None:
        def far(r):
            s = min(max(r.along(near), 0.0), r.L)
            return runs.length(runs.sub(near, r.at(s, min(max(r.off(near), r.lo), r.hi))))
        return min(rs, key=far)
    return max(rs, key=lambda r: r.L)


def build(doc, lib, d, mode="faces", near=None):
    s = units.inch_scale(doc)
    walls = wallnet.net(doc, lib)
    kind = meta.get(d, meta.TYPE)
    if kind == "wall":
        w = wallnet.find(walls, d.Id)
        run = None if w is None or w.curved else pick_run(w, near)
        if run is None:
            return []
        z, dims, stuck = w.z0 * s, runs.neighbors(walls, run, mode), w.fixed
        if stuck:
            stuck = "This wall can't be moved here: " + stuck
    elif kind == "opening":
        at = wallnet.opening_run(doc, lib, d, walls)
        if at is None:
            return []
        run, along, half, _ = at
        z, dims, stuck = run.wall.z0 * s, runs.opening_dims(walls, run, along, half), None
        dims = [x for x in dims if x.value > 0.05]
    else:
        return []
    out = []
    for x in dims:
        lockable = x.kind == "wall" and x.other is not None and x.other[0] != x.run[0]
        lid = wallnet.lock_between(doc, x.run, x.other) if lockable else None
        P = lambda t: G.Point3d(t[0] * s, t[1] * s, z)
        out.append(Label(d.Id, kind, x, P(x.p), P(x.q), fmt(x.value), lid, lockable, stuck))
    return out


# -- typing one ---------------------------------------------------------------------------------------------------
def _move(doc, lib, label, value):
    walls = wallnet.net(doc, lib)
    if label.locked:
        raise runs.Refused("That distance is locked. Click its lock to free it first.")
    if label.stuck:
        raise runs.Refused(label.stuck)
    if label.kind == "opening":
        d = doc.Objects.FindId(label.driver_id)
        return walls, wallnet.slide_opening(doc, lib, d, label.dim, value)
    return walls, runs.set_dim(walls, label.dim, value, wallnet.pairs(wallnet.locks(doc, walls)))


def preview(doc, lib, label, text):
    """(polylines, message). A text that is no distance yet, or a move that can't be made, gives ([], why)."""
    try:
        value = units.parse_typed(text)
        walls, mv = _move(doc, lib, label, value)
    except (ValueError, runs.Refused) as ex:
        return [], str(ex)
    s = units.inch_scale(doc)
    out = []

    def add(pts, lo, hi, z0, z1):
        faces = runs.outline(pts, lo, hi)
        for z in (z0, z1):
            out.extend([[G.Point3d(x * s, y * s, z * s) for x, y in f] for f in faces])

    if label.kind == "opening":
        d = doc.Objects.FindId(label.driver_id)
        w = wallnet.find(walls, label.dim.run[0])
        i, along, _ = runs.segment_at(w.pts, mv)
        r, half = w.run(i), wallnet.half_width(lib, d)
        add([r.at(along - half), r.at(along + half)], w.lo, w.hi, w.z0, w.z0)
        return out, ""
    for wid, pts in mv.pts.items():
        w = wallnet.find(walls, wid)
        add(pts, w.lo, w.hi, w.z0, w.z1)
    return out, " ".join(sorted(set(mv.notes)))


def commit(doc, lib, label, text):
    """Write a typed distance. Returns a sentence about what happened ("" when it is what it was)."""
    value = units.parse_typed(text)
    if abs(value - label.dim.value) < 1.0 / 128:
        return ""
    walls, mv = _move(doc, lib, label, value)
    if label.kind == "opening":
        d = doc.Objects.FindId(label.driver_id)
        from .. import props
        with safe.edit(doc, "Mind Canvas: move opening", props.watched(doc, [d]), lib), \
                timing.span("dimension edit", "opening"):
            engine.update_opening(doc, d, {"station": mv}, lib=lib)
        return "Moved {}.".format(fmt(abs(label.dim.value - value)))
    wallnet.apply(doc, lib, mv, "move wall")
    n = len(mv.moved) - 1
    return "Wall moved {}.{}{}".format(
        fmt(abs(label.dim.value - value)), " A locked distance held, so {} more moved.".format(n) if n else "",
        " " + mv.notes[0] if mv.notes else "")


def toggle_lock(doc, lib, label):
    if label.locked:
        wallnet.unlock(doc, label.locked, label.dim.run[0], label.dim.other[0])
        return "Unlocked."
    wallnet.lock(doc, wallnet.net(doc, lib), label.dim.run, label.dim.other)
    return "Locked. This distance holds when these walls move."


# -- screen layout (pure numbers) -------------------------------------------------------------------------------------
def clip(a, b, w, h, pad=0.0):
    """The part of the screen segment a-b inside the view (0, 0, w, h), or None."""
    x0, y0, x1, y1 = a[0], a[1], b[0], b[1]
    dx, dy, t0, t1 = x1 - x0, y1 - y0, 0.0, 1.0
    for p, q in ((-dx, x0 - pad), (dx, w - pad - x0), (-dy, y0 - pad), (dy, h - pad - y0)):
        if abs(p) < 1e-12:
            if q < 0:
                return None
            continue
        r = q / p
        if p < 0:
            t0 = max(t0, r)
        else:
            t1 = min(t1, r)
        if t0 > t1:
            return None
    return (x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy)


def place(a, b, text_w, size, scale, lockable):
    """Where a dimension's number and lock go: beside the middle of the visible part of its line.
    Returns (number rect, lock rect or None), rects as (x, y, w, h), or None when it is off the screen."""
    seg = clip(a, b, size[0], size[1])
    if seg is None:
        return None
    (x0, y0), (x1, y1) = seg
    h = theme.num("canvas.number_label.height") * scale
    w = text_w + 2 * theme.num("canvas.number_label.side_padding") * scale
    lock = theme.num("size.lock_button") * scale if lockable else 0.0
    gap = 4 * scale if lockable else 0.0
    total = w + gap + lock
    mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    dx, dy = x1 - x0, y1 - y0
    flat = abs(dx) >= abs(dy)
    off = theme.num("canvas.dimension.extension") * scale + 4 * scale
    if flat:                    # the number sits above a line that runs across, beside one that runs up
        cx, cy = mx, my - off - 0.5 * h
    else:
        cx, cy = mx + off + 0.5 * total, my
    x = min(max(4.0, cx - 0.5 * total), max(4.0, size[0] - total - 4.0))
    y = min(max(4.0, cy - 0.5 * h), max(4.0, size[1] - h - 4.0))
    lr = (x + w + gap, y + 0.5 * (h - lock), lock, lock) if lockable else None
    return (x, y, w, h), lr


def inside(r, xy, pad=0.0):
    return r is not None and r[0] - pad <= xy[0] <= r[0] + r[2] + pad and r[1] - pad <= xy[1] <= r[1] + r[3] + pad


def apart(rects):
    """Shift label rects down so none covers another."""
    out = []
    for r in rects:
        if r is None:
            out.append(None)
            continue
        (x, y, w, h), lock = r
        W = w + (lock[0] + lock[2] - x - w if lock else 0)
        for _ in range(8):
            c = [o for o in out if o and x < o[0][0] + o[2] and o[0][0] < x + W and abs(o[0][1] - y) < h]
            if not c:
                break
            y = c[0][0][1] + h + 4
        dy = y - r[0][1]
        out.append(((x, y, w, h), (lock[0], lock[1] + dy, lock[2], lock[3]) if lock else None, W))
    return [(o[0], o[1]) if o else None for o in out]


def hit(vp_id, xy, labels):
    for lb in labels:
        r = lb.rects.get(vp_id)
        if r is None:
            continue
        if inside(r[1], xy, 3):
            return lb, "lock"
        if inside(r[0], xy, 3):
            return lb, "number"
    return None


# -- drawing -----------------------------------------------------------------------------------------------------------
def _col(rgb):
    return System.Drawing.Color.FromArgb(255, rgb[0], rgb[1], rgb[2])


def _seen(vp, p):
    if vp.IsParallelProjection:
        return True
    return (p - vp.CameraLocation) * vp.CameraDirection > 0


def measure(disp, text, px, font):
    try:
        return disp.Measure2dText(text, G.Point2d(0, 0), False, 0.0, px, font).Width
    except Exception:
        return len(text) * px * 0.56


def draw(disp, vp, labels, colors, scale, hot=None, editing=None):
    size = vp.Size
    size = (size.Width, size.Height)
    vid = str(vp.Id)
    font = theme.view_font(True)
    px = int(round(theme.num("type.style.canvas_number.px") * scale))
    measure_c, halo_c = _col(colors["measure"]), _col(colors["halo"])
    width = theme.num("canvas.dimension.width") * scale
    halo = theme.num("canvas.halo_width") * scale
    ext, tick = theme.num("canvas.dimension.extension") * scale, theme.num("canvas.dimension.tick") * scale
    lines, rects = [], []
    for lb in labels:
        lb.rects.pop(vid, None)
        if not (_seen(vp, lb.p) and _seen(vp, lb.q)):
            rects.append(None)
            continue
        a, b = vp.WorldToClient(lb.p), vp.WorldToClient(lb.q)
        a, b = (a.X, a.Y), (b.X, b.Y)
        L = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
        if L < 1.0:
            rects.append(None)
            continue
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        seg = clip(a, b, size[0], size[1], -20.0)
        if seg is not None:
            lines.append(seg)
        for x, y in (a, b):
            lines.append(((x - uy * ext, y + ux * ext), (x + uy * ext, y - ux * ext)))
            dx, dy = (ux - uy) * 0.7071 * tick, (uy + ux) * 0.7071 * tick
            lines.append(((x - dx, y - dy), (x + dx, y + dy)))
        rects.append(place(a, b, measure(disp, lb.text, px, font), size, scale, lb.lockable))
    pts = [(PF(a[0], a[1]), PF(b[0], b[1])) for a, b in lines]
    for a, b in pts:
        disp.Draw2dLine(a, b, halo_c, width + 2 * halo)
    for a, b in pts:
        disp.Draw2dLine(a, b, measure_c, width)
    for lb, r in zip(labels, apart(rects)):
        if r is None:
            continue
        lb.rects[vid] = r
        if lb is editing:
            continue                        # the text box sits there
        state = "locked" if lb.locked else ("hover" if hot and hot[0] is lb and hot[1] == "number" else "normal")
        _pill(disp, r[0], lb.text, state, px, font, scale)
        if r[1] is not None:
            _lock(disp, r[1], bool(lb.locked), bool(hot and hot[0] is lb and hot[1] == "lock"), scale)


def _plate(disp, r, radius, line, line_w, fill):
    x, y, w, h = r
    disp.DrawRoundedRectangle(PF(x + 0.5 * w, y + 0.5 * h), w, h, radius, _col(line), line_w, _col(fill))


def _pill(disp, r, text, state, px, font, scale):
    t = "canvas.number_label."
    _plate(disp, r, theme.num(t + "radius") * scale, theme.rgb(t + state + ".line"),
           theme.num(t + state + ".line_width") * scale, theme.rgb(t + state + ".fill"))
    disp.Draw2dText(text, _col(theme.rgb(t + state + ".text")),
                    G.Point2d(r[0] + 0.5 * r[2], r[1] + 0.5 * r[3]), True, px, font)


def _lock(disp, r, on, hot, scale):
    t = "canvas.number_label." + ("locked" if on else ("hover" if hot else "normal"))
    _plate(disp, r, theme.num("radius.small") * scale, theme.rgb(t + ".line"), theme.num(t + ".line_width") * scale,
           theme.rgb(t + ".fill"))
    ink = _col(theme.rgb(t + ".text"))
    k = theme.num("icon.size.small") * scale / 24.0
    ox, oy = r[0] + 0.5 * r[2] - 12 * k, r[1] + 0.5 * r[3] - 12 * k
    for st in theme.icon("lock" if on else "unlock"):
        for a, b in zip(st, st[1:]):
            disp.Draw2dLine(PF(ox + a[0] * k, oy + a[1] * k), PF(ox + b[0] * k, oy + b[1] * k), ink, theme.num("icon.stroke") * scale)


def message(disp, text, size, scale, y=None, error=False):
    """A line of text on a dark label near the top of the view (what just happened, or what a tool waits for)."""
    font = theme.view_font(False)
    px = int(round(theme.num("type.style.canvas_message.px") * scale))
    h = theme.num("canvas.message_label.height") * scale
    w = measure(disp, text, px, font) + 2 * theme.num("canvas.message_label.side_padding") * scale
    x = max(4.0, 0.5 * (size[0] - w))
    y = 12 * scale if y is None else y
    _plate(disp, (x, y, w, h), theme.num("canvas.message_label.radius") * scale, theme.rgb("canvas.message_label.line"),
           1.0, theme.rgb("canvas.message_label.fill"))
    disp.Draw2dText(text, _col(theme.rgb("control.message.error.icon" if error else "canvas.message_label.text")),
                    G.Point2d(x + 0.5 * w, y + 0.5 * h), True, px, font)
    return y + h + 6 * scale
