"""Pictures of the siding patterns and trim styles, made from the same geometry the plugin builds, without Rhino.
Needs numpy, trimesh, embreex and Pillow (only for this script):

    python tests/offline/finishes_sheets.py [folder] [siding] [trim] [houses]      default: docs/finishes, all
"""
import math
import multiprocessing
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path[:0] = [os.path.join(HERE, "fake"), ROOT]
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from mindcanvas import library
from mindcanvas.finishes import field, styles, trimplan

lib = library.get()
INK, GREY, PAPER = (20, 20, 20), (95, 95, 95), (255, 255, 255)
WALL, GLASS, FRAME, ROOF, GROUND = (236, 234, 229), (150, 172, 184), (70, 72, 76), (92, 92, 96), (222, 221, 217)


def font(px, bold=False):
    for n in (("DejaVuSans-Bold.ttf",) if bold else ("DejaVuSans.ttf",)):
        try:
            return ImageFont.truetype(n, px)
        except IOError:
            pass
    return ImageFont.load_default()


def color(name):
    return tuple((lib.data["materials"].get(name) or {}).get("color") or (200, 200, 200))


def box(x0, x1, y0, y1, z0, z1):
    S = field.Solid()
    S.pts = [(x, y, z) for z in (z0, z1) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    S.faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return S


def render(scene, eye, at, w, h, fov=30.0, sun=(-0.5, -0.62, 0.6), ss=2, rays=10, seed=1, sky=(255, 255, 255)):
    """scene: [(Solid, rgb)]. A soft daylight picture with thin edge lines."""
    from trimesh import Trimesh
    from trimesh.ray.ray_pyembree import RayMeshIntersector
    V, F, C, n = [], [], [], 0
    for S, rgb in scene:
        t = np.array(list(S.triangles()), dtype=np.int64)
        if not len(t):
            continue
        V.append(np.array(S.pts, dtype=float))
        F.append(t + n)
        C.append(np.tile(np.array(rgb, dtype=float) / 255.0, (len(t), 1)))
        n += len(S.pts)
    m = Trimesh(np.vstack(V), np.vstack(F), process=False)
    C = np.vstack(C) ** 2.2
    ray = RayMeshIntersector(m)
    N = np.array(m.face_normals)
    eye, at = np.array(eye, float), np.array(at, float)
    d = (at - eye) / np.linalg.norm(at - eye)
    r = np.cross(d, [0, 0, 1.0])
    r /= np.linalg.norm(r)
    u = np.cross(r, d)
    W, H = w * ss, h * ss
    k = math.tan(math.radians(fov) / 2)
    X, Y = np.meshgrid((np.arange(W) + 0.5) / W * 2 - 1, 1 - (np.arange(H) + 0.5) / H * 2)
    D = d + (X.ravel()[:, None] * r * k + Y.ravel()[:, None] * u * k * H / W)
    D /= np.linalg.norm(D, axis=1)[:, None]
    O = np.tile(eye, (len(D), 1))
    f = ray.intersects_first(O, D)
    hit = f >= 0
    t = np.full(len(D), 1e9)
    nn, p0 = N[f[hit]], m.vertices[m.faces[f[hit]][:, 0]]
    t[hit] = np.einsum("ij,ij->i", p0 - eye, nn) / np.einsum("ij,ij->i", D[hit], nn)
    P = O[hit] + D[hit] * t[hit][:, None]
    flip = np.einsum("ij,ij->i", nn, D[hit]) > 0
    nn = np.where(flip[:, None], -nn, nn)
    P = P + nn * 0.01
    s = np.array(sun, float)
    s /= np.linalg.norm(s)
    lit = np.clip(nn @ s, 0, 1) * (ray.intersects_first(P, np.tile(s, (len(P), 1))) < 0)
    rng = np.random.RandomState(seed)
    ao = np.zeros(len(P))
    for _ in range(rays):
        q = rng.normal(size=(len(P), 3))
        q /= np.linalg.norm(q, axis=1)[:, None]
        q = q + nn * 1.001
        q /= np.linalg.norm(q, axis=1)[:, None]
        ao += (ray.intersects_first(P, q) < 0) * (0.65 + 0.35 * np.clip(q[:, 2] + 0.4, 0, 1))
    ao /= rays
    img = np.tile((np.array(sky) / 255.0) ** 2.2, (len(D), 1))
    base = C[f[hit]]
    img[hit] = base * (0.62 * ao[:, None] * np.array([0.93, 0.97, 1.05]) + 0.85 * lit[:, None] * np.array([1.06, 1.0, 0.92]))
    # edges: where the normal or the depth breaks
    nm = np.zeros((len(D), 3))
    nm[hit] = nn
    nm, dep = nm.reshape(H, W, 3), t.reshape(H, W)
    e = np.zeros((H, W))
    e[:, 1:] += np.abs(nm[:, 1:] - nm[:, :-1]).sum(2) > 0.35
    e[1:, :] += np.abs(nm[1:, :] - nm[:-1, :]).sum(2) > 0.35
    e[:, 1:] += np.abs(dep[:, 1:] - dep[:, :-1]) > 0.02 * np.minimum(dep[:, 1:], 1e6)
    img = img.reshape(H, W, 3) * (1 - 0.35 * np.clip(e, 0, 1))[:, :, None]
    img = img.reshape(h, ss, w, ss, 3).mean((1, 3))
    return Image.fromarray((np.clip(img, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8))


# -- siding: a stretch of wall that turns an outside corner ---------------------------------------------------------
def siding_card(name):
    rec = styles.record(lib, name)
    st = styles.siding(rec)
    big = st["joint"] == "shingle" or max(int(x) for x in (st["board"] if isinstance(st["board"], list) else [st["board"]])) >= 9
    H = 66.0 if big else 50.0
    path = field.Path([(-H * 1.25, 0), (0, 0), (0, H * 0.7)])
    scene = []
    for run in path.runs():
        S = field.cover(run, field.Region(0, run.length, 0, H), st)
        scene.append((S, color(st["material"])))
    scene.append((box(-H * 1.25, -0.02, 0.02, H * 0.7, 0.02, H - 0.02), WALL))
    w, h = 460, 330
    eye = np.array((H * 1.35, -H * 2.55, H * 1.25))
    img = render(scene, eye, (-H * 0.36, 0, H * 0.46), w, h, fov=33)
    # section through three boards
    card = Image.new("RGB", (w, h + 62), PAPER)
    card.paste(img, (0, 0))
    g = ImageDraw.Draw(card)
    g.text((12, h + 6), name, INK, font(17, True))
    g.text((12, h + 32), "{}, stands out {}".format(styles.describe(rec), styles.units.format_inches(styles.projection(st), 32)), GREY, font(14))
    return card


# -- trim: a window with its base, and the profiles cut through -------------------------------------------------------
def trim_card(name):
    rec = styles.record(lib, name)
    st = styles.trim(lib, rec)
    ext = styles.default_face(rec) == "exterior"
    W, H, hw, zb, zt = 84.0, 92.0, 18.0, 34.0, 72.0
    run = field.Run([(0, 0), (W, 0)], [(0, -1), (1, -1)], "end", "convex")
    side = field.Run([(W, 0), (W, 30)], [(1, -1), (1, 0)], "convex", "end")
    o = trimplan.Open(40, hw, zb, zt, (hw, zb, zt), False, None if ext else (zb - 0.75, 0.75))
    scene = []
    for r, opens in ((run, [o]), (side, [])):
        P = trimplan.plan(r, 0.0, H, st, opens)
        scene += [(m.solid, color(m.material)) for m in P.members]
        if ext:
            sd = styles.siding(styles.record(lib, "Lap - Bevel 6 in" if "Steel" not in name and "Fin" not in name else "Vertical Shiplap 1x6"))
            tone = (112, 122, 124) if "Slim" not in name else color("Cedar Siding")
            scene.append((field.cover(r, field.Region(P.u0, P.u1, P.lo, P.hi, P.holes), sd), tone))
    a, b = 40 - hw, 40 + hw
    for q in ((0, a, 0.0, 6, 0, H), (b, W - 0.0, 0.0, 6, 0, H), (a, b, 0.0, 6, 0, zb), (a, b, 0.0, 6, zt, H), (W - 6, W, 6, 30, 0, H)):
        scene.append((box(*q), WALL))
    jamb = color(rec.get("material")) if not ext else FRAME
    for q in ((a, a + 0.02, 0, 5, zb, zt), (b - 0.02, b, 0, 5, zb, zt), (a, b, 0, 5, zt - 0.02, zt), (a, b, 0, 5, zb, zb + 0.02)):
        scene.append((box(*q), jamb))
    y = 1.0 if ext else 3.5
    for q in ((a, a + 1.75, y, y + 2, zb, zt), (b - 1.75, b, y, y + 2, zb, zt), (a, b, y, y + 2, zb, zb + 1.75), (a, b, y, y + 2, zt - 1.75, zt)):
        scene.append((box(*q), FRAME))
    scene.append((box(a, b, y + 1, y + 1.2, zb, zt), GLASS))
    scene.append((box(-60, W + 40, -60, 0, -0.5, 0) if not ext else box(-60, W + 60, -80, 60, -6.5, -6), GROUND))
    w, h, sw = 430, 400, 270
    img = render(scene, (W * 1.32, -150, 74), (W * 0.52, 0, 44), w, h, fov=34, sun=(-0.42, -0.75, 0.5))
    card = Image.new("RGB", (w + sw, h + 64), PAPER)
    card.paste(img, (sw, 0))
    g = ImageDraw.Draw(card)
    # profiles, cut: the wall at the left, black = the piece
    shapes = []
    for key, label in (("casing", "casing"), ("base", "base"), ("corner", "corner"), ("crown", "crown" if not ext else "frieze")):
        if st.get(key):
            shapes.append((label, st[key]["shape"]))
            if key == "casing" and st[key]["head"]:
                sh, z = [], 0.0
                for q in st[key]["head"]:
                    sh.append([(p[0] + z, p[1]) for p in q["shape"]])
                    z += max(p[0] for p in q["shape"])
                shapes.insert(1, ("head", sh))
    shapes = shapes[:4]
    k = min(28.0, min((h - 90) / max(max(p[0] for s in (sh if isinstance(sh[0], list) else [sh]) for p in s) for _, sh in shapes), 40))
    k = min(k, (sw - 20 - 26 * len(shapes)) / sum(max(p[1] for s in (sh if isinstance(sh[0], list) else [sh]) for p in s) for _, sh in shapes))
    x, base = 22, h - 44
    for label, sh in shapes:
        parts = sh if isinstance(sh[0], list) else [sh]
        x -= min(0.0, min(p[1] for s in parts for p in s)) * k
        tall = max(p[0] for s in parts for p in s)
        flip = label in ("crown", "frieze")
        g.line([(x, base + 6), (x, base - tall * k - 12)], fill=(150, 150, 150), width=1)
        for s in parts:
            pts = [(x + 1 + p[1] * k, base - ((tall - p[0]) if flip else p[0]) * k) for p in s]
            g.polygon(pts, fill=INK, outline=PAPER if len(parts) > 1 else INK)
        g.text((x - 2, base + 12), label, GREY, font(13))
        x += max(max(p[1] for s in parts for p in s) * k + 20, g.textlength(label, font=font(13)) + 10)
    g.text((12, h + 6), name, INK, font(17, True))
    note = rec.get("note", "")
    if len(note) > 84:
        note = note[:81].rsplit(" ", 1)[0] + " ..."
    g.text((12, h + 32), note, GREY, font(14))
    return card


def sheet(cards, cols, title, path, gap=26):
    w, h = cards[0].size
    rows = int(math.ceil(len(cards) / float(cols)))
    img = Image.new("RGB", (cols * w + (cols + 1) * gap, rows * (h + gap) + 86), PAPER)
    g = ImageDraw.Draw(img)
    g.text((gap + 12, 26), title, INK, font(30, True))
    for i, c in enumerate(cards):
        img.paste(c, (gap + (i % cols) * (w + gap), 86 + (i // cols) * (h + gap)))
    img.save(path, optimize=True)
    print(path, img.size)


# -- a small house, three ways --------------------------------------------------------------------------------------------
def house(arg):
    title, zones, trim_name, tones, path = arg
    L, D, Z, RISE = 336.0, 216.0, 108.0, 0.62
    ridge = Z + RISE * D / 2
    st = styles.trim(lib, styles.record(lib, trim_name)) if trim_name else {}
    walls = field.Path([(0, 0), (L, 0), (L, D), (0, D)], closed=True).runs()
    win = lambda u, hw=18.0, zb=32.0, zt=84.0: trimplan.Open(u, hw - 0.25, zb + 0.25, zt - 0.25, (hw + 0.375, zb - 0.375, zt + 0.375))
    door = lambda u: trimplan.Open(u, 17.75, 0, 83.75, (18.375, 0, 84.375), True)
    opens = {0: [win(52), win(110), door(182), win(262, 34)], 1: [win(60), win(156), win(108, 15, 122, 150)]}
    scene = []
    for r in walls:
        gable = r.index in (1, 3)
        top = [(0, Z), (r.length / 2, ridge), (r.length, Z)] if gable else [(0, Z), (r.length, Z)]
        P = trimplan.plan(r, 0.0, Z, st, opens.get(r.index, []), level=not gable, lift=(Z, Z))
        scene += [(m.solid, tones.get("trim") or color(m.material)) for m in P.members]
        for lo, hi, name, tone in zones:
            sd = styles.siding(styles.record(lib, name))
            t = min(hi, P.hi) if not gable else [(u, z) for u, z in _cap(top, hi)]
            reg = field.Region(P.u0, P.u1, max(lo, P.lo), t, P.holes)
            org = max(lo, 0) if sd["direction"] == "horizontal" else None
            scene.append((field.cover(r, reg, sd, org), tone or color(sd["material"])))
        for o in opens.get(r.index, []):
            hw, b, t = o.clear
            for q in ((o.u - hw, o.u - hw + 2, b, t), (o.u + hw - 2, o.u + hw, b, t), (o.u - hw, o.u + hw, t - 2, t), (o.u - hw, o.u + hw, b, b + 2)):
                scene.append((_plate(r, q, -0.9, 0.2), FRAME))
            scene.append((_plate(r, (o.u - hw, o.u + hw, b, t), -0.9, -0.5), GLASS if not o.door else (120, 78, 50)))
            if hw > 30:
                scene.append((_plate(r, (o.u - 1, o.u + 1, b, t), -0.9, 0.2), FRAME))
    core = field.Solid()                                       # the wall behind
    pts = [(L - 1, 1, 0), (L - 1, D - 1, 0), (L - 1, D - 1, Z), (L - 1, D / 2, ridge - 1), (L - 1, 1, Z)]
    core.pts = pts + [(1, y, z) for _, y, z in pts]
    core.faces = [(0, 1, 2, 3), (0, 3, 4, 0)[:3], (5, 0, 4, 9), (9, 4, 3, 8), (8, 3, 2, 7), (7, 2, 1, 6), (6, 1, 0, 5), (8, 7, 6, 5), (8, 5, 9)]
    scene.append((core, (60, 60, 60)))
    ov, th = 14.0, 7.0
    for s in (-1, 1):                                          # two roof slabs with an overhang
        e = lambda y, dz: (D / 2 + s * y, ridge - RISE * y + dz)
        y1 = D / 2 + ov
        a, b, c, d = e(0, 0.4), e(y1, 0.4), e(y1, 0.4 + th), e(0, 0.4 + th)
        S = field.Solid()
        S.pts = [(x,) + q for x in (-ov, L + ov) for q in (a, b, c, d)]
        S.faces = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
        scene.append((S, ROOF))
    scene.append((box(-2000, 2600, -2000, 2400, -10, -4), GROUND))
    scene.append((box(4, L - 4, 4, D - 4, -4, 0.0), (170, 170, 168)))
    w, h = 1240, 700
    img = render(scene, (L + 330, -500, 128), (L * 0.66, 0, 84), w, h, fov=42, ss=3, rays=6, sun=(-0.35, -0.8, 0.62), sky=(238, 242, 245))
    g = ImageDraw.Draw(img)
    g.text((22, h - 42), title, INK, font(20, True))
    img.save(path, optimize=True)
    print(path, img.size, sum(len(S.faces) for S, _ in scene), "faces")


def _plate(run, q, y0, y1):
    S = field.Solid()
    u0, u1, z0, z1 = q
    S.pts = [run.world(u, y) + (z,) for y in (y0, y1) for u, z in ((u0, z0), (u1, z0), (u1, z1), (u0, z1))]
    S.faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return S


def _cap(line, cap):
    from mindcanvas.finishes import build
    return build.cap_line(line, cap)


HOUSES = [
    ("Lap 6 in. below, shingles in the gable, Exterior - Flat 5/4 trim",
     [(0, 108, "Lap - Bevel 6 in", (120, 138, 142)), (108, 1e6, "Shingles 16 in", (120, 138, 142))], "Exterior - Flat 5/4", {}),
    ("Vertical Shiplap 1x6 in charred cedar, Exterior - Steel Surround",
     [(0, 1e6, "Vertical Shiplap 1x6", (62, 59, 58))], "Exterior - Steel Surround", {}),
    ("Board and Batten 1x10, Exterior - Kerf Line trim", [(0, 1e6, "Board and Batten 1x10", (226, 224, 216))], "Exterior - Kerf Line", {}),
]


def main():
    args = sys.argv[1:]
    out = args[0] if args and args[0] not in ("siding", "trim", "houses") else os.path.join(ROOT, "docs", "finishes")
    what = [a for a in args if a in ("siding", "trim", "houses")] or ["siding", "trim", "houses"]
    if not os.path.isdir(out):
        os.makedirs(out)
    pool = multiprocessing.Pool(min(4, multiprocessing.cpu_count()))
    if "siding" in what:
        sheet(pool.map(siding_card, styles.names(lib, "siding"), 1), 4, "Siding patterns", os.path.join(out, "siding-patterns.png"))
    if "trim" in what:
        ns = styles.names(lib, "trim")
        inside = [n for n in ns if styles.default_face(styles.record(lib, n)) == "interior"]
        sheet(pool.map(trim_card, inside, 1), 3, "Interior trim styles", os.path.join(out, "trim-interior.png"))
        sheet(pool.map(trim_card, [n for n in ns if n not in inside], 1), 3, "Exterior trim styles", os.path.join(out, "trim-exterior.png"))
    if "houses" in what:
        pool.map(house, [q + (os.path.join(out, "house-{}.png".format(i + 1)),) for i, q in enumerate(HOUSES)], 1)
    pool.close()


if __name__ == "__main__":
    main()
