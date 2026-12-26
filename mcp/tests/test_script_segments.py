"""Tests for the TMDEV-2 script-segments data model: the videos.script_segments
migration, and the update_video/get_video segment support built on top of it.

Requires the mcp/ package deps (fastmcp, httpx) — see mcp/requirements.txt.
Run from repo root: pytest mcp/tests/
"""

import json
import sqlite3
from datetime import datetime, timezone

import pytest

import server

# Every script write carries the publish metadata (TMDEV-132); these tests
# are about the script, so one fixed pair serves them all.
PUBLISH = {"publish_title": "A title", "publish_description": "A description."}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _set_install_model(model_id):
    """One roster voice on model_id, made the install default. The model
    follows the voice (TMDEV-121), so this is how a test picks the model a
    video with no voice of its own is scripted and voiced with."""
    server._set_setting("elevenlabs_voices", json.dumps(
        [{"name": "Test", "voice_id": "test-voice-id", "model_id": model_id}]))
    server._set_setting("elevenlabs_voice_id", "test-voice-id")


@pytest.fixture
def job_db(tmp_path, monkeypatch):
    """Point DB_FILE at a throwaway sqlite file, initialized fresh."""
    db_path = tmp_path / "test.db"
    monkeypatch.setattr(server, "DB_FILE", db_path)
    server._init_db()

    def make_video(video_id, script=""):
        with server._conn() as con:
            con.execute(
                "INSERT INTO videos (id, topic, status, script, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (video_id, "test topic", "TOPIC_APPROVED", script, _now(), _now()),
            )

    return make_video


# ── Migration ────────────────────────────────────────────────────────────────

def test_init_db_adds_new_columns_on_fresh_db(job_db):
    with server._conn() as con:
        video_cols = {r["name"] for r in con.execute("PRAGMA table_info(videos)").fetchall()}
    assert "script_segments" in video_cols


def test_init_db_migrates_old_schema_db_without_new_columns(tmp_path, monkeypatch):
    """Simulate a pre-existing DB that predates this task's columns (but has
    everything up to the previous migration), then confirm _init_db adds the
    new columns without disturbing existing data."""
    db_path = tmp_path / "old.db"
    con = sqlite3.connect(str(db_path))
    con.executescript("""
        CREATE TABLE projects (
            id                  TEXT    PRIMARY KEY,
            name                TEXT    NOT NULL,
            description         TEXT    NOT NULL DEFAULT '',
            is_curriculum_seed  INTEGER NOT NULL DEFAULT 0,
            status              TEXT    NOT NULL DEFAULT 'active',
            created_at          TEXT    NOT NULL
        );
        CREATE TABLE videos (
            id                    TEXT PRIMARY KEY,
            project_id            TEXT REFERENCES projects(id),
            topic                 TEXT NOT NULL,
            strategy              TEXT NOT NULL DEFAULT 'manual',
            producibility_score   INTEGER NOT NULL DEFAULT 0,
            status                TEXT NOT NULL DEFAULT 'TOPIC_PROPOSED',
            title                 TEXT NOT NULL DEFAULT '',
            script                TEXT NOT NULL DEFAULT '',
            voice_file_path       TEXT NOT NULL DEFAULT '',
            timeline_path         TEXT NOT NULL DEFAULT '',
            scene_config_path     TEXT NOT NULL DEFAULT '',
            video_path            TEXT NOT NULL DEFAULT '',
            video_version         INTEGER NOT NULL DEFAULT 1,
            gemini_feedback       TEXT NOT NULL DEFAULT '',
            youtube_url           TEXT NOT NULL DEFAULT '',
            cost_cents_elevenlabs INTEGER NOT NULL DEFAULT 0,
            cost_cents_gemini     INTEGER NOT NULL DEFAULT 0,
            cost_cents_claude     INTEGER NOT NULL DEFAULT 0,
            ai_review_count       INTEGER NOT NULL DEFAULT 0,
            render_fail_count     INTEGER NOT NULL DEFAULT 0,
            created_at            TEXT NOT NULL,
            updated_at            TEXT NOT NULL
        );
    """)
    con.execute(
        "INSERT INTO videos (id, project_id, topic, script, created_at, updated_at) "
        "VALUES ('vid_old', NULL, 'old topic', 'an old flat script', ?, ?)",
        (_now(), _now()),
    )
    con.execute(
        "INSERT INTO projects (id, name, created_at) VALUES ('proj_old', 'Old Project', ?)",
        (_now(),),
    )
    con.commit()
    con.close()

    monkeypatch.setattr(server, "DB_FILE", db_path)
    server._init_db()
    # Idempotent: calling twice must not raise (column-exists guard).
    server._init_db()

    with server._conn() as con:
        video_cols = {r["name"] for r in con.execute("PRAGMA table_info(videos)").fetchall()}
        video_row = con.execute("SELECT * FROM videos WHERE id = 'vid_old'").fetchone()
        project_row = con.execute("SELECT * FROM projects WHERE id = 'proj_old'").fetchone()

    assert "script_segments" in video_cols
    # Pre-existing data untouched, new column defaults to NULL.
    assert video_row["script"] == "an old flat script"
    assert video_row["script_segments"] is None
    assert project_row["name"] == "Old Project"


# ── update_video ─────────────────────────────────────────────────────────────

def test_update_video_derives_script_from_segments(job_db):
    job_db("vid_1")
    segments = [
        {"id": "s1", "voice": "  Hello there.  ", "visual": "[Show intro card]"},
        {"id": "s2", "voice": "This is segment two.", "visual": ""},
    ]

    result = server.update_video("vid_1", script_segments=segments, **PUBLISH)

    assert {k: result[k] for k in ("video_id", "updated_fields")} == {"video_id": "vid_1", "updated_fields": ["script", "publish_title", "publish_description", "script_segments"]}
    with server._conn() as con:
        row = con.execute("SELECT script, script_segments FROM videos WHERE id = ?", ("vid_1",)).fetchone()
    assert row["script"] == "Hello there. This is segment two."
    import json
    assert json.loads(row["script_segments"]) == segments


def test_update_video_derives_script_stripping_phoneme_tags(job_db):
    """The flat `script` field (used for captions/display) must never carry
    inline <phoneme> markup, even when script_segments does (phoneme mode)."""
    _set_install_model("eleven_flash_v2")  # <phoneme> needs a voice that honours it
    job_db("vid_1b")
    segments = [
        {
            "id": "s1",
            "voice": 'The word <phoneme alphabet="cmu-arpabet" ph="M AE1 D IH0 S AH0 N">Madison</phoneme> is here.',
            "visual": "",
        },
    ]

    result = server.update_video("vid_1b", script_segments=segments, **PUBLISH)

    assert {k: result[k] for k in ("video_id", "updated_fields")} == {"video_id": "vid_1b", "updated_fields": ["script", "publish_title", "publish_description", "script_segments"]}
    with server._conn() as con:
        row = con.execute("SELECT script FROM videos WHERE id = ?", ("vid_1b",)).fetchone()
    assert row["script"] == "The word Madison is here."


def test_update_video_rejects_segment_with_empty_voice(job_db):
    job_db("vid_2")
    segments = [
        {"id": "s1", "voice": "Fine.", "visual": ""},
        {"id": "s2", "voice": "   ", "visual": "some note"},
    ]

    result = server.update_video("vid_2", script_segments=segments, **PUBLISH)

    assert "error" in result
    with server._conn() as con:
        row = con.execute("SELECT script, script_segments FROM videos WHERE id = ?", ("vid_2",)).fetchone()
    # Nothing written on validation failure.
    assert row["script"] == ""
    assert row["script_segments"] is None


def test_update_video_rejects_duplicate_segment_ids(job_db):
    """tubematic-scene-config matches segments to timeline.segments by id —
    a duplicate id would make that matching ambiguous."""
    job_db("vid_dup")
    segments = [
        {"id": "s1", "voice": "Hello.", "visual": ""},
        {"id": "s1", "voice": "Duplicate id.", "visual": ""},
    ]

    result = server.update_video("vid_dup", script_segments=segments, **PUBLISH)

    assert "error" in result


def test_update_video_rejects_segment_with_no_words_after_phoneme_strip(job_db):
    """A phoneme tag wrapping only empty/whitespace content passes the raw
    non-empty check but tokenizes to zero words — must be rejected here
    rather than reaching _lockstep_segment_frames as a zero-word segment."""
    job_db("vid_zero")
    segments = [
        {"id": "s1", "voice": '<phoneme alphabet="cmu-arpabet" ph="M">  </phoneme>', "visual": ""},
    ]

    result = server.update_video("vid_zero", script_segments=segments, **PUBLISH)

    assert "error" in result


def test_update_video_derives_script_keeping_respell_authored_word(job_db):
    """The flat `script` field (captions/display) must keep the wrapped,
    authored word from a <respell> tag, not the "as" respelling — mirrors
    the <phoneme> stripping behavior above (TMDEV-26 follow-up)."""
    job_db("vid_r1")
    segments = [
        {"id": "s1", "voice": 'Only <respell as="Vah-gar">Vhagar</respell> could match it.', "visual": ""},
    ]

    result = server.update_video("vid_r1", script_segments=segments, **PUBLISH)

    assert {k: result[k] for k in ("video_id", "updated_fields")} == {"video_id": "vid_r1", "updated_fields": ["script", "publish_title", "publish_description", "script_segments"]}
    with server._conn() as con:
        row = con.execute("SELECT script FROM videos WHERE id = ?", ("vid_r1",)).fetchone()
    assert row["script"] == "Only Vhagar could match it."


def test_update_video_accepts_well_formed_respell_tag(job_db):
    job_db("vid_r2")
    segments = [
        {"id": "s1", "voice": 'Only <respell as="Vah-gar">Vhagar</respell> could match it.', "visual": ""},
    ]

    result = server.update_video("vid_r2", script_segments=segments, **PUBLISH)

    assert "error" not in result


def test_update_video_rejects_respell_tag_with_empty_as_value(job_db):
    job_db("vid_r3")
    segments = [{"id": "s1", "voice": 'Only <respell as="">Vhagar</respell> could match it.', "visual": ""}]

    result = server.update_video("vid_r3", script_segments=segments, **PUBLISH)

    assert "error" in result


def test_update_video_rejects_respell_tag_with_whitespace_in_as_value(job_db):
    """respell's "as" value must be a single token — it replaces the wrapped
    word as one unit in tts_text, so whitespace would change the segment/word
    lockstep's token count."""
    job_db("vid_r4")
    segments = [{"id": "s1", "voice": 'Only <respell as="Vah gar">Vhagar</respell> could match it.', "visual": ""}]

    result = server.update_video("vid_r4", script_segments=segments, **PUBLISH)

    assert "error" in result


def test_update_video_rejects_respell_tag_wrapping_empty_text(job_db):
    job_db("vid_r5")
    segments = [{"id": "s1", "voice": 'Only <respell as="Vah-gar"></respell> could match it.', "visual": ""}]

    result = server.update_video("vid_r5", script_segments=segments, **PUBLISH)

    assert "error" in result


def test_update_video_rejects_respell_tag_wrapping_multiple_words(job_db):
    job_db("vid_r6")
    segments = [{
        "id": "s1",
        "voice": 'Only <respell as="Vah-gar">the great Vhagar</respell> could match it.',
        "visual": "",
    }]

    result = server.update_video("vid_r6", script_segments=segments, **PUBLISH)

    assert "error" in result


def test_update_video_rejects_unclosed_respell_tag(job_db):
    """An unclosed/malformed tag would otherwise reach ElevenLabs as literal,
    spoken-aloud text instead of being substituted."""
    job_db("vid_r7")
    segments = [{"id": "s1", "voice": 'Only <respell as="Vah-gar">Vhagar could match it.', "visual": ""}]

    result = server.update_video("vid_r7", script_segments=segments, **PUBLISH)

    assert "error" in result


def test_update_video_rejects_empty_segments_list(job_db):
    job_db("vid_3")
    result = server.update_video("vid_3", script_segments=[], **PUBLISH)
    assert "error" in result


def test_update_video_rejects_segment_missing_visual_key(job_db):
    job_db("vid_4")
    segments = [{"id": "s1", "voice": "Hello."}]
    result = server.update_video("vid_4", script_segments=segments, **PUBLISH)
    assert "error" in result


def test_update_video_flat_script_still_works(job_db):
    """Old call shape (script=... without script_segments) is unaffected."""
    job_db("vid_5")

    result = server.update_video("vid_5", script="A plain flat script.", **PUBLISH)

    assert {k: result[k] for k in ("video_id", "updated_fields")} == {"video_id": "vid_5", "updated_fields": ["script", "publish_title", "publish_description"]}
    with server._conn() as con:
        row = con.execute("SELECT script, script_segments FROM videos WHERE id = ?", ("vid_5",)).fetchone()
    assert row["script"] == "A plain flat script."
    assert row["script_segments"] is None


# ── get_video ────────────────────────────────────────────────────────────────

def test_get_video_round_trips_script_segments(job_db):
    job_db("vid_6")
    segments = [{"id": "s1", "voice": "Hi.", "visual": "[Card]"}]
    server.update_video("vid_6", script_segments=segments, **PUBLISH)

    video = server.get_video("vid_6")

    assert video["script_segments"] == segments
    assert video["script"] == "Hi."


def test_get_video_script_segments_null_when_unset(job_db):
    job_db("vid_7", script="legacy flat script")

    video = server.get_video("vid_7")

    assert video["script_segments"] is None
    assert video["script"] == "legacy flat script"


# ── TMDEV-26: pause markup + bracket allowlist ──────────────────────────────

def test_update_video_derives_script_stripping_pause_markup(job_db):
    """The flat `script` (captions/display) must carry neither phoneme markup
    nor pause markup, and must not keep the double space the strip leaves."""
    job_db("vid_pm1")
    segments = [
        {"id": "s1", "voice": 'Here is the catch. <break time="0.6s" /> It never verifies.',
         "visual": ""},
    ]

    result = server.update_video("vid_pm1", script_segments=segments, **PUBLISH)

    assert "error" not in result
    with server._conn() as con:
        row = con.execute("SELECT script FROM videos WHERE id = ?", ("vid_pm1",)).fetchone()
    assert row["script"] == "Here is the catch. It never verifies."


def test_update_video_accepts_v3_pause_tags_on_v3(job_db):
    _set_install_model("eleven_v3")
    job_db("vid_pm2")
    segments = [{"id": "s1", "voice": "Here is the catch. [short pause] It never verifies.",
                 "visual": ""}]

    result = server.update_video("vid_pm2", script_segments=segments, **PUBLISH)

    assert "error" not in result
    with server._conn() as con:
        row = con.execute("SELECT script FROM videos WHERE id = ?", ("vid_pm2",)).fetchone()
    assert row["script"] == "Here is the catch. It never verifies."


def test_update_video_rejects_stage_direction_brackets(job_db):
    """Closes a real hole: before TMDEV-26 nothing checked brackets on the
    segments path, so a stray [Show Card] was voiced aloud verbatim."""
    job_db("vid_pm3")
    segments = [{"id": "s1", "voice": "Here is the catch. [Show Card] It never verifies.",
                 "visual": ""}]

    result = server.update_video("vid_pm3", script_segments=segments, **PUBLISH)

    assert "error" in result
    assert "[Show Card]" in result["error"]


def test_update_video_rejects_break_only_segment(job_db):
    job_db("vid_pm4")
    segments = [
        {"id": "s1", "voice": "Real words here.", "visual": ""},
        {"id": "s2", "voice": '<break time="0.6s" />', "visual": ""},
    ]

    result = server.update_video("vid_pm4", script_segments=segments, **PUBLISH)

    assert "error" in result
    assert "no words" in result["error"]


def test_update_video_rejects_standalone_punctuation_word(job_db):
    """Ellipses must attach to a word. A lone punctuation token would be
    indistinguishable from the '.' marker normalized_alignment emits for a
    <break/>, which is what makes the marker drop unambiguous."""
    job_db("vid_pm5")
    segments = [{"id": "s1", "voice": "Here is the catch ... it never verifies.", "visual": ""}]

    result = server.update_video("vid_pm5", script_segments=segments, **PUBLISH)

    assert "error" in result
    assert "standalone punctuation" in result["error"]


def test_update_video_allows_ellipsis_attached_to_word(job_db):
    job_db("vid_pm6")
    segments = [{"id": "s1", "voice": "Here is the catch... it never verifies.", "visual": ""}]

    result = server.update_video("vid_pm6", script_segments=segments, **PUBLISH)

    assert "error" not in result


def test_update_video_rejects_break_tag_on_v3(job_db):
    _set_install_model("eleven_v3")
    job_db("vid_pm7")
    segments = [{"id": "s1", "voice": 'Wait. <break time="0.6s" /> Go.', "visual": ""}]

    result = server.update_video("vid_pm7", script_segments=segments, **PUBLISH)

    assert "error" in result
    assert "<break/>" in result["error"]


def test_update_video_rejects_v3_pause_tag_on_default_model(job_db):
    job_db("vid_pm8")
    segments = [{"id": "s1", "voice": "Wait. [pause] Go.", "visual": ""}]

    result = server.update_video("vid_pm8", script_segments=segments, **PUBLISH)

    assert "error" in result
    assert "eleven_v3" in result["error"]


# ── TMDEV-269: ElevenLabs audio tags ([curious], [whispers], [sighs] ...) ────

@pytest.mark.parametrize("model", ["eleven_v3", "eleven_v4"])
def test_update_video_accepts_every_audio_tag_and_keeps_it_out_of_the_script(job_db, model):
    """The tag is an instruction to the voice: it is stored in the segment and
    never reaches videos.script, which the captions and the dashboard read."""
    _set_install_model(model)
    job_db("vid_at1")
    voice = " ".join(f"[{tag}] Line {i} here." for i, tag in enumerate(server.tvoice.AUDIO_TAGS))
    segments = [{"id": "s1", "voice": voice, "visual": ""}]

    result = server.update_video("vid_at1", script_segments=segments, **PUBLISH)

    assert "error" not in result
    with server._conn() as con:
        row = con.execute("SELECT script, script_segments FROM videos WHERE id = ?", ("vid_at1",)).fetchone()
    assert row["script"] == " ".join(f"Line {i} here." for i in range(len(server.tvoice.AUDIO_TAGS)))
    assert json.loads(row["script_segments"])[0]["voice"] == voice


@pytest.mark.parametrize("bracket", ["[Show Card]", "[SCENE 2]", "[angry]", "[Curious]", "[ curious ]",
                                     "[curious, excited]", "[music]"])
def test_update_video_still_rejects_brackets_outside_the_tag_list(job_db, bracket):
    """The protection TMDEV-26 added must keep working: ElevenLabs takes ANY
    bracketed text as a tag, and probed live it read "[B-roll: city at night]"
    aloud and played a sound for "[music]". Only the tested list passes."""
    _set_install_model("eleven_v4")
    job_db("vid_at2")
    segments = [{"id": "s1", "voice": f"[curious] Here is the catch. {bracket} It never verifies.",
                 "visual": ""}]

    result = server.update_video("vid_at2", script_segments=segments, **PUBLISH)

    assert "error" in result
    assert bracket in result["error"]
    assert "[curious]" in result["error"], "the refusal lists what is allowed"


@pytest.mark.parametrize("voice", [
    "[Show Card [laughs] hi there.",       # the tag closes the run, the direction is left open
    "Here is [the catch.",
    "Here is the catch] again.",
])
def test_update_video_rejects_a_bracket_left_open(job_db, voice):
    """A bracket with no partner is no bracketed run, so the stage-direction
    check alone lets it through and ElevenLabs reads "[Show Card" aloud."""
    _set_install_model("eleven_v4")
    job_db("vid_at5")

    result = server.update_video("vid_at5", script_segments=[{"id": "s1", "voice": voice, "visual": ""}],
                                 **PUBLISH)

    assert "error" in result
    assert "bracket" in result["error"]


@pytest.mark.parametrize("voice", [
    'Only <respell as="[laughs]">Vhagar</respell> could match it.',
    'Only <ipa ph="[sighs]">Vhagar</ipa> could match it.',
    'Only <respell as="[pause]">Vhagar</respell> could match it.',
    'Only <respell as="Vaygar">[sighs]</respell> could match it.',
    'Only <ipa ph="vɑːˈɡɑːr">[laughs]</ipa> could match it.',
    'Only <phoneme alphabet="ipa" ph="vɑːˈɡɑːr">[sighs]</phoneme> could match it.',
])
def test_update_video_rejects_a_tag_inside_a_pronunciation(job_db, voice):
    """As the spoken form, a tag is skipped in the alignment and the word
    loses its timing; as the wrapped word, it is stripped from the captions
    while its pronunciation is still spoken. Either way the word counts differ
    and the voicing fails after it was paid for."""
    _set_install_model("eleven_flash_v2" if "<phoneme" in voice else "eleven_v4")
    job_db("vid_at6")

    result = server.update_video("vid_at6", script_segments=[{"id": "s1", "voice": voice, "visual": ""}],
                                 **PUBLISH)

    assert "error" in result
    assert "bracket" in result["error"]


def test_update_video_rejects_an_audio_tag_on_a_model_that_reads_it_aloud(job_db):
    job_db("vid_at3")                      # the default voice model: eleven_multilingual_v2
    segments = [{"id": "s1", "voice": "Wait. [whispers] Go.", "visual": ""}]

    result = server.update_video("vid_at3", script_segments=segments, **PUBLISH)

    assert "error" in result
    assert "eleven_v3" in result["error"] and "[whispers]" in result["error"]


def test_update_video_rejects_a_segment_that_is_only_an_audio_tag(job_db):
    _set_install_model("eleven_v4")
    job_db("vid_at4")
    segments = [{"id": "s1", "voice": "Real words here.", "visual": ""},
                {"id": "s2", "voice": "[sighs]", "visual": ""}]

    result = server.update_video("vid_at4", script_segments=segments, **PUBLISH)

    assert "error" in result
    assert "no words" in result["error"]


_LONG = ("Your phone checks the nearest tower every few seconds and almost nobody knows why. "
         "It is asking one question over and over, which tower is closest right now. "
         "When a closer one answers, the call moves across without a click. "
         "That handover is why a call survives a train ride, and why it drops in a tunnel, "
         "where no tower can answer at all.")


def test_update_video_warns_when_a_v4_script_has_too_few_audio_tags(job_db):
    """An advisory warning, stored with the script and never a refusal."""
    _set_install_model("eleven_v4")
    job_db("vid_at7")
    one = [{"id": "s1", "voice": "[curious] " + _LONG, "visual": ""}]

    result = server.update_video("vid_at7", script_segments=one, **PUBLISH)

    assert "error" not in result
    assert "few_voice_tags" in [w["id"] for w in result["warnings"]]
    with server._conn() as con:
        row = con.execute("SELECT script_warnings FROM videos WHERE id = ?", ("vid_at7",)).fetchone()
    assert "few_voice_tags" in [w["id"] for w in json.loads(row["script_warnings"])]



def _stored_warning_ids(video_id):
    with server._conn() as con:
        row = con.execute("SELECT script_warnings FROM videos WHERE id = ?", (video_id,)).fetchone()
    return [w["id"] for w in json.loads(row["script_warnings"] or "[]")]


def test_a_write_that_only_changes_the_tags_recounts_them(job_db):
    """The same words with more tags is checked like a pronunciation fix: no
    warnings come back, and the others stored for those words stand. The one
    about tags must not stay behind, or the Script tab would tell a person the
    script lacks tags it now has."""
    _set_install_model("eleven_v4")
    job_db("vid_at9")
    server.update_video("vid_at9", script_segments=[{"id": "s1", "voice": "[curious] " + _LONG,
                                                    "visual": ""}], **PUBLISH)
    before = _stored_warning_ids("vid_at9")
    assert "few_voice_tags" in before and "no_formula" in before

    three = [{"id": "s1", "visual": "", "voice": "[curious] " + _LONG.replace(
        "When a", "[surprised] When a").replace("That handover", "[thoughtful] That handover")}]
    result = server.update_video("vid_at9", script_segments=three, **PUBLISH)

    assert "error" not in result and "warnings" not in result
    assert _stored_warning_ids("vid_at9") == [w for w in before if w != "few_voice_tags"]

    # And back: the tags taken out again, the same words.
    result = server.update_video("vid_at9", script_segments=[{"id": "s1", "voice": _LONG, "visual": ""}],
                                 **PUBLISH)
    assert "warnings" not in result
    assert "few_voice_tags" in _stored_warning_ids("vid_at9")


@pytest.mark.parametrize("stored", ["null", "{}", "not json", '"text"', "[1, null]"])
def test_a_tags_only_write_survives_a_malformed_stored_warnings_value(job_db, stored):
    """The recount reads what is stored. Whatever sits there, the write goes
    through, and the warning it owns is written fresh."""
    _set_install_model("eleven_v4")
    job_db("vid_at11")
    server.update_video("vid_at11", script_segments=[{"id": "s1", "voice": "[curious] " + _LONG,
                                                     "visual": ""}], **PUBLISH)
    with server._conn() as con:
        con.execute("UPDATE videos SET script_warnings = ? WHERE id = ?", (stored, "vid_at11"))

    result = server.update_video("vid_at11", script_segments=[{"id": "s1", "voice": _LONG, "visual": ""}],
                                 **PUBLISH)

    assert "error" not in result and "warnings" not in result
    assert _stored_warning_ids("vid_at11") == ["few_voice_tags"]


def test_new_words_with_three_audio_tags_get_no_tag_warning(job_db):
    _set_install_model("eleven_v4")
    job_db("vid_at10")
    three = [{"id": "s1", "visual": "", "voice": "[curious] " + _LONG.replace(
        "When a", "[surprised] When a").replace("That handover", "[thoughtful] That handover")}]

    result = server.update_video("vid_at10", script_segments=three, **PUBLISH)

    assert "few_voice_tags" not in [w["id"] for w in result["warnings"]]


@pytest.mark.parametrize("model", ["eleven_v3", "eleven_multilingual_v2"])
def test_update_video_asks_for_audio_tags_on_eleven_v4_only(job_db, model):
    _set_install_model(model)
    job_db("vid_at8")

    result = server.update_video("vid_at8", script_segments=[{"id": "s1", "voice": _LONG, "visual": ""}],
                                 **PUBLISH)

    assert "few_voice_tags" not in [w["id"] for w in result["warnings"]]


# ── TMDEV-122: markup values ElevenLabs gets silently wrong ─────────────────
# An unknown alphabet returns 200 with the word missing from the audio, and a
# break past 3s is undocumented — both must fail here, at authoring time.

@pytest.mark.parametrize("tag", [
    '<phoneme alphabet="klingon" ph="V AA1 G AA0 R">Vhagar</phoneme>',
    '<phoneme ph="V AA1 G AA0 R">Vhagar</phoneme>',
    '<phoneme alphabet="CMU-Arpabet" ph="V AA1 G AA0 R">Vhagar</phoneme>',
    # Pseudo-attributes: a search for `alphabet=` anywhere in the tag used to
    # find these and accept a tag that has no real alphabet attribute.
    '<phoneme data-alphabet="cmu-arpabet" ph="V AA1 G AA0 R">Vhagar</phoneme>',
    '<phoneme note=\'alphabet="ipa"\' ph="V AA1 G AA0 R">Vhagar</phoneme>',
    '<phoneme alphabet="ipa" alphabet="klingon" ph="V AA1 G AA0 R">Vhagar</phoneme>',
    '<phoneme ALPHABET="ipa" ph="V AA1 G AA0 R">Vhagar</phoneme>',
])
def test_update_video_rejects_unknown_phoneme_alphabet(job_db, tag):
    _set_install_model("eleven_flash_v2")  # <phoneme> needs a voice that honours it
    job_db("vid_mv1")
    segments = [{"id": "s1", "voice": f"The dragon {tag} took flight.", "visual": ""}]

    result = server.update_video("vid_mv1", script_segments=segments, **PUBLISH)

    assert "error" in result
    assert "alphabet" in result["error"]
    assert "cmu-arpabet" in result["error"]


@pytest.mark.parametrize("alphabet,ph", [("cmu-arpabet", "V AA1 G AA0 R"), ("ipa", "ˈvɑːɡɑːr")])
def test_update_video_accepts_documented_phoneme_alphabets(job_db, alphabet, ph):
    _set_install_model("eleven_flash_v2")  # <phoneme> needs a voice that honours it
    job_db("vid_mv2")
    voice = f'The dragon <phoneme alphabet="{alphabet}" ph="{ph}">Vhagar</phoneme> took flight.'

    result = server.update_video("vid_mv2", script_segments=[{"id": "s1", "voice": voice, "visual": ""}], **PUBLISH)

    assert "error" not in result


@pytest.mark.parametrize("tag", [
    '<break time="3.5s" />',
    '<break time="30s" />',
    '<break time="500ms" />',
    '<break time="0s" />',
    '<break time="soon" />',
    '<break />',
    '<break data-time="1s" />',
    '<break note=\'time="1s"\' />',
    '<break time="1s" time="9s" />',
])
def test_update_video_rejects_break_time_outside_documented_range(job_db, tag):
    job_db("vid_mv3")
    segments = [{"id": "s1", "voice": f"Wait. {tag} Go.", "visual": ""}]

    result = server.update_video("vid_mv3", script_segments=segments, **PUBLISH)

    assert "error" in result
    assert "break" in result["error"]
    assert "3s" in result["error"]


@pytest.mark.parametrize("tag", ['<break time="0.6s" />', '<break time="3s" />', "<break time='1.0s'/>"])
def test_update_video_accepts_break_time_in_seconds_up_to_three(job_db, tag):
    job_db("vid_mv4")
    segments = [{"id": "s1", "voice": f"Wait. {tag} Go.", "visual": ""}]

    result = server.update_video("vid_mv4", script_segments=segments, **PUBLISH)

    assert "error" not in result


# ── Inline <ipa> tags: eleven_v3's native IPA ─────────────────────────────────

def test_update_video_derives_script_keeping_ipa_authored_word(job_db):
    """The IPA reaches ElevenLabs only; the flat script (and so the captions)
    keeps the wrapped, authored word — viewers must never read IPA on screen."""
    _set_install_model("eleven_v3")
    job_db("vid_ipa1")
    segments = [{"id": "s1", "voice": 'Only <ipa ph="vɑːˈɡɑːr">Vhagar</ipa> could match it.',
                 "visual": ""}]

    result = server.update_video("vid_ipa1", script_segments=segments, **PUBLISH)

    assert "error" not in result
    with server._conn() as con:
        row = con.execute("SELECT script FROM videos WHERE id = ?", ("vid_ipa1",)).fetchone()
    assert row["script"] == "Only Vhagar could match it."


@pytest.mark.parametrize("model", ["eleven_multilingual_v2", "eleven_flash_v2", "eleven_turbo_v2_5"])
def test_update_video_rejects_ipa_tag_on_a_model_other_than_v3(job_db, model):
    """Any other model reads the slashes and symbols aloud (probed on v2)."""
    _set_install_model(model)
    job_db("vid_ipa2")
    segments = [{"id": "s1", "voice": 'Only <ipa ph="vɑːˈɡɑːr">Vhagar</ipa> could match it.',
                 "visual": ""}]

    result = server.update_video("vid_ipa2", script_segments=segments, **PUBLISH)

    assert "error" in result
    assert "eleven_v3" in result["error"]
    assert model in result["error"]


@pytest.mark.parametrize("voice", [
    'Only <ipa ph="vɑːˈɡɑːr">Vhagar could match it.',          # unclosed
    'Only <ipa>Vhagar</ipa> could match it.',                   # no ph
    'Only <ipa ph="">Vhagar</ipa> could match it.',             # empty ph
    'Only <ipa ph="vɑː ˈɡɑːr">Vhagar</ipa> could match it.',    # whitespace in ph
    'Only <ipa ph="/vɑːˈɡɑːr/">Vhagar</ipa> could match it.',   # slashes are ours to add
    'Only <ipa ph="vɑːˈɡɑːr">the great Vhagar</ipa> could.',    # more than one word
    'Only <ipa ph="vɑːˈɡɑːr"></ipa> could match it.',           # wraps nothing
    'Only <ipa data-ph="vɑːˈɡɑːr">Vhagar</ipa> could match it.',  # not the ph attribute
    'Only <ipa ph="vɑː" ph="ɡɑːr">Vhagar</ipa> could match it.',    # ph twice
    'Only <ipa ph="vɑːˈɡɑːr">Vhagar</ipa></ipa> could match it.',  # stray closer
    'Only Vhagar</ipa> could match it.',                            # closer, no opener
    'Only Vhagar</ipa extra> could match it.',                      # malformed closer
    'Only Vhagar</ipa could match it.',                             # incomplete closer
    'Only <ipa ph="vɑːˈɡɑːr">Vhagar</ipa extra> could match it.',   # opener + bad closer
])
def test_update_video_rejects_a_malformed_ipa_tag(job_db, voice):
    _set_install_model("eleven_v3")
    job_db("vid_ipa3")

    result = server.update_video("vid_ipa3", script_segments=[{"id": "s1", "voice": voice, "visual": ""}], **PUBLISH)

    assert "error" in result
    assert "ipa" in result["error"]


def test_pronunciation_mode_is_ipa_on_v3_only():
    assert server._pronunciation_mode_for_model("eleven_v3") == "ipa"
    assert server._pronunciation_mode_for_model("eleven_flash_v2") == "phoneme"
    assert server._pronunciation_mode_for_model("eleven_multilingual_v2") == "respell"
