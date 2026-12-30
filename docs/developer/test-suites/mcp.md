# `mcp/tests`

Covers `mcp/server.py`, the MCP server the agent calls, and the modules beside it:
`mcp/text_audit.py`, `mcp/cartoon.py` and `mcp/mascot_sheets.py`. The suite needs `fastmcp`,
`httpx` and `pillow` from `mcp/requirements.txt`, and a missing package fails at collection. Run it
in its own `pytest` invocation
([Run each Python suite on its own](README.md#run-each-python-suite-on-its-own)).

```bash
python -m pytest mcp/tests
```

`sample_angle.py` holds an angle a research proposal can be filed with, and `mined()`, one mining
candidate as Gemini returns it. A test that files a `curriculum`, `trending` or `mining` topic for
another reason passes it, because `create_video` refuses such a topic with no angle.

`conftest.py` provides `through_mcp`, which calls a tool over a real in-memory FastMCP client. Use
it when a test is about what the middleware sees or logs, because only that path wraps the return
value as production does. Its autouse `no_sound_mix` fixture stands in for `submit_render`'s sound
step, so other files' submits run no ffmpeg or engine; `test_sound.py` restores the real one. [The MCP Server](../06-mcp-server.md) describes each tool.

## Videos and pipeline state

### `test_pipeline_status.py`

Covers `set_video_status`, `create_video`, `get_pipeline_status` and the research settings tools.

- The agent cannot set `TOPIC_REJECTED` or `SCHEDULED`, and the status lists of this server, the
  Flask API and the dashboard's `VideoStatus` agree, read as source text.
- `create_video` refuses an unknown domain or `strategy`, a score under the threshold and a voice
  that is not on the roster.
- `get_pipeline_status` returns `user_preferences` verbatim, and `illustrated_available` as a
  boolean that does not carry the key. `get_video` reports the flag too, and a test checks that
  the scene-config skill reads it there, where a scheduled session may look.
- Mining is left out of `active_strategies` while no Gemini key is stored. Each Gemini call is
  recorded in the usage ledger before its reply is parsed, and a run files at most its cap.

Trap: a save of the research modes made with no Gemini key keeps a stored `mining`. The agent sees
only the filtered list, so storing what it sends back would remove mining for good.

### `test_archived_videos.py`

Covers how the tools treat an archived video ([Archived videos](../03-database.md#archived-videos)).

- `list_videos` and the counts in `get_pipeline_status` leave archived videos out. One is still
  readable by id.
- `set_video_status` and `update_video` refuse one with `video_archived`. A live video stays
  writable, as the negative control.

Trap: a listing filter cannot cover a video that a person deletes after the poller handed its id
to the agent. Without the write refusal, a move to `VOICING` or `RENDER_QUEUED` would spend on
files that are gone.

### `test_video_title.py`

Covers `videos.title` and its length cap ([Video titles](../06-mcp-server.md#video-titles)).

- `create_video` clips a long title at a word boundary, returns a warning and leaves `topic` whole.
- `update_video` refuses a long title and writes nothing.
- The title stays writable after the topic checkpoint, and the cap equals the Flask API's copy.

### `test_publish_metadata.py`

Covers the publish title and description that `update_video` requires with every script write
([`update_video`](../06-mcp-server.md#update_video)).

- A script without both values is refused and nothing is written, for `script_segments` and for the
  flat `script=` form.
- The caps hold and equal the Flask API's copies. The pair alone can be rewritten with no script.

Trap: the pair is required because the Publish dialog only reads it. The refusal tells the agent
to resend the stored pair on a pronunciation fix, and to write one when the stored pair is blank.
A video scripted before the pair existed would otherwise resend blanks and be refused each time.

### `test_agents.py`

Covers installed agents as the MCP server sees them: the agent a new video is dealt, and
`update_video`'s `agent_id`, `agent_model` and `agent_effort`
([The agent group](../02-pipeline.md#the-agent-group)).

- A model must be on the list of the video's own agent. Changing the agent clears the model
  unless one is sent with it.
- The three fields are frozen between human checkpoints. The freeze is checked before membership,
  so a late edit is reported as frozen.
- `agent_effort` needs no installed agent, because the levels are the same for every agent.
- A write is refused when the video's status or agent changes between the check and the `UPDATE`.

Trap: `test_the_tool_count_matches_the_docs` counts `@mcp.tool` in the source and compares it with
the heading `## The N tools` in [The MCP Server](../06-mcp-server.md). Adding a tool fails the
suite until that heading is updated, and rewording the heading fails it too.

## Domains

### `test_project_pause.py`

Covers the domain pause in `create_video`, `upsert_project`, `set_project_status` and
`mine_youtube_topics` ([Domain pause](../02-pipeline.md#domain-pause)).

- `create_video` refuses a paused domain for every research mode except `manual`. The refusal
  tells the agent to skip the candidate and logs as a `warning`.
- Only a curriculum seed can be paused, and clearing the seed flag on a paused domain reactivates
  it.
- A pause that commits between the early check and the `INSERT` still refuses, because the
  `INSERT` repeats the check. Mining refuses a paused domain before any Gemini call.

Trap: the refusal does not mention that `manual` is exempt. The agent supplies `strategy`, so a
message naming the exemption would teach it to relabel a candidate past the pause.

### `test_topic_cap.py`

Covers `list_project_topics` and the topic cap ([Topic cap](../02-pipeline.md#topic-cap)).

- `list_project_topics` includes archived and rejected topics, for the named domain only.
- A domain at its cap refuses every research mode except `manual`, with the same wording rule as
  the pause. Raising the cap re-opens it.
- A topic committed between the early count and the `INSERT` is still refused, because the
  `INSERT` counts again.
- Mining asks Gemini only for the room left under the cap and ends the run at the first refusal.

Trap: research must deduplicate against `list_project_topics`. `list_videos` hides archived
videos, so a deleted topic would be proposed again and Auto Pilot would pay for it.

### `test_project_description.py`

Covers a domain's description through `upsert_project`
([`upsert_project`](../06-mcp-server.md#upsert_project)).

- A multi-line description is stored verbatim, and the limit counts code points.
- An over-limit description is refused on a new domain and as a change, with nothing stored.

Trap: the limit is checked only when the description changes. Re-sending a stored over-limit
description is accepted, so an old value cannot block an unrelated edit.

### `test_default_script_profile.py`

Covers a domain's default script profile in `upsert_project` and `create_video`.

- `create_video` puts the default on curriculum videos only, and on none when the profile is
  deleted or not `READY`, because the approving `PATCH` would refuse it.
- `upsert_project` keeps an omitted default, clears on `""`, and refuses a change to an unusable
  profile. Re-sending a stored default that was deleted since is accepted.

### `test_domain_agent.py`

Covers a domain's agent, model and effort in `upsert_project`, `create_video` and
`mine_youtube_topics` ([Assignment](../07-agent-layer.md#assignment)).

- `create_video` copies the three values onto a video of every `strategy`, and its result carries
  what was stored. A mined topic gets them too.
- A domain with no agent is dealt one. A domain agent uninstalled since falls back to the deal
  without its model, and a model the agent dropped seeds `""`.
- `upsert_project` keeps an omitted field and clears on `""`. It refuses an agent that is not
  live, a model outside the agent's list, a model with no agent and an unknown effort, and writes
  nothing when it refuses.
- A stored agent and model that became invalid do not block another edit of the domain, and the
  model can be cleared while its agent is uninstalled.

Trap: changing the agent without naming a model clears the stored model. Keeping it would refuse
the call, because the stored model belongs to the previous agent's list.

## Research

### `test_mining_urls.py`

Covers what `mine_youtube_topics` may hand Gemini, and `set_mining_sources`
([`mine_youtube_topics`](../06-mcp-server.md#mine_youtube_topics)).

- One URL that is not a YouTube video refuses the whole run with no Gemini call. Two spellings
  of one video are asked once.
- A run makes at most as many calls as the topics it may file, including when every call fails.
- The domain's description is in the prompt, fenced, and an empty one adds no domain block. Mining
  files Gemini's answer with no agent reading it, so this is the only place the description acts.
- A second run while one is in flight is refused, and the lock is released after a run that was
  refused or raised.
- `set_mining_sources` stores the canonical, deduplicated list and refuses a list with a bad
  entry, leaving the stored list as it was.

Trap: a mining URL becomes the `file_uri` of a paid Gemini call. The URL check, the call bound
and the lock each stand between a bad setting and repeated spend, so the fake client counts the
calls.

### `test_topic_angle.py`

Covers the [topic's angle](../02-pipeline.md#topic-angle) in `create_video`, `get_video`,
`update_video` and `mine_youtube_topics`.

- `create_video` stores a research proposal's angle, refuses one with no angle or with an angle
  scoring under 5, and files nothing in either case. A left-out score is refused with a request for
  it. A `manual` topic is accepted with no angle, however the agent says none (nulls through the
  real MCP client, empty strings, `none` spelled out, or a score for an angle it did not find).
  `none` spelled out on a research topic is still refused, and its message does not suggest leaving
  the angle out. A real sentence with `none` as its kind is refused for the kind, not dropped. A `manual` topic keeps an angle of
  any score. A malformed angle is refused on every strategy, and a kind is matched whatever its
  spelling.
- `get_video` returns the angle and `angle_formula`, the formula the kind points to. A video with
  no angle reads as empty, and a topic filed before angles existed still approves.
- `update_video` writes the angle at `TOPIC_PROPOSED` and `REVISION_REQUESTED`, and at
  `TOPIC_APPROVED` only while the video has none. It refuses the write at every later status. A
  rewrite sent with no score stores 0. A call with the score alone, or with one of the sentence and
  the kind, is refused and leaves the angle as it was. The approved angle sent again with other
  fields is not a write and does not stop them. An angle written with a profile, a style and an
  effort in one call stores all four.
- A mined candidate with no angle, an unknown kind or an angle scoring under 5 comes back in
  `not_filed` with the reason. The prompt carries the kinds and the score from
  `tubematic_core.angles`. The cap goes to the candidates with the highest two scores together. A
  kind written as its label, or with a hyphen, files under its id. A fractional or quoted score is
  brought to a whole number, and a `NaN`, `Infinity` or huge integer score costs that candidate only.

Trap: the write at `TOPIC_APPROVED` fills a missing angle when the agent picks a video up. Without
`angle = ''` in the `UPDATE`'s `WHERE`, it could replace an angle a person read and approved. A test
commits a change between the read and the `UPDATE` for that clause and for the status clause, and
each was confirmed to fail with its clause removed.

## Script and voice

### `test_script_segments.py`

Covers `videos.script_segments` in `update_video` and `get_video`, and the markup `update_video`
refuses when a script is written ([Script segments](../08-scripting-and-voice.md#script-segments)).

- The flat `script` is derived from the segments with every tag removed. It keeps the authored
  word of a `<respell>` or `<ipa>` tag, so no markup reaches the captions.
- Each segment needs a non-empty `voice`, a unique id, a `visual` key and one spoken word.
- A `<respell>` or `<ipa>` tag must be closed and wrap one word. Pause markup and `<ipa>` must
  suit the voice's model, and a stage direction in brackets is refused.
- Every [audio tag](../08-scripting-and-voice.md#audio-tags-eleven_v3-eleven_v4) is accepted on
  `eleven_v3` and `eleven_v4` and kept out of the flat `script`. It is refused on a model that
  reads it aloud. A segment holding only a tag is refused.
- An `eleven_v4` script with fewer than three audio tags is stored with the `few_voice_tags`
  warning, and other models get none. A write that changes only the tags returns no warnings and
  counts that one warning again, leaving the others stored for the words.

Trap: ElevenLabs takes any bracketed text as a tag, so the refusal of a stage direction must
outlive the audio tags. The cases cover a stage direction beside an accepted tag, a tag outside the
list, a listed tag in another spelling (a capital, padding, two tags in one bracket), a bracket
with no partner, and a tag inside a pronunciation tag, as its spoken form or as the word it wraps.

Trap: two values are refused that ElevenLabs accepts and gets wrong: a `<phoneme>` alphabet other
than `cmu-arpabet` or `ipa` (the word is dropped from the audio) and a `<break>` time outside 0 to
3 seconds. The attribute must be the real one, once: a prefixed name, a repeat, or the text inside
another attribute's value does not count.

### `test_script_record.py`

Covers what `update_video` records with a script: `formula_id`, `hooks` and the returned `warnings`
([What a script records](../08-scripting-and-voice.md#what-a-script-records)).

- A script is stored with its formula, the kept opening's type and the three openings, which are
  saved as spoken text. `get_video` returns the openings and the warnings as lists.
- A malformed record is refused and nothing is written: one argument without the other, an unknown
  formula, a hook type the formula does not offer, not three openings, two of one type, none or two
  marked `kept`, a record with no `script_segments`.
- A flagged script is still written, and the stored warnings equal the returned ones. A script with
  no record is accepted and gets `no_formula`.
- A pronunciation fix that resends the script with no record keeps it, checks nothing and returns
  no warnings, on a script with a record, on one without, and on a stored flat script that holds
  markup and line breaks. A rewrite that sends none clears it.
  A rewrite with a new record replaces it.
- A fault inside the checks does not stop the write.
- The closing sentence is compared with the 30 newest other scripts of the same domain, and with
  none when the video has no domain. The opening is compared with the same scripts, and the kept
  opening's type with the domain's previous two videos.
- On a video with a `formula_pick`, a script recorded under another formula is refused and nothing
  is written. With no pick a person's choice binds the same way, and a choice of a formula this
  version lacks does not. With neither, any formula id is taken. New words with no record are
  refused beside a pick or a choice and accepted with neither, and a pronunciation fix is not
  checked against the pick.
- A `beat` label on a segment must be a short non-empty string.

Trap: a warning must never refuse a write, and a script with no record must be accepted. An agent
on an older skill sends no record during an upgrade.

Trap: a pronunciation fix goes straight to a paid re-voice with no approval in between. A warning
returned there would invite the agent to change words a person approved.

### `test_generate_voice.py`

Covers `generate_voice`: the text it sends, the alignment it turns into `timeline.json`, and what
it records ([Voicing](../08-scripting-and-voice.md#voicing)).

- The spoken text applies the lexicon and `<respell>` tags, while captions and `timeline.words`
  keep the authored spelling. The text sent is stored as `videos.tts_text`.
- Markup is checked against the model of the video's voice before any request, on the segment
  path and the legacy flat-script path. A tag the model cannot speak is refused and is not
  stripped, because a stripped tag voices the word as spelled on a paid request.
- One call runs at a time per video, only while `VOICING`. A symlinked job file is refused
  before any request, and a reply whose alignment does not match the segments leaves no file and
  logs as a provider failure, since the `200` was billed.
- `enable_ssml_parsing` is set, and the normalised alignment read, only for a script with
  `<phoneme>` tags, because that alignment expands numbers and would break the word count.
- An audio tag is sent verbatim on `eleven_v3` and `eleven_v4` and adds no word to the timeline,
  including a tag that opens a segment and one that closes the script, where a wrong skip would
  move a segment's first word. On another model it is refused before any request. A lexicon term
  that is also a tag's word changes the spoken word and leaves the tag as written.
- The model sets hold: `<phoneme>` tags go to `eleven_flash_v2` and `eleven_turbo_v2` alone
  ([Phoneme mode](../08-scripting-and-voice.md#phoneme-mode)), and `eleven_english_v1`, which
  ElevenLabs answers `model_not_found` for, stays out of the catalog.

Trap: spend is recorded as the plan credits in ElevenLabs' `character-cost` header, for every
`200` and before the body is used. A local character count misses markup ElevenLabs bills and the
half rate of some models, so it is only the fallback, marked estimated, for a reply with no
header.

### `test_voice_models.py`

Covers per-voice models at the MCP server
([The model follows the voice](../08-scripting-and-voice.md#the-model-follows-the-voice)).

- `get_video` reports the video's voice, its model and `pronunciation_mode`.
  `get_pipeline_status` carries no install-wide model.
- `update_video` checks a script against the video's own voice and writes the resolved voice onto
  a video that has none.
- A voice change that the stored script cannot be spoken by is refused. Setting the video's own
  voice again passes, as the negative control.
- A voice on another model is accepted only with the rewritten script in the same call. At
  `TOPIC_PROPOSED` an old script blocks no voice, and that write is bound to the status.
- `generate_voice` refuses before spend when the voice's model changed under the script.

Trap: an explicit `voice_id=""` beside a script means the install default, and the resolved voice
is still written on the video. Otherwise a later change of the default would swap the model under
a written script.

### `test_speech_server_voice.py`

Covers `generate_voice` for a voice on the install's own speech server
([A speech server of your own](../08-scripting-and-voice.md#a-speech-server-of-your-own)). The
server, `ffmpeg` and the recogniser are replaced.

- A server voice is voiced one sentence per request, with the roster entry's voice and model, and
  the timeline has the script's words in order and the segment spans built from them.
- It needs no ElevenLabs key. The server's key is sent only when one is stored.
- A `<break>` is never sent and adds its length in frames. A respelling and a lexicon term reach
  the server, and the captions keep the written word.
- `[pause]`, an ElevenLabs audio tag, `<ipa>` and `<phoneme>` are refused before any request, and
  `update_video` refuses them when the script is written.
- A speed-only re-voice reuses the kept recording of the same server and asks again after the
  address changed.
- No address, a refusal by the server, or no `ffmpeg` leaves the video at `VOICING` with nothing
  written. A refusal records no usage.
- A finished run is one `speech_server` usage event at $0, and the model the video was voiced with
  is read back from it.
- A speed is a stretch of the recording. With a recogniser, heard times land on the right frames,
  and the segments still start at frame 0 and end at the timeline's last frame.
- Both providers in one video: each run goes to the provider of its voice, only ElevenLabs
  charges, and the segments stay in order.

Trap: the ElevenLabs key check moved behind the plan of the runs. It still refuses before any
request, and only for a video that uses an ElevenLabs voice. A video on ElevenLabs voices alone
must not ask for a speech server.

### `test_voice_speed.py`

Covers a video's [speed](../08-scripting-and-voice.md#speed) in `generate_voice`, `update_video`
and `get_video`.

- A video with no speed voices as before: no speed sent, no stretch.
- On `eleven_v4` the speed is never sent and the recording is stretched. On a v2 voice it is sent
  up to 1.2 and the rest stretched. A video's speed replaces the roster's. In a two-voice script
  each run is stretched before the join.
- The timeline follows the stretched audio, so the last word ends where the stretched audio ends.
- A re-voice with the same words at another speed makes no ElevenLabs call and returns `credits: 0`
  and `reused_recording: true`, also for a v2 recording made at a native speed and back to the
  recorded speed after a re-stretch. The same words at the same speed, other words or another voice
  are voiced again and paid.
- No `ffmpeg` for a stretch, or a stored speed out of range, refuses before spend. A stretch that
  fails after the paid call keeps the recording, and the retry reuses it for nothing.
- A planted link in place of the temporary manifest is removed, never written through, and the
  recording is kept. A recording whose words do not fit the segments is dropped, so the retry asks
  for a new take, and so is a reused recording that fails the stretch again. The speed the audio
  was made at is recorded on the video and returned by `get_video`.
- The agent writes `voice_speed` at `TOPIC_APPROVED` and `REVISION_REQUESTED` only, in range and on
  the step, and 0 clears it. `get_video` reports the stored speed, the speed the voicing will use and where it comes
  from.

Trap: a re-voice with nothing changed is how a person asks for a new take of a bad recording, so
the kept recording is used only when a speed changed. Reusing it there would hand back the same
audio.

### `test_voice_descriptions.py`

Covers a voice's description, the agent's pick of a video's voice, and a script cast across
several voices ([Descriptions](../08-scripting-and-voice.md#descriptions),
[Which voice a video uses](../08-scripting-and-voice.md#which-voice-a-video-uses)).

- The roster reader keeps a description and reads a roster with a bad one as empty.
  `get_pipeline_status` returns each description, which is all the agent has to choose by.
- `get_video`'s `voice_pick` is `agent` for a video with no voice on a described roster, also
  when it was filed into a domain with no voice. It is `set` for a video with a voice, for a
  video seeded with its domain's voice, on a roster nobody described, and for a scripted video
  whose voice was cleared.
- The pick arrives with the script in one `update_video` call, and the script is checked against
  the picked voice's model: markup the install default would refuse is accepted. A script written
  without a pick records the install default. Either way `voice_pick` is `set` afterwards.
- A script may give its lines to three voices on three models. `generate_voice` voices one run
  per change of speaker, each with its own voice and model, and the timeline holds every segment.

Trap: `test_the_agents_pick_arrives_with_the_script_and_is_then_set` first writes the same script
with no `voice_id` and expects a refusal. Without that control the test would pass if the script
were checked against the wrong voice.

### `test_voice_segments.py`

Covers a voice per segment and a voice's speed in `generate_voice` and `update_video`
([A voice per segment](../08-scripting-and-voice.md#a-voice-per-segment)).

- A one-voice script is one request with the payload it had before speeds and segment voices: no
  `speed` at 1.0 and no context fields. A v2 voice with a speed sends it, and a roster speed on
  `eleven_v4` is a stretch with no speed sent.
- A script with a second voice is voiced in runs, in play order, each with its voice's id and model,
  and `credits` is their sum. Each run's ledger row carries its voice, and `tts_text` holds every
  run.
- A run carries its neighbours' words as `previous_text` and `next_text`, except on `eleven_v3`,
  which refuses them.
- Words after a join are offset by the length of the runs before, and the segments' frame spans
  stay in play order.
- A markup problem in a later run, a segment voice that left the roster, or no `ffmpeg` spends
  nothing. A failed later run keeps the credits already spent, writes no file and leaves the video
  at `VOICING`.
- `update_video` keeps a segment's voice, drops one equal to the video's, refuses one off the roster,
  and checks each segment's markup, an audio tag included, against its own voice. The roster
  reader keeps a valid speed.
- A pronunciation fix that resends the same words without any `voice_id` keeps the stored voices,
  and a rewrite with new words and no `voice_id` gives every line to the video's voice.
- The real join, when an `ffmpeg` is found on the host, measures each run and keeps the total
  length. It is skipped otherwise; the MCP image has `ffmpeg`.

Trap: the offset is each run's decoded length and never its last alignment time, which on
`eleven_v4` can run past the audio. The fake ElevenLabs reply encodes its length in the audio bytes
so the fake join can return it.

### `test_pronunciation_rules.py`

Covers `upsert_pronunciation_lexicon` and `remove_pronunciation_lexicon`, and the guidance an agent
reads about respellings
([Respelling and the lexicon](../08-scripting-and-voice.md#respelling-and-the-lexicon)).

- Entries are added, edited in place and removed with no HTTP call. One bad entry in a batch
  writes nothing.
- The two refusal messages, the tool's docstring and the script-writing skill's Pronunciation
  section teach the one-plain-word form with its reason, and keep the letter-by-letter form for
  an acronym. The skill shows no tag the server refuses.
- The skill's pointer to ElevenLabs' documentation stays limited to syntax, and the skill wins a
  conflict.

Trap: the guidance tests search for the phrase that recommended a hyphenated token, because the
correct wording has to name the hyphenated form to warn against it. The skill check covers `as`
values that spell a sound, and an acronym such as `S-Y-N` stays allowed.

### `test_script_profiles.py`

Covers the script-profile tools, the profile schema `mcp/server.py::_script_profile_problem`, and
`add_comment`'s author rule.
[The profile schema](../08-scripting-and-voice.md#the-profile-schema) lists the rules.

- Completing a profile stores the markdown and drops the transcripts. A `READY` or `FAILED`
  profile cannot be written again, and a video can point at a `READY` profile only.
- The schema refuses anything but the create skill's seven sections in order, a link in any form
  a reader could follow, a registered tool name in any spelling, and a code fence.
- Encoded forms are refused too: character references, raw HTML, backslash escapes, invisible and
  fullwidth characters, and a heading or fence hidden in a blockquote or list.
- Each refusal applies on write and on read. A stored profile that fails comes back with empty
  markdown and a warning that does not quote the withheld text.
- `add_comment` accepts the author `agent` only, so an agent cannot sign a comment as a person.

Trap: the negative controls decide whether the schema is usable. A realistic profile must save
and come back byte for byte, and ordinary style prose (dotted names, ratios, a `[topic]`
placeholder, `@handle`, `R&D`, a link shape inside inline code) must pass. A code span that holds
a `|` is refused although a reader sees code, and a test fixes that choice.

Needs: one test starts a fresh interpreter under a timeout. It proves the tool-name check does
not ask the running server for its tools, which can deadlock on the server's event loop and leave
a profile at `GENERATING`.

## Images

### `test_generate_image.py`

Covers `generate_image` ([`generate_image`](../06-mcp-server.md#generate_image)).

- The request carries the model from `image_model`, the aspect ratio as its mapped size, and the
  key in a header.
- A missing OpenAI key, an unsupported ratio, a stored model outside the catalog and a video
  another session has claimed are each refused before any request.
- Usage is recorded for every `200`, including one with no image. Each failure logs as one
  `error` record, and a `200` with a malformed body logs as HTTP `200`.
- Keys are removed from every returned error, and the returned `public_path` passes
  `validate_job`.

Trap: an image name must leave room for the longest extension (`.webp`), checked before the paid
call. The extension is known only from the reply, so a longer name would bill an image that
cannot be written. A `403` from a project without access to the model becomes an error naming the
project and the model, because OpenAI's model list shows models a project cannot call.

### `test_generate_character.py`

Covers `generate_character`, the transparent cut-out for the illustrated style
([Generated characters](../10-scene-authoring.md#generated-characters)).

- A model that cannot draw a transparent background and a missing OpenAI key are refused before
  any request. Only a Freestyle or `illustrated` video may generate characters.
- A pose with a `reference` goes to the edits endpoint.
- The tool reports the stored file's pixel dimensions, and every call is one usage row.
- The four hand-kept copies of the OpenAI model catalog agree, the defaults match
  `SETTINGS_SPEC`, and every catalog model has a built-in price.

Trap: the request shape is what the provider was observed to accept. Every offered size is
divisible by 16, which is why the canvas width of 1080 is not offered, and `input_fidelity` is not
sent, because every catalog model answers `400` to it. A name reserves room for `.png` only, so
the limit here is one character longer than `generate_image`'s
([Scene and image names](../06-mcp-server.md#scene-and-image-names)).

### `test_read_image.py`

Covers `read_image` ([`read_image`](../06-mcp-server.md#read_image)).

- It finds an image by its stem whatever the extension, and reports the stored dimensions. A
  large image is scaled down and the reply says so.
- Reading is not blocked by another session's scene-work claim and takes none.
- The grid's font candidates are the fonts the renderer image installs, and the bitmap fallback
  works on a Pillow whose default font has no size.

Trap: the coordinate grid is drawn on a copy in memory. The file under the job directory is the
render input, so a grid written back to it would appear in the finished video.

### `test_run_code.py`

Covers `run_code` and `mcp/sandbox_client.py` ([`run_code`](../06-mcp-server.md#run_code)).

The suite runs the real daemon (`sandbox/daemon.py`) in a thread against a temporary spool, as the
current user, so a request goes through the whole protocol: the request folder, the result, the
re-check of every returned file and the folder under the job.

- A run returns stdout. An image goes in through `inputs`, a cropped picture comes back inline and
  is stored under `runs/<run_id>/`, and a later run can read it as an input.
- A picture that does not start like its extension, a text file that is not UTF-8 and files beyond the
  limits are dropped. A run's files never land in `images/`.
- An input outside the allowlist, a path with `..`, a missing file, a symlink, an oversized file and
  two inputs with one base name are refused with `bad_inputs`. A bad language, empty or oversized code
  and a bad timeout are refused before anything is written.
- With no heartbeat, a stale heartbeat, no spool configured or a full queue the answer is
  `sandbox_unavailable` or `sandbox_busy`, and nothing runs in this process.
- A result that never arrives is dropped, odd types in a result are cleaned, and the oldest run folders
  are pruned.
- The validator's runner returns the real output and keeps no files, is `None` when the sandbox is not
  there, and a wrong output pane is refused end to end.

Trap: `test_removed_tools.py` still forbids MCP from importing a code runner. `sandbox_client.py` has
no fallback, and a test that gave it one would be reversing the reason `write_gif_script` was deleted.
What the container itself refuses is in [The code sandbox suite](sandbox.md).

Trap: the daemon runs a snippet with `python3` from its own fixed `PATH`, which is the machine's system
Python. A snippet that imports Pillow passes on a dev box whose system Python has it and fails on a CI
runner whose system Python does not. The suite's `box` fixture therefore gives the daemon the
interpreter that runs pytest.

### `test_treatments.py`

Covers `mcp/treatments.py` and `treat_image`, the looks baked into a style's generated stills
([`treat_image`](../06-mcp-server.md#treat_image)).

- The pack schema's list of treatments and the module's are the same.
- `print`, `engraving` and `pencil` keep the frame's size, so a focus point read off the still stays
  true on the treated copy. A print is grey dots on paper inside a white border; an engraving runs
  from ink to laid paper.
- A sticker is cut to the subject on a transparent ground, keeps a still that is already
  transparent, and is refused for a picture with nothing on its ground.
- The tool writes `images/treated/<name>.<treatment>.png` and leaves the still as it was. Sixteen
  treated copies on a Case File Story video take no picture slot: the sheet still has its own slot,
  a 17th new still is refused and a regeneration is allowed.
- A treatment the style does not list, an unknown one, a still the video does not have, a name
  with a path in it, and any treatment on a style with none are refused.
- A symlink planted at a predictable temp name beside the target is never written through: the tool
  saves through a temp file it creates itself.

Trap: nothing in `mcp/` may import numpy (`test_removed_tools.py`), so the cut-out is a Pillow flood
fill on a quarter-size copy, sharpened against the full-size mask.

## Scene files and scene config

### `test_scene_resolution.py`

Covers the `generated/` and `installed/` libraries in `list_scene_files`, `validate_job`,
`write_scene_file` and `delete_scene_file`.

- `list_scene_files` tags each scene with its source and filters by it.
- `validate_job` finds a scene in the library its `type` names and reports a missing one with a
  hint.
- Writes and deletes touch `generated/` only.

Needs: a `validate_job` fixture here, in `test_scene_subfolders.py` and in
`test_validate_job_segments.py` must copy each job file to `JOBS_DIR/<video_id>/` after inserting
the row. `validate_job` derives the files from the id and ignores the stored path columns.

Trap: the `scene_dirs` fixture here and in `test_scene_subfolders.py` hides `npx`, so `validate_job`
skips its typecheck. A real `npx tsc` on a machine with no `node_modules` fails with npm's text about
a package that "was not found", which the "not found" assertions in these files would read as a
missing scene.

### `test_scene_subfolders.py`

Covers per-video scene directories, `generated/<video_id>/<scene>.tsx`.

- Two videos that use one scene name do not overwrite each other.
- `write_scene_file` returns the composed `src`, which `write_scene_config` and `validate_job`
  accept unchanged.
- `list_scene_files` still lists legacy flat files, filters by video, and caps an unfiltered
  listing with a truncation flag.
- `validate_job` flags a flat `src` that a video-scoped file shadows.

### `test_scene_modules.py`

Covers a Cartoon 3D video's TypeScript modules through `write_scene_file`, `read_scene_file`,
`list_scene_files` and `delete_scene_file`
([`write_scene_file`](../06-mcp-server.md#write_scene_file),
[`read_scene_file`](../06-mcp-server.md#read_scene_file)).

- While a video is `RENDER_QUEUED` or `RENDERING`, a write, a delete, `write_scene_config` and
  `cartoon_soundtrack` are refused with `status_mismatch`.
- `submit_render` holds the per-video source lock from the readiness check to the queue and
  records the source fingerprint. A write that was waiting on the lock is then refused.
- A write that fails leaves the last good file and no temporary file.
- A new and an overwritten file both get `0o666` less the umask. The temporary file is `0600`,
  and the MCP container runs as root, so without this the host user cannot read the scene and
  `upgrade.py` refuses.
- A name reads and deletes as `list_scene_files` lists it.

Trap: the module name parser reads its two arguments and does not look at the directories on
disk. A composed name must agree with an explicit `video_id`, and a module directory named after
its own video is refused, because that name already means the video's root module.

### `test_read_scene_file.py`

Covers `read_scene_file`.

- It accepts the composed `<video_id>/<scene>` name and the bare stem with a `video_id`. A
  composed name that disagrees with the `video_id` is an error.
- `generated/` and `installed/` are searched separately, with no fallback from one to the other.
- What `write_scene_file` wrote is what the read returns, so a scene can be copied from one video
  to another.
- The read is not blocked by a scene-work claim and takes none.
- A path inside an installed scene's folder (`beanExplainer/props/lifeProps`, with or without
  `.ts`/`.tsx`) reads as a reference. A path that climbs out, starts at the root, runs past three
  parts or looks like a video's composed name is refused.

### `test_write_scene_config.py`

Covers `write_scene_config`'s write path.

- It writes `scene-config.json` where `tubematic_core/jobfiles.py` derives it, which is where
  every reader looks, and records the path on the video.
- It overwrites an existing file, and refuses an unknown video and a malformed config.

Trap: this file takes no scene-work claim. That shows the claim is taken on first use and an
unclaimed video works without one. Do not add a claim to its set-up.

### `test_get_scene_config.py`

Covers `get_scene_config`, the agent's read of a video's `scene-config.json`.

- Every scene entry comes back intact, and an unchanged round trip through `write_scene_config`
  leaves the file byte for byte the same.
- A missing config says it has not been authored yet. Malformed JSON is an error.
- The read is not blocked by a scene-work claim and takes none.

Trap: two tests fix the signal for an incremental revision. The config's `totalFrames` equals the
timeline's when the audio is unchanged and differs after a new voicing, which means every scene
must be derived again ([Revising an existing video](../10-scene-authoring.md#revising-an-existing-video)).

### `test_get_timeline.py`

Covers `get_timeline`, the agent's read of `timeline.json`.

- It returns segments, and words on request. A video from before segments returns an empty list.
- Each segment carries its beat and its role. A beat split over two segments owes its change once,
  where it starts, and the formula's `first_frame` comes back with the segments. A video whose
  formula is not known keeps its beat labels and has no role past the opening.
- Each segment carries `insert`, the insert style the script marked it with (`""` for the main
  style); a stored segment the read cannot use gets `""`.
- An unknown video, a missing file, malformed JSON and a `video_id` shaped like a path are errors.

### `test_subtitles.py`

Covers the `subtitles` block that `write_scene_config` accepts, and source guards on the caption
component ([`subtitles`](../09-remotion-project.md#subtitles)).

- An absent key means captions are on, and the tool does not write the defaults into the file.
  Opting out is an explicit `enabled: false`, which these tests send for a mixed-scenes video: a
  Freestyle video keeps its captions ([`test_freestyle.py`](#test_freestylepy)).
- `maxWords` outside 1 to 7 is refused and not clamped. An unknown key or `background` is refused,
  and a refused block writes nothing.
- Source guards: a caption's hold is capped so it does not stay through a long pause, and each
  webfont loads one weight and subset list, with Oswald at 700, its heaviest.

Trap: the absent-means-on rule is the only way the default reaches a video whose config was
written before captions existed. The default font must be a system font, because captions are on
for every render and a renderer with no network access would stall on a webfont fetch.

### `test_visual_style.py`

Covers `visual_style`, `resolved_visual_style` and `resolved_renderer` in `update_video`, the
domain default in `create_video` and `upsert_project`, and `write_scene_config`'s canvas and
renderer checks ([Visual styles](../10-scene-authoring.md#visual-styles),
[The topic group](../02-pipeline.md#the-topic-group)).

- `visual_style` is frozen after `TOPIC_PROPOSED`, and the freeze covers that field only. The two
  `resolved_*` fields are write-once on a Freestyle video, and neither `freestyle` nor `auto` is a
  canvas that `resolved_visual_style` can hold.
- `illustrated` needs a stored OpenAI key. `cartoon_3d` needs a working GPU. `_gpu_probe_status`
  reads `tubematic_core.renderers.gpu_status` over the `renderers` table, so a GPU on a remote
  renderer counts.
- A domain's default style reaches curriculum videos only. `upsert_project` is a partial update:
  an omitted field is kept and `""` clears.
- `write_scene_config` refuses a canvas that contradicts the style, fills in an absent one, and
  refuses a scene kind that disagrees with the video's renderer. Both 3D worlds (Cartoon 3D and
  Low-Poly Skit) take the one generated scene and never DOM scenes, and a Low-Poly Skit video is chosen and
  its scene written with no GPU tested.
- A Cartoon 3D scene is refused on a Freestyle video, whatever it resolved to, and the refusal names
  the `cartoon_3d` style and records nothing, so the video can still take DOM scenes. A video from
  before Freestyle that already resolved to `cartoon_3d` still takes one, and takes no DOM scenes.
  `resolved_renderer` set to `cartoon_3d` is refused for a video with no style, with or without an
  idea and in a mixed-scenes video.
- The first config resolves an unresolved Freestyle video's renderer as a compare-and-set: a DOM
  config resolves it to `dom`, so a later Cartoon 3D config cannot discard the scenes already
  written. A failed write or commit leaves the file and the row agreeing.
- The server's style names are the objects in `tubematic_core.visual_styles`, `get_video` returns the
  video's `style` with the skill that authors it (Freestyle's, or the scene-config skill for a
  mixed-scenes video), and `get_pipeline_status` lists every style.
- A style's agent view says whether it is a template, a free style or a 3D world, and how broad it
  is. Each template pack says in `routing.holds` how much it can put on screen, and each number in
  it is the limit its validator enforces, so a changed limit fails here until the sentence follows.

Trap: a 3D world is a style a person chooses, so no scene or `resolved_renderer` write may turn a
Freestyle video into one. Without that, a video whose idea was drawn on DOM scenes could be switched
to a renderer that discards them.

Trap: write-once on `resolved_visual_style` is the only thing that keeps a revision round on the
canvas the video already uses, since no code on the revision path reads the field. A domain
default of `illustrated` or `cartoon_3d` is checked only when it changes: re-sending a stored
default after the key or the GPU is gone must pass, or every later edit of that domain would fail.

### `test_bean_explainer.py`

Covers `mcp/bean_explainer.py`, the checks `write_scene_config` runs on a Bean Explainer config, the
`subtitles.emphasis` check, and the text audit's per-shot sampling
([Bean Explainer](../10-scene-authoring.md#bean-explainer)).

- The limits, timings, geometry, event types and cast ids equal the ones in the renderer's
  `contract.ts`, read from the TypeScript source. The style pack's catalogues (poses, faces, looks,
  marks, accessories, tints, entrances, fields, section colours, and every prop with its text limit
  and acts) equal the renderer's, and every prop has one drawing and no drawing lacks a prop. Both sides answer the
  shared cases in `fixtures/bean_explainer_contract.json` (label wrapping, prop, label and bean
  boxes).
- The skill's worked example (`reference/example-config.json`, timed against
  `reference/example-timeline.json`) passes.
- Each refusal names its shot or event and cause: an unknown field, accessory, pose, prop or act, two
  beans with one tint, a header too long, a badge that is not a prop, a section with no shot at its
  start, a cut or a pose off the words, a missing first `x`, a text slot over its limit, a scale out
  of range, an act before its prop lands, a label that repeats the narration, a label over a prop or
  the bean, a prop over the bean or off the stage, an event during the carousel or too close to a
  cut, a strike on nothing, too many elements, poses too close together, and a still stretch over
  3 seconds. Props may overlap each other, which the gags in the example rely on.
- A prop the agent drew (the skill's `example-prop-rocket.tsx`) passes, serves as a badge, and is
  placed by its declared box. A bad `customProps` entry (a library id, another video's file, a box out
  of range, a text slot too long, a bad act name) is refused, and so is a prop file that is missing,
  uses a filter, a gradient (SVG or CSS), randomness, a timer, a dynamic import, `performance`, a
  fetch, Remotion's media parts, the page or a `Function` constructor, imports another package
  (`from"fs"` with no space included) or has no default export.
- `validate_job`'s re-check finds a prop file redrawn with a gradient, or deleted, after the config was
  written. A value of the wrong type (a list where an id belongs, scene props that are not an object)
  gets a sentence back and raises nothing. `.filter(Boolean)` is ordinary code while an SVG filter is
  refused, a variable named `filter` is not, every import form is checked (a bare `import`,
  `export ... from`), and `require` is refused in any form, `require("")` included. A config
  that sets only `subtitles.emphasis` keeps the style's caption look.
- `write_scene_config` reads the prop files a config names. `render_bean_props` refuses another
  style, a video with no config and a config with no `customProps`; it returns the picture (the
  renderer stubbed) and gives way to a heavy check that holds the lock.
- `write_scene_config` writes a sound config with the style's captions, keeps an `emphasis` it was
  given, refuses a bad one before writing anything, refuses `BeanExplainer` on another style and
  other scenes on a Bean Explainer video. `emphasis` beyond the narration's last word, on more than
  one word in 5, repeated, or not a list of numbers is refused, on any style.
- With insert windows passed as `quiet`, the example still passes when nothing starts inside one. A
  shot cut or an event inside a window is refused, because the stage is hidden there, and a cut on
  the frame a window ends is accepted. A window over a stretch that would otherwise be too still is
  not counted as still: the insert is what changes on screen there.

### `test_storybook_atlas.py`

Covers `mcp/storybook_atlas.py`, the checks `write_scene_config` and `validate_job` run on a Storybook
Atlas config, the `label` caption background, `render_storybook_props`, and the text audit's
per-stretch sampling ([Storybook Atlas](../10-scene-authoring.md#storybook-atlas)).

- The limits, timings, stage, acts and other lists equal the renderer's, and titles wrap and walks are
  timed as in `fixtures/storybook_atlas_contract.json`, whose cases the renderer's own `stage.ts`
  produced (a walk in from the edge, a walk cut short by the next move, an exit). After a change to
  `stage.ts`, a limit or the library, `node storybook-tools/sync-contract.mjs` (from `renderer/remotion`)
  rewrites the fixture and the pack's `extra`; never edit them by hand.
- The pack carries the prop catalogue, and the caption band `mascots.caption_band` gives for the
  pack's captions holds a two-line label, so a mascot stays out of it.
- The skill's worked example passes. Each refusal names its chapter or event and cause: a bad coat,
  knob or name, too many people, too few chapters, a chapter off the words or too short, a title or
  byline too long, an unknown backdrop, entrance, prop, pose or act, an event off the words or in the
  chapter's last frames, a prop off the stage, a wall prop at a bad height, an act before its prop
  lands, a tag on nothing, the guide standing inside a prop or on a person, a plate too short,
  overlapping another or with something else happening under it, constellation words that cannot be
  lettered, gauge values out of range, a morph that is both or neither, a push with no portal, a still
  stretch, three people on stage, and two name tags that touch. A person walking past the guide is
  fine: only where people stand is checked.
- A bad `customProps` entry and a prop file that breaks a rule (no default export, another import,
  a filter, SVG text, a gradient, randomness) are refused; the example moth passes.
- `write_scene_config` writes a sound config with the style's captions, refuses a missing prop file, a
  broken config before writing anything, and `StorybookAtlas` on another style. `background: "label"`
  is accepted on any style and an unknown background is refused. `validate_job`'s re-check finds a
  prop redrawn with a filter. `render_storybook_props` refuses another style, a video with no config
  and a config with no `customProps`, and returns the picture with the Storybook script (the renderer
  stubbed).
- With insert windows passed as `quiet`, the example still passes when nothing starts inside one. A
  chapter start, an event or a constellation's `thenAt` inside a window is refused, because the book
  is hidden there, and a chapter starting on the frame a window ends is accepted. A window over a
  stretch that would otherwise be too still is not counted as still.

### `test_under_the_hood.py`

Covers `mcp/under_the_hood.py`, the checks `write_scene_config` runs on an Under the Hood config, the
`subtitles.look` check, the text audit's per-plate sampling, and the cap on photographs in
`generate_image` ([Under the Hood](../10-scene-authoring.md#under-the-hood)).

- The limits, timings, geometry, camera, event types, poses, tones, shapes, entrances and stat slots
  equal the ones in the renderer's `contract.ts`, read from the TypeScript source, and the pack's
  poses, events, tones and photograph cap equal them too. Both sides answer the shared cases in
  `fixtures/under_the_hood_contract.json` (the projection, the photograph's box, the push, chip and
  stat boxes, the stat's text with JavaScript's rounding, the leader's start, overlap).
- The skill's worked example (`reference/example-config.json`, timed against
  `reference/example-timeline.json`) passes.
- Each refusal names its plate or event and cause: a plate or a pose off the words, a plate too
  short, another video's or a container image path, a photograph that does not cover the band, a
  zoom out of range, photograph fields on a plain plate, a zoom entrance with no photograph before it
  or no `through`, a callout too long, a pinned point that leaves the band before its plate ends, a
  chip outside the band or on its point or over another, a bad region, arc count, counter values,
  stat affix, label, slot or width, a bad chart, a chart on a photograph or a callout on a plain
  plate, a second footnote, text too late to read, events out of order, too many elements, poses too
  close together or repeating the current pose, and a still stretch over 3 seconds. More than 12
  different photographs is
  refused and a reused one is free. A zoom-through counts the plate's text as leaving 6 frames early.
  A value of the wrong type gets a sentence back and raises nothing.
- The text audit samples each plate and stops before a zoom-through.
- With insert windows passed as `quiet`, the example still passes when nothing starts inside one. A
  plate cut or an event inside a window is refused, because the plate is hidden there, and a cut on
  the frame a window ends is accepted. A window over a stretch that would otherwise be too still is
  not counted as still.
- `write_scene_config` writes a sound config with the style's captions, fills each plate's `aspect`
  from its file, keeps an `emphasis` it was given, refuses a photograph too wide to cover the band
  before writing anything, refuses `UnderTheHood` on another style and other scenes on an Under the
  Hood video. `subtitles.look` accepts the looks `Subtitles.tsx` draws, and no other.
- `generate_image` refuses a 13th new photograph on an Under the Hood video before any request goes
  out, and allows regenerating an existing one; other styles are not capped. A name being generated
  holds its slot, so a second new name cannot take the last one meanwhile, and a call that fails gives
  the slot back. The prompt goes out as the agent wrote it, since the pack's `pictures` block only caps.

Trap: a plate whose own fields are bad is skipped for every check that projects through its camera,
including the next plate's zoom-through, or a malformed `focus` raised instead of being reported.

### `test_case_file_story.py`

Covers `mcp/case_file_story.py`, the checks `write_scene_config` runs on a Case File Story config,
the `subtitles.look` check, the text audit's per-beat sampling, and what `generate_image` does for
the style: the reference picture, the text added to the prompt and the cap on pictures
([Case File Story](../10-scene-authoring.md#case-file-story)).

- The limits, timings, geometry, camera, accents and their colours, beat kinds, meter kinds and
  icons equal the ones in the renderer's `contract.ts`, read from the TypeScript source, and the
  pack lists the same values. The pack's picture count is the stills limit plus the lead sheet. Both
  sides answer the shared cases in `fixtures/case_file_story_contract.json` (the number format, the
  meter cells, the camera's scale and view, the term's font size, the bars' layout, the frames of a
  beat's parts and the quiet stretches).
- The skill's worked example (`reference/example-config.json`, timed against
  `reference/example-timeline.json`) passes.
- Each refusal names its meter or beat and cause: a bad accent, meter count, id, kind, label or
  value; a first beat that is late or is a card; a beat off the words or out of order; a missing,
  early or second choice; no term card before the choice; a field the beat's type does not take;
  another video's or a container image path; the lead sheet used as a picture; a bad focus or
  punch-in; a `set` or `panel` naming the wrong meter; card text over its limit; an unknown icon or
  kind; a bar, result, payoff line, stamp or button timed off a word or out of order; a card whose
  last part comes too late to read. A shot or a finished card that sits unchanged for over 4
  seconds is refused, and a punch-in fixes the shot. A term left alone on its card for over 2 seconds is
  refused and passes at 2. More than 16 different stills is refused and a
  reused one is free. A value of the wrong type gets a sentence back and raises nothing, and so does
  a broken beat whose own problem falls past the 12 that are reported.
- The text audit samples each beat, a card from the frame its last part has appeared.
- With insert windows passed as `quiet`, a window over a shot passes. A shot starting or a punch-in
  landing inside a window is refused, and a shot starting on the frame a window ends is accepted. A
  window over a shot that would otherwise sit still too long is not counted as still. A window that
  covers any part of a card (count, bars, term or the choice), or starts at or after the first term
  card, is refused: a card is read on screen, and the consequence and the choice end the story there.
- `write_scene_config` writes a sound config with the style's captions, writes nothing for a broken
  one, refuses `CaseFileStory` on another style and other scenes on a Case File Story video.
  `subtitles.look` accepts the looks `Subtitles.tsx` draws, and no other.
- The house lead's sheet ships beside the server. The lead sheet is made from it through the edits
  endpoint, at 16:9, with the outfit between the pack's `pictures.sheet` lead description and sheet
  style. A still
  with `reference="lead"` sends the video's own sheet and the pack's lead description and painting
  style around the scene. A still with no reference goes to the generations endpoint with the
  painting style added. A still is sent at 9:16 whatever `aspect_ratio` asks for. A prompt with no
  final full stop gets one before the pack's text.
- `generate_image` refuses, before any request goes out, a lead sheet without `reference="house"`,
  the house sheet used for another picture, a picture named `house`, a reference that is not yet an image of the video, a
  reference with a path in it, and a reference on a video of a style with no reference sheet, whose
  prompt is sent unchanged. A 17th new still is refused and a regeneration is allowed. The lead sheet has a slot
  of its own: a video that already holds 16 stills can still make it, and it never takes a still's
  place. Under the Hood keeps its own cap and wording.

- An edit from a reference waits up to 600 seconds for a response and a picture from text 180, and
  a reserved slot lasts longer than both waits.

Trap: the refusals for a wrong reference run before the scene-work claim and the cap, so a refused
call reserves no picture slot and reaches no paid endpoint.

Trap: a reservation that lapses sooner than the slowest call gives that call's slot to a parallel
one, and both are billed.
### `test_paper_diorama.py`

Covers `mcp/paper_diorama.py`, the checks `write_scene_config` runs on a Paper Diorama config, the
text audit's per-set sampling, the picture checks, and `render_paper_props`
([Paper Diorama](../10-scene-authoring.md#paper-diorama)).

- The limits, timings, rooms, slots, levels, scales, entrances, cuts, faces, accessories and
  colours equal the ones in the renderer's `contract.ts`, and the pack lists the same values and every
  shipped prop at its size. Every shipped prop is also a valid custom prop. Both sides answer the
  shared cases in `fixtures/paper_diorama_contract.json` (the pop, a prop's box in a slot, the stage
  scale, the banner's font size and the critter's box).
- The skill's worked example passes, and the pack's captions are the `tags` look the server accepts.
- Each refusal names its set, item or event and cause: a bad room, banner, slot or colour; a set
  off the words; an unknown prop; an item or event off a word; two things covering each other; a prop
  running off the frame or reaching the banner; an event on an item that has not entered or has
  left; a swap to a prop of another size; a face that is not in the list, or a critter `face` of
JSON `true` or `false` (Python reads `true` as 1); a field the event does not
  take, including a `camera` on a set. Events are read in frame order, so an event after its prop's
  exit is refused wherever the exit sits in the list, and the critter walking onto a prop is refused
  like two props covering each other. Too many snap zooms are refused, a story that stays over 15 seconds in one room is
  refused and another room in between fixes it, a stage still for over 3 seconds is refused and an
  event fixes it, and a custom prop is checked piece by piece (size, count, box, colour and text).
- With insert windows passed as `quiet`, nothing may start inside a window, and a window over a still
  stretch does not count as still.
- The text audit samples each set after its last entrance or event, and the picture checks read the
  style: an empty first frame is warned about and each set start is a change frame.
- `write_scene_config` writes a sound config with the style's captions, writes nothing for a broken
  one and refuses `PaperDiorama` on another style and other scenes on a Paper Diorama video.
- A list or object where the config names a room, slot, level, scale, prop or item is reported as a
  problem, never raised.
- A silent pause in the narration is not a stall: a stretch of nothing new that is covered by one passes,
  one covered by a short gap is refused, and `write_scene_config` reads the pauses from the timeline.
- `generate_image` on a Paper Diorama video is refused before any request reaches the API.
- `render_paper_props` refuses a video with no config, with no `customProps` or of another style.
  For a sound one it passes the video's own props and `PAPER_SCRIPT` to `bean_preview.render_preview`
  and returns the picture after the JSON. A prop broken in the file after the write is refused before
  any render. The preview script ships in the renderer.

Trap: the tests read the TypeScript source for the contract, so a limit changed on one side only
fails here before it reaches a render.

### `test_editorial_collage.py`

Covers `mcp/editorial_collage.py`, the checks `write_scene_config` runs on an Editorial Collage
config, the text audit's per-station sampling, the picture checks, the cap on stills and
`treat_image`'s `print` and `sticker` looks
([Editorial Collage](../10-scene-authoring.md#editorial-collage)).

- The limits, timings, zones, headline and hero kinds, events and notes equal the ones in the
  renderer's `contract.ts`, and the pack lists the same values. Both sides answer the shared cases in
  `fixtures/editorial_collage_contract.json` (the stepped motion, the station layout, the
  headline layout, the typed index line, a figure's text and a cleaned headline word).
- The stations zig-zag down the desk. The skill's
  worked example passes and shows every headline kind and every hero kind but the stack, and the
  pack's captions are the `highlight` look that the server accepts.
- Each refusal names its station, headline, hero or event and cause. A face or portrait field is
  refused with its reason, no field hides a note, a print always shows "Illustration" and a
  recreation card "Recreation", a black card may stand alone and a mark needs a headline. An
  untreated still or one baked with the wrong treatment is refused, a sticker needs the `sticker`
  treatment and a stack takes either. More than ten different stills are refused, and a desk where
  nothing new happens for too long is refused.
- With insert windows passed as `quiet`, nothing starts and no glide runs inside a window.
- A silent pause in the narration is not a stall: a stretch of nothing new covered by one passes, and one covered by a short gap is refused.
- The text audit samples each station once the camera has stopped, and the picture checks read the
  style.
- `write_scene_config` writes a sound config with the style's captions, writes nothing for a broken
  one and refuses `EditorialCollage` on another style.
- An eleventh new still is refused by `_image_cap_error` before any paid call and never reaches
  OpenAI. The image plan adds the style's prompt text and keeps the shape the agent asks for.
- `treat_image` bakes a `print` and a `sticker` into paths the validator accepts and refuses
  `engraving` for this style.

### `test_storybook_reveal.py`

Covers `mcp/storybook_reveal.py`, the checks `write_scene_config` runs on a Storybook Reveal config,
the text audit's per-page sampling, the picture checks, the hero sheet and page stills through
`generate_image`, and `treat_image`'s `pencil` look
([Storybook Reveal](../10-scene-authoring.md#storybook-reveal)).

- The limits, timings, zones and turns equal the ones in the renderer's `contract.ts`, the pack lists
  the same values, and its routing text names the styles that fit a story better. Both sides answer
  the shared cases in `fixtures/storybook_reveal_contract.json` (the title size, the picture's fit
  in the panel, the push and where the colour lands). Every title fits its line at the smallest size.
- The pack's captions are the `fill` look with no plate that the server accepts, and the skill's
  worked example passes.
- Each refusal names its page and cause. The first page may open on its pencil or wipe it in on a
  word, and a colour too close to its page's end is refused. Twelve different stills pass and a
  thirteenth is refused (one still on every page is fine), more pages than the limit are refused, at
  most two curls are allowed, and a page where nothing new happens for too long is refused without
  counting the slow push. A page whose pencil wipes in more than a second after it starts (an empty card
  until then) is refused, unless the wait is a silent pause, in which the pencil and the colour may start;
  the example's own pages obey this. The hero sheet cannot be a page.
- With insert windows passed as `quiet`, nothing starts inside a window, a page turn or a colour
  flood still running when a window opens is refused, and a window does not count as still.
- Each page is sampled once its colour has landed, the change frames are each page's start, pencil
  and colour, and the text audit and picture checks read the style.
- `write_scene_config` writes a sound config with the style's captions, writes nothing for a broken
  one and refuses `StorybookReveal` on another style.
- The hero sheet is made from the description alone, with no reference, and is wide. A page with the
  hero is painted from the video's own sheet, and one without gets the page style and no reference.
  A wrong reference is refused before the paid call, a reference on another style is refused, and a
  thirteenth page still is refused while the hero keeps its own slot.
- `treat_image` bakes a `pencil` plate into a path the validator accepts and refuses another look.

Trap: the tests read the TypeScript source for the contract, so a limit changed on one side only
fails here before it reaches a render.


### `test_puppet_history.py`

Covers `mcp/puppet_history.py`, the checks `write_scene_config` runs on a Puppet History config,
`render_style_props` for this style, the picture checks and the text audit's per-beat sampling
([Puppet History](../10-scene-authoring.md#puppet-history)).

- The limits, timings, geometry and catalogues equal the renderer's, read from
  `fixtures/puppet_history_contract.json`, and the pack's `extra` lists the same costumes, poses,
  faces, sets, props and countries. After a change to `contract.ts`, `stage.ts` or the library,
  `node character-tools/sync-contract.mjs` (from `renderer/remotion`) rewrites the fixture and the
  pack's `extra`; never edit them by hand.
- The style is registered in `character_styles.BY_ID` and takes no mascot.
- The skill's worked example passes. Each refusal names its beat or event and the cause: too many
  puppets, an unknown costume, set, pose, face or prop, a name, sign, stamp, date, label or card text
  over its limit, a first beat off frame 0, a map country the atlas lacks (a historical name such as
  Gaul), a fill, label or arrow outside the beat's focus, a card repeating the narration, a slot
  out of range or taken, a puppet acting before it enters, an event of a kind the beat does not take,
  an event off its word, nothing on the first set at frame 0, and a still stretch. A value of the
  wrong type gets a sentence back and raises nothing.
- A puppet is busy while it slides in, and its slot is free again once it has slid out.
- A wide sign held from a side slot is pulled in from the frame's edges (`sign_x`, equal to the
  renderer's `signX`), and two puppets whose signs would overlap are refused.
- An event inside an insert window is refused, and the scene may be used only by this style.
- The skill's example prop passes the source rules; a hook, an SVG pattern and an import of another
  style's file are refused.
- `write_scene_config` writes a sound config with the style's captions and refuses a broken one by
  the style's name. `render_style_props` returns the picture for this style (the renderer stubbed),
  and the preview script's `STYLES` table names this style's preview component.
- The picture checks find the style and warn when no puppet is on the first set by frame 3, and the
  text audit samples each beat once its entrances have landed.

Trap: a card line that copies the narration is refused because the captions already carry those
words, and a map country that is a historical name is refused because the atlas has today's borders
only.

### `test_midcentury_howto.py`

Covers `mcp/midcentury_howto.py`, the shared custom-prop checks in `mcp/character_kit.py`, the
`character_styles` registry, the checks `write_scene_config` and `validate_job` run on a Mid-century
How-To config, `render_style_props`, the picture checks and the text audit's per-shot sampling
([Mid-century How-To](../10-scene-authoring.md#mid-century-how-to)).

- The limits, timings, geometry, catalogues and object boxes equal the renderer's, read from
  `fixtures/midcentury_howto_contract.json`, and the pack's `extra` lists the same catalogues. Both
  sides answer the fixture's worked cases (object, label, inset and presenter boxes, the arm's reach,
  where a press lands, a screen's lines, the blink). After a change to `contract.ts`, `stage.ts` or
  the library, `node character-tools/sync-contract.mjs` (from `renderer/remotion`) rewrites the
  fixture and the pack's `extra`; never edit them by hand.
- The style is registered in `character_styles.BY_ID` and takes no mascot.
- The skill's worked example passes. Each refusal names its step, shot or event and cause: a title,
  kicker, header or inset too long, an unknown outfit, ground, object or act, too few steps, a step
  where no shot starts, a title card under 1.5 seconds, a summary off a shot, anything but poses on
  the summary card or an arm pose there, the presenter on the left of it, a pose in a shot with no
  presenter, `at` on a pose that does not aim or naming nothing on stage, an object over the
  presenter or off the stage, text in an object with no slot, events out of order or before their
  object lands, an inset over its object, a label that repeats the narration, and a still stretch. A
  press too close to the last one is refused. A value of the wrong type gets a sentence back and
  raises nothing.
- With insert windows passed as `quiet`, a press inside a window is refused, and a window over a
  stretch that would otherwise be too still is not counted as still.
- The skill's example prop passes the source rules; a hook, an SVG filter, a dashed stroke,
  randomness and an import of another style's file are refused.
- `write_scene_config` writes a sound config with the style's captions, refuses a broken one by the
  style's name, refuses `MidcenturyHowTo` on another style and a config naming a prop file that does
  not exist. `validate_job`'s re-check (`_character_custom_prop_errors`) finds a prop redrawn with a
  hook.
- `render_style_props` refuses another style, a video with no config and a config with no
  `customProps`, returns the picture with the character script (the renderer stubbed), and gives up
  with a retry message when the heavy-check lock stays busy. The preview script's `STYLES` table
  names this style's preview component.
- The picture checks find the style, warn when the title card has no object by frame 3, and count a
  press as a change and a label as none. The text audit samples each shot once, from after its
  header has come in.

- A summary card whose presenter is `left` or `none` is refused, because the renderer always stands
  him on the right there.

Trap: a drawing is rasterised once per look outside the render's React tree, so a hook in an
agent's prop would read no frame and no state. The character styles add the hook rule and the
strict source rules (`character_kit.py::STRICT_SOURCE`) to Bean Explainer's. The rules read raw text,
so each looks for the bare word, and a name split from its call by a comment or a bracket must not
slip past.

### `test_choose_script_formula.py`

Covers `choose_script_formula`, `get_video`'s `formula_routing`, the domain's default formula in
`create_video` and `upsert_project`, and the write that gives a pick back
([How a formula is picked](../08-scripting-and-voice.md#how-a-formula-is-picked)).

- A pick is recorded with its runner-up and its reason on one line. A bad formula, runner-up or
  reason is refused and nothing is written.
- A Freestyle video's formula waits for its idea: at `TOPIC_APPROVED` with no idea the pick is
  refused with a message naming `record_video_idea`, and accepted once the idea is recorded. A
  style a person chose and a mixed-scenes video are not held up. In a revision a video scripted
  before picks existed gets a formula whatever its style.
- The pick is made once at `TOPIC_APPROVED` and is refused at every status but `TOPIC_APPROVED` and
  `REVISION_REQUESTED`. In a revision the agent may pick again on a video with no person's choice.
- A status change between the row read and the `UPDATE` leaves the video untouched. While the tool
  reads the setting and the domain's history, another writer is locked out.
- An experimental formula or runner-up is refused while the setting is off and accepted once it is
  on. The candidates carry `available`, `suits_style` and `recent`, and only a video at
  `TOPIC_APPROVED` with no pick or at `REVISION_REQUESTED` gets them. A revision whose pick is a
  person's choice gets none.
- `recent` is the domain's previous two videos, newest first, counting a video by its recorded
  formula or else its pick, and rows filed in the same second by insertion order. A formula among
  them is refused without `repeat_reason` and accepted with it, and the reason is stored. The
  refusal names both cases a `repeat_reason` is for: no other candidate fits, or the domain's
  description asks for the formula. Another domain's videos and a video with no domain have no
  history.
- A person's choice becomes the pick, with the agent's formula as the runner-up and "Auto would
  have picked" in the reason. It holds for an experimental formula with the setting off, is exempt
  from rotation (also when the agent names the same recent formula), is written as the pick in a
  revision of a video that had none, and is not replaced in a revision. A choice of a formula that the installed
  version does not have reads as Auto.
- A move back to `TOPIC_PROPOSED`, guarded or not, empties the pick and keeps the person's choice.
  A script revision keeps the pick.
- A move to `SCRIPT_READY`, guarded or not, is refused while the stored script's formula is not
  the pick, including a pick with no record. A move to `VOICING` or `VOICE_READY` after a re-pick
  in a revision is refused the same way, with a refusal that sends the new script to a person.
- A pick of a formula the installed version lacks counts as none: the video is offered the
  candidates and picked for again, and a script write is not bound to it. A rewritten script and a script from before picks pass.
- Only a formula marked recent stores the repeat note. Recent counts the pick ahead of a switched
  script's record, and leaves out a topic sent back or rejected.
- The domain's default formula seeds every new video whatever its strategy. A default that is no
  formula seeds nothing, a new default must be a formula, an omitted one is left alone, and a
  stored one that was dropped does not block another edit.

Trap: the formula is chosen for the pictures, so a Freestyle video's formula needs its idea first.
Picked earlier, the formula would shape pictures that the idea then contradicts.

Trap: the `formula` argument is the agent's own best formula on every call. A tool that took the
person's choice as the argument would lose what Auto would have picked, which the dashboard offers
as the switch.

Trap: rotation is enforced by the tool. Left to the skill's prose, a model that skipped the step
would give a domain the same structure every time, with nothing recording that it did.

### `test_learned_routing.py`

Covers [Learned routing](../08-scripting-and-voice.md#learned-routing) through the MCP surface:
`get_video`'s `formula_routing.learned`, each candidate's `learned` points, and the
`formula_evidence` record `choose_script_formula` stores.

- With evidence, a better formula has 2 points, a worse one -1 and an untried one 0, every formula
  is a candidate, and the opening types come ranked. `learned` carries no per-formula table.
- The setting `learned_routing` off, `publishing_enabled` off, or a domain with no evidence gives 0
  points everywhere and stores `''`. At a status where nothing is picked or written, the figures are
  not read.
- A pick with `learned_stamp` stores what the figures said about its formula, also when it was not
  favoured. A pick without it stores `''`. On a video with a person's choice nothing is checked,
  `''` is stored and no trial slot is used.
- A stamp that differs from the one worked out under the lock is refused and nothing is written:
  a pick recorded in between, new figures, and learning switched off each change it.
- Every fourth pick in a domain is a trial pick, which gives the points to formulas with too few
  videos and empties the openings list. A trial pick's openings stay empty after later picks in
  the domain move the count, and a pick with no record keeps its openings when the count sits on a
  trial position. A return to `TOPIC_PROPOSED` clears the record with the pick.
- What the figures can decide, with the agent's fit scores given and the skill's Steps 3b, 4.1
  and 5 applied in the test (`_skill_decides`, pinned to the skill's wording): a worse formula
  leading by 3 on fit loses to the better one, which is picked and recorded as `better` with 2
  points. With the widest swing (2 against -1) the figures decide up to a fit gap of 4, and from 5
  the better fit keeps the pick. On a trial pick the standing breaks no tie.

Trap: the record is worked out by the server under the pick's write lock, and only for a pick the
agent scored with the same stamp. Without that check, a session that read two videos before
picking either would score the second with learned points while its record called it a trial pick.

### `test_record_video_idea.py`

Covers `record_video_idea`, the `idea`, `idea_owed` and `domain` that `get_video` returns, and the
writes that give an idea or a scene choice back
([The idea](../10-scene-authoring.md#the-idea)).

- A sound idea is stored as JSON on the video, comes back from `get_video`, and is left as one agent
  comment, and the status stays at `TOPIC_APPROVED`. Each line is stored on one line, and a line of
  the maximum length is taken.
- A missing or extra key, a blank or non-text line, a line over the limit and anything that is not
  an object are refused with a message that starts with `idea`, and change nothing.
- An unknown video and an archived one are refused. A style a person chose and a mixed-scenes video
  take no idea, and their style is never replaced. The idea is written once, and only at
  `TOPIC_APPROVED`.
- The `UPDATE` repeats every check of the read. A status, style, pick, archive or idea committed
  between the two leaves the video untouched, and no comment is added.
- `get_video` has no `style_routing`, names the video's domain (empty with none), and reports
  `idea_owed` for a Freestyle video with no idea at any status. An idea that is not valid JSON reads
  as none and as owed.
- A Freestyle video takes no inserts: `get_video` says the choice is made and nothing is hosted, and
  `choose_inserts` refuses with the reason.
- `update_video` and `upsert_project` store a sent `auto` as `freestyle`, and a domain default of
  `auto` seeds new videos as Freestyle.
- A return to `TOPIC_PROPOSED`, guarded or not, clears a Freestyle video's idea, and a pick an
  earlier version recorded goes back to Freestyle. A style a person chose survives it. Other moves
  keep the idea.
- A new style at the topic clears the idea and a stored pick, and the same style sent again, even
  under its old name, keeps both. A Freestyle video's recorded renderer and canvas are cleared by the
  return to the topic, and a style a person chose keeps them. A person changing the style clears
  the old ones.
- A style and a recorded renderer or canvas are refused in one call, and a style change with a
  mascot is not judged against the old 3D renderer that the same write clears.

Trap: the idea is what the script and the judges are held to, so a topic revision or a new style
gives it back. An idea written for the old topic would be checked against a video about another one.

Trap: the race test is mutation-checked. Each clause of the `UPDATE`'s `WHERE` is there because a
check made on the earlier read can be out of date by the write, and dropping one lets a second
writer land an idea on a video that moved on.

### `test_freestyle_3d.py`

Covers Freestyle's [Allow 3D](../10-scene-authoring.md#allow-3d) switch in the MCP server: the import
check in `mcp/scene_source.py`, `write_scene_file`, `validate_job`, `get_video`'s `three_d`, and the
domain default in `upsert_project` and `create_video`.

- A file is a 3D scene when it imports a 3D library or the installed `Stage3D`, by `import`, a dynamic import,
  `require` or a re-export. A file of the video's own named `three` or `Stage3D`, another installed helper, a
  commented import and ordinary words are not. An
  import of the Cartoon 3D engine is refused in both positions of the switch and does not mark the video.
- `get_video` says 3D is off until a person turns it on, allowed with the switch on and a working GPU,
  and 2D with the reason when the GPU has gone. It answers `null` for a video that is not Freestyle.
  `get_pipeline_status` says whether the switch can be turned on.
- `write_scene_file` refuses a 3D scene, also in a module, while 3D is not allowed, and writes nothing. It
  accepts one with the switch on, marks the video `drawn_in_3d` and leaves `updated_at` alone. A video
  already drawn in 3D is revised in 3D after the GPU has gone. The mark follows the files: rewriting the last
  3D scene in 2D, or deleting it, clears it, and a new 3D scene is then refused while the GPU is gone. A video in a picked style, a 3D style and a
  mixed-scenes video are not checked.
- `validate_job` reads every file of a Freestyle video, and `submit_render` records what the video is
  drawn in as it is queued.
- The Cartoon 3D world stays refused with the switch on: `resolved_renderer` `cartoon_3d` and a Cartoon 3D
  scene-config.
- A domain's switch needs a working GPU to turn on and a domain with no picked style. One stored on
  survives other edits after the GPU has gone, and a picked default style turns it off. A new Freestyle
  video takes the domain's switch while a GPU works and starts 2D otherwise, without being refused.
- A style set on a video turns its switch off. The switch is in `TOPIC_ONLY_FIELDS`, and neither
  `update_video` nor `create_video` takes an `allow_3d` argument.

Trap: the check that turns the switch on must not run when a stored value is sent again. A GPU that
stopped working would then refuse every edit of the domain and every approval that carries the switch.

Also here: `validate_job` warns a 3D video none of whose cameras is framed with `frameOn`, counts a call in a
shared file, ignores one in a comment and tells a 2D video nothing. It warns of an object built with `new`
inside an element's `args` (built once and passed, plain numbers and a commented line are left alone) and of a 3D
video whose captions have neither a plate nor an outline. `preview_frames` asks for a 3D video's frames as the
video plays them and for a 2D video's alone.

Trap: a scene on the installed stage imports no 3D library, because three.js elements are JSX names. If the
stage's import did not count, such a scene would be written with the switch off and would leave `drawn_in_3d` at 0.

Trap: an agent has no way to turn a video's switch on. If `update_video` took `allow_3d`, an agent could
open 3D for a topic to make it easier to draw, which is a person's choice.

### `test_freestyle.py`

Covers [Freestyle](../10-scene-authoring.md#freestyle): the skill and guidance a Freestyle video is
given, `mcp/scene_source.py`, and the places that treat a freely drawn video differently
([Checks on freely drawn scenes](../10-scene-authoring.md#checks-on-freely-drawn-scenes)).

- `get_video` sends a Freestyle video to the Freestyle skill with its script and picture guidance
  and no inserts. `auto` is read as `freestyle`. A mixed-scenes video (a Freestyle row whose
  `style_pick` is `scenes`) keeps the scene-config skill, hosts inserts and is labelled Mixed scenes,
  and a style a person chose is never Freestyle. Mixed scenes is not in the style list a person
  picks from, and Freestyle leads it.
- `write_scene_config` refuses captions turned off on a Freestyle video only, and accepts the other
  caption settings.
- Randomness, the clock, timers, CSS animation, `useFrame` and any web address or network call in a
  scene's source are errors. The same words in a comment, an SVG namespace and ordinary variable
  names are not. A turbulence filter is a warning. `validate_job` applies both to a Freestyle video
  only, reads a second file the entry exports, and refuses a web address handed to a scene in the
  config.
- The turn check stays quiet inside one of the video's own scenes and still warns elsewhere.
- The judges are given Freestyle's review look for a Freestyle video and the generic look for a
  mixed-scenes one, and the text of one scene that runs all video is measured throughout.

Trap: the source check is text matching. It proves nothing about code it does not recognise, and the
judges remain the check on the picture.

### `test_custom_scenes.py`

Covers custom scenes in `mcp/inserts.py::check` and `fill`, `write_scene_config` and `validate_job`
([Custom scenes](../10-scene-authoring.md#custom-scenes)).

- A custom scene in an unmarked middle segment passes, and needs no mark and no chosen insert style.
- It is refused in a style with no `custom_scene` block, with the Inserts setting None, with a scene
  the video does not have, in a segment marked for an insert style, over the payoff, and as a third
  one. Custom scenes count toward the third of the video and keep their distance from other windows.
- `fill` points the entry at the video's own scene and clamps a first-frame hold. Every template
  style takes custom scenes and no other style does. The style view carries the colours and the
  script note.
- The server asks for the scene's own file, and a free-scene style is told to write an ordinary
  scene instead.

Trap: a custom scene is the way out of a template style's missing part, so the checks are what keep
the style carrying the video. A relaxed limit lets the whole video leave the style.

### `test_inserts.py`

Covers `mcp/inserts.py`, the insert half of `write_scene_config`, `choose_inserts`, `get_video`'s
`insert_routing`, the insert marks in `update_video`, and the text audit's insert passes
([Main styles and inserts](../10-scene-authoring.md#main-styles-and-inserts)).

- A sound Code Scenes insert and a sound Format Packs insert pass, over a synthetic timeline of five
  segments with the middle one marked.
- Each refusal names its insert and cause: longer than 9 seconds or shorter than 2, off a word, not
  an insert style, an unknown key, outside the video, outside a segment marked with its style,
  running into the next segment, in the first or last segment, over the payoff's first word, back to
  back or overlapping another, inserts over a third of the video, a main scene starting under one, a
  marked segment with no insert over it, and a style the video did not choose.
- The Inserts setting None and a main style that hosts none (Cartoon 3D, and Freestyle) each refuse
  inserts with their own message. A mixed-scenes video from before Freestyle hosts them.
- The insert style's own checks run over the window: a first step or screen off the insert's first
  frame is refused.
- Captions low in the frame leave an insert in place or lift it a little; captions at the top push
  it down and it stays inside the frame. `fill` names the scene, the palette (the video's canvas) and
  the main style's transition, and a mascot cue may not land inside an insert.
- `write_scene_config` writes the filled insert; `CodeScenes` as a scene is refused with the insert
  message.
- `choose_inserts` records the styles once, accepts `[]`, and refuses a Freestyle video, Inserts
  None, Cartoon 3D, a video past `TOPIC_APPROVED`, unknown styles and an insert style the
  main style excludes (Code Walkthrough takes no Code Scenes). `insert_routing` is
  decided when there is nothing to choose and lists every insert style the main style hosts. A config
  that carries an excluded insert is refused by `check` with its own message.
- `update_video` refuses marks on the first segment and any mark with Inserts None, warns about a
  long insert segment (`insert_long`), and refuses an insert style as a video's style on a change
  only. A domain cannot default to an insert style, and its `default_insert_mode` seeds new videos.
- The text audit samples each insert's steps and screens and names them as inserts.

- No insert opens on an empty board: `fill` writes each insert's `firstFrames` from its style's
  module (0 for Code Scenes and Format Packs), capped
  at `FIRST_FRAMES_MAX` and inside the window; `write_scene_config` writes it and accepts a config
  sent back with it; the text audit samples the frame before each window and its first frame and
  warns when the insert has no text of its own there.
- An insert belongs to the segment that starts at or before it, also when the previous segment's
  last word ends on that frame; non-object `props` are refused with a sentence; captions the
  shift cannot clear are refused; a main scene starting on an insert's first frame is refused; an
  insert anywhere in the segment that opens the payoff is refused; an insert longer than its pack's `max_seconds` is refused; a
  mascot cue in an insert's transition frames is refused.

Trap: `BLOCKS` in `inserts.py` is where each insert style draws on the frame, read from each insert
pack's `insert.block`; a test reads Code Scenes' band from its contract, so a layout change there
that moves the block fails until the pack's block is updated.

### `test_code_scenes.py`

Covers `mcp/code_scenes.py`, the checks `write_scene_config` runs on a Code Scenes insert, and the
text audit's per-step sampling ([Code Scenes](../10-scene-authoring.md#code-scenes)).

- The languages, limits, timings and band equal the shared fixture
  `fixtures/code_scenes_contract.json`, which `codeScenes.test.ts` runs against `contract.ts`; the
  pack's `insert.block`, `props_key` and `component` match. The font-size cases, the typing frames
  and which output pane each step shows come from the same fixture, and no line count within the
  limits needs a font under 32 px.
- A sound four-step insert and a typed first step pass.
- Each refusal names its step and cause: an unknown language (a shell is not code), no steps,
  an unknown key, a tag too long, a first step off the insert's first frame or with no code, steps
  too close, too near the end or off a word, a repeated code version, a tab, too many lines, a line
  too long, a focus or error line the code lacks, an error match not on its line or a message too
  long, an output pane too long, with a shell prompt or with no lines and no label, `reveal` on a
  later step, typing too much or into the next step, a still stretch in the middle or at the end, an
  emoji, a wide letter, a combining or spacing mark, a control or an invisible character in the code
  or the output (accented letters pass), a label in another script, an error message too wide for the
  callout, and a tag and label too wide for the header row.
- `write_scene_config` writes a Code Scenes insert with its scene, palette and shift filled, names a
  Code Scenes problem in its refusal, and refuses `CodeScenes` as one of the scenes of a video in any
  other style (it is the one scene of a Code Walkthrough video: `check_scene_use` takes the video's style).
- The walkthrough limits (`WALKTHROUGH`) equal the shared fixture's `walkthrough` entry, which
  `codeScenes.test.ts` checks against `contract.ts`.
- The header row ends at the watermark's keep-out line (the fixture's `keep_out_x`, 18 px left of the
  mark), and a tag and step label that would reach it are refused.
- The output check refuses a pane that differs from what the code printed, accepts one that matches
  (an equal pane, or the start of longer output), and refuses nothing when the run fails, times out,
  is for a language that cannot run, has only a label or has no runner. It is checked through a fake
  runner, so the suite needs no sandbox. `test_run_code.py` covers the real runner.

### `test_text_fit.py`

Covers `mcp/text_fit.py`, the width estimate the Code Scenes and Format Packs validators share with
the renderer ([Format Packs](../10-scene-authoring.md#format-packs)). The widths, the fitted sizes
and the line counts equal the shared fixture `fixtures/text_fit_contract.json`, which
`fitText.test.ts` runs too; wide letters measure wider than narrow ones and emoji wider still; a
word wider than its box breaks across lines.

### `test_format_packs.py`

Covers `mcp/format_packs.py`, the checks `write_scene_config` runs on a Format Packs insert, and the
text audit's sampling between changes ([Format Packs](../10-scene-authoring.md#format-packs)).

- The formats, limits, timings, band, tick characters and app names equal the shared fixture
  `fixtures/format_packs_contract.json`, which `formatPacks.test.ts` runs against `contract.ts`;
  the pack's `insert.block` matches. Line wrapping and thread height match the fixture's cases.
- Fiction-range phone numbers pass and real-looking ones do not; amounts and dates are not taken for
  phone numbers; app names are found as whole words, `X` only on its own.
- A sound chat, list, quiz and strap each pass, and a strap with a source passes.
- What passes for a real app is refused: a real-looking number in a contact or a message (written
  with dots, slashes or dashes too, and a dotted local number such as `867.5309`) or a phone-shaped
  value on the flap, a tick, an app name in a contact, chat title, list title or strap kicker.
  Dates, prices, grouped counts and a bare short count pass. Characters the fonts do not draw
  (another script, an emoji with its variation selector, a spacing mark, a control or zero-width
  character, an arrow) are refused; accents, curly quotes, currency signs and the minus sign pass.
- Each other refusal names its part: wrong keys, a first item off the insert's first frame, an
  arrival off a word, too close to the one before or to the end, text over its limits, a mark on
  words its message lacks or before its message, overlapping marks on a message or the headline, two
  labels on one message, a quiz locking too early, a flap still flipping at the end (only its
  changing tiles take time), a chat title, quiz option, contact name, list lead or mark too wide for
  its line, a
  thread too tall for the phone (wide letters wrap to more lines than their count), and a still
  stretch.
- `write_scene_config` writes a Format Packs insert with its scene, palette and shift filled, names
  a Format Packs problem in its refusal, and refuses `FormatPacks` as one of the scenes.
- Every top-row text (the EXAMPLE tag, list title, question, headline) ends at or left of the
  watermark's keep-out line, as the fixture's `top_text_right` says.

### `test_watermark.py`

Covers the watermark, as guards on the source text of `CompositionBuilder` and `Watermark.tsx`
([Watermark](../09-remotion-project.md#watermark)). No test runs the component.

- The composition draws the mark once, after the captions and outside the scene list, with no
  props. The only switch is the `watermark` render prop, tested as `!== false`.
- The mark carries the largest `z-index`, loads its image with `staticFile()`, and the baked file
  is byte for byte the plate-backed artwork in `logos/`.

Trap: these guards keep the agent from moving or removing the mark. A prop, a `scene-config.json`
key or a scene entry would each hand that control to whoever writes the scene config.

## Validation, paths and the render queue

### `test_validate_job_images.py`

Covers `validate_job`'s check of image references in scene props
([`validate_job`](../06-mcp-server.md#validate_job)).

- A reference must name a file under this video's `images/`. A container path, a bare relative
  path, another video's image and a missing file are each flagged.
- References are found by path shape, in any prop at any depth.

Trap: an image `src` that does not resolve fails the whole render, because Remotion's `<Img>`
retries and then cancels. The hint names `generate_image` only, since a hint that names a tool
the server does not have sends the agent looking for it.

### `test_validate_job_segments.py`

Covers `validate_job`'s checks on a segmented script.

- Stored `script_segments` must pass the same rules as `update_video`.
- `timeline.json`'s segments must be contiguous and cover the video. A normal pause between
  sentences passes and a long unexplained gap fails.
- A legacy video with no segments gets none of these checks and keeps the older ones.

### `test_validate_job_typecheck.py`

Covers `validate_job`'s typecheck ([`validate_job`](../06-mcp-server.md#validate_job)), with a fake
`npx` that records the config it was given and can hang with a child of its own.

- The temporary config extends `tsconfig.json`, sits beside it, and includes only this video's
  directory and the scene files its config names. It is removed after a pass, a failure and a
  timeout. A video with no generated scenes runs no typecheck, and neither does one whose directory
  was emptied (`tsc` fails on an include that matches nothing).
- On a timeout the child the fake started is dead afterwards, and the error asks for another call.
- Two videos validated at once never overlap their typecheck, and a call that cannot get the checker
  in time returns an error without running one.

Trap: `npx` runs `tsc` as a child of its own, so killing `npx` alone leaves `tsc` running. Agents
call `validate_job` again after a timeout, and those leftover processes once filled a host's memory.
The timeout test fails if the kill reaches `npx` only.

### `test_external_style.py`

Covers `mcp/external_style.py` and the external-style path through `mcp/server.py`.

- A valid external config is written with the pack's captions and canvas. Props that break the
  package's `schema.json` are refused with the failing path, and so is a scene without the
  `props_key`.
- An external scene must name an existing component of the video's own style. Another style's
  component, a path outside `components/`, a `.tsx` suffix, an external scene in a built-in style
  and a broken package are refused. An external style hosts no inserts and says why.
- `update_video` refuses a broken or missing package with its reason.
- `get_style_guide` returns the guide, the example config and the schema, with a `note` saying the
  guide never overrides Tubematic's rules, and refuses a built-in style.
- `get_style_guide` lists the package's code files and reads one by `path`. A file outside `code`
  (the pack, the manifest, a preview, another package's file, a path through `..`, an absolute path,
  a missing file) is refused.
- `submit_render` removes an old `style-source.json` from a video that left its external style.
- `submit_render` records the package's fingerprint in `style-source.json`, and refuses with
  `style_unavailable` when a file was edited in place after `write_scene_config`, leaving the video
  at `VOICE_READY`.
- The stills CLI's environment names the video's external style and the video.
- A schema's `$ref` to a URL or a file is refused and never fetched, and a reference inside the schema
  still works.
- `validate_job`'s external checks (`_external_scene_errors`) check the props against the schema
  installed now and list the package's components for the typecheck.
- The look's content hash changes when the package changes.
- A scene-style video draws at least one of its package's components, an external scene of another
  type is refused, every file of the package's `components/` is typechecked, and a pack with
  `routing.images` 0 refuses generated images for an external style as for a built-in one.

Trap: the registry cache only notices a new manifest or folder, so `submit_render` checks the
package from disk. A file edited in place would otherwise reach the render as an approved package.

### `test_style_install_tools.py`

Covers `stage_style_install` and `audit_style_install`, the agent's half of installing an external
style.

- A folder in `styles-incoming/` stages without installing, and the result names the host path to
  audit and the install screen's link (with `dashboard_base_url` when it is set).
- A source in none of the three forms, a git address without a commit or tag, a missing incoming
  folder and a gallery address set to empty are refused. With no `style_gallery_url` row yet, the
  gallery source reads the curated gallery, as the API does.
- The audit is recorded on the pending install, and an unknown verdict or install is refused.
- `read_style_install_file` returns a staged text file and refuses a path outside the package, a binary
  file and an unknown install: the agent workspace denies Read on the data folder.
- No MCP tool confirms or removes an install.

### `test_code_walkthrough.py`

Covers `mcp/code_walkthrough.py`, the checks `write_scene_config` runs on a Code Walkthrough config, the
text audit's per-step sampling and the picture checks
([Code Walkthrough](../10-scene-authoring.md#code-walkthrough)).

- The limits equal the shared fixture's `walkthrough` entry, the module draws with the Code Scenes
  component, and the pack's sound path and captions agree with it.
- The skill's worked example (`reference/example-config.json`, timed against
  `reference/example-timeline.json`) passes and is not changed by the check.
- Each refusal names its card and cause: anything but the one `CodeScenes` scene, a scene that does not span
  the video, missing or extra props keys, no cards or too many, a first card off frame 0, card starts
  that do not increase or are off a word, a card cut before it can be read, a typed reveal or no code
  on card 1, and a payoff with no highlight or no output pane (an inherited pane counts, a pane cleared
  by a code change does not). A value of the wrong type is reported, never raised.
- A card is checked as an insert: its step limits, character set and header fit come from
  `code_scenes.check_insert`, with the walkthrough's own stillness limit. A voiced pause and an
  insert window are not stillness, and no card or step may start inside an insert window.
- The output panes are run through a fake runner: the last pane of each card is run and a difference is
  refused with what the code printed; a run that could not happen refuses nothing; a config of ten
  cards costs at most six runs and the last card is run first.
- The scene rule: only a Code Walkthrough video uses the one scene, and no other scene is allowed in it.
- The text audit samples each step once its change and pane have settled, and the picture checks read
  card starts and steps as changes and warn on an empty first card.
- `write_scene_config` writes a sound config with the style's captions, writes nothing for a broken
  one, refuses a pane that is not what the code prints (the runner stubbed), and refuses the scene in
  another style.

### `test_night_signal.py`

Covers `mcp/night_signal.py`, the checks `write_scene_config` runs on a Night Signal config, the text
audit's per-scene sampling and the `letterSpacing` caption key
([Night Signal](../10-scene-authoring.md#night-signal)).

- The limits, timings and geometry equal the ones in the renderer's `contract.ts`, read from the
  TypeScript source, and the catalogues equal the library the renderer draws and the pack's `extra`.
  Both sides answer the shared cases in `fixtures/night_signal_contract.json` (events, still stretches,
  tears, timecodes and text fits).
- The skill's worked example (`reference/example-config.json`, timed against
  `reference/example-timeline.json`) passes.
- Each refusal names its scene and cause: a bad file, clock, setting, slot, screen or mark; a first scene
  that is late or a card; a scene off the words, out of order or too short to see; two items in a slot or
  an item's step onto another; a connector or bubble on an empty slot; a second threat or a `redAt` off
  the threat; an item that steps before it appears; a text over its limit; a card cut before its last
  part has finished arriving and been read; a second green mark; a value of the wrong type (reported,
  never raised);
  and a stretch with nothing new for over 4 seconds, where the small running loops do not count.
- A custom part is refused for a bad shape, a tone, a box overflow (a circle's radius and a line's width
  count) or too many shapes, and can stand in a scene while it cannot reuse a library name.
- With insert windows passed as `quiet`, nothing starts or lands inside a window, a scene may start on a
  window's end but its tear may not run on into a window, a 140-frame window planned into a scene's
  quiet tail passes (the same gap with no window is the stillness refusal), and a window over a stretch that would
  otherwise sit still is not counted as still.
- The text audit samples every scene once its text has settled.
- `write_scene_config` writes a sound config with the style's captions, writes nothing for a broken
  one and refuses `NightSignal` on another style. `subtitles.letterSpacing` accepts -0.05 to 0.3 only.

### `test_flat_vector_science.py`

Covers `mcp/flat_vector_science.py`, the checks `write_scene_config` and `validate_job` run on a Flat
Vector Science config and on the video's own prop files, and `render_style_parts` for the style
([Flat Vector Science](../10-scene-authoring.md#flat-vector-science)).

- The limits, timings and geometry equal the ones in the renderer's `contract.ts`, the catalogues equal
  the library the renderer draws and the pack's `extra`, and both sides answer the shared cases in
  `fixtures/flat_vector_science_contract.json`.
- The skill's worked example passes and uses every kind of shot.
- Each refusal names its shot and cause, among them a shot off the words or out of order, a pill that
  names an empty slot or does not fit, a second red part, a descent whose layers do not go deeper, a
  last arrival too close to the next shot, a subject's pill word still lighting at the cut, a `red` that
  is not true or false, a lens or push transition inside an insert, and a stretch with nothing new for
  over 4 seconds.
- With insert windows passed as `quiet`, nothing arrives inside a window.
- The skill's example prop passes the source rules. A custom prop entry with a bad id, `src` or box is
  refused, and so is a file with a hook, the frame, SVG text, an image or any of Bean Explainer's
  forbidden patterns, a file whose default export is not a function (one only inside a comment, or a
  decoy in a comment beside an `export default null`), or a file that is missing. A later pill word only
  has to finish lighting before the cut. A value of the wrong type is reported, never raised.
- The text audit samples every shot.
- `write_scene_config` writes a sound config with the style's captions, refuses a missing prop file and
  `FlatVectorScience` on another style. `validate_job` checks a prop file again and refuses one redrawn
  into breaking the rules.
- `render_style_parts` refuses what it cannot preview, checks the prop files again as they are now (a
  prop redrawn after the config never reaches the renderer), and sends the video's props to the renderer.

### `test_isometric_infographic.py`

Covers `mcp/isometric_infographic.py`, the checks `write_scene_config` runs on an Isometric
Infographic config, and `render_style_parts` for the style
([Isometric Infographic](../10-scene-authoring.md#isometric-infographic)).

- The limits, timings, geometry and the shared cases in `fixtures/isometric_infographic_contract.json`
  agree with the renderer, and the pack carries the catalogues.
- The skill's worked example passes.
- Each refusal names its board and cause: a board off the words or too short, a prop off the board or
  hanging off it at its scale, two big props on each other's ground, a route off the board, a pin on no
  prop of its board or built before its prop lands, a camera move out of range, a cutaway of a building
  with no inside, a lift, cutaway or explode before its prop lands or out of time order, a readout that is not an object, turns red twice, has a `red` or `back` that is not
  true or false, or counts cubes under 1 unit each, a legend that does not fit, and a stretch in which a viewer
  sees nothing new for over 4 seconds. A mover that sets off before its route draws is refused, going `back`
  or not.
- The stillness rule counts only what a viewer sees and the story is about. Trees and other props nothing
  names, a landing behind a tower, camera moves to the view the board has, a lift given twice and a readout step
  that changes nothing leave a stretch still, and the refusal says why each did not count. Finished videos had
  passed the old rule on these while their picture stood still.
- A board's last change must have finished 20 frames before the board ends (a mover's shortest trip
  counts), and the readout and the legend must have finished rolling or rising 20 frames before the
  end, each by its own length. A value of the wrong type is reported, never raised.
- The first board needs a pin at frame 0, and frame 0 is accepted when the narration starts later.
  A pin, a route, a lift, a cutaway or an explode given frame 0 has settled on it; a mover and a camera
  move still take their time. A route and a mover that only start at frame 0 leave an opening frame
  that names nothing, which the frame judge fails.
- A bad custom prop is refused (a solid outside its footprint included), a custom prop stands on the
  board like a library one, and the footprint agrees with the renderer's.
- Nothing happens inside an insert window, a prop may fall behind one and land after it, the scene-use
  rule holds and the audit windows are the boards.
- `write_scene_config` writes a sound config with the `card` captions and refuses the scene on another
  style. `render_style_parts` sends the video's props to the renderer.

### `test_quiet_windows.py`

Covers `mcp/quiet_windows.py`, the windows a style's stillness rule skips.

- A gap of 24 frames or more between two words is a silent window, a shorter one (a comma) is not,
  and a malformed or missing word list has none. These are the pauses a `[pause]` or `[long pause]`
  voices as silence.
- Several window lists merge into one sorted list without overlaps, the shape `uncovered` reads, and
  `awake` counts the frames of a stretch outside them.

Trap: an insert's window splits a stretch into two that are measured apart, but a silent pause only
subtracts its own frames from the stretch, so many short gaps cannot add up to a long stall.

### `test_picture_checks.py`

Covers `mcp/picture_checks.py` and its place in `validate_job`
([Picture warnings](../10-scene-authoring.md#picture-warnings)).

- Each data-driven style's worked example (Night Signal, Flat Vector Science and Isometric
  Infographic included) is read as its style and opens on a subject, and the
  same example with its opening pushed late, its subject removed or its words first is warned once. A
  Flat Vector scale shot (ladder, zoom, descent, stages) never opens empty, and Isometric's readout steps
  and legend count as changes on screen.
- A segment owes its beat's role once, where the beat starts, and a beat label matches whatever its
  case and spacing. Segments with no beat, or a video with no formula, owe nothing past the opening
  and get no beat warnings. A Cartoon 3D config gets none either.
- A mixed-scenes video that cuts on every beat is quiet. A turn or payoff inside a running scene is
  warned with its time, segment, beat and first words. A cut `CHANGE_LEAD` frames before the word
  or `CHANGE_WINDOW` after it counts, one frame further does not.
- Every style reports its cuts as changes; a Bean label alone does not count. Malformed data is
  skipped, never raised.
- `validate_job` adds these warnings after the text audit's.

Trap: the quiet cases matter as much as the warnings. Each skill's example is what the agent copies,
and a warning on a sound video teaches the agent to ignore the list.

### `test_text_audit.py`

Covers `mcp/text_audit.py`, the decision layer of the text-layout audit
([The text-layout audit](../11-rendering-and-review.md#the-text-layout-audit)).

- On the fixtures, real collisions and safe-zone breaches are reported once with the worst frame,
  and nested, rotated, faint and boundary cases are not.
- Sampling takes several frames per scene, inside a window that leaves out the entrance and the
  fade-in over the scene before.
- The driver's result is read from a file, because Remotion writes browser console lines to its
  own stdout.
- Every failure of the subprocess returns a warning and does not raise. A timeout kills the
  process group, and staged files are removed.
- The driver's environment names the video's external style, and an empty value replaces one
  inherited from the container, so the audit bundle compiles that package only.
- The frame-0 pass is added for a mixed-scenes video only, outside the pinned sampling plan. It warns
  when frame 0 shows only text or a backdrop (a full-frame fill or SVG rect, a faint or tiny
  picture) and when nothing moves by frame 6. A picture already moving, something arriving or
  fading, and a canvas are quiet. The shapes of one SVG count as one picture, so a stick figure is a
  subject, and a filled card holding only text is a title card. A line drawing on counts as moving,
  and the warning names the scene on frame 0. Its frames skip the text checks.
- A main scene's samples skip the frames an insert covers or slides over: the insert's transition
  runs just outside its window, where the main scene is half covered.
- An insert's samples never report the mascot over text, because the mascot is hidden while an
  insert is on screen.

Trap: every threshold lives in this module, because it is the only layer the tests reach. The
browser probe and its driver need a browser, so a threshold moved into the probe leaves the
tested code.

### `test_job_paths.py`

Covers ids that become paths, at every tool that builds one
([Video ids in paths](../06-mcp-server.md#video-ids-in-paths)).

- Each path tool refuses a `video_id` that is not one path component and accepts a legacy id that
  the creation rule would refuse today.
- With one video's job and scene directories symlinked to another's, every path tool is refused,
  makes no network call and leaves the tree unchanged.
- `update_video` does not declare the four path columns, and `validate_job` reports a planted
  path's file as missing.
- A scene name with no room for `.tsx` in a file name is refused with an error.

Trap: each tool checks the id's shape itself and does not rely on the video lookup.
`delete_scene_file` makes no lookup, so without its own check an absolute `video_id` would
replace the scenes directory.

### `test_scene_claim.py`

Covers the scene-work claim
([The scene-work claim](../06-mcp-server.md#the-scene-work-claim)).

- The first owner gets the claim, a second is refused and told who holds it, and an expired claim
  can be taken by anyone.
- A refused guarded tool makes no request and writes nothing. An unclaimed video passes every
  guard.
- `submit_render` and a status change out of the claim window release the claim. A change inside
  the window keeps it.

Trap: a caller with no session identity takes no claim and is not blocked by one. Every such
caller shares one identity, so a claim under it could not be released by its owner and would
block a real session until it expired.

### `test_submit_render.py`

Covers `submit_render` for an ordinary video ([`submit_render`](../06-mcp-server.md#submit_render)).

- It moves `VOICE_READY` to `RENDER_QUEUED` with one guarded `UPDATE` and makes no network call.
- A status change between the check and the `UPDATE` loses.
- The `looked` fixture in `conftest.py` stands in for both the look and the frame judges, so the
  tests that queue a video need neither. The refusal itself is in `test_frame_judge.py`.

Trap: like `test_write_scene_config.py`, this file takes no scene-work claim. Keep it that way.

### `test_sound.py`

Covers `mcp/sound.py` and the sound step of `submit_render`
([Sound effects](../10-scene-authoring.md#sound-effects)). A stand-in engine writes the mix and a
stand-in ffmpeg copies its input, so the suite needs neither; the real engine is covered by
[sound-tools.md](sound-tools.md).

- With no settings row, effects are on and the mix is published at `sound/mix.wav`, with the
  scene-change and ending cues, and no working file left behind.
- `sound_effects_enabled` off removes the mix and says why.
- A failed engine run leaves the voice alone, removes the older mix and says why.
- Cartoon 3D keeps the soundtrack its agent wrote, and gets no mix.
- The style pack's `sound` block supplies event cues with that style's own sounds.
- `submit_render` answers with the sound result and queues the video.
- A submit that waited on the source lock behind one that queued the video answers `status_mismatch`
  and leaves the mix alone, since a renderer may already be bundling it.
- A scene-config whose fields have the wrong kind, that is not an object, or that holds a number too
  large for a float (JSON's `1e309` reads as infinity), falls back to the voice alone with the reason.

Trap: a mix that cannot be built must never refuse a submit, and must never leave an older mix in
place, because its cues may belong to scenes that were rewritten since.

## Cartoon 3D

### `test_cartoon_tools.py`

Covers `mcp/cartoon.py` and the `cartoon_*` tools
([Cartoon 3D authoring](../06-mcp-server.md#cartoon-3d-authoring)). A stub `node` on `PATH` plays
back a plan, so nothing is bundled or rendered.

- The beat gate runs over the video's job directory and its generated source tree.
- One video's rendering tools do not overlap, while a verdict recorder waits for the running tool
  so that parallel judges all land.
- `cartoon_soundtrack` refuses a malformed spec before anything runs, publishes new files with
  `mix.wav` last, and leaves the previous mix when a run fails.
- `submit_render` refuses an ungated Cartoon 3D video with `cartoon_not_ready`. `validate_job`
  carries the same errors and skips the text-layout audit.

Trap: a still's name can only be a plain file name under the video's stills directory, checked
before any path is built. A judge passes names back, so a traversal there would read any file the
server can. A symlink under the job's `cartoon/` directory or in the source tree is refused too.

### `test_frame_preview.py`

Covers `mcp/frame_preview.py` and the `preview_frames` tool
([`preview_frames`](../06-mcp-server.md#preview_frames)). A stub `node` on `PATH` plays the `still`
command line, so nothing is bundled or rendered.

- Frames are accepted one to six at a time and only inside the video; the last frame is allowed.
  Nothing runs for a refused list.
- The props equal the render's: the three job-file paths, the watermark from the setting, and
  `mascotPath` for a video with a mascot, with the pinned code staged beside the pictures. A mascot
  file left by an earlier call is removed when the video has no mascot, and one that is a planted
  symlink is replaced, never written through.
- With `played` the command line is given `--played` before the frames, and without it nothing more.
- A call clears the previous call's pictures. A Cartoon 3D video is sent to `cartoon_still`. A missing
  job file names the step that writes it. A symlinked `preview/` or job file is refused before anything is written.
- `preview/record.json` holds the hash of the scene-config and timeline looked at, `ok` or `unavailable`.
  A rewritten config or timeline has not been looked at. A call refused for its arguments records
  nothing, and a record that is damaged, wrong or a symlink is no look.
- `submit_render` returns `preview_not_taken` for a video nobody looked at, queues it after a look
  or an `unavailable` record, and asks nothing of a Cartoon 3D video.
- A renderer that refuses the folder is named as older than the tool, so an upgrade that is half done
  does not look like a broken scene.

Trap: the folder, the PNG names and the props are what the stills server's path check and the
Composition expect. Change one and the other side refuses or draws a different frame from the render.

### `test_frame_judge.py`

Covers `mcp/frame_judge.py`, the three judge tools and the judge check in `submit_render`
([`judge_frames`](../06-mcp-server.md#judge_frames)). The still drawing is a stub.

- The frames are the opening, one late in each sentence, the middle of each insert and custom scene,
  and the last, thinned to twelve with both ends kept.
- A sentence's or an insert's frame that falls on a word's first frames, where its caption is fading
  in, is taken just after them, and stays where it is when the sentence ends first. The judges' prompt
  says a caption caught fading in is not a defect. A judge shown a caption on its first frame calls
  it unreadable and fails a sound video.
- Two agreeing judges pass the video. Identical answers are not a second judge. A split goes to a
  third whose answer decides. A defect fails a frame that shows its sentence. Malformed answers are
  refused. An agent with no subagents records one answer, and the summary says so.
- Any change to the config, timeline or a scene source after the verdict needs a new one, and a
  judge cannot record for the stills of an older video.
- A video changed after a judge failed a frame, with the round undecided (one judge, or a split), is
  counted as a failed round with that judge's findings, and three such rounds reach the limit. A
  change after a judge who failed nothing, or before any judge answered, counts nothing.
- The third failed round hands the video over: `submit_render` queues it, records `handed_over` and
  comments with the open findings. Stills that cannot be drawn pass. A refused request records
  nothing. An unreadable config is no way past the judges.
- `submit_render` refuses a video the judges have not passed, and names the findings of a failed
  verdict. A 3D world video is sent to its beat gate. The prompt carries each insert's look.
- The judges also answer for the video as a whole. The prompt always asks the `narration` question
  and asks the `idea` question only with a Freestyle video's idea, which it quotes. The record keeps
  the questions and the idea, and another idea, or none, starts a new round. A `video` block with a
  missing, extra or non-boolean key, a blank `why`, or a false answer with no `fix` is refused and
  stores nothing. An `idea` answer with no idea on record is tolerated and decides nothing, and a
  record from before the questions asks for none and still gets a verdict.
- Each whole-video question is decided like a frame: two judges who agree decide it, a split goes to a
  third (one third judge for a split frame and a split question together), and a judge who judged
  alone decides it too. A failed question fails the video, is listed beside the failed frames, and
  appears in the summary and in the refusal `submit_render` gives. A change after a judge failed
  one counts as a failed round, and the third such round hands the video over with the findings.
- `submit_render` and `judge_frames` give the judges the idea of a Freestyle video that has one and
  nobody else's: not a style a person chose, a mixed-scenes video or a Freestyle video with no idea
  yet. A Freestyle video's look is Freestyle's review, and a mixed-scenes video's the generic one.
- The judges of a video filmed in 3D are told of its five defects under `clean`, and no other video's judges
  are. A verdict given before the video was 3D is judged again without a round charged. An empty stretch fails a
  3D video whose frames all pass, is listed after the judges' findings and the still stretches, and counts as a
  failed round when the author changes the video on reading it. The flag reaches the strip's measure.
- A frame that plays differently from the frame drawn alone fails a 3D video whose frames all pass, is listed
  last, and counts as a failed round when the author changes the video on reading it. Scenes that could not be
  compared are told to the author and hold nothing back. The stills of a 3D video
  are asked for as the video plays them, and a 2D video's are not.
- A still picture ([`test_stillness.py`](#test_stillnesspy), a stub here) fails a round whose frames all
  pass, is listed beside the judges' findings, and is told to the author on the first call. Three such
  rounds hand the video over, also when the author changes it at once each time, and judges still look
  at the last version. An unmeasured picture is reported and holds nothing back, and a verdict from
  before the check stands.

Trap: a verdict that survived an edit would queue a fix, or a regression, unjudged, and a video the
judges keep failing must reach a person instead of stalling.

Trap: the judges' answers are about one idea. A video judged with another idea, or with none, must
need a new round, or a verdict about a different video would queue this one.

### `test_stillness.py`

Covers `mcp/stillness.py` and its engine `renderer/remotion/motion-tools/stillness.py`
([The stillness check](../11-rendering-and-review.md#the-stillness-check)). The strip's drawing is a stub.

- A stretch fails once the samples prove it lasted 4 seconds, and an opening once they prove 3 with
  nothing new. A card that lands in the first half second and then stands is an opening with nothing
  new. Overlapping stretches are reported once.
- A finding names the seconds and the words spoken meanwhile, and the fix line rules out scenery and
  camera moves that show nothing new.
- Two percent of the pixels is the line between the same picture and another. A slow move that adds up
  is change, a small loop is not.
- The strip is drawn from a copy of the config with captions off, without the watermark, with the
  mascot, and its folder is removed.
- A failed or slow drawing, a missing picture and a busy video all end as `unavailable` and release the
  video's lock. A link in the folder's place is not followed.
- Near black is counted by luminance, so a navy that reads as black counts and a dim colour does not. A quarter
  of the frame black for two seconds is an empty stretch, one lit picture ends a stretch, and a stretch is named
  with its seconds, its share and the words. Only a video filmed in 3D is measured, and an engine that gives no
  shares finds nothing.
- The engine gives, for each picture in the strip's `alone/`, the share that differs from the strip's picture of
  that frame, and skips what is no picture or lies past the strip. One frame of every scene is named, the strip's
  picture nearest two thirds through it and never the scene's first frame, a scene too short for one gives none,
  and many scenes are sampled across the video. A finding names the second, the frame, the words and the share, and its fix line names the cause seen in
  a finished video. Only a video filmed in 3D has frames drawn alone. An engine or a renderer that draws none or
  fewer finds nothing in them, and the record says how many scenes were not compared. A 3D video's strip is drawn
  once more when the drawing command fails, a 2D video's is not, and neither is a strip that was not measured for
  another reason.

Needs: numpy for the engine's tests, and ffmpeg for the one that reads real pictures. Each skips without.

Trap: an exception out of this check would stop `judge_frames`, and with it every video on an install
whose renderer cannot draw the strip.

### `test_cartoon_scene.py`

Covers `_validate_cartoon_scene`, the shape of a Cartoon 3D scene config in `write_scene_config`
([Cartoon 3D](../10-scene-authoring.md#cartoon-3d)).

- A config with no Cartoon 3D scene is not looked at.
- A second scene, an installed scene, a `src` that is not this video's `CartoonShort`, a late
  start, a short span and beats that leave a gap are each refused with a reason.

## Mascots

### `test_mascot_tools.py`

Covers `get_mascot_job`, `render_mascot_sheets` and `submit_mascot`
([Mascot authoring](../06-mcp-server.md#mascot-authoring)). The sheet renderer is replaced by a
function that writes a real PNG.

- Rendering and submitting work only while the mascot is `BUILDING`.
- `get_mascot_job` hands over, as previous code, the version the person last reviewed.
- Submitting needs all three sheets for the current code, and a change request does not touch the
  approved version.
- A status change or an archive that commits after a tool's check wins: nothing is stored or
  rendered.

Trap: the render cap is checked before anything runs and counts a render that failed, or an agent
could loop on a broken script. Changed code deletes the sheets rendered from the old code, or a
person would review pictures of code that was not submitted.

### `test_mascot_video.py`

Covers a mascot on a video: `create_video`, `update_video`, `set_video_status`, `upsert_project`,
`write_scene_config`, `validate_job`, `submit_render` and the audit's mascot warning
([Mascots](../10-scene-authoring.md#mascots)).

- A new video gets the default mascot only while a GPU works, and none on a Cartoon 3D or Under the
  Hood video.
- The pick is frozen after the topic stage, needs a working GPU when it changes, is refused on an
  Under the Hood video, and is cleared by a switch to `cartoon_3d` or `under_the_hood` in the same
  write.
- Topic approval is refused for a withdrawn mascot and for a Cartoon 3D video that holds one (a video
  with no style that resolved to Cartoon 3D counts too), including when the other write commits between the check and the `UPDATE`.
- Invalid cues are refused with their reasons and nothing written. The mascot version is fixed by
  the first config write and kept by a revision.
- `validate_job` and `submit_render` refuse a mascot video with no cues.

Trap: `update_video` does not let a video with no style settle on `cartoon_3d` while a mascot is
chosen. That pair leaves no scene kind `write_scene_config` accepts, so the video could not move. A test also
compares `write_scene_config`'s description with the shared cue rules, so the agent does not learn
the allowed values from refusals.

### `test_mascot_sheets.py`

Covers `mcp/mascot_sheets.py::render_sheet`, the subprocess around the sheet renderer, with a fake
`node` on `PATH`.

- A non-zero exit carries the stderr tail, and exit 0 with no picture is a failure.
- A picture left by an earlier render does not pass for a new one.

Trap: a timeout kills the whole process group. A plain `subprocess.run(timeout=…)` would leave
Chromium running.

## The server

### `test_tool_call_logging.py`

Covers the FastMCP middleware that writes one record for each tool call
([Tool-call records](../16-infrastructure.md#tool-call-records)).

- Argument values are dropped. `video_id` and `profile_id` pass through by allowlist.
- The level follows the cause, which a call site reports through `_provider_failed`. There is one
  record per call, and a raised exception still reaches the agent.
- Credentials are removed in the record itself, before the text is cut to length, for a stored
  key and for one supplied through the environment.
- A provider failure's details go in the record's message, because the dashboard's Logs page shows
  the message alone.

Trap: a tool that returns `{"error": …}` must not log as a success. The reader of the returned
error is tested against real `ToolResult` objects from a throwaway FastMCP server, because FastMCP
wraps the tool's dict and a guessed shape would read every failure as a success.

### `test_log_retention.py`

Covers `server.py::_log_retention_days`, which reads `log_retention_days` before the server
starts.

- A missing database, a missing table or row, a value `int()` rejects and an out-of-range value
  each fall back to the default.
- The bounds and the default equal `pipeline.py`'s, read from that file's source.

Trap: this read runs before `mcp.run()`, so an exception here stops the server before it can
answer `/health`. A new install has no database when the container first starts.

### `test_mcp_auth.py`

Covers the bearer token on `/mcp`, on the ASGI app the entry point serves
([Authentication](../16-infrastructure.md#authentication)).

- A missing, wrong, non-Bearer or extended token gets `401`, and `/health` stays open for the
  Compose healthcheck.
- Importing the module needs no secret. The entry point reads the token before `mcp.run`, so a
  missing file stops the server.

Trap: a `401` must not advertise OAuth: a bare `WWW-Authenticate: Bearer` and no
`/.well-known/oauth-*` routes. A client that finds OAuth discovery starts a browser login, which
an unattended agent run cannot finish.

### `test_health_route.py`

Covers `GET /health`, the readiness probe of the `tubematic-mcp` container
([Readiness](../06-mcp-server.md#readiness)).

- The route answers at the server root with the Flask API's body, and `/mcp/health` does not
  exist.
- The handler does not touch the database.

Trap: the tests build the ASGI app with the entry point's `path="/mcp"`. A FastMCP change that
moved custom routes under that path would leave the container unhealthy and stop onboarding's
renderer step.

### `test_api_keys.py`

Covers how the server reads provider keys
([How credentials are stored](../04-settings.md#how-credentials-are-stored)).

- A key comes from the settings table on each call, and the settings row wins over the
  environment.
- The environment is the fallback when the row is missing or blank, which keeps the test stack
  working.

Trap: one test asserts that no key is held in a module-level constant. Such a constant would
bring back the restart after a key change, and no other test would fail.

### `test_removed_tools.py`

Covers the tools an agent must not have: the GIF tool
([No agent-authored Python](../06-mcp-server.md#no-agent-authored-python)) and the style picker,
whose job a person's choice and a Freestyle video's idea now do.

- `write_gif_script` is absent from the tool list an agent sees.
- `choose_visual_style` is absent from the tool list and from `server`, and `record_video_idea` is
  offered, takes `video_id` and `idea` alone, and says in its description that it is for Freestyle.
- Nothing under `mcp/` imports the GIF toolkit, `numpy` or `imageio`. `requirements.txt` keeps
  `pillow`, and lists `numpy` for the Cartoon 3D soundtrack engine alone.
