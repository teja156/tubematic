---
name: tubematic-free-drawing
description: Draw a voiced video from nothing for its topic, when Auto found no visual style that can draw the idea (get_video's style.authoring_skill names this skill) — plan the picture on the narration's words, write the scenes as React code, look, fix, and hand back for the same checks every video gets
---

# Tubematic free drawing skill

**Invoke this skill when:** a video is at `VOICE_READY`, or its scenes are being revised, and
`get_video(video_id).style.authoring_skill` is `tubematic-free-drawing`.

No template could draw this video's idea, so you draw it. There is no house look, no list of parts and
no scene count. One picture that changes for a minute or forty cuts, flat shapes or a 3D world, quiet or
loud: decide it for this topic. Put yourself in the place of a stranger scrolling past. Would they stop,
stay, and tell a friend what they saw?

The comment that starts `Auto picked` holds the idea: its opening, middle and payoff. That is the plan. If
you now see a better picture for a moment, draw the better one.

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

  The scenes cover every frame with no gap. `canvas` (`dark` or `light`) is the ground under the scenes and
  sets the captions' colour; it is chosen once. Paint your own ground over it.
- A frame depends on `useCurrentFrame()` alone: frames are drawn out of order and in parallel. No CSS
  animation, timers, `Math.random`, `useFrame` or network. For randomness use `random("seed")` from `remotion`.
- You may import `remotion`, `@remotion/paths`, `@remotion/shapes`, `@remotion/noise`, `@remotion/three` with `three`,
  and `@remotion/google-fonts/<Name>` (call `loadFont("normal", {weights: [...], subsets: ["latin"]})` at module level).
- The renderer draws the captions over your scenes, word by word, centred at 0.78 of the height. Choose their look
  with `subtitles` (`position`, `fontFamily`, `fontSize`, `color`, `uppercase`, `maxWords` 1 to 7, `background`: `pill`,
  `shadow`, `outline`, `none`). Never draw the narration yourself, and keep what matters out from under them.
- Phone buttons cover the bottom 170 px and the right edge. Keep words inside x 60 to 1020 and y 150 to 1750, and out
  of the top right corner (x above 900, y below 220), where the watermark sits. Pictures may run to every edge.
- A segment marked with an `insert` in the timeline is shown by an insert: follow **tubematic-inserts** for it. When
  `get_video`'s `mascot` is set, the config needs its cue track: the **tubematic-scene-config** skill, section *Mascot*.
- Everything is drawn in code. Use `generate_image` only for a real, named thing the viewer must see as it
  looks, open it with `read_image` before you use it, and show it with
  `import ImageFX from "../../installed/ImageFX"`.
- Numbers, names, dates and labels on screen say what the narration says and nothing more. A chart is drawn to scale
  from figures in the script. When you have no figure, draw no chart.

## What goes wrong

These are the faults freely drawn videos have had. Each one was visible in a still.

1. **Nothing changes.** `judge_frames` measures it: over 4 seconds of the same picture fails, or 3 at the
   opening. A slow push on a finished picture does not count. Suspense can hold still, for less than that.
2. **Words cut off or run together.** Size text for its longest string, keep the gaps between words, and
   look at the frame where the longest one is on screen. `validate_job` measures text in a browser: fix every
   overlap and safe-zone warning it gives.
3. **A small subject in an empty frame.** Draw it as large as it will go, and go closer when it is named.
4. **Slow to draw.** A full-frame filter (`feTurbulence`, blur), a blend mode or a backdrop filter, thousands of shapes, or a
   heavy 3D scene can turn a ten-minute render into an hour on a renderer without a GPU. Draw grain, glow
   and haze from a few flat or gradient shapes.
5. **A picture that says something else.** The judges see a frame of every sentence with its words. Each one
   has to show what is being said.

## Steps

1. Read the idea, the script and the timeline. Write down, for each segment, what is on screen and what
   changes on which word. The first word of a `turn` or `reopen` changes the picture so that a viewer with the
   sound off notices. The `payoff` gets the strongest picture, and it stays to the last frame.
2. Write the scenes and the config, and call `validate_job`.
3. Look with `preview_frames`: frame 0, the turn, the payoff, the last frame, and the frames you are least
   sure of. Fix what you see and look again. Do at least two rounds. The first drawing is never the best one.
4. Hand back to the operator, which has the video judged (`judge_frames`) and submits it. Say in one sentence what
   the video looks like and which canvas it is on.

If a call returns `scene_work_claimed`, another session is drawing this video: stop and hand back.

## Revising

A revision edits the video that exists. Read it with `get_scene_config` and `read_scene_file`, change what the
comment or the review named, write the scene back under the same name, and leave the rest as it was. Only when
`config.totalFrames` differs from the timeline's `total_frames` was the video voiced again: then time it to the new
words, and keep the look.
