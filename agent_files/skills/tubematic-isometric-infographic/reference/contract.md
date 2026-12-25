# Isometric Infographic: field reference

`props.isometric` of the one `IsometricInfographic` scene. Frames are the video's own (the timeline's
word frames); every frame you give sits within 2 frames of a word's start. Tiles: the board is 10 x 10,
x down to the right, y down to the left, (0, 0) at the top corner.

| Field | Holds |
|---|---|
| `title` | 1-22 characters, at the top |
| `readout` | Optional `{"label": 1-12 characters, "unit": up to 4, "steps": [{"value": 0-999999, "at", "red"?}, ...], "cubes"?: {"per": 1 or more, "color"}}` |
| `boards` | 1 to 3 boards |
| `legend` | Optional `{"at", "items": [{"color", "label": 1-12 characters}, ...]}`, 1 to 5 items |
| `customProps` | Optional, at most 6: `{"id", "main": colour, "height": tiles, "solids": [...]}` |

## A board

| Field | Holds |
|---|---|
| `start` | The frame it starts on |
| `areas` | Up to 8 `{"kind", "rect": [x0, y0, x1, y1]}`; kinds `land`, `forest`, `city`, `sand`, `water`, `road`, `plaza`, `field` |
| `props` | 1 to 14 `{"id", "what", "at": [x, y], "color"?, "scale"?: 0.6-1.6, "enter"?: frame}` |
| `routes` | Up to 3 `{"id", "points": [[x, y], ...] (2-8), "color", "at"}` |
| `movers` | Up to 4 `{"route", "what", "color"?, "at", "back"?: true}`. A mover travels 40 frames, and longer on a long route with nothing else due, so it arrives as the next thing happens. It stops at the walls of the prop its route ends at, and leaves there again as the next mover of the same `what` and `color` |
| `pins` | Up to 4 `{"on": prop id, "label", "value"?: 1-8 characters, "unit"?: up to 4, "at", "side"?: "left" or "right"}`. `side` is a wish: a label that would leave the frame or touch another takes the other side. Board 1 needs one with `at` 0 |
| `camera` | Optional: the camera directs itself. Up to 8 `{"at", "focus"?: prop id, "zoom"?: 1-3.5}`, in order. Without `zoom` it takes the size that fits the prop, or 1 with no `focus` |
| `lifts` | Up to 3 `{"prop", "at"}`. It is set down again when the camera goes on |
| `cutaways` | Up to 3 `{"prop", "at", "inside": [1-3 props]}`, on `house`, `office`, `factory`, `warehouse`, `data_centre`, `shop`, `bank`, `hospital`, `school`, `power_plant` |
| `explodes` | Up to 3 `{"prop", "at"}`, on `server_rack`, `container_stack` |

## What the camera does by itself

| When | It shows |
|---|---|
| A board opens | The whole board, then within a second the place its first event is about |
| A pin, a landing of a named prop, a lift | That prop, filling much of the band |
| A cutaway, an explode | The same prop, closer |
| A mover sets off | The mover, followed to the end of its route |
| A route with no mover near it | The whole route |
| The legend, a red readout step on its own | The whole board |
| Nothing for 3.5 s | The whole board, or the place with its surroundings, then in again |

It sets off about 0.6 s before the word, never moves twice within 2 s except to follow a mover, and leaves
2 s after each of your own moves alone. Trees and clouds never draw it.

## Library

- Props: `house`, `office`, `tower_block`, `factory`, `warehouse`, `data_centre`, `server_rack`, `cell_tower`, `dish`, `router`, `phone`, `laptop`, `shop`, `bank`, `hospital`, `school`, `power_plant`, `wind_turbine`, `solar_panel`, `water_tower`, `tank`, `pipe`, `truck`, `van`, `car`, `bus`, `train`, `ship`, `plane`, `crane`, `container_stack`, `conveyor`, `tree`, `cloud`, `person`, `crowd`, `parcel`, `cube`, `coin`, `dam`, `silo`
- Colours: `red`, `gold`, `slate`, `teal`, `green`, `blue`, `cream`, `grey`, `plum`
- Movers that read well: `cube`, `parcel`, `truck`, `van`, `car`, `bus`, `ship`, `plane`, `train`, `person`, `coin`

## Solids (custom props)

| `s` | Fields |
|---|---|
| `box` | `x`, `y`, `z`?, `w`, `d`, `h`, `c`, `layer`? (0-4) |
| `gable` | `x`, `y`, `z`?, `w`, `d`, `h`, `c` (a roof along x) |
| `cyl`, `cone`, `pyr` | `x`, `y`, `z`?, `r`, `h`, `c` |

x and y from -0.8 to 0.8, z from 0 to 3, sizes above 0 up to 1.6, heights up to 3; `c` is `main`, `accent` or
a colour name. List them back to front.
