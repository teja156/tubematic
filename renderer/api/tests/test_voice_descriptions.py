"""A description on a roster voice, and a voice left for the agent to pick
(TMDEV-268).

A description is what a person writes about a voice in Settings; the agent
picks a video's voice and each character's voice by it. It is stored only when
it says something, so a roster nobody described keeps the exact shape older
versions read, and a rollback still finds the voices.

A video nobody picked a voice for keeps an empty voice_id until its script is
written: that empty value is how the MCP server knows the pick is still open.
The pickers send "" to hand a voice back to the agent, so the API must store
it as it is.
"""
import json
import os

import pytest

os.environ.setdefault("TUBEMATIC_DB", ":memory:")

import pipeline
from pipeline import create_pipeline_blueprint

DESCRIPTION = "Deep, slow male voice. Horror stories and true crime."


@pytest.fixture
def db_path(tmp_path):
    p = str(tmp_path / "test.db")
    os.environ["TUBEMATIC_DB"] = p
    pipeline._init_db(p)
    return p


@pytest.fixture
def client(db_path):
    from flask import Flask
    app = Flask(__name__)
    app.register_blueprint(create_pipeline_blueprint())
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def _voice(**extra):
    return {"name": "Narrator", "voice_id": "abc123", "model_id": "eleven_v4", **extra}


def _second(**extra):
    return {"name": "Second", "voice_id": "def456", "model_id": "eleven_v3", **extra}


def _stored(client):
    return json.loads(client.get("/settings").data)["elevenlabs_voices"]


def test_a_description_is_saved_with_its_voice(client):
    r = client.post("/settings", json={"elevenlabs_voices": [_voice(description=DESCRIPTION), _second()]})
    assert r.status_code == 200
    assert _stored(client) == [_voice(description=DESCRIPTION), _second()]


def test_a_blank_description_is_never_stored(client):
    client.post("/settings", json={"elevenlabs_voices": [_voice(description="   ")]})
    assert _stored(client) == [_voice()]


def test_a_roster_without_descriptions_round_trips_unchanged(client):
    """What keeps a rollback safe: older readers drop a roster with any key
    they do not know, so an install that described no voice must not gain one."""
    client.post("/settings", json={"elevenlabs_voices": [_voice(), _second()]})
    assert _stored(client) == [_voice(), _second()]


def test_a_description_is_stored_on_one_line(client):
    client.post("/settings", json={"elevenlabs_voices": [_voice(description=" Deep,\n slow. ")]})
    assert _stored(client) == [_voice(description="Deep, slow.")]


def test_a_description_sits_beside_a_speed(client):
    entry = _voice(speed=1.1, description=DESCRIPTION)
    client.post("/settings", json={"elevenlabs_voices": [entry]})
    assert _stored(client) == [entry]


@pytest.mark.parametrize("description", ["x" * 301, 7, ["calm"]])
def test_a_bad_description_is_refused_and_the_roster_kept(client, description):
    client.post("/settings", json={"elevenlabs_voices": [_voice(description=DESCRIPTION)]})
    r = client.post("/settings", json={"elevenlabs_voices": [_voice(description=description)]})
    assert r.status_code == 400
    assert "description" in json.loads(r.data)["error"]
    assert _stored(client) == [_voice(description=DESCRIPTION)]


def test_clearing_a_description_removes_the_key(client):
    client.post("/settings", json={"elevenlabs_voices": [_voice(description=DESCRIPTION)]})
    client.post("/settings", json={"elevenlabs_voices": [_voice(description="")]})
    assert _stored(client) == [_voice()]


# ── a voice left for the agent to pick ───────────────────────────────────────

def _video(db_path, vid="vid-1", status="TOPIC_PROPOSED", voice_id=""):
    import sqlite3
    con = sqlite3.connect(db_path)
    con.execute(
        "INSERT INTO videos (id, topic, strategy, producibility_score, status, video_version, "
        "voice_id, created_at, updated_at) "
        "VALUES (?, 't', 'manual', 5, ?, 1, ?, '2026-01-01', '2026-01-01')",
        (vid, status, voice_id))
    con.commit()
    con.close()


def _voice_id(client, vid="vid-1"):
    return json.loads(client.get(f"/videos/{vid}").data)["voice_id"]


def test_a_new_video_with_no_voice_picked_keeps_none(client):
    """Nothing is seeded when the domain has no voice of its own: the install
    default is not written onto the video, so the agent can still pick."""
    client.post("/settings", json={"elevenlabs_voices": [_voice(description=DESCRIPTION), _second()],
                                   "elevenlabs_voice_id": "abc123"})
    r = client.post("/videos", json={"topic": "A haunted lighthouse", "strategy": "manual",
                                     "producibility_score": 8})
    assert r.status_code in (200, 201)
    assert json.loads(r.data)["voice_id"] == ""


def _voice_info(client, vid="vid-1"):
    return json.loads(client.get(f"/videos/{vid}").data)["voice_info"]


def test_the_window_is_told_when_the_agent_will_pick(client, db_path):
    """voice_info still carries the install default, which the agent may
    replace, so the flag is what keeps the window from naming it as fact."""
    client.post("/settings", json={"elevenlabs_voices": [_voice(description=DESCRIPTION), _second()],
                                   "elevenlabs_voice_id": "abc123"})
    _video(db_path, status="TOPIC_APPROVED")
    info = _voice_info(client)
    assert info["agent_picks"] is True and info["voice_id"] == "abc123"


SEGMENTS = json.dumps([{"id": "s1", "voice": "Already written.", "visual": ""}])


@pytest.mark.parametrize("voice_id,described,column,value,status", [
    ("def456", True, None, None, "TOPIC_APPROVED"),                # a person's or a domain's voice
    ("", False, None, None, "TOPIC_APPROVED"),                     # nobody described a voice
    ("", True, "script", "Already written.", "TOPIC_APPROVED"),    # a flat script: the pick is over
    ("", True, "script_segments", SEGMENTS, "TOPIC_APPROVED"),     # a script in segments: the same
    ("", True, None, None, "TOPIC_REJECTED"),                      # no script will ever be written
    ("", True, None, None, "FAILED"),
    ("", True, "archived_at", "2026-01-02T00:00:00Z", "TOPIC_APPROVED"),
])
def test_the_window_is_not_told_so_when_the_voice_is_decided(client, db_path, voice_id, described,
                                                            column, value, status):
    first = _voice(description=DESCRIPTION) if described else _voice()
    client.post("/settings", json={"elevenlabs_voices": [first, _second()],
                                   "elevenlabs_voice_id": "abc123"})
    _video(db_path, status=status, voice_id=voice_id)
    if column:
        import sqlite3
        con = sqlite3.connect(db_path)
        con.execute(f"UPDATE videos SET {column} = ? WHERE id = 'vid-1'", (value,))
        con.commit()
        con.close()
    assert _voice_info(client)["agent_picks"] is False


def test_a_proposed_topic_is_told_so_too(client, db_path):
    client.post("/settings", json={"elevenlabs_voices": [_voice(description=DESCRIPTION), _second()],
                                   "elevenlabs_voice_id": "abc123"})
    _video(db_path, status="TOPIC_PROPOSED")
    assert _voice_info(client)["agent_picks"] is True


def test_a_topic_can_be_handed_back_to_the_agent(client, db_path):
    """The topic picker's "Agent picks" option sends an empty voice_id."""
    client.post("/settings", json={"elevenlabs_voices": [_voice(description=DESCRIPTION), _second()]})
    _video(db_path, voice_id="def456")
    r = client.patch("/videos/vid-1", json={"voice_id": ""})
    assert r.status_code == 200
    assert _voice_id(client) == ""


def test_a_person_s_pick_on_a_topic_is_stored(client, db_path):
    client.post("/settings", json={"elevenlabs_voices": [_voice(description=DESCRIPTION), _second()]})
    _video(db_path)
    assert client.patch("/videos/vid-1", json={"voice_id": "def456"}).status_code == 200
    assert _voice_id(client) == "def456"
