# Trying the test version

One version with the new toolbar and panel, cabinets, siding and trim, and one-click updates. None of it has run in Rhino yet.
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
5. **Walls:** `W` Enter, click the four corners of a house, close it, draw a wall across, Esc. Select the middle wall, click a distance and
   type `8' 6`. Ctrl+Z once puts it back.
6. **Openings, floor, roof:** `OP`, then `FL` and `RF` with a click inside the house.
7. **Styles:** `WS`, change a layer's thickness. Every wall with that style follows.
8. **Cabinets:** `CB`, click along an inside wall past a window, Enter. Then `CP`, `Type`, `Sink`, click a base cabinet. `CE` on the run and
   change a width.
9. **Shelves:** `CB`, `Run`, `Shelves`, click three points around a corner, Enter.
10. **Siding and trim:** `SD` and click an outside face of a wall with a window, then `TM` on an inside face. Move the window: both follow.
11. **Updates:** `GU` opens the window. It should show the version you run and say that it is the newest.
12. **Your own work:** open a copy of a real model and change one wall.

## Going back
`GU`, **Go back**, restart Rhino. That returns to your project folder as it was.

## The longer lists
[Toolbar and panel](TESTING-UI.md) from step 6, [cabinets](CABINETS.md#first-test-in-rhino) from step 4,
[siding and trim](SIDING-AND-TRIM.md#first-test-in-rhino) from step 3. Skip their steps about branches.
