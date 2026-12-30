"""Freestyle's Allow 3D switch over HTTP (TMDEV-272): the per-video switch, the
domain default that seeds it, and the GPU gate on turning it on.

The switch is a person's choice at the topic, frozen after it like the style:
the idea and the script are written knowing whether the video may be 3D. It
belongs to Freestyle, so a style a person picks cannot hold it. Turning it on
needs a renderer with a working GPU; a switch stored on is never refused for a
GPU that has gone since, or every edit of the video and the domain would be.
"""
import os
import sqlite3

import pytest

import pipeline
from .builtin_gpu import store_builtin_probe
from pipeline import create_pipeline_blueprint
from tubematic_core import visual_styles as tvs

WORKING = {"configured": True, "ok": True}
FAILED = {"configured": True, "ok": False, "error": "WebGL fell back to SwiftShader"}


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


def _video(client, **extra):
    body = {"topic": "a topic", "strategy": "manual", "producibility_score": 7, **extra}
    return client.post("/videos", json=body).get_json()["id"]


def _project(client, pid="dom", **extra):
    return client.post("/projects", json={"id": pid, "name": "Dom", **extra})


def _get(client, vid):
    return client.get(f"/videos/{vid}").get_json()


def _set(db_path, sql, params=()):
    con = sqlite3.connect(db_path)
    con.execute(sql, params)
    con.commit()
    con.close()


# ── the per-video switch ─────────────────────────────────────────────────────

def test_a_new_video_starts_with_the_switch_off(client, db_path):
    store_builtin_probe(db_path, WORKING)
    video = _get(client, _video(client))
    assert video["allow_3d"] == 0 and video["drawn_in_3d"] == 0


def test_a_person_turns_it_on_at_the_topic_while_a_gpu_works(client, db_path):
    store_builtin_probe(db_path, WORKING)
    vid = _video(client)
    assert client.patch(f"/videos/{vid}", json={"allow_3d": True}).status_code == 200
    assert _get(client, vid)["allow_3d"] == 1
    assert client.patch(f"/videos/{vid}", json={"allow_3d": False}).status_code == 200
    assert _get(client, vid)["allow_3d"] == 0


@pytest.mark.parametrize("probe, message", [(None, tvs.ALLOW_3D_GPU_UNKNOWN), (FAILED, tvs.ALLOW_3D_NEEDS_GPU),
                                            ({"configured": False, "ok": False}, tvs.ALLOW_3D_NEEDS_GPU)])
def test_it_cannot_be_turned_on_without_a_working_gpu(client, db_path, probe, message):
    store_builtin_probe(db_path, probe)
    vid = _video(client)
    r = client.patch(f"/videos/{vid}", json={"allow_3d": True})
    assert r.status_code == 400 and r.get_json()["error"] == message
    assert _get(client, vid)["allow_3d"] == 0
    # turning it off, or leaving it off, needs nothing
    assert client.patch(f"/videos/{vid}", json={"allow_3d": False}).status_code == 200


def test_a_remote_renderers_gpu_counts(client, db_path):
    """Any renderer with a working GPU opens the switch, the built-in one or not."""
    store_builtin_probe(db_path, {"configured": False, "ok": False})
    _set(db_path, "INSERT INTO renderers (id, name, builtin, enabled, gpu_probe, gpu_verified, created_at) "
                  "VALUES ('r_1', 'Studio PC', 0, 1, '{\"configured\": true, \"ok\": true}', 1, 'x')")
    vid = _video(client)
    assert client.patch(f"/videos/{vid}", json={"allow_3d": True}).status_code == 200


def test_the_approval_may_send_a_stored_switch_again_after_the_gpu_has_gone(client, db_path):
    store_builtin_probe(db_path, WORKING)
    vid = _video(client)
    client.patch(f"/videos/{vid}", json={"allow_3d": True})
    store_builtin_probe(db_path, FAILED)
    r = client.patch(f"/videos/{vid}", json={"status": "TOPIC_APPROVED", "visual_style": "freestyle",
                                             "allow_3d": True})
    assert r.status_code == 200, r.get_json()
    video = _get(client, vid)
    assert video["status"] == "TOPIC_APPROVED" and video["allow_3d"] == 1


def test_the_switch_is_frozen_after_the_topic(client, db_path):
    store_builtin_probe(db_path, WORKING)
    vid = _video(client)
    client.patch(f"/videos/{vid}", json={"status": "TOPIC_APPROVED"})
    r = client.patch(f"/videos/{vid}", json={"allow_3d": True})
    assert r.status_code == 409 and "TOPIC_PROPOSED" in r.get_json()["error"]


@pytest.mark.parametrize("value", ["true", "on", 2, [], None])
def test_the_switch_is_a_boolean(client, db_path, value):
    store_builtin_probe(db_path, WORKING)
    vid = _video(client)
    r = client.patch(f"/videos/{vid}", json={"allow_3d": value})
    assert r.status_code == 400 and "allow_3d must be true or false" in r.get_json()["error"]


def test_a_picked_style_cannot_hold_the_switch(client, db_path):
    store_builtin_probe(db_path, WORKING)
    vid = _video(client)
    r = client.patch(f"/videos/{vid}", json={"visual_style": "night_signal", "allow_3d": True})
    assert r.status_code == 400 and r.get_json()["error"] == tvs.ALLOW_3D_FREESTYLE_ONLY
    client.patch(f"/videos/{vid}", json={"visual_style": "night_signal"})
    r = client.patch(f"/videos/{vid}", json={"allow_3d": True})
    assert r.status_code == 400 and r.get_json()["error"] == tvs.ALLOW_3D_FREESTYLE_ONLY


def test_picking_a_style_turns_the_switch_off(client, db_path):
    store_builtin_probe(db_path, WORKING)
    vid = _video(client)
    client.patch(f"/videos/{vid}", json={"allow_3d": True})
    assert client.patch(f"/videos/{vid}", json={"visual_style": "night_signal"}).status_code == 200
    assert _get(client, vid)["allow_3d"] == 0
    # and back on Freestyle it stays off until a person turns it on again
    client.patch(f"/videos/{vid}", json={"visual_style": "freestyle"})
    assert _get(client, vid)["allow_3d"] == 0


def test_freestyle_sent_again_keeps_the_switch(client, db_path):
    store_builtin_probe(db_path, WORKING)
    vid = _video(client)
    client.patch(f"/videos/{vid}", json={"allow_3d": True})
    assert client.patch(f"/videos/{vid}", json={"visual_style": "auto"}).status_code == 200
    assert _get(client, vid)["allow_3d"] == 1


def test_a_return_to_the_topic_keeps_the_switch_and_forgets_the_3d_scenes(client, db_path):
    store_builtin_probe(db_path, WORKING)
    vid = _video(client)
    client.patch(f"/videos/{vid}", json={"allow_3d": True, "status": "TOPIC_APPROVED"})
    _set(db_path, "UPDATE videos SET drawn_in_3d = 1, status = 'SCRIPT_READY' WHERE id = ?", (vid,))
    assert client.patch(f"/videos/{vid}", json={"status": "TOPIC_PROPOSED"}).status_code == 200
    video = _get(client, vid)
    assert video["allow_3d"] == 1 and video["drawn_in_3d"] == 0


# ── New Video ────────────────────────────────────────────────────────────────

def _manual(client, **extra):
    return client.post("/videos/manual", json={"title": "A title", "topic": "a topic", **extra})


def test_new_video_takes_the_switch(client, db_path):
    store_builtin_probe(db_path, WORKING)
    r = _manual(client, allow_3d=True)
    assert r.status_code == 201 and r.get_json()["allow_3d"] == 1
    assert _manual(client).get_json()["allow_3d"] == 0


def test_new_video_refuses_the_switch_without_a_gpu_or_on_a_picked_style(client, db_path):
    store_builtin_probe(db_path, FAILED)
    r = _manual(client, allow_3d=True)
    assert r.status_code == 400 and r.get_json()["error"] == tvs.ALLOW_3D_NEEDS_GPU
    store_builtin_probe(db_path, WORKING)
    r = _manual(client, allow_3d=True, visual_style="night_signal")
    assert r.status_code == 400 and r.get_json()["error"] == tvs.ALLOW_3D_FREESTYLE_ONLY
    r = _manual(client, allow_3d="yes")
    assert r.status_code == 400 and "allow_3d must be true or false" in r.get_json()["error"]
    # nothing was filed by the refused requests
    assert client.get("/videos").get_json() == []


def test_new_video_left_alone_takes_the_manual_domains_default(client, db_path):
    store_builtin_probe(db_path, WORKING)
    assert _manual(client).status_code == 201           # creates the manual domain
    _set(db_path, "UPDATE projects SET default_allow_3d = 1 WHERE id = ?", (pipeline.MANUAL_PROJECT_ID,))
    assert _manual(client).get_json()["allow_3d"] == 1
    # an explicit off wins over the domain, and a picked style takes none
    assert _manual(client, allow_3d=False).get_json()["allow_3d"] == 0
    assert _manual(client, visual_style="night_signal").get_json()["allow_3d"] == 0


# ── domains ──────────────────────────────────────────────────────────────────

def test_a_domain_holds_the_switch_for_its_new_freestyle_videos(client, db_path):
    store_builtin_probe(db_path, WORKING)
    r = _project(client, default_allow_3d=True)
    assert r.status_code == 201 and r.get_json()["default_allow_3d"] == 1
    for strategy in ("trending", "mining", "curriculum"):
        body = {"topic": "t", "strategy": strategy, "producibility_score": 7, "project_id": "dom"}
        vid = client.post("/videos", json=body).get_json()["id"]
        assert _get(client, vid)["allow_3d"] == 1, strategy


def test_a_seeded_video_starts_2d_when_the_gpu_has_gone_and_is_not_refused(client, db_path):
    store_builtin_probe(db_path, WORKING)
    _project(client, default_allow_3d=True)
    store_builtin_probe(db_path, FAILED)
    body = {"topic": "t", "strategy": "trending", "producibility_score": 7, "project_id": "dom"}
    r = client.post("/videos", json=body)
    assert r.status_code == 201 and _get(client, r.get_json()["id"])["allow_3d"] == 0


def test_a_video_filed_in_a_picked_style_does_not_take_the_domains_switch(client, db_path):
    store_builtin_probe(db_path, WORKING)
    _project(client, default_allow_3d=True)
    body = {"topic": "t", "strategy": "trending", "producibility_score": 7, "project_id": "dom",
            "visual_style": "night_signal"}
    assert _get(client, client.post("/videos", json=body).get_json()["id"])["allow_3d"] == 0


@pytest.mark.parametrize("probe, message", [(None, tvs.ALLOW_3D_GPU_UNKNOWN), (FAILED, tvs.ALLOW_3D_NEEDS_GPU)])
def test_a_domains_switch_cannot_be_turned_on_without_a_working_gpu(client, db_path, probe, message):
    store_builtin_probe(db_path, probe)
    r = _project(client, default_allow_3d=True)
    assert r.status_code == 400 and r.get_json()["error"] == message


def test_a_domains_stored_switch_survives_every_other_edit_after_the_gpu_has_gone(client, db_path):
    """POST /projects replaces the whole row, so every edit sends the switch again."""
    store_builtin_probe(db_path, WORKING)
    _project(client, default_allow_3d=True)
    store_builtin_probe(db_path, FAILED)
    r = _project(client, default_allow_3d=True, description="edited")
    assert r.status_code == 201 and r.get_json()["default_allow_3d"] == 1
    # off, then on again: that is turning it on, which needs the GPU
    assert _project(client, default_allow_3d=False).get_json()["default_allow_3d"] == 0
    assert _project(client, default_allow_3d=True).status_code == 400


def test_a_domain_save_that_leaves_the_switch_out_means_off(client, db_path):
    store_builtin_probe(db_path, WORKING)
    _project(client, default_allow_3d=True)
    assert _project(client).get_json()["default_allow_3d"] == 0
    r = _project(client, default_allow_3d="yes")
    assert r.status_code == 400 and "default_allow_3d must be true or false" in r.get_json()["error"]


def test_a_domain_with_a_picked_style_cannot_hold_the_switch(client, db_path):
    store_builtin_probe(db_path, WORKING)
    r = _project(client, default_visual_style="night_signal", default_allow_3d=True)
    assert r.status_code == 400 and tvs.ALLOW_3D_FREESTYLE_ONLY in r.get_json()["error"]
    assert r.get_json()["error"].startswith("default_allow_3d")
    assert _project(client, default_visual_style="freestyle", default_allow_3d=True).status_code == 201
    assert _project(client, default_visual_style="", default_allow_3d=True).status_code == 201


# ── what the picker is told ──────────────────────────────────────────────────

@pytest.mark.parametrize("probe, available, reason", [(WORKING, True, ""), (None, False, "GPU not tested yet"),
                                                      (FAILED, False, "needs a working GPU")])
def test_the_style_list_says_whether_the_switch_can_be_turned_on(client, db_path, probe, available, reason):
    store_builtin_probe(db_path, probe)
    styles = client.get("/visual-styles").get_json()["styles"]
    assert styles[0]["id"] == "freestyle"
    assert styles[0]["allow_3d"] == {"available": available, "unavailable_reason": reason}
    assert styles[0]["available"] is True
