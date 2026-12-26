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
- It shows the topic's own subject, never a stand-in. A video about why a day on Venus outlasts its year
  shows Venus going around the Sun while it barely turns. It does not show a calendar and a clock.
- You can draw it. Everything in a Freestyle video is drawn in code (2D shapes, paths, text, a 3D scene),
  and a real, named thing can be a generated photograph when `get_video`'s `illustrated_available` is
  `true`. Do not plan live footage, a crowd of realistic faces, or a likeness of a real person.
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

A video titled "Why a day on Venus outlasts its year", with the brief "Venus turns so slowly that it goes
around the Sun before it finishes one turn."

- Step 1: about Venus, and that its day is longer than its year. What must be seen: Venus, the Sun, its
  path around the Sun, and its own slow turn, both at once. What changes: the planet completes its orbit
  while a mark on its surface has not come back round. Mood: calm and curious.
- Step 2:
  - Opening: "Venus hangs huge and yellow in black space with one bright dot on its surface, and the dot
    is barely moving."
  - Middle: "Venus sweeps around a small Sun on a drawn orbit while the dot on its surface creeps a
    fraction of a turn, with a counter of Earth days running beside each."
  - Payoff: "Venus arrives back where it started on the orbit, the year ring closes at 225 days, and the
    dot is still short of one turn, which closes later at 243."
- Step 3: `record_video_idea(video_id, idea={...})`.

## Checklist

- [ ] `idea_owed` was `true` and the video is at `TOPIC_APPROVED`
- [ ] No style, template or other video was consulted
- [ ] Three sentences, each something seen, each only from this topic, each drawable in code
- [ ] The payoff is the picture the video ends on
- [ ] `record_video_idea` called once, and its `style.script` kept for the script
