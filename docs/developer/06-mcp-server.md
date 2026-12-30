# The MCP Server

The MCP server is the agent's interface to the pipeline. Every status change, every paid API call
and every file an agent writes goes through one of its tools. The agent has no database handle and
no shell access to the job directories.

The server is `mcp/server.py`. It runs in the `tubematic-mcp` container and serves HTTP on port
4100.

---

## Connecting

Every request to `/mcp` carries `Authorization: Bearer <mcp_token>`, and a request without it gets
`401`. The token is the file `~/.tubematic-data/secrets/mcp_token`. No agent's configuration holds
the token. Each CLI reads the file when it connects, so a rotated token needs no re-registration.

| Agent | How it reads the token |
|---|---|
| Claude Code | `headersHelper` runs `scripts/mcp_auth_header.py`, which prints the header, on every connection |
| Codex | `http_headers_helper` in `config.toml` runs the same script |
| OpenCode | `headers: {"Authorization": "Bearer {file:<path to mcp_token>}"}`, which OpenCode resolves itself |

Register the server with the installer, which runs the agent CLI's own registration command:

```bash
python3 onboard.py --install-agent <agent>
```

- Claude Code is registered at user scope, or at local scope in the agent's workspace for a
  project-scope install.
- Codex is registered globally, because its CLI has no scope flag.
- OpenCode is registered with `--global` at user scope, and in the workspace's own `opencode.json`
  at project scope. The installer also sets `codemode: false` on the server entry. With OpenCode's
  Code Mode on, the tools are hidden behind its `search`/`execute` sandbox.

See [The Agent Layer](07-agent-layer.md#deployment) for the rest of the deployment. Restart the
agent session after you add or re-add the server, because a session reads tool schemas once, at
its start.

The `401` carries a bare `WWW-Authenticate: Bearer`, and the server has no `/.well-known/oauth-*`
route. The verifier (`mcp/server.py::_BearerToken`) is built with no `base_url`, because a client
that finds OAuth discovery starts a browser login that an unattended agent run cannot finish.
Importing `mcp/server.py` needs no secret. Its entry point reads the token, and a missing token
file stops the server from starting.

The server is built on [FastMCP](https://github.com/jlowin/fastmcp) and started with
`transport="http"`, the streamable-HTTP protocol. It is the container's foreground process, so if it
dies the container exits and the restart policy brings it back. A healthy `tubematic-api` in
`docker compose ps` says nothing about the tools. Check `tubematic-mcp`.

### Readiness

`GET /health` returns `{"status": "ok"}`, the same shape as the Flask API's route. It is a FastMCP
custom route served beside `/mcp`, and the container's Compose healthcheck curls it. Custom routes
sit outside FastMCP's auth, so it needs no token. It does not touch the database, so it reports
one thing: the process accepts connections.

### What it mounts

The container mounts the database, the job directory and the generated scene tree for its tools, and
the sandbox spool at `/sandbox` for `run_code`. It also mounts the log directory and the backup directory, because any process may be the one that
migrates the database and must write the backup first (see
[Infrastructure](16-infrastructure.md#backups)).

It has no `output_videos` mount, because no tool reads or writes rendered output, and no host clock
mount, because no tool formats a local timestamp. This server compiles agent-authored scene code
and renders it in a headless browser (the text audit in `validate_job`), so add a mount only for a
tool that needs it.

### Environment

| Variable | Default | Purpose |
|---|---|---|
| `TUBEMATIC_DB` | `/data/tubematic.db` in the container | SQLite database file |
| `TUBEMATIC_JOBS_DIR` | `/jobs` in the container | Per-video working files |
| `MCP_PORT` | `4100` | Listen port |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Model for topic mining |
| `GEMINI_BASE` | `https://generativelanguage.googleapis.com/v1beta` | Gemini text endpoint |
| `TUBEMATIC_STILLS_SERVER` | `http://tubematic-renderer:4455` (set in Compose) | Stills server for the Cartoon 3D tools and `preview_frames` |
| `TUBEMATIC_SANDBOX_DIR` | `/sandbox` (set in Compose) | The spool folder shared with the code sandbox. Unset, `run_code` answers `sandbox_unavailable` |

API keys are settings. `generate_voice` reads `elevenlabs_api_key` and, for a voice on the install's
own speech server, `speech_api_url` and `speech_api_key`. `generate_image` and
`generate_character` read `openai_api_key`, and `mine_youtube_topics` reads `gemini_api_key`, from
the settings table on every call. Each key falls back to the same-named environment variable when
the row is empty. A key rotated on the dashboard therefore applies to the next tool call with no
restart.

---

## The 66 tools

A tool that refuses a call returns `{"error": …}`. Four tools call a paid provider: `generate_voice`
(ElevenLabs, unless every voice of the video is on the install's own speech server), `generate_image` and `generate_character` (OpenAI) and `mine_youtube_topics`
(Gemini). Six tools take [the scene-work claim](#the-scene-work-claim).

### Video tools

| Tool | Purpose |
|---|---|
| [`list_videos`](#list_videos) | List videos that are not archived |
| [`get_video`](#get_video) | One video with its comments, voice and availability flags |
| [`create_video`](#create_video) | File a topic at `TOPIC_PROPOSED` |
| [`set_video_status`](#set_video_status) | Guarded status write |
| [`update_video`](#update_video) | Partial update: script, publish text, voice, agent, style |
| [`record_video_idea`](#record_video_idea) | Record a Freestyle video's idea, its three pictures, before the script |
| [`choose_inserts`](#choose_inserts) | Record which insert styles the script may use, for a video in a style a person chose |
| [`choose_script_formula`](#choose_script_formula) | Record the script formula, after the idea and before the script |
| [`add_comment`](#add_comment) | Add an agent comment |

### Domain tools

| Tool | Purpose |
|---|---|
| [`list_projects`](#list_projects) | Every domain, with its topic count and cap |
| [`list_project_topics`](#list_project_topics) | Every topic ever filed in a domain |
| [`upsert_project`](#upsert_project) | Create a domain or change some of its fields |
| [`set_project_status`](#set_project_status) | Pause or activate a curriculum seed |

### Script, voice and profile tools

| Tool | Purpose |
|---|---|
| [`upsert_pronunciation_lexicon`](#upsert_pronunciation_lexicon) | Add or replace install-wide respellings |
| [`remove_pronunciation_lexicon`](#remove_pronunciation_lexicon) | Remove respellings by term |
| [`generate_voice`](#generate_voice) | Voice the script: `audio.mp3` and `timeline.json` |
| [`list_script_profiles`](#list_script_profiles) | The profiles a video can be written in |
| [`get_script_profile`](#get_script_profile) | One profile's style markdown |
| [`get_script_profile_transcripts`](#get_script_profile_transcripts) | The transcripts of a pending profile |
| [`complete_script_profile`](#complete_script_profile) | Store a finished profile as `READY` |

### Image tools

| Tool | Purpose |
|---|---|
| [`generate_image`](#generate_image) | Generate a scene image |
| [`generate_character`](#generate_character) | Generate a transparent character cut-out |
| [`treat_image`](#treat_image) | Bake a style's look into a generated still, as a new PNG |
| [`read_image`](#read_image) | Return a stored image as a picture |

### Code tool

| Tool | Purpose |
|---|---|
| [`run_code`](#run_code) | Run a short Python, JavaScript or TypeScript program in the code sandbox and read its output and files |

### Scene and render tools

| Tool | Purpose |
|---|---|
| [`write_scene_file`](#write_scene_file) | Write one generated scene or Cartoon 3D module |
| [`read_scene_file`](#read_scene_file) | Read one scene's source |
| [`delete_scene_file`](#delete_scene_file) | Delete one generated scene or module |
| [`list_scene_files`](#list_scene_files) | List generated and installed scenes |
| [`render_bean_props`](#render_bean_props) | Render a Bean Explainer video's own props as a picture |
| [`render_storybook_props`](#render_storybook_props) | Render a Storybook Atlas video's own props as a picture |
| [`render_paper_props`](#render_paper_props) | Render a Paper Diorama video's own props as a picture |
| [`render_style_props`](#render_style_props) | Render a Puppet History or Mid-century How-To video's own props as a picture |
| [`render_style_parts`](#render_style_parts) | Render a Night Signal, Flat Vector Science or Isometric Infographic video's own parts as a picture |
| [`write_scene_config`](#write_scene_config) | Validate and write `scene-config.json` |
| [`preview_frames`](#preview_frames) | Render chosen frames of the composed scene as pictures |
| [`judge_frames`](#judge_frames) | Draw stills across the video and write the prompt for the frame judges |
| [`judge_read_frame`](#judge_read_frame) | Return one still the frame judge drew |
| [`judge_frames_record`](#judge_frames_record) | Record one judge's answers |
| [`get_scene_config`](#get_scene_config) | Read `scene-config.json` |
| [`get_timeline`](#get_timeline) | Read `timeline.json` |
| [`get_style_guide`](#get_style_guide) | The guide of the installed external style a video is drawn in |
| [`validate_job`](#validate_job) | Run the pre-render checks |
| [`submit_render`](#submit_render) | Queue the video for rendering |

### Style install tools

| Tool | Purpose |
|---|---|
| [`stage_style_install`](#stage_style_install) | Stage an external style package for a person to install |
| [`read_style_install_file`](#read_style_install_file) | Read one text file of a staged package |
| [`audit_style_install`](#audit_style_install) | Record the agent's audit of a staged package |

### Mascot tools

| Tool | Purpose |
|---|---|
| [`get_mascot_job`](#get_mascot_job) | The brief for the mascot version being built |
| [`render_mascot_sheets`](#render_mascot_sheets) | Store drawing code and render one model sheet |
| [`submit_mascot`](#submit_mascot) | Hand the mascot to a human for review |

### Cartoon 3D tools

| Tool | Purpose |
|---|---|
| [`cartoon_kit_list`](#cartoon_kit_list) | List the kit's source files |
| [`cartoon_kit_read`](#cartoon_kit_read) | Read one kit file |
| [`cartoon_still`](#cartoon_still) | Render up to six frames as pictures |
| [`cartoon_read_still`](#cartoon_read_still) | Return one stored still |
| [`cartoon_beat_gate`](#cartoon_beat_gate) | Render one still per beat and write the judges' prompt |
| [`cartoon_beat_gate_record`](#cartoon_beat_gate_record) | Record one judge's answers |
| [`cartoon_soundtrack`](#cartoon_soundtrack) | Synthesise the soundtrack and mix it under the voice |

### Research and pipeline tools

| Tool | Purpose |
|---|---|
| [`get_pipeline_status`](#get_pipeline_status) | Counts, roster, agents, spend, live claims |
| [`pause_pipeline`](#pause_pipeline) | Pause the pipeline |
| [`resume_pipeline`](#resume_pipeline) | Resume it |
| [`get_research_strategies`](#get_research_strategies) | The active research modes |
| [`set_research_strategies`](#set_research_strategies) | Replace the active research modes |
| [`get_mining_sources`](#get_mining_sources) | The YouTube URLs mining reads |
| [`set_mining_sources`](#set_mining_sources) | Replace that list |
| [`mine_youtube_topics`](#mine_youtube_topics) | Ask Gemini for spin-off topics and file them |
| [`mark_research_done`](#mark_research_done) | Record when research last finished |

### From `TOPIC_APPROVED` to `RENDER_QUEUED`

The calls one video takes when it has no mascot and is not Cartoon 3D:

1. `get_video(video_id)` returns the status, the comments, the `pronunciation_mode` to write for
   and the `script_profile_id`.
2. `record_video_idea(video_id, idea)` records a Freestyle video's idea, when `idea_owed` is `true`. The
   script is then written from it.
3. `choose_inserts(video_id, inserts, reason)` records which insert styles the script may mark
   segments with, when `insert_routing.decided` is `false`; `[]` is a common answer. A Freestyle
   video has nothing to decide here.
4. `choose_script_formula(video_id, formula, reason, runner_up)` records the script formula,
   when `formula_routing.decided` is `false`. The script is then written in the returned
   `formula_pick`.
5. `get_script_profile(profile_id)` returns the style to write in, if the video names a profile.
6. `update_video(video_id, script_segments=[…], publish_title=…, publish_description=…,
   formula_id=…, hooks=[…])` stores the script, the text the video is posted with, the picked formula
   and the openings the script was built on. It returns `warnings`, which the agent reads before it
   moves on. The call also carries `voice_id` when `get_video`'s `voice_pick` was `agent` and the
   writer picked a voice other than the install default.
6. `upsert_pronunciation_lexicon(entries=[…])` registers recurring terms, if the script has any.
7. `add_comment(video_id, "agent", …)` says what was written.
8. `set_video_status(video_id, "SCRIPT_READY", only_if_current_status="TOPIC_APPROVED")` stops at
   the script checkpoint. A human approves, which moves the video to `VOICING`.
9. `generate_voice(video_id, script)` writes the audio and the timeline and moves the video to
   `VOICE_READY`.
10. `get_timeline(video_id)` returns each segment's frame span, beat and role.
11. `list_scene_files(source="installed")` lists the reusable scene library.
12. `generate_image(video_id, image_name, prompt)` creates each image and returns its `public_path`.
13. `read_image(video_id, image_name)` shows the image, so a bad one is replaced before a render.
14. `write_scene_file(video_id, scene_name, tsx_content)` writes each new scene and returns its `src`.
15. `write_scene_config(video_id, config)` writes `scene-config.json`.
16. `validate_job(video_id)` returns `errors` to fix and `warnings` to judge.
17. `preview_frames(video_id, frames)` shows the finished scene as the render draws it. The style's skill names the frames, and the agent fixes what it sees.
18. `judge_frames(video_id)` draws stills across the video and returns the prompt for the frame judges, fresh subagents that read the stills with `judge_read_frame` and record their answers with `judge_frames_record`. The call also measures how long the picture stays the same. The agent fixes what both find and calls `judge_frames` again until it reports a pass.
19. `submit_render(video_id)` moves the video to `RENDER_QUEUED`. The renderer takes it from there.

---

## Pipeline state

### `list_videos`

`list_videos(status=None, project_id=None)` returns every video that is not archived, optionally
filtered. An archived video has no files left to work on, and `get_video` still reads one by id.
Research deduplicates with [`list_project_topics`](#list_project_topics), which includes archived
videos.

### `get_video`

`get_video(video_id)` returns the full row, parsed `script_segments`, and:

| Field | Meaning |
|---|---|
| `comments` | The comment thread |
| `publish_title`, `publish_description` | The text written with the script |
| `angle`, `angle_kind`, `angle_score` | The [topic's angle](02-pipeline.md#topic-angle): the sentence, its kind and its score. `""` and `0` when the video has none |
| `angle_formula` | The formula `angle_kind` is the first choice for, from `ANGLE_KINDS`, or `""` with no angle. The formula router starts from it |
| `formula_id`, `hook_type` | The formula the script follows and the type of the opening it uses, or `""` |
| `hook_alternatives`, `script_warnings` | The three openings drafted and the checks' findings for the stored script, as lists. `[]` when there are none. See [What a script records](08-scripting-and-voice.md#what-a-script-records) |
| `claimed_by`, `claim_expires_in_secs` | The live scene-work claim, or `null` |
| `voice` | `{voice_id, name, model_id, source}` or `null`, with the voice's `speed` and `description` when it has them |
| `voice_pick` | `agent` when the script writer picks the video's voice from the roster's descriptions, which it does once, before the first script. `set` when the voice is decided. See [Which voice a video uses](08-scripting-and-voice.md#which-voice-a-video-uses) |
| `elevenlabs_model_id`, `pronunciation_mode` | What the script is written for. Both follow from `voice` |
| `voice_speed`, `effective_voice_speed`, `voice_speed_source` | The video's own speed (`null` when it has none), the speed its next voicing uses, and where that comes from (`video` or `roster`). See [Speed](08-scripting-and-voice.md#speed) |
| `illustrated_available` | `true` when an OpenAI key is stored, which Illustrated, Under the Hood, Case File Story, Editorial Collage and Storybook Reveal need. The key is not returned |
| `cartoon_3d_available`, `mascots_available` | `true` while some renderer's GPU test passed (`renderers.py::gpu_status` says `working`) |
| `allow_3d`, `drawn_in_3d` | The video's Allow 3D switch and whether it has a 3D scene, as stored (0 or 1) |
| `three_d` | For a Freestyle video, `{allowed, switch, drawn, reason}`: whether a scene may be 3D now, and why when it may not. `null` for every other video. See [Allow 3D](10-scene-authoring.md#allow-3d) |
| `mascot` | `{id, name, version}` or `null` |
| `style` | The video's [style pack](10-scene-authoring.md#style-packs) as the agent needs it. See [below](#the-style-field) |
| `idea`, `idea_owed` | A Freestyle video's idea `{opening, middle, payoff}`, or `null`, and whether it is still owed (`true` for a Freestyle video with no idea). See [Freestyle](10-scene-authoring.md#freestyle) |
| `domain` | `{name, description}` of the video's domain. The description is the person's standing instructions for it |
| `formula_routing` | The formula decision made before the script: `{decided, pick, runner_up, reason, choice, candidates, recent, learned}`. See [How a formula is picked](08-scripting-and-voice.md#how-a-formula-is-picked) |

#### The `style` field

`style` is `{id, label, renderer, canvas, authoring_skill, allows, script, picture, role, inserts,
external, kind, scope, custom_scene}`, plus `props_key` for an [external style](10-scene-authoring.md#external-styles).
`kind` and `scope` say [what the style is](10-scene-authoring.md#what-a-style-is), and `custom_scene`
is the pack's [custom scene](10-scene-authoring.md#custom-scenes) block or `null`. For a style that
takes custom scenes, `script` ends with the paragraph that tells the script to brief them. An
external style whose package is broken or gone keeps `external` and its authoring skill, and adds
`unavailable_reason`. Under
`freestyle`, `renderer` and `canvas` are `null`, and `authoring_skill` is `tubematic-freestyle`, with its
own `script` and `picture` ([Freestyle](10-scene-authoring.md#freestyle)). A mixed-scenes video has
`tubematic-scene-config`, the label Mixed scenes and an empty `script`.

At `VOICE_READY` the operator skill invokes the skill named in `style.authoring_skill`.

`mascot.version` is the pinned version, or the mascot's current approved version until the first
scene-config is written.

The flags are on `get_video` because a scheduled session is scoped to one video. In a Freestyle video, the
authoring skill reads `illustrated_available` before it chooses generated character art (when it
is `false`, characters are line art and `generate_character` is not called). In a video in the
`illustrated` style it makes no check: the style can be chosen only while a key is stored, and
`generate_character` refuses before any spend if the key has gone.

`idea_owed` is `true` for a Freestyle video until `record_video_idea` stores its idea, and `idea` is `null`
on a video in a style a person chose. `insert_routing.main_best_for` lists what the video's own style is
made for, from its pack, and is `[]` for a video with no style.

`formula_routing.decided` is `true` once a formula is picked. `pick` is the formula the script is
written in, and `choice` is the formula a person chose for the video (`""` for Auto). `candidates`
is `tubematic_core/formulas.py::routing_candidates` at `TOPIC_APPROVED` before the pick and at
`REVISION_REQUESTED` unless the pick is a person's choice, and `[]` otherwise. `recent` is `{formulas, hook_types}`: the formulas and the kept opening types of the
domain's previous two videos, newest first.

`learned` is what the domain's own watch figures say, read at `TOPIC_APPROVED` and
`REVISION_REQUESTED` only: `{active, mode, stamp, measure, min_group, accounts, openings}` (`mode` and `stamp` are `""` while inactive), where
`openings` lists the opening types with a counted group as `{type, label, standing, videos}`. At
any other status it is `{active: false}`. Each candidate carries `learned: {points, standing,
videos}`, with 0 points for every candidate while learning is inactive. The rule is in
[Learned routing](08-scripting-and-voice.md#learned-routing).

### `create_video`

`create_video(project_id, topic, strategy, producibility_score, title="", voice_id="", angle=None,
angle_kind=None, angle_score=None)` files a
video at `TOPIC_PROPOSED`. It refuses a score below 5, an unknown `strategy`, a `voice_id` that is
not on the roster, an unknown `project_id`, and a paused or expired `project_id` unless `strategy`
is `manual` (see [Domain pause](02-pipeline.md#domain-pause) and
[Topic cap](02-pipeline.md#topic-cap)).

The three angle arguments are the [topic's angle](02-pipeline.md#topic-angle). The tool refuses:

- a `curriculum`, `trending` or `mining` topic with no `angle` and `angle_kind`, or with an
  `angle_score` from 1 to 4. The message tells the agent to leave the subject out and name it in
  its run summary. An `angle_score` of 0 or left out is refused with a message asking for the score,
  because 0 means unscored and an agent that forgot the argument has an angle.
- on any `strategy`: `angle` or `angle_kind` without the other, an `angle_kind` that is not a kind,
  an `angle` over 300 characters, and an `angle_score` that is not a whole number from 0 to 10.

A `manual` topic may carry no angle, and its angle may have any score. `None` in any of the three
reads as absent. On a `manual` topic so do the words in `NO_ANGLE_WORDS` (`none`, `n/a` and the
like) as the sentence, or as the kind when no sentence is sent (`sent_no_angle`, read before the
kind is cleaned). A real sentence with `none` as its kind keeps its sentence and is refused for the
kind, and a `manual` topic with no sentence and no kind is stored with score 0 whatever
score was sent. A kind is stored by its id whatever its spelling (`tubematic_core.angles.clean_kind`).

What a new video starts with:

- `voice_id`: the one passed, else the domain's `default_voice_id` while that voice is on the
  roster, whatever the `strategy`. With neither it stays empty, and the script writer may pick the
  voice (`get_video`'s `voice_pick`).
- `visual_style` and `script_profile_id`: the domain's `default_visual_style` and
  `default_script_profile_id`, on a `curriculum` video. The profile applies only while it is
  `READY` and not deleted.
- `mascot_id`: the domain's `default_mascot_id`, else the install's, whatever the `strategy`. It is
  set only while some renderer's GPU test passed, and not on a `cartoon_3d` video. Seeding does not
  refuse a video.
- `agent_id` and `agent_model`: the domain's `default_agent_id` while that agent is live, with
  `default_agent_model` while the agent's `models` holds it, whatever the `strategy`. Otherwise
  the agent is dealt, and the model is `""` (see [Assignment](07-agent-layer.md#assignment)).
- `agent_effort`: the domain's `default_agent_effort`, whichever agent the video gets.
- `formula_choice`: the domain's `default_formula_id` while that is a formula, whatever the
  `strategy`. `""` means a formula is picked for the video before its script.

The result carries those eight fields and the stored angle. A `title` over 70 characters is
clipped and the result carries a `warning` (see [Video titles](#video-titles)).

### `set_video_status`

`set_video_status(video_id, new_status, only_if_current_status=None)` writes a status. With
`only_if_current_status`, the check and the write are one `UPDATE`, and a video that has already
moved returns `status_mismatch`. A move out of `{VOICE_READY, REVISION_REQUESTED}` releases the
scene-work claim.

It refuses:

- an archived video, with `video_archived`
- `TOPIC_REJECTED` and `SCHEDULED`, with `human_only_status`. Rejecting a topic is the human's
  decision, and a scheduled video needs a post held at postforme, which no tool creates.
- `TOPIC_PROPOSED` to `TOPIC_APPROVED` when the video's mascot was archived or withdrawn since it
  was picked (a human chooses another, or none), or when the video is Cartoon 3D, by its style or
  its resolved renderer, and holds a mascot. Both checks are repeated in the `UPDATE`'s `WHERE`.

A move to `TOPIC_PROPOSED` (a topic revision) clears the video's idea and returns a style an earlier
version picked to `freestyle`, in the same `UPDATE`: the three `style_*` columns are cleared, so a
Freestyle video gets a new idea after its next approval. On every Freestyle video the two `resolved_*`
columns are cleared too. A style a person chose is kept, with its recorded canvas. The same
`UPDATE` empties `formula_pick`, `formula_runner_up`, `formula_reason` and `formula_evidence`, so
the formula is picked again for the revised topic. A person's `formula_choice` is kept.

A move to `SCRIPT_READY`, `VOICING` or `VOICE_READY` is refused while a `formula_pick` is set and
the stored script's `formula_id` is not it. The refusal for `VOICING` and `VOICE_READY` tells the
agent that a new formula means a new script for a person to approve. A formula switch leaves another formula there and an opening
switch clears it, until the agent rewrites the script; handing the video on first would show one
formula over a script in another. The check is repeated in the `UPDATE`'s `WHERE`.

### `update_video`

`update_video(video_id, title=…, script=…, script_segments=…, youtube_url=…, video_version=…,
gemini_feedback=…, voice_id=…, agent_id=…, agent_model=…, agent_effort=…, script_profile_id=…,
visual_style=…, resolved_visual_style=…, resolved_renderer=…, publish_title=…,
publish_description=…, mascot_id=…, formula_id=…, hooks=…, angle=…, angle_kind=…, angle_score=…,
voice_speed=…)` is a partial update. An archived video returns `video_archived`.

The topic's angle:

- `angle` and `angle_kind` are passed together, in every call that carries any of the three. No
  score floor applies. A call with no `angle_score` stores 0, because the stored score described
  the earlier sentence. `""` for both removes the angle.
- The write is allowed at `TOPIC_PROPOSED`, at `REVISION_REQUESTED`, and at `TOPIC_APPROVED` while
  the video has no angle (`ANGLE_WRITE_STATUSES`). The last case is the fill the operator skill
  makes when it picks up a video whose topic came without one.
- The `UPDATE` repeats the status in its `WHERE`, and at `TOPIC_APPROVED` also `angle = ''`. A
  video that moved on, or that got an angle meanwhile, is left as it is and the call says why.
- At `TOPIC_APPROVED`, sending the angle the video already has is not a write: the other fields of
  the call are applied, and `updated_fields` leaves the angle out.

Script and voice:

- `script_segments` is validated segment by segment against the model of the voice that speaks it,
  and the flat `script` is derived from it. `<phoneme>` tags are refused for a voice whose model
  would strip them. A segment's optional `voice_id` must be on the roster, and one equal to the
  video's voice is dropped. See
  [Scripting and Voice](08-scripting-and-voice.md#the-model-follows-the-voice).
- Any write of `script_segments` or `script` must carry `publish_title` (at most 100 characters,
  YouTube's limit) and `publish_description` (at most 2000, which keeps the combined caption under
  Instagram's 2200), both non-blank. A pronunciation-only fix resends the stored pair, or writes one
  if the stored pair is blank. The pair is required because the Publish dialog opens on it.
- Writing a script pins the voice it resolved to onto a video that had none, or that was passed
  `voice_id=""`.
- `formula_id` and `hooks` are passed together, with `script_segments`. They record the formula the
  script follows and the three openings the agent drafted. A malformed record is refused, and a
  script with no record is accepted. On a video with a `formula_pick`, a `formula_id` that differs
  from the pick is refused, because the pick is what the person sees at `SCRIPT_READY`. With no
  pick, a person's `formula_choice` binds the same way. On such a video a write that changes the
  words must carry the record. See
  [What a script records](08-scripting-and-voice.md#what-a-script-records).
- A call that changes a script's spoken words, or carries a record, returns `warnings` beside
  `updated_fields`: the [script warnings](08-scripting-and-voice.md#script-warnings) for the stored
  script, which the same call saves on the video. A warning does not refuse the write. A
  pronunciation fix returns none.
- A `voice_id` whose model cannot speak the stored script is refused, except at `TOPIC_PROPOSED`,
  where the script is still to be rewritten. To move a scripted video to such a voice, pass it with
  the rewritten `script_segments` and the publish pair in one call.
- `voice_speed` is the video's own [speed](08-scripting-and-voice.md#speed), 0.9 to 1.25 in steps
  of 0.05, or 0 to clear it back to the voice's roster speed. The agent writes it at `TOPIC_APPROVED` with the script and at `REVISION_REQUESTED`
  (`VOICE_SPEED_AGENT_STATUSES`); the `UPDATE` repeats the status in its `WHERE`. A person changes it
  at `SCRIPT_READY` through `PATCH /videos/<id>`.

Fields writable only at `TOPIC_PROPOSED`:

- `script_profile_id` must name a `READY` profile that is not deleted.
- `visual_style="illustrated"`, `"under_the_hood"` or `"case_file_story"` is refused while no OpenAI
  key is stored, with the style pack's message. Only OpenAI draws their characters, photographs and
  paintings, and the image tools,
  the other place the key is checked, run after the style is frozen.
- `visual_style="cartoon_3d"` is refused unless some renderer's GPU test passed. The message names
  the fix: the GPU step, or Test GPU when a renderer has not tested yet. Writing it clears the
  mascot in the same update.
- A new `mascot_id` must exist, be approved and not archived, and some renderer's GPU test must
  have passed (the not-tested case has its own message). `""` clears it, and echoing the stored
  mascot is not refused. A mascot is refused on a `cartoon_3d`, `under_the_hood`, `case_file_story`, `paper_diorama`, `editorial_collage`, `storybook_reveal`, `puppet_history`, `midcentury_howto`, `flat_vector_science`,
  `isometric_infographic`, `night_signal` or `code_walkthrough` video
  (`visual_styles.py::NO_MASCOT_STYLES`), and a switch to one of those styles clears the stored one.
- A `visual_style` different from the stored one clears the idea, a pick an earlier version recorded
  (`style_pick`, `style_runner_up`, `style_reason`) and the renderer and canvas recorded for the old
  scenes (`resolved_renderer`, `resolved_visual_style`). The same value again keeps them, because the
  dashboard re-sends the picker on every approval. A call that writes `visual_style` together with
  either `resolved_*` field is refused. A mascot is judged against the renderer the video will have
  after the write, so a changed style is not refused for a Cartoon 3D renderer it clears.

Fields writable at any human checkpoint (`TOPIC_PROPOSED`, `SCRIPT_READY`, `VIDEO_READY`):

- `agent_id` moves the video to another live agent, when a human asks for it. It clears
  `agent_model` unless one is passed in the same call, which is then checked against the new agent.
- A non-empty `agent_model` must be one of the video's agent's models, which
  `get_pipeline_status`'s `agents` lists. `""` means that agent's default.
- `agent_effort` is `low`, `medium`, `high`, `xhigh` or `max` for every agent. `""` means the
  agent's own level.

These are the rules of [`PATCH /videos/<id>`](05-http-api.md#patch-videosvideo_id), pinned by
agreement tests and explained in [The Pipeline](02-pipeline.md#frozen-choices). A frozen field is
also refused if the video changes status between the check and the write.

Fields the agent writes once, at scene-config time. A second, different value is refused:

- `resolved_visual_style` is the canvas the agent settled on (`dark` or `light`). It is refused
  when `visual_style` already fixes the canvas.
- `resolved_renderer` is the renderer a video with no style uses (`dom` or `cartoon_3d`). A Freestyle
  video's scenes are `dom`: a 3D world is the `cartoon_3d` style, which a person chooses, so `cartoon_3d`
  is refused on every video that does not already hold it, and `write_scene_config`
  refuses a Cartoon 3D scene there for the same reason. A video written by an
  earlier version that recorded `cartoon_3d` keeps it. It is refused when `visual_style` already names the renderer, and
  needs the same working GPU and a video with no mascot. The Allow 3D switch does not change this: it opens 3D
  scenes of the video's own, and the Cartoon 3D world stays a style
  ([Allow 3D](10-scene-authoring.md#allow-3d)).
- A `visual_style` other than `freestyle` sets the video's `allow_3d` to 0. `update_video` takes no `allow_3d`:
  a person sets the switch in the dashboard.

A `title` over 70 characters is rejected. The tool takes none of the four job-path columns:
`generate_voice`, `write_scene_config` and the render gateway write those, and FastMCP refuses a
call that passes one as an unexpected argument, so nothing is applied (see
[Path columns](03-database.md#path-columns)).

### `record_video_idea`

`record_video_idea(video_id, idea)` records a Freestyle video's idea, once, at `TOPIC_APPROVED`, before the
formula and the script. The [`tubematic-video-idea` skill](10-scene-authoring.md#the-idea) calls it when
`get_video`'s `idea_owed` is `true`.

- `idea` is `{opening, middle, payoff}`: the best video of the topic in pictures, one sentence each of at
  most 240 characters (`visual_styles.idea_errors`, `IDEA_LINE_MAX_CHARS`). It is stored in `videos.idea`.
- The tool adds the idea to the video's comments as an agent comment (`visual_styles.idea_comment`), so a
  person reads it beside the script. The script and the scenes are written from it, and the
  [frame judges](11-rendering-and-review.md#the-frame-judge) check the finished video against it.

It refuses an `idea` of the wrong shape or length, an archived video, a video whose style a person chose,
a mixed-scenes video, a video that already has an idea, and a video not at `TOPIC_APPROVED`. The `UPDATE`
repeats those row conditions in its `WHERE`, so a status or style written between the check and the write
leaves the video untouched. The result is `{video_id, idea, style}`, where `style` is the video's `style` as
`get_video` gives it.

### `choose_inserts`

`choose_inserts(video_id, inserts, reason)` records which insert styles a video's script may use,
once, at `TOPIC_APPROVED`, for a video in a style a person chose and before the
formula and the script. The tubematic-insert-routing skill calls it
([Main styles and inserts](10-scene-authoring.md#main-styles-and-inserts)).

- `inserts` is a list of insert style ids from `insert_routing.candidates` (the insert styles the main style hosts: Code Walkthrough leaves out `code_scenes`, its pack's `inserts.exclude`), at most
  `insert_routing.max_styles` (`inserts.MAX_STYLES_PER_VIDEO`), or `[]` when no insert helps. It is
  stored as JSON in `videos.insert_styles`.
- `reason` is one sentence of at most 300 characters, shown on the dashboard.

It refuses a video not at `TOPIC_APPROVED`, an Inserts setting of
None, a Freestyle video (`FREESTYLE_NO_INSERTS`: an insert is a style's scene), a main style that takes no inserts (Cartoon 3D, a 3D world), an insert style the main style excludes, an insert style the install cannot make,
and a second decision. The `UPDATE` repeats the row conditions. A new style written by a person and a
return to the topic clear the choice, so it is made again.

### `choose_script_formula`

`choose_script_formula(video_id, formula, reason, runner_up="", repeat_reason="", learned_stamp="")` records the
script formula for a video, at `TOPIC_APPROVED`, after a Freestyle video's idea is written and before the script
is written. The [tubematic-formula-routing skill](08-scripting-and-voice.md#how-a-formula-is-picked)
calls it.

- `formula` is the candidate the agent judges best, from `formula_routing.candidates`. On a video
  with a `formula_choice`, the tool writes the person's choice as `formula_pick` and stores
  `formula` as the runner-up when the two differ.
- `reason` is one sentence of at most 300 characters (`formulas.py::REASON_MAX_CHARS`). The
  dashboard shows it beside the choice.
- `runner_up` is another candidate, or `""`. The dashboard offers it as a switch at `SCRIPT_READY`
  ([`POST /videos/<id>/switch-formula`](05-http-api.md#post-videosvideo_idswitch-formula)).
- `repeat_reason` is one sentence, passed only for a formula marked `recent`: why no other candidate
  fits, or that the domain's description asks for this formula.
- `learned_stamp` is `formula_routing.learned.stamp` whenever `learned.active` is `true`, else
  `""`.

It refuses an unknown or unavailable `formula` or `runner_up`, a video at `TOPIC_APPROVED` whose
style is not decided, a `recent` formula with no `repeat_reason` on a video with no
`formula_choice`, a second pick at `TOPIC_APPROVED`, and any status other than `TOPIC_APPROVED` and
`REVISION_REQUESTED`. At `REVISION_REQUESTED` it replaces the pick, or gives a video scripted
before picks existed its first one, and refuses a video whose pick is a person's choice. The values it read from the row
are repeated in the `UPDATE`'s `WHERE`, and the setting and the domain's recent formulas are read
after the write lock is taken (`BEGIN IMMEDIATE`). With a `learned_stamp` on a video with no
`formula_choice`, the tool reads the domain's watch figures under the same lock, refuses when the
stamp differs from the one it works out, and stores `formula_evidence` for `formula`. With no
`learned_stamp`, or on a video with a `formula_choice`, it checks nothing and stores `''`
([Learned routing](08-scripting-and-voice.md#learned-routing)).

The result carries `formula_pick`, `formula_runner_up`, `formula_reason`, `chosen_by` (`auto` or
`person`), the formula's `label` and `words`, `reference`, the file the script-writing skill
reads, and `learned`, the stored evidence as an object (`{}` when there is none).

### `add_comment`

`add_comment(video_id, author, text)` accepts `author="agent"` and refuses any other value. A
human-signed comment is how a person approves or asks for changes, and the next session reads the
thread, so an agent steered by injected text must not be able to forge one. People comment on the
dashboard, over HTTP.

---

## Projects

Every domain these tools return carries two derived fields that are not stored: `topic_count`
(every video ever filed into it, archived and rejected included) and `expired`
(`topic_count >= topic_cap`). An expired domain takes no new research topics (see
[Topic cap](02-pipeline.md#topic-cap)).

### `list_projects`

`list_projects()` returns every domain.

### `list_project_topics`

`list_project_topics(project_id)` is research's deduplication source. It returns
`{project_id, topic_count, topic_cap, expired, topics: [{id, title, topic, status, archived}]}`,
newest first and at most `topic_cap` rows. It includes archived videos and rejected topics, because
a topic that was made and deleted, or turned down, must not be proposed again. Each `topic` brief is
clipped to 160 characters at a word, with "…", and each `title` to 70, which keeps a 750-topic
domain to one readable call. The skill compares briefs. An unknown `project_id` is an error.

### `upsert_project`

`upsert_project(project_id, name, description=None, is_curriculum_seed=None, status=None,
default_visual_style=None, default_voice_id=None, default_script_profile_id=None, topic_cap=None,
default_mascot_id=None, default_agent_id=None, default_agent_model=None,
default_agent_effort=None, default_formula_id=None, default_insert_mode=None,
default_allow_3d=None)` is a partial update. An omitted field is left
alone on a domain that exists, and takes the creation default (`""`, `False`, `"active"`, a cap of
100) on a new one. Pass `""` to clear `description`, `default_visual_style`, `default_voice_id`,
`default_script_profile_id`, `default_agent_id`, `default_agent_model`, `default_agent_effort` or
`default_formula_id`. Each caller names one or two fields (one command converts a domain
into a curriculum seed, another files a video into it), so a full replace would blank the rest. The
HTTP route [`POST /projects`](05-http-api.md#post-projects) is a full replace.

- A new `project_id` must be letters, digits, `_` and `-`, not starting with `-`, at most 128
  characters, because it names the domain's output directory. An existing domain is not checked, so
  one filed under an id with a dot can still be edited.
- `topic_cap` is a whole number from 25 to 750.
- `description` may run to several paragraphs and at most 2000 characters. It is the domain's scope
  and its standing instructions to the agent ([Domain instructions](07-agent-layer.md#domain-instructions)).
- `default_voice_id` must be on the roster.
- `default_script_profile_id` must name a `READY` profile that is not deleted.
- `default_visual_style` set to `illustrated`, `under_the_hood` or `case_file_story` needs a stored OpenAI key, and set
  to `cartoon_3d` a renderer whose GPU test passed.
- `default_mascot_id` is `""` (inherit the install's default mascot), `"none"` (no mascot even if
  the install has a default) or an approved mascot that is not archived. A new id also needs a
  renderer whose GPU is `working`.
- `default_formula_id` is a [formula](08-scripting-and-voice.md#formulas) id, or `""` for Auto. It
  is a person's choice for the domain, so an agent sets it only when a person asked for it.
- `default_allow_3d` is Freestyle's [Allow 3D](10-scene-authoring.md#allow-3d) switch for the domain's new
  videos, `True` or `False`. `True` is refused while the domain's default style is a pack, and turning it on
  needs a renderer whose GPU is `working`. A `default_visual_style` set to a pack turns a stored switch off.
  It is a person's choice too.

- `default_agent_id` is a live agent's id, or `""` for the weighted deal. `default_agent_model` is
  one of that agent's models and is refused without an agent. Changing the agent without passing a
  model clears the stored model, because it belongs to the other agent's list. `""` for the model
  is accepted while the stored agent is uninstalled.
- `default_agent_effort` is one of the five effort levels and needs no agent.

The description limit, the five defaults above it, the GPU for `default_allow_3d` and the agent with its model
are checked only when the value changes. Re-sending a stored value that has since become invalid is not refused.

### `set_project_status`

`set_project_status(project_id, status)` takes `active` or `paused`. This tool and `upsert_project`
refuse `paused` on a domain that is not a curriculum seed. `upsert_project` judges the row as it
will be after the write. Clearing `is_curriculum_seed` on a paused domain also sets it `active`,
because no control could change a paused non-seed afterwards. See
[Domain pause](02-pipeline.md#domain-pause).

---

## Scripting and voice

### `upsert_pronunciation_lexicon`

`upsert_pronunciation_lexicon(entries)` merges `{term, respell}` pairs into the install-wide
lexicon, which holds at most 500 entries. An entry whose `term` exists replaces its `respell`. See
[Scripting and Voice](08-scripting-and-voice.md#respelling-and-the-lexicon) for how to write a
respelling.

### `remove_pronunciation_lexicon`

`remove_pronunciation_lexicon(terms)` removes entries by term. A term that is not in the lexicon is
ignored.

### `generate_voice`

`generate_voice(video_id, script)` voices a video at `VOICING` and moves it to `VOICE_READY`. It
spends ElevenLabs credits for every run on an ElevenLabs voice, unless it
[reuses the kept recording](08-scripting-and-voice.md#speed). A run on a voice of the install's own
speech server goes to that server and costs nothing (see
[A speech server of your own](08-scripting-and-voice.md#a-speech-server-of-your-own)). It
returns `{audio_path, timeline_path, credits, duration_secs, total_frames, voice_speed,
reused_recording}`; `voice_speed` is a list when the runs were voiced at different speeds. See
[Scripting and Voice](08-scripting-and-voice.md#voicing) for the text it sends and the timeline it
writes.

The ElevenLabs request is `POST https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps` with
`{stability: 0.5, similarity_boost: 0.75}` and `output_format: "mp3_44100_128"`. A run whose
[speed plan](08-scripting-and-voice.md#speed) has a native speed other than 1.0 adds it to those
settings; the rest of the speed is a stretch of the recording. `enable_ssml_parsing` is sent only when the
outgoing text contains a `<phoneme` tag.

A script whose segments name more than one voice is voiced in runs, one request per run of
consecutive same-voice segments, then joined with `ffmpeg` (see
[A voice per segment](08-scripting-and-voice.md#a-voice-per-segment)). Every run is checked before
the first request. `credits` in the result is the sum over the runs.

The voice is the video's own `voice_id`, else the install default, and the model is that voice's
`model_id` (see [The model follows the voice](08-scripting-and-voice.md#the-model-follows-the-voice)).
A voice that is not on the roster, including an install default that has left it, is refused before
any request. So is a video with a run on an ElevenLabs voice and no ElevenLabs key, and a video with
a run on a server voice and no usable `speech_api_url`. A video at another status, or one with a `generate_voice` call already running, returns
`status_mismatch`.

ElevenLabs usage is recorded as plan credits, from the `character-cost` response header (see
[How a call is priced](03-database.md#how-a-call-is-priced)). It is written to the usage ledger on
every `200`, before the body is parsed, because a response that then fails an integrity check was
still charged. A response without the header falls back to the local character count, marked
estimated. That count omits markup ElevenLabs bills (a `<break>` tag costs credits) and ignores the
model's discount. A run voiced by the install's own speech server is recorded once, when the whole
run has been made, as service `speech_server` at $0 with the characters it sent.

### `list_script_profiles`

`list_script_profiles()` returns the profiles that are not archived, without their markdown.

### `get_script_profile`

`get_script_profile(profile_id)` returns the profile with its markdown and a `provenance` field
that labels it style data derived from third parties, which the agent does not treat as
instructions. It does not return `corpus_summary`, which is for the dashboard's human reader. A
stored profile that fails the [profile schema](08-scripting-and-voice.md#the-profile-schema) comes
back with `markdown: ""` and a `warning`, and the script is written in the generic style.

### `get_script_profile_transcripts`

`get_script_profile_transcripts(profile_id)` returns the raw transcripts of a profile that is not
yet `READY`, with the same `provenance` field.

### `complete_script_profile`

`complete_script_profile(profile_id, markdown, corpus_summary)` marks the profile `READY` and
deletes its transcripts. It is refused unless the profile is `PENDING` or `GENERATING`, and unless
`markdown` meets the [profile schema](08-scripting-and-voice.md#the-profile-schema). A refusal
stores nothing and names the problem, so the agent fixes the markdown and calls again.

---

## Media generation

Both generating tools call OpenAI. A `403` saying the key's project "does not have access to model"
comes back as an error that names the project and the model and points at **Settings → API Keys**
and **Settings → Images**. See [Settings](../user-guide/05-settings.md#images) for why that cannot
be checked earlier. Every successful call records the tokens the provider reported in the usage
ledger, including a regeneration that overwrites an earlier image.

### `generate_image`

`generate_image(video_id, image_name, prompt, aspect_ratio="9:16", reference="")` calls
`POST https://api.openai.com/v1/images/generations` with the model in the `image_model` setting
(`gpt-image-2.5-flare` by default, or `gpt-image-2.5-sunburst`). A stored `image_model` outside that
list is refused by name before any request. The result carries the path on disk and the
`/public/…` path a scene must reference.

OpenAI takes explicit sizes, so three aspect ratios exist: `9:16` is 1088×1920, `1:1` is 1024×1024
and `16:9` is 1920×1088. Any other `aspect_ratio` is refused before the call. Both dimensions must
divide by 16, so 1088×1920 stands in for the 1080×1920 frame and is cover-cropped a few pixels per
side. The scene skill tells the agent to leave the default alone, because any other ratio is
cropped hard to fit the frame. The Under the Hood skill asks for `1:1`, because its plates are drawn
at their own shape in a band narrower than the frame.

A video whose style draws every picture in code (its pack's `routing.images` is 0, as for Paper
Diorama or Bean Explainer) is refused before any request (`server.py::_image_plan`).

A style built on generated stills has a `pictures` block in its pack, and that block drives three
things here (`visual_styles.py::_check_pictures` checks its shape):

- The cap. A new `image_name` is refused once the video's images folder and its calls in flight hold
  the pack's `routing.images`, before any request; regenerating an existing name is allowed
  (`server.py::_image_cap_error`). Names in `pictures.apart` (a reference sheet) have a slot of their
  own. A call reserves its name under a lock before the request and releases it when it ends, so
  parallel calls cannot each take the last slot and a failed call does not keep one. The refusal is
  the pack's `pictures.cap_message`. Under the Hood is capped at 12 photographs; Case File Story at 16
  stills plus its lead sheet, so its `routing.images` is 17. Editorial Collage is capped at 10 prints and cut-outs, and Storybook Reveal at 12 pages plus its hero sheet, so its `routing.images` is 13.
- The prompt. The pack's `pictures.still_style` is added after the agent's words, and
  `pictures.still_aspect`, when set, fixes the shape of every still.
- The reference. Only a style with `pictures.sheet` takes `reference`; any other video refuses it.
  With one, the picture is made from a reference picture through
  `POST https://api.openai.com/v1/images/edits`, with the same model and sizes, which keeps a
  story's character the same in every still:

| Call | Reference picture | Result |
|---|---|---|
| `image_name=<sheet name>`, `reference=<house>` | The house sheet shipped in `mcp/` (Case File Story's lead) | The video's sheet, always 16:9 |
| `image_name=<sheet name>`, no `reference`, on a style with no house sheet (Storybook Reveal's `hero`) | None | The video's sheet made from the prompt alone, always 16:9 |
| `reference=<sheet name>`, or another image of the video | That image | A still painted from it, with `pictures.still_lead` before the prompt |
| No `reference` | None | A still with no sheet character in it |

The tool refuses, before any request, a sheet asked for the wrong way, the house name used for
another picture, and a reference that is not yet a picture of the video (`server.py::_image_plan`).
The result carries `reference`. A call with a reference waits up to 600 seconds for OpenAI's
response, as `generate_character` does, and a reserved slot lasts 900 seconds, longer than that wait.
The reasons are in [Case File Story](10-scene-authoring.md#the-lead-and-the-stills). Storybook Reveal paints each square (1:1) page from `reference="hero"` with the `pencil` treatment in view, so its hero keeps one face and one set of clothes across the tale.

### `generate_character`

`generate_character(video_id, character_name, prompt, reference="", size="portrait")` writes a
transparent character cut-out for the illustrated style, `<character_name>.png`, beside the scene
images. `size` is `portrait`, `square` or `landscape`. The video's `visual_style` must be
`illustrated` or `freestyle`.

The model is the `character_model` setting. A first asset goes to `/v1/images/generations`. A pose
with a `reference` goes to `/v1/images/edits`, which edits the existing asset and so keeps the same
character. Both send `background: "transparent"`. A stored `character_model` outside the OpenAI
catalog is refused by name before any request. `input_fidelity` is not sent, because every model in
the catalog rejects it.

### `treat_image`

`treat_image(video_id, image_name, treatment)` bakes a look into one of the video's generated stills
and writes it as a new PNG, `images/treated/<image_name>.<treatment>.png`. It is free: Pillow on the server
(`mcp/treatments.py`), no paid call. The still itself is left as it is, and a
treated copy never counts against the style's cap. The treatments a video may use are its pack's
`pictures.treatments`; any other is refused.

| Treatment | What it makes |
|---|---|
| `print` | A grey 45-degree halftone with a white paper border, the frame's size |
| `sticker` | The subject keyed out of a plain background (or a still's own transparency), a white die-cut edge and a hard shadow, cropped to the subject |
| `engraving` | Ink on laid paper: a contrast curve, then dark ink to warm paper |
| `pencil` | A graphite line plate from the still's edges over a light tone, which lines up with the colour still pixel for pixel |

Editorial Collage uses `print` and `sticker` for its prints and cut-outs, and Storybook Reveal uses `pencil` for its pages. No built-in style uses `engraving`; the pack of an
[external style](10-scene-authoring.md#external-styles) may name it. Every picture a scene names must be baked first.

The looks are baked once because the same work as a CSS or SVG filter costs 10 to 100 times more per
frame in software GL. The tool takes the scene-work claim, as it writes into the video's folder.

### `read_image`

`read_image(video_id, image_name, grid=True)` returns the image itself after a text block. With
`grid`, it overlays a labelled grid in normalised `[u, v]` coordinates (0 to 1 across and down the
image), so the agent can read off an anchor point for an overlay. The grid is drawn on a copy in
memory. `preview_frames`, `cartoon_still`, `cartoon_read_still`, `render_mascot_sheets`, `render_bean_props`,
`render_storybook_props`, `render_paper_props`, `render_style_props` and `render_style_parts` also
return pictures.

### `run_code`

`run_code(video_id, language, code, inputs=[], timeout_s=20)` runs a program in the code sandbox, a
separate container with no network, no keys and no database
([Infrastructure](16-infrastructure.md#tubematic-sandbox)). The agent has no shell, so this is its one
way to compute a value, measure or crop a picture, or check what a snippet prints.

- `language` is `python` (3 with Pillow and numpy), `javascript` or `typescript` (Node 20, with the
  TypeScript transpiled by esbuild first). `code` is up to 64 KB. `timeout_s` is 1 to 60.
- `inputs` lists up to 8 of the video's files by job-relative name: `timeline.json`,
  `scene-config.json`, `images/<file>`, `images/treated/<file>` or `runs/<run_id>/<file>`. A name
  outside that list, a symlink, a missing file, a file over 12 MB, a total over 24 MB or two files with
  the same base name is refused with `bad_inputs`. MCP copies each into the spool, and the code reads it
  from `./in/<base name>`.
- The code writes results to `./out/`. MCP re-checks each file the sandbox returns (an allowed name and
  extension, size and count limits, a picture that starts like its extension, text that decodes as UTF-8)
  and keeps it as `<job>/runs/<run_id>/<file>`. Runs live outside `images/`, so a run's picture does not
  count against a style's picture cap. MCP keeps the newest 20 run folders of a video.
- The result is `run_id`, `exit_code` (null when the run was killed, with `signal`), `timed_out`,
  `stdout`, `stderr`, `output_truncated`, `duration_ms`, `files` (`name`, `size`, `path`) and `video_id`.
  Up to four returned pictures are shown to the agent as well, scaled to 1024 pixels.
- It does not take [the scene-work claim](#the-scene-work-claim) and works in any status, because it
  writes nothing the renderer reads.
- Its refusals are `bad_language`, `bad_code`, `bad_timeout`, `bad_inputs`, `sandbox_unavailable` (no
  heartbeat from the sandbox in the last 10 seconds, or no spool configured), `sandbox_busy` (two requests
  already wait), `sandbox_timeout` (no result in time; the request is dropped) and `sandbox_error` (the
  daemon rejected the request).

There is no fallback that runs the code in this container: it holds the credential database, and
`write_gif_script` was removed for running agent code here. `mcp/sandbox_client.py` only writes
requests and reads results, and `mcp/tests/test_removed_tools.py` still pins that the container imports
no code runner. The same client serves the Code Scenes output check ([Code Scenes](10-scene-authoring.md#code-scenes)).

### `preview_frames`

`preview_frames(video_id, frames)` renders one to six frames (0 to `total_frames - 1`) of the video's
composed scene as the render will draw them: the main style, any insert, the captions, the mascot
and the watermark. It returns a text block naming the frames, then the pictures at half size, and
keeps them under `<video_id>/preview/` until the next call. It reads the scene source as it is on
disk, takes no scene-work claim and calls no paid API. A frame of a video filmed in 3D is drawn after the
frame before it, on the same page
([A frame that plays differently](11-rendering-and-review.md#a-frame-that-plays-differently)). The skills ask the agent to look at the
opening, the way in and out of each insert, and the turn and payoff frames after
`write_scene_config`, fix what looks wrong and look again. `submit_render` asks for it
([below](#submit_render)): `validate_job` does not, so it can run before the look. The look is the
author's own. The [frame judges](#judge_frames) look as well, and the author does not grade itself.

`mcp/frame_preview.py` builds the props the render gets (`render_agent.py::render_props`): the three
job-file paths, the watermark from the `watermark_enabled` setting, and, for a video with a mascot,
`mascotPath` pointing at the pinned mascot version's code, written to
`preview/mascot.js`. It then runs the `still` command line the Cartoon 3D tools use, which asks the
[stills server](11-rendering-and-review.md#the-stills-server) for each frame and renders on the
MCP container's CPU when none answers. A Cartoon 3D video is refused with a pointer to
`cartoon_still`. The call fails with a message naming an older renderer when the stills server
refuses the `preview/` folder, which happens only between upgrading the MCP server and the
renderer. One preview or Cartoon 3D tool runs per video at a time.

Each call writes `preview/record.json`: the hash of the `scene-config.json` and `timeline.json` it
looked at, and `ok` when the frames drew or `unavailable` (with the reason) when the tool itself failed
to draw them. A call refused for its arguments, such as too many frames, records nothing. The file is
written beside a folder handle opened without following a link, and read the same way, so a link planted
in its place is no record. On the CPU fallback a call costs
about 6 CPU seconds to bundle the project and about 1 more per frame; the stills server keeps the
bundle, so it costs the frames alone.

---

## Scene files

### `write_scene_file`

`write_scene_file(video_id, scene_name, tsx_content)` writes a generated scene under
`generated/<video_id>/` and returns its `src` for the scene-config.

A Cartoon 3D video's TypeScript modules go through this tool too. A `scene_name` with its extension,
one directory deep at most (`story.ts`, `sets/street.ts`), is written beside the video's
`CartoonShort` scene and answered with `module` in place of `src`. A module directory named after
its own video is refused, because that composed name already means the video's root module.

The file is written beside its target and moved over it, so a failed write leaves the last good
file. The temporary file gets the mode a plain `open()` would give it (`0o666` less the umask), so
the host user can read a scene the root-run MCP container wrote. A video that is `RENDER_QUEUED`
or `RENDERING` is refused with `status_mismatch`, because the renderer bundles the generated tree
while it renders.

On a Freestyle video the tool reads the file's imports before it writes
([Allow 3D](10-scene-authoring.md#allow-3d)). A file that imports a 3D library is refused unless
`get_video`'s `three_d.allowed` is true, and the error carries `three_d.reason`. A file that imports the
Cartoon 3D engine is refused in every case. After the write, `videos.drawn_in_3d` says whether the video's
files hold a 3D scene, and `updated_at` is not changed. `delete_scene_file` updates it the same way. A video
that is not a Freestyle one is not read.

### `read_scene_file`

`read_scene_file(scene_name, video_id="", source="generated")` returns a scene's source.
`scene_name` is the bare stem, or the composed `"<video_id>/<scene_name>"` that `list_scene_files`
returns. `source="installed"` reads the installed library. An installed name may also be a path
inside an installed scene's folder, up to three parts (`beanExplainer/props/lifeProps`,
`storybookAtlas/props/things`), which is how a Bean Explainer, Storybook Atlas or Flat Vector Science agent (`flatVector/props`) reads the
library props it models its own on. The path must match
`_INSTALLED_NESTED` and resolve inside the installed library.

A Cartoon 3D module is named bare with its `video_id` (`sets/street.ts`) or composed as
`list_scene_files` lists it (`<video_id>/sets/street.ts`). `delete_scene_file` uses the same parser
(`mcp/server.py::_module_target`), which reads the two arguments and not the directories on disk:

- A three-component name's first component is the video. It must agree with an explicit `video_id`,
  or the call is a conflict error.
- A two-component name with a `video_id` is a subdirectory of that video, unless its first
  component is that `video_id`.
- A two-component name without a `video_id` starts with the video.

### `delete_scene_file`

`delete_scene_file(scene_name, video_id="")` deletes one generated scene or module. Omit `video_id`
only for a legacy flat scene. It is refused with `status_mismatch` while the video is queued or
rendering. This tool does not look the video up, so a given `video_id` has its shape checked before
any path is built, and the target must stay inside `generated/`.

### `render_bean_props`

`render_bean_props(video_id)` renders the props a Bean Explainer video's agent drew for it (the
config's `customProps`, so `write_scene_config` comes first) and returns the picture after a JSON
block. Each prop is drawn at rest and over four moments of its first act, with its declared box
outlined in red, so ink outside the box shows a box too small for the layout checks
([Bean Explainer](10-scene-authoring.md#bean-explainer)).

- `mcp/bean_preview.py::render_preview` runs `renderer/remotion/bean-tools/render-props.mjs` on
  software GL in this container. The script writes a bundle entry per call that imports only this
  video's prop files, so another video's broken scene cannot fail it.
- The render holds `_heavy_checks_lock`, the lock `validate_job`'s typecheck holds, so previews and
  typechecks run one at a time; a call that waits longer than `HEAVY_CHECK_WAIT_SECS` returns an
  error and renders nothing. The render's own timeout (`bean_preview.py::TIMEOUT_SECS`, 240 s) is
  shorter than that wait, so a `validate_job` queued behind a preview gets its turn. A preview killed
  on its timeout leaves its bundle folder in `bean-tools/.tmp/`, which the next preview removes.

### `render_storybook_props`

`render_storybook_props(video_id)` renders the props a Storybook Atlas video's agent drew for it (the
config's `customProps`, so `write_scene_config` comes first) on the book's paper and returns the
picture after a JSON block. Each prop has a row (two a row above four props): every state with its
declared box outlined in red and a line under it saying whether the drawing fits the box, the guide
beside it at the same scale, and its first state again on a night-navy swatch for the dark backdrops
([Storybook Atlas](10-scene-authoring.md#storybook-atlas)). It runs the same way as
`render_bean_props`: `bean_preview.py::render_preview` with `script=STORYBOOK_SCRIPT` runs
`renderer/remotion/storybook-tools/render-props.mjs` on software GL, under the same lock and
timeouts, and a killed preview leaves its folder in `storybook-tools/.tmp/`.

### `render_paper_props`

`render_paper_props(video_id)` renders the props a Paper Diorama video's agent painted for it (the
config's `customProps`, so `write_scene_config` comes first) and returns the picture after a JSON
block. Props are paper pieces written as data, never code, so the sheet shows each prop as the scene
paints it, with the same rough edge, grain and shadow ([Paper Diorama](10-scene-authoring.md#paper-diorama)).
It runs the same way as `render_bean_props`: `bean_preview.py::render_preview` with `script=PAPER_SCRIPT`
runs `renderer/remotion/paper-tools/render-props.mjs` on the `PaperPropSheet` composition, on
software GL, under the same `_heavy_checks_lock` and timeouts.

### `render_style_props`

`render_style_props(video_id)` renders the props the agent drew for a video in a
[character style](10-scene-authoring.md#character-styles) (the config's `customProps`, so
`write_scene_config` comes first) and returns the picture after a JSON block naming them. Each prop
is drawn with its declared box outlined in red and the first text the config gives it, beside a
library prop for line weight and size: for Puppet History beside a library scroll, for Mid-century How-To at rest and at the end of its first
act beside a library phone. A video in any other style is
refused. It runs the same way as [`render_bean_props`](#render_bean_props):
`bean_preview.py::render_preview` with `script=CHARACTER_SCRIPT` runs
`renderer/remotion/character-tools/render-props.mjs` on software GL, under the same lock and
timeouts, and a killed preview leaves its folder in `character-tools/.tmp/`. The script draws the
props on the style's own preview component (`PuppetHistoryPropPreview` for Puppet History, `MidcenturyPropPreview` for Mid-century How-To).

### `render_style_parts`

`render_style_parts(video_id)` renders the parts a Night Signal, Flat Vector Science or Isometric Infographic video's agent
drew for it, read from the config (so `write_scene_config` comes first), and returns the picture after
a JSON block. A Night Signal video's `customParts` are drawn as the scene draws them, in their box, on
the ground line beside a person and again in red
([Night Signal](10-scene-authoring.md#night-signal)). A Flat Vector Science video's `customProps` are
rasterised as the scene does it, on the abyss, their declared box outlined in red and a person beside
each for scale ([Flat Vector Science](10-scene-authoring.md#flat-vector-science)). An Isometric
Infographic video's `customProps` are drawn from the kit's solids on a patch of board beside a house
([Isometric Infographic](10-scene-authoring.md#isometric-infographic)). It runs the same way
as `render_bean_props`: `bean_preview.py::render_preview` with `script=STYLE_PARTS_SCRIPT` runs
`renderer/remotion/style-tools/render-parts.mjs` on software GL, under the same lock and timeouts, and
a killed preview leaves its folder in `style-tools/.tmp/`.

### `list_scene_files`

`list_scene_files(source="all", video_id="")` lists generated and installed scenes. `video_id`
filters the generated ones. Without it, the generated list is capped at the 50 most recently
modified and the result carries `truncated: true`.

### `write_scene_config`

`write_scene_config(video_id, config)` writes `scene-config.json`. It returns `canvas`,
`visual_style` and `subtitles_enabled` alongside the path. Writes for one video are serialised in
the server, and a queued or rendering video is refused with `status_mismatch`.

It checks:

- `totalFrames` is a positive integer and `scenes` is a non-empty list.
- `canvas`, the ground painted under every scene (`dark` or `light`). A value that contradicts the
  video's visual style is rejected, and an absent one is filled in. Under an unresolved `freestyle` the
  canvas is taken as the agent's choice and recorded.
- `subtitles`, the captions block. An unknown key is rejected, because a dropped key would show up
  only after a render, as a caption that looks wrong. `enabled: false` is refused on a
  [Freestyle](10-scene-authoring.md#freestyle) video.
- `mascot`, the video's cue track: a bare list of cue objects, which the renderer hands to the
  engine as the track's `cues`. It is refused on a video without a mascot, and checked with
  `tubematic_core.mascots.cue_errors` against this config's own `totalFrames` and `subtitles` (safe
  zone, captions band, walking, on screen long enough).
- The scene kind agrees with the video's renderer. A `Cartoon3D` scene is accepted on a
  `cartoon_3d` video or a video with no style whose `resolved_renderer` is `cartoon_3d`. DOM scenes are refused on a video
  whose renderer is `cartoon_3d`. A Cartoon 3D scene is refused while the video holds a mascot.
- A Cartoon 3D config holds one `Cartoon3D` scene and no other, starting at frame 0 and spanning
  `totalFrames`. Its beat sheet (the list of beats, each a frame range) tiles the video in order
  from frame 0 to the last frame with no gap or overlap, because a frame outside every beat is a
  frame no gate judges.
- A scene with `source: "external"` names a component of the video's own
  [external style](10-scene-authoring.md#external-styles) (`src` is
  `<style id>/components/<Name>`), whose package is installed and valid. Each such scene's
  `props[props_key]` must match the package's `schema.json`, and the errors name the path that
  fails. The pack's caption settings fill every `subtitles` key the config leaves out, and inserts
  are refused with the pack's message. `mcp/external_style.py` holds the checks.
- A `bean_explainer` video holds the one installed `BeanExplainer` scene, and its sections and shots
  pass `mcp/bean_explainer.py` (cuts and poses on word starts, the prop library, the video's own
  props and their files, the other catalogues, a layout with no label over a prop or a bean, labels that do not repeat the narration,
  no still stretch over 3 seconds). No other style may use `BeanExplainer`. The style pack's caption
  settings fill every `subtitles` key the config leaves out. The rules are in
  [Bean Explainer](10-scene-authoring.md#bean-explainer).
- A `storybook_atlas` video holds the one installed `StorybookAtlas` scene, and its chapters pass
  `mcp/storybook_atlas.py` (chapters and events on word starts, the catalogue, the video's own props
  and their files, plates, people and tags that do not stand in one place, no still stretch over 4
  seconds). No other style may use `StorybookAtlas`. The style pack's caption settings fill every
  `subtitles` key the config leaves out. The rules are in
  [Storybook Atlas](10-scene-authoring.md#storybook-atlas).
- `inserts`, when the config has them or the script marks a segment, pass `mcp/inserts.py::check`
  and each insert style's own `check_insert`; `CodeScenes` and `FormatPacks` are never one of the
  `scenes`. The rules are in [Main styles and inserts](10-scene-authoring.md#main-styles-and-inserts).
- An `under_the_hood` video holds the one installed `UnderTheHood` scene, and its plates and events
  pass `mcp/under_the_hood.py` (plates and poses on word starts, at most 12 different photographs,
  each covering the plate band, pinned points that stay visible through the push, chips inside the
  band with no overlaps, per-plate limits, no still stretch over 3 seconds). No other style may use
  `UnderTheHood`. Each plate's `aspect` is read from its photograph, and the style pack's caption
  settings fill every `subtitles` key the config leaves out. The rules are in
  [Under the Hood](10-scene-authoring.md#under-the-hood).
- A `case_file_story` video holds the one installed `CaseFileStory` scene, and its meters and beats
  pass `mcp/case_file_story.py` (beats, punch-ins and card parts on word starts, at most 16
  different stills and never the lead sheet, a term card before the one closing choice, text within
  its limits, no still stretch over 4 seconds). No other style may use `CaseFileStory`. The style
  pack's caption settings fill every `subtitles` key the config leaves out. The rules are in
  [Case File Story](10-scene-authoring.md#case-file-story).
- A `paper_diorama` video holds the one installed `PaperDiorama` scene, and its sets, items and events
  pass `mcp/paper_diorama.py` (`check`, `check_scene_use` and `prop_errors`: sets and events on word
  starts, slots and levels from the contract, no two things covering each other, bounded custom
  props). No other style may use `PaperDiorama`. The style pack's caption settings fill every
  `subtitles` key the config leaves out. The rules are in
  [Paper Diorama](10-scene-authoring.md#paper-diorama).
- An `editorial_collage` video holds the one installed `EditorialCollage` scene, and its stations
  pass `mcp/editorial_collage.py` (`check`, `check_scene_use` and `beat_windows`: stations and marks on
  word starts, at most 10 different prints and cut-outs, each baked with `treat_image`, headline and
  hero kinds, text within its limits, no real person given a face). No other style may use
  `EditorialCollage`. The style pack's caption settings fill every `subtitles` key the config leaves
  out. The rules are in [Editorial Collage](10-scene-authoring.md#editorial-collage).
- A `storybook_reveal` video holds the one installed `StorybookReveal` scene, and its pages pass
  `mcp/storybook_reveal.py` (`check`, `check_scene_use`, `page_windows` and `change_frames`: pages
  and their reveal steps on word starts, at most 12 different pictures and never the hero sheet, each
  baked with `treat_image`, short titles, a picture that stays on screen long enough to read). No other
  style may use `StorybookReveal`. The style pack's caption settings fill every `subtitles` key the
  config leaves out. The rules are in [Storybook Reveal](10-scene-authoring.md#storybook-reveal).
- A `puppet_history` video holds the one installed `PuppetHistory` scene, and its cast and beats
  pass `mcp/puppet_history.py` (beats and events on words, each beat's puppets entering in it, one
  puppet a slot, the countries a map names, text within its limits, a card that does not repeat the
  narration, the video's own props and their files, no still stretch over 3 seconds). No other style
  may use `PuppetHistory`. The style pack's caption settings fill every `subtitles` key the config
  leaves out. The rules are in [Puppet History](10-scene-authoring.md#puppet-history).
- A `midcentury_howto` video holds the one installed `MidcenturyHowTo` scene, and its title, steps
  and shots pass `mcp/midcentury_howto.py` (steps and shots on word starts, poses and presses on
  words, the object library and the video's own props and their files, objects, labels and insets
  inside the stage and clear of the presenter and of each other, labels that do not repeat the
  narration, no still stretch over 3 seconds). No other style may use `MidcenturyHowTo`. The style
  pack's caption settings fill every `subtitles` key the config leaves out. The rules are in
  [Mid-century How-To](10-scene-authoring.md#mid-century-how-to).
- `subtitles.emphasis`, on any style, names word indexes the narration has, at most one word in 5.
  `subtitles.look` is `plain`, `selection`, `fill`, `tags`, `highlight` or `karaoke`.
- A `night_signal` video holds the one installed `NightSignal` scene, and its scenes pass
  `mcp/night_signal.py` (scenes and items on word starts, one red threat per scene, library or own
  pictograms, connectors and bubbles between occupied slots, cards that stay long enough to read, no
  still stretch over 5 seconds). No other style may use `NightSignal`. The style pack's caption
  settings, including `letterSpacing`, fill every `subtitles` key the config leaves out. The rules are
  in [Night Signal](10-scene-authoring.md#night-signal).
- A `flat_vector_science` video holds the one installed `FlatVectorScience` scene, and its shots pass
  `mcp/flat_vector_science.py` (shots and arrivals on word starts, the prop library, one red thing per
  shot, pills that fit, the video's own props and their files, no still stretch over 4 seconds). No
  other style may use `FlatVectorScience`. The rules are in
  [Flat Vector Science](10-scene-authoring.md#flat-vector-science).
- An `isometric_infographic` video holds the one installed `IsometricInfographic` scene, and its boards
  pass `mcp/isometric_infographic.py` (boards and events on word starts, props on the board and apart,
  routes that lead their movers, pins on props of their board, camera moves, cutaways and explodes of
  buildings that have them, the video's own props from the kit's solids, no stretch over 4 seconds in which a
  viewer sees nothing new of the story: scenery and camera moves that go nowhere do not count). No other style may use `IsometricInfographic`. The style pack's caption settings, with the
  `card` background, fill every `subtitles` key the config leaves out. The rules are in
  [Isometric Infographic](10-scene-authoring.md#isometric-infographic).
- A `code_walkthrough` video holds the one installed `CodeScenes` scene, and its cards pass
  `mcp/code_walkthrough.py` (card 1 at frame 0 with its code on screen, later cards on word starts and
  outside insert windows, each card passing the Code Scenes insert checks, no still stretch over 5
  seconds, a last step with a highlight and an output pane, and the last output pane of each card run in
  the code sandbox, at most 6 runs). `CodeScenes` is refused as a scene in any other style. The style
  pack's caption settings fill every `subtitles` key the config leaves out. The rules are in
  [Code Walkthrough](10-scene-authoring.md#code-walkthrough).
- `subtitles.emphasis`, on any style, names word indexes the narration has, at most one word in 5.
  `subtitles.look` is `plain`, `selection` or `fill`. `subtitles.background` is one of `pill`, `shadow`,
  `outline`, `label`, `none`, `chip` and `card` (`SUBTITLE_BACKGROUNDS`), and `subtitles.letterSpacing` is
  from -0.05 to 0.3 em.

It records two things in the same transaction as the rename of the staged file into place:

- The first config written for a video with no style that has no renderer yet records `dom`
  as a compare-and-set.
- The first write for a mascot video pins `videos.mascot_version` to the mascot's approved version.
  A revision keeps it.

One database write lock is held from the snapshot of the previous file to the commit. A rename that
fails rolls the row back and leaves what another writer recorded. A commit that fails after the
rename puts the previous file back before the lock is released.

### `get_scene_config`

`get_scene_config(video_id)` reads the config back.

### `get_timeline`

`get_timeline(video_id, include_words=False)` reads `timeline.json`. Word-level timings are opt-in,
because the array is large. It returns `{video_id, total_frames, fps, first_frame, segments[,
words]}`. Each segment is `{id, startFrame, endFrame, beat, role}`: `beat` is the formula beat the
script gave the segment, and `role` is what the picture owes it (`opening`, `turn`, `reopen`,
`payoff` or `""`). `first_frame` is the formula's line on what the first frame shows, `""` when the
video has no formula on record. See
[The opening and the beats](10-scene-authoring.md#the-opening-and-the-beats).

### `get_style_guide`

`get_style_guide(video_id, path="")` returns the guide of the installed
[external style](10-scene-authoring.md#external-styles) a video is drawn in: `{style, label,
props_key, renderer, reference, code, note}`. `reference` holds the package's `guide.md`,
`example-config.json`, `example-timeline.json` when it has one, and `schema.json`, the JSON Schema each
external scene's `props[props_key]` must match. `code` lists the package's `.ts` and `.tsx` files under
`components/` and `runner/`. `note` tells the agent that the guide is reference material from the
package's author and never overrides Tubematic's rules, checkpoints or refusals.

With `path` set to one of the files `code` lists, it returns `{style, path, content, note}`, that
file's source. A world style's video imports the package's runner, and the agent reads what it
imports. Any other path is refused, so nothing outside the package's code can be read.

It refuses a video in a built-in style, and a video whose package is broken or gone.

### `stage_style_install`

`stage_style_install(source)` stages an [external style](10-scene-authoring.md#installing-a-package)
package and installs nothing. `source` is `incoming:<name>` (a folder or `.zip` the agent copied
into `~/.tubematic-data/styles-incoming/`), `git:<https url>@<commit or tag>`, or
`gallery:<style id>`. It returns `{pending_id, style_id, label, version, author, source, check,
refusals, flags, files, replaces, expires_at, host_path, container_path, dashboard_link, audit}`.
`host_path` is the staged package on the host, for the person; the agent reads its files with
`read_style_install_file`.
`dashboard_link` is the install screen, built from `dashboard_base_url` when that setting is set.

### `read_style_install_file`

`read_style_install_file(pending_id, path)` returns `{path, text}` for one text file of a staged
package, at most 1 MB, through `style_install.read_file`. The agent workspace denies its Read tool on
`~/.tubematic-data`, where the tokens and the database live, so the staged copy is audited through
this tool.

### `audit_style_install`

`audit_style_install(pending_id, verdict, notes)` records the agent's audit on a staged install.
`verdict` is `no_concerns`, `concerns` or `refuse`. The install screen shows it beside the scan. No MCP
tool confirms or removes an install: the person does both on the dashboard.

### `judge_frames`

`judge_frames(video_id)` is the frame judge: a check that every frame shows what the narrator is
saying and is free of defects, and that the pictures as a whole match the narration and a Freestyle
video's idea, made by someone other than the author. It draws up to 12 stills into
`<video_id>/preview/judge/` as the render will draw them, and returns the prompt for the judges.
`mcp/frame_judge.py::pick_frames` chooses the frames: the opening frame, one frame late in every
segment, the middle of every insert and custom scene, and the last frame. A segment's or an insert's
frame that falls within `CAPTION_SETTLE` frames after a word starts is moved past them, because a
caption starts on a word and fades in, and a judge shown a half-faded caption calls it unreadable. Each
still is paired with the words the narrator says at that moment.

A judge is a fresh subagent with no other context, given `judge_prompt` verbatim as its whole
prompt. It reads the stills with [`judge_read_frame`](#judge_read_frame) and records its answers
with [`judge_frames_record`](#judge_frames_record). Each frame is judged on `shows` (the picture
shows what is being said) and `clean` (no overlap, clipping, empty frame, broken image or another
style's look). Each judge then answers `narration` for the video as a whole, and `idea` too when the
video has an idea ([The whole-video questions](10-scene-authoring.md#the-whole-video-questions)). The style's `review` text and the review text of every insert in the config tell the
judges what is intended. Two judges must agree on every frame and on each of those answers, a frame or
answer they split on goes to a third (`frame_judge.verdict`), and the agent calls `judge_frames` again after each judge to read
the status: `need` says which judge is still owed, and the verdict follows. An agent with no
subagents records one answer with `self_judged`, and the verdict is read from that one answer.

The first call for a video also runs the
[stillness check](11-rendering-and-review.md#the-stillness-check): it measures how long the picture
stays the same, and a stretch over 4 seconds, or an opening with nothing new for 3 seconds, fails the
round beside the judges' findings. The result's `stillness` lists the stretches at once, and
`stillness_note` asks the agent to let the judges answer before it changes anything, so that both
sets of findings cost one round. When the video could not be measured, `stillness` says why and nothing
is held against it.

For a Freestyle video with 3D scenes the judges also fail a frame whose captions lie across the subject or are
hard to read, that is about a quarter empty or more, whose large figure is a few bare shapes or a toy, or whose
place reads as a model on a table. The result's `empty` lists the stretches in which a quarter of the frame or
more is plain black, with `empty_note`, and `played` lists the frames that the playing video draws differently
from the same frame drawn alone, with `played_note` (`played_not_compared` says when some scenes could not be
compared)
([A video filmed in 3D](11-rendering-and-review.md#a-video-filmed-in-3d)).

The verdict is keyed to the scene-config, the timeline and the video's own scene source
(`frame_judge.content_key`), so anything that changes the picture needs new stills and new
judges. When the stills cannot be drawn, the tool records `unavailable` and the check passes, so a
renderer that cannot draw never stops the pipeline. On a failure the result lists `findings` for the
agent to fix. A video changed after a judge failed a frame or the stillness check found a
still stretch, and before the judges have decided that round, starts a new round and counts the old one as failed (`frame_judge._left_round`); the
result's `note` says so. After `MAX_ROUNDS` (3) failed rounds `submit_render` queues the video anyway
([`submit_render`](#submit_render)). The tool calls no paid API, and each still costs CPU.

The 3D world styles keep the [beat gate](#cartoon_beat_gate), which knows their beats, and are not
asked for frame judges. The check lives in `mcp/server.py::_judge_block`, which `submit_render`
calls.

### `judge_read_frame`

`judge_read_frame(video_id, frame)` returns one still the frame judge drew, by frame number, as a
text block and a picture. It reads only the frames the judge prompt lists.

### `judge_frames_record`

`judge_frames_record(video_id, answers)` records one judge's answers: `{frames: [{frame, seen,
shows, clean, why, fix?}, …], video: {narration, idea?, why, fix?}}`, one entry per frame in the prompt's order.
`idea` is present only when the prompt asked it, and `fix` is required when an answer is false. Identical answers are
refused, because the next judge must be a different, fresh one. It is refused when the video changed
after the stills were drawn, and until every frame has been opened with `judge_read_frame` since the
last judge recorded, so answers cannot be recorded for stills nobody looked at. The tool cannot tell
who looked: that each judge is a fresh subagent is the skills' rule. It returns the status after the
record.

---

## Validation and dispatch

### `validate_job`

`validate_job(video_id)` returns `{passed, errors, warnings}`, and `passed` depends only on
`errors`. The agent calls it before `submit_render`. It runs fourteen checks in order:

1. `audio.mp3`, `timeline.json` and `scene-config.json` exist in `<jobs>/<video_id>/`. The location
   is derived from the id and is not read from the stored path columns. A column that is still empty
   means its step did not complete, and reads as missing. A symlink in place of any of the three is
   refused.
2. The audio file is at least 50 KB.
3. The audio has an RMS of at least 100, measured with `pydub`. The check is skipped if `pydub`
   cannot be imported. A decode failure on a corrupt file is an error.
4. Frame counts agree: `timeline.totalFrames` against `scene-config.totalFrames`, and against
   `audioDurationSeconds × fps`, each within ±5 frames.
5. If the video has `script_segments`, they are validated again and the timeline's segments are
   checked for coverage: the first starts near frame 0, the last ends near `totalFrames`, and no
   gap between segments is larger than 45 frames.
6. Every scene named in the config resolves to a file, in `generated/` or `installed/` per its
   `source`. A stale bare `src` that collides with a newer namespaced file is reported. An
   `external` scene must still name a component of the video's own style, in a package that is
   installed and valid, its props must match the schema installed now, and the package's
   components are typechecked with the video.
7. Every image-shaped string in a scene's props has the form `/public/<video_id>/images/…` and
   exists on disk inside that video's `images/` directory.
8. Cartoon 3D readiness, for a config with a Cartoon 3D scene: the video's generated source exists
   and the [beat gate](#cartoon_beat_gate) has passed for the source on disk. An open gate is one
   error naming the tool that closes it. A symlink anywhere in the source tree fails the check.
9. A Bean Explainer, Storybook Atlas, character-style or Flat Vector Science video's own props: each file its
   `customProps` names exists and still passes the source rules `write_scene_config` applied, since
   the agent may have redrawn it since (`server.py::_bean_custom_prop_errors`,
   `server.py::_storybook_custom_prop_errors`, `server.py::_character_custom_prop_errors`,
   `server.py::_fv_custom_prop_errors`).
10. Mascot cues, for a video that has a mascot: the scene-config carries a non-empty `mascot` list.
   `write_scene_config` already checked the cues (see
   [the `mascot` key](10-scene-authoring.md#mascots)).
11. A typecheck of this video's scenes passes: `npx tsc --noEmit -p` with a temporary config that
    extends `tsconfig.json` and includes the video's own `generated/<video_id>/` directory and any
    other generated file its config names. `tsc` follows their imports, so the installed components
    and kits they use are checked too. Other videos' scenes are not: the generated tree holds every
    video the install has made, and a whole-project check grows with it (60 seconds and 1.6 GB per
    call on a 349-video install, against about 3 seconds and 0.3 GB for one video). The timeout is
    60 seconds (`TYPECHECK_TIMEOUT_SECS`). On a timeout the whole process group is killed, because
    `npx` runs `tsc` as a child of its own, and the error asks the agent to call again. The first
    20 lines of a failure are reported. The check is skipped if `npx` is unavailable or the video
    has no generated scenes.
12. On a Freestyle video, the scenes' source (`mcp/scene_source.py`): what makes a frame come out differently each time is an
    error, a drawing effect that multiplies the render time a warning. A 3D scene the video does not allow and an
    import of the Cartoon 3D engine are errors ([Allow 3D](10-scene-authoring.md#allow-3d)).
13. The [text-layout audit](11-rendering-and-review.md#the-text-layout-audit), which is advisory.
    It runs when the checks above found no errors, the `text_layout_audit_enabled` setting is on
    and the video is not Cartoon 3D (a painted canvas has no text rects to measure). Its findings
    go to `warnings`. For a mascot video it also
    reports measured text that may sit under the mascot's box at a sampled frame (the box is the
    engine's whole canvas, emote headroom included). For a mixed-scenes video it also measures the
    pictures on frames 0 and 6.
13. The [picture checks](10-scene-authoring.md#picture-warnings), which are advisory and read the
    scene-config and the timeline only: a data-driven style's opening with no subject, and a turn,
    re-opening or payoff with nothing new on screen near its first word. Their findings go to
    `warnings` after the audit's, whether or not the audit ran.

Checks 11 and 12 each start a Node process (`tsc`, or a webpack bundle and a browser), and several
agent sessions can validate at once. The MCP server runs them for one `validate_job` call at a time
(`_heavy_checks_lock`). A call that waits longer than 300 seconds (`HEAVY_CHECK_WAIT_SECS`) for the
others returns an error that says nothing is wrong with the video and asks for another call.

### `submit_render`

`submit_render(video_id)` is a database write: `VOICE_READY` to `RENDER_QUEUED`. It does not render
and does not wait. It asks the Cartoon 3D and mascot questions again, so a video cannot be queued
by skipping `validate_job`:

- A Cartoon 3D video with an open gate returns `cartoon_not_ready`.
- A mascot video whose scene-config has no cue track returns `mascot_cues_missing`.
- A video in an [external style](10-scene-authoring.md#external-styles) whose package fails its
  checks, read from disk at that moment, returns `style_unavailable` with the reason.
- A video whose current `scene-config.json` and `timeline.json` have no `preview/record.json` of that
  content returns `preview_not_taken`. For an external style the content includes the package's
  fingerprint, so an updated package needs a new look. A config rewritten after the look, such as in a revision,
  needs a new look. A record of `unavailable` passes, so a renderer that cannot draw never stops the
  pipeline. A Cartoon 3D video is not asked: its beat gate is its look.
- A video the [frame judges](#judge_frames) have not passed as it is now returns `judge_not_passed`.
  A 3D world video (Cartoon 3D, Low-Poly Skit) is not asked: its beat gate is its judge. After
  three failed rounds the video is queued all the same (see below).

When it queues a Cartoon 3D video it records the source's fingerprint in
`<jobs>/<video_id>/cartoon/source.json`. The renderer renders that tree or fails the render back to
the agent. When it queues an external-style video it records the package's fingerprint in
`<jobs>/<video_id>/style-source.json`, and the renderer compares it the same way. It removes that
record when it queues a video in a built-in style, so the renderer never checks a package the video
does not use.

Once the checks pass it mixes the video's [sound effects](10-scene-authoring.md#sound-effects) into
`<jobs>/<video_id>/sound/mix.wav` and answers `{"status": "queued", "video_id": …, "sound": …}`.
`sound` is `{"ok": true, "cues": <count>}`, or `{"ok": false, "reason": …}` when the setting
`sound_effects_enabled` is off, the style is Cartoon 3D or Low-Poly Skit, or the mix could not be
built. Sound never refuses a submit: without a mix the video renders with the voice alone.

The answer also carries `judge`: `passed`, `handed_over` (the judges failed the video three times,
so it is queued for a person to see) or `""` (a video with no scene-config to judge). The tool
writes it to `videos.judge_verdict` while the video is still at `VOICE_READY`, together with
`videos.drawn_in_3d`: 1 when a Freestyle video's files hold a 3D scene as they are queued, else 0. For `handed_over`
it also adds a comment that lists the open findings. A video the judges cannot fix would otherwise
loop with the agent for ever, so after `frame_judge.MAX_ROUNDS` (3) failed rounds it reaches a
person, and [Auto Pilot](14-publishing.md#auto-pilot) does not approve it.

The readiness check, the record and the status change run under one per-video lock.
`write_scene_file`, `delete_scene_file`, `write_scene_config` and `cartoon_soundtrack` take the same
lock, and all four refuse a queued or rendering video with `status_mismatch`. No change to the
source, the beats or the mix can land between the gate's answer and the queue, or after it.

---

## Mascot authoring

A mascot's drawing code is written once by an agent and approved by a human. The poller builds one
pending mascot at a time, and that agent session uses these three tools. The library and its review
are the [`/mascots` HTTP routes](05-http-api.md). The per-video agent writes the cue track in
`scene-config.json` and no drawing code.

### `get_mascot_job`

`get_mascot_job(mascot_id)` returns the brief for the version being built (the highest unapproved
one): `{mascot_id, name, kind, description, change_request, previous_code, previous_version,
approved_version, based_on_code, emotions, sheets, renders_left}`.

- `kind` is `change` for any version above 1. For version 1 it is `new` when there is a
  description or a change request, else `surprise`.
- `previous_code` is the code of `previous_version`, the last version before this one that has
  code.
- `based_on_code` is the approved code of the mascot it is based on. A builtin's code is read from
  its repo file.

### `render_mascot_sheets`

`render_mascot_sheets(mascot_id, code, sheet)` works only while the mascot is `BUILDING`. It stores
`code` on the draft version and renders one of the `turn`, `feels` or `act` sheets. It returns the
picture, scaled down for viewing, after a JSON block.

- `mcp/mascot_sheets.py::render_sheet` runs `renderer/remotion/mascot-tools/render-sheet.mjs` on
  software GL in this container, which leaves the GPU free for videos.
- The PNG is written to `<data root>/data/mascots/<id>/v<N>/<sheet>.png`
  (`tubematic_core/mascots.py::sheet_file`), where the API's sheet route and the dashboard read it.
- Changed code deletes the sheets rendered from the old code.
- The render count rises before the render and is capped per attempt at 6
  (`tubematic_core/mascots.py::MAX_SHEET_RENDERS_PER_ATTEMPT`), failed renders included.
- The count's `UPDATE` is bound to `archived = 0`. A mascot archived on the dashboard after the
  check renders nothing, and the tool says it was archived.

### `submit_mascot`

`submit_mascot(mascot_id, notes="")` works only while the mascot is `BUILDING` and all three sheets
exist for the code as it stands. It moves the mascot to `IN_REVIEW` with an update bound to
`BUILDING` and `archived = 0`, so an archive that lands first wins. `notes` goes to the log and the
result and is not stored.

---

## Cartoon 3D authoring

A Cartoon 3D video is code written for that video against the renderer's kit, the fixed library in
`renderer/remotion/src/cartoon3d/`. The code is a `CartoonShort` scene plus the `.ts` modules beside
it (shots and camera, sets, staging) under `scenes/generated/<video_id>/`, written with
`write_scene_file`. The scene-config has one entry whose props carry `cartoon3d: {beats}` (see
[Scene authoring](10-scene-authoring.md#cartoon-3d)).

The rendering tools run the renderer's own command lines (`renderer/remotion/cartoon-tools/`). The
built-in renderer's [stills server](11-rendering-and-review.md#the-stills-server)
(`TUBEMATIC_STILLS_SERVER`) renders the stills, because its container is the one with the GPU. It
serves the shared jobs volume as the composition's public directory, so nothing is staged, and it
re-bundles when the generated source changes, so the next still shows an edit. When the server does
not answer, the tool renders the stills in this container on software GL, over the same directory.

None of the seven tools takes the scene-work claim, because judges call the record tool and may be
other sessions.

### `cartoon_kit_list`

`cartoon_kit_list()` returns every kit file by path under `src/cartoon3d/`: the `VideoDef`
contract, the camera grammar, the runner, `kit/*`, `post/*` and the worked example under
`examples/chicago/`. Tests and the gate's own code are left out.

### `cartoon_kit_read`

`cartoon_kit_read(path)` returns one kit file's source, by a listed path.

### `cartoon_still`

`cartoon_still(video_id, frames)` renders one to six frames as the render will show them, from the
source as it is on disk. It returns them as pictures and keeps them under the job for
`cartoon_read_still`.

### `cartoon_read_still`

`cartoon_read_still(video_id, kind, name)` returns one still. `kind` is `beatgate` or `stills`, and
`name` is a plain file name under the video's `cartoon/` directory. A judge sees what it judges
through this tool.

### `cartoon_beat_gate`

`cartoon_beat_gate(video_id)` renders one still at the middle of every beat and writes a prompt with
each beat's sentence.

The author does not grade its own work. A judge is a fresh subagent with no other context, given the
prompt verbatim. It reads the stills through `cartoon_read_still` and records its own answers
through `cartoon_beat_gate_record`, so the verdict does not pass through the author. Two judges
answer, and a beat they split on goes to a third.

Verdicts are stored under `<jobs>/<video_id>/cartoon/`, keyed by a hash of every source file of the
video, its beats and the narration's words per beat. An edit to the code is judged again, and an
unchanged video is not. `validate_job` and `submit_render` read the stored verdict. Every path
under `cartoon/` (the record, the stills, the mix) is built with `join_below`, so a symlink on the
way is refused.

### `cartoon_beat_gate_record`

`cartoon_beat_gate_record(video_id, answers)` records one judge's per-beat answers. Identical
answers are refused, because the second judge must be a different one.

### `cartoon_soundtrack`

`cartoon_soundtrack(video_id, spec)` synthesises the soundtrack from a spec and mixes it under the
voice to −14 LUFS at the video's length (`cartoon-tools/audio/mix.py`, numpy and scipy).

- The spec lists music sections (by style and level, with hits and dips) and sound-effect cues (by
  generator, time, level, pan and distance). The tool checks its shape, and the engine refuses an
  unknown generator or style by name.
- The music ducks under every spoken word and every effect.
- The returned cue sheet gives each event's level against the music at its moment.
  `loudness.events_under_music` counts the covered ones, which the skill treats as a fix.
- `loudness.events_too_loud` counts the events louder than 4 LU under the voice, and
  `loudness.sections_too_loud` lists the music sections set above -14 LU. The skill treats both as a
  fix and hands a video over only when both are empty. Its guidance puts events at -6 to -14 and
  music at -16 to -20.
- The render muxes the mix when it is newer than the voice.

---

## Configuration and scheduling

### `get_pipeline_status`

`get_pipeline_status()` returns:

| Field | Meaning |
|---|---|
| `paused` | Whether the pipeline is paused |
| `video_counts`, `workable_count` | Counts by status. Archived videos are left out, as in the HTTP API's `/pipeline/status` |
| `active_strategies`, `mining_available` | The active research modes, and whether a Gemini key is stored |
| `pronunciation_lexicon` | The install-wide `{term, respell}` list |
| `elevenlabs_voices`, `elevenlabs_voice_id` | The voice roster and the install default |
| `agents` | The live agents, each `{id, name, models, effort, is_default, weight}` |
| `user_preferences` | The operator's standing preferences (`""` when none) |
| `illustrated_available`, `cartoon_3d_available`, `mascots_available` | The flags `get_video` returns |
| `allow_3d_available` | `true` while Freestyle's Allow 3D switch can be turned on: some renderer's GPU test passed |
| `visual_styles` | Every visual style, as [`GET /visual-styles`](05-http-api.md#get-visual-styles) returns them |
| `spend` | This calendar month's (UTC) spend from the usage ledger |
| `scene_claims` | Every live scene-work claim |

- Each entry of `elevenlabs_voices` adds a derived `pronunciation_mode`, the one `get_video` would
  report for a video on that voice, so a revision that changes the voice can write for a model
  `get_video` does not report yet, and a segment with its own voice is written for that voice's
  model. The stored roster keeps its `{name, voice_id, model_id}` shape, with a `speed` and a
  `description` on a voice that has them. The script writer chooses voices by the descriptions
  (see [Descriptions](08-scripting-and-voice.md#descriptions)).
- `agents` lets a skill offer a video's agent's models and name the effort level it will otherwise
  run at. The HTTP `/pipeline/status` has no such field. The poller reads `GET /agents`.
- `spend` is split into videos, research and other agent sessions, with the unpriced-call count and
  ElevenLabs credits. The `tubematic-status` command reports it (see
  [Settings](../user-guide/05-settings.md#costs)).
- `user_preferences` is how an interactive session gets the text a scheduled run already has in its
  prompt. The docstring tells the agent to apply the parts that fit its current stage, and that the
  text does not override a human checkpoint or a tool contract (see
  [the agent layer](07-agent-layer.md#user-preferences)).

### `pause_pipeline`

`pause_pipeline()` pauses the pipeline. The poller starts no new pipeline or research session.

### `resume_pipeline`

`resume_pipeline()` resumes it.

### `get_research_strategies`

`get_research_strategies()` returns the active research modes and `mining_available`. Like
`get_pipeline_status`, it leaves `mining` out while no Gemini key is stored. The stored list is
untouched, so adding a key brings mining back.

### `set_research_strategies`

`set_research_strategies(strategies)` replaces the list. It refuses a list containing `mining`
while there is no Gemini key, with the message the HTTP API gives. Any other list saved then keeps
a stored `mining`, because the caller was shown the filtered list.

### `get_mining_sources`

`get_mining_sources()` returns the mining list.

### `set_mining_sources`

`set_mining_sources(youtube_urls)` replaces the whole list, with the rule of the HTTP route:
YouTube video URLs only (`watch?v=`, `youtu.be`, `shorts`, `live`, with an 11-character id), each
stored as `https://www.youtube.com/watch?v=<id>`, no repeats, at most 50. A list with any other
entry stores nothing and returns `{"error"}` naming every bad entry. On success it returns the list
as stored. See [HTTP API](05-http-api.md#mining-sources) for the reason.

### `mine_youtube_topics`

`mine_youtube_topics(project_id, youtube_urls)` asks Gemini for spin-off topics and files them
through `create_video`.

The prompt (`_mining_prompt`) carries the domain's `description`, fenced, when it has one. Mining
files Gemini's answer with no agent reading it first, so the domain's scope and instructions
([Domain instructions](07-agent-layer.md#domain-instructions)) have to reach Gemini itself.

It makes one `generateContent` call per YouTube URL at most. The URL is passed as a
`file_data.file_uri`, so Gemini fetches the video itself and nothing is downloaded or uploaded.
Each call's token usage is recorded before its reply is parsed, with no video attached, because one
call can file several topics or none. A reply that fails to parse is skipped and was still billed.

The tool enforces the mining cap itself:

- It reads `max_mining_per_run` from settings. A cap of 0 makes no Gemini call and is checked
  before the Gemini key, so mining switched off is a no-op on an install with no key.
- Every URL is checked before the first call, by the rule `set_mining_sources` applies. One bad URL
  refuses the whole run with an `{"error"}` naming it. Gemini is handed the canonical
  `https://www.youtube.com/watch?v=<id>`, so `source_url` in the result has that form.
- A paused or expired `project_id` is refused before any Gemini call. `create_video` would refuse
  each topic anyway, after a paid call per URL. A run targets the smaller of `max_mining_per_run`
  and the room left under the domain's topic cap.
- It tries the URLs in turn, starting after the one the previous run ended on (the
  `mining_url_cursor` settings row), and asks each for what is left under the target.
- A run makes at most as many Gemini calls as topics it may file. It stops after that many URLs
  whether or not they filed anything, so URLs that return nothing do not cost one call each on
  every run. The next run carries on from the next URL.
- Every prompt lists the 200 most recent video topics, every status included, as already covered.
- The prompt asks for an angle with each candidate (`angle`, `angle_kind`, `angle_score`). The
  kinds and the score signals in it are `tubematic_core.angles.prompt_text()`, the text the
  topic-research skill carries.
- Candidates are filed strongest first, ranked by `producibility_score` plus `angle_score`.
- A candidate's kind goes through `clean_kind` like any other, and a score that is fractional,
  quoted, too large or not a number becomes a whole number or 0. Gemini's reply cannot be asked
  for again, so an odd shape costs at most that one candidate.
- A candidate is not filed, and comes back in `not_filed` with its reason, when it repeats an
  existing topic (70% or more of its significant words in common, after dropping stop-words and
  plurals), scores below 5, has no angle, has an angle that is malformed or scores below 5, or
  arrives after the target is full.
- Each entry of `topics` in the result carries the angle the topic was filed with.
- A domain that fills or is paused by another writer during the run ends the run at the first
  refusal. No further URL is asked, and the topics left over come back in `not_filed`.
- One run happens at a time. A call made while another is running is refused with an error, because
  two runs would read the same cursor and covered list, pay for the same URLs and could file the
  same topic twice.

Asking Gemini for the capped number means extra candidates are not generated, so they stay
available to a later run and no agent has to reject them. See
[Domain pause](02-pipeline.md#domain-pause) and [Topic cap](02-pipeline.md#topic-cap).

### `mark_research_done`

`mark_research_done()` records when research last finished.

---

## The scene-work claim

Authoring a video's scenes takes dozens of calls (image generations, scene writes, config writes)
over many minutes. Two agent sessions doing that to one video would duplicate paid image generations
and overwrite each other's scene files, so the first session to make a guarded call claims the
video.

```mermaid
stateDiagram-v2
    [*] --> Unclaimed
    Unclaimed --> Claimed: first guarded call<br/>while VOICE_READY or<br/>REVISION_REQUESTED
    Claimed --> Claimed: same session calls again<br/>(TTL refreshed to 15 min)
    Claimed --> Unclaimed: submit_render succeeds
    Claimed --> Unclaimed: status leaves the claim window
    Claimed --> Unclaimed: 15 min with no call
```

- The owner is the FastMCP session id. A caller with no session identity does not take or check a
  claim and always proceeds. Every such caller shares one identity, so a claim taken under it could
  not be attributed or released, and would block a real session for the full TTL.
- The TTL is 15 minutes, refreshed on every guarded call, so the claim of a session that stopped
  expires.
- After a scene-work session that ended with the video still in the claim window, the poller waits
  the TTL out before it starts another, which would otherwise be refused with `scene_work_claimed`.
  `scripts/poll.py`'s `CLAIM_COOLDOWN_SECS` must match, and a test reads both.
- The claim window is `{VOICE_READY, REVISION_REQUESTED}`. The revision loop writes scenes while the
  video is at `REVISION_REQUESTED` and then moves it back before submitting. A move within the
  window keeps the claim, and a move out of it releases the claim.
- Six tools take the claim: `generate_image`, `generate_character`, `treat_image`,
  `write_scene_file`, `write_scene_config` and `submit_render`.
- Reads are exempt: `read_image`, `run_code`, `get_scene_config`, `read_scene_file`, `get_timeline`,
  `validate_job`, `list_scene_files`, `get_video`. A session that looked at a video would otherwise
  hold it for the full TTL and block a second session from diagnosing it, and reads are what the
  revision loop starts with.
- `delete_scene_file` and the Cartoon 3D tools do not take it. `generate_voice` has its own mutex
  against a concurrent call on the same video.
- A refused call returns `{"error": "scene_work_claimed", "video_id", "claimed_by", "detail"}`.

`get_video` reports `claimed_by` and `claim_expires_in_secs`, and `get_pipeline_status` lists every
live claim. Both are for diagnosing a stuck video.

The claim is an in-process dictionary. It does not reach the Flask API, the worker or the renderer,
and it does not hold across more than one MCP replica. A status change made from the dashboard does
not release a claim. The TTL does.

---

## Naming rules

### Scene and image names

Scene and image names must match `^[a-zA-Z0-9][a-zA-Z0-9-]*$`: alphanumerics and hyphens, starting
with an alphanumeric. Each is stored with a suffix, so it must leave room for the suffix inside the
255-byte file-name limit:

| Name | Limit | Why |
|---|---|---|
| Scene name | 251 characters | Stored as `<name>.tsx`. Refused when its path is built, before anything is written |
| `generate_image` name | 250 | The extension is known after the provider answers, so the name leaves room for `.webp`. Refused before the paid call |
| `generate_character` name and `reference` | 251 | The tool always writes and reads `<name>.png` |
| `read_image` name | 251 | It finds a file that exists, so it allows the room the shortest extension needs |

A scene `src` in `scene-config.json` is `"scene-name"` or `"video-id/scene-name"`, and nothing
deeper. The `video_id` half must be a usable video id, as below.

### Video ids in paths

A `video_id` that becomes part of a path must be usable as one path component: no `/` or `\`,
neither `.` nor `..`, no control characters, at most 255 bytes
(`tubematic_core/ids.py::is_component`). Every tool that builds a path from one checks this first
and returns `{"error"}` otherwise: `generate_voice`, `generate_image`, `generate_character`,
`read_image`, `run_code`, `write_scene_file`, `write_scene_config`, `get_timeline`, `get_scene_config`,
`validate_job`, and `read_scene_file` and `delete_scene_file` when a `video_id` is given. The check
makes each tool safe without the video lookup, which one of them skips.

The rule is looser than the rule for a new id, so a video filed under an older id, such as `a.b`
or one longer than 128 characters, keeps working at every tool and in the renderer. An id of 252
to 255 bytes has working job files and cannot render, because the output file is `<video_id>.mp4`.
See [Ids that become paths](03-database.md#ids-that-become-paths).

Every path these tools touch (job files, `images/` and the image files in it, and
`generated/<video_id>/<scene>.tsx`) is derived through `tubematic_core/jobfiles.py`. A symlink in
any component below the jobs or generated-scenes directory is refused, including one that stays
inside it: `generated/vid_a` linked to `generated/vid_b` would let one video read, overwrite or
delete another's scenes. `read_image` skips a symlinked image file, as the renderer does when it
stages `images/`. `generate_image` checks the way to `images/` before the paid call.

### Video titles

Video titles are capped at 70 characters. `create_video` clips at the last whitespace at or before
the cap, or cuts hard for a single long token, and returns a warning, because a create often
happens during a research run. `update_video` rejects, because an update is an edit the caller can
redo.

---

## Error redaction

Tool errors are posted into the `comments` table, which the dashboard displays. Gemini and OpenAI
keys are removed from any error string before it is returned, because an HTTP client library can
put a request URL, and anything in it, into an exception message.

---

## No agent-authored Python

No MCP tool runs code that the agent wrote inside the MCP container. That container mounts the database
that holds every API key, and Python cannot sandbox its own imports. [`run_code`](#run_code) hands the code
to a separate container with no network and no secrets, through a spool folder, and answers
`sandbox_unavailable` when that container is down instead of running the code here.

---

## Database

The server talks to SQLite directly: WAL journal mode, foreign keys on, row factory set, no ORM.
Nearly every tool calls `_init_db`, which calls `tubematic_core.db.migrate()`. The call is cheap
when no migration is pending. See [Database](03-database.md#migrations) for the schema and the
migration model.
