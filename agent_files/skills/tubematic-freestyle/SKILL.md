---
name: tubematic-freestyle
description: Draw a voiced Freestyle video from nothing for its topic (get_video's style.authoring_skill names this skill) — no visual style is looked at and none limits it. Plan the picture on the narration's words and the video's idea, write the scenes as React code, look, fix, and hand back for the judges, who check the pictures against the narration and the idea
---

# Tubematic Freestyle skill

**Invoke this skill when:** a video is at `VOICE_READY`, or its scenes are being revised, and
`get_video(video_id).style.authoring_skill` is `tubematic-freestyle`.

This video has no style, so you draw it. There is no house look, no list of parts and no scene count. One
picture that changes for a minute or forty cuts, flat shapes or (when the video allows it, see *3D*) a 3D
scene, quiet or loud: decide it for this topic. Put yourself in the place of a stranger scrolling past. Would they stop, stay, and tell a
friend what they saw?

Look at no visual style for it. Do not read another style's skill, copy a template's layout, or reach for
a style's parts: this video is not held to any of them, and none of them was built for its topic.

`get_video`'s `idea` holds the plan: the `opening`, `middle` and `payoff` pictures, written before the
script. Draw them. The judges are given the idea and answer whether each of the three is on screen, so a
picture left out, or shrunk to a word or a symbol of itself, fails the video. If you now see a picture that
shows the same thing better, draw the better one: it counts. When `idea` is `null` (a video from before
ideas were recorded), plan from the script alone.

## Two things hold the video together

A style used to keep a video's pictures on one track. Here only these do:

1. **Every picture shows what is being said.** While the narrator names a thing, that thing is on screen,
   doing what the sentence says. Never a title, an icon, a word in a box or a decorative background where
   the subject should be. Read each sentence and ask what a viewer would point at.
2. **The whole video shows its subject.** A thing the narration keeps returning to is seen, again and
   again, as itself. If you could swap the narration for another script and the pictures would still fit,
   they are the wrong pictures.

## What the machine needs

- `get_timeline(video_id, include_words=true)` gives `total_frames` (30 a second), the segments with their
  `role`, and every word with its `startFrame`. Time what happens to the words that name it.
- Write each scene with `write_scene_file(video_id, scene_name, tsx)`: one React component, default export,
  props `{durationInFrames, words, ...yours}`, 1080 by 1920. Then `write_scene_config(video_id, config)`:

  ```json
  {"totalFrames": 1650, "fps": 30, "canvas": "dark", "subtitles": {"maxWords": 4, "background": "shadow"},
   "scenes": [{"type": "generated", "src": "<the src write_scene_file returned>", "startFrame": 0, "durationInFrames": 1650}],
   "sfx": []}
  ```

  The scenes cover every frame with no gap. An entry may carry `"props": {...}`, which its component receives, so
  one file can draw several entries. What several scenes share (a figure, a ground, a palette) goes in a file of its
  own, written with `write_scene_file` and imported as `./Name`. `canvas` (`dark` or `light`) is the ground under the scenes and
  sets the captions' colour; it is chosen once. Paint your own ground over it.
- A frame depends on `useCurrentFrame()` alone: frames are drawn out of order and in parallel. No CSS
  animation, timers, `Math.random`, `useFrame` or network. For randomness use `random("seed")` from `remotion`.
- You may import `remotion`, `@remotion/paths`, `@remotion/shapes`, `@remotion/noise` and
  `@remotion/google-fonts/<Name>` (call `loadFont("normal", {weights: [...], subsets: ["latin"]})` at module level).
  The 3D stage and `three` only when the video allows 3D (see *3D*).
- The renderer draws the captions over your scenes, word by word, centred at 0.78 of the height. Choose their look
  with `subtitles` (`position`, `fontFamily`, `fontSize`, `color`, `uppercase`, `maxWords` 1 to 7, `background`: `pill`,
  `shadow`, `outline`, `none`). Never draw the narration yourself, and keep what matters out from under them.
- Phone buttons cover the bottom 170 px and the right edge. Keep words inside x 60 to 1020 and y 150 to 1750, and out
  of the top right corner (x above 900, y below 220), where the watermark sits. Pictures may run to every edge.
- A Freestyle video takes no insert scenes: every beat is a scene of your own. When `get_video`'s `mascot` is set,
  the config needs its cue track: the **tubematic-scene-config** skill, section *Mascot* (read that section alone).
- Whether a scene may be 3D is the video's own setting: read `get_video`'s `three_d` and the section *3D* below.
- Everything is drawn in code. Use `generate_image` only for a real, named thing the viewer must see as it
  looks, open it with `read_image` before you use it, and show it with
  `import ImageFX from "../../installed/ImageFX"`.
- Numbers, names, dates and labels on screen say what the narration says and nothing more. A chart is drawn to scale
  from figures in the script. When you have no figure, draw no chart.

## 3D

`get_video`'s `three_d.allowed` says whether this video may be drawn in 3D. A person decides that at the topic with the
**Allow 3D** switch, which needs a renderer with a working GPU. You never set it and you never ask for it.

**When `three_d.allowed` is `false`, draw every scene in 2D.** `three_d.reason` says why: the switch is off, or it is on
and no renderer's GPU is working now. `write_scene_file` refuses a file that imports the installed `Stage3D`, `three`,
`@remotion/three`, `@react-three/fiber` or `postprocessing`. The video is not waiting for a GPU: a 2D video is what is
wanted now. Depth can still be drawn flat, with perspective, overlap, parallax and shading.

**When `three_d.allowed` is `true`, this is a 3D video.** The person who turned the switch on wants a video that looks
filmed: a place with depth and light, and a camera that moves through it. Read `reference/3d.md` in this skill's folder
before you plan a picture, and work the way it describes. What it comes to:

- **Decide once, for the whole video.** Every scene stands on the 3D stage (`Stage3D`, which the reference documents).
  A video that cuts between a rendered place and flat diagrams looks like two videos, and the flat ones are what a
  viewer remembers. What is flat by nature (a figure, a chart, a label, a document) goes into the place: built as a
  thing that stands in it, or as text over it that follows the thing it names.
- **Plan a shot list.** For each stretch of narration: where the camera stands, what it looks at, how it moves, and
  what the words give as the reason for the move.
- **Every scene shows the five signs of depth:** a camera that travels, light with a direction and a cast shadow,
  surfaces that answer the light differently, a near, a middle and a far, and a lens. A scene with two of them reads as
  a diagram with shading.
- **Stage and light each shot for the frame.** The subject is whole, stands in the clear part of the frame above the
  captions in every scene, and is lit on the side the camera sees. The frame is filled from top to bottom with the
  place, and no part of it is a black void. Things stand in depth, never in a row across the frame. A dark place is
  still lit. The reference's *Staging* and *Light* say how, and `frameOn` frames a subject for you.
- **Build a figure for the size it is seen at, or keep it small.** A person, an animal or a machine that is large in
  the frame has joints, hands, a face or a visor, clothing, fittings, and does not read as a toy: a small head that is
  no ball, a shaped body, long tapering limbs, clothes that hang, a cloth and skin finish, a pose. A simple figure
  stays small and far. The reference's *Figures and things*.
- **Film a place, never a model of one.** The ground runs past the frame to a horizon, big things keep their real
  size and have small things beside them, and the camera stands in the place. A view from high above is a few
  seconds on the way down. The reference's *Build a place*.
- **Captions that can be read.** A 3D video's scene-config sets `subtitles.background` to `"outline"` or `"pill"`, and
  the picture under the caption band is calm and a step darker than the subject. The reference's *Staging*.
- **The look is yours.** The stage is a camera, a light rig and a lens with nothing in front of them: there is no kit
  and no house look. Invent the place, its colours and its light for this topic.

Only when nothing in the topic can stand in a place at all is the whole video drawn in 2D. That is rare, and the
hand-back says why. A mix is never the answer.

The Cartoon 3D scene and its engine belong to the Cartoon 3D and Low-Poly Skit styles, which a person picks. They are
refused in a Freestyle video whatever `three_d` says. Do not read those styles' skills or their kit.

Once the video has a 3D scene, `three_d.drawn` is `true` and the video keeps its 3D scenes if the GPU goes away later:
revise them in 3D.

## What goes wrong

These are the faults freely drawn videos have had. Each one was visible in a still.

1. **Nothing changes.** `judge_frames` measures it: over 4 seconds of the same picture fails, or 3 at the
   opening. A slow push on a finished picture does not count. Suspense can hold still, for less than that.
2. **Words cut off or run together.** Size text for its longest string, keep the gaps between words, and
   look at the frame where the longest one is on screen. `validate_job` measures text in a browser: fix every
   overlap and safe-zone warning it gives.
3. **A small subject in an empty frame.** Draw it as large as it will go, and go closer when it is named.
4. **Slow to draw.** A full-frame filter (`feTurbulence`, blur), a blend mode or a backdrop filter, or thousands of
   shapes can turn a ten-minute render into an hour on a renderer without a GPU. Draw grain, glow
   and haze from a few flat or gradient shapes.
5. **A picture that says something else.** The judges see a frame of every sentence with its words. Each one
   has to show what is being said.
6. **The idea never drawn.** A video that passes frame by frame can still miss its own plan: the opening, the
   middle or the payoff of `idea` is not there, or the pictures never show what the narration is about. The judges
   answer both for the video as a whole.
7. **A 3D scene that reads as a drawing.** A shaded thing on an empty ground under even light, in front of a camera
   that stands still or only zooms. `reference/3d.md` names what is missing and ends with how to look for it.
8. **A 3D frame that is dark, flat or crowded.** A subject seen from its unlit side, a night or space scene with no
   fill, two things lined up over a floating bar, a figure's legs under the captions, a thing shaved by the frame's
   edge. Each was in a finished video. `reference/3d.md`, *Staging* and *Light*.
9. **A 3D frame with a void, or a toy for a person.** The lower third of the frame plain black under a cave roof for
   half a minute, and a caver built from a capsule and a ball filling the last shot with the captions across him.
   Both were in a finished video, and both now fail a round: the judges and a measure of the whole video look for
   them (`reference/3d.md`, *Figures and things*, *Staging*, and the list of what is checked).
10. **A 3D video that plays differently from its stills.** A row of columns stood in every still and lay in one heap in
    the finished video: their mesh was made anew on every frame and had its places set once.
    `preview_frames` now draws a 3D video's frames as the video plays them, and `judge_frames` fails a round in which a
    frame drawn alone and the same frame played differ (`reference/3d.md`, *What the machine holds you to*).
11. **3D captions that sink into the picture, a place that is a model, a person who is a toy.** White captions with
    a soft shadow over a bright patterned surface, a landscape seen from above as a green slab in a flat blue sea, a
    man with a ball for a head among a crowd of cones. All three were in finished videos, and the judges fail a frame
    for each (`reference/3d.md`, *Staging*, *Build a place*, *Figures and things*).

## Steps

1. Read the idea, the script and the timeline. Write down, for each segment, what is on screen and what
   changes on which word, and beside it the thing the sentence names. When `get_video`'s `three_d.allowed` is
   `true`, read `reference/3d.md` first and write the plan as a shot list: beside each segment, where the camera stands,
   what it looks at and how it moves. Mark which segments carry the idea's
   opening, middle and payoff. The first word of a `turn` or `reopen` changes the picture so that a viewer with
   the sound off notices. The `payoff` gets the idea's payoff picture, and it stays to the last frame.
2. Write the scenes and the config, and call `validate_job`.
3. Look with `preview_frames`: frame 0, the turn, the payoff, the last frame, and the frames you are least
   sure of. Fix what you see and look again. Do at least two rounds. The first drawing is never the best one.
   Before you hand back, hold the stills against the idea: is the opening picture in frame 0, the middle picture
   through the middle, the payoff picture at the end? In a 3D video look at every scene, as the last section
   of `reference/3d.md` says, and light or dress again any scene that reads as a drawing.
4. Hand back to the operator, which has the video judged (`judge_frames`) and submits it. Say in one sentence what
   the video looks like and which canvas it is on. When `three_d.allowed` was `true`, say what place the video is
   filmed in and how the camera moves through it, or say in one sentence why nothing in the topic could stand in a place.

If a call returns `scene_work_claimed`, another session is drawing this video: stop and hand back.

## Revising

A revision edits the video that exists. Read it with `get_scene_config` and `read_scene_file`, change what the
comment or the review named, write the scene back under the same name, and leave the rest as it was. When the judges
said the pictures do not match the narration or the idea, the fix is a new picture for those sentences, drawn from the
idea, and never a caption or a label that names what is missing. Only when
`config.totalFrames` differs from the timeline's `total_frames` was the video voiced again: then time it to the new
words, and keep the look.
