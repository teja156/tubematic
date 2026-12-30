---
name: tubematic-video-idea
description: Write a Freestyle video's idea before its script — the three pictures a viewer would remember, for this topic alone, recorded with record_video_idea. The script and the scenes are written from it, and the frame judges check the finished video against it
---

# Tubematic video idea skill

**Invoke this skill when:** a video is at `TOPIC_APPROVED` and `get_video(video_id)` says `idea_owed` is
`true`. That is a Freestyle video (`visual_style` is `freestyle`) with no idea recorded yet. Run it once,
before the formula and the script, then go back to the operator skill.

When `idea_owed` is `false`, do not run this skill. Either the idea is recorded (`get_video`'s `idea`), or
a person chose a style for the video. A video in a style a person chose takes no idea: the whole video is
made in that style, and you never leave it.

---

## Why this matters

A viewer remembers pictures. A Freestyle video has no style: no parts, no house look and no list of
scenes to choose from. Nothing but the idea decides what it shows, so the idea comes before the script.

The idea is also what the video is held to. Before the video is queued, fresh judges look at its frames
and answer whether each of the three pictures you write here is on screen, and whether the pictures as a
whole match the narration. An idea you cannot draw, or will not draw, fails the video later. Write the
best video of this topic that you can draw in code.

## Look at no style

Do not read the style list, a style's skill or another video for this step. Do not write the idea in the
terms of a template: no card, pin, panel, board, chapter or page. You are not choosing how the topic fits
something that exists. You are deciding what this topic looks like.

## Step 1: Describe the topic

Read the video's `title`, its `topic` (the brief) and `angle`, and the comments: a person may have asked
for something when approving or revising the topic. Read `domain.description` too. It is the domain's
standing instructions, written by a person, and it may say how the domain's videos should look ("no
people", "hand-drawn", "dark and quiet"). Then write down, in a few words each:

1. **What it is about:** the one subject, and the one thing the video says about it.
2. **What must be seen:** the things a viewer came for. A real, named thing (a rocket, a building, an
   animal, a machine) is seen as itself. A process is seen happening. A number is seen as the size it is.
3. **What changes:** a video is a picture that changes. Say what is different at the end from the start.
4. **Mood:** the tone the narration wants (calm, curious, dramatic, playful, sober, warm).

## Step 2: Write the idea

Write the best video of this topic in three pictures, one sentence each (at most 240 characters):

- **Opening:** what a viewer sees in the first second that makes them stop.
- **Middle:** the picture that carries the topic, and how it changes while the narrator talks.
- **Payoff:** the picture they would describe to a friend afterwards. It is on screen at the end.

Rules for each one:

- Write what is **seen**: things, places, sizes, movement. "Every car on a night road stops, then all of
  them cross to the other side at once" is a picture. "A timeline of the switch with a label for each
  step" is a layout, and "the concept of rotation is illustrated" is nothing.
- It could only be from this topic. If the sentence would suit ten other videos, think again.
- It shows the topic's own subject, never a stand-in. A video about how a planet's day can outlast its year
  shows the planet going around its star while it barely turns. It does not show a calendar and a clock.
- You can draw it. Everything in a Freestyle video is drawn in code (2D shapes, paths, text), and a real,
  named thing can be a generated photograph when `get_video`'s `illustrated_available` is `true`. The video
  is drawn in 3D only when `get_video`'s `three_d.allowed` is `true` (a person turned on the video's
  **Allow 3D** switch). Then the whole video is filmed in a place, with light and a camera that moves, so plan each
  of the three pictures as a view of that place: where it is, what stands in it, and what the camera does (rises
  over it, travels into it, circles it, pulls back until its size shows). When it is `false`, plan pictures that work flat. Do not plan live footage, a crowd of realistic faces, or a likeness of a real person.
- When the domain's description asks for a look, imagine the pictures in that look.

Then check the three together: does the middle lead from the opening to the payoff, and would a viewer
with the sound off follow it?

## Step 3: Record it

```
record_video_idea(video_id, idea={"opening": "...", "middle": "...", "payoff": "..."})
```

The tool stores the idea on the video and writes it to the comments, where a person reads it beside the
script. It returns the video's `style`, including `style.script`: the guidance for writing the narration
and each segment's `visual` brief from the idea. The script-writing skill follows it.

If the call refuses:

- **already recorded:** read `get_video` again and work from the idea it has.
- **chosen by a person:** the video has a style. It takes no idea. Go on with the formula and the script.
- **not at `TOPIC_APPROVED`:** the idea is written before the script. Leave the video as it is.
- **the tool does not exist:** the server is older than these instructions. Leave the video at
  `TOPIC_APPROVED`, add a comment saying the idea could not be recorded, and stop.

## Worked example

A video titled "How a zipper holds", with the brief "Why two rows of loose teeth cannot be pulled apart once the
slider has passed."

- Step 1: about a zipper, and that each tooth is wedged between two teeth of the other row. What must be seen: the
  teeth up close, the slider, and what happens inside the slider. What changes: two loose rows become one locked
  chain. Mood: curious and brisk.
- Step 2:
  - Opening: "Two rows of huge brass teeth hang apart and fill the frame, and a slider at the bottom starts to climb."
  - Middle: "The view goes inside the slider, where a Y-shaped channel squeezes the rows together and each tooth's
    bump drops into the hollow of the tooth across from it, one after another."
  - Payoff: "The slider leaves the top of the frame, the whole chain hangs locked, and two hands pull sideways on it
    and nothing moves."
- Step 3: `record_video_idea(video_id, idea={...})`.

## Checklist

- [ ] `idea_owed` was `true` and the video is at `TOPIC_APPROVED`
- [ ] No style, template or other video was consulted
- [ ] Three sentences, each something seen, each only from this topic, each drawable in code
- [ ] The payoff is the picture the video ends on
- [ ] `record_video_idea` called once, and its `style.script` kept for the script
