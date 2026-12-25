---
name: tubematic-code-walkthrough
description: Author a Code Walkthrough narrated Short as data — a run of code cards, each one snippet read up close as the narration explains it (the camera goes to the line being read, values fly to where they are used, an error callout opens under a bug, the code changes into its fix, what it prints drops into a pane), ending on the final code with its output — then write it with write_scene_config, validate and submit it
---

# Tubematic Code Walkthrough authoring skill

**Invoke this skill when:** a video is at `VOICE_READY` and `get_video` says `style.authoring_skill` is
`tubematic-code-walkthrough` (its `visual_style` is `code_walkthrough`). Also take it, on **Revising**, for a
`REVISION_REQUESTED` video at that style. Every other video takes the skill its `style.authoring_skill` names.

---

## What you are making

A vertical 1080x1920 Short that is code from the first frame to the last: one code editor that fills the
frame above the captions, and a camera that reads it. Above it are a tag ("DEFAULT ARGUMENT"), a step counter
with a short label ("2/4 · made once") and one progress segment per step. You time the steps; the scene does
the rest from your data and the narration's words:

- **Focus.** The camera goes in to the lines in `focus`, large enough to read on a phone, and the others dim.
  A line too long for the frame wraps. A marker boxes each thing on those lines as the narration names it: an
  identifier, a number, "the percent sign", "line two". Words that match the code are what make it move.
- **Values.** When a line in `focus` uses a name whose value is certain (a literal assigned once at the top
  level, or an argument of the one call in question), the value flies in from where it is written and takes
  the name's place: `hash(key) % size` reads `hash(7) % 8`. Python, JavaScript and TypeScript only.
- **An error.** A red squiggle draws under the characters at fault and a red-ruled callout opens under the
  line with a short message; the lines below slide down to make room.
- **A change.** The old pieces turn red and go, what stays glides to its new place, and the new code types in.
- **Output.** What the code prints drops out of the highlighted line into a large OUTPUT pane, up to three
  lines. Output belongs to the code on screen: when the code changes, the pane clears.

The video is a run of cards. A card whose code is the same as the card before it, or a version of it,
**carries on**: the editor stays and the code changes in place, with a new tag. That is how one snippet gets
more than four steps. A card with other code is a cut. Captions stay at the foot, as the style sets them. The
first card shows its code from frame 0, and the video ends on the last card's final code, highlighted, with
what it prints.

**You write data, never code.** The whole video is one installed scene, `CodeScenes`, and everything about
it is its `props.codeWalkthrough`. You never call `generate_image` or `generate_character`: this style has
no pictures. The card data is the same as the
insert's in the **tubematic-code-scenes** skill; the insert draws it smaller, with no camera.

The field reference is `reference/contract.md`; the worked example is `reference/example-config.json`
(narration in `reference/example-timeline.json`). Read all three before you write.

## What belongs here

Code read on screen the whole way through: a bug and its fix, two versions compared, what a snippet prints
or the error it raises. A command typed at a shell, one string or hash transformed step by step, and a
topic where no line is read are not code cards. The script was written for this style: follow its beats.

## Rules the tools enforce

`write_scene_config` refuses a Code Walkthrough config that breaks any of these, and says which card and
which step:

- Exactly one scene, `CodeScenes`, from frame 0 to `totalFrames`, with `props.codeWalkthrough` holding
  `cards`: 1 to 10 cards.
- Card 1 starts at frame 0 and shows its code at once: step 1 holds the code and has no `reveal`. Every
  other card starts within 2 frames of a word's start and lasts at least 90 frames (3 s).
- A card is a Code Scenes insert's data plus `start`: `lang`, optional `file` and `tag`, and 1 to 4
  `steps`. Every rule of that card applies, in the **tubematic-code-scenes** skill's words: at most 14
  lines of code and 40 characters per line, indented with spaces, plain Latin characters only; at least 45
  frames between steps; a step starts within 2 frames of a word's start; the last step starts at least 30
  frames before the card ends; `focus`, `error` and `output` as in that skill.
- Nothing holds still for more than 4 seconds inside a card: move the highlight, open the error, show the
  output or change the code on a word in between. A voiced pause or an insert window does not count. When a
  card has used its four steps, start the next card on the same code: it carries on without a cut.
- The last card's last step has its own `focus` and an output pane with at least one line (its own, or the
  one a step before it opened on the same code): the video ends on the payoff.
- Output is what the code prints. For Python, JavaScript and TypeScript the last output pane of each card
  is run in the code sandbox (at most 6 runs a video, the last card first) and a pane that differs is
  refused with what the code printed; copy that. For every other language, and for panes the tool does
  not run, show output only when it follows directly and certainly from the code itself, never a shell
  prompt. The AI review checks the rest.
- No card or step starts inside an insert's window.

## Step 0: read

`get_video(video_id)` for the style block, `get_timeline(video_id, include_words=True)` for the words, the
segments, their `beat`, `role` and `insert`.

## Step 1: plan the cards

Start a card on the first word of the sentence that opens it. A usual short is three to six cards on one
or two snippets: the bug (what the code does, where it goes wrong, what it prints), the
fix, sometimes a third version to compare. Keep the code real, correct and the smallest that shows the
point: shorten names before you break lines (`db`, `rows`, `user`). A bug and its fix are two versions of
the same snippet: change the code in a step, or start a card with the fixed version. Both show the change
in place, so keep the lines that did not change as they were. Never put a real secret, a real
person's name or a working exploit against a named live service in the code.

## Step 2: time the steps

Read the segment's words. Give each change its own step on the word that names it:

- "the default list" → `focus: [1]` on "default"
- "raises an IndexError" → `error` on "IndexError"
- "and both items come back" → `output` on "both"
- "a fresh list" → the fixed `code` on "fresh"

Step 1 of a card is at the card's `start` and holds the code; when the first sentence is about one line,
give it that `focus`.

Focus the one or two lines a sentence is about, never the whole snippet: a small focus is what brings the
camera in. When a call is explained, focus the line of the call, so its arguments fly into the function, and
keep calls apart when each has its own values. Give the output its own step on the word that says it, and
nothing else to read in that step: the pane is the event.

## Step 3: end on the payoff

The last card's last step shows the final version of the code with `focus` on the lines the payoff is
about and the output pane with what it prints. The last card holds it to the last frame: write no closing
card, no recap card and no sign-off.

## Step 4: captions

Leave `subtitles` out of the config. The style fills in its own caption look; any key you set overrides it.

## The opening and the beats

`get_timeline` gives each segment a `beat` and a `role`, and the result a `first_frame` (the formula's line
on what the first frame shows, `""` when the video has no formula). The first segment's role is `opening`.
A `turn` or `reopen` segment needs a visible change on its first word, the `payoff` segment the video's
strongest picture, and a segment with role `""` only its own brief. In short:

- Opening: card 1's code on screen from frame 0, the first sentence's line highlighted.
- Turn or re-opening: a new step on its first word (the highlight moves, the error opens, the code morphs)
  or a new card.
- Payoff: the final code highlighted, with its output pane.

`validate_job` returns a warning (advisory, never blocking) when a `turn`, `reopen` or `payoff` segment has
no new card or step starting within about 0.4 s of its first word. Fix what is a real miss; say in the
handback why any warning stands.

## Inserts

If `get_timeline` shows a segment whose `insert` is not `""`, invoke the **tubematic-inserts** skill and
follow it. This style hosts Format Packs inserts only (a chat or a phone shown as a message thread); it does
not host Code Scenes inserts, because the cards already look the same: a snippet is a card. The cards are
hidden while an insert plays, so no card starts and no step lands inside an insert's window. Start the next
card or step on the window's end, or let the one from before the insert carry on. The "still" rule does
not count a window. With no marked segment and no custom scene, write no `inserts`.

**A custom scene.** When a segment's `visual` brief starts with `custom scene:`, or a middle beat says something
this style's parts cannot draw, write that picture as a scene of your own and place it like an insert: the
**tubematic-inserts** skill, section *A custom scene*. It is drawn in `get_video`'s `style.custom_scene` colours
and lettering, a video takes at most two, and what this section says about the time under an insert holds for it.

## Step 5: write, validate, submit

1. `write_scene_config(video_id, config)` with `totalFrames` from the timeline, `"canvas": "dark"` (or
   leave it out), the one scene and any `inserts`. Fix every problem it reports.
2. `validate_job(video_id)`: fix its errors, then read its `warnings`.
3. **Look before you submit.** Call `preview_frames(video_id, frames)`, as the **tubematic-scene-config**
   skill's *Look before you submit* step says: frame 0, the first word of each card, the turn and the
   payoff, and the way in and out of any insert. Fix what you see and look again. `submit_render` refuses
   with `preview_not_taken` until the current config has been looked at, and a config rewritten after the
   look needs a new look.
4. **Have it judged.** Call `judge_frames(video_id)`. It draws stills across the video and returns `judge_prompt`. It
   also measures how long the picture stays the same: over 4 s, or 3 s at the opening, fails the round.
   Start a fresh subagent whose whole prompt is that text, verbatim: it reads the stills and records its own answers.
   Call `judge_frames` again and do the same for the next judge, until the status is PASS or FAIL. Two judges must
   agree, and you never answer the prompt or record a judge's answers yourself (the tool's `how` says what to do when
   your agent has no subagents). On FAIL, fix each finding, look again, and judge again. `submit_render` refuses
   with `judge_not_passed` until the judges pass the video as it is now. After three failed rounds it queues the
   video for a person to see.
5. Before `submit_render`: read each output pane against its code once more.
6. `submit_render(video_id)`.

In the handback, say what each card shows, which panes were run and which you left to the review, and any
warning you left and why.

## Revising

Read the comments on `get_video`. A comment about a card, a highlight, a pane or the timing is fixed in
`props.codeWalkthrough`. Then write, validate and submit again as above. Never change the video's style. If
the voice was redone, the word frames have changed: re-time every card start and every step from the new
timeline.

## Checklist

- [ ] One `CodeScenes` scene over the whole video; `props.codeWalkthrough.cards`; no `inserts` of `code_scenes`
- [ ] Card 1 at frame 0 with its code, no `reveal`; later cards on a word, 90 frames or more
- [ ] Each card: at most 14 lines of 40 characters, spaces only, real and correct code
- [ ] A change every 4 seconds or sooner; the last step of a card 30 frames or more before it ends
- [ ] The last step of the last card has `focus` and an output pane; nothing after it
- [ ] Output only when certain from the code, never a shell prompt
- [ ] `subtitles` left alone; `preview_frames` looked at before `submit_render`
