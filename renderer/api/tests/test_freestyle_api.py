"""Freestyle replaces Auto over HTTP: a sent "auto" is stored as "freestyle" on
every route that takes a visual style, the style list leads with Freestyle and
has no Auto row, and the removed setting external_styles_in_auto is dropped
without an error.

Run from repo root: pytest renderer/api/tests/
"""
import json
import os
import sqlite3

import pytest

os.environ.setdefault("TUBEMATIC_DB", ":memory:")

import pipeline  # noqa: E402
from pipeline import create_pipeline_blueprint  # noqa: E402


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


def _sql(db_path, query, params=()):
    con = sqlite3.connect(db_path)
    out = con.execute(query, params).fetchall()
    con.commit()
    con.close()
    return out


def _new(client, **extra):
    body = {"topic": "a topic", "strategy": "manual", "producibility_score": 7, **extra}
    resp = client.post("/videos", json=body)
    assert resp.status_code in (200, 201), resp.get_json()
    return resp.get_json()["id"]


def _style(client, vid):
    return client.get(f"/videos/{vid}").get_json()["visual_style"]


# ── a sent "auto" is stored as "freestyle" ───────────────────────────────────

def test_post_videos_stores_freestyle_for_a_sent_auto(client):
    assert _style(client, _new(client, visual_style="auto")) == "freestyle"


def test_post_videos_with_no_style_stores_freestyle(client):
    assert _style(client, _new(client)) == "freestyle"
    assert _style(client, _new(client, visual_style="")) == "freestyle"


def test_the_manual_video_route_stores_freestyle_for_a_sent_auto_or_none(client):
    for extra in ({"visual_style": "auto"}, {}):
        resp = client.post("/videos/manual", json={"title": "How DNS works", "topic": "A DNS lookup", **extra})
        assert resp.status_code in (200, 201), resp.get_json()
        assert resp.get_json()["visual_style"] == "freestyle"


def test_patch_at_the_topic_stores_freestyle_for_a_sent_auto(client):
    vid = _new(client, visual_style="motion_graphics")
    assert _style(client, vid) == "motion_graphics"
    assert client.patch(f"/videos/{vid}", json={"visual_style": "auto"}).status_code == 200
    assert _style(client, vid) == "freestyle"


def test_post_projects_stores_freestyle_for_a_sent_auto_and_blank_is_no_default(client):
    resp = client.post("/projects", json={"id": "d_auto", "name": "D", "default_visual_style": "auto"})
    assert resp.status_code == 201, resp.get_json()
    assert resp.get_json()["default_visual_style"] == "freestyle"
    resp = client.post("/projects", json={"id": "d_none", "name": "D", "default_visual_style": ""})
    assert resp.status_code == 201, resp.get_json()
    assert resp.get_json()["default_visual_style"] == ""


# ── GET /visual-styles ───────────────────────────────────────────────────────

def test_the_style_list_leads_with_freestyle_and_has_no_auto(client):
    styles = client.get("/visual-styles").get_json()["styles"]
    assert styles[0]["id"] == "freestyle" and styles[0]["label"] == "Freestyle"
    assert styles[0]["inserts"]["host"] is False
    assert "auto" not in [s["id"] for s in styles]


# ── POST /settings: external_styles_in_auto ──────────────────────────────────

def test_the_removed_opt_in_alone_is_accepted_and_stores_nothing(client, db_path):
    r = client.post("/settings", json={"external_styles_in_auto": ["whatever"]})
    assert r.status_code == 200, r.get_json()
    assert _sql(db_path, "SELECT COUNT(*) FROM settings WHERE key = 'external_styles_in_auto'") == [(0,)]


def test_the_removed_opt_in_beside_a_valid_key_saves_the_valid_key(client, db_path):
    r = client.post("/settings", json={"external_styles_in_auto": ["whatever"], "pipeline_paused": True})
    assert r.status_code == 200, r.get_json()
    assert client.get("/settings").get_json()["pipeline_paused"] is True
    assert _sql(db_path, "SELECT COUNT(*) FROM settings WHERE key = 'external_styles_in_auto'") == [(0,)]


def test_the_settings_list_has_no_opt_in_key_and_an_unknown_key_is_still_refused(client):
    assert "external_styles_in_auto" not in client.get("/settings").get_json()
    assert "external_styles_in_auto" not in pipeline.SETTINGS_SPEC
    r = client.post("/settings", json={"not_a_setting": 1})
    assert r.status_code == 400 and "not_a_setting" in r.get_json()["error"]
    r = client.post("/settings", json={"external_styles_in_auto": [], "not_a_setting": 1})
    assert r.status_code == 400


# ── a video's idea ───────────────────────────────────────────────────────────

def test_a_new_video_has_no_idea(client):
    vid = _new(client)
    assert client.get(f"/videos/{vid}").get_json()["idea"] == ""
    assert json.dumps(client.get(f"/videos/{vid}").get_json())
