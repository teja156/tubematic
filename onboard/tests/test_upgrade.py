"""upgrade.py — one non-interactive command that owns the upgrade (TMDEV-96).

The ordering is the point: it used to be prose in the releases docs, and prose let the
new api migrate the database while the old renderer, MCP and dashboard were
still running against it. These tests pin the order and the gate.

upgrade.py is loaded by path. Every step is recorded as an Intent on the one
dry-run Executor, so a single list shows the order the steps really ran in.
"""
import importlib.util
import json
import os
import sqlite3
import sys
from pathlib import Path

import pytest

import onboard.actions as actions
import onboard.agent_install as agent_install
import onboard.checks as checks
import onboard.stack as stack
import onboard.state as state
from onboard.executor import Executor, Intent, NullReporter
from tubematic_core import db as tdb

REPO_ROOT = Path(__file__).resolve().parents[2]
NOW = "2026-09-19T00:00:00Z"


@pytest.fixture
def upgrade():
    spec = importlib.util.spec_from_file_location("upgrade_entry", REPO_ROOT / "upgrade.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Rep(NullReporter):
    def __init__(self):
        self.lines = []
    def ok(self, msg, *a, **k): self.lines.append(("ok", msg))
    def info(self, msg, *a, **k): self.lines.append(("info", msg))
    def warn(self, msg, *a, **k): self.lines.append(("warn", msg))
    def fail(self, msg, *a, **k):
        self.lines.append(("fail", msg))
        raise RuntimeError(msg)
    def text(self):
        return "\n".join(m for _, m in self.lines)


def _step(name):
    """A stand-in for a step: records itself on the executor it was handed."""
    def fn(*args, **kwargs):
        ex = next(a for a in list(args) + list(kwargs.values()) if isinstance(a, Executor))
        ex.intents.append(Intent("step", name))
    return fn


@pytest.fixture
def env(tmp_path, monkeypatch):
    """A migrated database, a crontab pointing at a previous install, and every
    step that would touch the machine replaced by a recorder."""
    db_path = tmp_path / "data" / "tubematic.db"
    db_path.parent.mkdir()
    tdb.migrate(db_path, backup=False)
    previous = tmp_path / "tubematic-v1.0.0"
    (previous / "scripts").mkdir(parents=True)
    cron = (f"*/30 * * * * {previous}/.venv/bin/python3 {previous}/scripts/poll.py "
            ">> /x/cron.log 2>&1\n")

    monkeypatch.setattr(state, "STATE_FILE", tmp_path / "new" / ".onboard-state.json")
    (tmp_path / "new").mkdir()
    monkeypatch.setattr(checks, "check_prerequisites", lambda mode="dev": [])
    monkeypatch.setattr(stack, "read_crontab", lambda: cron)
    monkeypatch.setattr(stack, "_reconcile_volume_devices", _step("reconcile"))
    monkeypatch.setattr(stack, "_stale_volumes", lambda: [])
    monkeypatch.setattr(stack, "apply_directories", _step("directories"))
    monkeypatch.setattr(actions, "apply_python_deps", _step("python_deps"))
    monkeypatch.setattr(actions, "apply_cron", _step("cron"))
    monkeypatch.setattr(agent_install, "deploy", _step("deploy"))
    monkeypatch.setattr(stack, "report", lambda rep, **kw: True)
    # A stack that already has the worker, unless a test says otherwise.
    e_states = {"tubematic-renderer": ("running", ""), "tubematic-worker": ("running", "")}
    monkeypatch.setattr(stack, "_container_state", lambda name: e_states.get(name, ("", "")))
    e_commands = {"tubematic-renderer": "python3 /app/api/render_agent.py",
                  "tubematic-worker": "python3 /app/api/worker.py"}
    monkeypatch.setattr(stack, "_container_command", lambda name: e_commands.get(name, ""))

    def no_migrate(*a, **k):
        raise AssertionError("upgrade.py must never run migrations — the containers do")
    monkeypatch.setattr(tdb, "migrate", no_migrate)

    class Env:
        pass
    e = Env()
    e.db_path, e.previous, e.lock = db_path, previous, tmp_path / "poll.lock"
    e.states = e_states
    e.commands = e_commands
    e.data_root = tmp_path / "tubematic-data"
    # From 2.0.0 an upgrade refuses without a dashboard password (TMDEV-152).
    from tubematic_core import auth
    e.secrets = tmp_path / "secrets"
    monkeypatch.setenv("TUBEMATIC_SECRETS_DIR", str(e.secrets))
    auth.ensure_secrets(e.secrets)
    auth.set_admin_password(db_path, "a long enough password")
    # From 2.0.0 an upgrade refuses without an OpenAI key (TMDEV-165).
    _set_setting(db_path, "openai_api_key", "sk-test")
    monkeypatch.setattr(checks, "_mcp_auth_wired", lambda *a: True)
    return e


def _set_setting(db_path, key, value):
    con = sqlite3.connect(db_path)
    con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
    con.commit()
    con.close()


def _video(db_path, vid, status):
    con = sqlite3.connect(db_path)
    con.execute("INSERT INTO videos (id, topic, status, created_at, updated_at) "
                "VALUES (?, 't', ?, ?, ?)", (vid, status, NOW, NOW))
    con.commit()
    con.close()


def _agent(db_path, agent_id, binary, archived=None):
    con = sqlite3.connect(db_path)
    con.execute("INSERT INTO agents (id, name, binary, run_path, install_scope, models, "
                "verified_at, is_default, weight, archived_at, created_at, updated_at) "
                "VALUES (?, ?, ?, '/tmp/ws', 'user', '[]', '', 1, 1, ?, ?, ?)",
                (agent_id, agent_id, binary, archived, NOW, NOW))
    con.commit()
    con.close()


def _run(upgrade, env, **kw):
    rep = _Rep()
    dry_run = kw.pop("dry_run", True)
    ex = Executor(dry_run=dry_run)
    kw.setdefault("install_mode", "release")
    kw.setdefault("data_root", env.data_root)
    code = upgrade.run_upgrade(dry_run=dry_run, force=kw.pop("force", False),
                               no_stop=kw.pop("no_stop", False), db_path=env.db_path,
                               lock_path=env.lock, rep=rep, ex=ex, **kw)
    order = [i.detail for i in ex.intents]
    return code, order, rep


def _index(order, needle):
    return next(i for i, d in enumerate(order) if needle in d)


# ── The sequence ─────────────────────────────────────────────────────────────

def test_the_steps_run_in_the_order_that_closes_the_mixed_version_window(upgrade, env):
    code, order, _ = _run(upgrade, env)
    assert code == 0
    # Images first, while the old stack still serves; then stop; then the
    # start sequence; then cron and agents, which need the new code in place.
    assert (_index(order, "python_deps") < _index(order, "docker compose pull")
            < _index(order, "docker compose stop") < _index(order, "directories")
            < _index(order, "reconcile") < _index(order, "docker compose up -d")
            < _index(order, "cron") )


def test_release_pulls_and_dev_builds(upgrade):
    for mode, verb in (("release", "pull"), ("dev", "build")):
        ex = Executor(dry_run=True)
        upgrade._fetch_images(ex, _Rep(), mode)
        assert [i.detail for i in ex.intents] == [
            f"docker compose {verb} tubematic-api tubematic-dashboard"]


def test_no_stop_skips_the_stop_but_still_starts(upgrade, env):
    code, order, rep = _run(upgrade, env, no_stop=True)
    assert code == 0
    assert not any("docker compose stop" in d for d in order)
    assert any("docker compose up -d" in d for d in order)
    assert "--no-stop" in rep.text()


def test_an_uninstalled_machine_is_sent_to_onboarding(upgrade, env, tmp_path):
    rep = _Rep()
    code = upgrade.run_upgrade(dry_run=True, force=False, no_stop=False, install_mode="release",
                               db_path=tmp_path / "none.db", lock_path=env.lock, rep=rep,
                               ex=Executor(dry_run=True))
    assert code == 1
    assert "onboard.py" in rep.text()


def test_a_prerequisite_error_blocks(upgrade, env, monkeypatch):
    from onboard.checks import CheckItem
    monkeypatch.setattr(checks, "check_prerequisites",
                        lambda mode="dev": [CheckItem("Docker daemon", False, hint="start docker")])
    # Live, not dry: a dry run downgrades prerequisite errors to warnings, the
    # same as onboarding, so it can preview on a machine that is not ready.
    code, order, _ = _run(upgrade, env, dry_run=False)
    assert code == 1
    assert order == []


def test_a_database_newer_than_this_code_is_refused(upgrade, env):
    """Running an older version's upgrade.py against a database a newer one
    migrated would start old code on a schema it may not understand."""
    con = sqlite3.connect(env.db_path)
    con.execute("INSERT INTO schema_migrations (version, name, applied_at) "
                "VALUES (9999, 'future', ?)", (NOW,))
    con.commit()
    con.close()
    code, order, rep = _run(upgrade, env)
    assert code == 1
    assert order == []
    assert "newer" in rep.text() and "Rollback" in rep.text()


# ── The gate ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("status", ["RENDERING", "VOICING"])
def test_in_flight_work_refuses_before_anything_changes(upgrade, env, status):
    _video(env.db_path, "vid_busy", status)
    code, order, rep = _run(upgrade, env)
    assert code == 1
    assert order == []
    assert "vid_busy" in rep.text()


def test_force_proceeds_past_in_flight_work(upgrade, env):
    _video(env.db_path, "vid_busy", "RENDERING")
    code, order, rep = _run(upgrade, env, force=True)
    assert code == 0
    assert any("docker compose stop" in d for d in order)


def test_a_running_agent_session_refuses(upgrade, env):
    import fcntl
    with open(env.lock, "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        code, order, rep = _run(upgrade, env)
    assert code == 1 and order == []
    assert "poll.lock" in rep.text()


def test_the_gate_is_rechecked_before_the_stop(upgrade, env, monkeypatch):
    """A long build is exactly when the worker can claim a queued render. The
    stop must not kill it: refuse, leaving the new images in place."""
    def fetch_then_a_render_starts(ex, rep, mode):
        ex.intents.append(Intent("step", "fetch"))
        _video(env.db_path, "vid_late", "RENDERING")
    monkeypatch.setattr(upgrade, "_fetch_images", fetch_then_a_render_starts)
    code, order, rep = _run(upgrade, env)
    assert code == 1
    assert "fetch" in order
    assert not any("docker compose stop" in d or "up -d" in d for d in order)
    assert "vid_late" in rep.text()


# ── Agents ───────────────────────────────────────────────────────────────────

def test_installed_agents_are_redeployed_and_archived_ones_are_not(upgrade, env, monkeypatch):
    seen = []
    monkeypatch.setattr(agent_install, "deploy",
                        lambda adapter, binary, values, ex, rep: seen.append((adapter.name, binary)))
    _agent(env.db_path, "claude", "/bin/sh")
    code, _, _ = _run(upgrade, env)
    assert code == 0
    assert seen == [("claude", "/bin/sh")]

    seen.clear()
    con = sqlite3.connect(env.db_path)
    con.execute("UPDATE agents SET archived_at = ?", (NOW,))
    con.commit()
    con.close()
    _run(upgrade, env)
    assert seen == []


def test_a_missing_agent_binary_finishes_the_upgrade_but_fails_it(upgrade, env, monkeypatch):
    """The stack upgrade still completes, but the exit status says the agent is
    stranded: its MCP registration carries no token, so every call is refused
    and the pipeline would stall while looking healthy (TMDEV-152)."""
    seen = []
    monkeypatch.setattr(agent_install, "deploy", lambda *a, **k: seen.append(a))
    _agent(env.db_path, "claude", "/nonexistent/claude")
    code, order, rep = _run(upgrade, env)
    assert code == 1
    assert seen == []
    assert "/nonexistent/claude" in rep.text()
    assert "do nothing until fixed: claude" in rep.text()
    assert any("cron" in d for d in order)      # the rest of the upgrade still ran


# ── The previous install ─────────────────────────────────────────────────────

def test_the_previous_install_is_named_as_safe_to_remove(upgrade, env):
    _, _, rep = _run(upgrade, env)
    assert str(env.previous) in rep.text()


def test_onboarding_state_is_carried_forward_from_the_previous_install(upgrade, env):
    """Without it `onboard.py --status` in the new directory reports an
    uninstalled system, because the state file lives per directory."""
    (env.previous / ".onboard-state.json").write_text(
        json.dumps({"database": {"done": True, "ts": "then"}}))
    ex = Executor(dry_run=False)
    upgrade._carry_state(env.previous, "release", ex)
    written = json.loads(state.STATE_FILE.read_text())
    assert written["database"]["done"] is True
    assert written["install_mode"] == "release"
    for key in ("renderer", "dashboard", "cron"):
        assert written[key]["done"] is True


def test_state_without_a_previous_install_records_what_the_upgrade_ran(upgrade, env):
    upgrade._carry_state(None, "dev", Executor(dry_run=False))
    written = json.loads(state.STATE_FILE.read_text())
    assert written["install_mode"] == "dev"
    assert written["cron"]["done"] is True
    assert "install_config" not in written  # not run by an upgrade — not claimed


# ── The command line ─────────────────────────────────────────────────────────

def _main(upgrade, monkeypatch, *args, tty=False):
    monkeypatch.setattr(upgrade, "_bootstrap", lambda: None)
    monkeypatch.setattr(sys, "argv", ["upgrade.py", *args])
    monkeypatch.setattr(sys.stdin, "isatty", lambda: tty)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: tty)
    try:
        upgrade.main()
    except SystemExit as exc:
        return exc.code
    return 0


def test_it_runs_without_a_terminal(upgrade, monkeypatch):
    """The whole reason it exists: scriptable, over non-interactive SSH."""
    calls = []
    monkeypatch.setattr(upgrade, "run_upgrade", lambda **kw: calls.append(kw) or 0)
    assert _main(upgrade, monkeypatch, "--force", "--no-stop", "--dry-run") == 0
    assert calls and calls[0]["force"] and calls[0]["no_stop"] and calls[0]["dry_run"]


def test_check_only_reports(upgrade, monkeypatch):
    reported = []
    monkeypatch.setattr(upgrade, "run_upgrade", lambda **kw: pytest.fail("--check changed things"))
    monkeypatch.setattr(stack, "report", lambda rep, **kw: reported.append(kw) or True)
    monkeypatch.setattr(upgrade, "_report_auth", lambda rep: True)
    assert _main(upgrade, monkeypatch, "--check") == 0
    assert reported


def test_check_fails_on_an_auth_problem_alone(upgrade, monkeypatch):
    monkeypatch.setattr(stack, "report", lambda rep, **kw: True)
    monkeypatch.setattr(upgrade, "_report_auth", lambda rep: False)
    assert _main(upgrade, monkeypatch, "--check") == 1


def test_check_exits_non_zero_when_something_needs_attention(upgrade, monkeypatch):
    monkeypatch.setattr(stack, "report", lambda rep, **kw: False)
    assert _main(upgrade, monkeypatch, "--check") == 1


def test_an_unknown_flag_is_refused(upgrade, monkeypatch, capsys):
    assert _main(upgrade, monkeypatch, "--yes") == 1
    assert "--yes" in capsys.readouterr().out


# ── Authentication (TMDEV-152) ───────────────────────────────────────────────

def test_no_password_refuses_before_anything_changes(upgrade, env):
    con = sqlite3.connect(env.db_path)
    con.execute("DELETE FROM settings WHERE key = 'admin_password_hash'")
    con.commit()
    con.close()
    code, order, rep = _run(upgrade, env)
    assert code == 1
    assert order == []
    assert "python onboard.py --set-password" in rep.text()


def test_no_stop_is_refused_while_a_token_is_missing(upgrade, env):
    (env.secrets / "mcp_token").unlink()
    code, order, rep = _run(upgrade, env, no_stop=True)
    assert code == 1
    assert order == []
    assert "--no-stop" in rep.text()


def test_no_stop_is_allowed_once_the_tokens_exist(upgrade, env):
    code, order, _ = _run(upgrade, env, no_stop=True)
    assert code == 0


# ── Housekeeping moves to tubematic-worker (TMDEV-188) ───────────────────────

OLD_RENDERER = "python3 /app/api/worker.py"


def _old_stack(env):
    """A 2.0.x stack: the renderer runs worker.py and there is no worker."""
    env.commands["tubematic-renderer"] = OLD_RENDERER
    del env.states["tubematic-worker"]
    del env.commands["tubematic-worker"]


def test_no_stop_is_refused_while_the_renderer_still_does_the_housekeeping(upgrade, env):
    """Recreated one at a time, the old renderer keeps publishing beside the
    new worker until its own turn comes: two publishing loops at once."""
    _old_stack(env)
    code, order, rep = _run(upgrade, env, no_stop=True)
    assert code == 1
    assert order == []
    assert "--no-stop" in rep.text() and "tubematic-worker" in rep.text()


@pytest.mark.parametrize("worker_state", ["exited", "created", "running"])
def test_a_leftover_worker_container_does_not_hide_an_old_renderer(upgrade, env, worker_state):
    """A rollback that kept tubematic-worker, or a half-done manual step, leaves
    a worker container beside a renderer still running the old loop. The
    renderer's own command decides, not the worker's existence."""
    env.commands["tubematic-renderer"] = OLD_RENDERER
    env.states["tubematic-worker"] = (worker_state, "")
    code, order, _ = _run(upgrade, env, no_stop=True)
    assert code == 1
    assert order == []


@pytest.mark.parametrize("state", ["restarting", "paused"])
def test_a_restarting_or_paused_old_renderer_still_refuses_no_stop(upgrade, env, state):
    """Neither is stopped: a crash-looping renderer's restart policy brings the
    old combined loop back mid-upgrade, and a paused one resumes when Compose
    stops it."""
    _old_stack(env)
    env.states["tubematic-renderer"] = (state, "")
    code, order, _ = _run(upgrade, env, no_stop=True)
    assert code == 1
    assert order == []


def test_a_renderer_whose_command_cannot_be_read_is_treated_as_old(upgrade, env):
    """Refusing costs a re-run without --no-stop; guessing wrong double-posts."""
    env.commands["tubematic-renderer"] = ""
    code, _, _ = _run(upgrade, env, no_stop=True)
    assert code == 1


def test_the_worker_split_still_allows_a_normal_upgrade(upgrade, env):
    """Without --no-stop the old renderer is stopped before the worker starts."""
    _old_stack(env)
    code, order, _ = _run(upgrade, env)
    assert code == 0
    assert _index(order, "docker compose stop") < _index(order, "docker compose up -d")


def test_no_stop_is_allowed_when_the_old_stack_is_not_running(upgrade, env):
    """Nothing old is running, so nothing can overlap with the new worker."""
    _old_stack(env)
    env.states["tubematic-renderer"] = ("exited", "")
    code, _, _ = _run(upgrade, env, no_stop=True)
    assert code == 0


# ── OpenAI becomes the only image provider (TMDEV-165) ───────────────────────

@pytest.mark.parametrize("stored", [None, "", "   "])
def test_no_openai_key_refuses_before_anything_changes(upgrade, env, stored):
    """Otherwise the upgrade succeeds and every scene image then fails — after a
    human approved the script and the voicing was paid for."""
    con = sqlite3.connect(env.db_path)
    con.execute("DELETE FROM settings WHERE key = 'openai_api_key'")
    if stored is not None:
        con.execute("INSERT INTO settings (key, value) VALUES ('openai_api_key', ?)", (stored,))
    con.commit()
    con.close()
    code, order, rep = _run(upgrade, env)
    assert code == 1
    assert order == []
    assert "No OpenAI API key is stored" in rep.text()
    assert "Settings" in rep.text()


def test_a_gemini_key_alone_does_not_satisfy_the_upgrade(upgrade, env):
    con = sqlite3.connect(env.db_path)
    con.execute("DELETE FROM settings WHERE key = 'openai_api_key'")
    con.commit()
    con.close()
    _set_setting(env.db_path, "gemini_api_key", "AIza-key")
    code, order, _ = _run(upgrade, env)
    assert code == 1
    assert order == []


def test_no_stop_is_refused_while_the_image_migration_is_pending(upgrade, env):
    """Old containers recreated one at a time would keep reading the
    image_provider row 0016 deletes."""
    con = sqlite3.connect(env.db_path)
    con.execute("DELETE FROM schema_migrations WHERE version >= ?",
                (upgrade.OPENAI_ONLY_IMAGES_MIGRATION,))
    con.commit()
    con.close()
    code, order, rep = _run(upgrade, env, no_stop=True)
    assert code == 1
    assert order == []
    assert "--no-stop" in rep.text() and "image provider" in rep.text()


def test_the_pending_image_migration_still_allows_a_normal_upgrade(upgrade, env):
    con = sqlite3.connect(env.db_path)
    con.execute("DELETE FROM schema_migrations WHERE version >= ?",
                (upgrade.OPENAI_ONLY_IMAGES_MIGRATION,))
    con.commit()
    con.close()
    code, _, _ = _run(upgrade, env)
    assert code == 0


def test_the_image_migration_constant_names_the_real_migration(upgrade):
    from tubematic_core import db as tdb_real
    names = {m.version: m.name for m in tdb_real.discover()}
    assert names[upgrade.OPENAI_ONLY_IMAGES_MIGRATION] == "openai_only_images"


# ── The renderer moves behind the render gateway (TMDEV-189) ────────────────

def _before_the_gateway(upgrade, env):
    con = sqlite3.connect(env.db_path)
    con.execute("DELETE FROM schema_migrations WHERE version >= ?",
                (upgrade.RENDER_GATEWAY_MIGRATION,))
    con.commit()
    con.close()


def test_no_stop_is_refused_while_the_renderers_migration_is_pending(upgrade, env):
    """An old renderer recreated last keeps claiming straight from the database
    beside the new gateway; a new API recreated first expects a renderer that
    is not there yet. Only a full stop closes that window."""
    _before_the_gateway(upgrade, env)
    code, order, rep = _run(upgrade, env, no_stop=True)
    assert code == 1
    assert order == []
    assert "--no-stop" in rep.text() and "render gateway" in rep.text()


def test_the_pending_renderers_migration_still_allows_a_normal_upgrade(upgrade, env):
    _before_the_gateway(upgrade, env)
    code, order, _ = _run(upgrade, env)
    assert code == 0
    assert _index(order, "docker compose stop") < _index(order, "docker compose up -d")


def test_no_stop_is_allowed_once_the_renderers_migration_has_run(upgrade, env):
    """The refusal is for the one upgrade that crosses it, not every later one."""
    code, _, _ = _run(upgrade, env, no_stop=True)
    assert code == 0


def test_the_renderers_migration_constant_names_the_real_migration(upgrade):
    from tubematic_core import db as tdb_real
    names = {m.version: m.name for m in tdb_real.discover()}
    assert names[upgrade.RENDER_GATEWAY_MIGRATION] == "renderers"


# ── System Flow and Terminal Doc become insert styles (TMDEV-224) ──────────

def _before_inserts(upgrade, env):
    con = sqlite3.connect(env.db_path)
    con.execute("DELETE FROM schema_migrations WHERE version >= ?", (upgrade.INSERTS_MIGRATION,))
    con.commit()
    con.close()


def test_no_stop_is_refused_while_the_inserts_migration_is_pending(upgrade, env):
    """The migration sends unvoiced System Flow and Terminal Doc videos back to
    Auto; an old MCP server left running would let an agent pick them again."""
    _before_inserts(upgrade, env)
    code, order, rep = _run(upgrade, env, no_stop=True)
    assert code == 1
    assert order == []
    assert "--no-stop" in rep.text() and "insert styles" in rep.text()


def test_the_pending_inserts_migration_still_allows_a_normal_upgrade(upgrade, env):
    _before_inserts(upgrade, env)
    code, order, _ = _run(upgrade, env)
    assert code == 0
    assert _index(order, "docker compose stop") < _index(order, "docker compose up -d")


def test_the_inserts_migration_constant_names_the_real_migration(upgrade):
    from tubematic_core import db as tdb_real
    names = {m.version: m.name for m in tdb_real.discover()}
    assert names[upgrade.INSERTS_MIGRATION] == "inserts"


# ── System Flow, Terminal Doc and Whiteboard are removed (TMDEV-262) ───────

def _before_retired_styles(upgrade, env, *videos):
    con = sqlite3.connect(env.db_path)
    con.execute("DELETE FROM schema_migrations WHERE version >= ?", (upgrade.RETIRED_STYLES_MIGRATION,))
    for vid, status, style, voiced in videos:
        con.execute("INSERT INTO videos (id, topic, status, visual_style, voice_file_path, created_at, "
                    "updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (vid, f"topic {vid}", status, style, "/jobs/a.mp3" if voiced else "", NOW, NOW))
    con.commit()
    con.close()


def test_a_voiced_video_in_a_removed_style_refuses_the_upgrade(upgrade, env):
    """Migration 0032 would send it back for a new script, and voicing that is
    charged again: the person decides first."""
    _before_retired_styles(upgrade, env, ("wb", "VIDEO_READY", "whiteboard", True))
    code, order, rep = _run(upgrade, env)
    assert code == 1
    assert order == []
    text = rep.text()
    assert "topic wb (VIDEO_READY, Whiteboard)" in text and "--force" in text and "charged" in text


def test_force_sends_them_back_after_saying_what_it_costs(upgrade, env):
    _before_retired_styles(upgrade, env, ("wb", "VOICE_READY", "whiteboard", True))
    code, order, rep = _run(upgrade, env, force=True)
    assert code == 0
    assert "--force" in rep.text() and "charged again by ElevenLabs" in rep.text()
    assert _index(order, "docker compose stop") < _index(order, "docker compose up -d")


def test_unvoiced_and_finished_videos_in_a_removed_style_do_not_refuse(upgrade, env):
    """An unvoiced one only goes back to Auto (nothing paid is lost); a
    published one is history."""
    _before_retired_styles(upgrade, env, ("wb_script", "SCRIPT_READY", "whiteboard", False),
                           ("wb_pub", "PUBLISHED", "whiteboard", True))
    code, _, _ = _run(upgrade, env)
    assert code == 0


def test_no_stop_is_refused_while_the_retired_styles_migration_is_pending(upgrade, env):
    _before_retired_styles(upgrade, env)
    code, order, rep = _run(upgrade, env, no_stop=True)
    assert code == 1
    assert order == []
    assert "--no-stop" in rep.text() and "Whiteboard" in rep.text()


def test_once_the_retired_styles_migration_has_run_nothing_is_checked(upgrade, env):
    con = sqlite3.connect(env.db_path)
    con.execute("INSERT INTO videos (id, topic, status, visual_style, voice_file_path, created_at, updated_at) "
                "VALUES ('wb', 't', 'VIDEO_READY', 'whiteboard', '/a.mp3', ?, ?)", (NOW, NOW))
    con.commit()
    con.close()
    code, _, _ = _run(upgrade, env, no_stop=True)
    assert code == 0


def test_the_retired_styles_migration_constant_names_the_real_migration(upgrade):
    from tubematic_core import db as tdb_real
    names = {m.version: m.name for m in tdb_real.discover()}
    assert names[upgrade.RETIRED_STYLES_MIGRATION] == "retired_styles"


# ── Stick Explainer is removed (TMDEV-264) ─────────────────────────────────

def _before_stick_removal(upgrade, env, *videos):
    con = sqlite3.connect(env.db_path)
    con.execute("DELETE FROM schema_migrations WHERE version >= ?", (upgrade.STICK_REMOVAL_MIGRATION,))
    for vid, status in videos:
        con.execute("INSERT INTO videos (id, topic, status, visual_style, voice_file_path, created_at, "
                    "updated_at) VALUES (?, ?, ?, 'stick', '/jobs/a.mp3', ?, ?)",
                    (vid, f"topic {vid}", status, NOW, NOW))
    con.commit()
    con.close()


def test_no_stop_is_refused_while_the_stick_removal_is_pending(upgrade, env):
    _before_stick_removal(upgrade, env)
    code, order, rep = _run(upgrade, env, no_stop=True)
    assert code == 1
    assert order == []
    assert "--no-stop" in rep.text() and "Stick Explainer" in rep.text()


def test_a_voiced_stick_video_does_not_refuse_the_upgrade(upgrade, env):
    """Migration 0034 keeps its voice and render (it becomes a mixed-scenes
    video), so nothing is charged again and there is nothing to ask."""
    _before_stick_removal(upgrade, env, ("ready", "VIDEO_READY"), ("voiced", "VOICE_READY"))
    code, order, rep = _run(upgrade, env)
    assert code == 0
    assert "--force" not in rep.text()
    assert _index(order, "docker compose stop") < _index(order, "docker compose up -d")


def test_the_stick_removal_constant_names_the_real_migration(upgrade):
    from tubematic_core import db as tdb_real
    names = {m.version: m.name for m in tdb_real.discover()}
    assert names[upgrade.STICK_REMOVAL_MIGRATION] == "remove_stick"


# ── Process Cast, Comic Panels, Archive and Engraving are removed (TMDEV-265) ──

STILL_STYLES = [("process_cast", "Process Cast"), ("comic_panels", "Comic Panels"),
                ("archive_engraving", "Archive and Engraving")]


def _before_still_styles(upgrade, env, *videos, applied=34):
    con = sqlite3.connect(env.db_path)
    con.execute("DELETE FROM schema_migrations WHERE version > ?", (applied,))
    for vid, status, style, voiced in videos:
        con.execute("INSERT INTO videos (id, topic, status, visual_style, voice_file_path, created_at, "
                    "updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (vid, f"topic {vid}", status, style, "/jobs/a.mp3" if voiced else "", NOW, NOW))
    con.commit()
    con.close()


@pytest.mark.parametrize("style, label", STILL_STYLES)
def test_a_voiced_video_in_a_style_0035_removes_refuses_the_upgrade(upgrade, env, style, label):
    _before_still_styles(upgrade, env, ("v", "VIDEO_READY", style, True))
    code, order, rep = _run(upgrade, env)
    assert code == 1
    assert order == []
    text = rep.text()
    assert f"topic v (VIDEO_READY, {label})" in text and "--force" in text and "charged" in text
    # 0032 has already run here, so its styles are not named as removed by this version
    assert "Process Cast, Comic Panels and Archive and Engraving styles" in text and "Whiteboard" not in text


def test_an_upgrade_past_both_removals_lists_every_video_once(upgrade, env):
    _before_still_styles(upgrade, env, ("wb", "VOICE_READY", "whiteboard", True),
                         ("pc", "VIDEO_READY", "process_cast", True), applied=31)
    code, order, rep = _run(upgrade, env)
    assert code == 1
    assert order == []
    text = rep.text()
    assert text.count("topic wb (VOICE_READY, Whiteboard)") == 1
    assert text.count("topic pc (VIDEO_READY, Process Cast)") == 1
    assert "System Flow, Terminal Doc, Whiteboard, Process Cast, Comic Panels and Archive and Engraving" in text


def test_force_goes_past_the_0035_gate_after_saying_what_it_costs(upgrade, env):
    _before_still_styles(upgrade, env, ("v", "VOICE_READY", "comic_panels", True))
    code, order, rep = _run(upgrade, env, force=True)
    assert code == 0
    assert "topic v (VOICE_READY, Comic Panels)" in rep.text() and "charged again by ElevenLabs" in rep.text()
    assert _index(order, "docker compose stop") < _index(order, "docker compose up -d")


def test_unvoiced_and_finished_videos_in_a_style_0035_removes_do_not_refuse(upgrade, env):
    _before_still_styles(upgrade, env, ("script", "SCRIPT_READY", "process_cast", False),
                         ("pub", "PUBLISHED", "archive_engraving", True),
                         ("later", "SCHEDULED", "comic_panels", True))
    code, _, rep = _run(upgrade, env)
    assert code == 0
    assert "--force" not in rep.text()


def test_no_stop_is_refused_while_0035_is_pending(upgrade, env):
    _before_still_styles(upgrade, env)
    code, order, rep = _run(upgrade, env, no_stop=True)
    assert code == 1
    assert order == []
    assert "--no-stop" in rep.text() and "Process Cast" in rep.text()


def test_once_0035_has_run_nothing_is_checked(upgrade, env):
    con = sqlite3.connect(env.db_path)
    con.execute("INSERT INTO videos (id, topic, status, visual_style, voice_file_path, created_at, updated_at) "
                "VALUES ('v', 't', 'VIDEO_READY', 'process_cast', '/a.mp3', ?, ?)", (NOW, NOW))
    con.commit()
    con.close()
    code, _, _ = _run(upgrade, env, no_stop=True)
    assert code == 0


# ── Freestyle replaces Auto (TMDEV-270) ──────────────────────────────────────

def test_no_stop_is_refused_while_the_freestyle_migration_is_pending(upgrade, env):
    _before_still_styles(upgrade, env, applied=upgrade.FREESTYLE_MIGRATION - 1)
    assert upgrade.FREESTYLE_MIGRATION == 36
    code, order, rep = _run(upgrade, env, no_stop=True)
    assert code == 1
    assert order == []
    assert "--no-stop" in rep.text() and "Freestyle" in rep.text()


def test_a_normal_upgrade_over_a_pending_freestyle_migration_has_nothing_to_refuse(upgrade, env):
    """The migration rewrites 'auto' and discards nothing paid for: no --force prompt."""
    _before_still_styles(upgrade, env, ("v", "VOICE_READY", "auto", True), applied=upgrade.FREESTYLE_MIGRATION - 1)
    code, order, rep = _run(upgrade, env)
    assert code == 0
    assert "--force" not in rep.text()
    assert _index(order, "docker compose stop") < _index(order, "docker compose up -d")


def test_no_stop_is_not_refused_for_freestyle_once_the_migration_has_run(upgrade, env):
    con = sqlite3.connect(env.db_path)
    applied = con.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0]
    con.close()
    assert applied >= upgrade.FREESTYLE_MIGRATION
    code, _, rep = _run(upgrade, env, no_stop=True)
    assert code == 0
    assert "Freestyle" not in rep.text()


def test_the_freestyle_constant_names_the_real_migration(upgrade):
    from tubematic_core import db as tdb_real
    names = {m.version: m.name for m in tdb_real.discover()}
    assert names[upgrade.FREESTYLE_MIGRATION] == "freestyle"


def test_every_gated_removal_is_a_real_migration_that_can_list_its_videos(upgrade):
    from tubematic_core import db as tdb_real
    migrations = {m.version: m for m in tdb_real.discover()}
    assert migrations[upgrade.STILL_STYLES_MIGRATION].name == "remove_still_styles"
    for version in upgrade.VOICED_REMOVALS:
        assert "def voiced_videos(con)" in migrations[version].path.read_text(encoding="utf-8")


def test_the_upgrade_creates_missing_tokens_before_up(upgrade, env):
    """Compose refuses to start a service whose token file is missing."""
    from tubematic_core import auth
    for name in auth.SECRET_NAMES:
        (env.secrets / name).unlink()
    code, order, _ = _run(upgrade, env)
    assert code == 0
    assert order.index(str(env.secrets)) < _index(order, "docker compose up -d")


def test_an_agent_redeployed_without_its_token_is_stranded(upgrade, env, monkeypatch):
    monkeypatch.setattr(agent_install, "deploy", lambda *a, **k: Path("/tmp/ws"))
    monkeypatch.setattr(checks, "_mcp_auth_wired", lambda *a: False)
    _agent(env.db_path, "claude", "/bin/sh")
    rep = _Rep()
    assert upgrade._redeploy_agents(Executor(dry_run=False), rep, env.db_path) == ["claude"]
    assert "carries no token" in rep.text()


def test_a_correctly_redeployed_agent_is_not_stranded(upgrade, env, monkeypatch):
    monkeypatch.setattr(agent_install, "deploy", lambda *a, **k: Path("/tmp/ws"))
    _agent(env.db_path, "claude", "/bin/sh")
    assert upgrade._redeploy_agents(Executor(dry_run=False), _Rep(), env.db_path) == []


# ── Removed GifFX component ──────────────────────────────────────────────────
# The renderer bundles every generated scene together, so one scene importing
# the removed GifFX component fails every render on the install. The upgrade
# refuses before anything changes; a scene-config naming it only loses that
# overlay on a re-render (an unloadable scene is skipped), so that one warns.

def _scene(env, rel, text):
    path = env.data_root / "scenes" / "generated" / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _scene_config(env, vid, text):
    path = env.data_root / "jobs" / vid / "scene-config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_a_scene_importing_giffx_refuses_before_anything_changes(upgrade, env):
    bad = _scene(env, "vid_aaaaaaaaaaaa/confetti.tsx",
                 'import GifFX from "../../installed/GifFX";\nexport default GifFX;\n')
    code, order, rep = _run(upgrade, env)
    assert code == 1
    assert order == []
    assert str(bad) in rep.text() and "GifFX" in rep.text()


def test_clean_generated_scenes_pass(upgrade, env):
    _scene(env, "vid_aaaaaaaaaaaa/intro.tsx",
           'import ImageFX from "../../installed/ImageFX";\nexport default ImageFX;\n')
    _scene(env, "legacy-flat.tsx", "export default () => null;\n")
    code, _, rep = _run(upgrade, env)
    assert code == 0
    assert "GifFX" not in rep.text()


def test_no_generated_scenes_directory_passes(upgrade, env):
    code, _, _ = _run(upgrade, env)
    assert code == 0


def test_a_scene_config_naming_giffx_only_warns(upgrade, env):
    cfg = _scene_config(env, "vid_bbbbbbbbbbbb",
                        json.dumps({"scenes": [{"type": "generated", "src": "GifFX",
                                                "source": "installed"}]}))
    _scene_config(env, "vid_cccccccccccc",
                  json.dumps({"scenes": [{"type": "generated", "src": "ImageFX"}]}))
    code, order, rep = _run(upgrade, env)
    assert code == 0
    assert order != []
    warned = [m for k, m in rep.lines if k == "warn" and "GifFX" in m]
    assert warned and str(cfg) in warned[0]
    assert "vid_cccccccccccc" not in rep.text()


@pytest.mark.parametrize("line", [
    'import GifFX from "../../installed/./GifFX";',
    'import GifFX from "../../installed//GifFX";',
    'import GifFX from "../../installed/GifFX.tsx";',
    "import GifFX from '../../installed/sub/../GifFX';",
    'import {\n  default as GifFX,\n} from\n  "../../installed/GifFX";',
    'export { default } from "../../installed/GifFX";',
    'import "../../installed/GifFX";',
    'const G = React.lazy(() => import("../../installed/GifFX"));',
    'const G = import(\n  `../../installed/GifFX`\n);',
    'const G = require("../../installed/GifFX").default;',
    # Comments between the tokens, which TypeScript accepts.
    'import GifFX from /* comment */ "../../installed/GifFX";',
    'const GifFX = import/* comment */("../../installed/GifFX");',
    'const GifFX = require/* comment */("../../installed/GifFX");',
    'import GifFX from // where it lives\n  "../../installed/GifFX";',
    'const G = import(/* webpackChunkName: "gif" */ "../../installed/GifFX");',
    # A "//" inside a string is not a comment: the import after it still counts.
    'const u = "https://example.com"; import GifFX from "../../installed/GifFX";',
    'import type { GifFXProps } from "../../installed/GifFX";',
    # String escapes, decoded to the value the bundler resolves.
    'import GifFX from "../../installed/\\u0047ifFX";',
    'import GifFX from "../../installed/\\u{47}ifFX";',
    'import GifFX from "../../installed/\\x47ifFX";',
    'import GifFX from "../../installed/\\GifFX";',
    'import GifFX from "../../installed/Gif\\\nFX";',
    'const G = require(`../../installed/\\u0047ifFX`);',
    # Computed paths: webpack folds the constant parts, or builds a context
    # module over installed/ that holds GifFX.
    'const G = require("../../installed/" + "GifFX");',
    'const G = import("../../installed/" + "GifFX");',
    'const G = import(`../../installed/${"GifFX"}`);',
    'const base = "../../installed/"; const G = require(base + "GifFX");',
    # Other call shapes webpack treats as require(): parenthesised, optional,
    # and its resolve APIs, which still add the module to the bundle.
    'const G = (require)("../../installed/GifFX");',
    'const G = ((require))("../../installed/GifFX");',
    'const G = require?.("../../installed/GifFX");',
    'const G = require.resolve("../../installed/GifFX");',
    'const G = require.resolveWeak("../../installed/GifFX");',
    'const G = require /* c */ . resolve("../../installed/" + "GifFX");',
    # Its bracket spellings, which webpack bundles the same way.
    'const G = require["resolve"]("../../installed/GifFX");',
    'const G = require["resolveWeak"]("../../installed/GifFX");',
    'const G = (require)["resolve"]("../../installed/GifFX");',
    "const G = require /* a */ [ /* b */ `resolve` /* c */ ] /* d */ (\"../../installed/GifFX\");",
    # Any other key, literal or not, is not told apart from those: a call on
    # it refuses when its argument names GifFX (fail closed).
    'const G = require["cache"]("../../installed/GifFX");',
    'const G = require[key]("../../installed/GifFX");',
    # A method named require on another object is not webpack's require, but
    # the check does not tell them apart: it fails closed and refuses.
    'const G = loader.require("../../installed/GifFX");',
])
def test_every_spelling_of_a_giffx_import_refuses(upgrade, env, line):
    """The module specifier is what the bundler resolves, so it is what is
    normalised and compared — not a literal substring of the file."""
    bad = _scene(env, "vid_aaaaaaaaaaaa/confetti.tsx", line + "\nexport default null;\n")
    code, order, rep = _run(upgrade, env)
    assert code == 1 and order == []
    assert str(bad) in rep.text()


def test_a_component_merely_named_like_giffx_passes(upgrade, env):
    """Resolution is case-sensitive on Linux, and a name that only contains
    GifFX is a different module."""
    _scene(env, "vid_aaaaaaaaaaaa/a.tsx",
           'import X from "../../installed/GifFXLegacy";\n'
           'import Y from "./GifFX";\n'
           '// GifFX used to live in installed/GifFX\nexport default X;\n')
    code, _, _ = _run(upgrade, env)
    assert code == 0


@pytest.mark.parametrize("line", [
    'const G = import("./" + "GifFX");',
    'const G = import(`./${"GifFX"}`);',
])
def test_a_computed_path_naming_a_local_giffx_refuses(upgrade, env, line):
    """A known limitation, kept on purpose: a computed path is not resolved, so
    one that only names a sibling ./GifFX refuses like one naming
    installed/GifFX. The static `import Y from "./GifFX"` passes (above)."""
    bad = _scene(env, "vid_aaaaaaaaaaaa/a.tsx", line + "\nexport default null;\n")
    code, order, rep = _run(upgrade, env)
    assert code == 1 and order == []
    assert str(bad) in rep.text()


def test_every_scene_in_the_repository_scans_clean(upgrade):
    """The lexer reads every .tsx this repository ships — installed
    components, examples, the renderer — without a false refusal."""
    tsx = []
    for root, dirs, files in os.walk(REPO_ROOT):
        dirs[:] = [d for d in dirs if d not in ("node_modules", ".git", ".worktrees")]
        tsx += [Path(root, f) for f in files if f.endswith(".tsx")]
    assert len(tsx) > 50
    for path in tsx:
        assert upgrade._imports_giffx(path.read_text()) is False, path


@pytest.mark.parametrize("text", [
    'const u = "https://example.com/a"; // a comment\n'
    'import ImageFX from "../../installed/ImageFX";\nexport default ImageFX;\n',
    '// was GifFX\nimport ImageFX from "../../installed/ImageFX";\n',
    '/* GifFX, before it was removed */ import X from "../../installed/GifFXNew";\n',
    'const dash = "\\u2014"; import ImageFX from "../../installed/ImageFX";\n',
    # The whole old import, kept as a note: a comment or a string imports nothing.
    '// import GifFX from "../../installed/GifFX";\n'
    'import ImageFX from "../../installed/ImageFX";\n',
    '/* const G = import("../../installed/GifFX"); */\nexport default null;\n',
    '/*\n * Was: import GifFX from "../../installed/GifFX";\n */\nexport default null;\n',
    'const note = \'import GifFX from "../../installed/GifFX"\';\n',
    'const doc = `import GifFX from "../../installed/GifFX"`;\n',
    'const where = "../../installed/GifFX"; // a path in a string imports nothing\n',
    'const G = import("../../installed/" + "ImageFX");\n',
    # A bracket key is not a module path, and only require's own key counts.
    'delete require["cache"]["../../installed/GifFX"];\n',
    'const m = require["cache"]("./local");\n',
    'const r = registry["resolve"]("../../installed/GifFX");\n',
])
def test_text_that_only_mentions_giffx_passes(upgrade, env, text):
    """Negative controls: a string holding "//", a comment naming GifFX, a
    different module, an ordinary escape in a string, and the whole old import
    kept in a comment or a string all leave the upgrade alone."""
    _scene(env, "vid_aaaaaaaaaaaa/a.tsx", text)
    code, _, rep = _run(upgrade, env)
    assert code == 0
    assert "GifFX" not in rep.text()


@pytest.mark.parametrize("line", [
    'import X from "../../installed/\\8ifFX";',
    'import X from "../../installed/\\x4";',
    'import X from "../../installed/\\u{110000}";',
    'const X = require("../../installed/" + "\\8ifFX");',
])
def test_a_module_path_that_cannot_be_decoded_refuses(upgrade, env, line):
    """An escape the upgrade cannot decode could be hiding installed/GifFX,
    so it fails closed. TypeScript rejects these escapes too."""
    bad = _scene(env, "vid_aaaaaaaaaaaa/odd.tsx", line + "\nexport default X;\n")
    code, order, rep = _run(upgrade, env)
    assert code == 1 and order == []
    assert str(bad) in rep.text() and "decode" in rep.text()


_JSX_SCENE = (
    'import ImageFX from "../../installed/ImageFX";\n'
    "export default () => (\n"
    "  <AbsoluteFill>\n"
    "    <p>Don't panic: every file in src/* is `fine</p>\n"
    "    <a href=\"https://example.com\">https://example.com</a>\n"
    "  </AbsoluteFill>\n"
    ");\n")


@pytest.mark.parametrize("text, refuses", [
    # JSX text is not code: its apostrophe, backtick and "/*" open nothing, so a real import after it is still found ...
    (_JSX_SCENE + 'const G = require("../../installed/GifFX");\n', True),
    # ... and without one the scene passes, even with the old import kept as
    # a note after the text (read as code, its "/*" would run to the end).
    (_JSX_SCENE, False),
    (_JSX_SCENE + '// Was: import GifFX from "../../installed/GifFX";\n', False),
    # A regex holding a quote or a backtick is not a string or a template.
    ("const q = /'/g;\nconst G = require(\"../../installed/GifFX\");\n", True),
    ("const t = /`/;\n// import GifFX from \"../../installed/GifFX\"\nexport default t;\n",
     False),
    # A misread the lexer cannot place errs only towards refusing: a stray
    # quote never hides the lines after it ...
    ("const n = 1 <p>don't</p>;\nconst G = require(\"../../installed/GifFX\");\n", True),
    # JSX text is lexed as code in case it was code misread as JSX: import
    # words alone pass, but a call cut off by a `{…}` cannot be judged and
    # refuses.
    ("export default () => <p>Import from a file, then require it.</p>;\n", False),
    ("export default () => <p>Use require({path}) here.</p>;\n", True),
    # So does text ending in `import` or `require` (a word awaiting its path
    # or call) at a tag or a `{…}`: a known cost, kept on purpose, since the
    # rest of that call is not lexed as code. `from` before `{…}` is ordinary
    # prose, and passes.
    ("export default () => <p>The modules you require.</p>;\n", True),
    ("export default () => <p>Packets from {src} to {dst}</p>;\n", False),
])
def test_jsx_text_and_regexes_never_hide_an_import(upgrade, env, text, refuses):
    path = _scene(env, "vid_aaaaaaaaaaaa/a.tsx", text)
    code, order, rep = _run(upgrade, env)
    if refuses:
        assert code == 1 and order == [] and str(path) in rep.text()
    else:
        assert code == 0 and "GifFX" not in rep.text()


# TSX reads `<T,>`, `<T = …>` and `<T extends …>` as a generic arrow's type
# parameters; the lexer must stay in code after them. A bare `<T>` is JSX in
# TSX (it does not compile), so it stands for text the lexer misreads as JSX:
# that is still lexed as code, so a misreading neither hides an import nor
# refuses a note.
_GENERIC_HEADS = [
    "const id = <T extends unknown>(x: T) => x; // it's\n",
    "const id = <T,>(x: T) => x; // it's\n",
    "const id = <T extends object = {}>(x: T) => x; // it's\n",
    "const id = <const T extends readonly string[]>(x: T) => x; // it's\n",
    # A type parameter may start with any Unicode letter.
    "const id = <É extends unknown>(x: É) => x; // it's\n",
    "const id = <T>(x: T) => x; // it's\n",
]


@pytest.mark.parametrize("head", _GENERIC_HEADS)
@pytest.mark.parametrize("body, refuses", [
    ('const G = require("../../installed/GifFX");\n', True),
    ('const G = require("../../installed/\\u0047ifFX");\n', True),
    ('const G = require("../../installed/" + "Gif" + "FX");\n', True),
    ('const G = import(`../../installed/${"GifFX"}`);\n', True),
    ('// import GifFX from "../../installed/GifFX";\nexport default id;\n', False),
    ('/* const G = require("../../installed/GifFX"); */\nexport default id;\n', False),
    ('const note = \'import GifFX from "../../installed/GifFX"\';\n', False),
    ("export default id;\n", False),
])
def test_an_import_after_a_generic_arrow_is_still_judged_as_code(upgrade, head, body, refuses):
    assert upgrade._imports_giffx(head + body) is refuses


@pytest.mark.parametrize("head", _GENERIC_HEADS[:-1])
def test_code_after_a_generic_arrow_is_not_read_as_jsx(upgrade, head):
    """Misread as JSX text, this call would be cut off at its `{` and refuse
    (as it does after the bare `<T>`)."""
    body = 'const G = require(pick({ name: "ImageFX" }));\n'
    assert upgrade._imports_giffx(head + body) is False
    assert upgrade._imports_giffx(_GENERIC_HEADS[-1] + body) is True


# Code misread as JSX text is lexed in chunks, split at every "<" and "{" —
# even one inside a comment or a bracket key. A chunk that ends between an
# import word and its path or call cannot be judged, so it refuses.
@pytest.mark.parametrize("head", ["const id = <É extends unknown>(x: É) => x;\n",
                                  "const id = <T>(x: T) => x;\n"])
@pytest.mark.parametrize("body", [
    'const G = require /* < */ ("../../installed/GifFX");\n',
    'const G = import /* { */ ("../../installed/GifFX");\n',
    'const G = require // <\n  ("../../installed/GifFX");\n',
    'const G = require /* < */ .resolve("../../installed/GifFX");\n',
    'const G = require["<"]("../../installed/GifFX");\n',
    'import G from /* < */ "../../installed/GifFX";\n',
    'import G from // <\n  "../../installed/GifFX";\n',
])
def test_an_import_split_inside_misread_jsx_refuses(upgrade, head, body):
    assert upgrade._imports_giffx(head + body) is True


# JSX text after a comparison (`1 <p>`) is read as code, so its "/*" or
# backtick never closes. The rest of the file is lexed as code, not skipped
# and not searched as raw text.
@pytest.mark.parametrize("head", ["const n = 1 <p>src/* x</p>;\n",
                                  "const n = 1 <p>it's `x</p>;\n",
                                  # an attribute value, a closing tag that never closes
                                  "export default () => <a title='x>;\n",
                                  "const id = <T>(x: T) => x </ 1;\n"])
@pytest.mark.parametrize("body, refuses", [
    ('const G = require("../../installed/\\u0047ifFX");\n', True),
    ('const G = require("../../installed/" + "Gif" + "FX");\n', True),
    ('// import GifFX from "../../installed/GifFX";\nexport default n;\n', False),
    ('const note = \'import GifFX from "../../installed/GifFX"\';\n', False),
])
def test_a_comment_template_or_tag_that_never_closes_hides_nothing(upgrade, head, body,
                                                                    refuses):
    assert upgrade._imports_giffx(head + body) is refuses


def test_an_unreadable_generated_scene_refuses(upgrade, env, monkeypatch):
    """It cannot be checked, so the upgrade fails closed, and says how to make
    the root-owned 0600 scenes 2.1.0 and 2.1.1 wrote readable."""
    bad = _scene(env, "vid_aaaaaaaaaaaa/locked.tsx", "export default null;\n")
    real = Path.read_text
    def read_text(self, *a, **k):
        if self == bad:
            raise PermissionError(13, "Permission denied")
        return real(self, *a, **k)
    monkeypatch.setattr(Path, "read_text", read_text)
    code, order, rep = _run(upgrade, env)
    assert code == 1 and order == []
    assert str(bad) in rep.text()
    assert "-perm 600 -exec chmod 664 {} +" in rep.text()
    assert "could not compile" not in rep.text()


def test_a_scene_written_during_the_build_refuses_before_the_stop(upgrade, env, monkeypatch):
    """The old MCP server keeps serving through the build and can still write
    a GifFX scene. The check runs again, under the poll lock, after the last
    work gate — before anything is stopped."""
    def fetch_then_a_scene_lands(ex, rep, mode):
        ex.intents.append(Intent("step", "fetch"))
        _scene(env, "vid_dddddddddddd/late.tsx",
               'import GifFX from "../../installed/GifFX";\nexport default GifFX;\n')
    monkeypatch.setattr(upgrade, "_fetch_images", fetch_then_a_scene_lands)
    code, order, rep = _run(upgrade, env)
    assert code == 1
    assert "fetch" in order
    assert not any("docker compose stop" in d or "up -d" in d for d in order)
    assert "late.tsx" in rep.text()


def test_a_scene_written_during_the_build_refuses_under_no_stop(upgrade, env, monkeypatch):
    def fetch_then_a_scene_lands(ex, rep, mode):
        ex.intents.append(Intent("step", "fetch"))
        _scene(env, "vid_dddddddddddd/late.tsx", 'import G from "../../installed/GifFX";\n')
    monkeypatch.setattr(upgrade, "_fetch_images", fetch_then_a_scene_lands)
    code, order, rep = _run(upgrade, env, no_stop=True)
    assert code == 1
    assert not any("up -d" in d for d in order)


# ── GPU override (TMDEV-178) ─────────────────────────────────────────────────

def _gpu_override(monkeypatch, tmp_path, *, runtime=True, gpus=True):
    """A GPU override on disk, plus fakes for the two host probes it is
    checked against: the `nvidia` Docker runtime and nvidia-smi."""
    from onboard import gpu
    the_gpu = gpu.Gpu(0, "GPU-1111", "NVIDIA GeForce GTX 1650", 4096, "595.91.07")
    path = tmp_path / "compose.gpu.json"
    path.write_text(gpu.render_override(the_gpu, [the_gpu]))
    monkeypatch.setattr(gpu, "OVERRIDE_PATH", path)
    monkeypatch.setattr(gpu, "docker_has_nvidia_runtime", lambda run=None: runtime)
    monkeypatch.setattr(gpu, "list_gpus", lambda run=None: [the_gpu] if gpus else [])
    return path


@pytest.mark.parametrize("runtime,gpus,needle", [
    (False, True, "no `nvidia` runtime"),
    (True, False, "no longer on this machine"),
])
def test_an_unusable_gpu_override_refuses_before_anything_changes(
        upgrade, env, monkeypatch, tmp_path, runtime, gpus, needle):
    """`up` cannot create a container whose GPU Docker cannot hand over, so an
    upgrade that went ahead would stop the stack and then fail to start it."""
    _gpu_override(monkeypatch, tmp_path, runtime=runtime, gpus=gpus)
    code, order, rep = _run(upgrade, env)
    assert code == 1
    assert order == []
    assert needle in rep.text()
    assert "python3 onboard.py --step gpu" in rep.text()


def test_a_usable_gpu_override_is_carried_into_start(upgrade, env, monkeypatch, tmp_path):
    """The override lives under the data root, not the install, so the new
    install's `up` must name it — or the upgrade silently drops the GPU."""
    path = _gpu_override(monkeypatch, tmp_path)
    code, order, rep = _run(upgrade, env)
    assert code == 0, rep.text()
    up = next(d for d in order if " up -d" in d)
    assert f"-f {path}" in up


def test_without_an_override_start_is_the_bare_compose_up(upgrade, env):
    code, order, rep = _run(upgrade, env)
    assert code == 0, rep.text()
    assert any(d.startswith("docker compose up -d") for d in order)
    assert not any("compose.gpu.json" in d for d in order)


# ── Remote-renderers override (TMDEV-190) ────────────────────────────────────

@pytest.mark.parametrize("text", [
    "{ not json",
    # Compose parses these, but port 0 publishes a random port and 70000 fails
    # the `up` in "Start", after the stack is already stopped.
    json.dumps({"services": {"tubematic-api": {"ports": ["0.0.0.0:0:4443"]}}}),
    json.dumps({"services": {"tubematic-api": {"ports": ["0.0.0.0:70000:4443"]}}}),
    json.dumps({"services": {"tubematic-api": {"ports": ["0.0.0.0:4443:4443", "0.0.0.0:4443:4443"]}}}),
    json.dumps({"services": {"tubematic-api": {"ports": ["0.0.0.0:4443:4443", "[::]:9443:4443"]}}}),
])
def test_a_broken_renderers_override_refuses_before_anything_changes(upgrade, env, text):
    """Compose cannot parse it, or would publish something other than the one
    port the step chose, so the `up` in "Start" would fail (or misbehave)
    after the stack is already stopped."""
    from onboard import remote_renderers
    remote_renderers.override_path().write_text(text)
    code, order, rep = _run(upgrade, env)
    assert code == 1
    assert order == []
    assert "python3 onboard.py --step renderers" in rep.text()
    assert "Nothing was stopped" in rep.text()


def test_the_renderers_override_is_carried_into_start(upgrade, env):
    """It lives under the data root, not the install, so the new install's
    `up` must name it — or the upgrade silently closes the gateway's port and
    every remote renderer goes offline."""
    from onboard import remote_renderers
    path = remote_renderers.override_path()
    path.write_text(remote_renderers.render_override(4443))
    code, order, rep = _run(upgrade, env)
    assert code == 0, rep.text()
    up = next(d for d in order if " up -d" in d)
    assert f"-f {path}" in up


def test_both_overrides_are_carried_gpu_first(upgrade, env, monkeypatch, tmp_path):
    from onboard import remote_renderers
    gpu_path = _gpu_override(monkeypatch, tmp_path)
    renderers_path = remote_renderers.override_path()
    renderers_path.write_text(remote_renderers.render_override(4443))
    code, order, rep = _run(upgrade, env)
    assert code == 0, rep.text()
    up = next(d for d in order if " up -d" in d)
    assert up.index(f"-f {gpu_path}") < up.index(f"-f {renderers_path}")


# ── Old images (TMDEV-192) ───────────────────────────────────────────────────

class _RmEx:
    """Records `docker image rm` calls; refuses the targets in `refuse`."""
    def __init__(self, refuse=()):
        self.refuse = set(refuse)
        self.calls = []

    def run(self, cmd, **kw):
        import subprocess
        self.calls.append(cmd)
        if cmd[-1] in self.refuse:
            return subprocess.CompletedProcess(cmd, 1, stdout="",
                                               stderr="Error: conflict: image is being used")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")


OLD = [{"id": "sha256:old1", "refs": ["ghcr.io/o/tubematic-backend:2.0.0"], "bytes": 2 * 1024**3},
       {"id": "sha256:old2", "refs": [], "bytes": 300 * 1024**2}]


def _finish(upgrade, tmp_path, *, healthy=True, dry_run=False, old=OLD, refuse=(),
            totals=(None, None)):
    rep, ex, refreshed = _Rep(), _RmEx(refuse), []
    answers = iter(totals)
    upgrade._finish_images(ex, rep, tmp_path, healthy=healthy, dry_run=dry_run,
                           find=lambda: old,
                           refresh=lambda *a: refreshed.append(a),
                           total=lambda: next(answers))
    return ex, rep, refreshed


def test_a_successful_upgrade_removes_old_images_by_tag_or_id(upgrade, tmp_path):
    ex, rep, refreshed = _finish(upgrade, tmp_path)
    assert ex.calls == [["docker", "image", "rm", "ghcr.io/o/tubematic-backend:2.0.0"],
                        ["docker", "image", "rm", "sha256:old2"]]
    assert "Removed 2 old images (about 2.3 GB freed)" in rep.text()
    assert all("-f" not in c and "--force" not in c for c in ex.calls)
    assert refreshed == [(tmp_path, upgrade.REPO_ROOT)]


def test_freed_space_counts_layers_only_the_old_images_shared(upgrade, tmp_path):
    # The two images' own sizes add to 2.3 GB; the machine's image total fell by
    # 3 GB, because a layer both of them used went too.
    _, rep, _ = _finish(upgrade, tmp_path, totals=(10 * 1024**3, 7 * 1024**3))
    assert "about 3.0 GB freed" in rep.text()


def test_a_rounded_total_never_reports_less_than_the_images_own_sizes(upgrade, tmp_path):
    _, rep, _ = _finish(upgrade, tmp_path, totals=(10 * 1024**3, 9 * 1024**3))
    assert "about 2.3 GB freed" in rep.text()


def test_an_upgrade_that_needs_attention_keeps_the_old_images(upgrade, tmp_path):
    ex, rep, refreshed = _finish(upgrade, tmp_path, healthy=False)
    assert ex.calls == [] and refreshed == []
    assert "Old images kept" in rep.text()


def test_a_dry_run_removes_nothing_and_says_what_would_happen(upgrade, tmp_path):
    def boom():
        raise AssertionError("a dry run must not even look for old images")
    rep = _Rep()
    upgrade._finish_images(_RmEx(), rep, tmp_path, healthy=True, dry_run=True, find=boom,
                           refresh=lambda *a: (_ for _ in ()).throw(AssertionError()))
    assert "[dry-run]" in rep.text()


def test_a_refused_image_is_a_warning_and_the_rest_still_go(upgrade, tmp_path):
    ex, rep, refreshed = _finish(upgrade, tmp_path,
                                 refuse={"ghcr.io/o/tubematic-backend:2.0.0"})
    assert len(ex.calls) == 2
    warnings = [m for k, m in rep.lines if k == "warn"]
    assert len(warnings) == 1 and "being used" in warnings[0]
    assert "Removed 1 old image (about 300.0 MB freed)" in rep.text()
    assert refreshed  # still re-measured


def test_nothing_old_removes_nothing(upgrade, tmp_path):
    ex, rep, refreshed = _finish(upgrade, tmp_path, old=[])
    assert ex.calls == []
    assert "No old images" in rep.text()
    assert refreshed


def test_an_unwritable_snapshot_is_a_warning_not_a_failure(upgrade, tmp_path):
    rep = _Rep()
    def refresh(*a):
        raise PermissionError("data/ is root-owned")
    upgrade._finish_images(_RmEx(), rep, tmp_path, healthy=True, dry_run=False,
                           find=lambda: [], refresh=refresh, total=lambda: None)
    assert "disk-usage figure" in rep.text()


def test_the_upgrade_reports_the_old_image_step_after_the_result(upgrade, env):
    code, _, rep = _run(upgrade, env)
    assert code == 0
    assert "[dry-run] once the upgrade succeeds" in rep.text()


def test_a_stranded_agent_reaches_the_image_step_as_unhealthy(upgrade, env, monkeypatch):
    seen = []
    monkeypatch.setattr(upgrade, "_finish_images",
                        lambda ex, rep, root, **kw: seen.append(kw["healthy"]))
    monkeypatch.setattr(upgrade, "_redeploy_agents", lambda *a: ["claude"])
    code, _, _ = _run(upgrade, env)
    assert seen == [False]
    assert code == 1


def test_a_failed_upgrade_never_reaches_the_image_step(upgrade, env, monkeypatch):
    seen = []
    monkeypatch.setattr(upgrade, "_finish_images", lambda *a, **kw: seen.append(kw))
    def fail(*a, **kw):
        raise RuntimeError("compose up failed")
    monkeypatch.setattr(stack, "start", fail)
    code, _, _ = _run(upgrade, env)
    assert code == 1
    assert seen == []


# ── Installed external styles (TMDEV-252) ────────────────────────────────────
# A package targets one scene API. After an upgrade that moves it, or with a
# package that broke, the style is unavailable in the pickers with its reason;
# the upgrade says which ones, and never refuses for them.

def _external_package(env, sid, scene_api=None):
    import importlib
    ext = importlib.import_module("tubematic_core.external_styles")
    d = env.data_root / "styles" / sid
    (d / "guide").mkdir(parents=True)
    (d / "components").mkdir()
    pack = json.loads((REPO_ROOT / "tubematic_core" / "style_packs" / "night_signal.json").read_text())
    pack.update(id=sid, order=9000, inserts={"host": False}, mascot=False, preview=sid,
                authoring_skill=ext.AUTHORING_SKILL,
                external={"version": "1", "author": "a", "source": "s", "licence": "MIT",
                          "scene_api": scene_api or ext.SCENE_API, "props_key": "k"})
    pack["messages"] = dict(pack["messages"], inserts="No inserts.")
    pack.pop("sound", None)  # its events read nightSignal's props, not this package's props_key
    pack.pop("custom_scene", None)  # custom scenes ride the insert layer, which an external style does not host
    (d / "style.json").write_text(json.dumps(pack))
    for name, body in (("schema.json", "{}"), ("guide/guide.md", "#"), ("guide/example-config.json", "{}"),
                       ("components/Main.tsx", "x"), ("preview.mp4", "x"), ("preview.webp", "x")):
        (d / name).write_text(body)
    ext.write_manifest(d)


def test_an_external_style_this_version_cannot_draw_is_named_and_the_upgrade_goes_on(upgrade, env):
    _external_package(env, "ext_good")
    _external_package(env, "ext_old", scene_api=99)
    code, _, rep = _run(upgrade, env)
    assert code == 0
    warned = [m for kind, m in rep.lines if kind == "warn" and "ext_old" in m]
    assert warned and "scene_api" in warned[0]
    assert not any("ext_good" in m for kind, m in rep.lines if kind == "warn")


def test_no_styles_folder_says_nothing_about_external_styles(upgrade, env):
    code, _, rep = _run(upgrade, env)
    assert code == 0 and "external style" not in rep.text().lower()
