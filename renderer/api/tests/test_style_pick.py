"""A video's style pick and idea over HTTP: the route that switched to a
runner-up is gone, and the two rules that give a pick (and a Freestyle video's
idea) back: a changed style, a move back to the topic.

The reset rules are the same SQL fragments the MCP server uses
(tubematic_core.visual_styles), so the two processes cannot disagree on what a
revision does to a pick.

Run from repo root: pytest renderer/api/tests/
"""
import json
import os
import pathlib
import sqlite3

import pytest

os.environ.setdefault("TUBEMATIC_DB", ":memory:")

import pipeline  # noqa: E402
from pipeline import create_pipeline_blueprint  # noqa: E402

NOW = "2026-11-10T00:00:00Z"


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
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


def _video(db_path, vid="vid_1", status="SCRIPT_READY", style="bean_explainer",
           pick="bean_explainer", runner_up="motion_graphics", mascot="", idea=""):
    con = sqlite3.connect(db_path)
    con.execute(
        "INSERT INTO videos (id, topic, status, visual_style, style_pick, style_runner_up, "
        "style_reason, mascot_id, script, idea, created_at, updated_at) "
        "VALUES (?, 't', ?, ?, ?, ?, 'why', ?, 'old script', ?, ?, ?)",
        (vid, status, style, pick, runner_up, mascot, idea, NOW, NOW))
    con.commit()
    con.close()
    return vid


def _row(db_path, vid="vid_1"):
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    row = dict(con.execute(
        "SELECT status, visual_style, style_pick, style_runner_up, style_reason FROM videos "
        "WHERE id = ?", (vid,)).fetchone())
    con.close()
    return row


def _comments(db_path, vid="vid_1"):
    con = sqlite3.connect(db_path)
    rows = con.execute("SELECT author, content FROM comments WHERE video_id = ?", (vid,)).fetchall()
    con.close()
    return rows


# ── the switch route is gone ─────────────────────────────────────────────────

def test_the_switch_style_route_is_gone(client, db_path):
    """A pick is a person's choice now; there is no runner-up to switch to."""
    _video(db_path)
    before = _row(db_path)
    assert client.post("/videos/vid_1/switch-style").status_code in (404, 405)
    assert _row(db_path) == before


# ── giving a pick back ───────────────────────────────────────────────────────

def test_a_changed_style_clears_the_pick_and_the_same_one_keeps_it(client, db_path):
    _video(db_path, status="TOPIC_PROPOSED")
    assert client.patch("/videos/vid_1", json={"visual_style": "bean_explainer"}).status_code == 200
    assert _row(db_path)["style_pick"] == "bean_explainer"
    assert client.patch("/videos/vid_1", json={"visual_style": "motion_graphics"}).status_code == 200
    assert _row(db_path) == {"status": "TOPIC_PROPOSED", "visual_style": "motion_graphics", "style_pick": "",
                             "style_runner_up": "", "style_reason": ""}


def test_a_move_back_to_the_topic_gives_a_pick_a_person_did_not_make_back_to_freestyle(client, db_path):
    """A pick left by the old Auto (before 3.0) is not a person's choice."""
    _video(db_path, status="REVISION_REQUESTED")
    r = client.patch("/videos/vid_1", json={"status": "TOPIC_PROPOSED"})
    assert r.status_code == 200, r.get_json()
    assert _row(db_path) == {"status": "TOPIC_PROPOSED", "visual_style": "freestyle", "style_pick": "",
                             "style_runner_up": "", "style_reason": ""}


def _idea(db_path, vid="vid_1"):
    con = sqlite3.connect(db_path)
    out = con.execute("SELECT idea FROM videos WHERE id = ?", (vid,)).fetchone()[0]
    con.close()
    return out


IDEA = json.dumps({"opening": "a", "middle": "b", "payoff": "c"})


def test_a_move_back_to_the_topic_clears_a_freestyle_videos_idea(client, db_path):
    _video(db_path, status="REVISION_REQUESTED", style="freestyle", pick="", runner_up="", idea=IDEA)
    assert _idea(db_path) == IDEA
    r = client.patch("/videos/vid_1", json={"status": "TOPIC_PROPOSED"})
    assert r.status_code == 200, r.get_json()
    assert _idea(db_path) == ""
    assert _row(db_path)["visual_style"] == "freestyle"


def test_a_move_back_to_the_topic_keeps_a_persons_pack_style(client, db_path):
    _video(db_path, status="REVISION_REQUESTED", style="bean_explainer", pick="", runner_up="")
    client.patch("/videos/vid_1", json={"status": "TOPIC_PROPOSED"})
    assert _row(db_path)["visual_style"] == "bean_explainer"


def test_a_changed_style_at_the_topic_clears_the_idea_and_the_same_one_keeps_it(client, db_path):
    _video(db_path, status="TOPIC_PROPOSED", style="freestyle", pick="", runner_up="", idea=IDEA)
    assert client.patch("/videos/vid_1", json={"visual_style": "freestyle"}).status_code == 200
    assert _idea(db_path) == IDEA
    assert client.patch("/videos/vid_1", json={"visual_style": "motion_graphics"}).status_code == 200
    assert _idea(db_path) == ""
    assert _row(db_path)["visual_style"] == "motion_graphics"


def test_get_returns_the_idea_as_stored(client, db_path):
    _video(db_path, style="freestyle", pick="", runner_up="", idea=IDEA)
    assert client.get("/videos/vid_1").get_json()["idea"] == IDEA
    _video(db_path, vid="vid_2", style="bean_explainer")
    assert client.get("/videos/vid_2").get_json()["idea"] == ""


def test_a_person_chosen_style_survives_a_move_back_to_the_topic(client, db_path):
    _video(db_path, status="REVISION_REQUESTED", style="motion_graphics", pick="", runner_up="")
    client.patch("/videos/vid_1", json={"status": "TOPIC_PROPOSED"})
    assert _row(db_path)["visual_style"] == "motion_graphics"


def test_the_approval_keeps_the_pick(client, db_path):
    """The dashboard sends the picker's value with every approval."""
    _video(db_path, status="SCRIPT_READY")
    r = client.patch("/videos/vid_1", json={"status": "VOICING"})
    assert r.status_code == 200, r.get_json()
    assert _row(db_path)["style_pick"] == "bean_explainer"


def test_get_returns_the_pick_columns(client, db_path):
    _video(db_path)
    body = client.get("/videos/vid_1").get_json()
    assert (body["style_pick"], body["style_runner_up"], body["style_reason"]) == (
        "bean_explainer", "motion_graphics", "why")


def test_both_processes_use_the_shared_reset_sql():
    """The rules are SQL fragments in tubematic_core.visual_styles; the MCP
    server cannot be imported here, so its source is read."""
    mcp_src = (pathlib.Path(__file__).resolve().parents[3] / "mcp" / "server.py").read_text()
    api_src = pathlib.Path(pipeline.__file__).read_text()
    for src in (mcp_src, api_src):
        assert "tvs.TOPIC_RESET_SET" in src
        assert "tvs.style_change_clears_pick(" in src


def test_a_person_changing_the_style_clears_the_old_scene_choices(client, db_path):
    _video(db_path, status="TOPIC_PROPOSED", style="freestyle", pick="", runner_up="")
    con = sqlite3.connect(db_path)
    con.execute("UPDATE videos SET resolved_renderer = 'cartoon_3d', resolved_visual_style = 'dark'")
    con.commit()
    con.close()

    def resolved():
        c = sqlite3.connect(db_path)
        out = c.execute("SELECT resolved_renderer, resolved_visual_style FROM videos").fetchone()
        c.close()
        return out

    assert client.patch("/videos/vid_1", json={"visual_style": "freestyle"}).status_code == 200
    assert resolved() == ("cartoon_3d", "dark")
    assert client.patch("/videos/vid_1", json={"visual_style": "motion_graphics"}).status_code == 200
    assert resolved() == ("", "")


def test_an_approval_that_changes_the_style_is_not_refused_for_the_old_3d_renderer(client, db_path):
    """A video whose old Auto recorded the Cartoon 3D renderer, back at its
    topic: approving it as Photo Explainer with a mascot must pass, because the same
    UPDATE clears that renderer."""
    _video(db_path, status="TOPIC_PROPOSED", style="freestyle", pick="", runner_up="")
    con = sqlite3.connect(db_path)
    con.execute("UPDATE videos SET resolved_renderer = 'cartoon_3d'")
    con.execute("INSERT INTO mascots (id, name, status, approved_version, archived, created_at, updated_at) "
                "VALUES ('moss', 'Moss', 'READY', 1, 0, ?, ?)", (NOW, NOW))
    con.execute("INSERT INTO mascot_versions (mascot_id, version, code, created_at, approved_at) "
                "VALUES ('moss', 1, '// c', ?, ?)", (NOW, NOW))
    con.execute("UPDATE renderers SET gpu_probe = ?, gpu_verified = 1 WHERE id = 'builtin'",
                (json.dumps({"configured": True, "ok": True}),))
    con.commit()
    con.close()
    r = client.patch("/videos/vid_1", json={"status": "TOPIC_APPROVED", "onlyIfCurrentStatus": "TOPIC_PROPOSED",
                                            "visual_style": "motion_graphics", "mascot_id": "moss"})
    assert r.status_code == 200, r.get_json()
    got = _row(db_path)
    assert (got["status"], got["visual_style"]) == ("TOPIC_APPROVED", "motion_graphics")
