# Editing things directly

Click a thing and it is selected. Drag it and it moves. Nothing else has to be found or managed: the lines that walls, windows and doors are
measured from are still in the model, but they are not shown.

## Walls
- **Click** a wall and it is selected, whole.
- **Drag** it. It goes sideways and the walls joined to it follow, so corners stay closed. A light outline shows where it will be, with the clear
  distance to the next wall on both sides. The rebuild comes once, when you let go. `Ctrl+Z` once puts it back.
- A wall that touches nothing goes anywhere you drag it. In a wall with corners, the piece you press on moves.
- **Dots** are its ends and corners. Drag one to make the wall longer, turn it or change its shape. A corner of two walls moves in both. On a
  curved wall the dots bend it (CURVED-WALLS.md).
- It stops at whole inches (hold **Shift** for 1/8" and nothing catches). It catches right angles, other walls' ends and lines, and faces that line up.
- The arrows still change height, base, length and side. Typed distances and locks work as before.
- **Rhino's own tools** work on it: Move, gumball, Rotate, Copy, Alt-drag, Array, Mirror, Scale (up changes its height), Cut, Paste, Delete. These
  move just that wall; the ones beside it are fitted to it again. Copies bring their windows and doors. Mirrored walls keep their
  outside outside.
- Delete a wall and it is gone, windows and all. `Ctrl+Z` once brings it back.
- `W` on a line you drew uses that line up: it becomes the wall.

A curved wall keeps its shape when you drag it, and the walls joined to it follow. Curtain walls and walls made from a solid have no drag of their own: click them, then drag them the Rhino way.
Floors, roofs, stairs and cabinets keep the line they were drawn on. If you move one by clicking it, its line now comes along.

## Windows and doors
- **Click** one and just that one is selected: its frame, glass, trim and the brick around it. From above, click where it stands in the wall.
- **Drag** it along its wall. An outline follows with the clear distance on both sides. The wall rebuilds once, when you let go. `Ctrl+Z` once puts
  it back.
- It stops at whole inches (hold **Shift** for 1/8"), sits in the middle when it is close to it, and stops at a crossing wall or beside another window.
  Keep dragging and it goes on past them.
- The arrows still change its width, height and sill.
- Rhino's own Move, Copy, Mirror, gumball, arrow keys and Delete work on it too. Moved into another wall it belongs to that wall. A door
  mirrored on its own changes its hinge or its swing. Moved somewhere it can't go, it returns to its place and the command line says so.

With **Shift** or **Ctrl** held, over the gumball, or with several things selected, the mouse is Rhino's own.

Older models open as they are. On opening, their windows come loose from the wall and the lines go out of sight. Nothing is rebuilt.

## Good to know
- `Hide` or `Lock` on a wall leaves its windows showing, because they are things of their own. Select them too, or use layers.
- Live update has to be on (`MCSetup` turns it on, `MCLive` switches it).

## Test it in Rhino
`MCTest` runs the automatic part (`tests/test_direct.py`). By hand, about ten minutes, in a new model after `MCSetup`:

1. `W`, draw a 24' x 16' room of four walls, Esc. Draw a partition across it. `OP`, place two windows and a door, Esc. No orange or blue lines
   should show anywhere.
2. In Perspective click a window. Only the window should turn yellow. Drag it along the wall, let go, then `Ctrl+Z` once.
3. Drag a window at the other one. It should stop beside it, and jump past it when you go on. In Top, drag one from the middle of its place.
4. Click a wall away from the windows. All of it should turn yellow, with arrows and a dot at each end.
5. Drag the partition. The outline should follow without a delay. Let go, then `Ctrl+Z` once and `Ctrl+Y` once. Drag it again while it is
   selected: the same outline, and one undo.
6. Drag an outside wall outward. The two walls beside it and the partition should follow.
7. Drag the dot at a corner of the room. Both walls should follow.
8. Turn the gumball on, click the partition and pull an arrow. It should move and stay selected. Alt-drag the arrow to copy it. One `Ctrl+Z` each.
9. `Copy` an outside wall with windows a few feet away. The copy should have its windows. `Mirror` it: the outside face should end up mirrored.
10. Click a wall and press Delete. Its neighbors should close up. `Ctrl+Z` once.
11. Double-click a wall: the panel should come up as before.
12. Open **a copy** of a model from before this version. The orange lines should be gone. Click and drag a wall and a window in it.
