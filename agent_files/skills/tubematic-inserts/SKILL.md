---
name: tubematic-inserts
description: Place a video's insert scenes (Code Scenes code, Format Packs messages and lists) inside its main style — one insert inside each script segment marked as an insert, the main style's data held quiet under it, written in the config's inserts list — and write a custom scene of your own for a beat a template style cannot draw; the rules every main-style authoring skill follows
---

# Tubematic insert scenes

**Invoke this skill when:** you are authoring a video's scenes at `VOICE_READY` or revising them at
`REVISION_REQUESTED`, with its main style's own skill, and `get_timeline(video_id)` shows a segment
whose `insert` is not `""`, or your main style takes custom scenes and a beat needs one (section
**A custom scene**). Your main style's skill sends you here at its step for inserts. Read it
once, place the inserts, and go back to your main style's skill.

A video with no marked segment has no insert-style inserts. Never add a Code Scenes or Format Packs
insert to a segment the script did not mark. A custom scene needs no mark.

---

## What you are making

The main style is drawn across the whole video, as always. An insert is a short scene in an insert
style, drawn over the main style for a window of frames inside a marked segment, and under the
captions. The main style goes into and out of it with its own transition (`style.inserts.transition`
on `get_video`), which the renderer draws: you write none of it.

## The config

Inserts go in a top-level list beside `scenes`. You write four keys per insert:

```json
"inserts": [
  {
    "style": "code_scenes",
    "startFrame": 612,
    "durationInFrames": 234,
    "props": {"codeScenes": {"lang": "python", "steps": [ ... ]}}
  }
]
```

- `style`: the segment's `insert` value from `get_timeline`.
- `startFrame`, `durationInFrames`: the window, in the video's frames.
- `props`: the insert style's data, under its props key (`codeScenes`, `formatPacks`).
  Write it with the insert style's own skill, section **As an insert** (`tubematic-code-scenes`,
  `tubematic-format-packs`; the pack's `authoring_skill`). Its frames are the video's frames, like the main style's.

Leave out `src`, `palette`, `shift`, `firstFrames` and `insertTransition`: `write_scene_config`
fills them. The
insert follows the video's canvas (a light video gets the insert's light look) and moves clear of the
main style's captions by itself.

## Placing the window

1. Take the marked segment's `startFrame` and `endFrame` from `get_timeline`, and its words from
   `get_timeline(video_id, include_words=True)`.
2. Start the window on the first word of the part the insert shows: the segment's first word, or a
   later word in it. It must start within 2 frames of a word's `startFrame`.
3. Make it last at most 8 seconds (the tool refuses past 9) and at least 2. When the segment is
   longer, cover the part that names what the insert shows and let the main style carry the rest.
4. End it no later than the next segment's first word.
5. Start the insert's first element (a node, a word, the code, the first message) on the window's
   first frame. The renderer holds it, already drawn, while the insert comes in, so an insert never
   opens on an empty board; `validate_job` warns when one does.

The tool also refuses an insert in the first or last segment, over the payoff's first word, closer
than 1.5 seconds to the start, the end or another insert, and inserts that add up to more than a
third of the video. The script's marks already keep to these, so they come up only when a window is
placed carelessly.

## The main style under an insert

The main style is hidden while the insert covers the frame, and comes back on the picture its frame
gives it. So inside every window:

- **Nothing of the main style starts**: no cut (a new board, region, shot, chapter, plate or beat)
  and no event. Put the main style's next cut exactly on the window's last frame + 1 (the first frame
  after the insert), so the video comes back on something new, or let the picture from before the
  insert continue.
- The main style's "nothing changes for too long" rule skips the window; you do not need events in it.
- A scene system with several scenes (`tubematic-scene-config`) keeps its scenes covering every
  frame; no scene may start inside a window.
- A mascot is hidden during inserts and while they slide in and out: no mascot cue inside a window or
  within 12 frames either side of it.

Your main style's skill names its own exceptions (Case File Story takes inserts only over shots
before the term card).

## A custom scene

A template style draws the whole video from its own parts. When a beat says something those parts
cannot draw, you may write that one picture yourself: a **custom scene**, a few seconds long, drawn
for this video alone in the style's colours and lettering, and shown through the insert layer. It is
allowed when `get_video(video_id).style.custom_scene` is not `null`.

Use one when a segment's `visual` brief starts with `custom scene:` (the insert-routing step names
the beat the style shows worst and the script briefs it this way), or when you find at scene time
that the style's parts would show a middle beat poorly and a picture of your own would show it
clearly. Never use one for the opening, the payoff or the ending: the style carries those. A video
takes at most two. A beat the style already shows well gets none.

**1. Write the scene** with `write_scene_file(video_id, scene_name, tsx_content)`: one React
component, default export, like any scene of the scene system.

- It paints the whole 1080x1920 frame: start with `<AbsoluteFill style={{backgroundColor: ...}}>`
  in `style.custom_scene.background`. The main style is hidden under it.
- Draw with `style.custom_scene.ink` and `accents` only, and follow `style.custom_scene.look`: it
  says how this style draws shapes and what it never uses. Set `fontFamily` to
  `style.custom_scene.font` as it is written. The style has already loaded that font, so load none.
- `useCurrentFrame()` is 0 on the window's first frame, and the component receives
  `durationInFrames` (the window's length), `words` (the timeline's words, in the video's frames)
  and whatever you put in the entry's `props`. Drive every movement from the frame, with no CSS
  animation, as the scene system requires.
- Have its first element fully drawn by frame 12. The renderer holds that frame through the way
  in, so the scene never opens empty. Set `firstFrames` (0 to 24) on the entry when your first
  element settles earlier or later.
- Keep text and the subject clear of the captions (the band around `subtitles.position` x 1920 in
  the style's captions, about 110 px either side of it), 60 px from every edge, and out of the top
  right corner (x above 900, y below 220), where the watermark sits.
- Draw it from shapes and text (SVG or divs). It may show an image this video already has
  (`/public/<video_id>/images/...`). Make no new image for it unless the style itself uses
  generated images.

**2. Place it** in the config's `inserts` list:

```json
{"style": "custom", "scene": "two-keys", "startFrame": 512, "durationInFrames": 168}
```

- `scene` is the `scene_name` you gave `write_scene_file`. `props` is optional.
- The window follows **Placing the window** above: it starts on a word, lasts 2 to 9 seconds, and
  ends by the next segment's first word. It sits in a segment the script did not mark for an
  insert style, never the first or last segment or the one that opens the payoff.
- Everything in **The main style under an insert** holds: nothing of the main style starts inside
  the window, and its next cut sits on the window's end.
- A custom scene counts with the other inserts toward the third of the video they may take, and
  keeps 1.5 seconds from the start, the end and any other insert.

**3. Look at it.** After `write_scene_config` and `validate_job` (which typechecks it), ask
`preview_frames` for the window's first frame and its middle. It must read as part of the same
video: the same ground, the same lettering, the same way of drawing. The frame judges see its
middle frame too and are told it is a custom scene.

## When the tool refuses

`write_scene_config` answers "The insert scenes have problems:" with one sentence per problem, naming
the insert and what to change, or your main style's own message naming a cut or an event inside an
insert. Fix every one and write again. A refusal about the insert's own data (a board, a beat, a
move) is fixed with the insert style's skill.

## Worked example

A Photo Explainer video, 1500 frames; the script marked segment 3 (frames 600 to 846) `"insert": "code_scenes"`.
The narration in it: "Your name goes straight into the query. Type a quote, OR one equals one, and
every row comes back. A placeholder keeps what you type out of the SQL."

- Window: the first word "Your" starts at 612. The part worth showing as code runs to "SQL", whose
  last word starts at 818. `startFrame` 612, `durationInFrames` 234 (7.8 s), ending on frame 845.
- Photo Explainer: the scene before the insert started at 600, and the next scene starts at 846, the first
  frame after the insert; no scene starts from 613 to 845 and no event falls inside the window.
- The insert: four steps timed to the words ("Your", "Type", "every", "placeholder"): the vulnerable
  query with its f-string line in focus, an error callout under `{name}`, the loop in focus with an
  output pane of three rows, and the code morphing to the parameterised query. Written with
  `tubematic-code-scenes`, **As an insert**; the full entry, checked by the validator, is that
  skill's `reference/example-insert.json`.

```json
"inserts": [
  {"style": "code_scenes", "startFrame": 612, "durationInFrames": 234,
   "props": {"codeScenes": {"lang": "python", "file": "users.py", "tag": "SQL injection",
     "steps": [
       {"at": 612, "label": "the bug", "focus": [3],
        "code": "name = input(\"Name: \")\nsql = (\"SELECT * FROM users \"\n       f\"WHERE name = '{name}'\")\nfor row in db.execute(sql):\n    print(row)"},
       {"at": 676, "error": {"line": 3, "match": "{name}", "text": "Whatever was typed becomes SQL"}},
       {"at": 731, "focus": [4, 5],
        "output": {"lines": ["(1, 'alice', 'admin')", "(2, 'bob', 'user')", "(3, 'carol', 'user')"], "label": "3 rows"}},
       {"at": 790, "label": "the fix", "focus": [3, 4],
        "code": "name = input(\"Name: \")\nsql = (\"SELECT * FROM users \"\n       \"WHERE name = ?\")\nfor row in db.execute(sql, (name,)):\n    print(row)"}
     ]}}}
]
```

## Checklist

- [ ] One insert inside every segment `get_timeline` marks, none anywhere else
- [ ] Each window starts on a word, lasts 2 to 8 seconds, ends by the next segment's first word
- [ ] The insert's data written with its style's skill, **As an insert**
- [ ] Nothing of the main style starts inside a window; its next cut sits at the window's end
- [ ] `src`, `palette`, `shift` and `insertTransition` left out
- [ ] A custom scene only where the style's parts cannot show the beat, at most two, each painted
      full frame in `style.custom_scene`'s colours and font, looked at before the judges see it
