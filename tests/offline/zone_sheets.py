"""Pictures of walls with several wall types, drawn from the parts the wall builder makes (solids that answer "is this
point inside?", soliddoc.py). Needs numpy and Pillow: python tests/offline/zone_sheets.py [folder]"""
import math
import multiprocessing
import os
import sys
import types

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import soliddoc as sd

doc, lib = sd.install()
FC, LS = "Ext - 2x6 Wood, Fiber Cement", "Ext - Limestone Veneer / 2x6 Wood"
RE = 'Ext - Rammed Earth, 18" Solid'
VOX = 0.5                                      # inches
INK, PAPER = (20, 20, 20), (255, 255, 255)


def font(px):
    try:
        return ImageFont.truetype("DejaVuSans.ttf", px)
    except IOError:
        return ImageFont.load_default()


def tone(part):
    if getattr(part, "color", None):
        return part.color
    m = lib.data["materials"].get(part.material) or {}
    return tuple(m.get("color") or (120, 120, 124))


def walls(pts, zones, openings, siding, height=108):
    for o in list(doc.Objects.d.values()):
        doc.Objects.Delete(o, True)
    prm = {"zones": zones, "extras": [{"component": "siding", "name": "Siding (exterior)", "options": {"style": siding, "face": "exterior"}}] if siding else []}
    w = sd.add_wall(doc, lib, sd.line(*pts), height=height, assembly=FC, **prm)
    for st, wd, h, sill in openings:
        sd.add_opening(doc, lib, w, "Window - Fixed" if sill else "Door - Hollow Metal", st, width=wd, height=h, sill=sill)
    b = sd.Built(doc, lib, w)
    b.solids += [q for op in b.ctx.openings for q in unit(op, b.s)]
    return b


def unit(op, s):
    """A plain frame and its glass: the window units themselves are left out by the stand-in."""
    x, z0, z1, t = op.rx - 0.5 * s, op.rz0 + 0.5 * s, op.rz1 - 0.5 * s, 2.0 * s
    y1 = op.y_ext - 0.25 * s
    y0 = y1 - 3.0 * s
    part = lambda name, color: types.SimpleNamespace(role="unit", layer_name="Window", material=name, color=color)
    box = lambda *q: sd.Block(sd.Solid((q[0], q[2], q[4], q[1], q[3], q[5]), lambda *a: True), op.plane)
    f = part("Frame", (58, 60, 64))
    return [(f, box(-x, -x + t, y0, y1, z0, z1)), (f, box(x - t, x, y0, y1, z0, z1)), (f, box(-x, x, y0, y1, z0, z0 + t)),
            (f, box(-x, x, y0, y1, z1 - t, z1)), (part("Glass", (150, 172, 184)), box(-x, x, y0 + s, y0 + 2 * s, z0, z1))]


def fill(arg):
    """Voxels of some of the solids: [(index array, color)]."""
    case, k, n, lo, dims, skip = arg
    b = walls(*case)
    s = b.s / 1.0
    out = []
    for i, (p, g) in enumerate(b.solids):
        if i % n != k or p.layer_name in skip:
            continue
        bb = [v / s for v in g.box()]
        ax = []
        for d in range(3):
            a, c = bb[d], bb[d + 3]
            i0, i1 = max(int((a - lo[d]) / VOX), 0), min(int(math.ceil((c - lo[d]) / VOX)), dims[d])
            e = min(0.02, (c - a) / 4)
            ax.append([(j, min(max(lo[d] + (j + 0.5) * VOX, a + e), c - e)) for j in range(i0, i1)
                       if c - a < VOX or a <= lo[d] + (j + 0.5) * VOX <= c])
            if not ax[-1] and i1 > i0:
                ax[-1] = [(i0, 0.5 * (a + c))]
        # layer by layer: a layer whose probes answer like the one below it is the same
        XY = [(x, y) for x in ax[0] for y in ax[1]]
        some = ax[2][::max(len(ax[2]) // 9, 1)]
        XY = [q for q in XY if any(g.has(q[0][1] * s, q[1][1] * s, z * s) for _, z in some)]
        probe = XY[::max(len(XY) // 250, 1)]
        pts, was, mask = [], None, []
        for zi, z in ax[2]:
            now = [g.has(x[1] * s, y[1] * s, z * s) for x, y in probe]
            if now != was:
                mask = [(x[0], y[0]) for x, y in XY if g.has(x[1] * s, y[1] * s, z * s)]
                was = now
            pts += [(x, y, zi) for x, y in mask]
        if pts:
            out.append((np.array(pts, dtype=np.int32), tone(p)))
    return out


def grid(case, skip=("Framing", "Gypsum")):
    b = walls(*case)
    s = b.s
    bb = np.array([g.box() for p, g in b.solids if p.layer_name not in skip]) / s
    lo, hi = bb[:, :3].min(0) - 2, bb[:, 3:].max(0) + 2
    dims = tuple(int(math.ceil(v / VOX)) for v in hi - lo)
    n = 4
    with multiprocessing.Pool(n) as pool:
        got = pool.map(fill, [(case, k, n, lo, dims, skip) for k in range(n)])
    V = np.zeros(dims + (3,), dtype=np.uint8)
    H = np.zeros(dims, dtype=bool)
    for q in got:
        for idx, col in q:
            V[idx[:, 0], idx[:, 1], idx[:, 2]] = col
            H[idx[:, 0], idx[:, 1], idx[:, 2]] = True
    return V, H, lo, b


def splat(P, d, zoom, pad=4):
    """Depth map of points seen along d (parallel light): (map, column, row, depth) with `zoom` cells per voxel."""
    r = np.cross(d, [0, 0, 1.0])
    r /= np.linalg.norm(r)
    u = np.cross(r, d)
    x, y, t = P @ r * zoom, P @ u * zoom, P @ d
    return x, y, t, r, u


def nearest(c, r, t, w, h):
    """Smallest depth in every cell and the index of the point that has it (-1 = none)."""
    ok = np.nonzero((c >= 0) & (c < w) & (r >= 0) & (r < h))[0]
    k = r[ok] * w + c[ok]
    o = np.lexsort((t[ok], k))
    k, ok = k[o], ok[o]
    first = np.ones(len(k), bool)
    first[1:] = k[1:] != k[:-1]
    who, dep = np.full(w * h, -1, dtype=np.int64), np.full(w * h, 1e9)
    who[k[first]], dep[k[first]] = ok[first], t[ok[first]]
    return who.reshape(h, w), dep.reshape(h, w)


def view(V, H, azimuth, up_deg, size, zoom, ground, sun=(-0.5, -0.75, 0.62)):
    """A parallel view of the voxels with sun and shade. zoom: pixels per voxel."""
    W, Hh, ss = size[0], size[1], 2
    A, B = math.radians(azimuth), math.radians(up_deg)
    d = -np.array([math.cos(A) * math.cos(B), math.sin(A) * math.cos(B), math.sin(B)])
    L = -np.array(sun) / np.linalg.norm(sun)                    # the way the light goes
    F, N, C = [], [], []
    E = np.pad(H, 1)
    k = (np.arange(4) + 0.5) / 4
    for ax in range(3):
        for sg in (-1, 1):
            n = np.zeros(3)
            n[ax] = sg
            if n @ d >= 0 and n @ L >= 0:
                continue                                        # seen from neither the eye nor the sun
            idx = np.argwhere(H & ~np.roll(E, -sg, ax)[1:-1, 1:-1, 1:-1])
            o = [i for i in range(3) if i != ax]
            for p in k:
                for q in k:
                    f = idx + 0.0
                    f[:, ax] += (sg > 0)
                    f[:, o[0]] += p
                    f[:, o[1]] += q
                    F.append(f)
                    N.append(np.tile(n, (len(idx), 1)))
                    C.append(V[idx[:, 0], idx[:, 1], idx[:, 2]])
    P, N, C = np.vstack(F), np.vstack(N), np.vstack(C) / 255.0
    dims = np.array(H.shape)
    G0, G1 = np.meshgrid(np.arange(-0.5 * dims[0], 1.5 * dims[0], 0.2), np.arange(-0.5 * dims[1], 1.5 * dims[1], 0.2))
    floor = np.stack([G0.ravel(), G1.ravel(), np.full(G0.size, float(ground))], 1)
    P, N = np.vstack([P, floor]), np.vstack([N, np.tile([0, 0, 1.0], (len(floor), 1))])
    C = np.vstack([C, np.tile([0.9, 0.895, 0.88], (len(floor), 1))])
    # the sun's own picture tells what it reaches
    x, y, t, _, _ = splat(P, L, 1.0)
    c, r = np.floor(x - x.min()).astype(int), np.floor(y - y.min()).astype(int)
    front = N @ L < 0
    who, dep = nearest(c[front], r[front], t[front], c.max() + 1, r.max() + 1)
    lit = np.clip(-(N @ L), 0, 1) * (t < dep[r, c] + 2.2)
    # the eye's
    see = N @ d < 0
    P, N, C, lit = P[see], N[see], C[see], lit[see]
    x, y, t, rr, uu = splat(P, d, zoom * ss)
    m = np.array([dims[0] / 2, dims[1] / 2, dims[2] / 2])
    c = np.floor(x - m @ rr * zoom * ss + W * ss / 2).astype(int)
    r = np.floor(Hh * ss / 2 - (y - m @ uu * zoom * ss)).astype(int)
    who, dep = nearest(c, r, t, W * ss, Hh * ss)
    img = np.ones((Hh * ss, W * ss, 3)) * 0.93
    ok = who >= 0
    w = who[ok]
    img[ok] = np.clip(C[w] ** 2.2 * (0.42 + 0.95 * lit[w])[:, None], 0, 1) ** (1 / 2.2)
    e = np.zeros(ok.shape, bool)
    e[:, 1:] |= np.abs(dep[:, 1:] - dep[:, :-1]) > 7
    e[1:, :] |= np.abs(dep[1:, :] - dep[:-1, :]) > 7
    img[e & ok] *= 0.5
    return Image.fromarray((img.reshape(Hh, ss, W, ss, 3).mean((1, 3)) * 255).astype(np.uint8))


def section(case, x_ft, px=7.0, y=(-14, 14), z=(-4, 112), thin=("WRB",)):
    """The cut across a wall that runs along x, x_ft from its start: material tones and black outlines."""
    b = walls(*case)
    s = b.s
    X = x_ft * 12.0 * s
    W, H = int((y[1] - y[0]) * px), int((z[1] - z[0]) * px)
    ids = np.zeros((H, W), dtype=np.int32)
    img = np.ones((H, W, 3)) * 255
    for n, (p, g) in enumerate(b.solids):
        bb = [v / s for v in g.box()]
        if not bb[0] * s <= X <= bb[3] * s:
            continue
        c0, c1 = max(int((bb[1] - y[0]) * px), 0), min(int((bb[4] - y[0]) * px) + 1, W)
        r0, r1 = max(int((z[1] - bb[5]) * px), 0), min(int((z[1] - bb[2]) * px) + 1, H)
        for r in range(r0, r1):
            zz = min(max(z[1] - (r + 0.5) / px, bb[2] + 1e-3), bb[5] - 1e-3)
            for c in range(c0, c1):
                yy = min(max(y[0] + (c + 0.5) / px, bb[1] + 1e-3), bb[4] - 1e-3)
                if g.has(X, yy * s, zz * s):
                    ids[r, c], img[r, c] = n + 1, tone(p)
    e = np.zeros((H, W), bool)
    e[:, 1:] |= ids[:, 1:] != ids[:, :-1]
    e[1:, :] |= ids[1:, :] != ids[:-1, :]
    img[e] = 25
    return Image.fromarray(img.astype(np.uint8))


# a house corner seen from outside: the line of the wall runs down the east side, then west along the south side
CORNER = ((0, 11), (0, 0), (-14, 0))
STEP = [[0, 54], [180, 30]]                        # stone 4'-6" high around the corner, 2'-6" from 4' past it
OPEN = [(60, 40, 40, 54), (236, 60, 60, 20)]       # the first sits on the stone, the second crosses the line
SHOTS = (("stone", [{"style": LS, "line": STEP}], "Board and Batten 1x10"),
         ("earth", [{"style": RE, "line": [[0, 36], [84, 66], [180, 36]], "joint": "gap", "align": "exterior"}], "Reverse Board and Batten 1x10"))


def shot(name, folder):
    zones, siding = next((z, f) for n, z, f in SHOTS if n == name)
    V, H, lo, b = grid((CORNER, zones, OPEN, siding))
    for w in b.warnings:
        print("  note:", w)
    im = view(V, H, -52, 24, (1240, 860), 2.0, ground=(0 - lo[2]) / VOX)
    im.save(os.path.join(folder, name + ".png"), optimize=True)


def sections(folder):
    """The same two walls cut through, away from the windows: a ledge on shared studs, and a shadow gap over earth."""
    ims = []
    for name, zones, siding in SHOTS:
        ims.append(section((((0, 0), (-14, 0)), [dict(zones[0], line=30 if name == "stone" else 36)], [], siding), -6.45, px=9, y=(-14, 16), z=(-3, 66)))
    w, h = ims[0].size
    out = Image.new("RGB", (2 * w + 60, h + 60), PAPER)
    g = ImageDraw.Draw(out)
    for i, (im, t) in enumerate(zip(ims, ("Ledge, the studs run through", "Shadow gap over an earth base"))):
        out.paste(im, (i * (w + 60), 0))
        g.text((i * (w + 60) + 10, h + 18), t, INK, font(15))
    out.save(os.path.join(folder, "section.png"), optimize=True)


if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "docs", "zones")
    os.makedirs(folder, exist_ok=True)
    for n in sys.argv[2:] or [q[0] for q in SHOTS] + ["section"]:
        sections(folder) if n == "section" else shot(n, folder)
