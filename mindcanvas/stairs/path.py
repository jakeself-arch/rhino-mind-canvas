"""The line a stair is drawn on, changed by its ends and its legs (openline.py). Landings are distances along the line, and
each one stays where it is on its own leg.

    update_params(doc, driver, changes, lib)   for kinds/stair.py: {"reach": [end, inches]}, {"leg": [i, inches]}"""

from .. import commit, library, meta, units
from ..openline import Refused, curve, leg, points, reach, slide


def _starts(pts):
    out = [0.0]
    for i in range(len(pts) - 1):
        out.append(out[-1] + leg(pts, i)[3])
    return out


def landings(old, new, at):
    """Distances along the old line -> along the new one."""
    a, b = _starts(old), _starts(new)
    out = []
    for q in at:
        k = 0
        while k < len(old) - 2 and q > a[k + 1]:
            k += 1
        u = leg(old, k)[2]
        d = q - a[k]
        p = (old[k][0] + u[0] * d - new[k][0], old[k][1] + u[1] * d - new[k][1])      # the same spot beside the new leg
        v = leg(new, k)[2]
        out.append(round(min(max(b[k] + p[0] * v[0] + p[1] * v[1], b[k]), b[k + 1]), 4))
    return out


def changed(curve_, params, changes, s):
    """(curve or None, params) with the changes made."""
    changes = dict(changes)
    end, side = changes.pop("reach", None), changes.pop("leg", None)
    params = commit.merged(params, changes)
    if end is None and side is None:
        return None, params
    pts = points(curve_, s)
    if pts is None:
        raise Refused("Only a stair on straight lines can be stretched like that.")
    new = reach(pts, int(end[0]), float(end[1])) if end is not None else pts
    if side is not None:
        if not 0 <= int(side[0]) < len(new) - 1:
            raise Refused("The stair has no leg {}.".format(side[0]))
        new = slide(new, int(side[0]), float(side[1]))
    if params.get("landings"):
        params["landings"] = landings(pts, new, [units.parse_length(q) for q in params["landings"]])
    return curve(new, s, curve_.PointAtStart.Z), params


def update_params(doc, driver, changes, lib=None):
    driver = doc.Objects.FindId(driver.Id)
    crv, params = changed(driver.Geometry, meta.params(driver), changes, units.inch_scale(doc))
    return commit.commit(doc, lib or library.get(), driver, params, curve=crv)
