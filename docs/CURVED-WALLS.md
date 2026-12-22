# Walls on any curve

`W` starts with straight lines, as before. The top of the panel has ten tools. One click changes the tool, also in the middle of a wall:
a wall you started is finished as it is, and a single first point is the first point of the new tool. Style, height, location line and side stay.

| Tool | Ways to draw it | Boxes |
| --- | --- | --- |
| Lines | Joined (with *Arc next* and *Close the loop*), One at a time | |
| Arc | Through three points, Center, Direction | Radius |
| Circle | Center, Across, 3 points | Radius (then one click places it) |
| Ellipse | Center, Across, Corners | |
| Rectangle | Corners, Center, 3 points | Corner radius |
| Polygon | To a corner, To a side, One side | Sides |
| Smooth | through your points, as Rhino's InterpCrv; click the start to close it | |
| Control | pulled by control points, as Rhino's Curve; click the start to close it | Degree |
| Pick | click curves that are in the model; they become the wall, and Undo gives them back | Keep the curve too |
| Rhino | 16 of Rhino's own commands (Conic, Parabola, Hyperbola, Catenary, Spiral, Sketch, Blend, Offset ...), and a box for any other | |

The first eight show the wall itself under the mouse, snap to other walls, and have every setting in the panel. **Rhino** runs Rhino's own
command. While it runs its steps and options are in Rhino's command line, where we can't move them, and the wall comes when the curve is done.
A curve that isn't level is used as it looks from above.

## What a curved wall does
- Drag it and it keeps its shape. Where its ends are on other walls it goes along those, and walls that end on it get longer or shorter.
- Drag a wall it is joined to and its end goes along: it keeps its shape and gets a little larger or smaller.
- Dots: the ends and the middle of an arc, the radius of a circle, the two sizes of an ellipse, the sides of a rectangle with round corners,
  every corner of a line with arcs, the points of a smooth or control point curve.
- Windows and doors slide along it. When a dot makes it longer they keep their place in proportion.
- New walls snap to its faces all the way round, to its ends and middle, and to the center of an arc or circle.

## Limits
- **A bend can be too tight.** The face inside the bend keeps a radius of at least 2". While you draw, the bend turns black and the label says
  what the wall needs there. A click that would make such a wall is refused and the drawing goes on. An edit that would do it goes back.
- **The line can't cross itself**, and a wall can't run into itself.
- **Windows are flat.** On a tight bend their studs lean into the opening. Past 20 degrees from the middle to the side you get a warning with
  the width that fits, past 30 degrees the window is refused. On a wall with a 5' radius that is 3'-4" clean and about 4'-10" at most.
- Brick: at an end that is joined to another wall it is not cut to the corner, and corners beside a curved piece are approximate. It says so.
- A wall that goes up to a sloping roof is filled up to it only when it is straight.
- Drawings leave the light and dark tone off curved faces.
- No distances show beside a curved wall, and it can't be locked to another.
- A room inside curved walls gets a floor with short straight edges, one about every 10 degrees.

## Try it with the mouse
In a new, empty model, in the Top view, with **Osnap** and **SmartTrack** on.

1. `W` Enter. Click **Arc** in the panel. Click two ends, then pull the bend. The wall follows the mouse. Click.
2. Click **Circle**, type `8'` in Radius and Enter, click once. Then empty the box and draw one with two clicks.
3. Click a start with **Lines**, one more point, then click **Smooth**: the first wall is built. Click four points, then on the start.
4. **Smooth** again: make a very sharp turn. The bend turns black and the label says why. Enter is refused, `Ctrl+Z` takes the last point back.
5. **Rectangle**, Corner radius `3'`, two clicks.
6. **Pick**, then click a circle that you drew with Rhino before. `Ctrl+Z` gives it back.
7. **Rhino**, **Conic**: Rhino asks for its points in the command line. When it is done the wall is there and the panel is back. Try **Sketch** and
   **Blend curves** too, and Esc in the middle of one.
8. Esc. Click the circle wall, drag it by its body, then by a dot. Put a window in it (`OP`) and slide it round.
9. Draw a straight wall with `W` that ends on the circle. Drag the circle: that wall follows.
10. Turn the view to Perspective and do 1 and 8 again.

## In the code
- `curves.py`: samples of a curve (`rows`), tight bends, crossings, `check` (raises in `kinds/wall.make_context`, before a part is replaced;
  a line with only straight pieces never gets there).
- `cmd/curvetools.py`: the tools; a `Way` has a prompt for every click and `make(points, values)`. `cmd/drawwall.py`: `WallTools` (settings) and
  `WallLoop` (the loop, Pick, Rhino's commands). A new tool needs a `Tool` and an icon in `design/tokens.json` (and `design_defaults.json`) named in `eto/toolgrid.py`.
- `viewport/curveband.py`: the wall under the mouse. Both faces come from one set of samples, not from two of Rhino's offsets.
- `bending.py`: dots and what each does, `carried` (same shape, other ends). `pushing.Bow`: the body drag. `runs.Move` has `slid`, `ends` and
  `curves` for curved walls; `wallnet.apply` writes them. `runs.Wall.follows` is a curved wall that may move.
- `snaps.Bow`: a curved face to snap to.
- `launch.inside()`: one of Rhino's commands runs inside ours, so its end doesn't end our tool.
- Tests: `tests/offline/test_curve_tools.py`, `test_curved_walls.py`, `test_curved_builds.py`, `test_wall_curves_script.py`; in Rhino
  `tests/test_wall_curves.py` (part of `MCTest`). Pictures: `tests/offline/panel_sheets.py`, `wall_curve_sheets.py`.
