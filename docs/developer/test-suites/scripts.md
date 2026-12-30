# `scripts/tests`

Covers the host scripts in `scripts/`: the poller (`poll.py`), the agent adapters, the operations
scripts (`service.py`, `status.py`, `uninstall.py`, `collect_diagnostics.py`), the release tooling
and the remote-renderer script. It also checks files that no local test run executes: the GitHub
Actions workflows, the two Kasm Workspace images and the agent skills. The suite needs `pytest`,
PyYAML, `git` and the packages in `scripts/requirements.txt`.

```bash
python -m pytest scripts/tests
```

Run each suite in its own pytest invocation. [`README.md`](README.md) lists the suites that fail to
collect together.

`conftest.py` points `TUBEMATIC_SECRETS_DIR` and the poller's heartbeat, session registry and session
output files at a temporary directory, and creates the service tokens there. No test reads or writes
the state under your home directory.

## The poller

### `test_poll_main.py`

Covers `poll.py::main`: what each of [the four lanes](../13-the-poller.md#the-four-lanes) starts in
one pass.

- The pause gate, the pipeline lane and the two [research caps](../13-the-poller.md#research-caps)
  (`research_pending_cap` and `max_research_runs_per_day`), each tested on its own.
- The script-profile lane and the mascot lane run beside the other two and still run while the
  pipeline is paused. An item whose attempt cannot be recorded starts nothing, and an item that has
  used its attempts falls through to the next.
- A mascot runs on its pinned agent, model and effort, or on the defaults, one mascot per pass. A
  mascot pinned to an agent that is gone is skipped and records no attempt.
- Research runs on the agent, model and effort the `research_agent_*` settings name. Blank settings
  give the default agent as before, an agent alone takes its first model and its own effort, and an
  effort alone applies to the default agent. A named agent that is uninstalled or unknown falls
  back to the default agent and its model and keeps the effort, a model the agent dropped falls
  back to its first, and the profile lane keeps the default agent whatever research names.
- The user preferences reach every prompt, an idle pass reads no settings, a dry run records nothing
  and starts nothing, and an install with no agent stops before the profile and research lanes.

Trap: The poller records a research run before the agent starts, and `_record_research_run` fails
closed: it starts no research when the record request fails. A count taken when a run finishes never
advances for a run that dies, so research would start again on every pass.

### `test_poll_supervisor.py`

Covers the loop in `poll.py`: session slots, the progress verdict, the scene-work claim wait,
timeouts and orphan adoption.

- The pipeline lane never runs more than `max_concurrent_agent_sessions`, fills oldest first and
  never dispatches a video that is already in flight. Research runs beside a full lane, once per
  poller process. With no active research mode it starts nothing and records no run.
- A pause starts nothing new and lets running sessions finish. The poller exits once idle.
- The verdict comes from the API
  ([Success is read from the database](../13-the-poller.md#success-is-read-from-the-database)). A
  changed status is progress whatever the exit code. No progress is a warning on exit 0 and an error
  otherwise. A stuck flag is an error that names **Retry agent**. A replayed outcome is logged and
  not scored again.
- A session past its deadline is killed with its children, including a child that ignores `SIGTERM`,
  and a timed-out run is not retried.
- A session stays registered until it is scored. A live orphan is adopted, holds its video and is
  scored when it exits. A finished session that was never recorded is recorded by the next poller
  under its original run id. A reused pid is not taken for an orphan, and a stale heartbeat is
  logged and kills nothing ([Timeouts and orphans](../13-the-poller.md#timeouts-and-orphans)).
- The claim wait and its statuses equal `SCENE_CLAIM_TTL_SECS` and `_CLAIM_STATUSES` in
  `mcp/server.py`, compared as source text because `poll.py` cannot import the server.

Trap: The timeout and adoption tests start real processes and threads. A mocked `Popen` cannot show
that `killpg` reached a grandchild, so replacing them with mocks removes the coverage of the kill
path.

Needs: real child processes. The stub API becomes unreachable after a few hundred passes, so a loop
that never ends fails the test and does not hang the suite.

### `test_workable_videos.py`

Covers the `GET /videos/workable` fetch and the per-video dispatch in `poll.py`, called through the
real functions.

- Each workable video gets its own session under its own agent, model and effort. A blank value
  falls back to the agent's default.
- A video pinned to an archived or unknown agent is skipped with an error in the log. An install
  with no active agent logs that and starts nothing. An unreachable `/agents` exits 1 and is told
  apart from an empty list.
- Each session is tagged with its one video and the status it started at, which is the stage its
  cost is recorded under.

Trap: An unreachable `/videos/workable` starts no session. A fallback prompt that covers every
workable video would let one session work videos assigned to other agents. The tests call the real
functions because a copy of the dispatch rule kept in the test file cannot fail when the code does.

### `test_invoke_agent.py`

Covers `poll.py::invoke_agent`: the argv for each agent, the fallback when a CLI rejects the model or
the effort ([Rejected model or effort](../13-the-poller.md#rejected-model-or-effort)), usage
reporting and what reaches the log.

- The agent row's id picks the adapter that builds the argv. A model that would corrupt the argv and
  an unknown effort level are dropped before the run. A missing binary, an agent with no adapter and
  a dry run start no process.
- A rejected model is read from the output whatever the exit code, and the run repeats once without
  it. A rejected effort is dropped before the model. No invocation runs more than three processes.
  OpenCode retries without the variant and keeps the model.
- Every run posts its parsed usage to `/usage/agent-session`. A retry posts too, since it is a second
  billed session. A run whose model was rejected and a dry run post nothing. A failed POST, or a
  `200` that recorded fewer events than were sent, logs the full payload.
- The log entry is the adapter's summary and stderr is logged by its tail. A model rejection printed
  past the log cap still triggers the retry.

Trap: The effort marker is matched against the CLI's own error output and never against the agent's
message. A session that discusses the flag would otherwise lose its effort on a retry. The agent's
stdin is closed, because Codex appends piped stdin to the prompt and an inherited stdin can hang an
unattended run.

### `test_poll_prompt.py`

Covers `build_research_prompt`, `build_pipeline_prompt` and `build_mascot_prompt` in `poll.py`.

- The research prompt names a mining target only when mining is active. It tells the agent to
  deduplicate with `list_project_topics` and to skip a paused or expired domain.
- The research prompt names the three angle arguments of `create_video`, says a subject with no
  angle is not proposed, and asks for a summary of every candidate dropped. The prompt ships with
  the install, so it says this even when a deployed skill is a version behind.
- The pipeline prompt names one video and where its stage ends, for every workable status. A
  cross-copy check keeps the stage table equal to the API's `WORKABLE_STATUSES`, since a status with
  no stage would never be dispatched.
- The pipeline prompt forbids researching new topics and then says that finding the angle of the
  video's own topic is something else, since a scripting session reads the topic-research skill's
  rules to fill a missing angle. It says so at `TOPIC_APPROVED` and `REVISION_REQUESTED` only.
- The mascot prompt names the builder skill, the mascot and the three build tools, and tells the
  agent not to advance any video.
- The user preferences block names the stage of the run, limits itself to that stage and says it
  cannot override a checkpoint ([User preferences](../07-agent-layer.md#user-preferences)). Empty
  preferences leave every prompt byte-identical.

Trap: The pipeline prompt forbids looking for other work, and it must still allow
`get_pipeline_status`, because the skills read the pronunciation lexicon and the voice roster from
that tool. A revision is told not to stop at `VOICE_READY`, where the scene-work claim would refuse
the next session. A pronunciation revision is told, in the prompt and in the operator skill's row,
to end at `VOICING` without voicing again.

### `test_bootstrap_args.py`

Covers the poller's command line and log directory ([The cron entry](../13-the-poller.md#the-cron-entry)).

- `poll.LOG_DIR` is the fixed `~/.tubematic-agent/logs`, because logging starts before the first HTTP
  call.
- A crontab that still passes `--agent-run-path` or `--agent-binary` gets a warning that names
  `--step cron`, and the run continues.
- Each prompt names its one video and gives the absolute path of `poll.log`.

Trap: An agent's working directory is its own workspace. A relative `./logs/poll.log` in a prompt
points nowhere for any agent whose workspace is not the poller's log directory.

### `test_poll_api_auth.py`

Covers the API token `poll.py` sends.

- One opener adds `Authorization: Bearer` to requests for `RENDERER_URL` and to no other URL.
- `main()` exits non-zero before it does anything when there is no token.

Trap: The token file is read on each request, because a running poller outlives
`onboard.py --rotate-tokens`. A cached token would be refused until the poller restarts.

### `test_poll_lock.py`

Covers `poll.py::LOCKFILE` ([Lock and heartbeat](../13-the-poller.md#lock-and-heartbeat)).

- The lock sits beside the poller's logs under the agent home and outside `/tmp`, so every poller
  that shares a home directory shares one lock.
- A finished run leaves the file in place.

Trap: Deleting a file that is held with `flock` lets two pollers each lock a different inode.
Cleanup code that removes the lock file allows two pollers to run at once.

### `test_poll_disk_snapshot.py`

Covers the poller's disk-usage measurement ([Disk usage](../13-the-poller.md#disk-usage)).

- The measurement starts before the pass, so a paused pipeline or an unreachable API still gets a
  fresh figure.
- It runs detached (`start_new_session`), at most once an hour per poller, and never on a dry run.
- A failure to start it is logged once and does not cost the pass.

Needs: nothing outside the test. `conftest.py` replaces `poll._refresh_disk_snapshot` with a no-op for
every other poller test, because the real function runs Docker and writes into `~/.tubematic-data`.

### `test_poll_json_logging.py`

Covers the poller's `poll.<date>.jsonl` log file.

- `poll.py` has no database access, and a test reads its source to keep it that way. The log
  retention setting arrives over HTTP and falls back to the default when the API is unreachable or
  the value is out of range.
- The JSONL file is written beside `poll.log`, and `poll.log` stays.
- An unwritable shared log directory leaves `poll.log` working.

Trap: `setup_json_logging` returns `None` without an error when the directory is unwritable, so the
poller must report it. The `poll.log` warning names the directory and the `chown` fix. Without the
warning, a root-owned `~/.tubematic-data/logs` drops every poller entry from the dashboard's Logs
page and nothing says why.

## Agent adapters and skills

### `test_agent_adapters.py`

Covers `scripts/agent_adapters.py`. The CLI behaviour behind each rule is in the
[Agent CLI Reference](../22-agent-cli-reference.md).

- Each argv is compared whole: the unattended run, the login check, the model probe and the MCP
  registration, for Claude Code, Codex and OpenCode.
- Claude Code: a bad `--effort` value (exit 0, a warning, the work done) does not count as a
  rejection, since a retry would be a second billed session for nothing.
- Codex: `--` precedes the prompt, and every argv carries `--skip-git-repo-check` and
  `approvals_reviewer="auto_review"` and no `dangerously` bypass flag. `"Logged in"` is a prefix test,
  so `"Not logged in"` cannot match. The model matcher covers the wording of both auth modes and
  ignores the "metadata not found" warning, which Codex prints for models the API accepts.
- OpenCode: the effort appears only as a `#variant` suffix on a model, and `--auto` is on every
  argv. `logged_in` reads the output, since `opencode auth list` exits 0 when logged out. `Variant
  unavailable` is told apart from `Model unavailable`, which lets the retry keep the model.
  `mcp_remove_argv` returns `None`, because OpenCode has no `mcp remove` command. A model slug with a
  vendor segment is suggested.
- OpenCode's config: the document name is resolved between `opencode.json` and `opencode.jsonc` in
  the order the CLI uses. The JSONC parser keeps a `//` inside a URL. Removing the server entry
  keeps the comments and refuses a malformed document. The permission rules deny edit, write, shell
  and `.env` reads, and allow `.env.example`, `webfetch`, `websearch` and the `tubematic_*` tools.
  Code Mode is off on the server entry.
- The usage parsers and `summarize_output` are checked against trimmed copies of real CLI output.
  Codex's parser splits cached input out of `input_tokens`, because OpenAI counts it inside.
  Codex and OpenCode print their errors on stdout in JSON mode, so their effort matchers read the
  stream's error events and ignore the same phrase in the agent's message.
- No MCP registration carries the token. Claude Code's entry names a `headersHelper`, OpenCode's
  header is a `{file:}` reference, and Codex's `http_headers_helper` is a line edit inside
  `[mcp_servers.tubematic]` that keeps the rest of `config.toml`.
- Checks over the whole registry: every adapter offers the same effort levels, `HAS_COMMANDS` matches
  the files on disk, every agent with commands ships the same set, no command names another agent's
  CLI or a tool its own install denies, and every call that resolves a config root accepts
  `respect_override=False`.

Trap: The Claude CLI treats an unrecognised subcommand as a prompt, so a malformed login check or
probe becomes a billed model call. Without `approvals_reviewer="auto_review"`, `codex exec` refuses
every MCP tool call and still exits 0. OpenCode's rules allow what the pipeline needs because a
global config that denies `webfetch` or `tubematic_*` would otherwise win, and each run would do
nothing and exit 0.

### `test_mcp_auth_header.py`

Covers `scripts/mcp_auth_header.py`, the helper Claude Code and Codex run on each MCP connection,
run as a real subprocess.

- It prints one JSON object that carries `Authorization: Bearer <mcp_token>`.
- With no token it exits non-zero and prints nothing on stdout, so the CLI sends no header and the
  server's `401` is the visible failure.
- It never reads the API token, which is a different credential.

### `test_voicing_authorization.py`

Covers the wording that lets an unattended agent voice a video in `VOICING`: the operator skill,
`build_pipeline_prompt` and the `generate_voice` docstring.

- The skill's `VOICING` row, its row for voicing again after a pronunciation fix, the pipeline prompt
  and the docstring each say the voicing is already authorized. Each names both the spend and the
  sending of the script to ElevenLabs.
- The `SCRIPT_READY` checkpoint stays, limited to moving a video into `VOICING`.
- The skill's `generate_voice` error row does not set the status again.

Trap: `VOICING` is a workable status, so an agent that asks for approval there is dispatched and
refuses again on every pass, and the video never moves. Naming only the spend, or only the
disclosure, leaves the other as a reason to refuse. Setting the status again on an error rewrites
`updated_at`, the clock [the stalled-voicing check](../12-the-worker.md#the-stalled-voicing-check)
measures.

### `test_troubleshooting_skill.py`

Covers the files of [the troubleshooting skill](../07-agent-layer.md#the-troubleshooting-skill).

- The skill is explicit-only on all three CLIs: `disable-model-invocation` and `opencode/autoinvoke`
  in the frontmatter, and `agents/openai.yaml` for Codex. No scheduled prompt names it.
- It never tells the agent to query the database, read a token or file the issue.
- It reads the redacted report and no raw log: not `poll.log`, not container output.

Trap: Losing one of the three switches breaks nothing visible, because the skill still works when
you ask for it. A skill that reads a raw log sends stored keys to the agent's model provider.

### `test_mascot_builder_skill.py`

Covers the files of the mascot builder skill.

- The skill is not explicit-only on any CLI, because [the mascot lane](../13-the-poller.md#mascots)
  invokes it by name in an unattended run.
- It names the three MCP tools of the build loop, and the poller's mascot prompt names the skill.
- Its guide keeps three rules: each face record carries `bx`, randomness is seeded through
  `boilSeed` and never `Math.random()`, and the mascot has no talking mouth.

Trap: A face record without `bx` turns every blush into `NaN` with no error.

## Operations scripts

### `test_service.py`

Covers `scripts/service.py`: `start`, `stop`, `restart`, `status` and `logs`.

- `start` creates the data directories, reconciles the volumes and creates any missing service
  token before `up`. `restart` is `stop` then `start`.
- `stop` and `restart` refuse while a render is in flight, the same gate `upgrade.py` uses, and
  `--force` overrides it. Restarting the dashboard alone is not gated.
- `status` prints the shared report, and `logs` hands the terminal to `docker compose logs`. Bad
  commands, unknown services and unknown options are refused before the venv bootstrap runs.

Trap: When a Docker volume has to be re-pointed, the reconcile runs `docker compose down` on every
container. A plain `start` and a dashboard-only restart are then gated too, and are refused before
anything stops, so a refusal never leaves the dashboard stopped.

### `test_status_format.py`

Covers `status.py::_local_date`.

- A UTC timestamp prints as the host's local calendar day, and an unparseable value falls back to
  its first ten characters.

### `test_status_spend.py`

Covers the spend summary in `status.py`, read from the usage ledger.

- Unpriced calls are named and are not counted as `$0`, ElevenLabs is shown in credits, and the
  API-list-price caveat is printed.
- A database that has not been migrated prints that there is no usage ledger yet and does not
  raise.

### `test_mcp_url.py`

Covers `config.py::_mcp_base`, which turns `MCP_URL` into the server root.

- A trailing `/mcp` is stripped as a whole path segment, so `/mcpx` is left alone and a
  reverse-proxy path prefix survives.

Trap: `status.py` probes `{MCP_URL}/health`, and the server serves that route beside `/mcp`. The
endpoint form (ending in `/mcp`) is the one `claude mcp add` takes, so without the strip a healthy MCP
container is reported unreachable.

### `test_clear_db_wipe.py`

Covers the "Wipe all videos" action of `clear_db.py`.

- The wipe clears the spend ledger when there are no videos. That state is ordinary: research that
  filed nothing, voice previews and videos deleted one at a time all leave spend with no video.
- An empty database has nothing to wipe.

### `test_uninstall_config.py`

Covers `uninstall.py`: the install-config read, the agent sweeps, the scenes step and the data-root
step.

- The install scope and the agent workspace are read once, before anything is deleted, and the
  values survive the deletion of the database. `--force` never stops at the scope prompt.
- A kept data root names the GPU choice and the remote-renderers override in it, since a reinstall
  over it would hand the GPU to the new renderer and publish the render gateway's port again. It
  names the installed visual styles too, which a reinstall lists again, and an empty styles folder
  is pruned.
- The agent sweep goes through one adapter-keyed entry point. It removes each deployed and each
  retired skill, the commands and the MCP registration, sweeps a project-scope install from its
  workspace, and ignores a config-root override on every path. A config document that cannot be
  edited safely is left alone and the edit is reported. A skill Tubematic did not install is kept.
- The Claude command list covers every file in `agent_files/claude/commands/`.

Trap: The database is deleted in an early step, and later steps need the install scope and the
workspace path from it. Without the cached read, the agent step prompts under `--force` or skips a
project-level workspace. The sweep is keyed by adapter so that a new agent cannot ship without an
uninstall path.

### `test_collect_diagnostics.py`

Covers `scripts/collect_diagnostics.py`, whose report is meant to be pasted into a public issue.

- One fixture plants every secret and personal value the collector can read into all three log
  sources (structured logs, `poll.log`, container output), and the finished report is searched for
  each: secret settings, service tokens, the password hash, provider keys, auth headers, a cookie,
  an email, public addresses, the home path, user and host names, account, voice and domain ids, and
  a video's content.
- An opening the agent drafted and did not use is content too. It is in no script column, so it
  is read from the video's recorded openings.
- A topic's angle is content: a sentence about the video's subject that is in no other column.
- Ids become the same short hash wherever they appear, so lines about one account still match up.
  Content stays out unless you pass `--include-content`. Content under 12 characters is replaced as
  a whole word, and content under four characters is left.
- The collector refuses to write inside `~/.tubematic-data`, refuses an existing `report.md` and a
  symlink planted while the report is built (the file is opened with `O_EXCL`), writes modes 0700 and
  0600, and opens the database read-only.
- `--since` bounds `poll.log` and reaches its dated rotations. A non-positive `--lines` is refused,
  because `lines[-0:]` is the whole file.
- The GPU readout leaves out the GPU UUID, which identifies a physical card.

Trap: The residual scan fails closed. With the redactor broken in the test, nothing is written and
the surviving value is not printed. A line is cut to the length limit after redaction and the scan,
because a cut made first can leave a prefix of a secret that the stored value does not match.
Agent-authored comments stay in the report: the worker files render errors as agent comments, and
those errors are the evidence a report exists to carry.

## Release tooling

The scripts and workflows these files cover are described in [Releases](../18-releases.md).

### `test_release_clis.py`

Covers the command-line contract of `print_version.py`, `migrate_db.py` and `backup_db.py`: exit
codes and what goes to stdout and to stderr. The migration logic is covered in
[`tubematic_core/tests`](tubematic-core.md).

- `migrate_db.py` reports the backup path and exits 1 with the reason on stderr when a migration
  fails.
- `backup_db.py` prints the backup path and exits 1 when the database does not exist.

Trap: `migrate_db.py --allow-no-backup` skips the pre-migration backup, so it must print a warning.
The test asserts that the warning appears, since the flag would work the same without it.

### `test_update_price_snapshot.py`

Covers `update_price_snapshot.py`, the maintainer script that writes the model prices a new install
starts from.

- It applies the same source precedence as the runtime price sync: OpenRouter first, LiteLLM for a
  model OpenRouter lacks.
- It refuses to write when a model Tubematic can select is in neither feed.
- The committed `tubematic_core/prices_snapshot.json` covers every model in `KNOWN_MODELS`.

Trap: A model missing from the snapshot is unpriced on every new install.

### `test_gen_release_compose.py`

Covers `gen_release_compose.py::generate`, run against the real `docker-compose.yml`
([`gen_release_compose.py`](../18-releases.md#gen_release_composepy)).

- Every `build:` section becomes a pinned `ghcr.io/<owner>/tubematic-<role>:<version>` image, and so
  does every service that reuses the locally built image under its `tubematic-renderer-image` tag.
- Every published port is bound to `127.0.0.1`, and everything else passes through unchanged,
  `secrets:` blocks and the top-level `name:` included.
- The release renderer has no database mount and never holds the TLS key, and the gateway port is
  not published. The sandbox keeps `network_mode: none`, its read-only root, dropped capabilities and
  single spool mount in the release file.
- `check_version_is_tag_safe` and `invalid_version_chars` reject `+build` metadata, and `generate()`
  refuses such a version before it reads the compose file. A version goes into the image reference
  with no escaping.
- No healthcheck probes `localhost`. The servers bind IPv4, and the BusyBox `wget` in the dashboard
  image resolves `localhost` to IPv6 first and does not fall back.

Trap: The test reads the real compose file, because a fixture would not notice a topology change.
Services are matched by the shared image tag, so a new service that reuses the image is repointed
too.

Needs: PyYAML.

### `test_build_release_tarball.py`

Covers `build_release_tarball.py`, which builds the real `dist/tubematic-v<version>.tar.gz` from the
checkout ([The release tarball](../18-releases.md#the-release-tarball)).

- Every allowlisted path is present, and a missing one fails the build. The list includes
  `upgrade.py`, `scripts/service.py`, `onboard/stack.py`, `scripts/mcp_auth_header.py`,
  `scripts/collect_diagnostics.py`,
  `scripts/tubematic_remote_renderer.py`, `LICENSE`, and the public docs: `docs/README.md`,
  `docs/quickstart.md`, `docs/release-notes.md` and the `docs/user-guide/`, `docs/developer/` and
  `docs/images/` trees.
- Every excluded pattern is asserted absent on its own: the source trees, `.env`, `HANDOFF.md`,
  `.onboard-state.json`, `docs/superpowers` and both packages' `tests/`.
- The bundled `docker-compose.yml` is the generated release file. Building one commit twice gives
  byte-identical archives, and `CHECKSUMS.txt` covers every other file.
- No shipped file other than `.py` and `.sql` names an issue-tracker id.
- The dead-link guard reads every shipped file other than `.py`. Each relative link to a Markdown
  page or to an image is resolved against the linking file's own directory inside the archive, and
  its target must be in the archive. A link written inside a code span is skipped.
- The extracted tree imports the `onboard` modules and `tubematic_core.db` in a fresh subprocess, so
  a module the test session already imported cannot hide a file missing from the copy list.
- A `.pytest_cache` planted in every shipped tree does not fail the build. pytest writes one inside
  each suite directory and hides it from git, and the name is also forbidden.

Trap: The allowlist test proves presence only. The absence test and `_assert_no_forbidden_names`
exist because a later allowlist entry, such as a bare `docs/`, would bring `docs/superpowers/` in
behind it. Only part of `docs/` ships, so a link from a shipped page to an unshipped page or image
is dead for a reader who holds only the tarball.

Needs: PyYAML.

### `test_check_release.py`

Covers `check_release.py`, each check run against a real git repository built in `tmp_path`
([`check_release.py`](../18-releases.md#check_releasepy)).

- Each check fails on its own condition: a dirty tree, a version mismatch, a version that is not
  tag-safe, a duplicate migration number, a compose file that does not generate, a missing
  allowlisted path, and a forbidden name inside an allowlisted tree.
- The tag check has three cases. No such tag passes. A tag at `HEAD` passes, because the release
  workflow runs after its checkout has fetched the tag. A tag at another commit fails and names both
  SHAs.
- The migration check fails on a committed migration file that has changed, and ignores a new file
  that was never committed.
- Two checks warn and do not change the exit code: missing workflow files, and `HEAD` outside
  `release/X.Y.x`.
- An all-clear fixture drives `run_checks()` and `main()` end to end, and a run with two faults
  reports both.

Trap: The release-line check is a warning because the first release of a minor version runs before
the line exists, and CI checks out a detached tag with no branches. `check_version_format` is the
one check that refuses the development marker `develop`, so it is what stops a `vdevelop` tag.
`check_tarball_exclusions` runs the real builder against a scratch directory and keeps no second
copy of `_FORBIDDEN_NAMES`.

Needs: `git`. The tests create commits and tags for real, since a mocked git would only confirm the
test's own idea of git.

### `test_release.py`

Covers `release.py` ([`release.py`](../18-releases.md#releasepy)).

- A failing pre-flight check stops the run before `build_release_tarball.build()` is called. A build
  failure stops it after the checks pass. The `v`-prefixed version form is accepted.
- The all-clear path builds the tarball and prints the release-notes skeleton and the git tag, push
  and branch commands.

Trap: `release.py` prints the git commands and never runs them, because a script that tags and
pushes can publish a release nobody approved. The test runs against a real git repository and
asserts that no new tag and no new branch exist, which a mocked `subprocess` could miss.

### `test_release_notes.py`

Covers `release_notes.py`, which extracts one version's section from `docs/release-notes.md`, and
`release_line()`.

- The section comes back without its heading and ends at the next version heading or at a
  horizontal rule.
- Four failures are told apart: no section, a section that is still an unfilled skeleton, a
  prerelease whose base version is also absent, and an unreadable file.
- A prerelease with no section of its own gets its base version's notes, and its own section wins
  when it has one.
- The extractor runs against the repository's real page at the current `VERSION`. On the development
  branch it checks the page's newest section.
- `release_line()` groups patches onto one branch, ignores a prerelease suffix and refuses `develop`.

Trap: An unfilled skeleton counts as missing. A pasted skeleton looks like written notes, and the
release workflow would publish it as the Release body.

### `test_workflows.py`

Covers `.github/workflows/ci.yml`, `release.yml`, `docs-site.yml` and their composite actions. The
files are parsed with PyYAML and checked for structure, since GitHub Actions runs only on GitHub
([Continuous Integration](../18-releases.md#continuous-integration)).

- In every workflow, each `needs:` names a real job, and each third-party action is pinned to a
  version tag or a full SHA.
- `ci.yml`: the Python matrix equals the suite directories on disk, and the e2e job has no path to
  `pull_request`.
- No job in `ci.yml` or `release.yml` sets `continue-on-error`. That setting reports a failed job as
  a success to every job that needs it, so a red e2e run would let the release push its images and
  publish.
- `release.yml` triggers on `v*.*.*` tags only and reuses `ci.yml`. Both images are pushed under the
  bare version tag. The Release step sets `prerelease` from a `-` in the version, because the
  action's default would publish a release candidate that GitHub can list as Latest.
- The smoke test runs after the image push and before the Release job, walked through `needs:`
  transitively. It extracts the published tarball and uses no checkout. It creates every secret
  file `docker-compose.yml` mounts before `up`, because it skips onboarding and Compose refuses a
  service whose token file is missing. Its `curl` checks carry `--retry`, because a container can
  report healthy before its process has bound its port.
- The remote-renderer script is a Release asset named in `CHECKSUMS.txt`. The release owner is
  stamped into its `GITHUB_OWNER` before the tarball is built, so a fork's renderers do not pull
  upstream's image. The stamp step fails when it cannot stamp, and the asset must be byte-identical
  to the tarball's copy.
- The docs sync: nothing depends on `publish-docs`, and it skips a prerelease, whose line the site
  would list as the newest version. Each job that syncs names the `TubeMatic`
  environment and passes `TUBEMATIC_DOCS_TOKEN`. `docs-site.yml` runs on a `docs/` push to `develop` or
  a `release/*.*.x` line, or by hand. It labels a line with the newest stable release it contains
  and does not sync a line with no release.
- The Kasm registry sync: `publish-kasm-registry` gates nothing and skips a prerelease. Its action
  lists published Releases that are neither draft nor prerelease, fails on a `gh` error, and checks
  the workspace image with `docker manifest inspect` before it writes anything. No workflow calls
  `kasm_workspace/build.sh`.

Trap: If the Release job could run before the smoke test, a broken artifact would become a published
Release. An environment secret reads as an empty string in a job that does not name its
environment, which is why each syncing job declares it. A release line with no release yet would be
the highest line and become Latest on the docs site. The registry action fetches the entry without
writing a local tag, because `actions/checkout` leaves a lightweight tag and git refuses to fetch
the annotated tag onto it.

Needs: PyYAML, `bash` and `git`. Several steps (the token step, the owner stamp, the docs input and
labelling steps, the registry fetch) are run for real against scratch directories.

## The Kasm workspace and the remote renderer

### `test_kasm_workspaces.py`

Covers the two Kasm Workspace images, `kasm_workspace/` (published) and `kasm_workspace_testing/`,
which CI does not build ([the published workspace](../17-development.md#kasm_workspace-the-published-workspace)).

- In both images, the `dind` `/tmp` patch's `RUN` body is executed with `sh` against a fixture
  `custom_startup.sh`. With the anchor line it inserts one line before `supervisord`, and with the
  anchor changed it fails the build.
- Every hook and build script is mode `100755` in the git index and parses with `bash -n`.
- The published Dockerfile does not `COPY` the repository, and the image runs on UTC
  (`ENV TZ=Etc/UTC`).
- The registry entry (`registry/Tubematic/workspace.json`) has the schema 1.1 keys, `privileged`,
  `gpu_count: 0`, a version list that is newest first, and `allow_saving: false` on the version so a
  remembered pick does not pin an old one. The form's keys, mapping path, methods and regex equal
  the bootstrap's constants.

Trap: A skipped `/tmp` patch gives a blank-screen session that nobody sees until one is launched.
`COPY` keeps the file mode, and a hook without its exec bit looks the same as Kasm never calling it.
The published image carries no Tubematic source so that a release needs no rebuild.

Needs: `shellcheck` for one test, which skips without it.

### `test_kasm_workspace_bootstrap.py`

Covers `kasm_workspace/image/tubematic_bootstrap.py`, which the published workspace runs at launch.

- Every refusal downloads nothing: bad JSON, a missing key, a version that is not a plain `X.Y.Z`,
  an unknown method.
- On a relaunch, an empty profile installs, the same version is left alone, a different version is
  refused with a pointer to the upgrade, and Tubematic data with no readable install marker is
  refused.
- A release is checksum-verified before extraction. A mismatch, an unpublished version, an archive
  with a path outside `tubematic-v<version>/` and an existing target directory are each refused.
- A source install clones the version's tag and never the default branch.
- `GITHUB_REPO` equals `tubematic_core.version.GITHUB_REPO`, since the image cannot import it.

Trap: The fakes replace the module's `urllib.request.urlopen` and `subprocess.run`, so the functions
must look those names up at call time. A default argument bound at definition time lets the
"downloads nothing" tests pass without ever seeing the fake.

### `test_kasm_registry_sync.py`

Covers `kasm_workspace/sync_registry.py`, which `release.yml` runs to write the Tubematic entry into
the workspace registry
([Publishing the Kasm registry entry](../18-releases.md#publishing-the-kasm-registry-entry)).

- Versions sort numerically, newest first, so `2.0.10` comes before `2.0.9`. Tags and duplicates
  collapse to one version.
- A prerelease, or anything that is not `X.Y.Z`, is never offered. An empty list is refused and
  nothing is written.
- The written entry passes the checks `test_kasm_workspaces.py` applies to the in-repo entry, and
  nothing but the version list changes.

Trap: The launch form has no free-text field, so the written list is the set of versions a user can
install from it. A string sort or a listed prerelease is a defect no other check sees before a
session launches.

### `test_bean_explainer_skill.py`

Covers the `tubematic-bean-explainer` skill ([Bean Explainer](../10-scene-authoring.md#bean-explainer)).

- The skill is loadable by an unattended run (not explicit-only), its pack names it as the authoring
  skill, and the operator skill routes to it.
- The prop catalogue in `reference/contract.md` lists the pack's props and no others, each with its text
  limit and acts, and every pose, face, mark, accessory, tint, entrance, field and section colour.
- The limits the skill states are the ones `mcp/bean_explainer.py` enforces, the worked example
  passes the validator, and the uninstaller removes the skill.
- The skill teaches props of the agent's own within the validator's limits (count, box, text slot,
  acts, the whole-prop acts, the preview tool), and its worked custom prop, `example-prop-rocket.tsx`,
  passes the validator's source checks.

Trap: `reference/contract.md`'s catalogue is generated from the pack. A prop added to the library
and left out of that file is a prop no agent will use.

### `test_storybook_atlas_skill.py`

Covers the `tubematic-storybook-atlas` skill ([Storybook Atlas](../10-scene-authoring.md#storybook-atlas)).

- The skill is loadable by an unattended run, its pack names it as the authoring skill, and the
  operator skill routes to it.
- `reference/contract.md` lists the pack's props and no others, each with its box, states, acts and
  portal, every backdrop, every knob value and every coat. The skill names every backdrop, pose and
  event type.
- The limits the skill states are the ones `mcp/storybook_atlas.py` enforces, the worked example
  passes the validator, and the uninstaller removes the skill.
- The skill teaches props of the agent's own within the validator's limits, and its worked custom
  prop, `example-prop-moth.tsx`, passes the validator's source checks.

Trap: `reference/contract.md`'s tables are generated from the pack. A prop or backdrop added to the
library and left out of that file is one no agent will use.

### `test_under_the_hood_skill.py`

Covers the `tubematic-under-the-hood` skill ([Under the Hood](../10-scene-authoring.md#under-the-hood)).

- The skill is loadable by an unattended run (not explicit-only), its pack names it as the authoring
  skill, and the operator skill routes to it.
- The skill and `reference/contract.md` list every pose, event kind and tone in the pack, and state
  the limits `mcp/under_the_hood.py` enforces.
- The skill asks for square photographs with the no-text prompt recipe, checks each with
  `read_image`, and never calls `generate_character`.
- The worked example passes the validator and uses every kind of event, and the uninstaller removes
  the skill.

### `test_case_file_story_skill.py`

Covers the `tubematic-case-file-story` skill ([Case File Story](../10-scene-authoring.md#case-file-story)).

- The skill is loadable by an unattended run (not explicit-only), its pack names it as the authoring
  skill, and the operator skill routes to it.
- The skill and `reference/contract.md` list every accent, beat kind, meter kind and icon in the
  pack, and state the limits and fixed delays `mcp/case_file_story.py` enforces. The contract's
  number examples are the validator's own formatting.
- The skill teaches the two calls that keep the lead the same character (the lead sheet from the
  house lead, then stills from that sheet), tells the agent to leave the lead and the art style out
  of its prompts, forbids writing, logos, brands, real places, weapons and violence in a picture,
  and never calls `generate_character`. It leaves the captions to the style.
- The worked example passes the validator, carries no `subtitles`, and uses every kind of beat, a
  punch-in, a meter change, a panel and a hidden meter row. The uninstaller removes the skill.

Trap: an agent that skips the lead sheet, or leaves `reference` off a still, gets a different
character in each painting, and nothing after the paid call can repair that.

### `test_paper_diorama_skill.py`

Covers the `tubematic-paper-diorama` skill ([Paper Diorama](../10-scene-authoring.md#paper-diorama)).

- The skill is loadable by an unattended run (not explicit-only), its pack names it as the authoring
  skill, and the operator skill routes by `style.authoring_skill`.
- The skill and `reference/contract.md` list every room, slot, event and expression, and the contract
  also lists every level, scale, entrance, cut, accessory and colour. The limits and floors
  the skill states are the ones `mcp/paper_diorama.py` enforces.
- The skill tells the agent never to call `generate_image` or `generate_character`, to look at its own
  props with `render_paper_props`, and to hand inserts to the `tubematic-inserts` skill.
- The worked example is valid JSON with the one `PaperDiorama` scene and carries no `subtitles`.

### `test_editorial_collage_skill.py`

Covers the `tubematic-editorial-collage` skill ([Editorial Collage](../10-scene-authoring.md#editorial-collage)).

- The skill is loadable by an unattended run (not explicit-only), its pack names it as the authoring
  skill, and the operator skill routes by `style.authoring_skill`.
- The skill and its contract list every headline kind, hero kind and event, and the limits it states
  are the ones `mcp/editorial_collage.py` enforces.
- Every still is baked with `treat_image`, and the skill never pictures a named person.
- The skill hands inserts to the `tubematic-inserts` skill, its look step points at
  `preview_frames`, and its text keeps the docs' writing rules.
- The worked example is valid JSON with the one `EditorialCollage` scene and carries only its
  `emphasis` in `subtitles`.

### `test_storybook_reveal_skill.py`

Covers the `tubematic-storybook-reveal` skill ([Storybook Reveal](../10-scene-authoring.md#storybook-reveal)).

- The skill is loadable by an unattended run (not explicit-only), its pack names it as the authoring
  skill, and the operator skill routes by `style.authoring_skill`.
- The skill and its contract list every page turn, and the limits it states are the ones
  `mcp/storybook_reveal.py` enforces.
- The hero sheet is made once and every page is painted from it, and the skill never pictures a
  real or named person or a brand.
- The skill hands inserts to the `tubematic-inserts` skill, its look step points at
  `preview_frames`, and its text keeps the docs' writing rules.
- The worked example is valid JSON with the one `StorybookReveal` scene and three pictures.

### `test_puppet_history_skill.py`

Covers the `tubematic-puppet-history` skill ([Puppet History](../10-scene-authoring.md#puppet-history)).

- The skill is loadable by an unattended run (not explicit-only), its pack names it as the authoring
  skill, and the operator skill routes to it.
- `reference/contract.md` lists every catalogue the validator accepts, and no others.
- The limits the skill states are the ones `mcp/puppet_history.py` enforces.
- The skill keeps a real person unrecognisable (the house puppet in a generic costume with a name
  plate), keeps living people and leaders of regimes still in power off the plates, and keeps
  tragedy out of the gags, and the pack carries the same rules in its routing, script and review text.
- The worked example passes the validator, its worked prop, `example-prop-hourglass.tsx`, passes the
  source checks, and the uninstaller removes the skill.

Trap: skill text that lets a puppet look like a real person or a tragedy become a gag leads the
agent to a video the AI review rejects. The test pins the wording.

### `test_midcentury_howto_skill.py`

Covers the `tubematic-midcentury-howto` skill
([Mid-century How-To](../10-scene-authoring.md#mid-century-how-to)).

- The skill is loadable by an unattended run (not explicit-only), its pack names it as the authoring
  skill, and the operator skill routes to it.
- `reference/contract.md` lists the pack's objects and no others, each with its text limit and
  acts, and every catalogue the validator accepts.
- The limits the skill states are the ones `mcp/midcentury_howto.py` enforces.
- It names the tools it uses, `render_style_props` among them, never calls `generate_image`, and
  says the presenter never moves his mouth to talk.
- The reference files ship, the worked example passes the validator, and the uninstaller removes the
  skill.
- The skill teaches objects of the agent's own within the validator's limits, and its worked prop,
  `example-prop-alarm.tsx`, passes the validator's source checks.

Trap: a skill that teaches a limit the validator does not enforce gets the agent refused on every
video. Change a limit in `contract.ts`, run the sync script, and change the skill text with it.

### `test_gallery.py`

Covers `scripts/gallery.py` and the gallery repository skeleton in `scripts/gallery/repo/`.

- `scan` passes a good package, fails one the scan refuses or whose folder name differs from its id,
  fails a pointer that names a branch instead of a full commit, and (with `build`) fails a version
  that is not a safe file name, since it names the published archive.
- `build` writes the same archive bytes on every build, an index whose `sha256` is of that archive,
  and the previews; the official gallery's install from that site stages as reviewed and installs.
  It refuses to publish a package that fails its check.
- `build` also writes `index.html` from the same entries: a card per style with its own files by
  relative path, the same bytes on every build, "No styles yet" when empty, every field a submitter
  wrote escaped, and a homepage linked only when it is an https address. The publish workflow passes
  the repository, so the page links its submission guide.
- The page follows the maintainer's mockup: a search box over name, author, tagline and id, one wide
  card per style (preview, name and version, author, tagline, Renders on, License and ID, a
  **Download zip** button and the sha256 with a copy button), a **Submit a style** link, and a modal
  that plays the preview. The page opens on **External styles**; a **Pre-built styles** tab lists every
  pack in `visual_styles.PACKS` with the preview the dashboard plays (copied to `builtin/`), what it
  renders on, whether it is a whole video or scenes inside another style, and whether it needs an
  OpenAI key, with no download. Those stay out of `index.json`, which installs read. A pack with no
  preview fails the build. The tab bar scrolls sideways on a narrow phone, so no tab may reach below
  it: 1px of overflow there draws a vertical scrollbar on Windows. Its one script is the constant `gallery._PAGE_JS` with no submitter text in
  it, and a Content-Security-Policy allows only that script's and the stylesheet's hashes, so markup a
  submitter slipped past the escaping could never run.
- The page wears the dashboard's look: its colour tokens equal `dashboard/app/globals.css`'s (they
  are copied into `scripts/gallery.py`, since the page ships without the dashboard), with the same
  fonts and the dashboard's logo mark.
- The official gallery address is the one the skeleton's publish workflow builds for, and the
  skeleton's PR workflow calls `scan` and `render` on `ubuntu-24.04`, diffs against the event's base
  commit (a fork has no `origin/<base>`), refuses a changed path that is not a style id's folder or
  pointer, never expands a pull request's values inside a shell command, fails on a failed render,
  and both workflows take Tubematic from `.github/tubematic-release.sh`: the newest published
  release by version (drafts and prereleases skipped), or `develop` with no example render while that
  release predates 2.4.0. A release publishes no `latest` image tag, so a fixed tag would need a
  hand edit on every release. `render` names Chromium with
  `--browser-executable` and exits 3 for a 3D world style. The review checklist covers what the
  design asks a reviewer to check.
- `stage` copies each submission's package as plain files, fetches a pointer, reports one it cannot
  fetch, leaves symlinks out (the review uploads the folder as an artifact), renames a dot-file,
  `CLAUDE.md` or `AGENTS.md` to `*.submitted` (Claude Code loads a `CLAUDE.md` in any folder it
  reads), a dot-file also losing its dot (upload-artifact leaves hidden paths out), refuses two files that would stage under one name or a file staged where another needs a
  folder (one could hide the other), refuses an id submitted both as a folder and a pointer, and notes
  an id the pull request removed. Every command refuses a submission that is a symlink (to a folder, a
  file or nothing) or a stray file, so neither passes for a removal, refuses a `styles` folder that
  is itself a symlink, and refuses a pointer whose JSON is not an object by name. Both pull request
  workflows diff `-- styles`, which lists a `styles` entry replaced by a symlink (`styles/` does not).
- With `--authors`, `build` shows each style's GitHub login as its author, linked to the profile, and
  keeps the package's own name for a style with no login or one that is not a valid login.
  `style-authors.sh` (against a local API) takes the author of the merged pull request behind the
  commit that added a style, skipping unmerged ones and later updates, keeps the original submitter
  across a rename and the new one after a delete and re-add, and leaves out a style pushed without a
  pull request (a commit's linked account comes from an email anyone can write) or whose lookup fails. The publish workflow fetches the whole history, runs it before
  `build` and can read pull requests.
- The Claude review workflow runs only on `pull_request_target` `labeled` with the `claude-review`
  label, with no default permissions. Only `prepare` checks out the pull request's commit, and it has
  no secret; every checkout drops its credentials. The Claude job reads the repository and the pull
  request, runs in the `default` permission mode (the action's auto mode can let a call through that
  no rule allows) with `--tools` limited to `Read`, `Glob`, `Grep` and `Write` (`--allowedTools` only
  pre-approves) and `Bash`, the web tools and MCP tools refused, reads nothing outside the workspace
  (`/proc/self/environ` holds the token), loads no `CLAUDE.md` from the submission, and has one write
  approved, `Edit(./review.md)` (a write elsewhere could change an action that runs later in the job;
  a `Write(path)` rule matches nothing). `Edit` is never denied, since a deny beats that allow. A refusal from `stage` is recorded for the review, since
  Actions runs bash with `-e`. Its prompt names
  the checklist and calls the submission untrusted, and the next step withholds a review that quotes
  the token or a credential-shaped string. Only the pull request's checkout opts in to
  `allow-unsafe-pr-checkout` (checkout v7 refuses a fork's commit otherwise), and the changed files
  come from a three-dot diff, so a base that moved on since the fork adds nothing. `post` always runs, comments
  with `--body-file`, removes the label even when the comment fails, and checks nothing out. No `run` expands a `${{ }}` value.
- Opt-in (`TUBEMATIC_GALLERY_RENDER_IMAGE` set to a backend image): `render` makes a video of a scene
  style's example in that image.

Trap: an install trusts the index's checksum. A build that wrote different bytes each time would
publish an index whose checksums a reviewer never saw.

Trap: `pull_request_target` runs the review with the repository's secrets on a stranger's files.
Moving the pull request's checkout into the job that holds the token, or giving Claude `Bash`, lets
a submission run code next to that token.

### `test_create_style_skill.py`

Covers `agent_files/skills/tubematic-create-style/`, the style creation skill, its template, scripts
and command.

- The disclaimer is Step 0, comes before any command or tool, names the cost, scraping, a throwaway
  account, what never ships and who installs, and stops without a yes.
- No command in the skill installs anything, and it warns that `pip install agent-reach` installs a
  different project.
- Every tool it names exists. Downloads are capped at 12, one at a time, paced and untrusted, and a
  cookie store is never read. The sample's cost is said before `create_video`, and the person
  installs on the dashboard without giving the password.
- The template, with placeholder previews and the skill's `manifest.py`, passes the loader's check
  with a clean scan; its example config matches its schema; `manifest.py` writes what the loader
  expects and refuses a symlink; `zip_package.py`'s zip stages on another install.
- `reference/package-rules.md` names every allowed import and every scene API v1 export.
- It stages only a copy it just made: a missing package stops it before the old copy is staged.
- Every palette the template's schema allows is dark, since its captions are white with no
  background.
- The command starts the skill with its disclaimer, for both agents.
- The shot-change command runs at a log level that keeps `showinfo`'s lines, which are logged at
  info level: at `-v error` it prints no cuts.
- The package rules say how scenes join: a hard cut unless a scene asks for a crossfade (checked against
  `sceneChanges.ts`), and the `transitionToNext` setting that keeps a hard cut on an older install.

Trap: the skill runs on a person's machine with their accounts. The order (disclaimer, check, study,
build, stage, install, samples) is what keeps it from spending or downloading before they agreed.

### `test_no_conflict_markers.py`

Fails when any tracked text file holds a leftover merge-conflict marker (`<<<<<<< `, `>>>>>>> ` or
`||||||| ` at the start of a line, or a line that is only `=======`).

Trap: the docs checker reads names, links and wording, not structure, and the docs site publishes
`develop` on every push. An unresolved merge in a docs page once reached the public site with both
sides and the markers in it.

### `test_install_style_command.py`

Covers `/tubematic-install-style`, the agent command that stages an external style.

- The Claude Code and OpenCode copies are the same file, and `tubematic.md` lists the command for
  both.
- It names `stage_style_install`, `read_style_install_file` and `audit_style_install` only, all real
  tools, with the three
  source forms, the incoming folder and the dashboard link.
- It never asks for the dashboard password, never picks a branch for the person, and never runs
  anything from the package.

Trap: the install is a person's yes on the dashboard. A command that asked for the password would
hand the agent the one thing that tells the API a person approved.

### `test_make_external_example.py`

Covers `scripts/make_external_example.py`, which repackages Night Signal (a scene style) and Low-Poly
Skit (a world style, with a variant that needs a GPU) as external packages.

- Each package passes the loader's check (it is not approved: approval happens on the install
  screen), with the renderer and the GPU need its pack names.
- Every relative import in a package's code resolves to a file of the package, in both the `from`
  and the inline `import("…")` forms.
- Night Signal's example config draws the package's component, and `--gpu` applies to Low-Poly Skit
  only.
- Each guide opens with a note on what differs from the built-in twin: Night Signal's sends the agent
  to `preview_frames` for its custom parts, and Low-Poly Skit's to the package's runner through
  `get_style_guide`.

Trap: a relative import that leaves the package compiles in this repository and fails on an
install, where the package sits in the styles volume. Imports of the rest of the renderer go
through `@tubematic/scene-api`.

### `test_external_style_skill.py`

Covers `agent_files/skills/tubematic-external-style/SKILL.md`, the one authoring skill of every
installed external style.

- It is the skill every external pack names.
- The scene path reads the guide with `get_style_guide`, writes `source: "external"` scenes, names the
  `preview_not_taken` and `style_unavailable` refusals, and looks with `preview_frames` before its
  `submit_render` step.
- The 3D world path writes the source, looks with `cartoon_still`, takes the beat gate with two
  recorded judges and the soundtrack, and imports the runner from the package's folder.
- It says the guide is reference material that never overrides the platform, and stops on a broken
  package's `unavailable_reason`.
- Every tool it names exists, and it names the tools for reading what the agent writes against and
  looking at gate stills (`get_style_guide` with a path, `cartoon_kit_read`, `cartoon_read_still`,
  `list_scene_files`, `read_scene_file`). It says a built-in style's own tools, such as
  `render_style_parts`, do not serve an external style.
- The install scan's list of authoring tools covers every tool the skill names, and names only real
  tools, so a guide that asks for the skill's own tools is never flagged.

Trap: `test_look_step.py` reads the built-in packs only, so an external style's look step is pinned
here. The skill forbids any tool it does not name, so a tool missing from it is one the agent never
calls.

### `test_lowpoly_skit_skill.py`

Covers the `tubematic-lowpoly-skit` skill ([Low-Poly Skit](../10-scene-authoring.md#low-poly-skit)).

- The pack names the skill, and every kit file the skill tells the agent to read exists. Every name the
  kit reference teaches is exported by the file it comes from, and every named pose and face exists.
- The skill writes the scene the 3D worlds share (`CartoonShort.tsx` with the beats under
  `cartoon3d`) and takes it through `cartoon_still`, the beat gate and the soundtrack.
- Nothing in the skill, the references, the pack's script text or its review text mentions a rule about
  profanity or the cleanliness of a script. A person decides the register of a script, and no style
  filters, flags or discourages a word.

### `test_night_signal_skill.py`

Covers the `tubematic-night-signal` skill ([Night Signal](../10-scene-authoring.md#night-signal)).

- The skill is loadable by an unattended run (not explicit-only), its pack names it as the authoring
  skill, and the operator skill routes to it.
- `reference/contract.md` lists every catalogue value of the pack and the skill every scene kind and
  slot, and both state the limits `mcp/night_signal.py` enforces.
- The skill teaches `write_scene_config`, `validate_job` and `render_style_parts`, never calls
  `generate_image` or `generate_character`, leaves the captions to the style and has one place to look
  before submitting.
- The worked example passes the validator, and the uninstaller removes the skill.

### `test_flat_vector_science_skill.py`

Covers the `tubematic-flat-vector-science` skill
([Flat Vector Science](../10-scene-authoring.md#flat-vector-science)).

- The skill is loadable by an unattended run, its pack names it as the authoring skill, and the
  operator skill routes to it.
- The skill and `reference/contract.md` list every library prop and catalogue value, and state the
  limits `mcp/flat_vector_science.py` enforces.
- The skill teaches the drawing rules the source checks enforce for a prop of the agent's own (the
  allowed imports, no hooks, text or filters), leaves the captions to the style and has one place to
  look before submitting.
- The reference example and the example prop pass the validator, and the uninstaller removes the skill.

### `test_isometric_infographic_skill.py`

Covers the `tubematic-isometric-infographic` skill
([Isometric Infographic](../10-scene-authoring.md#isometric-infographic)).

- The skill is loadable by an unattended run, its pack names it as the authoring skill, and the
  operator skill routes to it.
- The skill and `reference/contract.md` list every catalogue value, and state the limits
  `mcp/isometric_infographic.py` enforces.
- The skill teaches the tools and leaves the captions to the style.
- The reference example passes the validator, and the uninstaller removes the skill.

### `test_video_idea_skill.py`

Covers the `tubematic-video-idea` and `tubematic-freestyle` skills
([Freestyle](../10-scene-authoring.md#freestyle)). A Freestyle video has no style: the agent writes the
video's idea, three pictures, with the first skill and draws every scene from it with the second.

- Both skills are loadable by an unattended run, and `FREESTYLE_SKILL` names the second.
- The idea skill has a section that says to look at no style, and names no style id or label.
- It names `record_video_idea` with its real arguments, the `idea_owed` flag that calls it, the three
  keys of an idea and the line limit, reads `domain.description`, and carries no ticket id.
- The operator runs the angle, the idea, the inserts, the formula and the script in that order at
  `TOPIC_APPROVED`, and hands a voiced Freestyle video to the Freestyle skill at `VOICE_READY`.
- Both skills are deployed, uninstalled and listed in the skills README. The retired
  `tubematic-style-routing` skill is on the retired lists of the uninstaller and the agent install, is
  shipped nowhere and is absent from the README.
- Nothing under `agent_files/` names a removed skill, tool or key (`tubematic-style-routing`,
  `tubematic-free-drawing`, `choose_visual_style`, `style_routing`).
- The Freestyle skill reads the video's `three_d` for [Allow 3D](../10-scene-authoring.md#allow-3d) and
  never sets it, draws in 2D when it is not allowed and does not wait for a GPU, and names no 3D style's skill
  or tool. Its plain import list holds no 3D library and no stage.
- With 3D allowed the skill makes the whole video a 3D one: it decides once for the video, puts what is flat
  into the place, plans a shot list, names the five signs of depth, and leaves 2D as a rare choice for the whole
  video that the hand-back explains. It sends the agent to `reference/3d.md` before planning, while looking and
  from its list of faults.
- The reference names the five signs and has a section for the place, the camera, light, materials, the lens,
  words, the stage and looking at the stills. Its example passes the source checks a Freestyle scene is held to,
  stands on the installed stage and is the only code example in the skill. It documents every prop of `Stage3D`,
  `KeyLight`, `Focus` and `Bloom` and every field of a camera key, read from the renderer's source.
- The reference says how to light the side the camera sees, expose for the subject and light a dark place, how to
  stage in depth with whole subjects, and where the caption band is. The lines that advised a key from behind, things
  side by side and darker colours are absent. Its example frames every key with `frameOn`, and the clear part it
  states is the one in the code.
- The reference says how to build a figure for its size or keep it small, how to fill the tall frame with no black
  void, and where the captions' foreground lies. It lists what a 3D video is checked for, and the test reads the
  numbers and the judges' wording from the code: the share and seconds of black, the defects, the warning.
- The reference says how a video plays differently from its stills (a thing set up once that does not survive
  the next frame's render, with the instanced mesh as the case), that a 3D video's stills are drawn as the video
  plays them, and that the round compares a frame of every scene both ways. Its example passes the check for an
  object rebuilt in `args`.
- The reference says how captions stay readable over a place, what gives a model of a place away and what makes a
  figure a toy, and the test reads the judges' wording and the weak caption looks from the code. The line that
  asked whether a figure would pass in a toy shop is absent.
- The idea skill plans the three pictures as views of a place only when the video allows 3D.
- The Freestyle skill draws the idea from `get_video`'s `idea`, looks at no visual style, takes no
  insert scenes, names the two whole-video checks (the idea and the narration) and `judge_frames`,
  and is the authoring skill the Freestyle `agent_view` names with inserts off.

Trap: with 3D allowed, a skill that lets the agent sort pictures into 3D and flat produces a video of a few
shaded 3D scenes among flat diagrams, which does not read as a 3D video. The switch decides the whole video.

Trap: an agent cannot read the renderer's source, so a stage prop missing from the reference does not exist for it.

Trap: `preview_frames` and the judges' stills each draw one frame on a fresh page, and the render draws frame
after frame on one page. A scene that loses what an effect set once is right in every still and wrong in the video.
No check sees it today.

Trap: an agent follows the reference's advice to the letter. A line that suggested a key light from behind produced
subjects seen from their unlit side.

Trap: a skill that named styles would prefer the ones it knew about, and a video meant to have no
style would be drawn in one. The idea skill names none for that reason. A retired skill still named in
a shipped file sends the agent to a skill the install does not have.

### `test_voice_casting_skills.py`

Covers the agent's choice of voices from their descriptions
([Descriptions](../08-scripting-and-voice.md#descriptions)).

- The script-writing skill decides the voices in its Step 1b, before it drafts, from `get_video`'s
  `voice_pick` and each voice's `description`.
- It picks the video's voice only when `voice_pick` is `agent`. With `set`, or with no
  `voice_pick` from an older tool server, it writes for the video's voice and passes no `voice_id`.
- It keeps the install default when no description fits better, and sends a pick in the same
  `update_video` call as the script.
- A dialogue gives each speaker one voice on every line, one speaker per segment, and the skill
  holds no limit of one extra voice.
- A style's script text that has one narrator read every character does not stop the casting.
- The hand-off reports the voices. The tool docstrings describe the fields the skill reads, both
  copies of `/tubematic-submit-new-job` show descriptions, and the operator lists them when a
  person picks a voice.
- The operator's own `update_video` call for a new script carries the writer's voice pick and
  keeps each segment's `voice_id`.
- The dashboard's `agentPicksVoice` and the description length limit match
  `tubematic_core/voice_models.py`.

### `test_domain_instructions_skills.py`

Covers [Domain instructions](../07-agent-layer.md#domain-instructions): a domain's description is
its standing instructions to the agent.

- The note under the description box on the Topics page says the agent follows it for topics,
  scripts and look, and that it cannot skip an approval.
- The operator reads it from `get_video`'s `domain` on every video, ranks it above
  the user preferences, and lets it cross no checkpoint.
- Research reads it from `list_projects()` as scope and instructions, both where curriculum topics
  are made and where any topic is filed.
- The script-writing skill reads it and keeps its fixed policy above it.
- Research also says that `mine_youtube_topics` carries it to Gemini.
- The idea skill imagines the pictures in the look the description asks for. Formula routing rules out
  what it excludes and picks a formula it asks for only when that candidate is a clear fit. A
  formula it asks for that is recent is recorded with a `repeat_reason`, which `choose_script_formula`
  requires.
- The `choose_script_formula` docstring accepts the reason the skill gives for such a pick.

Trap: the dashboard note is a promise about agent behaviour. A skill edit that drops one of these
sentences makes the note untrue with nothing else failing.

### `test_formula_routing_skill.py`

Covers the `tubematic-formula-routing` skill
([How a formula is picked](../08-scripting-and-voice.md#how-a-formula-is-picked)).

- The skill is loadable by an unattended run and names no formula id or label except its two
  fallbacks, which are formulas that are not experimental, one for an explanation and one for a
  story.
- It reads every field `routing_candidates` gives a candidate, and calls `choose_script_formula`
  with its real arguments, reason limit and result keys.
- It names the rotation window the server enforces, routes around a person's choice with the
  agent's own best formula, covers every refusal the tool makes, and uses the topic's angle only
  when there is one.
- The operator runs it after the idea skill and before the script-writing skill at
  `TOPIC_APPROVED`, and names it on a script revision. A revision runs it for a video with no
  formula, and a person's choice is kept with a comment saying so. A pick in a revision is for a
  script revision only and always goes back to a person. Rotation is skipped beside a person's
  choice. The uninstaller and the skills README know it.
- Learned points go only to formulas that are already a clear fit, decided before the points are
  added. The skill knows both modes, takes trial-pick points as given, treats a missing `learned`
  as 0, never uses the figures as a `repeat_reason`, and states the points and standings the server
  gives (`tubematic_core/watch.py`).

Trap: a skill that named formulas would prefer the ones it knew about, and a new formula would need
an edit to be picked. The candidates are data for that reason.

### `test_code_scenes_skill.py`

Covers the `tubematic-code-scenes` skill ([Code Scenes](../10-scene-authoring.md#code-scenes)).

- Its name matches the pack's `authoring_skill`, and it loads without being explicit-only.
- It states the limits `mcp/code_scenes.py` enforces and lists the languages it accepts and no
  others. Its worked example
  (`agent_files/skills/tubematic-code-scenes/reference/example-insert.json`) passes the validator
  at the frames the skill names.
- It keeps the boundary with shell commands (a command typed at a shell is not an insert) and the rule that
  output is shown only when certain for the languages the sandbox cannot run, and says that the
  sandbox checks the others; it has one **Check and submit** step; `uninstall.py` removes it.
- The `tubematic-run-code` skill ships, names `sandbox_unavailable` and the lack of a network, and is
  listed in the skills README and removed by `uninstall.py`.

### `test_code_walkthrough_skill.py`

Covers the `tubematic-code-walkthrough` skill ([Code Walkthrough](../10-scene-authoring.md#code-walkthrough)).

- Its name matches the pack's `authoring_skill`, the operator routes to it, `uninstall.py` removes it
  and the skills README lists it; it loads without being explicit-only.
- It states the limits `mcp/code_walkthrough.py` and `mcp/code_scenes.py` enforce, and its contract
  lists the languages the validator accepts and no others.
- Its worked example (`reference/example-config.json` against `reference/example-timeline.json`) passes
  the validator, opens on card 1's code with no typed reveal and ends on a highlight and an output pane.
- It keeps the style's promises: no pictures, no closing card, Format Packs hosted and Code Scenes not.

### `test_format_packs_skill.py`

Covers the `tubematic-format-packs` skill ([Format Packs](../10-scene-authoring.md#format-packs)).

- Its name matches the pack's `authoring_skill`, it names every format, and it states the limits
  `mcp/format_packs.py` enforces. Its worked example
  (`agent_files/skills/tubematic-format-packs/reference/example-insert.json`) passes the validator.
- It keeps the impersonation line: every thread made up, phone numbers from the fiction ranges, no
  tick, the EXAMPLE tag, and no invented source for a headline. It has one **Check and submit** step,
  and `uninstall.py` removes it.

### `test_look_step.py`

Covers the look step in the skills ([`preview_frames`](../06-mcp-server.md#preview_frames)).

- Every main style's authoring skill names `preview_frames`, the `preview_not_taken` refusal and a numbered **Look before you
  submit** step that comes before its `submit_render` step. The list is read from the style packs,
  so a style added later is held to it with no edit here.
- The 3D worlds (Cartoon 3D and Low-Poly Skit) name `cartoon_still` and never `preview_frames`.
- The operator looks at a new video, and again after a render revision; a re-voice re-enters the same
  flow.
- Every main style's authoring skill also names `judge_frames`, the `judge_not_passed` refusal and a
  numbered **Have it judged** step between the look and `submit_render`, which tells the agent to
  give the prompt to a fresh subagent and never answer it itself. The operator has every video
  judged, and judged again after a render revision and a voice revision.
- The 3D worlds keep their beat gate as their judge and never name `judge_frames`.
- Every style that takes custom scenes has an **A custom scene.** paragraph that points at
  `style.custom_scene`, and the `tubematic-inserts` skill's custom scene section states the entry's
  shape, the colours and the limit of two.

Trap: `submit_render` refuses a video that nobody looked at or the judges have not passed, so a skill
that omits a step sends its agent into a refusal it was not told about.

### `test_insert_skills.py`

Covers the skills that make a video with insert scenes
([Main styles and inserts](../10-scene-authoring.md#main-styles-and-inserts)).

- The operator runs `tubematic-insert-routing` after the idea skill and before formula routing at
  `TOPIC_APPROVED`, and names every insert pack as an insert style.
- `tubematic-insert-routing` has a step that names the beat the main style shows worst and chooses
  an insert, a custom scene or a part of the style for it, comparing the beat with the style's
  `main_best_for`, and the script guidance and `tubematic-inserts` both refer to that step. The script
  guidance also makes the decision itself when routing never ran, because insert routing is
  skipped for a video whose inserts are already chosen. A custom scene
  described only in a paragraph of the placing skill is one an author passes over.
- The script-writing skill's insert marks keep to the rules `update_video` enforces (never the first
  or last segment, never two in a row, never the payoff, only the video's chosen insert styles), name
  the target length from `tubematic_core/inserts.py` and the `insert_long` warning the server
  returns, and its segment shape names the `insert` key.
- Every main style that takes inserts, by its pack, sends its authoring skill to
  `tubematic-inserts`. Case File Story keeps inserts off its
  cards and its ending. The scene system draws a marked beat as the insert, and under Photo
  Explainer draws no diagram scene of its own (a labelled photograph instead). Cartoon 3D,
  whose pack takes none, says so.
- The insert styles' skills open with an **As an insert** section that names the insert's window,
  its leave-alone keys and its no-mascot rule.
- The skills README lists the insert routing and insert placing skills, and none of these skills
  carries a ticket id.

Trap: these skills are read at different steps by one agent. One that teaches an insert style as a whole-video style sends the agent down a path
`write_scene_config` refuses.

### `test_eval_formula_routing.py`

Covers the plumbing of `scripts/eval_formula_routing.py` ([Formula routing](formula-routing.md)). No
model is called.

- The prompt carries the video as `get_video` returns it at `TOPIC_APPROVED`, with its style
  settled, the style's script text, the idea flag and the domain, no `style_routing`, and every
  candidate. A topic is routed with experimental formulas only when it says so, and a topic with no
  style is a Freestyle video whose formula candidates suit no style.
- The answer is the last JSON object in the reply that names a formula. The helper that finds it is
  shared with the insert eval, and its default key is still `style`.
- The report counts best, acceptable and failed picks overall and by formula, and lists the wrong
  ones. Every topic in the set builds a prompt.
- A topic with no `learned` reaches the skill with the server's inactive shape and 0 points
  everywhere. One with `learned` hands its points over as the server would: in learned mode an
  unnamed formula is thin, and in a trial pick the formulas with the points are thin and the rest
  counted.

### `test_eval_insert_routing.py`

Covers the plumbing of `scripts/eval_insert_routing.py` ([Insert routing](insert-routing.md)). No model
is called.

- The prompt carries the video as `get_video` returns it at `TOPIC_APPROVED` in the case's own style:
  the idea and its flag, the domain, and the `insert_routing` block with every insert style the style
  hosts as a candidate, its host transition and the style's `main_best_for`. It has no
  `style_routing`, and a style that excludes an insert does not offer it.
- A case is runnable only when its style is a pack that hosts inserts, so Freestyle, mixed scenes,
  the old `auto` and `free_drawing`, an unknown style and a blank one are not. Every case in the
  fixture is runnable and names a title, a brief and a style.
- The answer is the last JSON object in the reply that holds the asked-for key, and the shared verdict
  the formula eval uses still scores best, acceptable and wrong.
- A set of inserts is right when it holds every expected style and nothing outside the expected and
  acceptable ones, wrong otherwise, and unscored when the case expects nothing in particular. The report
  counts the right ones and the errors, lists the wrong ones, and shows the cost only when OpenRouter
  reports one.
- The system prompt is the `tubematic-insert-routing` skill with the instruction before it, and the
  eval keeps no style prompt or `--no-inserts` flag.
- `--openrouter` sends the skill as the system message and the video as the user message, with the
  key as a bearer token; a reply with no answer is an error, and a missing key stops the run before
  any call.
- `main` routes each runnable case through a stubbed model, and a title filter that matches nothing
  stops the run.
- A reply that trickles whitespace past the deadline is given up on in time, and a reply that
  arrives in pieces is still read whole, both against a server on loopback. OpenRouter holds a slow
  request open with whitespace, which a socket timeout never catches.

### `test_topic_angle_skills.py`

Covers what the agent is told about a [topic's angle](../02-pipeline.md#topic-angle), and
`scripts/gen_angle_reference.py`.

- The kind table and score table in the topic-research skill equal what `tubematic_core/angles.py`
  renders, and `--check` notices a hand edit.
- The research skill passes `angle`, `angle_kind` and `angle_score` to `create_video`, drops a
  subject with no angle, never invents one, and ends with a run summary that names what it
  dropped, with the dropped list first because the poller logs only the start of the agent's
  final message. It tells the missing-score refusal from the two that mean a drop. Its examples name
  no install's domains.
- The operator skill fills a missing angle before the idea and the script, leaves an approved
  angle alone, and lets a topic revision rewrite it.
- The formula router reads the angle and `angle_formula`, and still works with no angle. The
  script-writing skill reads the angle and builds its openings on it. An angle rewritten in a
  script revision sends the video through the router again.
- The Claude and OpenCode copies of `/tubematic-submit-new-job` are the same file. The command
  passes an angle and does not refuse a topic for lacking one.

Trap: `create_video` refuses a research topic with no angle. Skill text that stopped asking for one
would make every research run file nothing while the run still ended normally.

### `test_script_writing_skill.py`

Covers the `tubematic-script-writing-skill` skill and `scripts/gen_formula_references.py`
([Formulas](../08-scripting-and-voice.md#formulas)).

- The skill's `formulas/` files equal what the generator renders from the formula data, and
  `--check` reports an edited file and a stray one. The skill holds no table for choosing a
  formula.
- The hand-off names `update_video`'s real arguments, reads `warnings`, allows one extra write, and
  says what to do when an older tool server refuses the new arguments.
- The authority order is fixed policy, the style's script text, the formula, the profile. The
  grammar has fourteen rules, and a closing line comes only from the preferences.
- The skill holds no fixed five-part sequence, no per-part word budget and no call-to-action step.
- The skill's table of delivery tags lists `AUDIO_TAGS` of `tubematic_core/voice_models.py`, in the
  same order, so the skill offers no tag `update_video` refuses.
- The count of three to five tags on `eleven_v4` stands in three places: the delivery pass, the
  hand-off checklist, and the hand-off's handling of the `few_voice_tags` warning.

Trap: the count as one rule among the tags' rules was read and not followed. An agent given that
wording wrote one tag or none in every script.
- The headings other skills and tests point at are present, and the operator's `TOPIC_APPROVED` and
  revision rows pass the record. The pronunciation row leaves the record out, in a place where
  the sentence cannot be read as being about the publish title and description.
- The formula's reference file and the style's script text decide how the payoff rules are met.
  The length starts from the lower half of the band, and a length the style's script text gives
  wins over the band.
- The skill writes in `formula_routing.pick` and does not choose a formula. It covers a video with
  no pick (the router has not run, a script from before picks existed, a revision with no formula
  at all, an older tool server) and says a changed style or topic drops the pick.
- The openings step prefers a type the domain's previous two videos did not use, and starts from
  the opening a person switched to, word for word, only while that comment is the newest and no
  script has been written since. Opening warnings on that opening stay, and the fallback for an
  older tool server applies only to an unknown argument, never to a refused formula. The domain's
  `learned.openings` break only a tie that the recent types leave.
- A style that asks for names may name its people.
- The skill points the steps that write words (Step 4, the openings, the hand-off checks, Step 9) at
  `slop-patterns.md`. That file carries no ticket id and no em dash, and leaves greetings,
  recaps, closing asks and run-ups to the grammar and the checks. Step 10 says which warnings may
  stand and which are habits to rewrite.
- Every check id `script_checks.py` raises has a row in the docs table, so a warning never ships
  that a person cannot look up.
- The user guide's formula table names every formula.

Trap: an instruction that survives beside its replacement is followed whenever the agent reads it
last, so the removed phrases are pinned as absent.

### `test_eval_script_writing.py`

Covers the plumbing of `scripts/eval_script_writing.py` ([Script writing](script-writing.md)). No
model is called.

- The topic set is well formed, and each topic's formula is one that is not experimental. The
  prompt carries the video as the skill reads it at `TOPIC_APPROVED`, with no profile, no
  preferences and the topic's formula as the pick.
- The new side carries `slop-patterns.md` and every formula file, because the run has no tool to read
  them and the agent reads them. The old side is read from git at the given ref.
- The answer is the last JSON object in the reply that holds a script. A script is scored on its
  spoken words, with its record when it has one. Pause tags and audio tags are not words.
- The summary shows both sides for each topic and counts each warning per side.
### `test_tubematic_remote_renderer.py`

Covers `scripts/tubematic_remote_renderer.py`, the stdlib-only script that installs, upgrades,
removes and reports on a renderer on another machine
([The host script](../20-gpu-and-remote-renderers.md#the-host-script)).

- The script runs with no checkout and carries its own copies of shared code. Each copy is checked
  against its original: the enrollment-token decoder and the certificate pin
  (`tubematic_core.renderers`), the image owner and name, the container's command and
  shared-memory size (`docker-compose.yml`), the `nvidia-smi` parsing, and the GPU environment
  (`onboard/gpu.py::render_override`).
- Nothing is sent to a gateway before its certificate matches the token's pin. A real TLS server
  sees the handshake and no HTTP request line when the pin is wrong, for the version check and for
  a whole `install`.
- The token is never written down: it is in no argv, in no printed line and not in the state file.
  The enrollment container gets it through its environment. Once the renderer has enrolled, that
  container is removed and the renderer starts again without the token.
- A refused enrollment, a failed `docker run` and Ctrl-C each leave no container.
- The token comes from a hidden prompt, or from stdin with `--token-stdin`. `--token` is refused in
  every form before Docker or the gateway is touched.
- An unknown GPU, a GPU with no `nvidia` runtime and several GPUs with no terminal are refused, and
  none of them falls back to the CPU.
- `upgrade` pulls before it stops anything, and `remove` asks separately before it deletes the saved
  credential.

Trap: The fake Docker keeps each container's environment the way Docker does: a bare `-e NAME` is
resolved and stored, and `docker inspect` shows it. That is what lets the tests see that a container
recreated without dropping the token would keep it.

Needs: PyYAML and `cryptography`. Docker is a fake `run_cmd`, and the TLS server is real.
