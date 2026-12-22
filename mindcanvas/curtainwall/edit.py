"""Changes to a curtain wall that keep its grid together: one grid line or transom moved, an end pulled, all as one commit
that either works or leaves the wall as it was (commit.py). The same rules as the grid editor (gridedit.py).

    {"move_line": [k, u]}         grid line k to u inches along the grid; its doors stay in their bays
    {"move_transom": [i, z]}      horizontal line i of the grid editor's model to z inches above the base
    {"reach": [end, inches]}      the first (0) or last (-1) leg of the line gets longer; lines and doors stay where they are
    anything else                 plain settings"""

from .. import commit, library, meta, openline, units
from . import gridedit, gridio

Refused = commit.Refused


class Plan(object):
    def __init__(self, params, curve=None, doors=()):
        self.params, self.curve, self.doors = params, curve, list(doors)        # doors: [(opening id, station)]


def plan(ctx, params, changes):
    """What the changes come to for the wall `ctx` was made from (kinds/curtainwall.make_context)."""
    changes = dict(changes)
    line, tran, end = changes.pop("move_line", None), changes.pop("move_transom", None), changes.pop("reach", None)
    out = Plan(commit.merged(params, changes))
    if line is not None or tran is not None:
        _grid(ctx, out, line, tran)
    if end is not None:
        _reach(ctx, out, int(end[0]), float(end[1]))
    return out


def _grid(ctx, out, line, tran):
    g, s = ctx.grid, ctx.s
    station = lambda u: g.station_of(g.point_at_u(u * s))
    m = gridio.read(ctx)
    try:
        if line is not None:
            m.move_vertical(int(line[0]), float(line[1]))
        if tran is not None:
            m.move_hline(int(tran[0]), float(tran[1]))
    except (gridedit.EditRefused, IndexError) as ex:
        raise Refused(str(ex) or "That line isn't there.")
    new = m.export(station)
    for k in ("transoms", "stack") + (("grid", "verticals") if line is not None else ()):
        if k in new:
            out.params[k] = new[k]
    if line is not None:
        for op in ctx.openings or []:
            hit = g.cell_at(op.plane.Origin)
            if hit is not None and hit[0] in (int(line[0]) - 1, int(line[0])):
                out.doors.append((op.id, round(station(m.mid(hit[0])), 4)))


def _reach(ctx, out, end, by):
    s, raw = ctx.s, ctx.raw_curve
    pts = openline.points(raw, s)
    if pts is None:
        raise Refused("Only a curtain wall on straight lines can be stretched like that.")
    out.curve = openline.curve(openline.reach(pts, end, by), s, raw.PointAtStart.Z)
    if end != 0:
        return
    move = lambda v: v + by                                             # stations count from the start as drawn
    out.params.update(carried(ctx.cw, move, out.curve.GetLength() / s, out.params.get("flip")))
    out.doors += [(o.Id, round(move(units.parse_length(meta.params(o).get("station", 0))), 4)) for o in _hosted(ctx)]


def carried(cw, where, length, flip=False):
    """The settings that are places along a wall whose line changed: its own grid lines, the bays a transom crosses, the bays
    with their own panel. cw: the merged settings; where(station) -> the same place on the new line; length: of the new line."""
    move = lambda v: round(where(units.parse_length(v)), 4)
    out, lines = {}, [move(v) for v in cw.get("verticals") or []]
    if lines:
        out["verticals"] = [v for v in lines if 0 < v < length]
    if any(isinstance(t, dict) and t.get("at") for t in cw.get("transoms") or []):
        out["transoms"] = [dict(t, at=[move(v) for v in t["at"]]) if isinstance(t, dict) and t.get("at") else t for t in cw["transoms"]]
    gone = len([v for v in lines if v <= 0])
    cells = (cw.get("infill") or {}).get("cells")
    if gone and cells and not flip:       # bays count from the start (flipped: from the other end)
        out["infill"] = dict(cw["infill"], cells=renumbered(cells, lambda b: b - gone))
    return out


def renumbered(cells, bay):
    """infill cells {"bay,row": type} with every bay counted anew (bay(old) < 0: it is gone)."""
    out = {}
    for k, v in cells.items():
        b, r = str(k).replace(" ", "").split(",")
        if bay(int(b)) >= 0:
            out["{},{}".format(bay(int(b)), r)] = v
    return out


def mirrored(ctx, params):
    """A mirrored wall is flipped, so its bays count from the other end: its special panels go with them."""
    infill = ctx.cw.get("infill") or {}
    if not infill.get("cells"):
        return params
    n = len(ctx.grid.bays)
    return dict(params, infill=dict(infill, cells=renumbered(infill["cells"], lambda b: n - 1 - b)))


def _hosted(ctx):
    from ..openings import core
    return core.hosted(ctx.doc, ctx.driver_id) if ctx.driver_id is not None else []


def update_params(doc, driver, changes, lib=None):
    from ..kinds import curtainwall as kind
    from ..openings import core
    lib = lib or library.get()
    driver = doc.Objects.FindId(driver.Id)
    params = meta.params(driver)
    if not set(changes) & {"move_line", "move_transom", "reach"}:
        return commit.commit(doc, lib, driver, commit.merged(params, changes))
    p = plan(kind.make_context(doc, lib, driver, meta.get(driver, meta.ASSEMBLY), params), params, changes)
    old = [(oid, meta.params(doc.Objects.FindId(oid)).get("station")) for oid, _ in p.doors]

    def doors(stations):
        for oid, x in stations:
            core.update(doc, doc.Objects.FindId(oid), {"station": x})
    return commit.commit(doc, lib, driver, p.params, curve=p.curve, also=(lambda: doors(p.doors), lambda: doors(old)))
