"""Onboarding a self-hosted speech server (Chatterbox) as the voice provider.

The install voices with ElevenLabs unless its owner points it at their own
server that answers OpenAI's speech route. These tests guard the whole path:
which questions each provider is asked, the live check of the server (which
must also run when the key is blank, since most servers have none), the voice
joining the roster, and the re-run pre-fills. Each ElevenLabs case is a
negative control: an install that never mentions a speech server must be asked
what it was asked before, and keep its roster as it was.
"""
import json
import sqlite3

import httpx
import pytest

import onboard.actions as actions
from onboard import api_keys, checks
from onboard.api_keys import INVALID, UNKNOWN, VALID, probe_speech_server, resolve_secret
from onboard.config import (
    FIELDS_BY_KEY, MAX_VOICES, OnboardConfig, fields_for_step, load_current_values,
)
from onboard.executor import Executor, NullReporter
from onboard.prompt import (
    SERVER_MODEL_CHOICE, PromptOptions, ask_field, prompt_step,
)
from onboard.steps import STEP_BY_KEY
from tubematic_core import voice_models

KEY = "sk-speech-secret"


# ── The probe ────────────────────────────────────────────────────────────────

def _server(routes, seen=None):
    """A MockTransport answering by path: {path: (status, body)}; body is JSON
    unless it is a str (sent as plain text)."""
    def handle(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        status, body = routes.get(request.url.path, (404, {}))
        if isinstance(body, str):
            return httpx.Response(status, text=body)
        return httpx.Response(status, json=body)
    return httpx.MockTransport(handle)


def _down(request):
    raise httpx.ConnectError("refused")


def test_a_listing_is_valid_and_returns_the_voice_names():
    check, voices = probe_speech_server(
        "http://host:8004", "", transport=_server({"/v1/audio/voices": (200, {"voices": ["Emily.wav", "Adam.wav"]})}))
    assert check.status == VALID
    assert voices == ["Emily.wav", "Adam.wav"]


def test_the_containers_name_for_this_machine_is_checked_at_loopback():
    """host.docker.internal is the address the help text recommends for a
    server on the same machine, and the host running onboarding cannot resolve
    it. The check must not answer "could not reach" for the right address."""
    seen = []
    check, voices = probe_speech_server(
        "http://host.docker.internal:8004", KEY,
        transport=_server({"/v1/audio/voices": (200, ["Emily.wav"])}, seen))
    assert (check.status, voices) == (VALID, ["Emily.wav"])
    assert str(seen[0].url) == "http://127.0.0.1:8004/v1/audio/voices"
    assert seen[0].headers["authorization"] == f"Bearer {KEY}"
    # The check cannot see the containers' own route, and says what it needs.
    assert "0.0.0.0" in check.detail
    # Over https the certificate is for the name, so the name is kept.
    seen.clear()
    probe_speech_server("https://host.docker.internal:8443", "", transport=_server({}, seen))
    assert seen[0].url.host == "host.docker.internal"
    plain, _ = probe_speech_server("http://host:8004", "",
                                   transport=_server({"/v1/audio/voices": (200, ["Emily.wav"])}))
    assert "0.0.0.0" not in plain.detail
    # Host names have no case.
    seen.clear()
    probe_speech_server("http://HOST.Docker.Internal:8004", "", transport=_server({}, seen))
    assert seen[0].url.host == "127.0.0.1"
    # Only that host name: a name that merely starts with it is left alone.
    seen.clear()
    probe_speech_server("http://host.docker.internal.example.com:8004", "",
                        transport=_server({}, seen))
    assert seen[0].url.host == "host.docker.internal.example.com"


def test_the_second_route_is_tried_when_the_first_is_not_a_200():
    seen = []
    check, voices = probe_speech_server(
        "http://host:8004/v1", "",
        transport=_server({"/v1/voices": (200, [{"name": "Emily.wav"}])}, seen))
    assert [r.url.path for r in seen] == ["/v1/audio/voices", "/v1/voices"]
    assert (check.status, voices) == (VALID, ["Emily.wav"])


def test_a_body_that_is_not_json_is_still_valid_with_no_names():
    check, voices = probe_speech_server(
        "http://host:8004", "", transport=_server({"/v1/audio/voices": (200, "<html>hi</html>")}))
    assert check.status == VALID
    assert voices == []


@pytest.mark.parametrize("status", [401, 403])
def test_a_refusal_with_a_key_says_the_server_refused_the_key(status):
    check, voices = probe_speech_server(
        "http://host:8004", KEY, transport=_server({"/v1/audio/voices": (status, {})}))
    assert check.status == INVALID
    assert "refused the key" in check.detail
    assert voices == []


def test_a_refusal_with_no_key_says_the_server_wants_one():
    check, _ = probe_speech_server(
        "http://host:8004", "", transport=_server({"/v1/audio/voices": (401, {})}))
    assert check.status == INVALID
    assert "wants a key" in check.detail


def test_an_unreachable_server_is_unknown_and_repeats_the_docker_hint():
    check, voices = probe_speech_server("http://localhost:8004", "",
                                        transport=httpx.MockTransport(_down))
    assert check.status == UNKNOWN
    assert "could not" in check.detail.lower() and "from this machine" in check.detail
    assert "localhost" in check.detail and "host.docker.internal" in check.detail
    assert voices == []


def test_a_server_that_answers_without_a_listing_is_unknown_not_invalid():
    """A server can speak perfectly well and list no voices, so two 404s prove
    nothing about the key."""
    check, voices = probe_speech_server("http://host:8004", KEY, transport=_server({}))
    assert check.status == UNKNOWN
    assert "lists no voices" in check.detail and "could not be checked" in check.detail
    assert voices == []


def test_the_key_travels_as_a_bearer_header_never_in_the_address():
    seen = []
    probe_speech_server("http://host:8004", KEY,
                        transport=_server({"/v1/audio/voices": (200, [])}, seen))
    assert seen[0].headers["authorization"] == f"Bearer {KEY}"
    assert KEY not in str(seen[0].url)


def test_a_blank_key_sends_no_authorization_header():
    seen = []
    probe_speech_server("http://host:8004", "",
                        transport=_server({"/v1/audio/voices": (200, [])}, seen))
    assert "authorization" not in seen[0].headers


# ── The key question checks the address, blank or not ───────────────────────

def test_resolve_secret_checks_a_blank_only_when_asked_to():
    calls = []

    def check(k):
        calls.append(k)
        return api_keys.KeyCheck(VALID)
    assert resolve_secret(check, "", lambda: "", lambda *a: None) == ""
    assert calls == []
    assert resolve_secret(check, "", lambda: "", lambda *a: None, check_blank=True) == ""
    assert calls == [""]


def _answers(monkeypatch, answers):
    seq = list(answers)
    monkeypatch.setattr("onboard.prompt.questionary.password",
                        lambda *a, **k: type("P", (), {"ask": lambda _s: seq.pop(0)})())
    monkeypatch.setattr("onboard.prompt.rail", lambda *a, **k: None)
    monkeypatch.setattr("onboard.prompt.console.status",
                        lambda *a, **k: __import__("contextlib").nullcontext())
    return seq


def _probe_stub(monkeypatch, results):
    """Replace the probe the config check calls; records (address, key)."""
    seen = []

    def fake(address, key, **kw):
        seen.append((address, key))
        return results.pop(0)
    monkeypatch.setattr("onboard.config.probe_speech_server", fake)
    return seen


def test_a_blank_speech_key_still_probes_the_address_just_answered(monkeypatch):
    seen = _probe_stub(monkeypatch, [(api_keys.KeyCheck(VALID), ["Emily.wav"])])
    _answers(monkeypatch, [""])
    values = {"SPEECH_API_URL": "http://host:8004"}
    val = ask_field(FIELDS_BY_KEY["SPEECH_API_KEY"], "", values, PromptOptions())
    assert val == ""
    assert seen == [("http://host:8004", "")]
    assert json.loads(values["_speech_voices"]) == ["Emily.wav"]


def test_a_server_that_wants_a_key_re_asks_a_blank_answer(monkeypatch):
    """INVALID stays a hard gate, and a blank is no way out of it."""
    seen = _probe_stub(monkeypatch, [
        (api_keys.KeyCheck(INVALID, "The server wants a key."), []),
        (api_keys.KeyCheck(VALID), ["Emily.wav"])])
    left = _answers(monkeypatch, ["", KEY])
    val = ask_field(FIELDS_BY_KEY["SPEECH_API_KEY"], "", {"SPEECH_API_URL": "http://h"},
                    PromptOptions())
    assert val == KEY
    assert [k for _, k in seen] == ["", KEY]
    assert left == []


def test_an_unreachable_server_is_accepted_with_a_warning(monkeypatch):
    _probe_stub(monkeypatch, [(api_keys.KeyCheck(UNKNOWN, "Could not reach"), [])])
    _answers(monkeypatch, [""])
    assert ask_field(FIELDS_BY_KEY["SPEECH_API_KEY"], "", {"SPEECH_API_URL": "http://h"},
                     PromptOptions()) == ""


def test_disable_verification_never_contacts_the_speech_server(monkeypatch):
    seen = _probe_stub(monkeypatch, [])
    _answers(monkeypatch, [""])
    assert ask_field(FIELDS_BY_KEY["SPEECH_API_KEY"], "", {"SPEECH_API_URL": "http://h"},
                     PromptOptions(verify_keys=False)) == ""
    assert seen == []


# ── Which questions each provider is asked ───────────────────────────────────

def _asked(monkeypatch, values, *, full=False):
    asked = []
    monkeypatch.setattr("onboard.prompt.ask_field",
                        lambda f, current, all_values, opts=None: asked.append(f.key) or current)
    prompt_step(STEP_BY_KEY["install_config"], OnboardConfig(values=dict(values)), full=full)
    return asked


# What the services section asked before a speech server existed.
_BEFORE = ["ELEVENLABS_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY",
           "YOUTUBE_TRANSCRIPT_API_KEY", "PUBLISHING_ENABLED", "GEMINI_REVIEW_ENABLED"]


def test_an_elevenlabs_install_is_asked_what_it_was_before_plus_the_provider(monkeypatch):
    asked = _asked(monkeypatch, {"VOICE_PROVIDER": "elevenlabs"})
    assert asked[0] == "VOICE_PROVIDER"
    assert asked[1:] == _BEFORE


def test_the_provider_defaults_to_elevenlabs():
    f = FIELDS_BY_KEY["VOICE_PROVIDER"]
    assert (f.kind, f.source, f.default, f.choices) == (
        "select", "ephemeral", "elevenlabs", ["elevenlabs", "chatterbox"])
    assert fields_for_step("install_config", full=True)[0].key == "VOICE_PROVIDER"


def test_the_provider_pick_list_marks_chatterbox_experimental_and_still_answers_chatterbox(monkeypatch):
    shown = {}
    monkeypatch.setattr(
        "onboard.prompt.questionary.select",
        lambda msg, choices, default, **k: shown.update(choices=choices, default=default)
        or type("P", (), {"ask": lambda _s: "chatterbox"})())
    f = FIELDS_BY_KEY["VOICE_PROVIDER"]
    assert ask_field(f, "elevenlabs", {}) == "chatterbox"
    assert [(c.title, c.value) for c in shown["choices"]] == [
        ("elevenlabs", "elevenlabs"), ("chatterbox (experimental)", "chatterbox")]
    # The stored answer and the default stay the plain value: every condition reads it.
    assert shown["default"] == "elevenlabs"
    assert "experimental" in f.help.lower()


def test_the_roster_editor_marks_the_speech_server_choice_experimental():
    assert SERVER_MODEL_CHOICE == "your own speech server (Chatterbox, experimental)"
    assert "(Chatterbox, experimental)" in FIELDS_BY_KEY["elevenlabs_voices"].help


def test_a_chatterbox_install_is_never_asked_for_the_elevenlabs_key(monkeypatch):
    asked = _asked(monkeypatch, {"VOICE_PROVIDER": "chatterbox"})
    assert "ELEVENLABS_API_KEY" not in asked
    assert asked[:4] == ["VOICE_PROVIDER", "SPEECH_API_URL", "SPEECH_API_KEY", "SPEECH_VOICE"]
    assert "SPEECH_MODEL" not in asked          # advanced
    assert asked[4:] == _BEFORE[1:]


def test_the_model_name_is_asked_under_the_full_questionnaire(monkeypatch):
    asked = _asked(monkeypatch, {"VOICE_PROVIDER": "chatterbox"}, full=True)
    assert asked.index("SPEECH_VOICE") < asked.index("SPEECH_MODEL")
    assert "SPEECH_MODEL" not in _asked(monkeypatch, {"VOICE_PROVIDER": "elevenlabs"}, full=True)


def test_the_provider_answer_given_in_this_step_decides_not_the_prefill(monkeypatch):
    """Same mechanism as PUBLISHING_ENABLED's key: the condition is read as the
    field is reached, after the provider was answered."""
    asked = []

    def fake(f, current, all_values, opts=None):
        asked.append(f.key)
        return "chatterbox" if f.key == "VOICE_PROVIDER" else current
    monkeypatch.setattr("onboard.prompt.ask_field", fake)
    prompt_step(STEP_BY_KEY["install_config"],
                OnboardConfig(values={"VOICE_PROVIDER": "elevenlabs"}))
    assert "SPEECH_API_URL" in asked and "ELEVENLABS_API_KEY" not in asked


def test_the_elevenlabs_key_stays_required_under_its_provider():
    f = FIELDS_BY_KEY["ELEVENLABS_API_KEY"]
    assert f.required and f.condition({"VOICE_PROVIDER": "elevenlabs"})
    assert not f.condition({"VOICE_PROVIDER": "chatterbox"})
    assert "no fallback provider" not in f.help


def test_the_speech_fields_ask_what_the_ticket_says():
    url, key, voice, model = (FIELDS_BY_KEY[k] for k in
                              ("SPEECH_API_URL", "SPEECH_API_KEY", "SPEECH_VOICE", "SPEECH_MODEL"))
    assert url.label == "Chatterbox server address" and url.required
    assert url.validator("ftp://x") and url.validator("http://host:8004") is None
    assert "host.docker.internal" in url.help and "localhost" in url.help
    assert (key.kind, key.required) == ("secret", False) and "blank" in key.help
    assert voice.required and voice.validator("") and voice.validator("Emily.wav") is None
    assert "Emily.wav" in voice.help
    assert model.advanced and model.default == voice_models.DEFAULT_SERVER_MODEL
    assert model.validator("chatterbox") is None
    assert model.validator("eleven_v3") and model.validator("two words")


# ── The voice question: a pick when the server listed voices ─────────────────

def test_the_voice_is_a_pick_when_the_server_listed_voices(monkeypatch):
    chosen = {}
    monkeypatch.setattr(
        "onboard.prompt.questionary.select",
        lambda msg, choices, default, **k: chosen.update(choices=choices, default=default)
        or type("P", (), {"ask": lambda _s: "Adam.wav"})())
    values = {"_speech_voices": json.dumps(["Emily.wav", "Adam.wav"])}
    assert ask_field(FIELDS_BY_KEY["SPEECH_VOICE"], "Emily.wav", values) == "Adam.wav"
    assert chosen == {"choices": ["Emily.wav", "Adam.wav"], "default": "Emily.wav"}


def test_the_voice_is_free_text_when_nothing_was_listed(monkeypatch):
    seen = {}
    monkeypatch.setattr(
        "onboard.prompt.questionary.text",
        lambda msg, **k: seen.update(k) or type("P", (), {"ask": lambda _s: "Emily.wav"})())
    assert ask_field(FIELDS_BY_KEY["SPEECH_VOICE"], "", {"_speech_voices": "[]"}) == "Emily.wav"
    assert seen["validate"]("") is not True      # blank is refused


# ── Re-run pre-fills ─────────────────────────────────────────────────────────

def _db(tmp_path, rows):
    db = tmp_path / "tubematic.db"
    con = sqlite3.connect(str(db))
    con.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    con.executemany("INSERT INTO settings VALUES (?, ?)", list(rows.items()))
    con.commit()
    con.close()
    return db


_SERVER_ROSTER = json.dumps([
    {"name": "Emily", "voice_id": "Emily.wav", "model_id": "chatterbox-turbo"},
    {"name": "Bill", "voice_id": "bill-id", "model_id": "eleven_v4"}])


def test_a_chatterbox_install_re_runs_as_chatterbox(tmp_path):
    values = load_current_values(db_path=_db(tmp_path, {
        "speech_api_url": "http://host:8004", "elevenlabs_api_key": "",
        "elevenlabs_voices": _SERVER_ROSTER, "elevenlabs_voice_id": "Emily.wav"}))
    assert values["VOICE_PROVIDER"] == "chatterbox"
    assert values["SPEECH_API_URL"] == "http://host:8004"
    assert values["SPEECH_VOICE"] == "Emily.wav"
    assert values["SPEECH_MODEL"] == "chatterbox-turbo"


@pytest.mark.parametrize("rows", [
    {},                                                                   # fresh
    {"elevenlabs_api_key": "el"},                                         # ElevenLabs
    {"speech_api_url": "http://host:8004", "elevenlabs_api_key": "el"},   # both: key wins
])
def test_every_other_install_re_runs_as_elevenlabs(tmp_path, rows):
    values = load_current_values(db_path=_db(tmp_path, rows))
    assert values["VOICE_PROVIDER"] == "elevenlabs"
    assert values["SPEECH_VOICE"] == ""
    assert values["SPEECH_MODEL"] == voice_models.DEFAULT_SERVER_MODEL


def test_a_roster_with_a_server_voice_is_not_taken_for_a_legacy_one():
    """A pre-per-voice-model roster is stamped with the install's model; a
    server model name is a current one and must survive the stamp."""
    from onboard.config import _stamp_legacy_voices
    assert _stamp_legacy_voices(_SERVER_ROSTER, "eleven_v3") == _SERVER_ROSTER


def test_an_elevenlabs_default_voice_is_not_offered_as_the_server_voice(tmp_path):
    values = load_current_values(db_path=_db(tmp_path, {
        "speech_api_url": "http://h", "elevenlabs_voices": _SERVER_ROSTER,
        "elevenlabs_voice_id": "bill-id"}))
    assert values["SPEECH_VOICE"] == ""


# ── Applying: the roster ─────────────────────────────────────────────────────

def _install(tmp_path, monkeypatch, rows=None):
    db = tmp_path / "mounted" / "data" / "tubematic.db"
    db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db))
    con.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    con.executemany("INSERT INTO settings VALUES (?, ?)", list((rows or {}).items()))
    con.commit()
    con.close()
    monkeypatch.setattr(actions, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(actions, "DB_PATH", db)
    return db


def _stored(db):
    con = sqlite3.connect(str(db))
    out = dict(con.execute("SELECT key, value FROM settings").fetchall())
    con.close()
    return out


def _apply(values, warned=None):
    rep = NullReporter()
    if warned is not None:
        rep.warn = lambda msg, *a, **k: warned.append(msg)
    cfg = type("Cfg", (), {"values": values})()
    actions.apply_install_config(cfg, Executor(dry_run=False), rep)
    return cfg


def _fresh_values(**extra):
    """The answers of a fresh install: the field defaults, as
    load_current_values hands them over."""
    return {"OPENAI_API_KEY": "oa", "elevenlabs_voices": FIELDS_BY_KEY["elevenlabs_voices"].default,
            "elevenlabs_voice_id": FIELDS_BY_KEY["elevenlabs_voice_id"].default, **extra}


def test_a_fresh_chatterbox_install_has_the_server_voice_as_its_only_voice(tmp_path, monkeypatch):
    db = _install(tmp_path, monkeypatch)
    cfg = _apply(_fresh_values(VOICE_PROVIDER="chatterbox", SPEECH_API_URL=" http://h:8004 ",
                               SPEECH_API_KEY="", SPEECH_VOICE="Emily.wav",
                               SPEECH_MODEL="chatterbox"))
    rows = _stored(db)
    roster = [{"name": "Emily", "voice_id": "Emily.wav", "model_id": "chatterbox"}]
    assert json.loads(rows["elevenlabs_voices"]) == roster
    assert rows["elevenlabs_voice_id"] == "Emily.wav"
    assert rows["speech_api_url"] == "http://h:8004" and rows["speech_api_key"] == ""
    # The same values are in the answers, so pipeline_settings, which may run
    # next, writes this roster and not the old one.
    assert json.loads(cfg.values["elevenlabs_voices"]) == roster
    assert cfg.values["elevenlabs_voice_id"] == "Emily.wav"


def test_the_pipeline_settings_step_after_it_keeps_the_server_voice(tmp_path, monkeypatch):
    db = _install(tmp_path, monkeypatch)
    cfg = _apply(_fresh_values(VOICE_PROVIDER="chatterbox", SPEECH_API_URL="http://h",
                               SPEECH_VOICE="Emily.wav", SPEECH_MODEL="chatterbox"))
    actions.apply_pipeline_settings(cfg, Executor(dry_run=False), NullReporter())
    rows = _stored(db)
    assert [v["voice_id"] for v in json.loads(rows["elevenlabs_voices"])] == ["Emily.wav"]
    assert rows["elevenlabs_voice_id"] == "Emily.wav"


def test_with_an_elevenlabs_key_the_elevenlabs_voices_stay(tmp_path, monkeypatch):
    db = _install(tmp_path, monkeypatch)
    cfg = _apply(_fresh_values(VOICE_PROVIDER="chatterbox", ELEVENLABS_API_KEY="el",
                               SPEECH_API_URL="http://h", SPEECH_VOICE="Emily.wav",
                               SPEECH_MODEL="chatterbox"))
    roster = json.loads(_stored(db)["elevenlabs_voices"])
    assert [v["voice_id"] for v in roster][-1] == "Emily.wav"
    assert len(roster) == len(voice_models.DEFAULT_VOICES) + 1
    assert _stored(db)["elevenlabs_voice_id"] == "Emily.wav"
    assert cfg.values["elevenlabs_voice_id"] == "Emily.wav"


def test_a_voice_already_on_the_server_keeps_its_name_and_takes_the_model(tmp_path, monkeypatch):
    db = _install(tmp_path, monkeypatch)
    roster = [{"name": "Narrator", "voice_id": "Emily.wav", "model_id": "chatterbox"},
              {"name": "Other", "voice_id": "Other.wav", "model_id": "chatterbox"}]
    _apply(_fresh_values(VOICE_PROVIDER="chatterbox", SPEECH_API_URL="http://h",
                         SPEECH_VOICE="Emily.wav", SPEECH_MODEL="chatterbox-turbo",
                         elevenlabs_voices=json.dumps(roster),
                         elevenlabs_voice_id="Other.wav"))
    rows = _stored(db)
    assert json.loads(rows["elevenlabs_voices"]) == [
        {"name": "Narrator", "voice_id": "Emily.wav", "model_id": "chatterbox-turbo"}, roster[1]]
    assert rows["elevenlabs_voice_id"] == "Emily.wav"


def test_a_clashing_name_gets_the_chatterbox_suffix(tmp_path, monkeypatch):
    db = _install(tmp_path, monkeypatch)
    roster = [{"name": "Emily", "voice_id": "eleven-emily", "model_id": "eleven_v3"}]
    _apply(_fresh_values(VOICE_PROVIDER="chatterbox", ELEVENLABS_API_KEY="el",
                         SPEECH_API_URL="http://h", SPEECH_VOICE="Emily.wav",
                         SPEECH_MODEL="chatterbox", elevenlabs_voices=json.dumps(roster)))
    names = [v["name"] for v in json.loads(_stored(db)["elevenlabs_voices"])]
    assert names == ["Emily", "Emily (Chatterbox)"]


def test_a_full_roster_warns_and_is_left_as_it_is(tmp_path, monkeypatch):
    db = _install(tmp_path, monkeypatch)
    roster = [{"name": f"v{i}", "voice_id": f"id{i}", "model_id": "eleven_v3"}
              for i in range(MAX_VOICES)]
    warned = []
    cfg = _apply(_fresh_values(VOICE_PROVIDER="chatterbox", ELEVENLABS_API_KEY="el",
                               SPEECH_API_URL="http://h", SPEECH_VOICE="Emily.wav",
                               SPEECH_MODEL="chatterbox", elevenlabs_voices=json.dumps(roster),
                               elevenlabs_voice_id="id3"), warned)
    rows = _stored(db)
    assert "elevenlabs_voices" not in rows and "elevenlabs_voice_id" not in rows
    assert json.loads(cfg.values["elevenlabs_voices"]) == roster
    assert cfg.values["elevenlabs_voice_id"] == "id3"
    assert any("roster is full" in w for w in warned)
    assert rows["speech_api_url"] == "http://h"      # the server itself is still saved


def test_an_elevenlabs_install_leaves_the_roster_and_the_speech_rows_alone(tmp_path, monkeypatch):
    db = _install(tmp_path, monkeypatch, {"speech_api_url": "http://old", "speech_api_key": "k"})
    values = _fresh_values(VOICE_PROVIDER="elevenlabs", ELEVENLABS_API_KEY="el",
                           SPEECH_VOICE="Emily.wav", SPEECH_API_URL="http://ignored")
    before = dict(values)
    _apply(values)
    rows = _stored(db)
    assert rows["speech_api_url"] == "http://old" and rows["speech_api_key"] == "k"
    assert "elevenlabs_voices" not in rows
    assert values["elevenlabs_voices"] == before["elevenlabs_voices"]
    assert values["elevenlabs_voice_id"] == before["elevenlabs_voice_id"]


def test_a_legacy_answer_set_without_a_provider_is_an_elevenlabs_install(tmp_path, monkeypatch):
    db = _install(tmp_path, monkeypatch)
    _apply({"OPENAI_API_KEY": "oa", "ELEVENLABS_API_KEY": "el"})
    assert "elevenlabs_voices" not in _stored(db)
    assert "speech_api_url" not in _stored(db)


# ── The roster editor keeps and adds server voices ───────────────────────────

def _drive(monkeypatch, texts, models, current="[]"):
    texts, models = list(texts), list(models)
    asked = []
    monkeypatch.setattr("onboard.prompt.questionary.text",
                        lambda msg, **k: asked.append((msg, k))
                        or type("P", (), {"ask": lambda _s: texts.pop(0)})())
    monkeypatch.setattr(
        "onboard.prompt.questionary.select",
        lambda msg, choices, default, **k: asked.append((choices, default))
        or type("P", (), {"ask": lambda _s: models.pop(0) if models else default})())
    monkeypatch.setattr("onboard.prompt.rail", lambda *a, **k: None)
    from onboard.prompt import _ask_voices
    return _ask_voices(current), asked


def test_a_server_voice_can_be_added_through_the_roster_editor(monkeypatch):
    out, asked = _drive(monkeypatch, ["Emily", "Emily.wav", "chatterbox-turbo", ""],
                        [SERVER_MODEL_CHOICE])
    assert json.loads(out) == [
        {"name": "Emily", "voice_id": "Emily.wav", "model_id": "chatterbox-turbo"}]
    choices = next(c for c, _ in asked if isinstance(c, list))
    assert SERVER_MODEL_CHOICE in choices and "eleven_v3" in choices
    assert not any("ElevenLabs ID" in str(m) for m, _ in asked)


def test_an_elevenlabs_voice_is_not_asked_for_a_server_model_name(monkeypatch):
    out, asked = _drive(monkeypatch, ["Bill", "bill-id", ""], ["eleven_v3"])
    assert json.loads(out)[0]["model_id"] == "eleven_v3"
    assert len([1 for m, _ in asked if isinstance(m, str) and "model name" in m]) == 0


def test_keeping_a_roster_with_server_voices_keeps_them(monkeypatch):
    out, _ = _drive(monkeypatch, [""], [], current=_SERVER_ROSTER)
    assert out == _SERVER_ROSTER


def test_re_entering_a_server_voice_offers_its_model_and_its_name(monkeypatch):
    out, asked = _drive(monkeypatch, ["Emily", "Emily.wav", "chatterbox-turbo", ""], [],
                        current=_SERVER_ROSTER)
    assert [d for c, d in asked if isinstance(c, list)][0] == SERVER_MODEL_CHOICE
    name_prompt = [k for m, k in asked if isinstance(m, str) and "model name" in m][0]
    assert name_prompt["default"] == "chatterbox-turbo"
    assert name_prompt["validate"]("eleven_v3") is not True
    assert json.loads(out)[0]["model_id"] == "chatterbox-turbo"


# ── The verify screen ────────────────────────────────────────────────────────

@pytest.mark.parametrize("rows, ok", [
    ({}, False),
    ({"elevenlabs_api_key": "el"}, True),
    ({"speech_api_url": "http://h:8004"}, True),
])
def test_the_voice_provider_check_passes_with_a_key_or_a_server(monkeypatch, rows, ok):
    monkeypatch.setattr(checks, "read_settings", lambda _db: rows)
    monkeypatch.setattr(checks, "_run", lambda cmd: __import__("subprocess")
                        .CompletedProcess(cmd, 0, "v22.0.0", ""))
    items = checks.check_installation()["SERVICES"]
    item = next(i for i in items if i.label.startswith("Settings: voice provider"))
    assert item.ok is ok
    assert "ElevenLabs" in item.label and "speech server" in item.label
    assert not any(i.label == "Settings: ElevenLabs API key" for i in items)


@pytest.mark.parametrize("voice", ["..", ".", "..."])
def test_a_voice_name_of_only_dots_is_never_written_to_the_roster(voice):
    """Every roster reader refuses such an id and reads a roster that holds
    one as empty, so the install would be left with no voice at all."""
    from onboard.actions import _chatterbox_roster
    from onboard.config import _speech_voice_required

    assert "only dots" in _speech_voice_required(voice)
    assert _speech_voice_required("Emily.wav") is None

    warned = []

    class Rep:
        def warn(self, msg):
            warned.append(msg)
    roster = json.dumps([{"name": "Bill", "voice_id": "bill1", "model_id": "eleven_v4"}])
    out = _chatterbox_roster({"SPEECH_VOICE": voice, "SPEECH_MODEL": "chatterbox",
                              "ELEVENLABS_API_KEY": "k", "elevenlabs_voices": roster}, Rep())
    assert out is None and warned and "only dots" in warned[0]
