# Walls without a visible curve: the plan
Built as planned; where the code is: `docs/DEVELOPING.md`, "Lines nobody sees".

The wall is what you click, move, stretch, split, copy and delete. Its path (the line it was drawn on) stays in the model, because joins, zones,
rooms and dimensions are measured from it, but it is never drawn and never has to be found or looked after.

## Where the path lives
- It stays the same Rhino object with the same user text, so **every existing model opens and works as it is**. There is nothing to convert.
- It joins the wall's Rhino group. Whatever Rhino does to a clicked wall, it does to the path too.
- It is not drawn (`pathlines.py`: a display conduit that skips those objects). If that ever fails the line shows as it did before, and everything
  still works.
- The lines of windows, doors and curtain walls are treated the same way.
- Opening an older model puts the lines into their groups once, on the first idle moment. No rebuild, no undo step.

## What Rhino's own tools do
| You do | What happens |
|---|---|
| Move, gumball, nudge, Rotate, Align | The path came along. The wall is rebuilt there once, with its windows and its joints. |
| Copy, Alt-drag, Array, Paste | A copied path knows it is a copy (it carries the id of the wall it was). It becomes a wall of its own, with copies of the windows and doors. The copied parts are thrown away and built properly. |
| Mirror | Copied or not, the outside face ends up mirrored too, and doors swap their hinge side. |
| Scale up | The height scales. The thickness stays the wall type's. |
| Anything that tips a wall over | It goes back, and the command line says why. |
| Delete, Cut | The wall, its windows and its path are gone. Its neighbors close up. |
| Undo, Redo | One step. The rebuild after your command is undone and redone together with it. |

The line a wall is made from is used up by it: delete the wall and the line is gone too. `Ctrl+Z` brings both back.

If some of a wall's objects move without its path (the path's layer is locked or off), the path is moved after them. If only a few of its parts
move, nothing happens and the next rebuild puts them back.

## Dragging a wall
Press on a wall and drag. Only its outline is drawn while the mouse moves; there is one rebuild when you let go, and one undo step.
- A wall that touches others moves **sideways, and the walls joined to it follow**, so corners stay closed.
- A wall that stands free moves anywhere.
- In a wall with corners, the piece you press on moves.
- **Dots** on the ends and corners of a selected wall move that point. A corner shared by two walls moves in both.
- The arrows stay: height, base, length, flip.
- Walls made from a solid move with Rhino's own drag. Curved walls did too at first; now see CURVED-WALLS.md.

## Joins and zones
Both are computed from the path, so they need nothing new. Zone steps are stored as distances along the path and are carried over by the same code as
a typed dimension (`wallnet.apply`). Locks between walls hold after every kind of move; a copy starts without locks.

## Undo and safety
Every edit goes through `safe.edit` or `live.Follow`: parts are computed before anything is replaced, and an edit that can't be built is put back.

## Left as it is
Cabinets keep their line. So do floors and roofs with a curved outline and stairs on a curve, because that line is what changes their shape.
With straight sides their handles do that, so their line is unseen like a wall's (`grouping.unseen`).
