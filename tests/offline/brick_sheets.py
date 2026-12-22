"""The old brick (every piece an object, tests/old_brick.py) and the light brick side by side, from the geometry the plugin builds, without Rhino, and the numbers
behind it. Needs numpy, trimesh, embreex and Pillow (only for this script):

    python tests/offline/brick_sheets.py [folder]         default: docs/light-brick
    python tests/offline/brick_sheets.py numbers          only the numbers
"""
import math
import os
import sys
import time

import brickdoc as bd

doc, lib = bd.install()
from mindcanvas import meta
from mindcanvas.components import brickmesh as bm, masonry

ROOT = os.path.join(bd.HERE, "..", "..")
G = bd.G
WINDOW, DOOR = "Window - Fixed", "Door - Hollow Metal"
HEIGHT = 8 / 3.0 * 41                                    # 41 courses, 9'-1 1/3"
RED, MORTAR, DARK = (160, 70, 50), (200, 195, 185), (60, 60, 60)


def wall():
    return bd.add_wall(doc, lib, bd.line((20, 0), (0, 0)))


def house():
    """36' x 24', one closed line, eight windows and a door."""
    w = bd.add_wall(doc, lib, bd.line((0, 0), (0, 24), (36, 24), (36, 0), (0, 0)), height=HEIGHT)
    for st in (6, 18, 30, 42, 54, 68, 76.5, 94):
        bd.add_opening(doc, lib, w, WINDOW, st * 12, width=36, height=40, sill=39.625, head="soldier" if st > 60 else "none")
    bd.add_opening(doc, lib, w, DOOR, 86 * 12, width=36, height=84)
    return w


def both(w):
    """(ctx, old Parts, light Parts, the light build's Units, Booleans of the old, Rhino calls of the light)"""
    bd.BOOLEANS[0] = 0
    _, old = bd.veneer_parts(doc, lib, w, old=True)
    cuts = bd.BOOLEANS[0]
    bd.CALLS[0] = 0
    ctx, light = bd.veneer_parts(doc, lib, w)
    calls = bd.CALLS[0]
    return ctx, old, light, [u for u in masonry.layout(ctx, ctx.bands[0])._pieces() if isinstance(u, bm.Unit)], cuts, calls


def numbers(label, w):
    t = time.time()
    ctx, old, light, units, cuts, calls = both(w)
    is_unit = lambda p: p.role.startswith(("brick", "mortar")) or p.role == "weep"
    a, b = [p for p in old if is_unit(p)], [p for p in light if is_unit(p)]
    ties = sum(1 for p in a if p.role == "brick_tie")
    n = lambda test: sum(p.geometry.Faces.Count for p in b if isinstance(p.geometry, bd.Mesh) and test(p.role))
    bricks = sum(1 for u in units if u.role.startswith("brick"))
    print("{}: {} other parts of the veneer (flashing, lintels, sealant) in both".format(label, len(old) - len(a)))
    print("   old    {:>6} objects: {} bricks, {} joints and weeps, {} ties; {} flat faces + {} curved faces; {} Booleans".format(
        len(a), bricks, len(a) - bricks - ties, ties, 6 * (len(a) - ties) + 14 * ties, 25 * ties, cuts))
    print("   light  {:>6} objects; {} mesh faces ({} of bricks, {} of joints and weeps); no Booleans; {} calls into Rhino "
          "to make them ({:.1f} s here)".format(len(b), n(lambda r: True), n(lambda r: r.startswith("brick")),
                                               n(lambda r: not r.startswith("brick")), calls, time.time() - t))
    print("          with every joint a whole box it would be {} faces".format(sum(sum(bm._quads(f) for f in u.faces) for u in units)))


# -- pictures -------------------------------------------------------------------------------------------------
def scene_of(w):
    """({old, light} -> [(faces in inches, rgb)]): bricks and head joints from the block instances on one
    side and from the merged meshes on the other; both sides use the light build's bed joints."""
    ctx, sep, light, units, _, _ = both(w)
    s = ctx.s
    inch = lambda fs: [[(x / s, y / s, z / s) for x, y, z in f] for f in fs]
    color = lambda role: RED if role.startswith("brick") else MORTAR if role.startswith("mortar") else DARK
    old = [(inch(bd.unit_faces(p)), color(p.role)) for p in sep if p.block is not None and p.role != "brick_tie"]
    old += [(inch(u.faces), MORTAR) for u in units if u.role == "mortar_bed"]
    new = []
    for p in light:
        if isinstance(p.geometry, bd.Mesh):
            v = p.geometry.Vertices
            new.append((inch([[v[i] for i in f] for f in p.geometry.Faces]), color(p.role)))
    return ctx, old, new


def box(x0, x1, y0, y1, z0, z1):
    return bm.prism([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)], (0, 0, z1 - z0))


def render(scene, eye, at, w, h, fov, ss=3, rays=8, sun=(-0.45, -0.75, 0.55), sky=(240, 243, 246)):
    """A soft daylight picture with thin dark edges, like Rhino's shaded view."""
    import numpy as np
    from PIL import Image
    from trimesh import Trimesh
    from trimesh.ray.ray_pyembree import RayMeshIntersector
    V, F, C = [], [], []
    for faces, rgb in scene:
        for f in faces:
            n = len(V)
            V += f
            for i in range(1, len(f) - 1):
                F.append((n, n + i, n + i + 1))
                C.append(rgb)
    m = Trimesh(np.array(V, float), np.array(F), process=False)
    C = (np.array(C, float) / 255) ** 2.2
    ray, N = RayMeshIntersector(m), np.array(m.face_normals)
    eye, at = np.array(eye, float), np.array(at, float)
    d = (at - eye) / np.linalg.norm(at - eye)
    r = np.cross(d, [0, 0, 1.0])
    r /= np.linalg.norm(r)
    u = np.cross(r, d)
    W, H, k = w * ss, h * ss, math.tan(math.radians(fov) / 2)
    X, Y = np.meshgrid((np.arange(W) + 0.5) / W * 2 - 1, 1 - (np.arange(H) + 0.5) / H * 2)
    D = d + X.ravel()[:, None] * r * k + Y.ravel()[:, None] * u * k * H / W
    D /= np.linalg.norm(D, axis=1)[:, None]
    f = ray.intersects_first(np.tile(eye, (len(D), 1)), D)
    hit = f >= 0
    nn, p0 = N[f[hit]], m.vertices[m.faces[f[hit]][:, 0]]
    t = np.full(len(D), 1e9)
    t[hit] = np.einsum("ij,ij->i", p0 - eye, nn) / np.einsum("ij,ij->i", D[hit], nn)
    nn = np.where(np.einsum("ij,ij->i", nn, D[hit])[:, None] > 0, -nn, nn)
    P = eye + D[hit] * t[hit][:, None] + nn * 0.004
    s = np.array(sun, float) / np.linalg.norm(sun)
    lit = np.clip(nn @ s, 0, 1) * (ray.intersects_first(P, np.tile(s, (len(P), 1))) < 0)
    rng, ao = np.random.RandomState(1), np.zeros(len(P))
    for _ in range(rays):
        q = rng.normal(size=(len(P), 3))
        q = q / np.linalg.norm(q, axis=1)[:, None] + nn * 1.001
        ao += ray.intersects_first(P, q / np.linalg.norm(q, axis=1)[:, None]) < 0
    img = np.tile((np.array(sky) / 255.0) ** 2.2, (len(D), 1))
    img[hit] = C[f[hit]] * (0.6 * ao[:, None] / rays + 0.85 * lit[:, None])
    nm = np.zeros((len(D), 3))
    nm[hit] = nn
    nm, dep = nm.reshape(H, W, 3), t.reshape(H, W)
    e = np.zeros((H, W))
    e[:, 1:] += np.abs(nm[:, 1:] - nm[:, :-1]).sum(2) > 0.35
    e[1:] += np.abs(nm[1:] - nm[:-1]).sum(2) > 0.35
    near = np.minimum(dep, 1e6)
    e[:, 1:] += np.abs(near[:, 1:] - near[:, :-1]) > 0.004 * near[:, 1:]
    img = img.reshape(H, W, 3) * (1 - 0.35 * np.clip(e, 0, 1))[:, :, None]
    img = img.reshape(h, ss, w, ss, 3).mean((1, 3))
    return Image.fromarray((np.clip(img, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8))


def font(px, bold=False):
    from PIL import ImageFont
    try:
        return ImageFont.truetype("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", px)
    except IOError:
        return ImageFont.load_default()


def fillers(ctx):
    """What stands around the brick in the house picture: backup, glass, frames, roof, ground (inches)."""
    s, out = ctx.s, []
    core = 0.25
    X, Y = 36 * 12.0, 24 * 12.0
    out.append((box(core, X - core, core, Y - core, 0, HEIGHT), (120, 116, 108)))
    for op in ctx.openings:
        q = lambda x0, x1, y0, y1, z0, z1: [[(p.X / s, p.Y / s, p.Z / s) for p in (op.pt(a * s, b * s, c * s) for a, b, c in f)]
                                          for f in box(x0, x1, y0, y1, z0, z1)]
        W, z0, z1 = 0.5 * op.W / s, op.z0 / s, op.z1 / s
        y = op.y_fe / s + 0.3
        out.append((q(-W, W, y - 2, y - 1.6, z0, z1), (112, 76, 52) if op.door else (128, 152, 166)))
        for a in ((-W, -W + 1.75, z0, z1), (W - 1.75, W, z0, z1), (-W, W, z0, z0 + 1.75), (-W, W, z1 - 1.75, z1)):
            out.append((q(a[0], a[1], y - 2, y, a[2], a[3]), (58, 60, 64)))
    ov, e = 16.0, HEIGHT + 2
    A = [(-ov, -ov, e), (X + ov, -ov, e), (X + ov, Y + ov, e), (-ov, Y + ov, e)]
    r0, r1 = (Y / 2, Y / 2, e + 78), (X - Y / 2, Y / 2, e + 78)
    out.append(([[A[0], A[1], r1, r0], [A[1], A[2], r1], [A[2], A[3], r0, r1], [A[3], A[0], r0], A[::-1]], (88, 88, 92)))
    out.append((box(-3000, 3400, -3000, 3300, -8, -4), (214, 213, 208)))
    return out


def picture(folder):
    from PIL import Image, ImageChops, ImageDraw
    if not os.path.isdir(folder):
        os.makedirs(folder)
    ctx, old, new = scene_of(house())
    extra = fillers(ctx)
    row = []
    views = [("house", "At house scale", (760, -420, 150), (222, 60, 62), 42, (820, 470)),
             ("close", "Close up, at a window sill", (0, 0, 0), (0, 0, 0), 32, (820, 520))]
    op = max((o for o in ctx.openings if not o.door), key=lambda o: -abs(o.plane.Origin.X / ctx.s - 330) - 1e3 * (o.plane.Origin.Y > 1))
    x, z = op.plane.Origin.X / ctx.s, op.z0 / ctx.s
    views[1] = views[1][:2] + ((x + 58, -62, z + 24), (x + 20, -8, z - 3)) + views[1][4:]
    for name, title, eye, at, fov, size in views:
        a, b = (render(q + extra, eye, at, size[0], size[1], fov) for q in (old, new))
        diff = ImageChops.difference(a, b).convert("L")
        n = sum(1 for v in diff.tobytes() if v > 2)
        print("{}: {} of {} pixels differ".format(name, n, size[0] * size[1]))
        a.save(os.path.join(folder, name + "-old.png"))
        b.save(os.path.join(folder, name + "-light.png"))
        row.append((title, a, b))
    gap, top, cap = 24, 104, 42
    W = 820 * 2 + gap * 3
    H = top + sum(a.size[1] + cap + gap for _, a, _ in row)
    img = Image.new("RGB", (W, H), (255, 255, 255))
    g = ImageDraw.Draw(img)
    for i, (big, small) in enumerate((("Before", "every brick, joint and tie is an object of its own"),
                                      ("Light", "one mesh for the bricks, two for the joints, no ties"))):
        x = gap + i * (820 + gap)
        g.text((x, 22), big, (20, 20, 20), font(34, True))
        g.text((x, 66), small, (90, 90, 90), font(20))
    y = top
    for title, a, b in row:
        img.paste(a, (gap, y))
        img.paste(b, (gap * 2 + 820, y))
        g.text((gap, y + a.size[1] + 8), title, (60, 60, 60), font(20))
        y += a.size[1] + cap + gap
    path = os.path.join(folder, "brick-side-by-side.png")
    img.save(path, optimize=True)
    print(path, img.size)


if __name__ == "__main__":
    numbers("Wall, 20' x 10'", wall())
    numbers("House, 36' x 24' x 9'-1\", 8 windows, 1 door", house())
    if sys.argv[1:] != ["numbers"]:
        picture(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "docs", "light-brick"))
