"""Which cabinet a click means, and the corners of a cabinet for outlines and previews. Plain
Python; plan points in inches, z in inches above the floor."""

from . import catalog as cat
from . import shelving


def ray(run, origin, direction):
    """The cabinet a line of sight meets first: (distance, unit, inches along the path) or None.
    From above, the wall cabinets hide the back half of the base cabinets, as in the model."""
    best = None
    for u in run.units:
        if u.strip:
            continue
        leg = run.path.legs[u.leg]
        x, out = leg.local(origin[:2])
        dx = direction[0] * leg.X[0] + direction[1] * leg.X[1]
        dout = direction[0] * leg.F[0] + direction[1] * leg.F[1]
        t0, t1 = -1e18, 1e18
        for p, d, a, b in ((x, dx, u.x0, u.x1), (out, dout, 0.0, u.depth), (origin[2], direction[2], u.z0, u.z1)):
            if abs(d) < 1e-12:
                if not a <= p <= b:
                    t0, t1 = 1.0, 0.0
                    break
                continue
            ta, tb = sorted(((a - p) / d, (b - p) / d))
            t0, t1 = max(t0, ta), min(t1, tb)
        if t0 > t1 or t1 < 0:
            continue
        t = max(t0, 0.0)
        if best is None or t < best[0]:
            best = (t, u, leg.start + min(max(x + t * dx, u.x0), u.x1))
    return best


def corners(run, u, lift=0.0):
    """The eight corners (x, y, z) of a cabinet: bottom back left, back right, front right, front
    left, then the same on top."""
    leg = run.path.legs[u.leg]
    plan = [leg.pt(u.x0, 0.0), leg.pt(u.x1, 0.0), leg.pt(u.x1, u.depth), leg.pt(u.x0, u.depth)]
    return [(p[0], p[1], z) for z in (u.z0 + lift, u.z1 + lift) for p in plan]


def front(run, u):
    """Closed rectangle of a cabinet's front face."""
    c = corners(run, u)
    return [c[3], c[2], c[6], c[7], c[3]]


def is_boards(u):
    return not u.strip and cat.type_of(u.type).boards


def boards(run, u):
    """Closed rectangles of the shelves of a board unit, seen from the front and from above."""
    leg, out = run.path.legs[u.leg], []
    t = 1.5 if u.type == "floating" else shelving.BOARD_T
    for z in shelving.levels(u.type, u.z0, u.z1, run.st["shelf_count"], t):
        a, b = leg.pt(u.x0, u.depth), leg.pt(u.x1, u.depth)
        out.append([(a[0], a[1], z), (b[0], b[1], z), (b[0], b[1], z + t), (a[0], a[1], z + t), (a[0], a[1], z)])
        out.append([p + (z + t,) for p in (a, b, leg.pt(u.x1), leg.pt(u.x0), a)])
    return out


def outline(run):
    """Closed rectangles around each straight stretch of each row: its bottom, top and front; open
    boards show as the boards themselves."""
    out = [r for u in run.units if is_boards(u) for r in boards(run, u)]
    for row in (cat.BASE, cat.UPPER):
        for leg in run.path.legs:
            us = [u for u in run.units if u.leg == leg.index and u.row == row and not is_boards(u)]
            groups = []
            for u in sorted(us, key=lambda u: u.x0):
                g = groups[-1] if groups else None
                if g and abs(g[1] - u.x0) < 0.01 and abs(g[2] - u.z1) < 0.01 and abs(g[4] - u.z0) < 0.01:
                    g[1] = u.x1
                    g[3] = max(g[3], u.depth)
                else:
                    groups.append([u.x0, u.x1, u.z1, u.depth, u.z0])
            for x0, x1, z1, depth, z0 in groups:
                plan = [leg.pt(x0, 0.0), leg.pt(x1, 0.0), leg.pt(x1, depth), leg.pt(x0, depth), leg.pt(x0, 0.0)]
                out.append([(p[0], p[1], z0) for p in plan])
                out.append([(p[0], p[1], z1) for p in plan])
                a, b = plan[3], plan[2]
                out.append([(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1), (a[0], a[1], z0)])
    return out


def wall_side(a, b, q, reach=24.0):
    """Which side of the line a -> b (as drawn) the cabinets stand on when the wall's middle is at
    q: "right" when the wall is on its left. None when q is too far off or on the line."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = (dx * dx + dy * dy) ** 0.5
    if L < 1e-9:
        return None
    off = (dx * (q[1] - a[1]) - dy * (q[0] - a[0])) / L
    if abs(off) < 0.05 or abs(off) > reach:
        return None
    return "right" if off > 0 else "left"
