# The October code, ranked

A review of everything built in October against the cabinet tool, which is the standard for how a tool should be
built and feel. The list is in the order the work should be done: what you would notice most comes first.

Checked at 0.2.0-test.12. The times are real Rhino times from the test runs in October and December. Nothing here
changes a model that is already drawn: every rebuild has to give the same assembly, and a test holds it to that.

**Where it stands**: 1 to 4 are done. The 100 recorded assemblies are made of the same solids as before. The list
below is the review as it was written. What came of it:

| | Before | Now |
|---|---|---|
| Objects in the 26 recorded roofs | 4,832 | 2,025 |
| in the 28 floors | 1,038 | 504 |
| in the 30 curtain walls | 7,320 | 2,576 (a straight 20 foot one: 282, now 83) |
| Trims to make the curtain walls | 1,130 | 0 |
| Handles on a floor, a roof, a stair, a curtain wall | 1, 3, 0, 2 | every edge, end, leg, grid line and size |
| Under the mouse while you draw | an outline, nothing, a band | the roof's planes, every tread, every pane |

A change that can't be built leaves the assembly as it was, for all four, from the panel, the handles and the edit
commands (`commit.py`). In Rhino: `tests/test_older_tools.py`, part of `MCTest`.

4 is done too: a new style, a match or a setting that can't be built puts the old settings back, for walls as well
(`engine._become`, `tests/offline/test_failed_edits.py`).

Of 6, the option loops went to the panel and a block is looked up in one place (`docutil.find_block`). The three ways to
cut a polygon stay: brick and curtain walls name their blocks after the points they get, so sharing one would give every
block in an existing model a new name and change nothing you can see. 5 is on hold and 7 is for later, as written below.

**First run in Rhino** (0.2.0-test.19): roofs, stairs, curtain walls and 27 of 28 floors matched their records. What it found:

- A metal deck on an outline without right angles was trimmed with a Boolean, which failed there, so it became plain slabs. Decks
  are now built from their faces on any outline.
- **One change to what is built**: a metal deck on an outline that isn't a rectangle got 1" of its 2-1/2" concrete topping, since
  October. The record had that mistake in it. It gets all of its topping now, in an existing model at its next rebuild.
- The outlines of floors and roofs showed in orange at door sills. Those lines and the lines of stairs are hidden now, like a
  wall's, and go when it is deleted. A curved one still shows, because it is what changes the shape (`grouping.unseen`).

## What makes the cabinets feel good

1. The preview is the real thing. The layout is solved in about a millisecond, so every cabinet is on screen under
   the mouse before you click.
2. You change it by dragging it. Every size that matters has a handle.
3. A change is checked before anything is touched, and a failed one puts the model back.
4. A cabinet is a few objects, so views turn fast.
5. When a piece can't be built, it says which one.
6. It has tests that run without Rhino.

## The short version

The October tools build fast. A floor takes 0.01 to 0.09 s, a roof 0.08 to 0.15 s, a straight curtain wall 0.08 s.
What they lack is points 1, 2, 4 and 5 above, and roofs, floors and curtain walls have no tests outside Rhino.

| | Area | What you would notice | Needs |
|---|---|---|---|
| 1 | Roofs and floors | Reshape them by dragging an edge. See the real roof before you click | Rebuild of drawing and editing, cleanup of the build |
| 2 | Stairs | See every tread while you draw. Handles on a finished stair | Rebuild of drawing and editing |
| 3 | Curtain walls | Lighter models, faster curves, the grid on screen while you draw | Rebuild of the build step |
| 4 | Failed edits | A failed change never leaves new settings on an old model | Cleanup, partly after the wall work |
| 5 | Drawings | A sheet set that updates in about a second | Rebuild of one step, on hold |
| 6 | Shared parts | Nothing directly. Fewer bugs later | Cleanup, after the wall work |
| 7 | Massing solids | Little | Cleanup later |
| 8 | The rest | Nothing | Leave alone |

## 1. Roofs and floors

Files: `roofs/`, `floors/`, `kinds/roof.py`, `kinds/floor.py`, `cmd/drawarea.py`, `viewport/shapes.py`.

**What's wrong**

- The only way to change the shape of a floor or roof is to edit its driver curve. Those curves are going away, so
  the edges and corners need handles of their own.
- A floor has one handle (elevation). A roof has three (plate height, overhang, pitch). There is none for the shape,
  the ridge direction or the rake.
- While you place a roof you see its flat outline. The ridge, pitch and overhang only show up after the click.
- Each rebuild makes the solid for every rafter, joist and shingle course again, then finds that the block is already
  in the model. The cabinets look first.
- A piece that can't be built is left out without a word: rafters, slabs, trim and strips of an odd-shaped roof.
- A shingled roof has a separate object for each course, about 72 a side on a large one. A gable with an attic is
  249 objects.

**What stays**: the framing layout (`floors/joists.py`) and the roof planes (`roofs/shape.py`). Both are plain, short
and right.

**A limit worth knowing**: a gable over an L-shaped plan gets one ridge across the whole box. Real cross gables and
hips would be new work and aren't part of this.

## 2. Stairs

Files: `cmd/stair.py`, `cmd/editstair.py`, `kinds/stair.py`, `stairs/build.py`, `viewport/shapes.py`.

**What's wrong**

- There is no preview at all. You pick a curve, then click the bottom, the side and the landings without seeing a
  stair. The layout behind it takes 0.1 ms, so the whole stair can follow the mouse.
- A finished stair has no outline under the mouse and no handles. It is the only tool without them.
- It starts from a curve you have already drawn. Every other tool lets you draw it in place.

**What stays**: the layout (`stairs/plan.py`) and the solids (`stairs/build.py`). The layout has good tests.

## 3. Curtain walls

Files: `curtainwall/build.py`, `kinds/curtainwall.py`, `viewport/shapes.py`.

**What's wrong**

- A 20 foot curtain wall is 280 to 420 separate objects. A whole L-shaped kitchen is 64. The number of objects is what
  slows a view down: the light brick work cut a picture from 205 to 36 ms by going from 14,455 objects to 28.
- Curved ones take 0.40 to 0.47 s, five times as long as straight ones. Each angled member is made too long and then
  trimmed twice. It can be made at its true shape directly.
- That trim can keep the wrong side. The roofs already guard against it and the curtain wall doesn't.
- While you draw, you see a band with no grid. A finished one has two handles, and none on the grid lines.

**What stays**: the grid editor (`curtainwall/gridedit.py`, `eto/cwgrid.py`), the sections and the settings. The
editor is tested and is the best October tool.

## 4. Failed edits

Files: `engine.py`, `cmd/editroof.py`, `cmd/editfloor.py`, `cmd/editcurtainwall.py`, `cmd/editstair.py`.

The panel and the handles put the model back when a change fails. The older edit commands don't: they save the new
settings first and build after, so a failure leaves new settings on old geometry. Those commands are moving to the
panel, which fixes most of it. The rest is in `engine.py` and waits for the wall work.

## 5. Drawings

Files: `drawing/hld.py`, `drawing/pipeline.py`.

Making the sheet set takes 9.7 s, and 7.0 s of that is hidden lines, one drawing at a time. Laying the drawings side
by side and doing them once took 0.6 s in a trial, with 7 of 9 identical. That trial belongs to the drawing set work
and waits for a decision there. The cutting, shading and stipple code is fine.

## 6. Shared parts

Files: `engine.py`, `meta.py`, `joins/`, `hgeo.py`, `geo.py`.

- Cutting a polygon by a line, mitering and slab building are each written three or more times.
- Looking up a block before building it is written three ways. It should be one helper.
- The option loops in the floor, roof, curtain wall and stair commands are copies of each other. The panel replaces
  them.

This waits until the wall, window and door work is in, because both would change the same files.

## 7. Massing solids

Files: `masses.py`, `wallmasses.py`, `dress.py`.

They work and are carefully written, but they are long (about 1,900 lines) and are only tested inside Rhino. They
move the driver curves around, so they should be looked at again once the walls are edited directly.

## 8. Leave alone

People and trees (`entourage/`), the assembly editor and its section view, the assembly layers (`laylink.py`), the
sample preview (`preview.py`), schedules, and the drawing styles. They do their job, and most have tests.

## How each rebuild is kept safe

1. `tests/offline/` gets a record of what each roof, floor, curtain wall and stair is made of today: the number,
   length and area of every kind of piece, and which material fills thousands of points in it.
2. The rebuild has to match that record. Where it is meant to differ, the test says how and why.
3. MCTest gets the older Rhino tests for these tools, which it doesn't run today.
