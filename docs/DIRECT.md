# Editing things directly

Click a thing and it is selected. Drag it and it moves. Nothing else has to be found or managed.

## Windows and doors
- **Click** one and just that one is selected: its frame, glass, trim and the brick around it. From above, click where it stands in the wall.
- **Drag** it along its wall. An outline follows with the clear distance on both sides. The wall rebuilds once, when you let go. `Ctrl+Z` once puts
  it back.
- It stops at whole inches (hold **Shift** for 1/8"), sits in the middle when it is close to it, and stops at a crossing wall or beside another window.
  Keep dragging and it goes on past them.
- The arrows still change its width, height and sill.
- Rhino's own Move, gumball, arrow keys and Delete work on it too. Moved somewhere it can't go, it returns to its place and the command line says so.
- With **Shift** or **Ctrl** held, over the gumball, or with several things selected, the mouse is Rhino's own.

Older models: when one is opened, its windows and doors come loose from the wall's group by themselves. Nothing is rebuilt.

## Test it in Rhino
`MCTest` runs the automatic part (`tests/test_direct.py`). By hand, about five minutes, in a new model after `MCSetup`:

1. `W`, draw a 24' wall, Esc. `OP`, place two windows and a door, Esc.
2. In Perspective click a window. Only the window should turn yellow, with its arrows and its two distances.
3. Press on the window and drag it along the wall. The outline should follow without a delay. Let go, then `Ctrl+Z` once.
4. Do the same with a window that isn't selected, and with the door.
5. Drag a window at the other one. It should stop beside it, and jump past it when you go on.
6. In Top, click in the middle of a window's place in the wall, then drag it.
7. Turn the gumball on, click a window and pull its red arrow. The window should follow the wall and stay selected.
8. Click a window and press Delete. The wall should close. `Ctrl+Z` brings it back.
9. Open **a copy** of a model from before this version and click a window in it.
