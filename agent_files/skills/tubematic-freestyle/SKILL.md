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

  The scenes cover every frame with no gap. `canvas` (`dark` or `light`) is the ground under the scenes and
  sets the captions' colour; it is chosen once. Paint your own ground over it.
- A frame depends on `useCurrentFrame()` alone: frames are drawn out of order and in parallel. No CSS
  animation, timers, `Math.random`, `useFrame` or network. For randomness use `random("seed")` from `remotion`.
- You may import `remotion`, `@remotion/paths`, `@remotion/shapes`, `@remotion/noise` and
  `@remotion/google-fonts/<Name>` (call `loadFont("normal", {weights: [...], subsets: ["latin"]})` at module level).
  `@remotion/three` with `three` only when the video allows 3D (see *3D*).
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

`get_video`'s `three_d.allowed` says whether this video may have 3D scenes. A person decides that at the topic with the
**Allow 3D** switch, which needs a renderer with a working GPU. You never set it and you never ask for it.

**When `three_d.allowed` is `false`, draw every scene in 2D.** `three_d.reason` says why: the switch is off, or it is on
and no renderer's GPU is working now. `write_scene_file` refuses a file that imports `three`, `@remotion/three`,
`@react-three/fiber` or `postprocessing`. The video is not waiting for a GPU: a 2D video is what is wanted now. Depth can
still be drawn flat, with perspective, overlap, parallax and shading.

**When `three_d.allowed` is `true`, a person asked for 3D where it fits this video.** They turned the switch on for this
video, so a flat drawing of a picture that is 3D by nature ignores what they asked for. Before you write a scene, go
through the idea's three pictures and the script's segments and mark each one:

- **3D** when what it shows has shape, depth or movement through space: a body that turns or orbits, a view that travels
  from far to near or from above down to the ground, the inside of a machine, the layers of a structure, a landscape with
  a horizon and a sky.
- **Flat** when it is flat by nature: a chart, a counter, a document, a screen, a map seen from straight above, words.

Draw the 3D ones as 3D scenes and the flat ones in 2D. A video may mix them, and a number or a label over a 3D scene is
still DOM text. A video stays all 2D only when none of its pictures is 3D by nature. 3D is never a decoration: a spinning
shape behind a chart is a flat picture with a distraction.

A 3D scene is a scene of your own, like any other scene of this video:

```tsx
import { ThreeCanvas } from "@remotion/three";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";

const Planet = ({ frame }: { frame: number }) => (
  <mesh rotation={[0.4, frame * 0.01, 0]}>
    <sphereGeometry args={[1.6, 48, 32]} />
    <meshStandardMaterial color="#c9792b" roughness={0.9} />
  </mesh>
);

export default function Scene() {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  return (
    <AbsoluteFill style={{ background: "#05060f" }}>
      <ThreeCanvas width={width} height={height} camera={{ fov: 40, position: [0, 0, 7] }}>
        <ambientLight intensity={0.25} />
        <directionalLight position={[5, 3, 4]} intensity={2.2} />
        <Planet frame={frame} />
      </ThreeCanvas>
    </AbsoluteFill>
  );
}
```

- Everything in it is yours: the shapes, the materials, the lights, the camera. There is no kit and no house look. The
  Cartoon 3D scene and its engine belong to the Cartoon 3D and Low-Poly Skit styles, which a person picks. They are
  refused in a Freestyle video whatever `three_d` says. Do not read those styles' skills or their kit.
- The frame comes from `useCurrentFrame()` in your component and goes into the 3D parts as a prop. `useFrame` is refused:
  it runs on the browser's clock. Move the camera the same way, from the frame.
- Nothing is loaded while a video renders: no model files, textures or environment maps. Build things from three.js
  geometry, and keep geometry and materials in `useMemo` so a frame does not rebuild them.
- Labels and numbers are DOM text over the canvas (an `AbsoluteFill` after the `ThreeCanvas`), so the text check can
  measure them. Place a label from the frame, as you place the thing it names.
- The captions, the watermark and the safe zones are the same as in 2D.
- The stills you look at with `preview_frames`, and the text check in `validate_job`, are drawn without a GPU. Keep a
  scene to what reads on a phone: thousands of triangles, a few lights, shadows only where they show the shape. A
  post-processing pass is rarely worth its cost.
- Once the video has a 3D scene, `three_d.drawn` is `true` and the video keeps its 3D scenes if the GPU goes away later:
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

## Steps

1. Read the idea, the script and the timeline. Write down, for each segment, what is on screen and what
   changes on which word, and beside it the thing the sentence names. When `get_video`'s `three_d.allowed` is
   `true`, also write **3D** or **flat** beside each segment, as the section *3D* says, before you write a scene. Mark which segments carry the idea's
   opening, middle and payoff. The first word of a `turn` or `reopen` changes the picture so that a viewer with
   the sound off notices. The `payoff` gets the idea's payoff picture, and it stays to the last frame.
2. Write the scenes and the config, and call `validate_job`.
3. Look with `preview_frames`: frame 0, the turn, the payoff, the last frame, and the frames you are least
   sure of. Fix what you see and look again. Do at least two rounds. The first drawing is never the best one.
   Before you hand back, hold the stills against the idea: is the opening picture in frame 0, the middle picture
   through the middle, the payoff picture at the end?
4. Hand back to the operator, which has the video judged (`judge_frames`) and submits it. Say in one sentence what
   the video looks like and which canvas it is on. When `three_d.allowed` was `true`, name the scenes you drew in 3D,
   or say in one sentence why none of the pictures was 3D by nature.

If a call returns `scene_work_claimed`, another session is drawing this video: stop and hand back.

## Revising

A revision edits the video that exists. Read it with `get_scene_config` and `read_scene_file`, change what the
comment or the review named, write the scene back under the same name, and leave the rest as it was. When the judges
said the pictures do not match the narration or the idea, the fix is a new picture for those sentences, drawn from the
idea, and never a caption or a label that names what is missing. Only when
`config.totalFrames` differs from the timeline's `total_frames` was the video voiced again: then time it to the new
words, and keep the look.
