"""A description on a roster voice, the agent's pick of a video's voice, and a
script cast across several voices (TMDEV-268).

What these guard:

- The roster reader keeps a description and hands it to the agent in
  get_pipeline_status: that field is all the agent has to choose a voice by.
- get_video's voice_pick is "agent" only while nobody chose the video's voice
  and the roster has a description. A voice a person, a domain or an earlier
  script put on the video is "set", so the agent never re-casts it.
- The agent's pick arrives with the script in ONE update_video call, and the
  script is checked against the PICKED voice's model, never the install
  default's: the two can take different markup.
- A dialogue between three speakers is voiced as one run per change of
  speaker, each run in its own voice, with no limit of two voices.

Run from repo root: pytest mcp/tests/
"""
import json

import pytest  # noqa: F401

import server
from test_generate_voice import fake_httpx, job_db, voice_env  # noqa: F401 — fixtures
from test_voice_segments import _Recorder, _roster, _seg, _timeline, recorder  # noqa: F401

NARRATOR = {"name": "Bill", "voice_id": "t1", "model_id": "eleven_v4",
            "description": "Warm older man. A calm narrator for explainers."}
BOSS = {"name": "Rachel", "voice_id": "r1", "model_id": "eleven_multilingual_v2",
        "description": "Sharp, impatient woman. A boss or a villain."}
NEW_HIRE = {"name": "Adam", "voice_id": "a1", "model_id": "eleven_v3",
            "description": "Young, nervous man."}
PLAIN = {"name": "Plain", "voice_id": "p1", "model_id": "eleven_v4"}
PUBLISH = {"publish_title": "A title", "publish_description": "A description."}


def _row(video_id, column):
    with server._conn() as con:
        return con.execute(f"SELECT {column} FROM videos WHERE id = ?", (video_id,)).fetchone()[0]


# ── the roster ───────────────────────────────────────────────────────────────

def test_the_roster_reader_keeps_a_description(job_db):
    _roster(NARRATOR, PLAIN)
    voices = server._get_voices()
    assert voices[0]["description"] == NARRATOR["description"] and "description" not in voices[1]


def test_a_roster_with_a_bad_description_reads_as_empty(job_db):
    """The same rule as a bad speed: all three readers drop the list, so none
    of them voices with an entry another reader would refuse."""
    _roster(NARRATOR, {**PLAIN, "description": 7})
    assert server._get_voices() == []
    _roster(NARRATOR, {**PLAIN, "description": "x" * 301})
    assert server._get_voices() == []


def test_pipeline_status_gives_the_agent_each_description(job_db, voice_env):
    _roster(NARRATOR, PLAIN)
    voices = server.get_pipeline_status()["elevenlabs_voices"]
    assert voices[0]["description"] == NARRATOR["description"]
    assert "description" not in voices[1]
    assert voices[0]["pronunciation_mode"] == "ipa"


# ── who picks the video's voice ──────────────────────────────────────────────

def test_voice_pick_is_the_agents_when_nobody_chose_and_a_voice_is_described(job_db, voice_env):
    _roster(NARRATOR, PLAIN)
    job_db("v1", status="TOPIC_APPROVED")
    video = server.get_video("v1")
    assert video["voice_pick"] == "agent"
    # Until it picks, the video still reads as its install default.
    assert video["voice"]["voice_id"] == "t1" and video["voice"]["source"] == "install"
    assert video["voice"]["description"] == NARRATOR["description"]


def test_voice_pick_is_set_when_the_video_has_a_voice(job_db, voice_env):
    _roster(NARRATOR, PLAIN)
    job_db("v1", status="TOPIC_APPROVED", voice_id="p1")
    assert server.get_video("v1")["voice_pick"] == "set"


def test_voice_pick_is_set_on_a_roster_nobody_described(job_db, voice_env):
    _roster({k: v for k, v in NARRATOR.items() if k != "description"}, PLAIN)
    job_db("v1", status="TOPIC_APPROVED")
    assert server.get_video("v1")["voice_pick"] == "set"


def test_a_domain_voice_is_never_the_agents_to_pick(job_db, voice_env):
    """create_video seeds the domain's default voice into the video, so the
    domain's narrator reads as chosen."""
    _roster(NARRATOR, PLAIN)
    server.upsert_project("horror", "Horror", default_voice_id="p1")
    made = server.create_video(topic="A haunted lighthouse", strategy="manual", producibility_score=8,
                               project_id="horror")
    assert server.get_video(made["video_id"])["voice_pick"] == "set"


def test_a_video_in_a_domain_with_no_voice_is_the_agents_to_pick(job_db, voice_env):
    _roster(NARRATOR, PLAIN)
    server.upsert_project("horror", "Horror")
    made = server.create_video(topic="A haunted lighthouse", strategy="manual", producibility_score=8,
                               project_id="horror")
    assert server.get_video(made["video_id"])["voice_pick"] == "agent"


def test_the_agents_pick_arrives_with_the_script_and_is_then_set(job_db, voice_env):
    _roster(NARRATOR, BOSS)
    job_db("v1", status="TOPIC_APPROVED")
    # <break/> suits the picked voice (v2) and would be refused on the install
    # default (v4): the script is checked against the pick.
    segments = [_seg("s1", 'Listen <break time="0.4s" /> carefully.')]
    assert "error" in server.update_video("v1", script_segments=segments, **PUBLISH)
    r = server.update_video("v1", voice_id="r1", script_segments=segments, **PUBLISH)
    assert "error" not in r
    assert _row("v1", "voice_id") == "r1"
    assert server.get_video("v1")["voice_pick"] == "set"


def test_a_script_written_without_a_pick_pins_the_default_and_closes_the_pick(job_db, voice_env):
    """The agent found no description that fits better: it passes no voice_id,
    the install default is recorded with the script, and a later rewrite does
    not pick again."""
    _roster(NARRATOR, BOSS)
    job_db("v1", status="TOPIC_APPROVED")
    assert "error" not in server.update_video("v1", script_segments=[_seg("s1", "Hello there.")],
                                              **PUBLISH)
    assert _row("v1", "voice_id") == "t1"
    assert server.get_video("v1")["voice_pick"] == "set"


def test_a_scripted_video_with_no_voice_is_not_picked_again(job_db, voice_env):
    """A voice cleared after the script exists (PATCH voice_id "") must not
    reopen the pick: the script is written for the install default's model."""
    _roster(NARRATOR, BOSS)
    job_db("v1", status="SCRIPT_READY", script_segments=[_seg("s1", "Hello there.")])
    video = server.get_video("v1")
    assert video["voice_pick"] == "set" and video["voice"]["voice_id"] == "t1"
    # A legacy flat script, with no segments, is a script too.
    job_db("v2", status="SCRIPT_READY", script="Hello there.")
    assert server.get_video("v2")["voice_pick"] == "set"


# ── a voice for each speaker ─────────────────────────────────────────────────

def _skit():
    """Narrator (the video's voice), a boss and a new hire: three voices on
    three models, each line in the markup of the voice that speaks it."""
    return [
        _seg("s1", "Monday morning [pause] at the office."),
        _seg("s2", 'Did you restart the server <break time="0.3s" /> again?', voice_id="r1"),
        _seg("s3", "It was like that [short pause] when I got here.", voice_id="a1"),
        _seg("s4", "It was not.", voice_id="r1"),
        _seg("s5", "It was not."),
    ]


def test_a_script_may_cast_more_than_two_voices(job_db, voice_env):
    _roster(NARRATOR, BOSS, NEW_HIRE)
    job_db("v1", status="TOPIC_APPROVED", voice_id="t1")
    assert "error" not in server.update_video("v1", script_segments=_skit(), **PUBLISH)
    stored = json.loads(_row("v1", "script_segments"))
    assert [s.get("voice_id", "") for s in stored] == ["", "r1", "a1", "r1", ""]


def test_each_speakers_lines_are_voiced_in_its_own_voice(job_db, recorder):
    _roster(NARRATOR, BOSS, NEW_HIRE)
    job_db("v1", voice_id="t1", script_segments=_skit())
    result = server.generate_voice("v1", "")
    assert "error" not in result
    sent = recorder.payloads
    assert [p["url"].split("/")[-2] for p in sent] == ["t1", "r1", "a1", "r1", "t1"]
    assert [p["model_id"] for p in sent] == [
        "eleven_v4", "eleven_multilingual_v2", "eleven_v3", "eleven_multilingual_v2", "eleven_v4"]
    # One timeline over the joined audio, a span for every line.
    assert [s["id"] for s in _timeline("v1")["segments"]] == ["s1", "s2", "s3", "s4", "s5"]


def test_the_video_shows_every_voice_its_script_uses(job_db, voice_env):
    _roster(NARRATOR, BOSS, NEW_HIRE)
    job_db("v1", status="SCRIPT_READY", voice_id="t1", script_segments=_skit())
    segments = server.get_video("v1")["script_segments"]
    assert {s.get("voice_id") for s in segments} == {None, "r1", "a1"}
