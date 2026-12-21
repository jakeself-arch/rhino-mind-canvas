# Trying the test version

One version with the new toolbar and panel, cabinets, siding and trim, the house starter, and one-click updates. None of it has run in Rhino yet.
If a step goes wrong, copy what Rhino's command line says, paste it into the chat and go on with the next step.

## Install
1. Open [install_rhino_mind.py](https://github.com/jakeself-arch/rhino-mind-canvas/blob/test-version/tools/install_rhino_mind.py) and press the download
   button at the top right of the file. Your project folder stays as it is.
2. Open Rhino 8. Run `_RunPythonScript` and pick the file in Downloads. It ends with "is installed".
3. Type `MCSetup`. The first line should say that a test version is running, and the toolbar and panel open.

## Let it check itself
4. Open a new, empty model in feet and type `MCTest`. It builds and clears things for a while, then copies a report. Paste that into the
   chat, whatever it says.

## By hand, in another new model
5. **House starter:** type `HS`, Enter, Enter. The file should get feet and inches, layers, levels, dimension styles and named views.
   Ctrl+Z once takes all of it away and Ctrl+Y brings it back. Then `VW` > `Level1` opens the plan to draw in.
6. **Walls:** `W` Enter, click the four corners of a house, close it, draw a wall across, Esc. They should be 9'-1 1/8" tall. Select the
   middle wall, click a distance and type `8' 6`. Ctrl+Z once puts it back.
7. **Openings, floor, roof:** `OP`, then `FL` and `RF` with a click inside the house. `VW` > `SectionA` cuts through it.
8. **Styles:** `WS`, change a layer's thickness. Every wall with that style follows.
9. **Cabinets:** `CB`, click along an inside wall past a window, Enter. Then `CP`, `Type`, `Sink`, click a base cabinet. `CE` on the run and
   change a width.
10. **Shelves:** `CB`, `Run`, `Shelves`, click three points around a corner, Enter.
11. **Siding and trim:** `SD` and click an outside face of a wall with a window, then `TM` on an inside face. Move the window: both follow.
12. **Updates:** `GU` opens the window. It should show the version you run and say that it is the newest.
13. **Your own work:** open a copy of a real model and change one wall.

## Going back
`GU`, **Go back**, restart Rhino. That returns to your project folder as it was.

## The longer lists
[Toolbar and panel](TESTING-UI.md) from step 6, [cabinets](CABINETS.md#first-test-in-rhino) from step 4,
[siding and trim](SIDING-AND-TRIM.md#first-test-in-rhino) from step 3, [house starter](HOUSE.md) from its step 5. Skip their steps about branches.
