# Snapping while you draw

Walls, curtain walls, the corners of floors and roofs, the side of a stair and cabinets all pick points the same way:

- **On a wall:** its corners and ends, its faces, and the line it was drawn on. Walls right under the level you draw on count too.
- **On a point you clicked before** in the same wall, also with Osnap off. A click on the start closes it.
- **In line:** with every point you clicked before, straight on from the last piece or square to it, and with a wall corner the mouse
  rested on for a moment. A dotted line shows what you are in line with. Where it meets a wall face, the point stops there.

A small mark shows where a click goes and a label says why: a square is a corner, a cross is where two lines meet, a diamond lies on
a face, a plus is in line.

## It follows Rhino's own switches
| Rhino | Here |
| --- | --- |
| Osnap off | Walls are left alone. Points clicked before still count. Hold Alt to turn it around |
| SmartTrack off | No dotted lines. SmartTrack's own **Smart ortho** switch doesn't matter: the square lines are always there with it on |
| Mid, Perp ticked in Osnap | Also middles of wall faces, and square onto a wall at an angle |
| Ortho, or Shift | The piece goes straight, at Rhino's own Ortho angle, and stops at a face or level with a corner |
| A number typed | The piece is exactly that long. It goes straight when you are close to straight |
| Coordinates typed, like `30,20` | Exactly there, wherever the mouse is |
| Tab | The direction is held, and stops at a face |
| Osnap radius, SmartTrack delay and number of points | The same numbers |

Rhino's own snaps stay on for site lines, plans and everything else. Next to a wall its plan wins over the studs and boards Rhino
finds in it. When Osnap or SmartTrack is off, a label at the mouse says so before the first click.

## How it works
`mindcanvas/snaps.py` finds the place, in plan and in inches, without Rhino. `mindcanvas/cmd/snapping.py` gives it the mouse and
Rhino's settings and draws the marks. A tool needs two lines around its `GetPoint`:

```python
snap = snapping.Snapper(doc, lib)           # once for each thing that is drawn
...
snap.attach(gp, band, points)               # instead of adding the preview's handlers and a Constrain
res = gp.Get()
p = snap.point(gp)                          # instead of gp.Point()
```

- The places come from the walls' plan (`wallnet.net`), so it doesn't matter whether the lines they were drawn on are visible.
- A tool must not call `gp.Constrain(plane)` itself. With a constraint of its own Rhino drops its built-in ones, and a new
  `GetPoint` knows nothing of the points before it unless it is told. That is what was missing.
- When something in it fails, it says so once and Rhino's own point counts.
- Curved walls offer their faces all the way round, their ends and middle, and the center of an arc or circle. Windows and doors offer nothing yet.
- Tests: `tests/offline/test_snaps.py`, `tests/offline/test_snapping.py` (a scripted mouse), `tests/test_snapping.py` (in Rhino, part of `MCTest`).

## Try it with the mouse
Turn on **Osnap** and **SmartTrack** at the bottom of Rhino, in a top view of a new model.

1. `W` Enter. Click a start, then a second point to the right. Before the third click, bring the mouse back over the start: a dotted
   line comes up from it. Click there, then on the start. The room closes and its corners are square.
2. `W` again. Hold the mouse near the end of one of those walls. A small square jumps to the corner. Click, and the wall starts exactly there.
3. Go to the wall across until a cross and "Wall face, in line" show. Click, Enter. The new wall is square and ends on the face.
4. Start another wall somewhere free. Rest the mouse on a corner for half a second, move away from it to the side: you stay in line with it.
5. With Ortho on, draw one piece to the right: it is level. Turn Ortho off and hold Shift for the next piece: the same.
6. Rest the mouse in the view and type `30,0` Enter, then `30,20` Enter. The wall ends exactly at 30,20.
7. Click a start, type `12`, Enter, and aim roughly right. The wall is 12' long and straight.
8. Turn Osnap off. The walls no longer pull, your own points still do.
9. Do steps 2 and 3 in the Perspective view.
10. In a big model: does the wall under the mouse stay as smooth as the cabinets?
