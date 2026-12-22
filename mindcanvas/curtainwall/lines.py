"""A curtain wall as lines, before it is built: every pane between its frames, and the wall's box. From the same grid and
the same ends the solids come from, so what shows is what gets built."""

import Rhino

G = Rhino.Geometry


def of(ctx):
    from . import build
    b = build.Builder(ctx)
    b.plan()
    g, S, s = b.grid, b.S, b.s
    yf, yb = b.yG - S.q_front() * s, b.yG - S.q_back() * s
    half = 0.5 * b.wh
    out = []
    rows = [[], [], [], []]                          # front bottom, front top, back bottom, back top
    for bay in g.bays:
        eL, eR = b.ends[(bay.index, 0)], b.ends[(bay.index, 1)]
        for y, lo, hi in ((yf, rows[0], rows[1]), (yb, rows[2], rows[3])):
            for u in (eL.miter.u(y), eR.miter.u(y)):
                for row, z in ((lo, g.base_z), (hi, g.top_z)):
                    p = bay.world(u, y, z)
                    if not row or p.DistanceTo(row[-1]) > ctx.tol:
                        row.append(p)
        u0, u1 = eL.cover.u(yf), eR.cover.u(yf)
        hs = b.bay_horizontals(bay)
        for h0, h1 in zip(hs, hs[1:]):
            z0 = g.base_z if getattr(h0, "door", False) else b.zc(h0) + half
            z1 = b.zc(h1) - half
            if u1 - u0 > ctx.tol and z1 - z0 > ctx.tol:
                p = [bay.world(u, yf, z) for u, z in ((u0, z0), (u1, z0), (u1, z1), (u0, z1))]
                out.append(p + [G.Point3d(p[0])])
    if not g.closed:
        for i in (0, -1):
            out.append([rows[0][i], rows[1][i], rows[3][i], rows[2][i], rows[0][i]])
    return rows + out
