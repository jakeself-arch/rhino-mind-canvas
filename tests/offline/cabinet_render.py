"""Pictures of cabinet solids without Rhino (tests and docs only): mindcanvas/cabinets/shapes.py
solids -> triangles -> a shaded, outlined PNG. Needs numpy and Pillow.

    python tests/offline/cabinet_render.py <output folder>     draws the pictures of docs/CABINETS.md
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path[:0] = [os.path.join(HERE, "fake"), ROOT]


# -- triangles ------------------------------------------------------------------------------------
def _area(p):
    return 0.5 * sum(p[i - 1][0] * p[i][1] - p[i][0] * p[i - 1][1] for i in range(len(p)))


def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def triangulate(loops):
    """Triangles (as point triples) of a polygon with holes: holes bridged in, ears clipped."""
    outer = list(loops[0]) if _area(loops[0]) > 0 else list(reversed(loops[0]))
    holes = [list(h) if _area(h) < 0 else list(reversed(h)) for h in loops[1:]]
    for h in sorted(holes, key=lambda h: -max(p[0] for p in h)):
        k = max(range(len(h)), key=lambda i: h[i][0])
        m = h[k]
        edges = list(zip(outer, outer[1:] + outer[:1])) + [e for o in holes for e in zip(o, o[1:] + o[:1])]
        best = None
        for i, q in enumerate(outer):
            blocked = any(_hit(m, q, a, b) for a, b in edges if m not in (a, b) and q not in (a, b))
            d = (q[0] - m[0]) ** 2 + (q[1] - m[1]) ** 2
            if not blocked and (best is None or d < best[0]):
                a, b = outer[i - 1], outer[(i + 1) % len(outer)]
                convex = _cross(a, q, b) >= 0
                ok = (_cross(q, b, m) >= 0 and _cross(a, q, m) >= 0) if convex else (_cross(q, b, m) >= 0 or _cross(a, q, m) >= 0)
                if ok:
                    best = (d, i)
        i = best[1]
        outer = outer[:i + 1] + h[k:] + h[:k + 1] + outer[i:]
    idx = list(range(len(outer)))
    out = []
    guard = 0
    while len(idx) > 3 and guard < 20000:
        guard += 1
        for j in range(len(idx)):
            a, b, c = outer[idx[j - 1]], outer[idx[j]], outer[idx[(j + 1) % len(idx)]]
            if _cross(a, b, c) <= 1e-12:
                if abs(_cross(a, b, c)) <= 1e-12 and _between(a, b, c):
                    idx.pop(j)
                    break
                continue
            if any(_cross(a, b, p) > -1e-12 and _cross(b, c, p) > -1e-12 and _cross(c, a, p) > -1e-12
                   for p in (outer[i] for i in idx) if p not in (a, b, c)):
                continue
            out.append((a, b, c))
            idx.pop(j)
            break
        else:
            break
    if len(idx) == 3:
        out.append(tuple(outer[i] for i in idx))
    return out


def _between(a, b, c):
    return (b[0] - a[0]) * (b[0] - c[0]) + (b[1] - a[1]) * (b[1] - c[1]) <= 1e-12


def _hit(p, q, a, b):
    d1, d2, d3, d4 = _cross(p, q, a), _cross(p, q, b), _cross(a, b, p), _cross(a, b, q)
    return d1 * d2 < 0 and d3 * d4 < 0


def faces(solid):
    """Planar faces of a solid: [(loops of 3D points)], outline first."""
    k = solid[0]
    if k == "box":
        x0, x1, y0, y1, z0, z1 = solid[1:]
        return faces(("prism", "z", [[(x0, y0), (x1, y0), (x1, y1), (x0, y1)]], z0, z1))
    if k == "prism":
        axis, loops, a, b = solid[1:]
        P = {"x": lambda p, t: (t, p[0], p[1]), "y": lambda p, t: (p[0], t, p[1]), "z": lambda p, t: (p[0], p[1], t)}[axis]
        out = [[[P(p, t) for p in lp] for lp in loops] for t in (a, b)]
        for lp in loops:
            for i in range(len(lp)):
                p, q = lp[i - 1], lp[i]
                out.append([[P(p, a), P(q, a), P(q, b), P(p, b)]])
        return out
    if k == "cyl":
        p, q, r = solid[1:]
        d = [q[i] - p[i] for i in range(3)]
        L = math.sqrt(sum(c * c for c in d))
        d = [c / L for c in d]
        u = [0, 0, 1] if abs(d[2]) < 0.9 else [1, 0, 0]
        v = [d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0]]
        m = math.sqrt(sum(c * c for c in v))
        v = [c / m for c in v]
        w = [d[1] * v[2] - d[2] * v[1], d[2] * v[0] - d[0] * v[2], d[0] * v[1] - d[1] * v[0]]
        rings = [[tuple(o[i] + r * (math.cos(t) * v[i] + math.sin(t) * w[i]) for i in range(3))
                  for t in [2 * math.pi * n / 16 for n in range(16)]] for o in (p, q)]
        return [[rings[0]], [rings[1]]] + [[[rings[0][i - 1], rings[0][i], rings[1][i], rings[1][i - 1]]] for i in range(16)]
    if k == "poly":
        pts, fs = solid[1:]
        return [[[pts[i] for i in f]] for f in fs]
    raise ValueError(k)


def face_triangles(loops):
    """3D triangles of a planar face."""
    o = loops[0]
    n = [0.0, 0.0, 0.0]
    for i in range(len(o)):
        a, b = o[i - 1], o[i]
        n[0] += (a[1] - b[1]) * (a[2] + b[2])
        n[1] += (a[2] - b[2]) * (a[0] + b[0])
        n[2] += (a[0] - b[0]) * (a[1] + b[1])
    k = max(range(3), key=lambda i: abs(n[i]))
    ax = [i for i in range(3) if i != k]
    back = {}
    flat = []
    for lp in loops:
        f = []
        for p in lp:
            q = (p[ax[0]], p[ax[1]])
            back[q] = p
            f.append(q)
        flat.append(f)
    return [tuple(back[p] for p in t) for t in triangulate(flat)], n


# -- picture ---------------------------------------------------------------------------------------------
class Scene(object):
    def __init__(self):
        self.tris, self.colors, self.edges, self.alpha = [], [], [], []

    def add_solid(self, solid, xf, color, alpha=1.0, edges=True):
        cyl = solid[0] == "cyl"
        for loops in faces(solid):
            w = [[xf(p) for p in lp] for lp in loops]
            tris, _ = face_triangles(w)
            for t in tris:
                self.tris.append(t)
                self.colors.append(color)
                self.alpha.append(alpha)
            if edges and not (cyl and len(loops[0]) == 4):
                for lp in w:
                    self.edges += list(zip(lp, lp[1:] + lp[:1]))

    def add_run(self, points, params, style, materials, base_z=0.0, openings=()):
        from mindcanvas.cabinets import layout, shapes
        run = layout.solve(points, params, openings)
        placed, _ = shapes.run_solids(run, style)
        for pl in placed:
            X, o = pl.X, pl.origin
            Y = (-X[1], X[0])
            xf = lambda p, X=X, Y=Y, o=o: (o[0] + p[0] * X[0] + p[1] * Y[0], o[1] + p[0] * X[1] + p[1] * Y[1], p[2] + base_z)
            for role, solids in pl.groups.items():
                m = materials.get(shapes.material_of(role, style, pl.row)) or {}
                for s in solids:
                    self.add_solid(s, xf, m.get("color", (170, 170, 170)), 1.0 - 0.9 * float((m.get("render") or {}).get("transparency", 0)))
        return run


def render(scene, path, eye, target, size=(1400, 800), fov=35.0, ortho=None, background=(250, 250, 249), labels=()):
    """ortho = inches across the picture (None: perspective); labels = [(3D point, text)]."""
    import numpy as np
    from PIL import Image
    S = 2
    W, H = size[0] * S, size[1] * S
    eye, target = np.array(eye, float), np.array(target, float)
    f = target - eye
    f /= np.linalg.norm(f)
    r = np.cross(f, [0, 0, 1.0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    k = W / float(ortho) if ortho else 0.5 * W / math.tan(math.radians(0.5 * fov))

    def proj(P):
        d = P - eye
        x, y, z = d @ r, d @ u, d @ f
        if ortho:
            return np.stack([0.5 * W + k * x, 0.5 * H - k * y, z], -1)
        z = np.maximum(z, 1.0)
        return np.stack([0.5 * W + k * x / z, 0.5 * H - k * y / z, 1.0 / z], -1)

    T = np.array(scene.tris, float)
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    view = T.mean(axis=1) - eye if not ortho else np.broadcast_to(f, n.shape)
    n = np.where((np.sum(n * view, axis=1) > 0)[:, None], -n, n)
    sun = np.array([-0.35, -0.75, 0.9])
    sun /= np.linalg.norm(sun)
    shade = 0.78 + 0.26 * np.clip(n @ sun, 0, 1) + 0.04 * n[:, 2]
    P = proj(T)
    img = np.empty((H, W, 3))
    img[:] = background
    far = np.inf if ortho else 0.0
    zb = np.full((H, W), far)
    order = sorted(range(len(T)), key=lambda i: scene.alpha[i] < 0.99)
    nearer = (lambda a, b: a < b - 1e-9) if ortho else (lambda a, b: a > b * (1 + 1e-9))

    def raster(t, col, alpha):
        x0, y0 = max(int(t[:, 0].min()), 0), max(int(t[:, 1].min()), 0)
        x1, y1 = min(int(t[:, 0].max()) + 2, W), min(int(t[:, 1].max()) + 2, H)
        if x0 >= x1 or y0 >= y1:
            return
        a, b, c = t
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(den) < 1e-12:
            return
        ys, xs = np.mgrid[y0:y1, x0:x1] + 0.5
        l0 = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / den
        l1 = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / den
        l2 = 1 - l0 - l1
        z = l0 * a[2] + l1 * b[2] + l2 * c[2]
        m = (l0 >= -1e-9) & (l1 >= -1e-9) & (l2 >= -1e-9) & nearer(z, zb[y0:y1, x0:x1])
        sub = img[y0:y1, x0:x1]
        sub[m] = sub[m] * (1 - alpha) + np.array(col) * alpha
        if alpha > 0.99:
            zb[y0:y1, x0:x1][m] = z[m]

    split = [i for i in order if scene.alpha[i] >= 0.99]
    for i in split:
        raster(P[i], np.clip(np.array(scene.colors[i], float) * shade[i], 0, 255), 1.0)
    # edges, hidden ones left out by the depth buffer
    if scene.edges:
        E = proj(np.array(scene.edges, float))
        for a, b in E:
            m = int(max(abs(b[0] - a[0]), abs(b[1] - a[1]))) + 1
            if m > 20000:
                continue
            t = np.linspace(0, 1, m + 1)[:, None]
            q = a + (b - a) * t
            xi, yi = q[:, 0].astype(int), q[:, 1].astype(int)
            ok = (xi >= 0) & (xi < W - 1) & (yi >= 0) & (yi < H - 1)
            xi, yi, z = xi[ok], yi[ok], q[ok, 2]
            vis = (z <= zb[yi, xi] + 0.35) if ortho else (z >= zb[yi, xi] * (1 - 0.0025))
            img[yi[vis], xi[vis]] = img[yi[vis], xi[vis]] * 0.35
    for i in order[len(split):]:
        raster(P[i], np.clip(np.array(scene.colors[i], float) * shade[i], 0, 255), scene.alpha[i])
    im = Image.fromarray(np.clip(img, 0, 255).astype("uint8")).resize(size, Image.LANCZOS)
    if labels:
        from PIL import ImageDraw, ImageFont
        d, font = ImageDraw.Draw(im), ImageFont.load_default(19)
        for p, text in labels:
            x, y = proj(np.array([p], float))[0][:2] / S
            d.text((x - 0.5 * d.textlength(text, font=font), y), text, fill=(40, 40, 40), font=font)
    if path:
        im.save(path)
    return im


def library():
    out = {"materials": {}, "assemblies": {}}
    for sec in out:
        folder = os.path.join(ROOT, "library", sec)
        for name in sorted(os.listdir(folder)):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                out[sec].update((k, v) for k, v in json.load(f).items() if not k.startswith("_"))
    return out


# -- the pictures of docs/CABINETS.md ---------------------------------------------------------------------
def paint(ops, W, H, path, k=2):
    """cabinets/elevation.py drawing instructions into a PNG (what the Eto window draws)."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (int(W * k), int(H * k)), "white")
    d, f = ImageDraw.Draw(im), ImageFont.load_default(11 * k)
    for o in ops:
        if o[0] == "rect":
            _, x, y, w, h, fill, line, lw, dash = o
            d.rectangle([x * k, y * k, (x + w) * k, (y + h) * k], fill=fill, outline=line, width=max(1, int(round(lw * k))) if line else 0)
        elif o[0] == "line":
            _, a, b, c, e, col, lw, dash = o
            d.line([a * k, b * k, c * k, e * k], fill=col, width=max(1, int(round(lw * k))))
        else:
            _, x, y, t, col, align, bold = o
            w = d.textlength(t, font=f)
            d.text((x * k - (0 if align == "left" else w / 2 if align == "center" else w), y * k), t, fill=col, font=f)
    im.save(path)


KITCHEN = [(0, 0), (0, 132), (168, 132)]
KITCHEN_PRM = {"run": "kitchen", "pieces": [{"id": "a", "type": "fridge", "at": 10}, {"id": "b", "type": "sink", "at": 200},
                                          {"id": "c", "type": "dishwasher", "at": 228}, {"id": "d", "type": "range", "at": 262},
                                          {"id": "e", "type": "drawers", "at": 290}]}
WINDOW = [(50, 132, 86, 132, 42, 84)]


def room(sc):
    """Two walls with the window and a floor around the kitchen."""
    same = lambda p: p
    wall, floor = (236, 234, 228), (214, 206, 194)
    x0, x1, z0, z1 = WINDOW[0][0], WINDOW[0][2], WINDOW[0][4], WINDOW[0][5]
    sc.add_solid(("prism", "y", [[(-5, 0), (168, 0), (168, 102), (-5, 102)], [(x0, z0), (x0, z1), (x1, z1), (x1, z0)]], 132, 137), same, wall)
    sc.add_solid(("box", -5, 0, 0, 132, 0, 102), same, wall)
    sc.add_solid(("box", -5, 168, 0, 137, -1, 0), same, floor)


def shelf_pictures(out, st, M):
    """Every open shelf type with its name, and shelves in place of the wall cabinets of a kitchen."""
    from mindcanvas.cabinets import catalog as cat
    same = lambda p: p
    wall, floor = (238, 236, 231), (218, 211, 200)
    sc, labels = Scene(), []
    rows = [("floating", "bracket", "hanging", "frame", "cubbies", "plate_rack"), ("open", "drawer_open", "legs", "tall_open", "frame_tall")]
    for j, keys in enumerate(rows):
        z = 0 if j else 128
        sc.add_solid(("box", -20, 418, 0, 3, z, z + 104), same, wall)
        sc.add_solid(("box", -20, 418, -40, 3, z - 1, z), same, floor)
        for i, k in enumerate(keys):
            x = i * 70 + (0 if j == 0 else 14 * i)
            name = "Shaker White" if i % 2 == 0 else "Two Tone Navy"
            t = cat.type_of(k)
            if not j:
                sc.add_run([(x, 0), (x + 48, 0)], {"run": "shelves", "upper_fill": k, "count": 1, "upper_depth": 10 if t.boards else 13,
                                                  "upper_bottom": 50, "upper_height": 34}, st(name), M, base_z=z)
            else:
                sc.add_run([(x, 0), (x + 48, 0)], {"run": "tall" if t.tall else "base", "base_fill": k, "count": 1, "left_end": "open",
                                                  "right_end": "open"}, st(name), M, base_z=z)
            labels.append(((x + 24, -40, z - 3), cat.label(k)))
    render(sc, out("cabinets_shelves"), (99, -900, 300), (199, 0, 106), (1800, 1080), ortho=462, labels=labels)
    sc = Scene()
    room(sc)
    prm = dict(KITCHEN_PRM, upper_fill="floating", upper_height=26, upper_depth=10, pieces=KITCHEN_PRM["pieces"][1:] + [
        {"id": "s", "type": "drawer_open", "at": 24}, {"id": "t", "type": "cubbies", "at": 70}])
    sc.add_run(KITCHEN, prm, st("Two Tone Navy"), M, openings=WINDOW)
    render(sc, out("cabinets_shelves_kitchen"), (225, -165, 84), (72, 92, 46), (1500, 850), 56)


def pictures(folder):
    from mindcanvas.cabinets import elevation
    from mindcanvas.cabinets import style as cabstyle
    lib = library()
    M = lib["materials"]
    st = lambda n: cabstyle.merged(lib["assemblies"]["Cabinet - " + n])
    out = lambda n: os.path.join(folder, n + ".png")
    for name, style in (("cabinets_kitchen", "Shaker White"), ("cabinets_kitchen_navy", "Two Tone Navy")):
        sc = Scene()
        room(sc)
        sc.add_run(KITCHEN, KITCHEN_PRM, st(style), M, openings=WINDOW)
        render(sc, out(name), (232, -150, 82), (72, 100, 44), (1500, 850), 46)
    sc = Scene()
    names = [n for n in lib["assemblies"] if n.startswith("Cabinet -")]
    for i, n in enumerate(names):
        x, z = (i % 4) * 150, (1 - i // 4) * 115
        sc.add_run([(x, 0), (x + 126, 0)], {"run": "kitchen", "left_end": "open", "right_end": "open", "pieces": [
            {"type": "drawers", "at": 20}, {"type": "sink", "at": 63}, {"type": "glass", "row": "upper", "at": 110}]},
            cabstyle.merged(lib["assemblies"][n]), M, base_z=z)
    render(sc, out("cabinets_styles"), (288, -400, 102), (288, 0, 102), (1800, 720), ortho=600)
    sc = Scene()
    sc.add_run([(0, 0), (96, 0)], {"run": "island", "pieces": [{"type": "drawers", "at": 10}]}, st("Two Tone Navy"), M)
    sc.add_run([(140, 40), (212, 40)], {"run": "vanity", "left_end": "open", "right_end": "open", "pieces": [
        {"type": "sink", "at": 36}, {"type": "drawers", "at": 5}, {"type": "drawers", "at": 70}]}, st("Flat White Oak"), M)
    sc.add_run([(250, 40), (394, 40)], {"run": "bookcase"}, st("Inset Sage"), M)
    sc.add_run([(430, 40), (502, 40)], {"run": "bench"}, st("Beadboard Cottage"), M)
    sc.add_run([(540, 40), (620, 40)], {"run": "tall", "pieces": [{"type": "oven", "at": 60}, {"type": "tall_open", "at": 10, "width": 24}]},
               st("Slim Shaker Walnut"), M)
    render(sc, out("cabinets_runs"), (310, -560, 150), (310, 40, 42), (1800, 620), 62)
    shelf_pictures(out, st, M)
    c = elevation.Controller(KITCHEN, KITCHEN_PRM, st("Shaker White"), WINDOW, 1100, 420)
    c.sel = ("base", 290)
    paint(elevation.picture(c), 1100, 420, out("cabinets_window"))


if __name__ == "__main__":
    where = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "docs", "captures")
    pictures(where)
    print("Pictures in " + os.path.abspath(where))
