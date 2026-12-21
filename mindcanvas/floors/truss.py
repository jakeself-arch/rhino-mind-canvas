"""Open web floor trusses: wood chords and webs lying flat, a post at each end, webs zigzagging between.

members(L, p) is plain 2D in inches: x along the truss from 0 to L, z up from the bottom chord. Four or five solids per
truss, all webs being one, so a floor of trusses stays light; every truss of one length shares a block.

Profile (library/profiles, type "truss"): width (across the truss), depth, chord and web (thickness on edge), panel
(greatest distance between the points where webs meet a chord).
"""

import math

from .. import units

LEAST_WEB_IN = 6.0          # shorter half panels than this: no webs


def sizes(p):
    return dict((k, units.parse_length(p.get(k, d))) for k, d in
                (("width", 3.5), ("depth", 18), ("chord", 1.5), ("web", 1.5), ("panel", 30)))


def _lean(run, rise, web):
    """A web that climbs `rise` over a zigzag step of `run`: (its cut along a chord, how far it leans over its height).
    Neighbours overlap by a quarter of that cut on each side of a node, so all webs are one solid."""
    lean = run
    for _ in range(40):
        cut = web * math.hypot(lean, rise) / rise
        lean = run - 0.5 * cut          # run + 2e - cut, e = cut / 4
    return cut, lean


def webs(x0, x1, lo, hi, web, panel):
    """The zigzag between the chords as one closed polygon, from the bottom at both ends. [] if it is too short."""
    if hi - lo < 2 * web:
        return []
    n = max(1, int(math.ceil((x1 - x0) / panel - 1e-9)))
    run, rise = (x1 - x0) / (2.0 * n), hi - lo
    for _ in range(40):                 # the end webs stand clear of the posts, so the nodes run from x0 + e to x1 - e
        cut, lean = _lean(run, rise, web)
        e = 0.25 * cut
        run = (x1 - x0 - 2 * e) / (2.0 * n)
    if run < LEAST_WEB_IN or lean <= 0:
        return []
    flat, notch = cut - e, e * rise / lean
    top, bottom = [(x0, lo)], [(x0 + cut, lo)]
    for i in range(1, 2 * n):
        x = x0 + e + i * run
        if i % 2:
            top += [(x - flat, hi), (x + flat, hi)]
            bottom.append((x, hi - notch))
        else:
            top.append((x, lo + notch))
            bottom += [(x - flat, lo), (x + flat, lo)]
    top.append((x1, lo))
    bottom.append((x1 - cut, lo))
    return bottom + top[::-1]


def members(length, p):
    """[(what, [(x, z), ...])]"""
    s = sizes(p)
    D, c, w = s["depth"], s["chord"], s["web"]
    box = lambda x0, x1, z0, z1: [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]
    out = [("bottom chord", box(0, length, 0, c)), ("top chord", box(0, length, D - c, D))]
    if length > 2 * w:
        out += [("post", box(0, w, c, D - c)), ("post", box(length - w, length, c, D - c))]
        z = webs(w, length - w, c, D - c, w, s["panel"])
        if z:
            out.append(("webs", z))
    return out
