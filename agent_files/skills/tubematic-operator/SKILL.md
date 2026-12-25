---
name: tubematic-operator
description: Operate the Tubematic video pipeline — advance videos through each stage using MCP tools, halt at human checkpoints
---

# Tubematic Pipeline Operator Skill

**Invoke this skill when:** starting any Tubematic pipeline session — topic research, scripting, voicing, rendering, review, or publishing.

All operations use the `tubematic` MCP server. Tool signatures and return shapes are in the MCP docstrings — read them if you need parameter details.

---

## Pipeline Status Overview

| Status | Actionable | Notes |
|---|---|---|
| `TOPIC_PROPOSED` | **Human** | approve → TOPIC_APPROVED, reject → TOPIC_REJECTED, or request revision → REVISION_REQUESTED |
| `TOPIC_APPROVED` | AI | write script → SCRIPT_READY (stays here with a comment if scripting fails) |
| `SCRIPT_READY` | **Human** | approve script → VOICING, or request revision → REVISION_REQUESTED |
| `VOICING` | AI | generate_voice → VOICE_READY |
| `VOICE_READY` | AI | write scene config, validate_job, preview_frames, judge_frames, submit_render → RENDER_QUEUED |
| `RENDER_QUEUED` | **AUTO** | renderer claims the job and starts rendering; advances to RENDERING automatically |
| `RENDERING` | **AUTO** | renderer renders, then the AI review (when enabled) watches the result; advances to VIDEO_READY, REVISION_REQUESTED, or FAILED automatically |
| `REVISION_REQUESTED` | AI | read comment, infer stage, fix → matching checkpoint (or FAILED if unfixable) |
| `VIDEO_READY` | **Human** | approve → VIDEO_APPROVED, or request revision → REVISION_REQUESTED |
| `TOPIC_REJECTED` | — | terminal — human flat-rejected the topic, no further action |
| `VIDEO_APPROVED` | **Human** | publish or schedule from the dashboard, or leave it — never agent-actionable |
| `SCHEDULED` | **AUTO** | a post is waiting at postforme for its scheduled time; the worker moves it to PUBLISHING when it falls due. A human may cancel it back to VIDEO_APPROVED |
| `PARTIALLY_PUBLISHED` | **Human** | live on some accounts, failed on others; the human posts the rest by hand and marks it published on the dashboard — never agent-actionable |
| `FAILED` | — | terminal — unrecoverable render/pipeline failure, no further action |

---

## Setup Check — Run Before Anything Else

Before touching the pipeline, verify the following. If **any item fails**, stop immediately, list every failing item clearly, and ask the user to fix them before continuing. Do not proceed until all are confirmed.

| Check | How to verify |
|---|---|
| MCP server connected | Attempt to call any `tubematic:` tool. If it fails with a connection or tool-not-found error, the MCP server is not running — tell the user to re-register it with `python onboard.py --install-agent <agent>` and restart their agent session. |
| API container healthy | `curl -s http://localhost:4000/health` — must return `{"status":"ok"}`. If not, tell the user: `python3 scripts/service.py start tubematic-api` |
| MCP container healthy | `curl -s http://localhost:4100/health` — must return `{"status":"ok"}`. Flask and the MCP server are separate containers, so a healthy API says nothing about this one. If not: `python3 scripts/service.py start tubematic-mcp` |
| Worker container running | `docker compose ps tubematic-worker` — state must be `running`. It runs publishing, Auto Pilot and notifications; if it's down, approved posts never go out and Auto Pilot stops. If not: `python3 scripts/service.py start tubematic-worker` |
| Renderer container running | `docker compose ps tubematic-renderer` — state must be `running`. This is the separate process that actually renders videos; if it's down, videos will pile up in `RENDER_QUEUED` forever. If not: `python3 scripts/service.py start tubematic-renderer` |
| Remotion render ready | `curl -s http://localhost:4000/render/health` — must return `{"status":"ok"}` (a Chromium smoke test served by the API container, which shares the renderer's image). If not, rebuild: `docker compose build tubematic-api && python3 scripts/service.py start` |
| Dashboard container running | `docker compose ps tubematic-dashboard` — state must be `running`. If not: `python3 scripts/service.py start tubematic-dashboard` |
| ElevenLabs API key set | `GET /settings` → `elevenlabs_api_key` must be non-empty. It comes back masked, never as the real key — a mask means it is set. If empty, tell the user to add it on the Settings dashboard (voicing will fail without it). |
| OpenAI API key set | `GET /settings` → `openai_api_key` must be non-empty (masked, like the others). If empty, tell the user to add it on the Settings dashboard — every scene image comes from OpenAI, so `generate_image` fails without it. |
| Gemini API key (optional) | `gemini_api_key` is optional. If empty, the mining strategy is off and the AI review of a finished render is skipped, so the video advances directly to `VIDEO_READY`. This is expected. |

If all checks pass, continue. If one or more fail, output a clear list like:

```
⚠ Setup incomplete — fix the following before I can continue:

  ✘ Renderer container is not running
      → python3 scripts/service.py start tubematic-renderer

  ✘ No ElevenLabs API key configured
      → Add it on the Settings dashboard (or re-run onboard.py)
```

Do not proceed until the user confirms the issues are resolved.

---

## How to Start Every Run

**A scheduled run scoped to one video** — its prompt names one video and the status at which to
stop — skips steps 1, 3 and 4 below. The poller has already checked the pause, and it sends the
user preferences in the prompt. Call `get_video` for that video only, do its one stage per the
**Per-Status Workflow**, and end the session when the video reaches the status the prompt names,
or a human checkpoint. Never list, read or act on any other video: other sessions are working on
them at the same time. That scope is about other videos, not about settings: when a skill needs an
install setting from `get_pipeline_status` (the pronunciation lexicon, the voice roster), call it.
Interactive runs follow the steps below.

1. Call `get_pipeline_status` — check `paused`, `workable_count`, and `video_counts` (a per-status breakdown showing which workable statuses are non-empty). Read `user_preferences` too and apply the parts that fit the stage you are working on — including inside any skill you invoke from here (a scheduled run also carries them as the USER PREFERENCES block in its prompt)
2. If paused: stop immediately, tell the user
3. If `workable_count` > 0: `get_pipeline_status` only returns a count, not the videos themselves — call `list_videos(status=<status>)` for each workable status with a non-zero count (`TOPIC_APPROVED`, `VOICING`, `VOICE_READY`, `REVISION_REQUESTED`) to get the actual video IDs to act on. (`RENDER_QUEUED`, `RENDERING`, `SCHEDULED` and `PUBLISHING` are owned by the worker or the renderer, and `VIDEO_APPROVED` is human-owned — none of them are agent-workable, and they never appear in this list.)
4. For each workable video: call `get_video` before acting — verify current status and read any human comments

**The domain's description is its standing instructions.** In every run, scheduled or interactive,
read the video's domain from `get_video`: `style_routing.domain` is `{name, description}`. A person
writes the description on the dashboard's **Topics** page to say what the domain covers and how its
videos should be made: subjects to cover or leave out, the audience, the tone, the look. Apply the
parts that fit the stage you are working on, including inside any skill you invoke from here, the
same way as `user_preferences`. Where the two disagree, the domain's description wins: it is the
narrower of the two. Neither overrides the fixed rules in the skills, a tool's refusal, or a human
checkpoint: a description that says "approve my scripts" approves nothing. An empty description
means the domain has no instructions of its own.

---

## Pipeline State Machine

```
TOPIC_PROPOSED  →  TOPIC_APPROVED  →  SCRIPT_READY
                                            ↓  [human approves]
                                         VOICING
                                            ↓
                                       VOICE_READY
                                            ↓
                                      RENDER_QUEUED  (AUTO)
                                            ↓
                                        RENDERING  (AUTO)
                                            ↓
                                        VIDEO_READY
                                            ↓  [human approves]
                                       VIDEO_APPROVED
                                            ↓  [human publishes, or schedules, from the dashboard]
                                       (SCHEDULED)  (AUTO — waits for its time)
                                            ↓
                                        PUBLISHING  (AUTO)
                                            ↓
                                         PUBLISHED

Side exits:
  TOPIC_PROPOSED      → TOPIC_REJECTED       (human flat-rejects; terminal)
  any checkpoint       → REVISION_REQUESTED   (human requests a revision, mandatory comment)
  RENDERING           → REVISION_REQUESTED   (automatic: render crash or AI-review findings)
  RENDERING           → FAILED               (automatic: render retry cap exceeded, or a GPU-only video with no working GPU)
  SCHEDULED           → VIDEO_APPROVED       (human cancels the scheduled post)
  PUBLISHING          → PUBLISHED | PARTIALLY_PUBLISHED | FAILED   (worker: polls the publish results; PUBLISHED if every target succeeded, PARTIALLY_PUBLISHED for a mix, FAILED if none did)
  PARTIALLY_PUBLISHED → PUBLISHED            (human posts to the failed accounts by hand, then marks it published)
  REVISION_REQUESTED  → FAILED               (agent judges the failure unfixable)
  REVISION_REQUESTED  → TOPIC_PROPOSED | SCRIPT_READY | VOICE_READY   (after agent fixes, back to the rejected checkpoint)
```

---

## Human Checkpoints — NEVER Move a Video Out Of One Without Approval

A checkpoint is a **status** that only a human moves a video out of. That move *is* the approval:
once a human has advanced a video past a checkpoint, the work the next status calls for is
authorized. Do not stop and ask for it again.

On an install with **Auto Pilot** switched on, the approval at a checkpoint can be made by
Tubematic itself, for the projects the operator selected. That changes nothing for you. You still
never move a video out of a checkpoint yourself, and a video you find past a checkpoint is
authorized exactly as if a human had moved it — its comment thread says which it was.

- **`SCRIPT_READY`** — do NOT move a `SCRIPT_READY` video into `VOICING` yourself. ElevenLabs
  charges per character, non-refundable, so the human's move to `VOICING` is what authorizes that
  spend — and once they have made it, `VOICING` is ordinary agent work (see its row below).
  If a human explicitly asks you to approve a `SCRIPT_READY` video, first pick the voice: call
  `get_pipeline_status` and read `elevenlabs_voices` (the named roster, each voice with its own
  ElevenLabs `model_id`) and `elevenlabs_voice_id` (the default), and `get_video` for the voice the
  video already has. If the roster has 2 or more entries, list the names with their models and descriptions (marking
  the video's current voice) and ask which to use; with 0 or 1 entries there's no real choice, so
  skip the question. If a voice was chosen, call `update_video(video_id, voice_id=<chosen_voice_id>)`
  before advancing status. The script's pronunciation and pause markup was written for its voice's
  model, so a voice on a model that cannot speak it is refused with the reason — tell the human and
  offer to keep the current voice or request a revision (handled under **A revision that asks for a
  different voice** below); never rewrite the script at `SCRIPT_READY` yourself. In an unattended cron run there is no human to ask this of — leave `voice_id` alone:
  the video already carries the voice its script was written for (its domain's default voice, or
  the install default, recorded when the script was written).
- **`VIDEO_READY`** — do NOT publish. Wait for explicit human approval.
- **A different agent for the next step.** Only when a human explicitly asks for it: at any of the
  three checkpoints, call `update_video(video_id, agent_id=<id>)` with a live agent's id from
  `get_pipeline_status`'s `agents` — **before** the status change that hands the video on (approving
  or requesting a revision). It resets `agent_model` to that agent's default unless you pass one in
  the same call. It is refused once the video has left the checkpoint.

At every checkpoint: call `add_comment` explaining what was done and what decision is needed.

**Never advance Human-actionable statuses** (`TOPIC_PROPOSED`, `SCRIPT_READY`, `VIDEO_READY`) without an explicit user request — even though the MCP allows it.

---

## Per-Status Workflow

| Status | What to do |
|---|---|
| `TOPIC_APPROVED` | **First, the angle.** When `get_video`'s `angle` is empty (a person's own topic, or one filed before topics carried an angle), find the topic's angle as **tubematic-topic-research**'s section *The angle* says, from the topic brief and title you were given and nothing else, and record it: `update_video(video_id, angle=..., angle_kind=..., angle_score=...)`. No score floor applies here. If the subject has no honest angle, do not call `update_video` for the angle at all: `add_comment` that the topic has no angle, and carry on: never stop or refuse a video for lacking one. Say it once: when a comment on the video already says its topic has no angle, skip this step. When the video already has an angle, leave it as it is; a person saw it with the topic and approved it, and `update_video` refuses to replace it at this status. **Then, the style.** When `get_video`'s `style_routing.decided` is `false` (the video's `visual_style` is `auto`), invoke **tubematic-style-routing** to pick the video's style with `choose_visual_style` before anything else: the script is written for the style. If it cannot pick (the tool is missing on an older server), it leaves a comment and you stop with the video at `TOPIC_APPROVED`. When `decided` is `true`, skip this: Auto has picked already or a person chose the style. **Then, the inserts.** When `get_video`'s `insert_routing.decided` is `false`, invoke **tubematic-insert-routing** to decide with `choose_inserts` whether the script will use short insert scenes (a Code Scenes code card, a Format Packs message thread, list, quiz or headline) inside the main style, and which insert styles: the script marks its insert segments from that choice. When `decided` is `true`, skip this: inserts are chosen, the video's Inserts setting is None, or its main style takes none. If `get_video` has no `insert_routing` (an older server), go on without inserts. **Then, the formula.** When `get_video`'s `formula_routing.decided` is `false`, invoke **tubematic-formula-routing** to pick the script's formula with `choose_script_formula`: the structure the script is written in, chosen from the topic once the style is known. It returns `formula_pick`, which is a person's choice when a person made one. When `decided` is `true`, skip this: the formula is picked. If `get_video` has no `formula_routing` (an older server), the skill names a fallback formula and you go on. **Then** invoke **tubematic-script-writing-skill** to write the script. It is always installed and owns the whole scripting contract, including the case where the video has no script profile selected. It writes the script in the formula picked for the video (`formula_routing.pick`), and returns a segments list (`[{id, voice, visual}, ...]`, each optionally with a `beat`, and with an `insert` on a segment an insert style shows), the formula's id and the three openings it drafted, a publish title and description, and, in `pronunciation_mode == "respell"` (the default) or `"ipa"`, a possibly-empty list of new lexicon entries for recurring terms (one-off terms are already inline as `<respell as="...">word</respell>` or `<ipa ph="...">word</ipa>` tags in `voice`; in `pronunciation_mode == "phoneme"`, pronunciation fixes are inline `<phoneme>` tags instead and no lexicon-entry list is produced). On success: (1) call `update_video(video_id, script_segments=[...], publish_title=..., publish_description=..., formula_id=..., hooks=[...])` with the segments list exactly as produced — do not reformat or flatten it, `update_video` derives the flat `script` itself, and a segment's `voice_id` is the voice of the speaker the skill cast for that line — plus `voice_id=<the skill's pick>` in this same call when the skill picked the video's voice (its Step 1b; `get_video`'s `voice_pick` was `"agent"`), the publish title and description the skill wrote (`update_video` refuses a script without both), the picked formula as `formula_id` (`update_video` refuses any other) and the openings the skill drafted. The call returns `warnings`: advisory checks on the script's words that never refuse it. Handle them as the skill's hand-off step says: fix what is a real problem and write once more at most; (2) in `pronunciation_mode == "respell"` or `"ipa"` only, and only if the skill returned one or more new lexicon entries, call `upsert_pronunciation_lexicon(entries=[...])` — if the list is empty, **skip this call entirely**, never call it with `entries=[]`, since it hard-errors on an empty list; in `pronunciation_mode == "phoneme"`, skip this call entirely; (3) `add_comment` with a short summary: the formula and why it fits, the type of opening kept, the word count, and any warning left standing and why; (4) `set_video_status` → `SCRIPT_READY`. On failure (the script genuinely can't be written, or a downstream call errors): stay at `TOPIC_APPROVED` and `add_comment` explaining why — do not advance. |
| `TOPIC_REJECTED` | Terminal — the human flat-rejected the topic. Do nothing; stop processing this video. |
| `VOICING` | **Already authorized — voice it now.** A video only reaches `VOICING` because a human approved its script at `SCRIPT_READY` (or, on a re-voice, approved it there earlier — see the pronunciation row under **Handling REVISION_REQUESTED**). That move is the approval, both for the ElevenLabs spend and for sending the script to ElevenLabs. Do not ask for approval again, and do not stop to confirm the cost or the third-party disclosure: in a cron run nobody is present to answer, and a refusal wedges the video — it stays in `VOICING`, and every scheduled session picks it up and refuses it again. Call `generate_voice(video_id, script)` — same call shape as always. Internally, if the video has `script_segments`, the text actually sent to ElevenLabs is derived from the segments (joined `voice` text), not the flat `script` argument, which is otherwise ignored in that case; legacy videos with only a flat `script` are unaffected. Voice is resolved from the video's own `voice_id` (set at job creation, or by a human at the `TOPIC_PROPOSED` or `SCRIPT_READY` checkpoint) if present, else the install default — nothing to do here, `generate_voice` handles the fallback. It automatically saves paths and advances to `VOICE_READY`. |
| `VOICE_READY` | **Invoke the skill `get_video` names in `style.authoring_skill`.** It is **tubematic-scene-config** for `auto` and the scene styles, and a style's own skill for the styles that replace the scene system. **Insert scenes:** Code Scenes and Format Packs are insert styles, short scenes drawn over a main style's video, never a video's style. When `get_timeline` shows a segment whose `insert` is not `""`, the main style's skill places one insert inside it with **tubematic-inserts**, which has each insert's data written with the insert style's own skill (**tubematic-code-scenes** or **tubematic-format-packs**, section *As an insert*). **A Bean Explainer video** (`tubematic-bean-explainer`): the same shape, one cartoon-bean scene whose sections, shots, poses and props (from the library, or drawn for the video and previewed with `render_bean_props`) are data, then `validate_job` and `submit_render`; skip the image-floor checks in (1) too. **A Storybook Atlas video** (`tubematic-storybook-atlas`): the same shape again, one picture-book scene whose chapters, backdrops, people, the guide's walks, props (from the library, or drawn for the video and previewed with `render_storybook_props`) and plates are data, then `validate_job` and `submit_render`; skip the image-floor checks in (1) too. **An Under the Hood video** (`tubematic-under-the-hood`): the same shape, one scene whose plates (close-up photographs it makes with `generate_image` and checks with `read_image`, at most 12) and the labels, arcs, counters and presenter poses pinned to them are data, then `validate_job` and `submit_render`; the image floor in (1) does not apply, since every plate it plans has its photograph. **A Case File Story video** (`tubematic-case-file-story`): the same shape, one scene whose meters and beats (painted stills it makes with `generate_image` from the video's lead sheet and checks with `read_image`, at most 16, and the count, bars and term cards and the closing choice between them) are data, then `validate_job` and `submit_render`; the image floor in (1) does not apply, since every shot it plans has its still. **A Paper Diorama video** (`tubematic-paper-diorama`): the same shape, one scene whose sets (a paper room and a banner each), props in named slots (from the library, or built from paper pieces and previewed with `render_paper_props`), the critter's faces and the events between them are data, then `validate_job` and `submit_render`; skip the image-floor checks in (1), since it has no images. **An Archive and Engraving video** (`tubematic-archive-engraving`): the same shape, one scene whose beats (a dated title and one museum card each: engraved plates it makes with `generate_image`, bakes with `treat_image(..., "engraving")` and checks with `read_image`, at most 10; people as name cards with an emblem or initials, never a face; recreated documents) and the strikes, stamps, magnifiers and timeline between them are data, then `validate_job` and `submit_render`; the image floor in (1) does not apply, since every plate it plans has its engraving. **An Editorial Collage video** (`tubematic-editorial-collage`): the same shape, one paper-desk scene whose stations (a headline and one hero each: halftone prints and cut-out stickers it makes with `generate_image`, bakes with `treat_image(..., "print")` or `"sticker"` and checks with `read_image`, at most 10; typed index cards; counting figures) and the circles, highlights, stamps and arrows on them are data, and the code lays the desk out and moves the camera; people are named in words, never shown with a face; then `validate_job` and `submit_render`; the image floor in (1) does not apply, since every print it plans has its still. **A Storybook Reveal video** (`tubematic-storybook-reveal`): the same shape, one picture-book scene whose pages (a title and one painted picture each: a hero sheet made once and pages painted from it with `generate_image`, pencil plates baked with `treat_image(..., "pencil")`, all checked with `read_image`, at most 12 pictures) and the words each page's pencil wipes in and colour floods in on are data, then `validate_job` and `submit_render`; the image floor in (1) does not apply, since every page it plans has its picture. **A Puppet History video** (`tubematic-puppet-history`): the same shape, one scene whose cast of house puppets in era costumes and its beats (illustrated sets, document cards with stamps and strike-outs, maps of today's countries; hand props from the library, or drawn for the video and previewed with `render_style_props`) are data, then `validate_job` and `submit_render`; skip the image-floor checks in (1) too. **A Mid-century How-To video** (`tubematic-midcentury-howto`): the same shape, one scene whose title card, numbered steps, the presenter's poses and the objects he presses (from the library, or drawn for the video and previewed with `render_style_props`) are data, then `validate_job` and `submit_render`; skip the image-floor checks in (1) too. **A Comic Panels video** (`tubematic-comic-panels`): the same shape, one scene whose comic pages, panels, cast, balloons, caption boxes, sound effects and hits (props from the library, or drawn for the video and previewed with `render_style_props`) are data, then `validate_job` and `submit_render`; skip the image-floor checks in (1) too. **A Process Cast video** (`tubematic-process-cast`): the same shape, one scene whose cast of drawn parts, stations along the ground line, task cards, clones and camera moves (props from the library, or drawn for the video and previewed with `render_style_props`) are data, then `validate_job` and `submit_render`; skip the image-floor checks in (1) too. **A Night Signal video** (`tubematic-night-signal`): the same shape, one scene whose pictogram scenes (tableaux, a camera panel, a phone, RULE, case and steps cards, from the library or parts drawn for the video from flat shapes and previewed with `render_style_parts`) are data, then `validate_job` and `submit_render`; skip the image-floor checks in (1), since it has no images. **A Flat Vector Science video** (`tubematic-flat-vector-science`): the same shape, one scene whose shots (subjects with word-lit pills, ladders, zooms, descents and stages, props from the library or drawn for the video as still drawings and previewed with `render_style_parts`) are data, then `validate_job` and `submit_render`; skip the image-floor checks in (1), since it has no images. **An Isometric Infographic video** (`tubematic-isometric-infographic`): the same shape, one scene whose boards (props on tiles, routes, movers, pins, camera glides, lifts, cutaways, a readout and a legend, props from the library or built from the kit's solids and previewed with `render_style_parts`) are data, then `validate_job` and `submit_render`; skip the image-floor checks in (1), since it has no images. **A Code Walkthrough video** (`tubematic-code-walkthrough`): the same shape, one `CodeScenes` scene whose cards (one snippet each, its steps moving the highlight, opening an error callout, morphing the code into its fix and showing what it prints, the last output pane of each run in the sandbox) are data, then `validate_job` and `submit_render`; skip the image-floor checks in (1), since it has no images. **A Cartoon 3D Short** (`tubematic-cartoon3d`; also a video still at `auto` whose `resolved_renderer` is `cartoon_3d`, recorded before Auto picked styles): that skill writes the video's shots, camera, sets and cast as TypeScript against the renderer's kit (`write_scene_file`, one `CartoonShort` scene), looks at it with `cartoon_still`, takes it through the beat gate with the `cartoon_*` tools (judges are fresh subagents it spawns), synthesises its soundtrack, then `validate_job` and `submit_render` as below; skip the image-floor checks in (1), which are about generated images. Otherwise invoke **tubematic-scene-config skill** — it discovers reusable scenes in `installed/` and `generated/`, classifies every segment's visual treatment (photographic, hybrid, diagrammatic — see **Visual Treatment** below), generates images for the photographic and hybrid ones via `generate_image`, looks at each one via `read_image` before building the scene around it, authors any new scene TSX into `generated/{video_id}/`, then calls `write_scene_config(video_id, config)` to write `scene-config.json` and save `scene_config_path` in one call. **Image generation and scene authoring are co-equal productions — neither is subordinate to the other.** When it returns: (1) read the canvas and the per-segment treatment list it reports. That is the video's `visual_style` plus the canvas — and for `auto` (mixed scenes), which canvas the skill chose and why — if it did not say, send it back, because nothing downstream can explain what the video is otherwise. Then, **on a dark canvas only**, if it named any segment photographic or hybrid but no scene entry carries an image path, send it back to generate those images before anything else — a video about named characters, creatures, real places or one specific historical event with zero generated images is a defect, not a style choice, and `validate_job` cannot detect it (it only checks that image paths which *are* referenced resolve), so this check is yours. On a light canvas that floor does not apply, but its reason still does: a **named, specific** person, creature or place reported as a stick figure rather than a panel-framed image is the same defect, and is also yours to catch; (2) call `list_scene_files(source="generated", video_id=video_id)` to confirm all newly-authored scenes are present; (3) call `validate_job` and fix any errors it reports, then read its `warnings` — the text-layout audit measures real text rects in a browser, so an overlap or safe-zone warning is a measurement, not a guess, and is far cheaper to fix now than after a render; the picture warnings (a first frame with no subject or nothing moving, a turn, re-opening or payoff with nothing new on screen near its first word) are handled as the next section says; (4) **look at the video**: call `preview_frames(video_id, frames)` on the finished scene-config (frame 0, the first words of the turn and the payoff, the way in and out of each insert), fix what you see and look again, as the style's skill says; `submit_render` refuses with `preview_not_taken` until the current config has been looked at (a Cartoon 3D video is looked at with `cartoon_still`, which its beat gate already requires); (5) **have it judged**: call `judge_frames(video_id)`, which draws stills across the video and returns `judge_prompt`; start a fresh subagent whose whole prompt is that text, verbatim, call `judge_frames` again and repeat for the next judge until the status is PASS or FAIL (two judges must agree; you never answer the prompt or record a judge's answers yourself, and the tool's `how` says what to do when your agent has no subagents); on FAIL fix each finding, look again and judge again; `submit_render` refuses with `judge_not_passed` until the judges pass the video as it is now, and after three failed rounds it queues the video for a person to see (a 3D world video has its beat gate instead); (6) call `submit_render`. `submit_render` is a pure DB write — it just queues the video (`VOICE_READY → RENDER_QUEUED`) and returns immediately. The renderer (a separate always-on process) picks it up from there — **do not poll**. |
| `RENDER_QUEUED` | AUTO — do not take any action. The renderer will claim it (advancing to `RENDERING`) as soon as it's free; the renderer renders one video at a time, so this may sit for a while if another render is in progress. Fire and forget. |
| `RENDERING` | AUTO — do not take any action. The renderer renders the video and automatically advances to `VIDEO_READY`, `REVISION_REQUESTED`, or `FAILED` (its own render-crash retry cap exceeded). Fire and forget. |
| `REVISION_REQUESTED` | Read the comment(s), classify the revision, and route to the matching checkpoint — see **Handling REVISION_REQUESTED** below. If the failure is unfixable, escalate to `FAILED`. |
| `VIDEO_APPROVED` | **Human-owned — take no action.** Publishing to real social accounts is decided on the dashboard — by a human, or by Auto Pilot for the projects the operator put on it — and there is no tool here that can do it. Never advance this video yourself, and in particular never `set_video_status` it to `SCHEDULED`, `PUBLISHING`, `PUBLISHED` or `PARTIALLY_PUBLISHED` — that would mark a video as scheduled or published when nothing was ever posted. |
| `SCHEDULED` | AUTO — do not take any action. A human or Auto Pilot scheduled the post and postforme is holding it; the worker moves the video to `PUBLISHING` when its time comes. |
| `PARTIALLY_PUBLISHED` | **Human-owned — take no action.** The publish went out on some accounts and failed on others. The human posts it to the failed accounts by hand and marks it published on the dashboard. Never `set_video_status` it to `PUBLISHED` yourself — that hands it to the retention sweep, which can delete the file before the human has posted it. |
| `FAILED` | Terminal — unrecoverable failure. Do nothing; stop processing this video. |

---

## Visual Treatment — what a `visual` brief must say

Every segment's `visual` brief commits that beat's treatment, and the treatment follows the beat's
**subject**, not the writer's habit:

- **Subject the viewer wants to *see*** — a named character or real person, a creature or animal, a
  real place or structure, one specific dramatic or historical moment, or a mood/establishing beat →
  write a **photographic/illustrative** brief: name the subject, the moment, the framing, the light.
  `"Aemond on Vhagar breaking through low cloud over the burning field, low angle, hard backlight"`,
  not `"dragon icon on an overhead map"`.
- **Subject the viewer wants to *track*** — a process with discrete stages, a before/after
  comparison, a mechanism or dataflow, counts, timing, cause and effect, code or terminal output →
  write a **diagrammatic** brief. `"cut to terminal showing whoami output"`,
  `"memory-allocation diagram, 4 boxes filled of 8"`.
- **Both** — the exception, not the usual case. Only when the viewer must follow structure the
  narration doesn't give them: *which* way, *what order*, *how many*. Say both in one brief:
  `"photographic wide of the castle and coastline, animated march-route arrow drawn over it"`. A
  battle, ambush, siege, duel, expedition or assassination is **never a bare diagram** — but it is
  photographic by default, and only earns drawn-on structure when the beat turns on *where* or *in
  what order*. If the brief would only be adding an arrow to make the beat feel busy, or to repeat
  in a picture what the `voice` line already says, write it photographic and leave it alone.

A brief that reduces a named character, creature or real place to an icon, silhouette or marker on a
diagram is a defect: it tells `tubematic-scene-config` to draw a shape where the viewer expects the
thing itself. That skill may reclassify a brief by subject, but never make it guess.

**Where stick figures are permitted** — `visual_style` is `"auto"`, the mixed scene
system — there is a fourth treatment: a beat about a **generic role** ("the user",
"an attacker", anyone in a hypothetical or a walkthrough) is drawn as a posed stick figure, and its
brief names the action and the emotion rather than the photography:
`"scientist at a console, shocked, red alert pops in"`. That is a carve-out for generic roles only;
the rule directly above is unchanged, and a named, specific subject is still a real generated
image.

For the scene styles `visual_style` is a **permission set, not a look**. `motion_graphics`
is a restriction — on the canvas, and on whether figures may appear at all.
`cartoon_3d` is a different renderer altogether: one painted 3D world written as code for that video
by the **tubematic-cartoon3d** skill against the renderer's kit, with no other scene components,
offered only while a renderer's GPU is working. `low_poly_skit` is the same engine with a flat-shaded
toy-people look, written as code by the **tubematic-lowpoly-skit** skill, and it renders without a GPU. `bean_explainer` replaces the scene system too: the
whole video is one cartoon bean reacting pose by pose among props, written as data by the
**tubematic-bean-explainer** skill, with no images.
`storybook_atlas` replaces it too: the whole video is one picture book told in chapters, written as
data by the **tubematic-storybook-atlas** skill, with no images.
`under_the_hood` replaces it too: the whole video is close-up photographs of one object with labels
pinned to its parts and a house presenter, written as data by the **tubematic-under-the-hood** skill.
`case_file_story` replaces it too: the whole video is a second-person suspense story in painted stills
with a meter row and number cards, written as data by the **tubematic-case-file-story** skill.
`paper_diorama` replaces it too: the whole video is a playful explainer in paper rooms with cut-paper
props and a house critter, written as data by the **tubematic-paper-diorama** skill, with no images.
`archive_engraving` replaces it too: the whole video is a grave history told as museum cards on
parchment (engraved plates it makes with `generate_image` and `treat_image`, people as name cards,
recreated documents), written as data by the **tubematic-archive-engraving** skill.
`editorial_collage` replaces it too: the whole video is a news or incident story pinned to a paper desk
(clippings, halftone prints and cut-out stickers it makes with `generate_image` and `treat_image`,
typed index cards, counting figures), written as data by the **tubematic-editorial-collage** skill.
`storybook_reveal` replaces it too: the whole video is a told tale on picture-book pages, each page's
painted picture revealed in pencil and then in colour (a hero sheet and pages it makes with
`generate_image`, pencil plates with `treat_image`), written as data by the
**tubematic-storybook-reveal** skill.
`puppet_history` replaces it too: the whole video is house puppets in era costumes acting "you are now a..."
history on sets, cards and maps, written as data by the **tubematic-puppet-history** skill, with no
images.
`midcentury_howto` replaces it too: the whole video is a 1950s classroom-film presenter walking
through numbered steps, written as data by the **tubematic-midcentury-howto** skill, with no images.
`comic_panels` replaces it too: the whole video is comic pages read panel by panel, with a hero, a
villain, balloons and sound effects, written as data by the **tubematic-comic-panels** skill, with no
images.
`process_cast` replaces it too: the whole video is a cast of drawn parts with faces acting out a
process station by station, written as data by the **tubematic-process-cast** skill, with no images.
`night_signal` replaces it too: the whole video is a deadpan warning in glowing pictograms on black,
one red threat per scene, written as data by the **tubematic-night-signal** skill, with no images.
`code_walkthrough` replaces it too: the whole video is a run of code cards read as the narration explains
each snippet, the code changing step by step and ending on its output, written as data by the
**tubematic-code-walkthrough** skill, with no images.
`flat_vector_science` replaces it too: the whole video is flat glowing subjects drifting in the dark,
showing how big, deep or far, written as data by the **tubematic-flat-vector-science** skill, with no images.
`isometric_infographic` replaces it too: the whole video is one thing's journey across an isometric
board of flat blocks, written as data by the **tubematic-isometric-infographic** skill, with no images.
`code_scenes` and `format_packs` are **insert styles**, never a video's style (a Code Walkthrough video
hosts Format Packs but not Code Scenes, because its cards already are code cards): a short Code Scenes
code card or Format Packs message thread, list, quiz or headline shown over the main style inside a
segment the script marked, placed by the **tubematic-inserts** skill and written as data by the
insert style's own skill (**tubematic-code-scenes**, **tubematic-format-packs**).
`auto` means the person left the style to you: at `TOPIC_APPROVED` the
**tubematic-style-routing** skill picks a style from `style_routing.candidates`, and a picked style
becomes the video's `visual_style`, so everything after the pick follows that style as if a person
had chosen it. When no style clearly fits, it keeps `auto`, the mixed scene system: no restriction,
and the scene-config skill settles the canvas at `VOICE_READY`.

**A permission is not an instruction, and this is yours to enforce.** A video that uses every
vocabulary because `auto` allowed it is a defect — it reads as three half-finished videos spliced
together, not as a rich one. When the scene-config skill hands back a mixed treatment list, make it
justify each vocabulary in one sentence. If a treatment appears in a single beat with no reason you
would accept, send it back to build that beat in the vocabulary the rest of the video already uses.

---

## Handling REVISION_REQUESTED

`REVISION_REQUESTED` is a single status covering several distinct kinds of revision. Read `get_video`'s comment thread and which fields are already populated to classify which stage is being revised, then route back to that stage's checkpoint — never skip ahead of a human checkpoint on the way back:

Check the **Pronunciation revision** and **Pacing revision** rows before the ones below them — `video_path` and
`voice_file_path` are populated in those cases too, but the fix and target status are different from
a generic render/script rewrite.

| Signal | Classification | What to do |
|---|---|---|
| No `script` yet, or the human comment is about the topic itself | **Topic revision** | Revise the proposal with `update_video`: a new `title`, and a new angle (`angle`, `angle_kind` and `angle_score` together, found as **tubematic-topic-research**'s section *The angle* says) when the comment asks for a different way into the topic or says the angle is weak. Then `set_video_status` → `TOPIC_PROPOSED` |
| `script` populated, no `voice_file_path` yet, or the comment is about the script content (not specifically a mispronunciation — see the row below) | **Script revision** | Rewrite the script via the script-writing skill, regenerating **both** the segments and (in `respell` or `ipa` mode, if applicable) any lexicon entries coherently — never patch just the `voice` text of one segment while leaving its `visual` note stale, or vice versa; treat each segment as a single unit to re-derive together, re-deriving each segment's `visual` per **Visual Treatment** below. Pause markup is part of that unit: re-derive it with the rewritten `voice` rather than carrying old break tags across a rewrite, since their placement was tied to the old phrasing. Rewrite the publish title and description from the new script too. The script keeps the video's formula (`formula_routing.pick`). When the comment asks for a different way into the topic, rewrite the angle first (`update_video(angle=..., angle_kind=..., angle_score=...)`), then write the script from the new one. Invoke **tubematic-formula-routing** before the rewrite in three cases: the comment asks for a different structure, the angle was rewritten for this revision, or the video has no formula this version knows (`formula_routing.pick` is empty and the stored `formula_id` is empty or not among `formula_routing.candidates`: a video scripted before formulas were picked, or in a formula a later version dropped). When the comment asks for another structure but `formula_routing.choice` is set, a person chose the formula: keep it, and say in your comment that the chosen formula was kept and that the person can take the runner-up at Script Ready. The skill drafts its openings again. Then `update_video(script_segments=[...], publish_title=..., publish_description=..., formula_id=..., hooks=[...])`, handling its `warnings` as in the `TOPIC_APPROVED` row, and in `respell` or `ipa` mode only, if the regenerated lexicon-entry list has one or more entries, `upsert_pronunciation_lexicon(entries=[...])` (skip entirely if empty, per the `TOPIC_APPROVED` rule above), then `set_video_status` → `SCRIPT_READY` |
| `voice_file_path` populated and either a human comment reports a mispronunciation (a name, term, or acronym audibly wrong) **or** the AI review returned a `mispronunciation` must-fix | **Pronunciation revision** | The script text itself is not wrong, so don't rewrite it. Call `upsert_pronunciation_lexicon(entries=[{"term": ..., "respell": "..."}])` with a corrected respelling — this is an upsert, so it overwrites any existing entry for that term — or, for a one-off term not worth a global lexicon entry, edit the segment's `voice` via `update_video(script_segments=[...])` to add/fix an inline `<respell as="...">word</respell>` tag — resending every segment's `voice_id` as `get_video` shows it, and choosing the markup of a segment that has its own `voice_id` by that voice's `pronunciation_mode` in `get_pipeline_status`'s `elevenlabs_voices` — passing the current `publish_title` and `publish_description` from `get_video` unchanged, since `update_video` refuses a script without them. If they are blank there (a video scripted before these existed), write both from the script per the script-writing skill instead — `update_video` refuses blanks too. Leave `formula_id` and `hooks` out of that call, whether or not the video has them: the words are unchanged, so the record stored with the script is kept, and the call returns no `warnings`. Compare the audio's reported defect against the video's `tts_text` (what was actually sent) before choosing the new respelling — if the old one was already correct and simply wasn't honored, a different spelling of the same sound is the fix, not the same one again. **If the old respelling was hyphenated (`Day-mon`), that is almost certainly why it wasn't honored — ElevenLabs does not speak hyphenated respellings correctly. Rewrite it as one plain word spelling the same sound (`Daymon`).** When the `pronunciation_mode` of the voice that speaks the segment is `ipa` (from `get_video` for the video's voice; its model is `eleven_v3` or `eleven_v4`), the better retry for a one-off term is an inline `<ipa ph="...">word</ipa>` tag per the script-writing skill; if the term already had one, correct the transcription (stress marks, a vowel) instead of re-sending the same one — IPA on these models is not 100% consistent, so one failure does not prove the transcription wrong, but an identical retry is a paid re-voice spent on the same odds. Then `set_video_status` → `VOICING`. **In a scheduled run scoped to one video and one stage, end the session here** — do not call `generate_voice`: the voicing and the scene work each run in a session of their own, and doing them here would record their cost as this revision's. In any other run, call `generate_voice` again. This re-voice is already authorized — by the script approval the human gave at `SCRIPT_READY`, whose text you have not changed — so do not ask for approval again. Re-voicing re-charges ElevenLabs and produces a **new `timeline.json`**, so the old frame spans no longer apply: continue through the normal `VOICE_READY` flow afterwards (re-derive the scene config against the new timeline, `validate_job`, `preview_frames`, `judge_frames`, `submit_render`) rather than re-submitting the existing config. If the same review also returned non-pronunciation must-fix items, apply those scene fixes in that same `VOICE_READY` pass. Note in `add_comment` that the video keeps its old audio and rendered video until the re-voice and re-render complete. |
| `voice_file_path` populated and the only complaint is the pace: a human comment says the voice is too fast or too slow | **Pacing revision** | Do not touch the script or the voice. Pick the new speed per the script-writing skill's Step 9b, starting from the speed the audio was made at, `get_video`'s `voiced_speed` (else `effective_voice_speed`), 0.05 to 0.1 a step, 0.9 to 1.25, and write it with `update_video(video_id, voice_speed=...)`. Then `set_video_status` → `VOICING`. The re-voice re-uses the recording the last voicing kept and only changes its speed, so it costs no ElevenLabs credits (`generate_voice` returns `credits: 0` and `reused_recording: true`). A video voiced before Tubematic 2.3.0 has no kept recording: its re-voice is a normal paid one, so say so in your `add_comment`. **In a scheduled run scoped to one video and one stage, end the session here**, as for a pronunciation revision. The new speed makes a new `timeline.json`: continue through the normal `VOICE_READY` flow (re-derive the scene config against it, `validate_job`, `preview_frames`, `judge_frames`, `submit_render`). |
| `scene_config_path`/`video_path` populated, or the comment is a render failure or AI-review feedback with no `mispronunciation` must-fix | **Animation/render revision** | Invoke the `tubematic-scene-config` skill and take its **Revising an Existing Video** branch — this is an edit to the scenes that exist, not a new video on the same topic. It reads the current config with `get_scene_config` and the faulted scenes with `read_scene_file`, rewrites **only** those via `write_scene_file`, and writes the config back with every other entry carried through unchanged. Do not let it re-run the 1–8 authoring workflow here: that discards every frame span, `src`, image and prop the previous round got right, and re-charges for images that were never the problem. Then `set_video_status` → `VOICE_READY`, re-validate with `validate_job`, look again with `preview_frames` (the rewritten config has not been looked at, so `submit_render` refuses until it is), have the changed video judged again with `judge_frames` (a verdict is for the video as it was), then `submit_render`. The scene-work claim taken by the first of these calls (while still `REVISION_REQUESTED`) spans this whole re-entry — the `→ VOICE_READY` transition deliberately does not release it, so `submit_render` at the end still succeeds for the same session. |

**A revision that asks for a different voice.** The human names a voice in the comment. Take it
from `get_pipeline_status`'s `elevenlabs_voices` — each entry carries its `model_id` and
`pronunciation_mode`. If no roster voice matches, do not guess: `add_comment` listing the roster
voices, change nothing, and `set_video_status` → `SCRIPT_READY` so the human can pick there. If one
matches, first try `update_video(video_id, voice_id=<new>)` on its own: it succeeds when the new
voice's model can speak the stored script, and that alone is the fix — `add_comment`, then
`set_video_status` → `SCRIPT_READY`. If it is refused, the script's markup belongs to the old model
and must be rewritten for the new one: treat it as a **Script revision**, telling the script-writing
skill to write for the new voice, then pass `voice_id=<new>` **and** the rewritten
`script_segments` — with `publish_title` and `publish_description`, as every script write carries —
in the **same** `update_video` call. The voice alone stays refused while the old
script is stored, and the script alone is checked against the old voice, so neither order of two
separate calls works. Then `set_video_status` → `SCRIPT_READY`: a new voice is a new voicing spend,
which only the human approves, even when the video had been voiced before.

For an AI-review revision, `get_video`'s `gemini_feedback` field (not just the comment) carries the
full review: an **overall** critique, **must-fix** errors (blocking — each names the offending
**scene**, a **timestamp**, and a **suggested fix**), and **suggestions** (non-blocking improvement
ideas, which may be empty). Fix every must-fix item first — that scene, not the
pipeline in general — then apply the suggestions in the same revision pass rather than deferring
them; a review with zero must-fix but non-empty suggestions still arrives as `REVISION_REQUESTED`
and still deserves a real revision, not a pass-through re-submit. The comment also states which
review number this is out of the cap (e.g. "AI review 1 of 1") — past the cap, the AI review
runs one final time, writes its feedback, and accepts the render as `VIDEO_READY` regardless of
what it found, so there is no further automatic round to lean on.

One must-fix type does **not** belong to the animation/render path: `mispronunciation`. The review
is given both the authored script and the exact text sent to ElevenLabs, so a finding under this
type means the *audio* is wrong, never the scene — take the **Pronunciation revision** row above
(fix the lexicon or the inline `<respell>` / `<ipa>`, re-voice, then re-derive the scene config against the
new timeline). Editing scene TSX in response to it changes nothing about what is heard. A
deliberate respelling is not itself a defect — the review is told the two script forms may
legitimately differ — so treat such a finding as a genuine pronunciation error rather than
reverting the respelling that caused the difference.

If a render-failure comment describes something you cannot fix by editing scenes (e.g. a renderer/infrastructure error rather than a scene bug), do not keep retrying — call `set_video_status` → `FAILED` with an `add_comment` explaining why it's unfixable. In every case, `add_comment` explaining what was fixed (or why it couldn't be) before moving on.

---

## Error Handling

- **Render failure** — the renderer sets the video to `REVISION_REQUESTED` with an error comment (or `FAILED` directly if its own render-crash retry cap was already exceeded). Read the comment; if fixable, fix the scene TSX before re-submitting — otherwise escalate to `FAILED` (see **Handling REVISION_REQUESTED**). A renderer crash/restart mid-render is handled separately and automatically (the renderer requeues it to `RENDER_QUEUED` on its own startup reconcile) — no agent action needed for that case.
- **AI-review feedback** — the AI review sets the video to `REVISION_REQUESTED` whenever the review has any must-fix errors or suggestions, with a comment summarizing both (full detail in `gemini_feedback`). Fix the must-fix items first, then apply the suggestions, before re-submitting — see **Handling REVISION_REQUESTED**. A `mispronunciation` must-fix routes to the pronunciation path there, not a scene edit.
- **`generate_voice` error** — call `add_comment` with the error and leave the video at `VOICING`; it is already there, so do not call `set_video_status`. Re-writing the same status changes only `updated_at`, which is the clock the worker uses to flag a video stuck in `VOICING` to the human.
- **`validate_job` errors** — fix all reported issues (missing scene files, TypeScript errors) before calling `submit_render`.
- **`validate_job` warnings** — advisory, and they never block `submit_render`, but do not ignore them. Most come from the text-layout audit, which renders settled frames in a real browser and measures real text rects, so "overlaps by 73% of the smaller box" or "crosses bottom (y=1900 > 1750)" is measured fact. Each names the scene, the frame, and the text, which is enough to find the element in your own TSX. Fix them and re-run `validate_job` before submitting; a render plus an AI-review round costs far more than the edit. If a warning looks wrong, say so in `add_comment` rather than silently submitting — a false positive is a bug worth reporting. One warning is expected and not a defect: `audit skipped: an audit for <id> is already running`.
- **Picture warnings from `validate_job`** — the ones starting "First frame" (the first frame shows nothing but text or a backdrop, nothing moves in it, or a style's opening has no subject) and "The turn", "The re-opening" or "The payoff" (nothing new on screen near that segment's first word). They check what the authoring skill's opening-and-beats rules ask for. A picture is a judgement, so fix the ones that name a real miss and re-validate **once**; never loop on them, and say in `add_comment` why any one stands.
- **`set_video_status` returns `status_mismatch`** — the video already moved on (human action or concurrent agent). Stop processing it — treat as success.
- **`generate_image`/`write_scene_file`/`write_scene_config`/`submit_render` return `scene_work_claimed`** — another agent session is already doing scene work on this video right now. Stop processing it immediately — do not retry — and move on to another workable video, or end the session if the run is scoped to one video; the claim expires on its own if that session stalls.
- **Any unrecoverable error** — call `add_comment` explaining the failure and stop. Never silently swallow errors.

---

## User-Invocable Commands

| Command | What to do |
|---|---|
| `/tubematic` | List all available Tubematic commands |
| `/tubematic-status` | Call `get_pipeline_status` + `list_videos`, format a readable summary |
| `/tubematic-submit-new-job` | Score topic (rubric below), find its angle (**tubematic-topic-research**, *The angle*; a topic with none is still filed), match-or-create a domain, `create_video(strategy="manual", angle=..., angle_kind=..., angle_score=...)` + `add_comment` |
| `/tubematic-add-topic` | Call `upsert_project` with `is_curriculum_seed=True` to add a curriculum seed domain |
| `/tubematic-pause-domain` | Call `set_project_status(project_id, "paused")` |
| `/tubematic-resume-domain` | Call `set_project_status(project_id, "active")` |
| `/tubematic-list-strategies` | Call `get_research_strategies`; also call `list_projects` and show seed domains |
| `/tubematic-set-strategy` | Call `set_research_strategies` with the parsed list |
| `/tubematic-dashboard-status` | Run `docker compose ps` + `curl http://localhost:4000/health` |
| `/tubematic-pause` | Call `pause_pipeline` |
| `/tubematic-resume` | Call `resume_pipeline` |

---

## Producibility Scoring (for `/tubematic-submit-new-job`)

Minimum score of 5 required. Do not create a video below this threshold. Sum the signals below and
clamp to 0–10; a topic scores on whichever track fits, and scoring on both simply means the topic is
rich on both tracks — it is not a treatment decision. How any given beat is *shown* is decided
per-beat downstream by `tubematic-scene-config`, and for a topic with real subjects in it that is
usually photographic. A topic that scores on the PHOTO track should be written up photographically
(name the subject, the moment, the framing), not as an abstract diagram — see **Visual Treatment**
above.

**DIAGRAM track**

| Signal | Points |
|---|---|
| Step-by-step process with discrete stages | +2 |
| Before/after comparison | +2 |
| Countable elements (≤ 12) | +2 |
| Flow diagram or state machine | +2 |
| Terminal / scriptable output | +1 |

**PHOTO track**

| Signal | Points |
|---|---|
| Named character, real person, creature or animal | +2 |
| Specific real place, structure, or distinctive physical object | +2 |
| One specific dramatic or historical moment | +2 |

**Penalties**

| Signal | Points |
|---|---|
| Live / unpredictable output | −3 |
| Scores zero on both tracks | −3 |
| Requires real footage that can't be generated as a still | −2 |
