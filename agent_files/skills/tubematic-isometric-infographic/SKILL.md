---
name: tubematic-isometric-infographic
description: Author an Isometric Infographic narrated Short as data — one thing's journey across a little isometric board of flat three-tone blocks — lay out 1 to 3 boards (ground areas, props on tiles, routes that draw ahead of movers, label pins, lifts, cutaways, explodes; the camera follows by itself), time them to the narration with a readout and a legend, build a prop of your own from the kit's solids when the library lacks one and look at it with render_style_parts, then write it with write_scene_config, validate and submit it
---

# Tubematic Isometric Infographic authoring skill

**Invoke this skill when:** a video is at `VOICE_READY` and `get_video` says `style.authoring_skill` is
`tubematic-isometric-infographic` (its `visual_style` is `isometric_infographic`). Also take it, on
**Revising**, for a `REVISION_REQUESTED` video at that style. Every other video takes the skill its
`style.authoring_skill` names.

---

## What you are making

A vertical 1080x1920 Short that follows ONE thing on its journey through a system of places: a parcel
from warehouse to door, a request from a phone to a data centre and back, water from a reservoir to a
tap. The world is one floating isometric **board** of 10 x 10 tiles on cream paper, drawn in flat
three-tone blocks: forest, a river, a city of small blocks, and the **props** you place on it (buildings,
vehicles, towers, billboard people). The followed thing travels a **route** that draws itself ahead of
it; buildings drop in with a squash; **pins** name places with a big number; a building **lifts** while
everything else fades back; its upper floors rise and its front walls sink in a **cutaway** that shows what
is inside; a stack **explodes** into its layers. A title and a **readout** (a big number with a
row of small cubes counting it) sit at the top; a **legend** of colours can rise in at the foot to end
the video. The engine fills free land with trees and free city with blocks, so a handful of props make
a full board. Captions sit in a white card under the board.

**The camera directs itself.** It opens on the whole board, sets off for the first place within a second, and
goes to each thing just before its word: a pin, a landing, a lift, a cutaway or an explode, at a size a phone
shows well (closer for what is inside). It follows a mover along its route, and draws back to the whole board
at the legend, at a total with nothing else to show, and when the story rests on one place for long. When it
goes on, a lifted building is set down and the rest gets its colours back. So most videos need no `camera` at
all. What you decide is WHAT happens on each word: an event the narration does not name sends the camera to
the wrong place.

**You write data, never code.** The whole video is one installed scene, `IsometricInfographic`, and
everything about it is its `props.isometric`. You never call `generate_image` or `generate_character`.

The full field reference is `reference/contract.md`; the worked example is
`reference/example-config.json` (narration in `reference/example-timeline.json`). Read all three before
you write.

## Rules the tools enforce

`write_scene_config` refuses an Isometric Infographic config that breaks any of these, and says which
board and which field:

- A title of 1 to 22 characters. 1 to 3 boards; the first starts at frame 0, every other on a word, each
  lasting at least 2 s (a new board is a hard cut: use it only when the place changes).
- Every frame you give is inside its board and within 2 frames of a word's start. Frame 0 needs no word.
- Board 1 has a pin with `at` 0, on a prop with no `enter`: the opening frame names the place the first
  sentence is about. A pin, a lift, a cutaway, an explode and a route given frame 0 are drawn finished on
  the first frame (anything later builds from nothing on its word).
- A board holds up to 8 areas, 1 to 14 props, up to 3 routes of 2 to 8 points, up to 4 movers, up to 4
  pins, up to 8 camera moves and up to 3 lifts, cutaways and explodes each.
- Props stand on the board (`at` from 0.4 to 9.6) with all of their footprint at their `scale` on it, and
  do not stand on each other's ground (big buildings need more room: a `warehouse` and a `data_centre`
  sit about 1.2 tiles apart, two houses 0.6); each has an id of its own. Routes stay on the board.
- A mover sets off no earlier than its route starts to draw, `back` or not: the line leads every move.
- A pin names a prop of its board and builds no earlier than that prop lands: a label of 1 to 12
  characters, a value of 1 to 8, a unit of up to 4.
- A camera move goes to a prop (`focus`) or the whole board, at a zoom from 1 to 3.5, in order.
- A cutaway opens a building that has an inside (`house`, `office`, `factory`, `warehouse`, `data_centre`, `shop`, `bank`, `hospital`, `school`, `power_plant`), with 1 to 3 props shown inside; an
  explode separates a stack (`server_rack`, `container_stack`). Lifts, cutaways and explodes start no
  earlier than their prop lands, each list in time order.
- The readout has 1 to 8 steps in order, red at most once; its cubes count one per `per` units (`per`
  1 or more), at most 12.
- A board's last change has finished at least 20 frames before the board ends (a route draws for 20
  frames, a mover travels at least 40, a pin builds 18, a glide 24, a lift 14, a cutaway or an explode 16), and
  the readout (which rolls for 18 frames) and the legend (which rises for 12) have finished 20 frames
  before the video ends.
- The legend has 1 to 5 entries of 1 to 12 characters and must fit the frame.
- Nothing may sit still for more than 4 seconds. Within every 4-second stretch, on a word, something of the
  story that a viewer sees must change: a route, a mover, a pin, a lift, a cutaway, an explode, a prop landing, a
  camera move, a readout step or the legend. These do not count, and the refusal names each one it skipped:
  - a landing of a prop nothing else on the board names (a tree, a parked car: scenery). A prop is named by a
    pin, a lift, a cutaway, an explode, a camera `focus`, or a route that ends at it;
  - a landing, a lift, a cutaway or an explode on a prop that stands behind a taller one;
  - a camera move to the view your last one left (`zoom` 1 when no move of yours has gone in), or a zoom
    that changes by less than 0.2 on the same place;
  - a lift, a cutaway or an explode given again to the prop that has it, and a readout step that changes
    neither the number nor its colour;
  - the drift, the clouds, things already moving, and the moves the camera makes by itself.
- Your own props: at most 6 in `customProps`, each at most 16 solids.

## Step 0 — read

`get_video(video_id)` for the style block (`style.extra` holds the props, colours, area kinds, rooms,
stacks and solids), `get_timeline(video_id)` for the words, the segments, their `beat`, `role` and
`insert`.

## Step 1 — lay out the board

Draw the board as a map of the journey: tile x runs down to the right on screen, y down to the left,
(0, 0) is the top corner and (10, 10) the bottom. Put the start near the top, the end near the bottom
corner, and the stations in between, so the route crosses the board. Cover the ground with areas
(`land`, `forest`, `city`, `sand`, `water`, `road`, `plaza`, `field`): `forest` and `land` fill with trees, `city` with blocks, `water` ripples, `road` gets
lane marks. Give each meaning one colour (`red`, `gold`, `slate`, `teal`, `green`, `blue`, `cream`, `grey`, `plum`) and keep it: the followed thing and its
route in `red`, say.

## Step 2 — props, routes and movers

Props come from the library: `house`, `office`, `tower_block`, `factory`, `warehouse`, `data_centre`, `server_rack`, `cell_tower`, `dish`, `router`, `phone`, `laptop`, `shop`, `bank`, `hospital`, `school`, `power_plant`, `wind_turbine`, `solar_panel`, `water_tower`, `tank`, `pipe`, `truck`, `van`, `car`, `bus`, `train`, `ship`, `plane`, `crane`, `container_stack`, `conveyor`, `tree`, `cloud`, `person`, `crowd`, `parcel`, `cube`, `coin`, `dam`, `silo`. Good movers: `cube`, `parcel`, `truck`, `van`, `car`, `bus`, `ship`, `plane`, `train`, `person`, `coin`. A prop with `enter` drops
in on its word; without it, it stands there from the board's start. A route's `points` are tiles along
roads and across the board; it draws ahead on its `at`, and its mover sets off on its own word (`back`
sends it home along the same line).

When the library lacks a thing, build it from the kit's solids (`box`, `cyl`, `cone`, `pyr`, `gable`) in `customProps`:
`{"id": "kiosk", "main": "teal", "height": 0.9, "solids": [...]}`, each solid in the prop's own footprint
(x and y from -0.8 to 0.8 including half its width and depth, or its radius; z up from 0), back to front, coloured `main`, `accent` or a palette name. A box
takes `w`, `d`, `h` (and `layer` 0 to 4 if it is a stack's layer); a gable roof `w`, `d`, `h`; a cylinder,
a cone and a pyramid `r`, `h`. Then look at it: `render_style_parts(video_id)` (after
`write_scene_config`) draws your props on a patch of board beside a house.

## Step 3 — pins, the camera and the readout

- Pin a place when the narration names it, with its number when there is one.
- Lift the stage the narration is at, cut a building away when it says what happens inside, and explode a stack
  when it names its layers. A cutaway's one to three things stand on the ground floor, large: choose what the
  sentence names (a `server_rack`, a `parcel`), never a filler.
- Leave the camera alone unless the narration needs a place that nothing happens at. Then write
  `{"at", "focus"}` on its word and leave `zoom` out: the camera takes the size that fits. Your own move is played
  at its frame and held for two seconds, over whatever the camera would have done. `{"at", "zoom": 1}` draws back
  to the whole board where the sentence is about all of it.
- Never fill a quiet stretch with a tree, a repeated lift or a camera move that goes nowhere. Ask what the
  sentence says there and show that: the place it names gets a pin, the thing it hands over sets off along a
  route, the number it gives goes on the readout. If the sentence has nothing to show, the script is the problem:
  say so in the handback.
- The readout counts the running number the narration says aloud (hours, kilometres, milliseconds); put
  its last step in red when it is the total.

## Step 4 — captions

Leave `subtitles` out of the config. The style fills in its own caption look (the `card`); any key you
set overrides it.

## The opening and the beats

`get_timeline` gives each segment a `beat` and a `role`, and the result a `first_frame` (the formula's
line on what the first frame shows, `""` when the video has no formula). The first segment's role is
`opening`. A `turn` or `reopen` segment needs a visible change on its first word, the `payoff` segment
the video's strongest picture, and a segment with role `""` only its own brief. `get_video`'s
`style.picture` says how this style does each; in short:

- Opening: the board is on screen from frame 0 with the first sentence's place standing on it, named by a
  pin with `at` 0. The frame judges see frame 0 beside the first sentence, so a route or a lift that only
  starts there is not enough: give it `at` 0 too when the first words need it.
- Turn or re-opening: a building dropping in, a cutaway, a route drawing or a pin on its first word, at the place the
  sentence turns to: the camera goes there with it.
- Payoff: the stage the answer lives in lifted, with its pin and the readout.
- Ending: the legend rising in, for which the camera draws back to the whole board.

`validate_job` returns a warning (advisory, never blocking) when a `turn`, `reopen` or `payoff` segment
has nothing new within about 0.4 s of its first word. Fix what is a real miss; say in the handback why
any warning stands.

## Inserts

If `get_timeline` shows a segment whose `insert` is not `""`, invoke the **tubematic-inserts** skill
and follow it: it places one insert inside each marked segment and has its data written with the
insert style's skill. This style pushes into and out of an insert. The board is hidden while an insert
plays, so inside each insert's window nothing on the board, the readout or the legend changes. Start
the next board on the window's end (its last frame + 1), or let the board from before the insert carry
on. The "never still" rule does not count a window. With no marked segment and no custom scene, write no `inserts`.

**A custom scene.** When a segment's `visual` brief starts with `custom scene:`, or a middle beat says something
this style's parts cannot draw, write that picture as a scene of your own and place it like an insert: the
**tubematic-inserts** skill, section *A custom scene*. It is drawn in `get_video`'s `style.custom_scene` colours
and lettering, a video takes at most two, and what this section says about the time under an insert holds for it.

## Step 5 — write, validate, submit

1. `write_scene_config(video_id, config)` with `totalFrames` from the timeline, `"canvas": "light"` (or
   leave it out), the one scene and any `inserts`. Fix every problem it reports.
2. `validate_job(video_id)`: fix its errors, then read its `warnings`. The text audit measures the pins,
   the title and the readout in a browser; an overlap is a measurement, so shorten a pin's text or move
   its prop.
3. **Look before you submit.** Call `preview_frames(video_id, frames)`, as the **tubematic-scene-config** skill's
   *Look before you submit* step says: frame 0, the first words of the turn and the payoff, each cutaway once it is open, the middle of each mover's trip, and
   the way in and out of any insert. Check that the camera is on what the words name. Fix what you see and look again. `submit_render` refuses with `preview_not_taken` until the current config
   has been looked at, and a config rewritten after the look needs a new look.
4. **Have it judged.** Call `judge_frames(video_id)`. It draws stills across the video and returns `judge_prompt`. It
   also measures how long the picture stays the same: over 4 s, or 3 s at the opening, fails the round.
   Start a fresh subagent whose whole prompt is that text, verbatim: it reads the stills and records its own answers.
   Call `judge_frames` again and do the same for the next judge, until the status is PASS or FAIL. Two judges must
   agree, and you never answer the prompt or record a judge's answers yourself (the tool's `how` says what to do when
   your agent has no subagents). On FAIL, fix each finding, look again, and judge again. `submit_render` refuses
   with `judge_not_passed` until the judges pass the video as it is now. After three failed rounds it queues the
   video for a person to see.
5. Before submit_render: check the opening, the turn and the payoff against the narration once more
   (every number on a pin or the readout matches what is said).
6. `submit_render(video_id)`.

In the handback, say what the followed thing is, its stations, which props you built yourself, and any
warning you left and why.

## Revising

Read the comments on `get_video`. A comment about the board, a pin, a route or the timing is fixed in
`props.isometric`; a comment about a prop you built is fixed in its `customProps` entry (look at it again
with `render_style_parts`). Then write, validate and submit again as above. Never change the video's
style. If the voice was redone, the word frames have changed: re-time every board and every event from
the new timeline.
