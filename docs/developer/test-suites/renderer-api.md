# `renderer/api/tests`

The suite covers the code under `renderer/api/`: the Flask pipeline API (`pipeline.py`), the render
gateway (`render_gateway.py`), the renderer (`render_agent.py`), the worker (`worker.py`), and the
postforme, Gemini and Discord clients. It needs `pytest` and the packages in
`renderer/api/requirements.txt`. Run it in its own `pytest` invocation: `renderer/api/tests` and
`scripts/tests` are both packages named `tests`, so the second one collected fails to import.

```bash
python -m pytest renderer/api/tests
```

Three containers run this code, and each entry names the one that acts. `tubematic-api` serves the
pipeline API and the render gateway. `tubematic-worker` runs `worker.py`. Both read and write the
database. `tubematic-renderer` runs `render_agent.py`, which has no database: it renders what the
gateway hands it and reports back. `render_results.py` holds the rules that move a video when a
render ends. The gateway and the worker call it.

Two helper modules serve several files. `render_client_env.py` wires the real renderer client to the
real gateway app over an httpx `WSGITransport`, with a migrated temporary database and a fake
Remotion process. `builtin_gpu.py` stores a GPU test result on the built-in renderer's row the way
the gateway stores one from a heartbeat.

## The pipeline API

### `test_pipeline.py`

Covers the blueprint in `pipeline.py`: most routes on [HTTP API](../05-http-api.md), the
`SETTINGS_SPEC` checks, and the helpers in `db.py`. The files after it cover single routes and rules
in more depth.

- The install's own speech server: `speech_api_url` is stored as typed, cleared with an empty
  string and refused when malformed, `speech_api_key` is masked, and a server voice shares the
  roster with ElevenLabs voices. A server voice's
  [preview](../05-http-api.md#post-voicesvoice_idpreview) asks the server once, is cached, is free
  and records no usage. Without an address it answers `503`, and a refusal by the server `502`. A
  preview cached for one server is not replayed for another.
- Videos: the list, actionable and workable routes, guarded status changes, comments and titles.
  `VIDEO_APPROVED` stays out of `WORKABLE_STATUSES`, because
  [the agent cannot publish](../14-publishing.md#the-agent-cannot-publish) and the poller would
  start a paid session on every tick for a video the agent cannot move.
- Agents: the weighted deal (`_pick_agent_id` over [`agent_deck`](../03-database.md#agent_deck)),
  the `/agents` routes, and the per-video agent, model and effort picks with their
  [freeze outside a human checkpoint](../02-pipeline.md#the-agent-group).
- The poller's no-progress record,
  [`POST /videos/<id>/agent-outcome`](../05-http-api.md#post-videosvideo_idagent-outcome): the
  count, the stuck flag at `AGENT_NO_PROGRESS_CAP` and its release. A repeated `session_key` counts
  once, and the route does not write `updated_at`, which orders the poller's queue and times the
  stalled-voicing check.
- Settings: defaults, type and bound checks, saves that apply all keys or none, the voice roster,
  voice previews, the lexicon, the image models and the webhook probe on save. `user_preferences`
  has a length cap and a NUL check because the text travels to the agent as one command-line
  argument.
- Research: the research modes, [mining sources](../05-http-api.md#mining-sources) and run
  accounting. Mining is left out of the answers while no Gemini key is stored, and the stored list
  keeps it, so a key added later brings it back. No `POST /research/mine` route exists, because
  mining runs only through the MCP tool and its guards.
- [Script profiles](../05-http-api.md#script-profiles): the routes, archiving and the two-session
  cap of `record-attempt`.
- Publishing: accounts, publish, [scheduling](../14-publishing.md#scheduling-a-post)
  (`resolve_schedule`), [cancel](../14-publishing.md#post-videosidschedulecancel),
  [retry](../14-publishing.md#post-videosidpublishretry), the publish prefill and `GET /analytics`.
  A video is [claimed](../14-publishing.md#the-flow) before any postforme call, an ambiguous
  `create_post` failure keeps the claim, a request fills the post id on its own rows only, and a
  retry asks postforme first. Connecting an account requests `posts` and `feeds`
  [whatever the body says](../14-publishing.md#why-feeds-is-always-requested).
- Costs and logs: [`POST /usage/agent-session`](../05-http-api.md#post-usageagent-session) and its
  idempotency on `session_id`, the spend summary in host-timezone days, the price table, and
  [`GET /logs`](../05-http-api.md#get-logs) with the request log.
- `/pipeline/status` compares the version with `tubematic_core.version.version()`, so a second
  definition that drifts fails the test. `/stats` stays a map of status to count, because callers
  iterate it.
- Copies of shared rules: `_truncate_title`, the checkpoint freeze, `_pick_agent_id`,
  `WORKABLE_STATUSES` and the mining refusal are compared with `mcp/server.py`. `AGENT_EFFORTS` is
  read from all four copies as source text, and the model sets and `AUDIO_TAGS` of
  `tubematic_core/voice_models.py` are compared with the dashboard's TypeScript copies, as is
  `REMOVED_STYLE_LABELS` of `tubematic_core/visual_styles.py`. See
  [The hand-copied constants](../01-architecture.md#the-hand-copied-constants).
- Schema: `_init_db` brings an older database up to date and can run twice, and no process holds a
  `CREATE TABLE IF NOT EXISTS` of its own outside `tubematic_core/migrations/`.

Trap: `_read_all_settings` returns raw values for internal callers, and both `/settings` responses
[mask](../04-settings.md#masking) them. Masking the `GET` alone leaks a key on every save. The AI
review tests in this file mock `httpx.Client` whole and accept any request shape, so the request
itself is checked in `test_ai_review.py`.

### `test_job_paths.py`

Covers [ids that become paths](../03-database.md#ids-that-become-paths) and the four
[path columns](../03-database.md#path-columns), at the API.

- A new video or project id must be a plain path segment. An existing domain with an odd id (such as
  `node.js`) stays editable, because the dashboard re-sends the id on every save.
- `PATCH /videos/<id>` refuses each path column and applies nothing, including when a status change
  rides along.
- Archive, publish, the retention backlog and the publish dialog's duration derive the file from the
  ids. A planted `video_path` or `timeline_path`, a project id of `..` and a symlinked timeline are
  each ignored or refused.

Trap: a reader that trusts a path column lets one tampered row delete or upload another video's
render.

### `test_manual_submit.py`

Covers [`POST /videos/manual`](../05-http-api.md#post-videosmanual), the route behind the
dashboard's **New Video** page.

- Every submission is filed into the `manual` domain. The route creates it on first use as an active
  non-seed and does not overwrite it after someone renames it.
- A picked agent is kept, and a title over 70 characters is refused. `POST /videos` does the
  opposite on both counts: it deals the agent and clips the title.
- Picks are type-checked on the raw value, so `false` or `0` is refused and is not read as "use the
  default". A refused model returns the dealt card to the deck.

Trap: `_conn()` commits on exit, so a refusal that runs after the domain `INSERT` leaves an empty
`manual` domain behind on every bad submission. The tests that assert nothing was written guard the
order of the checks.

### `test_storage.py`

Covers [`GET /storage`](../05-http-api.md#get-storage), the dashboard's disk-usage figures.

- Each data folder is measured once. Voice previews and mascot sheets have their own lines and are
  not counted again under their parent folders.
- Without a readable host snapshot, `host` is `null` and the total is the data alone. The folder
  walk is cached, and the snapshot is read on each request.

Trap: the build cache is machine-wide, so it stays out of the total.

### `test_hosttz.py`

Covers `hosttz.host_timezone()`, the source of the timezone label in the dashboard.

- The IANA name comes from `TZ`, then `/etc/timezone`, then the `/etc/localtime` symlink. A value
  that is not an IANA name falls through to the next source, and the name is `None` when nothing
  resolves.

Trap: `timezone_label` comes from `datetime.now().astimezone()`, which reads glibc's cached zone. A
test that changes `TZ` must call `time.tzset()`, and the fixture restores the zone afterwards.

## Authentication and startup

### `test_api_auth.py`

Covers the API's bearer token (`api_auth.py`) and the dashboard's
[password login](../05-http-api.md#post-authlogin).

- Every route except the two health routes answers `401` without the right token. The sweep
  includes an unknown path, so a route added later is covered.
- The login needs the token too, refuses an oversized password before hashing it, and backs off
  install-wide after repeated failures. One password check runs at a time: a login that arrives
  while another is hashing gets `429` with `Retry-After: 1` and is not hashed.
- The password hash is absent from `GET /settings`, and `POST /settings` cannot write it.
  `server.py` refuses to start without the token file.

Trap: the check is installed on the app and exempts the health routes by endpoint name. A check on
the blueprint misses routes outside it, and a path-prefix exemption would open `/render/gpu` along
with `/render/health`. Without the single check slot, a burst of logins passes the backoff before
any failure is recorded, and each one hashes about 32 MiB.

### `test_secret_key_copies.py`

Covers the three lists of secret-typed settings keys: `SETTINGS_SPEC` in `pipeline.py`, and the
copies in `mcp/server.py` and `scripts/collect_diagnostics.py`.

- All three name the same keys. The copies are read with `ast`, so the test needs neither process's
  dependencies.

Trap: neither copy can import `pipeline.py`. A key missing from one is a credential that process
redacts by pattern only, or does not redact.

### `test_entrypoint.py`

Covers the permission steps of [`renderer/entrypoint.sh`](../16-infrastructure.md#rendererentrypointsh),
run as a subprocess against temporary directories.

- The shared logs directory ends up in the data directory's group with group read, write and search,
  plus setgid. The test starts from `0755` and from `0700`, where write without search is useless.
- A missing logs directory does not stop the container.

Trap: `poll.py` appends to the logs directory from cron as the host user. A logs directory left
root-owned keeps every poll entry off the dashboard's Logs page.

Needs: a non-root user. The file is skipped as root, and the fallback branch for a root-owned
directory has no test.

## Domain rules

The MCP server enforces these rules too, and `mcp/tests` holds its halves. `POST /projects` replaces
the whole row, and the dashboard re-sends every field on each save. The description limit and the
defaults for script profile, style, voice, mascot and agent are therefore checked only when the
value changes. An unchanged value that has become invalid since still saves, because refusing it would
block every other edit to that domain.

### `test_project_pause.py`

Covers [domain pause](../02-pipeline.md#domain-pause) over HTTP.

- `POST /videos` refuses a paused domain with `409` for every research mode and accepts
  `strategy: manual`.
- Only a seed can be paused. `POST /projects` and `/projects/<id>/status` refuse a paused non-seed,
  and a non-seed that is already paused can still be activated.
- A pause that commits between the check and the `INSERT` still refuses, because
  `_DOMAIN_OPEN_GUARD` is part of the `INSERT`.
- The test executes the MCP server's copy of the shared block and compares the refusal messages,
  the guard, the topic-cap bounds and SQL, and the description limit.

Trap: `POST /videos` can be called without the MCP server, so a refusal in the MCP tool alone leaves
a second way to file into a paused domain. The agent can reach both, so both must give it the same
message.

### `test_project_delete.py`

Covers [deleting a domain](../02-pipeline.md#deleting-a-domain), `DELETE /projects/<id>`.

- Refused with `404` for an unknown domain and `409` for an active seed, a non-seed and `manual`,
  and for a video in each status that `DELETE /videos/<id>` also refuses.
- A delete removes the domain, its videos, comments, publications and metrics, its job and output
  directories and its Auto Pilot entry. A second domain's rows and files are untouched.
- `usage_events` and `usage_event_videos` survive.
- An output directory name or a video id that would resolve outside its own folder (a legacy id
  with a separator that lands on a neighbour's job directory) is reported in `file_errors` and never
  followed.
- A renderer whose `current_video_id` names a deleted video is cleared.

Trap: the cost ledger staying is the case to keep. The Costs page buckets spend as videos or
research by the `usage_event_videos` links, so deleting them would move money between buckets.
Nothing cascades from `projects`, so a new table that holds a video id has to be added to the route.

### `test_topic_cap.py`

Covers the [topic cap](../02-pipeline.md#topic-cap) over HTTP.

- `POST /videos` refuses an expired domain for every research mode and accepts `manual`.
  `POST /videos/manual` files past the `manual` domain's cap, because the **New Video** page always
  files there.
- A topic committed between the check and the `INSERT` is still refused.
- `POST /projects` refuses a cap outside the bounds. A cap below the current count expires the
  domain at once.
- Mining at the cap is covered in `mcp/tests`, because mining runs only through the MCP tool.

### `test_project_description.py`

Covers a domain's description on `POST /projects`.

- A multi-line description is stored verbatim. The limit is `PROJECT_DESCRIPTION_MAX_CHARS`, counted
  in code points as the dashboard counts it.
- One character over is refused on a new domain and as a change to an existing one, and nothing is
  stored.

Trap: `test_an_unchanged_over_cap_description_still_saves_other_edits` plants a description longer
than the limit and re-sends it with another edit. It must save.

### `test_default_script_profile.py`

Covers a domain's default script profile.

- `POST /videos` seeds the default onto curriculum videos only. Trending, mining and manual videos,
  `POST /videos/manual` included, do not get it.
- A default archived since seeds nothing, and a later change does not reach videos already filed.
- `POST /projects` refuses a non-string, unknown, archived or not-`READY` profile when the default
  changes. The type check runs on the raw value, so `false`, `0` and `[]` are refused and are not
  read as "no default".

### `test_research_agent_settings.py`

Covers the three `research_agent_*` settings and their checks in `POST /settings`
([The research agent is checked on write](../04-settings.md#the-research-agent-is-checked-on-write)).

- The keys default to blank, and a live agent with one of its models and a valid effort is stored.
- An agent that is unknown or uninstalled, a model with no agent, a model the agent does not offer
  and an effort outside the levels are each refused, with the `research_agent_*` name in the reason
  and not the domain's.
- A model alone is checked against the stored agent. Changing the agent while the stored model
  stays is refused, which is why the dashboard clears the model in the same request.
- A pair that went stale never blocks an unrelated save, and can be cleared back to blank.

Trap: The check runs only when the pair changes. A check on every save would lock the whole
settings page for an install whose research agent was uninstalled.

### `test_domain_agent.py`

Covers a domain's agent, model and effort: `_domain_agent`, `_domain_agent_error`, and their use in
`POST /videos`, `POST /videos/manual` and `POST /projects`
([Assignment](../07-agent-layer.md#assignment)).

- `POST /videos` copies the three values onto a video of every `strategy`. A domain with no agent
  is dealt one through `_pick_agent_id`, and a video that takes its domain's agent writes nothing
  to `agent_deck`.
- A domain agent uninstalled since falls back to the deal without its model. A model the agent
  dropped seeds `''`. An effort with no agent is copied onto the dealt agent's video.
- `POST /videos/manual` takes the `manual` domain's three values when the request names no agent,
  and none of them when it names one. A model or effort in the request replaces the domain's.
- `POST /projects` refuses an agent that is not live, a model outside the agent's list, a model
  with no agent, and a non-string. It checks the agent and model as a pair, when either changes.
- `POST /projects` accepts the stored agent again with a blank model while that agent is
  uninstalled, and refuses a new model for it.
- `_domain_agent` and `_domain_agent_error` return what the MCP server's copies return, over every
  branch. The MCP copies run with the MCP server's own `_agent_id_error` and `_agent_model_error`.

Trap: the pause and topic-cap race tests replace `_pick_agent_id` to act between the early check
and the `INSERT`. `_domain_agent` must keep calling it on the path that deals, or those tests pass
without testing the race.

## Style, voice and mascot choices

### `test_external_style_routes.py`

Covers external styles over HTTP:

- An installed external style with a valid package can be chosen for a video and as a domain
  default, and a domain default seeds curriculum videos. A broken package is refused on `PATCH`, on
  `POST /videos`, on `POST /videos/manual` and as a domain default, with the package's reason, and a
  style that is not installed is refused as not installed.
- `GET /visual-styles` lists installed styles with `external` set, and a broken one as unavailable.
- A caller that still sends `external_styles_in_auto` gets a `200`: the key is dropped, a valid key
  sent beside it is saved, and no row is stored for the dropped one.

### `test_styles_api.py`

Covers `renderer/api/styles_api.py`, installing and removing external styles.

- Staging a zip shows the check and the scan, serves the staged package's text files and refuses a
  path outside it, and installs nothing.
- Confirming needs the dashboard password: no password (`400`) or a wrong one (`403`, never `401`,
  which the proxy would report as its own token refused) is refused, and the right one
  installs and approves the package, which `GET /visual-styles` then lists as available. The confirm
  shares the login's throttle.
- A bad upload, an `incoming` source (an MCP-only source) and an unknown kind are refused, and an
  upload over the cap is `413` before its body is read, chunked or not; a pending install can be discarded.
- A package copied in by hand is listed as waiting for review and is approved through the same
  screen.
- Removal is refused while an unfinished video or a domain default uses the style, and leaves the
  settings table alone. `GET /external-styles` rows carry no `in_auto`. A built-in style cannot be
  removed.
- The gallery lists the index from `style_gallery_url` (https only) with the installed version, and an
  install from the curated gallery is marked reviewed. The setting's default is the curated gallery.

Trap: the dashboard relays every call with the same API token an agent on the host can read, so the
password is the only proof that a person said yes. A test that confirms with the token alone would
hide the hole the design closes.

### `test_visual_style.py`

Covers the visual style over HTTP and the style contract of the AI review prompt
(`ai_review._register_block`).

- `visual_style` is writable at `TOPIC_PROPOSED`, [frozen](../02-pipeline.md#the-topic-group) after
  it, and still accepted on the approving request that carries the status change. A domain's default
  style reaches curriculum videos only.
- `illustrated` needs an OpenAI key (a settings row or the environment). Without one it is refused
  on `PATCH`, on an explicit `POST /videos` and as a new domain default, with one shared message.
- The review prompt states the canvas and the figure clauses for the video's style. The contract
  rules out three false positives (flat art as low quality, a held pose as broken animation, a white
  frame as a blank frame) and still asks for a review of legibility, safe zones and sync.
  [The prompt's guard clauses](../21-ai-review.md#the-prompts-guard-clauses) explains each clause.
- The API and the MCP server use the same style rules: each of `pipeline.py`'s style names is the
  object `tubematic_core.visual_styles` holds, and `mcp/server.py` imports the same names from it.
  The GPU gate passes only `working` and gives `unknown` its own message.
- `GET /visual-styles` lists Freestyle first and every [style pack](../10-scene-authoring.md#style-packs),
  says why a style is unavailable on the install, and `motion_graphics` can be chosen with nothing
  configured. An insert style (Code Scenes, Format Packs) is refused as a video's style, and the list
  marks each style's `role`.

Trap: a default inherited from the domain is kept and not rewritten when no OpenAI key is stored.
The approving `PATCH` refuses it, before any spend. An unknown canvas must produce no contract,
because a wrong contract tells the reviewer to accept defects.


### `test_freestyle_3d_api.py`

Covers Freestyle's [Allow 3D](../10-scene-authoring.md#allow-3d) switch over HTTP: `allow_3d` on
`PATCH /videos/<id>` and `POST /videos/manual`, `default_allow_3d` on `POST /projects`, and the seeding
of a new video.

- A new video starts with the switch off. A person turns it on at the topic while a GPU works, on any
  renderer, and it is frozen after the topic. It is a boolean.
- It cannot be turned on without a working GPU, with a message of its own for a GPU not tested yet. An
  approval may send a stored switch again after the GPU has gone.
- A picked style cannot hold the switch, picking one turns it off, and `freestyle` sent again keeps it. A
  return to the topic keeps the switch and clears `drawn_in_3d`.
- New Video takes the switch, refuses it without a GPU or on a picked style before anything is filed,
  and otherwise takes the `manual` domain's default.
- A domain's switch seeds its new Freestyle videos of every `strategy` while a GPU works. A video filed
  when the GPU has gone starts 2D and is not refused. A domain save without the key stores off, and a
  stored switch survives every other edit after the GPU has gone.
- `GET /visual-styles` says on the Freestyle row whether the switch can be turned on.

Trap: `POST /projects` replaces the whole row, so the dashboard sends the switch with every edit of a
domain. The GPU is therefore checked only when the switch goes from off to on.

### `test_freestyle_api.py`

Covers Freestyle over HTTP ([Freestyle](../10-scene-authoring.md#freestyle)).

- A sent `auto` is stored as `freestyle` on `POST /videos`, `POST /videos/manual`, `PATCH` at the
  topic and `POST /projects`. A video sent with no style, or `""`, is stored as Freestyle. A domain
  sent `""` keeps no default.
- `GET /visual-styles` leads with Freestyle, which hosts no inserts, and has no `auto` row.
- `POST /settings` with the removed `external_styles_in_auto` alone answers `200` and stores nothing.
  Beside a valid key it saves that key. `GET /settings` and `SETTINGS_SPEC` do not list it, and an
  unknown key is still a `400` that names it, also beside the removed one.
- A new video has `idea` `''`.

Trap: a caller written for the earlier setting must not fail on it, and an unknown key must still
fail. A route that accepted any key to be lenient would hide a typo in a real setting.

### `test_inserts_api.py`

Covers the per-video Inserts setting and the HTTP side of insert scenes
([Main styles and inserts](../10-scene-authoring.md#main-styles-and-inserts)).

- A new video starts on Freestyle with the Inserts setting `auto`; a person sets `insert_mode` at
  the topic, a bad value is refused, and the setting is frozen after `TOPIC_PROPOSED`.
- A domain's `default_insert_mode` seeds every new video in it; a domain save that leaves it out
  means `auto` (the route is a full replace) and a bad value is refused.
- An insert style is refused as a domain default on a change only, as a New Video style and on
  `POST /videos`. New Video takes the setting, or the manual domain's default.
- A return to the topic clears the inserts chosen for the old main style, and gives an insert style
  a person chose back to Freestyle (a person's main style is kept).
- The review prompt names each insert's times, its transition frames included, with its style's
  insert review text, never a main style's; with no inserts it adds nothing.
- A custom scene is named with its times and told to be intended, so the reviewer reports only
  what breaks the main style's look.
- `GET /visual-styles` marks insert styles and which styles host inserts. Freestyle and Cartoon 3D
  host none, and no row is called `auto`.
- A single video reports `insert_summary` (count, seconds, styles) from its scene config, and `null`
  before one is written.

### `test_style_pick.py`

Covers the rules that give a pick and a Freestyle video's idea back over HTTP, and the absence of a
route that switches a video's style
([The idea](../10-scene-authoring.md#the-idea)).

- `POST /videos/<id>/switch-style` answers `404` or `405` and changes nothing.
- A changed `visual_style` clears the pick and the recorded renderer and canvas, and the same value
  sent again keeps them. A changed style at the topic clears a Freestyle video's `idea`, and the same
  style keeps it. An approval that changes the style and sets a mascot is not refused for the old
  Cartoon 3D renderer.
- A move back to `TOPIC_PROPOSED` returns a pick a person did not make to Freestyle and clears a
  Freestyle video's `idea`. A style a person chose survives it, and an approval keeps the pick.
- `GET /videos/<id>` returns `idea` as stored, `''` for a video with none, and the pick columns.
- Both processes use the shared `TOPIC_RESET_SET` and `style_change_clears_pick` from
  `tubematic_core/visual_styles.py`, read from the two sources as text.

Trap: the dashboard re-sends the style picker's value on every approval, so a rule that cleared the
pick or the idea on any `visual_style` write would erase them at the first approval.

### `test_formula_pick.py`

Covers `POST /videos/<id>/switch-formula`, `POST /videos/<id>/switch-opening`, `formula_choice` on
`PATCH` and on the two creation routes, `default_formula_id` on `POST /projects`, and the
`auto_experimental_formulas` and `learned_routing` settings
([How a formula is picked](../08-scripting-and-voice.md#how-a-formula-is-picked)).

- The formula switch moves the video to `TOPIC_APPROVED`, swaps the pick and the runner-up, makes
  the new pick the person's choice and adds a human comment. A second switch goes back, and an
  experimental runner-up needs no setting. It empties `formula_evidence`, which the opening switch
  keeps, and the video read carries it.
- `learned_routing` is on by default and takes only a boolean.
- The opening switch marks the chosen opening as the one in use, clears its note, sets `hook_type`,
  moves the video to `TOPIC_APPROVED` and adds a human comment that quotes the opening. It keeps a
  held pick and clears `formula_id`, so the old script cannot move on before a rewrite. A video scripted before formulas were picked can use it and gets its script's formula
  as the pick, and one whose formula this version lacks is refused.
- Each switch is refused away from `SCRIPT_READY` and for an archived or unknown video. The formula
  switch is refused with no pick, no runner-up or a runner-up that the installed version does not
  have. The
  opening switch is refused for the opening already in use, an index outside the stored openings
  or of the wrong type, and a script with no stored openings. A refusal changes nothing.
- A move back to `TOPIC_PROPOSED` empties the pick and keeps the person's choice. A script revision
  keeps the pick. A script written by hand through `PATCH` empties the pick and keeps the choice.
- `formula_choice` is writable at `TOPIC_PROPOSED` only, takes `""` for Auto and an experimental
  formula with the setting off, and refuses a value that is no formula.
- `default_formula_id` is stored, is reset by an edit that leaves it out, must be a formula when it
  changes, and a stored one that was dropped does not block another edit. It seeds every new video
  whatever its strategy, a formula sent with the video wins over it, and a default that is no
  formula seeds nothing. A New Video submission takes its own pick, or the Manual Videos domain's
  default.
- `auto_experimental_formulas` defaults to off and takes a boolean. `GET /script-formulas` says which formulas are
  experimental.

A Freestyle video with no style pick can switch its formula and its opening at `SCRIPT_READY`: it
has no pick to wait for.

Trap: neither switch edits the stored script. A new formula or a new first sentence over the old
body would be a script nobody wrote, so both send the video back to be rewritten.

### `test_script_record.py`

Covers a script's record over HTTP
([What a script records](../08-scripting-and-voice.md#what-a-script-records)).

- Every video route returns `hook_alternatives` and `script_warnings` as lists, `[]` for a video
  with no record.
- A `script` written through `PATCH` clears the four record columns. A `PATCH` that leaves the
  script alone keeps them.
- `GET /script-formulas` lists every formula and every hook type with its label.

### `test_topic_angle.py`

Covers the [topic's angle](../02-pipeline.md#topic-angle) over HTTP: `GET /angle-kinds`,
`POST /videos`, `POST /videos/manual` and `PATCH /videos/<video_id>`.

- `GET /angle-kinds` serves `tubematic_core.angles.public_list()`.
- `PATCH` changes the sentence and the kind at `TOPIC_PROPOSED` and answers `409` at every other
  status. A changed sentence or kind sets `angle_score` to 0, and the same angle saved again keeps
  its score. A body with `angle_score` alone has nothing it may write.
- `POST /videos` stores an angle it is sent and requires none. `POST /videos/manual` accepts no
  angle, a blank one, a `null` one and `none` spelled out as no angle, and stores a given angle with
  score 0.
- A malformed angle is refused on all three routes. On `POST /videos/manual` the refusal leaves no
  video and no `manual` domain behind. A `null` score on `POST /videos` reads as unscored.
- The edit works on a video whose style takes no mascot (Under the Hood, Cartoon 3D), alone and
  together with the approval.
- An edit of the angle alone leaves `updated_at` as it was, so the worker does not announce the
  topic again. A kind is stored by its id whatever its spelling.

Trap: the script writer reads the angle from the moment a topic is approved. A test lands an
approval between the route's status read and its `UPDATE`, and the edit must write nothing. It was
confirmed to fail without the status in the `UPDATE`'s `WHERE`.

Trap: for a style that takes no mascot, `patch_video` rebuilds its parameter list from the body's
fields. Anything appended to the `SET` list before that point loses its parameters and the request
fails with a binding error, so the score reset is appended after it.

### `test_voice_models.py`

Covers per-voice ElevenLabs models over HTTP.
[Keeping a script and its voice together](../08-scripting-and-voice.md#keeping-a-script-and-its-voice-together)
owns the rule.

- A voice change the stored script cannot use is refused with `409` at the checkpoint and changes
  nothing. A voice whose model was edited in Settings after scripting is caught at approval.
- Approving with the video's own, compatible voice is not refused.
- The video payload's `voice_conflicts` comes from the function the refusal uses, so the dashboard's
  greyed-out voices and the `409` agree.
- A domain's `default_voice_id` seeds every video filed into it on every creation path.
- At `TOPIC_PROPOSED` no voice conflicts, even with an old script stored, because approving has the
  script rewritten. The same row at `SCRIPT_READY` is refused.

Trap: a voice written under the `TOPIC_PROPOSED` waiver is bound to that status in its `UPDATE`. A
test moves the video to `SCRIPT_READY` mid-request, and the write must match no row. Without the
refusal, the result is a paid voicing that reads IPA aloud or drops a pronunciation.

### `test_video_voice_info.py`

Covers `voice_info`, the voice and model a single-video response reports for the read-only Voice
rows of the video modal.

- A voiced video reports the model the usage ledger recorded for its last voicing call.
- A video with no ledger row of its own reports the current setting. A voice that left the roster
  keeps its id with an empty name.
- A `PATCH` response carries the field. `GET /videos` does not, because it would cost a ledger query
  per row.
- It carries the voice's roster speed and, before voicing, the speed the voicing will use; once
  voiced, the recorded speed, unchanged by a later roster edit, and none for a video voiced before
  it was recorded.

Trap: a voice's model can be edited in Settings after voicing, so reading the roster names a model
the audio was not made with. The ledger is ignored from `TOPIC_PROPOSED` through `VOICING`: a
revision may have switched the voice, and the old row would pair the new voice with the old model.

A video spoken in two voices reports the model of the video's own voice, read from the ledger rows
tagged with it, and lists the other voices of its segments in `other_voices`. A changed install
default still reports the voiced model, and a video whose own voice spoke no line reports the
current setting.

### `test_voice_speed.py`

Covers a voice's speed in `POST /settings` and in voice previews, and a video's own speed in
`PATCH /videos/<id>` ([Speed](../08-scripting-and-voice.md#speed)).

- A speed is saved on every model, `eleven_v3` and `eleven_v4` included; a speed of 1.0 is never
  stored, and a roster without a speed round-trips unchanged. A speed out of range or off the 0.05
  step is a `400`.
- A preview at 1.0 sends no speed and keeps the cache key previews had before speeds. A changed
  speed makes a new preview. On `eleven_v4` the preview is recorded at 1.0 and stretched, a native
  preview is not stretched, and one that needs a stretch with no `ffmpeg` is a `503` before any
  call. A new speed for a v4 preview whose 1.0 recording is cached costs no call, and a stretch that
  fails keeps the recording for the retry, once: a cached one that fails again is deleted.
- A person sets a video's `voice_speed` at `SCRIPT_READY`, and `null` gives it back to the voice.
  The approving `PATCH` may carry it. Out of range is a `400`, any other status a `409`, and a
  status change racing the write leaves the speed unset.

Trap: older versions read a roster with any key they do not know as empty. Keeping `speed` out of
a roster nobody changed is what lets a rollback still read it.

### `test_voice_descriptions.py`

Covers a voice's description in `POST /settings`, and an empty `voice_id` on a video
([Descriptions](../08-scripting-and-voice.md#descriptions)).

- A description is saved with its voice, on one line, beside a speed. A blank one is never stored,
  clearing one removes the key, and a roster without descriptions round-trips unchanged.
- A description over 300 characters or one that is not text is a `400`, and the stored roster
  stays as it was.
- A new video with no voice picked, in a domain with no voice, keeps an empty `voice_id`. A
  `PATCH` with an empty `voice_id` at `TOPIC_PROPOSED` is stored, and so is a person's pick.
- `voice_info.agent_picks` is true for an unscripted video with no voice on a described roster,
  at `TOPIC_PROPOSED` and `TOPIC_APPROVED`. It is false for a video with a voice, on a roster
  nobody described, once a script exists (flat or in segments), and for a rejected, failed or
  archived video.

Trap: the MCP server reads an empty `voice_id` as "nobody chose", which is what lets the agent
pick. A creation path that wrote the install default onto the row would turn the agent's pick off
for every video.

### `test_segment_voices.py`

Covers a voice per segment on the API
([A segment's voice](../05-http-api.md#a-segments-voice)).

- `segment_voices` gives a segment a voice, gives it back with `""` or the video's voice, and keeps
  the spoken words and the beat. A body with other keys, an unknown segment or an unknown voice is
  a `400`. Any status but `SCRIPT_READY` is a `409`.
- A voice that cannot speak the segment's markup is a `409`, an audio tag on a model that reads it
  aloud included, and a script written between the read and the write is not overwritten.
- `segment_voice_conflicts` lists, per segment, the voices that cannot speak it, at `SCRIPT_READY`
  only. A change of the video's voice ignores segments with their own voice.
- Approval to `VOICING` refuses a segment voice whose model was edited or that left the roster, with
  or without a voice in the body. A two-voice script whose markup fits each voice approves, as the
  negative control.

### `test_review_voices.py`

Covers the review prompt's note on a narration in more than one voice
([The prompt's guard clauses](../21-ai-review.md#the-prompts-guard-clauses)).

- One voice adds nothing, so a one-voice prompt is unchanged. Two voices are named and called
  intended.
- `render_results.py::_narration_voices` lists the video's voice, then each other voice its segments
  name, and a voice off the roster by its id.

### `test_mascots_api.py`

Covers the mascot library over HTTP ([Mascots](../05-http-api.md#mascots)), the install and domain
defaults, the seeding of new videos and the per-video pick.

- The library is modelled in version rows: create inserts version 1 and each request for changes
  adds a draft. Approving needs code and all three sheets, and a failed revision leaves the approved
  version in use.
- Approve, request-changes and `record-attempt` each lose to an archive that commits after their
  read. Approve is bound to `IN_REVIEW`, so a request for changes that lands first is not
  overwritten. The sheet route refuses a symlink.
- A default or a pick must be pickable and needs a `working` GPU, checked when it changes. New
  videos are seeded from the domain default, then the install default, and get nothing without a
  working GPU or on a Cartoon 3D video.
- The per-video pick is frozen after `TOPIC_PROPOSED` and judged against the style the video will
  have after the same `PATCH`. A switch to Cartoon 3D or Under the Hood clears the mascot and its
  `mascot_version`. An Under the Hood video is seeded with no mascot, refuses a pick, and cannot be
  approved while it holds one. A Freestyle video that settled on Cartoon 3D is refused with a
  mascot too.

Trap: the approving `PATCH` refuses a mascot archived since it was seeded, and repeats the check in
its `UPDATE`, so an archive or a style write that commits between the check and the write still gets
`409`. No sequence of requests may leave a Cartoon 3D or Under the Hood video holding a mascot,
because [the gateway refuses to hand it out](../11-rendering-and-review.md#refused-before-anything-renders),
which `test_render_gateway.py` checks for both styles.

## Publishing and Auto Pilot

### `test_postforme.py`

Covers `postforme.py`, [the postforme client](../14-publishing.md#the-client), at the wire level
through `httpx.MockTransport`.

- Every response the module returns is scrubbed of OAuth credentials, nested ones and error bodies
  included. The API key travels in a header and is redacted from errors.
- `create_upload_url` and `create_post` accept `201`. `create_post` sends `scheduled_at` only when
  given. An error carries postforme's own message, from a nested or a top-level `message`.
- The upload is streamed with a `Content-Length` and stops at its total time cap as a clean failure.
- Every field the per-platform builder emits is checked against the swagger-derived fixture
  `fixtures/postforme_platform_fields.json`.
- A post is found again by the video id stamped on it as `external_id`. A live post beats a newer
  dead one, and every page is checked before the answer is "none".

Trap: postforme nests the target account in the `create_post` response, with a live access token and
a refresh token that does not expire. Scrubbing happens inside the client because the publish path
stores errors and comments. `delete_post` raises on `200 {success:false}` and keeps the status of a
refusal, which is how the cancel route tells "already going out" (`400`) from "not found" (`404`).

### `test_worker.py`

Covers the worker's [publishing pass](../14-publishing.md#the-worker), its metrics pass and the
weekly price sync in `worker.py`.

- A video stays `PUBLISHING` until every target has reported. All succeeding gives `PUBLISHED`, a
  mix gives [`PARTIALLY_PUBLISHED`](../14-publishing.md#a-partial-publish), and none gives `FAILED`.
  A target that does not report is settled at `_PUBLISH_TIMEOUT_SECS`, measured from the
  publication.
- A publish whose rows have no post id yet is in flight and is left alone. An orphaned post is
  adopted by `external_id`, which restarts the deadline. A dead post under the same id is not
  adopted before the deadline, since it can belong to an earlier attempt. Expiry does not fail a
  video whose post id was filled in at the same moment.
- A `SCHEDULED` video is untouched until it is due, then watched with a fresh deadline.
- The metrics pass and the price sync run once per interval. The price sync is stamped before it
  runs, so a sync that fails does not run again twenty seconds later.
- The worker's loop calls no render step, and its `_setting` and `_truncate_comment` are identical
  to the copies in `render_results.py`.

Trap: Flask writes the publication rows at the claim with an empty post id. A worker pass that reads
"no post at postforme" as a failed publish fails a video that goes live seconds later, so
`test_a_worker_pass_during_the_upload_does_not_fail_the_publish` runs a real worker pass from inside
the upload. `test_a_publish_request_always_finishes_before_the_worker_deadline` keeps the upload cap
plus the per-operation timeouts under `_PUBLISH_TIMEOUT_SECS`, because a `create_post` that lands
after the deadline attaches a live post to the wrong attempt.

### `test_metrics.py`

Covers `metrics.poll`, the [metric snapshot pass](../14-publishing.md#capture).

- The pass costs one feed request per account, however many videos the account has.
- A feed entry is matched to a publication by postforme's post id, with `external_post_id` as a
  fallback. An entry with neither is skipped, and another account holder's post is ignored.
- Pagination follows the cursor and is bounded. One unreachable account does not stop the others.
- Snapshots append, and the whole platform payload is kept.

Trap: postforme's rate limit turns a request per publication into `429` answers that are caught and
skipped. `video_metrics` is a time series, so a skipped reading is lost and not fetched later.

### `test_watch_time.py`

Covers the [watch figures](../14-publishing.md#watch-figures): `postforme.extract_retention` (which
`postforme.py` imports from `tubematic_core/watch.py`), the
publication rows of `GET /analytics` and `GET /videos/<id>/publications`,
`GET /analytics/watch-time`, and the worker storing a published video's length.

- Each platform's keys and units: YouTube's seconds, percentage and engaged views, Instagram's and
  Facebook's milliseconds, Facebook's own video length, and TikTok reporting nothing.
- An absent figure is null and a reported zero count stays zero. Zero views gives no stayed
  figure, a share above 100 is kept, and a value that is not a number, or is too large to divide, is
  not reported.
- An average of 0 seconds with no share, and a 0 share, are not reported, on every platform. An
  average that rounds to 0 follows the same rule whatever the video's length, and YouTube's 0 whole
  seconds beside a real share is kept. A reported share of 0 gets the stored length like an absent
  one.
- A division by a vanishing length or view count gives no figure, so the answer stays valid JSON.
- The routes read the latest snapshot, whatever its age. A payload
  that does not parse reports nothing, and watch figures are added to no total.
- The grouped route answers for one account, the largest when none is named. A group's figure is
  the median, `videos` counts every post and `n` counts the posts that report the measure.
- Script length bands come back shortest first, and markup in a script is not counted as words. A
  stray `<` in the words does not remove the words after it.
- The length is stored for published, unarchived videos with a readable `timeline.json`, and a
  stored length is not overwritten. One unreadable timeline leaves the other videos' lengths stored.
  An infinite length, or one above a day, is not stored. `POST /analytics/refresh` stores lengths too.
- The visual style grouping uses a pack's label. A Freestyle video and a blank style are Freestyle,
  and a Freestyle video with the pick `scenes` is Mixed scenes, a group of its own. A style that is
  not installed shows its id. A Freestyle video whose `resolved_renderer` is `cartoon_3d` is grouped
  as Cartoon 3D, so the tab that compares looks does not mix a 3D video in with the others.
- The `formula` and `hook_type` groupings use the labels of `tubematic_core/formulas.py`. A video
  with neither on record is in a group named "Not recorded", and one with a formula and no hook
  type, or the reverse, is in the named group of the one it has. An id `formulas.py` does not know
  is shown as its own label. Each group's `key` is the stored id. One hook type under two formulas
  is one group.
- A failure while storing lengths leaves the metrics poll running.

Trap: archiving deletes `timeline.json`, the only other record of a video's length, while its
analytics continue. The tests archive a video with no stored length through the retention sweep and
through `DELETE /videos/<id>`, and check that the length is there after the files are gone.

### `test_auto_pilot.py`

Covers [Auto Pilot](../14-publishing.md#auto-pilot): the `/autopilot` routes and the worker's
`_sweep_auto_pilot`. Most tests check what Auto Pilot leaves alone, since it removes every human
checkpoint for the domains it covers.

- The routes: a malformed document writes nothing, and an account outside the Socials allowlist is
  refused. An account already stored for a domain does not block a save after it leaves the
  allowlist, so Auto Pilot can always be switched off.
- A `VIDEO_READY` video whose `judge_verdict` is `handed_over` is not approved and gets one comment saying why, while `passed` and unjudged videos are approved. A handed-over verdict on a script or topic checkpoint does not hold it.
- [Approval](../14-publishing.md#approval): each checkpoint moves on with a comment. An unselected
  domain, a paused pipeline and an archived video are left alone. An approval the dashboard would
  refuse is not made, is commented on once, and is made once the cause is fixed.
- [Posting](../14-publishing.md#posting): one public post to the domain's accounts, with the gap and
  the per-account daily number applied and one video started per pass. A video with nowhere to post
  makes no postforme request. A cancelled schedule sets `auto_pilot_hold`, so the post is not
  scheduled again on the next pass.
- [The in-progress limit](../14-publishing.md#the-in-progress-limit): what `pipeline.in_flight_count`
  includes, case by case. The limit holds back only `SCRIPT_READY → VOICING` and, while full, topic
  approvals. Finished videos are still approved and scheduled at the limit, and both routes refuse a
  value past `MAX_AUTO_PILOT_IN_FLIGHT`.

Trap: the limit must not close for good, and three cases guard that. A voiced revision keeps its
slot and passes the gate at the limit without using room, so a full set of revisions cannot
deadlock. A `VIDEO_APPROVED` video with `auto_pilot_hold` set is not counted, because nothing in
the dashboard clears the hold. A `PARTIALLY_PUBLISHED` video is not counted, because it leaves the
status only when a human marks it published, and a full limit opens when a video reaches that
status.

### `test_autopilot_slot.py`

Covers `autopilot.next_slot`, the pure function that decides when Auto Pilot may post next.

- The gap holds against a post already scheduled ahead as well as one behind.
- A full day rolls to the next local midnight, cut in the host's zone, and stays correct across a
  daylight-saving change.
- A slot that frees one account is checked again against the others, because one post goes to all
  of them.
- When nothing is free inside the horizon, the function gives up and returns.

## The render gateway and the renderer

### `test_render_gateway.py`

Covers `render_gateway.py`, [the only API a renderer calls](../19-render-gateway.md). Most tests use
Flask's test client against a migrated temporary database. The time bounds, the connection cap and
one certificate test serve the app over real TLS on 127.0.0.1 and talk to it over raw sockets.

- Who may call: every route except `/v1/version` and `/v1/enroll` needs a renderer
  [credential](../19-render-gateway.md#credentials). The API's own `api_token` is refused. The
  built-in renderer's token is read from its secret file on each request, and a missing file fails
  closed. A rotated remote credential leaves the old one working until the new one is first used.
  [Enrollment](../19-render-gateway.md#enrollment) is single-use.
- [Claims](../11-rendering-and-review.md#the-claim): a renderer that is disabled, on another
  version, or has not reported a version gets nothing. A GPU-only video is offered only to a
  renderer whose GPU passed its test. A Freestyle video with 3D scenes goes to the GPU renderer as an
  ordinary video, waits for one that is offline, and after the wait is taken by a renderer without a GPU,
  which leaves a comment on the video. A 2D video gets no such comment. The pre-render refusals move the claim on to the next video.
  Every location is derived from the ids, so a tampered row still bundles the video's own files.
- [The lease](../19-render-gateway.md#leases): the bundle, the upload and the result answer `403` to
  anyone but the holder of the claim named in `X-Render-Claim`. A renderer whose claim reply was
  lost gets the same video and claim id again, and two claims racing from one renderer cannot both
  win.
- The bundle is one uncompressed tar streamed in chunks. It holds no symlink, the Cartoon 3D mix
  and the sound-effects mix (`sound/mix.wav`) only when each is not older than the voice, and
  `mascot.js` for a mascot video only. An
  external-style video's bundle holds its `style-source.json` and the one package that record
  names, a record that names no external style makes the bundle unavailable, and a built-in style's
  bundle holds no package.
- The upload streams into a temporary file in the gateway's own directory and is renamed into place.
  The tests cover the size, concurrency and free-space [limits](../19-render-gateway.md#limits), a
  claim lost while its upload streamed, and the sweep of temporary files older than
  `UPLOAD_ORPHAN_SECS`.
- Bounds on every request: the JSON body size, the time bounds (`JSON_BODY_SECS`,
  `REQUEST_HEAD_SECS`, `DRAIN_SECS`, the idle timeout), and the enrollment, per-renderer and
  connection caps. A protected route answers `401` without reading its body, and no route parses
  JSON with `request.get_json()`, which reads a body without a bound.
- Results and heartbeats: a success marks the render uploaded for the worker's review, and each
  failure outcome goes through `render_results.py`. A success also writes the video's
  `last_render_*` record: the renderer's id and its name at that moment, the GPU flag, and the
  seconds (`0` when the timing is unusable). The next success overwrites it, and a failure or a
  result for a lost claim leaves it. A heartbeat stores the GPU test result,
  re-queues what a restarted renderer held, and extends the lease and builds the stop list by claim
  id, so a late heartbeat for an earlier claim cannot touch the claim that replaced it.
- Startup: with a missing or unusable TLS pair, or a port it cannot bind, the API
  [still serves without the gateway](../19-render-gateway.md#when-the-gateway-cannot-start).

Trap: a renderer's request is counted until its response is closed. A streamed bundle or an
undrained body outlives the route function, so releasing the count when the route returns lets one
renderer hold any number of bundles open. werkzeug answers a failed bind with `sys.exit(1)`, so
`make_gateway_server` catches `SystemExit` to keep the API up.

### `test_renderers_api.py`

Covers the dashboard's [renderer routes](../05-http-api.md#renderers) in `pipeline.py`: the list,
enrollment tokens, enable, rename, remove and the per-renderer GPU test.

- An enrollment token is refused with `409 remote_renderers_off` while remote renderers are off,
  because it would name an address nobody can reach. With them on, the token carries the gateway's
  address and certificate pin, and its secret is stored hashed.
- The built-in renderer can be disabled and cannot be removed (`409 builtin`). Removing another
  renderer clears both credential hashes.
- The address row, the host command and the default port are compared with
  `onboard/remote_renderers.py`.

Trap: no credential hash, current or previous, appears in the list or in a `PATCH` reply. The host
command shown with a token does not contain the token, because a command line is visible to every
user of the renderer machine.

### `test_render_agent.py`

Covers `render_agent.py`, [the renderer](../11-rendering-and-review.md#the-renderers-loop). Most
tests drive the real client against the real gateway through `render_client_env.py`, so the claim,
the bundle, the staged render, the upload, the result and the row the gateway leaves behind are one
path. One test runs enrollment and a heartbeat over real TLS.

- Start and heartbeats: nothing is claimed before the first heartbeat, which is the only one that
  says `started`. A heartbeat during a render reports it, which extends its lease. A renderer that
  needs an upgrade or is disabled keeps sending heartbeats and claims nothing.
- The timeouts and the watermark come from the claim and are not read from the agent-written
  `scene-config.json`. Only a mascot video gets its pinned version's code and the `mascotPath` prop.
- A sound-effects mix at least as new as the voice is staged as `soundtrack.wav` and becomes
  `audioPath`. A mix older than the voice (the video was voiced again after its submit) is left out
  and the render plays `audio.mp3`, since its cues belong to the earlier narration.
- Each ending is reported with the text of the video's comment: Remotion's error,
  `Render stalled: no progress for …`, `Render timed out after …s`, or
  `The renderer hit an error: …`. The job directory and the staged public files are removed after
  every ending. A stop from the gateway kills the render and sends no result, and it must name the
  claim the heartbeat reported.
- [Uploads](../11-rendering-and-review.md#where-the-output-goes): `claim_lost` discards the render,
  a `413` or a `507` is reported as the render's error, and a busy gateway is tried again after
  `Retry-After` without using one of the `UPLOAD_ATTEMPTS`.
- The bundle: only the member names the gateway sends are unpacked. A member that could land outside
  the job directory, or a symlink, is refused before anything is written.
- A network error does not end the process. A failed heartbeat keeps `started` for the next one, and
  a lost lease discards the render.
- The GPU: a failed GPU render re-tests the GPU and sends the answer. A GPU-only video on a renderer
  whose GPU fails its test goes back to the queue.
- A remote renderer: enrollment checks the certificate pin before it sends anything and writes a
  state file only its owner can read. The log redacts the credential and carries the lines the host
  script watches for (`enrolled`, `first heartbeat`, `enrollment_invalid`). The built-in renderer
  compiles the shared scene tree the agent writes, so only a remote renderer stages and clears
  scenes.
- An external style: a remote renderer stages the video's one package and clears it, and the built-in
  renderer compiles the mounted package. The render's environment names the style, and a built-in
  style's render names none, and every render names its video. A package changed after queueing,
  changed while the video rendered, or an external scene with no record, is not uploaded and the
  agent is told why.

Trap: after a hung render is killed, the reaper drains orphans without blocking and stops when the
stills server is the only child left. A blocking wait sits on that long-lived child and the render
is not reported. A rotated credential is saved before it is used, and a second heartbeat waits for
the save: the gateway would issue it another replacement, and the save that lands last could be one
the gateway refuses.

### `test_render_progress.py`

Covers `render_agent.py::_wait_for_render`, the watcher behind
[the two timeouts](../11-rendering-and-review.md#progress-and-the-two-timeouts), against real child
processes.

- A render that advances is left alone. One whose counter stops is a stall, including when it keeps
  printing the same line. One that crawls still hits the ceiling.
- A child that floods stderr cannot deadlock the watcher, because both pipes are drained on threads.
- One test checks that the AI review prompt describes the Cartoon 3D look.

Trap: Remotion's logs repeat lines such as `Rendered 8/60`, so the arrival of a line is no proof of
progress. The phase and the count must increase.

### `test_cartoon_render.py`

Covers `render_agent.py::_render_cartoon`, the
[segmented Cartoon 3D render](../11-rendering-and-review.md#segmented-cartoon-3d-renders), over a
fake Remotion and a fake ffmpeg.

- The segment plan tiles the video in `CARTOON_CHUNK_FRAMES` segments and folds a short tail into
  the segment before it.
- The synthesised mix is muxed only when it is at least as new as the voice. Otherwise the voice is.
- A failed segment is tried once more and then reported with Remotion's text. A stalled segment is
  killed, tried again and reported as `hung`. One ceiling covers the whole render, ffmpeg included.
- The generated source Remotion compiles must be the one `submit_render` froze. It is checked before
  every segment and before the mux.

Trap: both ffmpeg steps run as the job's own processes in a process group of their own. An ffmpeg
run started outside the job-aware spawn is not killed by a stop from the gateway or by the timeout.

### `test_stills_server.py`

Covers the renderer's [stills server](../11-rendering-and-review.md#the-stills-server)
(`_ensure_stills_server`).

- The CPU command is the CPU render options over the jobs volume. The GPU command is every GPU
  render option plus the EGL vendor variable.
- The server starts once on the current GL path, and a passing GPU test starts it again on the GPU.
- A dead server is started again only after `STILLS_SERVER_RETRY_SECS`, and a server that cannot
  start does not raise.
- Only the built-in renderer runs one, because it serves the shared jobs volume and a remote
  renderer has none.

### `test_gpu_rendering.py`

Covers GPU rendering in the renderer (`_gl_options`, `_judge_probe`, `_run_gpu_probe`) and the two
dashboard routes under [GPU rendering](../05-http-api.md#gpu-rendering).
[The GPU test](../20-gpu-and-remote-renderers.md#the-gpu-test) owns the mechanism.

- Flags: the CPU path adds nothing to a render, so `remotion.config.ts` applies. The GPU path is
  every GPU setting, with `--browser-executable` as the browser flag. The CPU options the test uses
  are compared with `remotion.config.ts`, because the Node driver does not read that file.
- A CPU render's command carries `--timeout` with a frame limit above Remotion's 30 seconds and
  below the default stall limit. A GPU render's command carries none.
- An unconfigured, untested or failed GPU renders on the CPU. Only the configured NVIDIA GPU passes.
  SwiftShader, llvmpipe, an Intel GPU and another NVIDIA GPU all fail.
- The GPU test runs with the options and environment a render gets, through a driver with its own
  entry point, so a broken agent-written scene cannot read as a broken GPU. A failed test withdraws
  an earlier verification, a hung one has its process group killed, and none raises.
- Routes: `GET /render/gpu` is `unknown` before any test result and then follows the `renderers`
  table. A result left in a `gpu_probe_result` settings row is ignored. A Test request stamps the
  built-in renderer's row and is `pending` until a newer result. The two stamps are compared as
  strings, so both keep the microsecond format.
- The API and `onboard/gpu.py` agree on the `render_claim_hold_until` row and on where the built-in
  renderer's result is read.

Trap: Remotion fails a render when one frame waits 30 seconds. A Freestyle 3D video rendered in
software passed that limit on scenes that were fine, at a scene's first frame on a busy machine, and
went back to its agent after the second time.

Trap: a finished render is no evidence that the GPU was used, because a render on the wrong GL
device finishes too, more slowly. The test must read the WebGL renderer string. `status` on
`GET /render/gpu` is the install-wide answer every GPU gate reads: a status taken from the built-in
renderer alone would refuse a style another renderer can render.

## Render results and AI review

### `test_render_results.py`

Covers `render_results.py`. The render gateway calls its failure rules when a result arrives and
its re-queue when a restarted renderer sends its first heartbeat. The worker calls the review step
(`finish_render`) on its review thread and the re-queue from its lease sweep.

- The review step passes a style pack's review text (Bean Explainer's) as `style_block`, and `""` for a
  style without one. A Freestyle video is given Freestyle's review text, and a mixed-scenes video the
  scene system's own.
- The review step: the [routing](../21-ai-review.md#routing) of each outcome and the
  [fail-open](../21-ai-review.md#fail-open) path. Every outcome writes `videos.gemini_feedback`
  whole and a comment cut with a note, which is what makes a failing reviewer visible. Each review's
  usage is recorded against the video.
- The failure step counts a retry and fails the video past `max_render_retries`, which stays
  independent of `ai_review_max_loops`.
- A GPU-only video goes straight to `FAILED`, with no retry counted, only when the render ran on
  the GPU and the renderer's own re-test answered that
  [the GPU is gone](../20-gpu-and-remote-renderers.md#a-gpu-that-stops-working). The comment names
  every renderer and its GPU state.
- A failure routed with the gateway's renderer and claim id moves the video, counts the retry,
  comments and releases the claim in one transaction. A failure from another renderer, or from an
  earlier claim, changes nothing.
- A failed render's [page timeout](../11-rendering-and-review.md#status-transitions) is recognised
  from Remotion's real messages. The first one re-queues the video with no retry counted and a
  marking comment, and the second goes to `REVISION_REQUESTED` and counts, or to `FAILED` when an
  earlier failure already used the cap. Other failures, a stall or timeout outcome, a stale claim
  and a GPU that failed its re-test keep their own routes.
- `requeue_interrupted` re-queues with a retry counted and fails past the cap. It does not touch an
  uploaded render, and its `UPDATE` is guarded on the holder and on the lease.
- A blank settings row falls through to the environment, as it does in `pipeline.py`.
  `scene_config_is_cartoon3d` recognises a generated scene whose props carry a `cartoon3d` object.

Trap: the page-timeout retry must not count against `max_render_retries`. With the default cap of
1, a counted retry would send the second failure to `FAILED`, and a scene that hangs would never
reach the agent.

Trap: the review cap compares with `>`. With `>=`, a cap of 1 accepts the first review and allows no
revision round. The review past the cap still runs, so the stored feedback belongs to the render
that ships.

### `test_worker_render.py`

Covers the worker's render backstops and its review thread: `_sweep_render_leases`,
`_sweep_gpu_waits` and `_review_once`.

- An expired lease is re-queued with the renderer's name, and so is a render with no renderer that
  was in flight across an upgrade. A lease still held, an uploaded render and a video that left
  `RENDERING` are left alone.
- [Waiting for a GPU renderer](../20-gpu-and-remote-renderers.md#waiting-for-a-gpu-renderer): a
  GPU-only video fails at once when no renderer has a GPU, waits while a renderer has not run its
  GPU test, and waits `GPU_WAIT_SECS` for a GPU renderer that is offline, disabled or on another
  version before it fails with that renderer named.
- The review pass takes the oldest uploaded render through `finish_render`, one at a time. `main`
  starts the thread before its loop, and the thread survives a failing pass.

Trap: the lease sweep selects expired leases, and `requeue_interrupted` checks the holder and the
lease again in its `UPDATE`. A heartbeat that extends the lease between the two wins. Keep both
checks.

### `test_ai_review.py`

Covers `ai_review.py` at the wire level. `httpx.MockTransport` lets real `httpx.Request` objects
reach the assertions, so the method, path, headers and query string are checked.

- [The call](../21-ai-review.md#the-call): the resumable upload, the poll until `ACTIVE`, then
  `generateContent`. No request carries the key in its query string, and errors are redacted.
- The sampling rate travels as `video_metadata`, a sibling of `file_data`. It is capped, and it is
  lowered for a long video so the request fits the model's window.
- Every error path returns the fail-open shape and does not raise: a file that fails processing, a
  poll timeout, malformed findings, and a reply that parses to a JSON array.
- The prompt's [guard clauses](../21-ai-review.md#the-prompts-guard-clauses): captions, the
  watermark, the mascot, the figure clauses per style, redundant scene text as a suggestion, and the
  two script forms with the IPA sentence. The [mispronunciation bar](../21-ai-review.md#the-mispronunciation-bar)
  is checked by its wording.
- `usage` is returned on every path where Gemini answered `200`, including a reply that failed to
  parse, and on no path where it did not.
- A style pack's own review text replaces the canvas and figure blocks, and with no style text the
  contract is the same as before for every combination. Bean Explainer's text tells the reviewer that
  held poses and the absence of photographs are intended.

Trap: any finding sends the video back for a revision, so a clause removed from the prompt produces
a finding on every video it covered, and a round can cost a paid re-voice. An illustrated video gets
the discrete-motion clause without the line-art clause. `ai_review.py` does not read the database,
so it returns `usage` and `render_results.py::finish_render` records it, in the worker.

## The worker's other passes

### `test_notifications.py`

Covers the worker's [notification sweep](../12-the-worker.md#notifications),
`worker.py::_sweep_notifications`: which videos are announced, and when.

- Every trigger defaults to off, and each gates its own event. A video at a checkpoint is announced
  once. Topics are bundled into one message after `TOPIC_SETTLE_SECS`, and the settle window does
  not delay the other events.
- A video that returns to a checkpoint after a revision round is announced again.
  [What counts as announced](../12-the-worker.md#what-counts-as-announced) explains the marker.
- Videos parked while a trigger was off are not announced when it is switched on, and the migration
  backfill marks existing rows. A failed send leaves the marker, so the next tick retries.
- [Auto Pilot](../12-the-worker.md#auto-pilot-and-failed): a `VIDEO_READY` video that Auto Pilot
  will approve is not announced and its marker is left alone, so switching Auto Pilot off announces
  it. Auto Pilot does not hide a `FAILED` video, and the alert carries the agent comment written
  with that arrival or up to `FAILURE_REASON_WINDOW_SECS` before it.

Trap: keep `test_a_revision_round_notifies_again_with_no_sweep_in_between`. A marker keyed on the
status name alone passes a test that sweeps at each step and drops the second announcement when the
whole round happens between two sweeps. The sweep must not write `updated_at`, which orders the
render queue.

### `test_discord_notify.py`

Covers `discord_notify.py` at the wire level: URL validation, the probe run when the URL is saved,
sending, and the message builders. [Notifications](../04-settings.md#notifications) lists the
settings.

- Every URL form Discord hands out is accepted, and anything else is refused with a message that
  says where to find the URL.
- No error text carries the webhook token: a transport failure, an HTTP error and httpx's own
  request log line are each checked. The log filter leaves other httpx lines alone.
- The probe has three answers. A `401` or `404` is invalid, and a timeout or `5xx` is unknown. Only
  a positive rejection may refuse a settings save, or Settings cannot be saved while Discord is
  unreachable.
- A rate limit is retried once, and an absurd `Retry-After` is clamped.
- Every builder stays inside Discord's size limits with absurd input, because Discord answers `400`
  to an oversized embed and nothing reports the lost message. A topic with score 0 reads "unscored".
- A topic's angle leads its field and its score sits beside the topic's. An unscored angle shows
  its sentence and no score, and a 300-character angle leaves the field inside its budget.

Trap: the webhook URL is a credential, and it sits in the request path. httpx puts the URL in its
log line and its exception text, and the worker stores exception text in comments.

### `test_voicing_stall.py`

Covers [the stalled-voicing check](../12-the-worker.md#the-stalled-voicing-check),
`worker.py::_sweep_stalled_voicing`.

- A video in `VOICING` for `VOICING_STALL_TICKS` poll intervals, read from `poll_interval_mins`,
  gets one comment, an `ERROR` log line and, with a webhook set, a Discord alert whatever the
  per-event toggles say.
- The check fires once per arrival, and again after a fresh arrival such as a re-voice.
- No other status and no archived video is flagged, and a video that moves between the select and
  the flag is not.
- Nothing fires while the pipeline is paused, or for three intervals after it resumes.
- A failed Discord send keeps the comment and is not retried. The sweep does not write `updated_at`.

Trap: a flag raised during a pause is a false alarm that uses up the arrival's one alert, so a real
stall later stays quiet. The check shares `notified_status` with the notification sweep, and a test
confirms that sweep announces nothing for a flagged video.

### `test_retention.py`

Covers `pipeline.archive_video` through its two callers, `DELETE /videos/<id>` and the worker's
[retention sweep](../12-the-worker.md#retention), and every query that leaves archived rows out.

- Delete: `DELETABLE_STATUSES` is compared with the dashboard's copy in
  `dashboard/lib/videoStatus.ts`. Statuses mid-process or under a claim are refused, and so is
  `SCHEDULED`, because postforme holds a post that will go out.
- Archived rows stay out of the list, workable and actionable routes, `/stats` and
  `/pipeline/status`. They are still served by id, cannot be patched or published, and keep their
  metrics.
- `retention_days` sweeps `PUBLISHED` videos only, timed from the latest successful publication. The
  pass is rate-limited by the `last_retention_sweep_at` row, and one failing video does not stop it.
- `unpublished_retention_days` archives old `FAILED` and `TOPIC_REJECTED` videos with their status
  kept, and reaches no other status. The two keys' passes are independent, and
  `test_a_video_that_is_not_published_is_never_swept` shows that the default of 0 changes nothing.
- [`GET /retention/backlog`](../05-http-api.md#get-retentionbacklog) reports counts and sizes per
  status, ignores the key and deletes nothing. It sizes only a direct child of the jobs directory.

Trap: an unpublished mp4 cost ElevenLabs credits and render time, and a sweep that takes it cannot
be undone. A `PARTIALLY_PUBLISHED` video keeps its file for the manual upload until someone marks it
published. The status and the age are checked again inside `archive_video`'s `UPDATE`, so a retry or
an edit that lands after the sweep's select keeps the video.

## Mascot source checks

Both files read source under `renderer/remotion/` as text, because that project's test runner has
no browser to run the mascot code in.

### `test_mascot_engine.py`

Covers the mascot engine under `renderer/remotion/public/mascot/`.

- The engine files exist, and the driver draws through the mascot's registered `window.MASCOT`.
- No engine file contains the name of Anthropic's mascot, Clawd, which Tubematic may not ship. The
  engine loads no web font, and `frame.html` holds no remote URL.
- The driver has no `talk` cue and no word-timed mouth, and the model sheets have no talking mouth.
- The licence files of p5.js, p5.brush and ClaudeAnimationBase are shipped and non-empty. The p5.js
  and p5.brush files name their upstream and copyright holder.

Trap: a render may have no network access, so a web font or a remote URL stalls it. The mascot
reacts to the narration and is not presented as its speaker, so nothing may animate speech.

### `test_mascot_layer.py`

Covers where [the mascot layer](../09-remotion-project.md#the-mascot-layer) enters a render, and the
argument checks of `mascot-tools/render-sheet.mjs`.

- `MascotLayer` sits over the scenes and under the captions in `CompositionBuilder`.
- The layer is drawn only when the `mascotPath` render prop and a non-empty `mascot` cue list are
  both present, it reads no word timings, and it is wrapped so it is hidden during insert scenes.
- The `MascotSheet` sizes match what `sheet.js` draws. The sheet renderer uses its own entry point
  and software GL, and its in-page timeout stays below the limit `mcp/mascot_sheets.py` gives the
  whole command.
- `render-sheet.mjs` refuses a bad call with exit code 2 before it loads Remotion, and writes no
  PNG.

Trap: `mascotPath` comes from the renderer and is not read from `scene-config.json`, which the agent
writes. The text-audit composition names its props one by one: a spread would forward `mascotPath`
and start p5 inside a text measurement.

Needs: `node` on the `PATH` for the argument checks, which are skipped without it.
