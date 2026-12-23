# Developing Rhino Mind Canvas

Read `PLAN.md` first. This file is the contract for anyone adding components.

## Runtime
Rhino 8.35, CPython **3.9** (no `match`, no `X | Y` type unions). RhinoCommon via pythonnet:
- `from Rhino.Geometry import *` does NOT work — use `G = Rhino.Geometry; G.Point3d(...)`.
- Enum members named `None` need `getattr(Enum, "None")`.
- Methods with `ref`/`out` params return tuples, e.g. `go.AddOptionDouble(...)` → `(index, opt)`.

## Running code in Rhino (tests / experiments)
Use the Rhino MCP tools (ToolSearch "rhino"). **Spawn your own slot** (`spawn_slot`, version "8")
and pass it on every call; close it when done. Then:

```python
import sys, runpy
ROOT = r"C:\Users\jakob\Desktop\BAC\Rhino Mind Canvas"
if ROOT not in sys.path: sys.path.insert(0, ROOT)
from mindcanvas import dev; dev.reload_all()          # pick up code edits
runpy.run_path(ROOT + r"\tests\test_phase0.py")["run"](__rhino_doc__)
```
Use `__rhino_doc__` as the document (never `scriptcontext.doc`). Call
`engine.setup_document(doc)` first — the default 0.01 ft tolerance drops thin layers.
Screenshots: `get_viewport_image` output is too large for the tool channel; instead use
`runpy.run_path(ROOT + r"\tests\capture.py")["capture"](doc, "name", view="Perspective", mode="Shaded")`
which writes `docs/captures/name.png` — then view it with the Read tool. `box=` (a BoundingBox) zooms to a region.
To test commands: `tools/install.py` registers aliases, then `run_command("MCUpdate _Enter")`.

## Geometry conventions
- Model units vary (the user's files are in **feet**). Library values are **inches**.
  Convert with `ctx.u(value)` (accepts `5.5`, `"3-5/8"`, `"1'-6\""`).
- Wall driver: horizontal curve. Signed offsets: **positive = exterior = LEFT of the curve
  direction**. `ctx.curve` is already oriented (closed = clockwise, flip applied).
- `LayerBand`: `d_ext > d_int` are the band's faces as signed offsets from the driver.
  `band.d_mid`, `band.thickness`. Wall spans `ctx.base_z` .. `ctx.base_z + ctx.height`;
  `ctx.z_range(band)` honors `extend_bottom` / `extend_top` options.
- `geo.offset(curve, d, tol)`, `geo.band_region`, `geo.band_solids`, `geo.frame_at(curve, t, z)`
  (X = tangent, Y = exterior, Z = up), `geo.kink_parameters(curve)` (corner params),
  `geo.box(plane, x0, x1, y0, y1, z0, z1)`, `geo.extrude_profile(profile_curve, plane, h)`.
- Profiles: `profiles.build(defn, ctx.s)` → list of closed XY curves in model units
  (X = width along wall, Y = depth through wall). Types: rect, c_stud, track, angle, tube, custom.

## Writing a component
One file in `mindcanvas/components/`, auto-registered:
```python
from .base import Component, Part, register

@register
class Framing(Component):
    name = "framing"
    def build(self, ctx, band):
        opts = ctx.options(band)        # layer options merged with per-wall overrides
        ...
        return [Part(brep, "Wood Framing", role="stud", extra={"length": 92.625})]
```
- `Part(geometry, material, role, extra={...})` — `extra` becomes user text `mc.x.<key>`;
  use `length` (inches) and `area` (in²) so `MCSchedule` can total them.
- Repeated identical members → block instances: `idx = ctx.block("MC Stud 2x6 92.625", [brep_at_origin], material)`
  then `Part(material=..., role="stud", block=idx, xform=Rhino.Geometry.Transform.PlaneToPlane(Plane.WorldXY, frame))`.
  The block name MUST encode every dimension that affects the geometry.
- Respect `ctx.lod`: `"schematic"` → fall back to a plain solid band
  (`ctx.solids(band.d_ext, band.d_int)`); `"design"` → members; `"detail"` → everything.
- Cross-layer access: `ctx.bands`, `ctx.band(name)`, `ctx.neighbor(band, ±1)`.
  Assembly-level `extras` (list of specs with `component`, `name`, `material`, `options`) are built
  with a zero-thickness pseudo band — use them for things spanning several layers (flashing).
- `ctx.warn(msg)` for non-fatal problems. Raise only when nothing sensible can be built.

## Per-wall layer stacks
A wall may carry its own stack in `params["layers"]` (set by `MCLayers` / `engine.set_layers`);
it replaces `assembly["layers"]`. Always get a wall's layers via
`kinds.wall.effective_layers(lib, driver)` / `layer_specs(lib, assembly, params)`, never
`assembly["layers"]` directly. Layer specs may be presets (`{"preset": name, ...}`) —
expand with `lib.resolve_layer(spec)`. Consequences for components:
- Don't assume a layer's position (e.g. brick may be the interior-most layer) or a fixed
  name (duplicates get " (2)"); find neighbors through `ctx.bands`.
- Assembly `extras` come from the assembly and may not match an edited stack — be defensive.

## Wall types by height
`mindcanvas/zones/`; use and limits: `docs/WALL-ZONES.md`. The driver stays one wall with its own assembly, which is the **top** part.
`params["zones"]` (or `"zones"` of an assembly) lists the parts below it from the bottom up:
`{"style", "line": [[station, height], ...], "align", "shift", "joint", "gap"}`, inches, stations along the line as drawn. An empty list
switches off the zones of the assembly.

- `model.py` is plain numbers: parsing, the strips a wall falls into, and every edit. `edit.py` is the one place that changes a wall
  (`commit_all` for several as one step). `sketch.py` is the small drawing of a wall as numbers; `eto/zonerows.py` paints it and has the panel's
  controls, `cmd/zones.py` gives bases by clicks. From above a click is matched to the wall's footprint, since a wall's own line is hidden.
- `build.py` makes a copy of the `BuildContext` for every part, with its own bands and a `region` (strips in model units). A component that
  reads `ctx.region` builds to it (masonry, framing, veneer); what doesn't is cut to it afterwards (`build.cutters`). `ctx.region is None`
  means a plain wall, and then nothing of this runs.
- Parts with the same studs (`_core`) share the core and everything inside it: those layers are built once, in the context of the lowest.
- `Corner` decides who runs through at a bend of the wall's line, by height. Between walls, `Joins.slices` cuts the corner into heights at
  which nothing changes, and each slice is an ordinary corner.
- Openings: every part gets a copy clipped to it (`zone_z`, `open_top`, `open_bottom`). Ask those before you add a head, a sill or a lining.
- Every part of the model carries `zone` (its style) in its extras, so schedules can tell them apart.
- `tests/offline/fakeeto.py` stands in for Eto: a part of the panel runs, takes clicks and can be drawn (`test_wall_parts_panel.py <folder>`).
- Tests: `tests/offline/soliddoc.py` gives solids that answer "is this point inside?". `test_zones_build.py` asks that all over
  a wall. `zone_sheets.py` draws pictures from the same solids: look at them after a change, they have found faults the points missed.

## Light brick
`components/masonry.py` lays out the courses and makes a `components/brickmesh.Unit` (plain Python faces) of every brick, joint
and weep; `brickmesh.parts` merges them into one mesh per material, plus one per opening for its rowlocks and soldiers. A new
kind of brick or joint made through `Veneer._part_local` or `_place_section` gets this for free. Bed joints come from the legs
(`_bed_joint_units`), without Booleans. Metal ties are not modeled.
- Bricks are closed solids, although nobody sees their backs: Rhino only fills the cut of a closed solid.
- A head joint in a plain stretch of wall (`Veneer._buried`) keeps only its front face. These are a mesh of their own, role
  `mortar_head`, with `mc.x.depth` (inches). `drawing/scene.py` knows their depth, `cut.whole_joints` makes the ones a section
  goes through whole. All other joints are closed solids in the `mortar` mesh.
- What a mesh holds is in `mc.x.units` = {role: [count, in³, in²]}, which `schedule.takeoff` spreads out again.
- `brickmesh.mesh` has three ways to make a mesh and checks the face count of each. When none works it raises `LightError`,
  before the wall's old parts are touched.
- `drawing/cut.regions` splits the cut of one mesh into a region per solid (`islands`), and `tone` reads the mesh's faces.
- Older models: their walls hold a block per brick, joint and tie until they are rebuilt. `brickswap.swap` (`MCLightBrick`)
  exchanges only the bricks, new ones first. The options `build` and `ties` (`masonry.OLD_OPTIONS`) and the extra `brick_ties`
  are still read and do nothing.
- Tests: `tests/old_brick.py` builds the old brick, to convert and to measure against. `tests/offline/test_light_brick.py` compares
  the two brick by brick and checks that no missing face could be seen, `tests/test_light_brick.py` runs in Rhino.
  `tests/brickparts.py` counts the single bricks in the meshes, `tests/offline/brick_sheets.py` draws both and prints the counts.

## Openings (windows, doors)
`mindcanvas/openings/` (`core.py` drivers + placement + cutters, `geom.py` section sweeps and
mitered frames, `units.py` unit geometry). An opening is a driver of the HOSTED kind
`opening` (`kinds/opening.py`): `mc.host` = host driver id, params in inches (width, height,
sill, station = distance along the host curve as drawn, swing, hinge, head, overrides).
Its parts belong to the **host** (`mc.driver` = host id) and carry `mc.x.opening`.
`engine.build(opening)` re-reads the opening's line (`sync_from_geometry`) and builds the host;
after every host build `engine` moves each opening line to where the host put it.

- **Groups** (`grouping.py`): an opening's parts and its line are a Rhino group of their own (`MC opening <id>`), everything else of the
  wall is the wall's group. So a click takes one thing, and Move, Delete and the gumball carry the opening's line. `engine._bake` picks the
  group from the part's `opening` extra. `meta.parts_of(host)` still returns both, `grouping.own_parts(host)` leaves the openings out.
- **Selecting** an assembly from code: `selection.select(doc, ids)`, never `doc.Objects.Select(driver)`: it takes what a click takes.
- **Dragging** (`viewport/press.py`, `sliding.py`): `overlay` owns a click on an opening; `press.drag` returns a body with
  `move(ray, fine, reach)` -> `shapes.Drag`, `sliding.Track` (plain Python) says where it stops. A blocked drag has no changes.
- An opening that can't be placed is in `BuildResult.skipped`, and in `lost` when it showed before: edits raise, live mode puts it back.
- **Hosts** resolve openings while making their context: `ctx.openings = openings.resolve(ctx,
  driver_obj, place)` where `place(ctx, station, half_width) -> (plane, s)` is host specific
  (`kinds/wall.place_opening` keeps openings inside their run: right up to a free end, and at a
  corner only as far back as the layers' miter (`corner_clearance`) + 4" of jamb framing). A future host
  (curtain wall, floor, roof) only needs its own `place` and to build `openings.units` — or
  its own unit builder — for each record.
- **`Opening` record** (model units): `plane` (origin on the oriented driver at z = 0, X along
  the host, Y exterior), `op.local(pt)` / `op.pt(x, y, z)` (y = signed offset like band d),
  unit `W, H, z0, z1`, rough opening `rx, rz0, rz1`, frame faces `y_fe, y_fi`, wall faces
  `y_ext, y_int`, `masonry_ext` (the exterior brick band, if any), `t` = merged type dict
  (`core.DEFAULTS[category]` ← library type ← params["overrides"]).
- **Components** cut themselves: `openings.cut(ctx, breps, band)` (rough opening in the backup,
  unit + sealant joint in cladding in front of the frame), or `op.cutter(...)` +
  `openings.subtract(...)` for custom holes. Members along the wall: `opgeom.sweep(ctx, op,
  poly_yz, x0, x1)` (straight prism, or lofted along the trimmed host curve).
  Framing (`Layout._openings`, `_wood_openings`, `_metal_openings`) and masonry (`MOpening`,
  `Veneer.spans / _apply_openings / _mo_parts`) read the records directly.
- Opening types are data (`library/openings/*.json`); add keys to `core.DEFAULTS` with a
  default so existing types keep working.
- Live mode (`live.Follow`): one user command is followed in one undo record; an edit that can't be built is put back from the
  Replace event's old object. Moving / deleting an opening rebuilds its host; deleting a host deletes its
  openings. Wrap engine-side edits of driver objects in `live.quiet()`.

## Lines nobody sees (walls, curtain walls, windows, doors, straight-sided floors, roofs and stairs)
How it was meant: `docs/DIRECT-WALLS.md`. The driver is still a curve with its user text, so everything that reads drivers is unchanged.
- `grouping.unseen(driver)` says whose line nobody needs: walls, curtain walls, windows, doors, and a floor, roof or stair whose handles can
  change its line (straight sides, at most `outline.MAX_EDGES`). `engine.build` asks again every time. Those have their line in the group of their parts (`meta.write_built` after every build), so Rhino's own tools carry it.
  `pathlines.py` stops drawing it: a `DisplayConduit` with `ObjectCulling` and an id filter. An empty filter would mean every object, so
  then the conduit is off. A command that asks for curves calls `pathlines.skip(go)`.
- **Following Rhino's tools** (`live.py`, `moved.py`): events only queue. `BeforeTransformObjects` gives a `moved.Step` (transform, copied or
  not, which assemblies); `Follow.run` carries lines that stayed behind, settles mirrored and scaled walls, builds what moved
  (several walls in one `build_many`) and turns copies into assemblies (`moved.Copies`).
- **Copies**: every driver keeps its own id in `mc.self`. An added driver with another id in it is a copy. It is cleaned (locks, joints, mass
  links), its windows are made from `mc.openings` (written at each build, so a paste into another model has them too), the copied parts
  are deleted, and it is built.
- **Lines on their own** (SelCrv, then Delete, Move or Copy): not meant for the walls, so `Follow.strays` puts them back.
- **One undo**: `live.within` follows the user's command inside its own undo record. Rhino 8 tells just before a record closes
  (`UndoRedoEventArgs.IsBeforeEndRecording`), also for its own mouse drag, which is no command. `live.INSIDE = False` turns it off. When Rhino
  doesn't tell, Idle follows in a record of its own and `onestep.py` tries to tie the two with a custom undo event. On the laptop
  (0.2.0-test.19) that never tied anything: every Move, Mirror, Drag and Delete took two undos.
- **Dragging walls**: `pushing.py` (plain Python, inches) says where a wall, an end or a corner goes and answers a `runs.Move`;
  `wallnet.apply` writes it, like a typed dimension. `Move.carried` = moved whole, `Move.pivot` = the point that moved, so windows keep
  their distance to the other end.
- **What the mouse is on** (`overlay.driver_at`): `PickObjects` leaves out what is selected already, so `press.chosen` looks for the selected walls,
  windows and doors by their shape. The nearest one wins, measured along the view. A wall gives way to the window whose rough opening the
  mouse is in (`press.unit`), in every view.
- **Two openings** need `core.APART` of wall between them. A dragged one stops at exactly that, so `core.resolve` allows `core.SLACK` for rounding.
- `viewport/press.py` turns the mouse into inches. `shapes.Dot` = a point that can be dragged.
- **Groups are never deleted while working** (Undo must find them): `grouping.tidy` removes the empty ones when a model opens.
- Older models: `grouping.upgrade` on the first Idle after opening puts lines into their groups and stamps `mc.self`; no rebuild. It also
  corrects `mc.openings`, which an older version doesn't keep up. `moved.adopt` first makes walls of what was copied in an older version (a
  line with another wall's id, parts that name that wall).
- A curtain wall keeps places along its line in its settings (`verticals`, a transom's `at`, `infill.cells`). Whatever changes the line
  runs them through `curtainwall/edit.carried`: the arrow (`_reach`) and the dots (`wallnet._move_grid`) alike.
- Tests: `tests/offline/livedoc.py` is a Rhino that raises the events of Move, Copy, Delete, Undo; `test_direct_walls.py`,
  `test_direct_drag.py`, `test_pushing.py` use it. In Rhino: `tests/test_direct.py`.

## Walls on curves
The tools, the limits and where the code is: `docs/CURVED-WALLS.md`.

## Curtain walls
Kind `curtain_wall` (`kinds/curtainwall.py`), code in `mindcanvas/curtainwall/`. It has no layer
stack and no components; the kind builds everything itself.

- **Settings** (`settings.py`): `merged(assembly, params)` = `DEFAULTS` ← assembly ← driver
  params ← `params["overrides"]` (dicts merge, lists replace). Add a new key to `DEFAULTS` with a
  default so existing assemblies keep working. `Dims(lib, settings)` resolves every section
  dimension in **inches** (IGU thickness `T`, gasket `g`, bite, spline, cap, SSG joint, split, ...)
  and the mullion / transom profiles (`mp`, `tp`: `w`, `D`, `t`, `material`, `solid`).
  `V_STYLE` / `H_STYLE` map a system style to the joint style of verticals and horizontals
  (captured / ssg / butt / split / unit).
- **Context**: `make_context` returns a `BuildContext` with `ctx.cw` (settings), `ctx.dims`,
  `ctx.yG` (y of the exterior glass face; y = signed offset, + = exterior, as for walls),
  `ctx.grid`, one pseudo band "Curtain Wall" (`d_ext` = front of caps, `d_int` = back of
  mullions; used by section cuts and openings) and `ctx.openings`.
- **Grid** (`grid.py`, model units): `vertices` (kind `start` / `end` / `inline` / `corner`,
  `X` = mullion axis on the bisector, `turn` in degrees, + = concave, `u` = length along the grid
  curve; grid mode `custom` puts them at `verticals` = stations in inches along the driver AS
  DRAWN, plus run ends and kinks), `bays` (straight chords:
  `frame(u, z)`, `local(p)`, `world(u, y, z)`), `horizontals` (sill / transom / stack / head:
  the ones every bay shares), `bay_hs[bay]` (each bay's own list: a transom
  `{"z", "at": [stations]}` only goes into the bays holding those stations), `bay_rows(bay)`,
  `infill(bay, row)` (rows count per bay), `cell_at(point)`; stations: `point_at_station`,
  `station_of`, `u_of`, `point_at_u`, `bay_at_station`.
- **Visual grid editor** (`MCCurtainGrid`): `curtainwall/gridedit.py` is plain Python (no Rhino;
  `tests/offline/test_cw_gridedit.py`): `GridModel` (the elevation in inches: `verts` with
  `locked` ends / corners / kinks, `hlines` = `HLine(z, bays, kind)`, `cells` for every
  (bay, row), `doors` = `Door(type, head, swing, hinge, leaves, shim, id)`; edits raise
  `EditRefused`; topology edits re-map cells by their centres; `export(station_of_u)` = driver
  params) and `GridController` (layout, `hit`, tools, mouse / keys, snapping + magnet, undo,
  `info` / `set_value` for typed values). Curved walls: `model.curve_pt(u) -> (x, y)` (inches, set by
  `gridio.read` for every wall) gives `chord(bay)` (the flat panel's width; door clear widths use
  it), `deviation(bay)` (largest curve-to-chord distance, sampled, cached), `turn(k)`,
  `over_limit()` (beyond `max_dev`, default 3") and `fit_curves()`; without it the model is
  straight (offline tests). `curtainwall/gridio.py`: `Session` reads a BUILT grid
  (`read(ctx)`) and `apply` writes the params + door opening drivers (created / updated /
  deleted in `live.quiet()`), then one `engine.update_params` rebuild. `eto/cwgridview.py`
  paints a controller (`render_png` for tests) and forwards events; `eto/cwgrid.py` is the
  window (auto apply on a 0.35 s UITimer after a finished edit; the 3D preview is a
  `DisplayPipeline.DrawForeground` handler removed when the window closes).
- **Sections** (`sections.py`): 2D member sections in (a, q) inches — a across the member, q depth
  behind the glass face. `vertical(dims, kind, lod)` / `horizontal(dims, kind, lod)` return a
  `Section` with `members` (role, material, loops, `cover`, `detail`), the glass edges
  `edge_neg` / `edge_pos`, `struct_half` / `cover_half` (where crossing members stop) and
  `setting` (setting block seat). A new joint style = a new section function + an entry in
  `V_STYLE` / `H_STYLE`.
- **Build** (`build.py`): every bay end gets a `BayEnd` (glass edge u, `struct` / `cover` /
  `miter` cut lines); horizontals run between those lines (`mitered`: made at
  their true shape from planar faces), verticals
  are extruded plan sections, corners are built in world plan (L tube from two legs + covers
  clipped on the bisector). **Every part is a block instance** whose name is
  `MC CW <role> <dims> #<hash>`; the hash covers every number that shapes it, so identical
  members share a definition. Tubes, panels and panes are objects of their own (`OWN`, `PANES`); the small pieces of a bay
  or a grid line share one (`mindcanvas/pieces.py`). Parts carry `mc.x.length` (mullions, transoms, caps, plates) and
  `mc.x.area` + `mc.x.panel` + `mc.x.cell` on the first lite of each panel.
- **Openings** in a curtain wall: `kinds.curtainwall.place_opening` snaps an opening to the bay
  nearest its station; `Builder._openings` sizes it to the bay's clear width, adds a head transom
  and drops the infill (and, for doors, the sill) and the bay's horizontals below it; the unit
  comes from `openings.units` (`leaf.leaves = 2`: a pair). The grid editor writes a door's
  `width` a little under the bay's clear width so neighbouring door bays do not count as
  overlapping in `openings.resolve`.
- **Schedule**: `kinds.curtainwall.summary(ctx)` (panels per infill type with nominal areas,
  bays, rows) feeds `schedule.curtain_walls`.
- Drawing: `drawing.sectioncut.wall_frame` works for any kind with bands (a curtain wall uses the
  bay chord under the point); `sectioncut.make_plan` makes a horizontal cut for plan details.
- **Drawing and dragging**: `context(doc, lib, curve, name, params)` plans a wall on any curve and `curtainwall/lines.py` is
  that wall as polylines (1 to 2 ms), so what shows is what gets built. `viewport/curtain.py` has the handles and the band
  while drawing; `curtainwall/edit.py` moves a grid line, a transom or an end and keeps doors in their bays. Tests:
  `python tests/offline/test_curtain_edit.py`.

## Floors and roofs
Kinds `floor` (`kinds/floor.py`, code in `mindcanvas/floors/`) and `roof` (`kinds/roof.py`, code
in `mindcanvas/roofs/`). Both are driven by a **closed horizontal boundary**: for floors the outside
face of the rim, for roofs the plate line (outside face of the wall framing). Shared geometry is in
`mindcanvas/hgeo.py`.

- **Local frames** (`hgeo.Frame(xdir)`): x = a horizontal direction, y = Z × x, z = world z
  (frames sit at z = 0). Members are **section polygons in (x, z) extruded along y**
  (`hgeo.prism_xz`), built once at y = 0 and placed as block instances
  (`frame.placed(y, x) * Translation(0, 0, z)`); block names hash the section and the extrusion
  length (`hgeo.tag`). Never cache a block by length only when its geometry sits at an absolute y.
- **Irregular footprints**: `hgeo.slab_between(poly, below=[lines], above=[lines])` builds the
  solid over a plan polygon between lines z = a + b·x from planar faces (strips where the
  envelope changes line, unioned). Avoid `Brep.Trim(plane)` (it sometimes keeps the wrong side —
  `hgeo.keep_below` checks the centroid and falls back to `Brep.Split`) and Booleans against a
  footprint prism (coplanar end faces fail). `hgeo.band_over(poly, low, high)` is the same for a profile along x, like a
  ribbed deck: one closed solid over any outline without holes (`tests/offline/test_deck.py` runs it with Booleans that fail).
- **Floor bands**: `LayerBand.d_ext` / `d_int` are absolute top / bottom z. `reference`
  (framing_bottom | framing_top | top | bottom) + `base_offset` place the stack; the joist layer is
  the first `joists` (or `core`) layer. `ctx.jdir` = joist direction (`span`: short | long |
  degrees), `ctx.poly_world`, `ctx.local_poly(frame)`. Builders per component in
  `floors/build.py` (`BUILDERS`: solid / membrane / void / joists / deck); add a component there.
- **Joist systems**: `floors/joists.system(lib, "wood")` → `wood_joists` (`library/framing/joists.json`,
  `"use": "joists"`); `select_member` picks by layer thickness or keeps the nominal depth across a
  system swap; `layer_thickness` fits the layer (metal + 2 × track t). `JoistLayout`: rim inset,
  joists every `spacing` from the boundary's low y, segments = chords of the rim's inside polygon
  for both joist sides (L-shapes work), blocking `rows()`, `neighbors()`.
- **Roof settings** (`roofs/shape.py`): `DEFAULTS` ← assembly ← params (`trim` merges). `faces()`
  returns one `Face` per roof plane: frame (x = uphill, y = ridge direction), `poly` (overhang
  footprint, CCW, clipped at the ridge for gables), `plate` (boundary), `v_ridge`, slope `p`,
  `zb` (rafter bottom line: wood through the inner edge of the eave wall at plate height = full
  birdsmouth seat; metal through the outer edge), `zt`, and `lines[band.index] = (bottom, top)`
  for every roof-plane layer (normal offsets; `taper` layers tilt their top). Roof bands carry
  normal offsets from the rafter bottom; ceiling bands (`ctx.ceiling_bands`) absolute z.
- **Roof builder** (`roofs/build.py`, `Builder.run`): roof-plane layers per face (shingle courses,
  eave membrane split, edge nailers on low-slope roofs), rafters per footprint chord with
  birdsmouths at each bearing (low: seat at the inner edge; high: at the outer edge), barge
  rafters, ridge, eave trim (fascia, sub-fascia, soffit + vent + nailer, drip edge, K gutter on
  low eaves), rake trim (rake board, drip, lookouts), oblique-edge fascia bands, ridge cap,
  ceiling stack (ceiling joists beside the rafters, heel-cut under the rafter tops; insulation and
  blankets kept under the roof minus `baffle_gap`). `self.layer` sets the parts' `mc.layer`.
- **Schedule / drawing**: `kinds.floor.summary`, `kinds.roof.summary` feed `schedule.floors_roofs`;
  `schedule.framing_members` is the joist / rafter cut list (roles in `FRAMING_ROLES`). A kind may
  define `section_frame(ctx, point) -> (plane, extents)`; `drawing.sectioncut.wall_frame` uses it
  (floors: along the joists; roofs: along the slope of the face under the point).
- **Joins** (Phase 7, below): floors get per-edge `ctx.join_insets`, roofs their `wall_depth` /
  `wall_ext` / `wall_int` from the walls along their boundary; `base_offset` is still set by hand.
- **Pieces** (`mindcanvas/pieces.py`): `Kit.add(name, make, ...)` looks a block up by its name before it builds it, puts small
  pieces of a group in one object (`mc.x.count`, `mc.x.members` for the cut list) and names a piece that can't be built.
- **Drawing and dragging**: `outline.py` moves an edge of the outline and finds what it lines up with; `roofs/lines.py` is a
  roof as lines, before it exists too (`of_style`); handles in `viewport/outlines.py`. Tests: `test_outline.py`,
  `test_pieces.py`.
- **Changes** to floors, roofs, stairs and curtain walls go through `commit.py`: worked out before the model is touched, and
  put back when building fails. A kind joins in with its own `update_params`.
- **Records**: `python tests/offline/test_assemblies.py` holds 100 floors, roofs, curtain walls and stairs to what they are
  made of (`tests/offline/golden`); `tests/test_older_tools.py` does the same in Rhino.

## Joins (Phase 7)
`mindcanvas/joins/`: `plan.py` (pure 2D rules, no Rhino: testable anywhere), `find.py` (detection
from the drivers), `geom.py` (geometry). Joins are computed from **drivers only** (curves, stacks,
params), never from generated parts, so build order never matters.

- **Wall ends** (`plan.Side`: driver end point P, unit tangent t, n = Z x t, `out` +1 at the end /
  -1 at the start, face offsets ext >= cext >= cint >= int). An `EndCut` is a list of zones
  (d_hi, d_lo, line) exterior -> interior; the face of a layer at offset d stops where
  `P + n d + s t` crosses its zone's line (`cut.ext(d)` = how far past the driver end; `cut.cap`
  = the stepped end polyline between two faces). Rules: `plan.l_cut` (wrap / miter / butt; zones
  "outer", "core", "inner" relative to the corner), `plan.t_cut` (core / butt), `plan.t_notch`
  (host notch polygon), `plan.l_backer` / `plan.t_backers` (extra studs in a host's framing).
- **Detection** (`find.py`): L = both end lines cross near both ends (other wall's thickness + 1"),
  15..165 degrees, mutual; T = the end lies within the host (faces +- 1"), away from its ends.
  Primary at an L: `join_priority`, then the thicker core, then the larger id (both walls agree).
  Params: `joins` = {"start" / "end": auto | wrap | miter | butt | none}, `join_priority`.
  Floors / roofs: a wall is aligned with a boundary edge when the edge lies within the wall's
  thickness + 1" and is parallel (`find.aligned_edges`, `Edge.sigma` = +1 when the wall's exterior
  faces away from the polygon). Heights: wall top = floor framing bottom / roof plate (+- 1/2").
- **ctx.joins** (walls, `find.Joins`): `ends` (EndCuts), `notches` (plan polygon, d range, z
  range: subtracted from layers wholly inside that d range), `backers`, `z_top` (band index ->
  model units added to the band top unless the layer sets `extend_top`), `roofs` (roof contexts
  to fill up to), `partners`, `notes` (MCJoin Report). `ctx.join_partners` (any kind) = ids
  rebuilt with this assembly.
- **Components**: `ctx.solids(d_a, d_b, z0, z1)` already stops at join cuts and notches (via
  `joins.geom.band_solids`). Components that build their own geometry along `ctx.curve` must use
  `joins.geom.centerline(ctx, d)` / `outline(ctx, d_a, d_b)` / `band_solids(...)` instead
  (framing does: centerline, tracks, cavity; masonry: `JoinEnd` on the first / last leg and bed
  joints). Base flashing and shelf angles still run to the driver ends.
- **Roof infill** (`geom.roof_infill`, built by the wall kind): every layer from its top up to the
  roof's rafter bottom line where that is > 1" higher (framing: gable studs on the stud grid +
  cavity fill), per face, clipped at a gable's ridge. Exterior layers are lowered first to the
  lowest rafter-bottom point over them (eaves).
- **Engine**: `build()` rebuilds `ctx.join_partners` plus the ids stored at the previous build
  (user text `mc.joined`) with `joined=False` (no further cascade); `BuildResult.partners` /
  `.joined`. `rebuild_all` / `build_many` build everything once, then the partners not built yet.
  Live mode: deleting a driver queues its `mc.joined` partners.
- **Deleting** a wall, curtain wall, window or door deletes its line with it (one group), and `Follow.changed` clears up the rest.
- **Deleting a floor, roof, stair or cabinets, keeping the curve** (`live.py` + `engine.release`): a deleted PART
  queues its `mc.driver` (`state["parts"]`); on Idle a driver that still exists but has no parts
  left was deleted by the user (a rebuild re-adds parts before Idle, a partial delete leaves some)
  -> `engine.release`: openings deleted, every `mc.*` user text stripped
  (`meta.strip`), the curve moved to `home_layer` (`mc.home` = the layer id `engine.create` /
  `masses.write` saw before moving it to `_Drivers` / `_Masses` (`meta.remember_home`), else the
  current layer, else Default; never a MindCanvas or `MC Assemblies` layer), joined partners
  rebuilt. A wall-mass wall: its driver is deleted and `wallmasses.release(..., keep=True)` strips
  the mass instead of deleting it. Test: `tests/test_delete.py`.
- **Testing without Rhino**: `python tests/offline/test_join_plan.py` (plan.py imports nothing from
  Rhino) and `python tests/offline/test_join_find.py` (find.py against a small
  fake of `Rhino.Geometry` (straight polylines) for quick logic checks; geometry needs Rhino
  (`tests/test_phase7.py`).

## UI, entourage, trims (Phase 8)
- **Eto** (`mindcanvas/eto/`): views only; the logic is in plain modules (`asmedit.AssemblyModel`,
  `entourage.place`, `trims`) so tests drive it without clicks. Under Rhino 8 CPython (pythonnet)
  Eto controls take no keyword properties in their constructors: use the helpers in
  `eto/widgets.py` (`label`, `button(text, handler)`, `dropdown(items, index, handler)`, `rows(...)`).
  Python lists work as `DataStore`. Modeless windows (`forms.Form`) are kept in a module list
  (`_OPEN`) so they outlive the command's script; handlers capture `self`. Tests build the views,
  set control values and call the `on_*` handlers (see `tests/test_phase8.py`).
- **Entourage** (`mindcanvas/entourage/`): `shapes.py` is pure Python: a generator
  `fn(params, random.Random) -> [Layer]` registered with `@generator("name")`; a `Layer` is one flat
  card at a `depth` (smaller = nearer the viewer) with closed `loops` (unioned into the card) and
  open `lines`, in inches (x across, y up from the ground). `place.py` builds blocks named
  `MC Entourage <name> #<hash of the shape>` (definition in the XZ plane, facing -Y; cards
  `GAP` = 1/4" apart in depth) and instances with `mc.kind = entourage`, `mc.entourage`,
  `mc.params` (seed, mirror, overrides), `mc.role = entourage`, `mc.draw = nocut,notone`.
  `drawing/scene.py` collects curves only from blocks whose name starts with `MC Entourage `
  (`LINE_BLOCKS`); `pipeline.py` classes their HLD segments as `entourage`.
  Quick offline check: `python -c "import sys; sys.path[:0]=['tests/offline/fake','.']; from
  mindcanvas.entourage import shapes; ..."` (needs the fake `Rhino` only for `units`).
- **Capture** (`mindcanvas/capture.py`): `read(doc, curves, plane, base)` -> (loops, lines) in inches
  (loops counter-clockwise, largest first); `profile_definition` / `entourage_definition`. Save with
  `Library.save_entry(section, name, defn, filename=None)` (default `zz_user_<section>.json`);
  `remove_entry`, `is_user_entry`. Profiles of type `custom` may have `loops` (outline + holes).
- **Sweep component** (`components/sweep.py`): an extra (assembly `extras` or the wall's
  `params["extras"]`, both built by `kinds/wall.build`) with options `profile`, `face`, `z`, `offset`.
  The rail is `joins.geom.centerline(ctx, d)` of the face, the profile plane X = out of the face, Y = up;
  `Brep.CreateFromSweep` miters polyline corners; holes are swept and subtracted; openings cut it
  via `op.cutter`. `mindcanvas/trims.py` adds / removes per-wall trims (`MCTrim`).
- **Siding and trim styles** (`mindcanvas/finishes/`, `docs/SIDING-AND-TRIM.md`; see `finishes/__init__.py` for the
  modules): extras of a wall with component `siding` / `trimset` that name a style of `library/finishes/`; the
  model's own styles are document text `mindcanvas` / `finishes`. The layout is pure Python in inches (u, z on a
  face, y out of the wall). `kinds/wall.make_context` calls `finishes.attach` (a cladding that siding replaces
  becomes `siding_backing`) and `fit_openings`. `finishes.edit.commit` computes everything, then swaps only parts
  tagged `mc.x.finish`. `finishes/panel.register()` puts both in the Styles tab, toolbar and search: call it once
  after `styles.py` and `uicommands.py` are loaded. Tests: `python tests/offline/test_finishes_patterns.py`,
  `test_finishes_model.py`, `test_finishes_command.py`; in Rhino `tests/test_finishes.py`.
- **Assembly editor model** (`mindcanvas/asmedit.py`): edits a copy of an assembly; layer edits
  expand presets first (a shared preset is never changed); `save_as` refuses library names;
  `apply` needs a saved model.

## Mass drivers (Phase 9)
`mindcanvas/masses.py`. A **mass** is a closed solid (Brep / Extrusion) the user pushes and pulls
with the gumball; it controls existing drivers and never replaces them (the kinds are unchanged).
User text: `mc.kind = mass` (`meta.MASS_KIND`, `meta.is_mass`; NOT a driver, so `all_drivers`
never returns it), `mc.type` (what it drives: `opening` in Phase 9), `mc.assembly` (the opening
type for new openings), `mc.params` (`snap`, `swing`, `hinge`, `head`). Masses live on
`docutil.MASS_LAYER` (`MindCanvas::_Masses`): translucent render material, plot weight -1, layer
tag `exclude`, and `drawing/scene.py` skips the layer, so they never reach a drawing.

- **Opening masses**: `crossings(doc, lib, brep, warnings)` intersects the mass with every
  candidate wall's **mid surface** (the oriented driver offset to the middle of the stack, extruded
  vertically; `WallInfo` gets the stack offsets without building the wall). The cut's bounding
  rectangle in (station along the driver as drawn, z) is the **rough opening**; its width is
  measured square to the wall at the middle of the cut (curved walls: the chord). Cuts that span a
  kink of the driver or reach a wall end are rejected (no corner openings); a cut that is not a
  rectangle warns and uses its bounding rectangle. Curtain walls are not hosts yet.
- **Unit size**: `unit_params(type, ro)`: width = RO - 2 shim; windows sill = RO bottom + shim,
  height = RO - 2 shim; doors sill = max(RO bottom, 0), height = RO top - shim - sill. The opening
  keeps `params["ro"]` = {width, bottom, top} (inches above the host base) so SnapHead can move
  the unit without moving the mass. `rough_opening(t, params)` is the inverse (uses "ro" if present).
  `core.update` and `core.sync_from_geometry` drop "ro" when a size / position changes by number or
  by the line, so the mass follows the unit again.
- **Links**: each opening driver carries `mc.mass` (mass id) and `mc.mass.frame` (its plane at the
  last host build: origin + X axis). One mass may drive openings in several walls.
- **mass -> openings**: `sync(doc, mass)` creates / updates / deletes the mass's openings (only
  width / height / sill / station / ro are written to existing openings: type, swing, hinge and head
  stay as edited) and builds each affected host once, inside `_driving()` + `live.quiet()`.
  `make(doc, solid, type, params)` tags a solid and syncs it; `from_opening(doc, op)` boxes an
  existing opening (MCOpeningMass Convert / wall click); `release(doc, mass_id)` handles a deleted
  mass; `engine.delete_openings` deletes masses left without openings (`delete_unused`).
- **openings -> mass**: `engine.build` calls `masses.follow(doc, ctx)` after placing the opening
  lines. Unless a mass sync is driving, a mass with exactly ONE opening is moved rigidly from the
  stored frame to the new one (the wall moved / turned) and then scaled / moved in the opening's
  frame (X along the wall, Z up; its depth is kept) until its cut matches the rough opening
  (`target_local`: centered on the opening's station, not where the host may have nudged it clear
  of a corner). Masses with several openings only follow their own edits. Every mass edit of the
  engine is wrapped in `live.quiet()`.
- **Live mode** (`live.py`): a Replace of a mass queues it; Idle runs `masses.sync`. A deleted mass
  is queued too; Idle runs `masses.release`. Live handlers are closures made at `enable()`: after
  reloading the code, toggle MCLive (tests call `live.disable(); live.enable()`).
- **Not yet**: moving a wall into a free mass does not open it (a mass only syncs on its own
  edits); masses for curtain-wall doors; corner windows.
- **Testing**: `tests/test_phase9.py` calls the live Idle handler directly
  (`scriptcontext.sticky[live.STICKY_KEY]["handlers"][2](None, None)`) after `doc.Objects.Transform`
  / `Replace` / `Delete`, which is what Rhino does after a gumball edit.
- A box with one opening rides along when its opening's frame moves (its wall moved, e.g. by a wall
  mass), even if it still cuts the wall; only a frame that turned around while the box still fits
  (a flipped wall) leaves it in place.

## Wall masses (Phase 10)
`mindcanvas/wallmasses.py`; `masses.sync` / `masses.release` dispatch to it for `mc.type = wall`.
User text: the mass has `mc.assembly` (the wall assembly for a new wall), `mc.wall` (its wall id)
and `mc.params` = `flip`, `side` (outward normal [x, y] of the face the automatic rule chose last),
`wall` (create params); the wall driver has `mc.mass` (`masses.MASS`) and `mc.mass.line` (`LINE`:
driver start / mid point, cap midpoints `ci` / `cj`, end extensions `ext`, which cap it `start`s at;
written at every sync).

- **Footprint** (`Footprint(doc, mass)`, model units): the flat downward bottom face (else an
  error). Mass param `mode` (`MODES`): `perimeter` = the outer loop alone is chain A (a closed
  wall, exterior outside, `B` = None, holes ignored, `f.perimeter` and `f.ring` set, flip ignored,
  `t` = half the smaller bbox side); `strip` = never a perimeter (holes are an error); `auto` = a
  ring with one hole, a strip when its thickness <= `STRIP_RATIO` (1/3) x its shorter long face,
  otherwise (a cube, a non-strip outline, more holes) a perimeter. `set_mode` changes it (and drops
  the stored side). Outer loop + one hole = a ring (chains A = outer, B = hole; a closed wall). Otherwise the
  loop's segments (split at kinks, collinear lines merged) are searched for two non-adjacent CAP
  segments whose remaining chains stay a constant distance apart (edge midpoints within 15 %; caps
  <= 3 x that thickness; shortest caps win): chains A and B run from cap i to cap j. No such pair:
  the minimum-area rectangle is used (warning). `Chain.o` = outward normal at mid-length,
  `Chain.left` = it is on the left of the chain's direction. `polys` = 2D outline for the 2D tests.
- **Groups**: footprints that overlap in z and lie within `GAP_IN` (1") in plan. `auto_side`: ring ->
  A; a face whose outside point (just off its mid) is enclosed (all of `RAYS` rays hit the group's
  outlines) is interior; else the face farther from the group's area centroid; else the stored
  `side`, else the face toward the active viewport's camera (perspective: camera location;
  parallel views: direction, plan views have no say), else the left of the cap i -> cap j axis.
  Then `flip` takes the other face.
- **Corners** (`_end_cut`): for each cap of a strip, every group member the cap touches (within the
  gap) whose exterior line (extended by its end tangents) crosses this end's tangent line within
  `t_self + t_other + gap` at >= 15 degrees: crossing near that line's end (or past it) = L -> this
  line ends at the crossing (both walls compute the same point); otherwise T -> it ends at the other
  WALL's near face (`m.T` = its assembly thickness inward of its exterior face when we come from
  inside, else its exterior face). Nearest |extension| wins. `_set_end` extends with a line or trims.
- **Driver** (`derive`): the exterior chain (with corners), oriented exterior-on-the-left, offset by
  `-y_ext` (the reference's exterior face offset; new walls `reference = exterior_face`, so 0),
  reversed when flipped (wall `flip` = mass `flip`), at `z0 - base_offset`. Params written: height
  (mass), flip; the rest of the wall's params is kept. The wall's assembly wins over the mass's.
  `_write` replaces the driver only when the curve / height / flip / assembly changed, remapping
  the openings' stations first (`_remap_openings`: projection when the mass did not change, else
  distance from cap i minus the old extension there).
- **sync_many(doc, masses)**: footprints of every wall mass in the doc, groups, the seeds' groups +
  the masses of walls joined to the seeds' walls at the last build (a mass moved away); sides for
  every member of those groups (store `side`), derive + write, then `engine.build_many` on the
  changed walls inside `_driving()` (follow() is off; `masses._driving` is NOT set, so opening masses
  follow their walls). Returns a `masses.SyncResult` (`walls`, `results`, `warnings`).
- **follow(doc, ctx, wall)** (engine.build of a wall, not while driving): mass bottom / height to
  `ctx.base_z` / `ctx.height` (z scale + move); a driver whose start / mid moved from `mc.mass.line`
  moves the mass rigidly (start + direction), then the group is synced.
- **after_params** (`engine.update_params` / `set_assembly` call it via `_after_wall_params`): a
  change of `flip`, `reference`, `layers` or `overrides` (or an assembly change) copies the flip to
  the mass and syncs it (the face position / thickness of this wall and the T ends of its neighbors).
- **release(doc, id)** (live Idle for every deleted id, via `masses.release`): walls with `mc.mass`
  = id are deleted with their parts and openings (opening masses left without openings go too); the
  mass with `mc.wall` = id is deleted (`keep=True`: made a plain solid again, engine.release); the
  neighbors are synced, other joined walls rebuilt.
- **Arrows**: `show_arrows(True)` subscribes once to `DisplayPipeline.DrawForeground` (handler kept
  in `scriptcontext.sticky[ARROWS_KEY]`); arrows come from `_store_arrow` at each sync and are drawn
  for visible masses on visible layers. Display only.
- **Panel / selection**: `eto.editor.selected_drivers` maps a selected wall mass to its wall.
- **Testing**: `tests/test_phase10.py` (same live pattern as Phase 9). Note `SetCameraLocations`
  takes (target, camera). Run drawing tests one `run_python` call each.
- **Perimeters as T hosts**: a strip whose end touches a perimeter's outline (a partition inside a
  block) always T's: to the interior face from inside, to the exterior face from outside.
- **Not yet**: a mass running past a corner by more than the gap makes a T; two touching perimeter
  blocks make two closed walls; courtyards (holes) of a perimeter get no walls; collinear masses are
  separate walls; corners with plain (mass-less) walls are not adjusted; sloped tops use the highest
  point; masses with two or more holes; moving a wall mass together with its opening mass moves the
  opening mass twice.

## Stairs
Kind `stair` (`kinds/stair.py`), code in `mindcanvas/stairs/`; commands `MCStair`, `MCEditStair`.
The driver is a horizontal curve = one side of the stair in plan. Open: walked from its start
(`flip`: from its end). Closed (a stair wrapping an elevator): walked from `start` (inches along the
curve as drawn) `laps` times, the plan overlapping itself (`build.path_pieces`). Params: `height`
(floor to floor), `floors` (total rise = floors x height), `base_offset`, `side` ("left": the curve is
the stair's left side walking up, the stair lies on its right; "right"), `width`, `landings` (centers,
inches along the curve as drawn; every lap), `landing_count` (per floor), `landing_depth`; assembly
settings (`kinds.stair.SETTINGS`, overridable per driver): `style` slab | solid | open, `material`,
`max_riser`, `risers` (per floor), `waist`, `landing`, `tread_thickness`. No layer stack, no
components, no LOD. MCEditStair's Flip swaps `side` too, so the footprint stays put.

- **Layout** (`stairs/plan.py`, pure Python, inches): `layout(segments, width, height, sigma, ...)`.
  Segments = the path split at corners > `build.SMOOTH_DEG`, sampled as (x, y, dx, dy); consecutive
  cuts may not cross (`_check_strip`: radius on the stair side < width is refused). Every corner gets
  a landing: cuts square to each segment through the corner's inner point (path on the outer edge:
  the segments are trimmed by the landing; inner edge: not trimmed) plus a diagonal cut. Then
  landings along flights (`_insert_landing`, any flight, curved or not, split at walkline stations):
  floor landings at k/floors of the walk, `landing_count` per floor section, clicked ones (side-line
  distance `q` -> station). Floor sections (`_sections`) each get N - 1 levels (N = risers per floor),
  floor runs sit at exactly k x N; treads per flight by walkline length (largest remainder), fitted
  (depth = length / treads); flights shorter than half a tread become flat. `Layout.cuts` (c, o, s, q,
  hard), `levels[cell]`, `pieces(style)`, `ranges()`, `coarse(a, b)` (hard cuts + a sample every 20
  degrees), `extended(js)` (cuts pushed past both sides so the chords stay outside the true curves,
  stopped before converging cut lines meet). Checks: risers, tread depth (closed: the laps that give
  11" treads), narrow-end depth on curves (6"), headroom between laps.
- **Geometry** (`stairs/build.py`): each piece is ONE watertight mesh (tops, risers, underside,
  sides, ends; vertical edges split at every height on their line, vertices identified by cut end
  + height, not position) -> `Brep.CreateFromMesh` + `MergeCoplanarFaces`. Curved stairs: the piece
  is meshed on `coarse` + `extended` cuts and intersected with `band()` (the true region between the
  curve and its offset, extruded) -> smooth sides, exact curved tread edges; falls back to the
  faceted solid if the Boolean fails. If a solid is not closed (flights touching side by side) each
  flight / landing run is built alone and unioned. `_samples` must end at the curve's end
  (DivideByCount leaves it out on closed curves); `_pieces` trims between kinks (Split merges the
  pieces on both sides of a closed curve's seam).
- **UI**: inspector fields `props.FIELDS["stair"]` (floor to floor, floors, width, elevation, side,
  flip, laps, style, max riser; `props.settings` merges `kinds.stair.DEFAULTS` + `settings()`; an
  inspector Flip also swaps `side`, as MCEditStair does), `match.OWN["stair"]` = landings, start,
  side, flip; palette tab + `tiles._stair` (a flight in section per style); an assembly layer group
  `MC Assemblies::Stairs` (a curve put on it becomes a stair with default settings); alias `ST`;
  MCStair builds `ui.current_assembly` (no dialog).
- **Drawing and dragging**: `kinds.stair.context(doc, lib, curve, name, params)` plans a stair on any curve, in the model or
  not, and `kinds.stair.lines(ctx)` is that stair as polylines (`stairs/lines.py`, under 1 ms), so what shows is what gets built.
  `cmd/drawstair.py` draws stairs one after the other (MCStair with nothing selected) and places one on a curve
  (`Placing`: the mouse gives bottom, side and way up). Handles: `viewport/stairs.py`. The line itself changes through
  `stairs/path.py` (`{"reach": [end, inches]}`, `{"leg": [i, inches]}`), committed by `commit.py`: a change that can't be
  built leaves the stair as it was. Tests: `python tests/offline/test_stair_edit.py`.
- `section_frame` cuts along the walking direction (MCSectionCut). Tests: `python
  tests/offline/test_stair_plan.py` (layout, floor / curved landings, wraps, every mesh closed, the
  pushed-out cuts cover the curves), `tests/test_stair.py` in Rhino (captures `stairs`,
  `stair_elevator_wrap`; also the inspector, match, layer and tile hooks).
- **Not yet**: railings, winders at corners, stringers, a center column for true spiral stairs (the
  inside radius must exceed 0); the last riser is the upper floor's edge (the stair ends with the top
  tread at the path's end); headroom is only checked between laps of a closed curve.

## Cabinets
Kind `cabinet` (`kinds/cabinet.py`), code in `mindcanvas/cabinets/`; use and sizes: `docs/CABINETS.md`.
The driver is a horizontal line / polyline = the back of the cabinets; `side` = where they stand, looking along the
line as drawn. The assembly is the STYLE (`library/assemblies/cabinets.json`, no layers). Params: any key of
`catalog.SETTINGS` (a `run` preset changes the defaults), `pieces` (`{id, row, type, at, width, pin}`; `at` = center in
inches along the line as drawn), `own_style` (a detached run's copy, tagged `from`; ignored once the run has another style).

- **Pure Python** (inches, tested offline): `layout.solve(points, params, openings)` -> `Run` (units, corners, warnings);
  `shapes.run_solids(run, style)` -> `Placed` groups of solids (`box` / `prism` / `cyl` / `poly`) in the cabinet's own frame
  (x right seen from the front, y = 0 at the wall and negative toward the room); `pieces` (edits: params in, params out);
  `dims`, `pick` (clicks), `elevation` (the window's picture and logic).
- **Open shelves** (`shelving.py`): `Type.boards` marks the ones made of long boards; `shapes.cabinet` returns nothing for them and
  `shelving.boards` builds them for the whole run, through neighbors and "shelf" corners. `shelving.levels` is the one place that
  knows shelf heights (geometry, elevation, dimensions, previews). Shelf cabinets (`shelving.unit`) stand in their own width.
- **Rhino side**: `build.parts` turns each group into a block instance. The block's name carries a hash of its solids, so equal
  cabinets share definitions and an edit only makes the sizes that are new. `edit` holds every change of the model:
  `commit` solves first, writes, builds, and puts the run back when that fails.
- `engine.update_params` hands over to a kind's own `update_params` when it has one (cabinets: "length" is the line's).
  `engine._bake` adds `LinearDimension` parts with `AddLinearDimension`; `schedule` skips annotations.
- **With the new UI's modules** (`styles.py`, `uicommands.py`): `edit.register_ui()` adds the Styles list and the toolbar / search
  entries, and style edits are saved in the model through `styles.edit`. Without them they go to the user library.
- **Colors, fonts**: `cabinets/look.py` asks `theme.py` (the design guide's tokens) by purpose and falls back to the older
  windows' colors without it.
- **Fixtures**: `fixtures.register(name, fn)`; see the module's docstring.
- **Tests**: `tests/offline/test_cabinets.py`, `test_cabinet_ui.py` (scripted commands and windows), `cabinet_render.py` (draws the
  pictures of the docs; numpy + Pillow), `tests/test_cabinets.py` in Rhino.
- **Not yet**: curved runs, angled ceilings, appliances and sinks.

## Inspector, match, aliases (fast UI)
- **`mindcanvas/props.py`** is the inspector's logic (no Eto): `FIELDS[kind]` (key, label, type
  `assembly | length | number | choice | bool`, choices) and `ACTIONS[kind]` (buttons -> commands);
  kinds without fields get `GENERIC` (assembly + detail level). `selected(doc)` /
  `assembly_of(doc, obj)`: a part -> its driver, a window part -> the window, a wall mass -> its
  wall. `settings(lib, driver)` merges params over the assembly (curtain walls:
  `cwsettings.merged`, roofs: `rshape.merged`) or the opening type; `value` / `common` read a
  field (lengths in inches); `apply(doc, lib, drivers, field, value, snap)` changes it on every
  driver in one undo record (openings like MCEditOpening: type, `core.update`, brick head snap,
  host rebuild), restores the old params if a build raises, and adds `companions` (a flat roof
  turned shed / gable gets a pitch). To show a new setting, add a `Field` to `FIELDS`.
- **`mindcanvas/eto/inspector.py`**: the window (one instance in `scriptcontext.sticky`). It marks
  itself dirty on `RhinoDoc.SelectObjects / DeselectObjects / DeselectAllObjects` and
  `Command.EndCommand` and refreshes on `RhinoApp.Idle`; events are ignored while it applies a
  change (`busy`), and afterwards it reselects the drivers so the selection stays on them. Rows
  (`_Row`) reload in place when the selected set is unchanged (keeps focus / Tab), else the
  content is rebuilt. Fixed control / label widths keep long assembly names from widening the
  scrollable. Double-click: a `Rhino.UI.MouseCallback` subclass (pythonnet needs
  `__namespace__`), kept in sticky; it cancels Rhino's own double-click on MC objects and opens
  the editor on the next Idle (`later`).
- **`mindcanvas/match.py`**: `matched_params(kind, src, dst, keep)` is pure (offline test);
  `OWN[kind]` are per-curve keys never copied; `engine.rebuild_as` writes assembly + params and
  rebuilds once.
- **Current assembly**: `ui.current_assembly(lib, kind, doc)` (sticky, then
  `doc.Strings["mindcanvas", "current.<kind>"]`, then the library's first) and
  `ui.set_current_assembly`; `pick_assembly` saves the choice.
- **Aliases**: `tools/aliases.json`; `install.install_short` never overwrites an alias that does
  not run a `commands/MC*.py` script.
- Tests: `tests/test_inspector.py` (Rhino) and `python tests/offline/test_match_aliases.py`.
  Eto views can be checked without screen grabs: render `form.ControlObject.Content` with WPF
  `RenderTargetBitmap` to a PNG.

## The new UI (toolbar, panel, styles, temporary dimensions)
Read [UI.md](UI.md) first: modules, how another kind of object plugs in, the rules. Beyond it:
- `python3 tests/offline/run_all.py` runs every offline test (plain Python 3, a stand-in for Rhino in `tests/offline/fake`;
  `fakedoc.py` is a document, `fakeinput.py` scripts the mouse and keys, `fakepanel.py` the panel). In Rhino: `tests/run_ui_test.py` in an empty model.
- `eto/inspector.py` is the older window; `MCInspector` and double-click now open `eto/workspace.py`. Its `enable_double_click`
  is still what the UI uses.
- `dev.maybe_reload` reloads only when a source file changed, and closes and reopens the UI around it.
- `launch.command(name)` never runs anything inside a click: the command starts on the next Idle, after the running one has
  stopped (a message to our own prompts, "!" for the others).
- Rhino scripts can't register docked panels or custom undo of windows; the panel is a tool window placed at the view's right.

## Visual assembly editor (Phase 12)
`MCAssemblyEditor` / the panel's "Edit assembly" open `eto/visual.py` (`VisualAssemblyEditor`). The
Phase 8 list editor (`eto/editor.py`) is unchanged and reachable from its "List editor..." button.
Every piece that decides something is plain Python, so tests drive it without clicks:
- **`asmedit.AssemblyModel`** (extended, not forked): `stack_key` / `stacks()` / `set_stack("ceiling")`
  (a roof's attic ceiling; every layer method works on the current stack), `move_to(i, j)`,
  `fitted(i)` / `thickness_in(i)` (the thickness the engine builds: the kinds' `fitted_layer`),
  `member(i)` (the profile the engine picks), `member_sizes(i)` (library depths of the layer's system /
  family / gauge; floors with metal joists + 2 track t; None for free layers or `fit` = layer),
  `snap(i, inches, fine)` (nearest member, else 1/16"; 1/64" with `fine` or below 1/16"),
  `set_thickness_in(i, t, member)` (a joist / rafter layer that names its member gets the snapped
  member), `option_fields(i)` / `set_option(i, key, value, type)` / `advanced_options` /
  `set_advanced_options`, `setting_fields()` / `set_setting` / `advanced_settings` /
  `set_advanced_settings`. Lengths compare by value (10' == 10'-0"), so browsing never dirties.
- **`asmfields.py`**: schemas `LAYER_OPTIONS[(kind, component)]` and `SETTINGS[kind]` as
  `(key, type, label, choices, default[, when])`; types choice / bool / length / number / int / text /
  material / profile (choices from a profile family); `("sys", key)` defaults read the layer's
  framing / joist system. Keys without a schema entry get a field typed from their value; dict / list
  values stay in the advanced JSON box (which replaces exactly those keys). `(default)` / `(none)` /
  an empty box removes the key. Add a component's options here when you add a component.
- **`asmview.py`**: `SectionLayout(model, w, h)` (bands at true relative thickness, `MIN_PX` for
  membranes, labels: a staircase under walls, spread beside floors / roofs; `hit`, `edges`,
  `edge_target(k)`: the exterior / top layer of a boundary, a membrane hands it to its neighbor),
  `SectionController` (`down` / `move` / `up` -> "select" / "thickness" / "reorder"; the scale is
  frozen during a boundary drag; helpers `band_point`, `edge_point`, `drag_edge`, `drag_band`).
- **`eto/sectionview.py`**: `paint(g, controller)` (Eto Graphics), `render_png(controller, path)`,
  `SectionView` (a Drawable forwarding mouse events; `before` commits typed fields first because a
  click in a Drawable takes no focus). Hatches are simple stand-ins for the material's section
  pattern (Hatch1/2/3, Grid, Plus, solid), batts are a loop line (honoring `fill_depth` in floors /
  roofs), members are drawn from their profile (rect + X, C, I).
- **`preview.py`**: `Preview(doc).build(lib, data)` builds the unsaved data through the normal engine
  with `library_view` (a shallow library copy holding `PREVIEW_ASSEMBLY`; the shared library never
  sees it), joins off, right of everything (10' gap), then re-tags every object `mc.kind = preview`
  + `mc.preview = <token>` on `docutil.PREVIEW_LAYER` (object color / render material copied from the
  material layer); drawings and section styles skip that layer. `clear()` deletes by token, `close()`
  also removes unused MC blocks and the empty layers it added (and an empty `_Preview` layer);
  `purge(doc, keep)` removes previews left by a crash (run when an editor opens). The editor
  debounces rebuilds with an Eto `UITimer` (0.6 s); tests call `rebuild_preview()` directly.
- Eto layout notes: nest label / control pairs in their own `w.rows(...)` (a DynamicLayout shares
  column widths across rows), use a TableLayout with `ScaleHeight` rows for parts that grow, and give
  a `Scrollable` a small preferred size, or it asks for its full content height. `w.entry` commits
  on Enter and on focus loss. Synthetic mouse events in tests: `forms.MouseEventArgs(buttons, keys,
  PointF)`; "None" enum values via `System.Enum.ToObject(member.GetType(), 0)`.
- **Testing**: `tests/test_phase12.py` (model, layout, controller, the Eto window through its
  handlers and its Drawable's mouse handlers, preview build / rebuild / cleanup, untouched browsing
  of every library assembly). A screen grab of a real window: `Graphics.CopyFromScreen` at
  `form.Location * form.Screen.LogicalPixelSize`.

## Viewport editing, palette, assembly layers, dressing (UI smoothness)
- **`viewport/shapes.py`** (no drawing, no events): `shape_of(doc, lib, driver)` -> `Shape`
  (`outline` polylines for the hover highlight, `handles`, `lines` = hover label). A `Handle` has an
  `anchor`, a unit `axis` (drag direction) and `at(t, fine)` -> `Drag(changes, ghost, text)` for a
  drag of t model units along the axis; `click` handles act on `at(0)`. Geometry comes from the
  drivers: walls `masses.WallInfo`, windows `OpeningFrame` (station -> origin on the oriented wall
  curve, X along, Y exterior, `sgn` = station direction) + `opening_box` (rough opening), floors /
  roofs their `make_context` (roof: face 0's frame, `plate_bbox`, `v_ridge`). Add a handle by
  appending one in the kind's builder; its `changes` are driver params.
- **`viewport/overlay.py`**: state in `scriptcontext.sticky["mindcanvas.viewport"]`; handlers
  (`DisplayPipeline.DrawForeground`, selection / EndCommand / Replace marks, Idle, a
  `MouseCallback` subclass with `__namespace__`) call the module through `sys.modules`, so a dev
  reload takes effect. Idle rebuilds the selected shapes (max 16) and runs the hover pick after the
  mouse rests (`PickContext` + `doc.Objects.PickObjects`, nearest to `vp.CameraLocation`: the
  frustum line runs far -> near). Drag: MouseDown within `HIT_PX` of an arrow tip cancels Rhino's
  click; MouseMove maps the ray to the axis (`Intersection.LineLine(a, b)` without a tolerance:
  skew lines); MouseUp applies on the next Idle via `apply(doc, id, changes, label)` (one undo record;
  openings: brick head snap + `engine.update_opening`; others `engine.update_params`, so mass
  `follow` runs). Everything is off while `Command.InCommand()` (tests switch `_busy` off: run_python
  runs inside a command). pythonnet notes: `GetWorldToScreenScale` returns `(ok, ppu)`; mutating a
  struct returned by a property (`line.Direction.Unitize()`) does not stick; `Draw2dText` takes
  the text's top-left.
- **`viewport/ghost.py`**: `OpeningPreview` (MCOpening's `GetPoint` with `MouseMove` +
  `DynamicDraw`; `hit` = mouse ray vs each wall's mid surface, else the nearest wall curve on
  screen within `NEAR_PX`; brick head snap cached per host / size) and `WallBand` (MCWall Draw's own
  polyline getter: faces by `geo.offset` of the picked points, one quad per segment for the fill:
  Rhino fills a concave polygon as a fan).
- **`eto/tiles.py`** + **`eto/palette.py`**: tiles = `asmview.SectionLayout(..., compact=True)`
  (no labels, 4 px margins, 2 px thinnest band) painted by `sectionview.paint_tile`; curtain walls
  and openings have their own small painters. Bitmaps are cached by the definition's JSON. The
  palette window is the inspector's pattern (sticky instance, selection marks + Idle refresh);
  `pick` = `set_current` (+ MCOpening's sticky type) and `props.apply` with the kind's assembly
  field. *Paint...* passes the tile in `sticky["mindcanvas.palette.paint"]` to `MCPaintAssembly`
  (input needs a running command).
- **`laylink.py`**: layers `MC Assemblies::<Group>::<name>` with user text `mc.kind` /
  `mc.assembly` (the name is a label: `"` -> `in`, other bad characters -> `-`, clashes get " (2)").
  `AddRhinoObject` / `ModifyObjectAttributes` (layer changed) queue; Idle runs `process()` ->
  `convert()`; nothing is queued during undo / redo, live builds or its own work.
- **`dress.py`**: a dressed solid = perimeter wall mass + `params["dress"]`. `sync(doc)`:
  `Story` per dressed mass (bottom-face outline, z0 / z1), `plan()` = a floor key
  `"<lower>|<upper>"` per stacked pair (`|<upper>` = ground floor), `floor_depth` (top down through
  the joist layer) -> the lower mass's `top_cut`, which `wallmasses.derive` subtracts from the wall
  height and `wallmasses.follow` adds back to the mass; floor drivers carry `mc.dress` and are
  created / replaced / deleted to match. Live mode calls `sync_if_dressed` after any mass edit or
  delete. Not yet: roofs, floors only over the lower outline (an upper story larger than the one
  below is not supported), stories that straddle two lower solids get one floor per pair.
- Tests: `tests/test_viewui.py`, `test_palette.py`, `test_laylink.py`, `test_dress.py` (Rhino;
  captures `docs/captures/viewui_*.png`, `palette_tiles.png`, `dress_stories.png`).

## Drawing sets (`mindcanvas/sheets/`)
User guide and test steps: docs/SHEETS.md. A drawing is linework from `drawing.pipeline` baked once on a "board" beside
the model (root layer `MindCanvas Drawing Set`), shown by ordinary details on ordinary layouts.
- **Rules without Rhino**: `model` (Drawing), `numbering`, `marks`, `tables`, `links`, `diff`, `check`, `levels`,
  `placing`. **With Rhino**: `store` (reads and writes user text), `board`, `layouts`, `views`, `symbols`, `refresh`,
  `setup`, `edit`, `snapshot`, `watch`.
- **Refresh** (`refresh.run`): scan the model, compare each drawing's fingerprint (`watch.fingerprint`), draw what
  changed off screen, then change the document. Lines are matched by a key of their shape, so an unchanged line keeps its
  object and whatever was done to it by hand.
- **Undo and Redo**: Rhino records neither layouts nor their names. `watch.undo_pages` closes the layouts of an undone step
  on the next Idle and notes them (`store.undone`); after a Redo `recover.run`, called by every refresh and by `setup`,
  makes them again. Never open an undo record from Idle after an Undo: it ends Redo.
- **A new kind of object** joins tags and schedules by a function in `mindcanvas/kinds/<kind>.py`:

      def schedule_kinds():
          from ..sheets.kinds import Column, Item, Kind
          def read(doc, lib, levels):          # one Item for each thing
              return [Item(id, sig, at=(x, y, z), cells={"size": ...}, obj=rhino_object)]
          return [Kind("railing", "railing", "Railing schedule", [Column("mark", "Mark", 0.6), Column("size", "Size", 1.4)],
                       read, scheme="letter", tag_on=("plan",))]

  `kinds.register(Kind(...))` does the same from anywhere else.
- **UI**: `sheets/panel.py` `register()` adds the commands to `uicommands`; put `"mindcanvas.sheets"` in the list of
  `shell.add_modules()`.
- `pipeline.make(..., clips=, anchor=)`: cut planes of its own and a fixed origin for a drawing; both default to the old
  behavior.
- **Tests**: `tests/offline/test_sheets.py`, `test_sheet_commands.py`, pictures with `sheet_picture.py <folder>`; in Rhino
  `tests/test_sheets.py`.

## Library files
Add your own files rather than editing someone else's: `library/materials/<topic>.json`,
`library/profiles/<topic>.json`, `library/framing/<system>.json`, `library/assemblies/<topic>.json`,
`library/openings/<topic>.json`. Curtain walls: `library/assemblies/curtainwalls.json`,
`library/profiles/curtainwall.json`, `library/materials/curtainwall.json`. Floors and roofs:
`library/assemblies/floors.json`, `library/assemblies/roofs.json`, `library/framing/joists.json`,
`library/profiles/floors_roofs.json`, `library/materials/floors_roofs.json`. Entourage:
`library/entourage/*.json`; trims: `library/profiles/trim.json`.
Material entries: see `library/materials/core.json` (color, render, section, print).

## Commands
Command logic lives in `mindcanvas/cmd/<name>.py` with `run()`; `commands/MC<Name>.py` is a
6-line entry script (copy an existing one). Shared helpers in `mindcanvas/cmd/ui.py`
(`select_drivers`, `pick_from_list` (in the panel, never a dialog), `pick_assembly`, `current_assembly` /
`set_current_assembly`, option helpers, `report`).
Engine API (any kind, incl. curtain walls): `engine.create / build / build_many / update_params / set_override / set_assembly /
rebuild_all / add_opening / update_opening / delete_openings / rebuild_as`.

## Version control
GitHub: `jakeself-arch/rhino-mind-canvas`, branch `main`. Commit when a phase or feature is done
and its tests pass; run the regression tests (`tests/test_phase*.py`, `test_layers.py`) first.
Don't commit `docs/captures/` churn from exploratory runs unless the images document a result.

## Ownership while agents work in parallel
Only edit the files your brief assigns to you. If you need a change in a shared module
(`engine.py`, `geo.py`, `components/base.py`, `kinds/wall.py`, `docutil.py`, `cmd/ui.py`),
make the smallest additive change possible (new helper function, no signature changes) and
say so in your final report.

## Levels and house files
`mindcanvas/house/` (`MCHouse`) writes the file's levels to document text; read them, don't make your own:
- `house.levels(doc)` → `[{"name", "z", "wall", "ceiling"}]`, inches, bottom to top (`wall` = plate height, `ceiling` = clear height); `[]` in a file without them.
- `house.wall_height(doc)` → the wall height of the level the active view draws on, or `None`. A tool that draws walls
  uses it as its default height after the user's last choice, as `cmd/wall.py` does.
- `house.views.names(doc)` → the plans, elevations and sections; `house.views.show(doc, name, view)` opens one. Cut planes
  carry `mc.section` = the view's name and `mc.clip` = `cut`, like MCSectionCut's.
- `house/sheets.py` is the only place that knows the drawing set (`mindcanvas/sheets`). It calls `setup.make()` with a stand-in
  house while the model is empty; `sheets.tools()` is `None` without the package.
- A new starting value goes in `library/house.json`, and what it makes goes through the ledger (`apply._each`), so a second
  run never touches what the user changed or deleted.
- Dimension styles made in code: call `ClearAllFieldOverrides()` before `DimStyles.Add`. Without it the style is written
  to the .3dm as an override of nothing and is gone when the file is opened (seen with rhino3dm).
- `tests/offline/test_house.py` runs against rhino3dm (`python -m pip install rhino3dm`) and writes and reopens a real .3dm.
