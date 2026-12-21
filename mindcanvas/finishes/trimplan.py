"""Trim style on one run of a wall face: every member as a solid, and what it leaves for the siding.
Pure Python, inches (coordinates: finishes/__init__.py; profiles: solids.py).

    base     along the floor, mitered around corners, stopping at casings and doors
    crown    along a level wall top (ceiling trim inside, frieze board outside)
    rail     at a height, stopping at casings
    corner   outside corners: the profile on both faces, mitered at the edge
    inside   inside corners: a square stick
    casing   around windows and doors: `join` miter (picture frame) or butt (head on the legs, with
             a stack of head parts), window bottoms `frame` (all four sides) or `stool` (stool + apron)
"""

from . import solids

MIN_LEN = 0.5


class Member(object):
    __slots__ = ("role", "solid", "length", "material", "profile", "opening")

    def __init__(self, role, solid, length, material, profile, opening=None):
        self.role, self.solid, self.length = role, solid, length
        self.material, self.profile, self.opening = material, profile, opening


class Open(object):
    """A window / door on a run: center u; `hw`, `zb`, `zt`: the edge a casing is set back from (the
    inner edge of the jamb); `clear`: (half width, bottom, top) of the hole without a casing;
    `stool`: (bottom, thickness) of the unit's own stool."""

    def __init__(self, u, hw, zb, zt, clear, door=False, stool=None, id=None):
        self.u, self.hw, self.zb, self.zt = u, hw, zb, zt
        self.clear, self.door, self.stool, self.id = clear, door, stool, id


class Plan(object):
    def __init__(self):
        self.members = []
        self.holes = []            # rectangles the siding leaves out
        self.warnings = []
        self.lo = self.hi = None   # what is left between base and crown
        self.u0 = self.u1 = None   # ... and between the corner trims


def extent(shape):
    return max(a for a, _ in shape)


def depth(shape):
    return max(y for _, y in shape)


def free(a, b, blocks, least=MIN_LEN):
    """a..b minus the blocks [(c, d)]."""
    out, x = [], a
    for c, d in sorted(blocks):
        if d <= x:
            continue
        if c >= b:
            break
        if c - x > least:
            out.append((x, c))
        x = max(x, d)
    if b - x > least:
        out.append((x, b))
    return out


def along(run, shape, u0, u1, z, up=1.0):
    """A profile along the run (a up from z, or down with up = -1). u0 / u1: numbers, or a
    function a -> u for mitered ends."""
    f0 = u0 if callable(u0) else (lambda a: u0)
    f1 = u1 if callable(u1) else (lambda a: u1)
    lo, hi = max(f0(a) for a, _ in shape), min(f1(a) for a, _ in shape)
    st = [f0] + [(lambda a, u=u: u) for u in run.us[1:-1] if lo + 0.01 < u < hi - 0.01] + [f1]
    return solids.loft(shape, [[run.world(f(a), y) + (z + up * a,) for a, y in shape] for f in st])


def upright(run, shape, u, side, z0, z1):
    """A profile standing up: its a runs from u to the left (side -1) or right (+1). z0 / z1:
    numbers, or a function a -> z for mitered ends."""
    g0 = z0 if callable(z0) else (lambda a: z0)
    g1 = z1 if callable(z1) else (lambda a: z1)
    return solids.loft(shape, [[run.world(u + side * a, y) + (g(a),) for a, y in shape] for g in (g0, g1)])


def plan(run, z0, z1, st, opens=(), stops=(), level=True, lift=None):
    """The members of trim style `st` (styles.trim: every part has its `shape`) on a run from z0 to
    z1. stops: [(u0, u1, z0, z1)] where lower walls end on the face. level: the wall top is level
    (else no crown). lift: (left, right) tops of the corner trims when they are not at the crown."""
    P = Plan()
    L = run.length
    st = st or {}
    base, crown, corner, inside, casing, rail = [st.get(k) for k in ("base", "crown", "corner", "inside", "casing", "rail")]
    P.u0, P.u1 = 0.0, L
    ends = ((run.left, 1.0, 0.0), (run.right, -1.0, L))
    for i, (kind, side, u) in enumerate(ends):
        w = 0.0
        if kind == "convex" and corner:
            w = extent(corner["shape"])
        elif kind == "concave" and inside:
            w = inside["size"]
        if w and w < 0.45 * L:
            if i == 0:
                P.u0 = w
            else:
                P.u1 = L - w
    boxes = []
    for o in opens:
        r = _casing(P, run, z0, casing, o) if casing else None
        if r is None:
            hw, b, t = o.clear
            r = [(o.u - hw, o.u + hw, z0 - 1.0 if o.door else b, t)]
        boxes += r
    P.holes = boxes + list(stops)
    P.lo, P.hi = z0, z1

    def blocks(a, b):
        return [(h[0], h[1]) for h in P.holes if h[2] < b - 1e-6 and h[3] > a + 1e-6]

    def strip(part, role, z, up):
        sh = part["shape"]
        e = extent(sh)
        for a, b in free(0.0, L, blocks(min(z, z + up * e), max(z, z + up * e))):
            P.members.append(Member(role, along(run, sh, a, b, z, up), b - a, part["material"], part["profile"]))

    if base:
        strip(base, "base", z0, 1.0)
        P.lo = z0 + extent(base["shape"])
    if crown and level:
        strip(crown, "crown", z1, -1.0)
        P.hi = z1 - extent(crown["shape"])
    if rail and z0 + rail["at"] + extent(rail["shape"]) < P.hi:
        strip(rail, "rail", z0 + rail["at"], 1.0)
    top = P.hi if lift is None else lift
    for i, (kind, side, u) in enumerate(ends):
        if (i == 0 and P.u0 <= 0.0) or (i == 1 and P.u1 >= L):
            continue
        t = top[i] if isinstance(top, (tuple, list)) else top
        t = min(t, P.hi) if level else t
        if t - P.lo < MIN_LEN:
            continue
        if kind == "convex":
            part, sh = corner, corner["shape"]
        else:
            s = inside["size"]
            part, sh = inside, [(0.0, 0.0), (s, 0.0), (s, s), (0.0, s)]
        P.members.append(Member("corner", upright(run, sh, u, side, P.lo, t), t - P.lo,
                                part["material"], part["profile"]))
    return P


def _casing(P, run, z0, c, o):
    """Members around one opening; returns the rectangles they cover."""
    sh = c["shape"]
    W = extent(sh)
    hi = o.hw + c["reveal"]
    zt = o.zt + c["reveal"]
    out, mat = [], c["material"]
    room = (o.u - hi - P.u0, P.u1 - o.u - hi)
    if min(room) < -0.5 * hi:
        P.warnings.append("An opening is too close to a corner for its casing.")
        return None
    ws, shapes = [], []
    for r in room:                          # a leg squeezed between an opening and a corner
        k = min(1.0, max(r, 0.0) / W)
        ws.append(W * k)
        shapes.append(sh if k > 0.999 else [(a * k if a > 0 else a, y) for a, y in sh])
        if k <= 0.999:
            P.warnings.append("A casing leg was narrowed to fit beside a corner.")

    def add(role, solid, length, part=c):
        P.members.append(Member(role, solid, length, part["material"], part["profile"], o.id))

    miter = c["join"] == "miter"
    stool = c["window"] == "stool" and not o.door
    framed = c["window"] == "frame" and not o.door
    if o.door:
        b0 = b1 = z0
    elif stool:
        s = c["stool"]
        thick = s["thickness"]
        zs = o.zb - thick
        if o.stool:                         # around the unit's own stool
            zs, thick = o.stool[0] - 0.0625, o.stool[1] + 0.125
        b0 = b1 = zs + thick
    elif framed:
        zb = o.zb - c["reveal"]
        b0 = b1 = (lambda a: zb - a) if miter else zb
    else:
        b0 = b1 = o.zb
    k = [w / W for w in ws]                 # miters of a narrowed leg stay corner to corner
    if miter:
        t0, t1 = [(lambda a, q=q: zt + (a / q if (a > 0 and q > 0) else a)) for q in k]
        if framed:
            b0, b1 = [(lambda a, q=q: zb - (a / q if (a > 0 and q > 0) else a)) for q in k]
    else:
        t0 = t1 = zt
    for side, w, s_, b, t in ((-1.0, ws[0], shapes[0], b0, t0), (1.0, ws[1], shapes[1], b1, t1)):
        if w > 0.25:
            f = lambda v: v(0.0) if callable(v) else v
            add("casing", upright(run, s_, o.u + side * hi, side, b, t), f(t) - f(b))
    L0, L1 = o.u - hi - ws[0], o.u + hi + ws[1]
    bottom = z0 - 1.0 if o.door else (b0(W) if callable(b0) else b0)

    def sill():
        a, b = max(L0 - s["horn"], P.u0), min(L1 + s["horn"], P.u1)
        nose = [(0.0, 0.0), (thick, 0.0), (thick, s["nose"]), (0.0, s["nose"])]
        P.members.append(Member("stool", along(run, nose, a, b, zs), b - a, mat, "stool", o.id))
        out.append((a, b, zs, zs + thick))
        ap = c.get("apron")
        if ap:
            add("casing", along(run, ap["shape"], L0, L1, zs, -1.0), L1 - L0, ap)
            out.append((L0, L1, zs - extent(ap["shape"]), zs))

    if miter:
        e0 = lambda a: o.u - hi - (a * k[0] if a > 0 else a)
        e1 = lambda a: o.u + hi + (a * k[1] if a > 0 else a)
        add("casing", along(run, sh, e0, e1, zt), 2 * hi)
        if framed:
            add("casing", along(run, sh, e0, e1, zb, -1.0), 2 * hi)
        out.append((L0, L1, bottom, zt + W))
        if stool:
            sill()
        return out
    z = zt
    out.append((L0, L1, bottom, zt))
    for h in c["head"] or [dict(c, overhang=0.0)]:
        a, b = max(L0 - h["overhang"], P.u0 if run.left != "end" else -1e9), min(L1 + h["overhang"], P.u1 if run.right != "end" else 1e9)
        a, b = max(a, 0.0), min(b, run.length)
        add("casing", along(run, h["shape"], a, b, z), b - a, h)
        e = extent(h["shape"])
        out.append((a, b, z, z + e))
        z += e
    if framed:
        add("casing", along(run, sh, L0, L1, zb, -1.0), L1 - L0)
        out.append((L0, L1, zb - W, zb))
    if stool:
        sill()
    return out
