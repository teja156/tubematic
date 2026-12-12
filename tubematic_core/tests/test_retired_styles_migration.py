"""The 0032 migration (TMDEV-262): System Flow, Terminal Doc and Whiteboard are
removed, so nothing unfinished may still name them.

The cases that matter: a domain default moves to Auto; a video in a removed
style goes back to Auto (and for a new script once it has one); a voiced or
rendered video that names a removed style or insert goes back for a new script
with its voice and render dropped from the row (upgrade.py refuses before this
unless --force, listing exactly voiced_videos()); an unvoiced video whose main
style survives only loses the removed inserts and keeps its script; finished
and archived videos are history and never move; a second run changes nothing.
"""
import importlib.util
import json
import pathlib
import shutil
import sqlite3
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from tubematic_core import db as tdb  # noqa: E402

SEGS_SF = json.dumps([{"text": "One."}, {"text": "Two.", "insert": "system_flow"}, {"text": "Three."}])
SEGS_CS = json.dumps([{"text": "One."}, {"text": "Two.", "insert": "code_scenes"}, {"text": "Three."}])

VIDEOS = [
    # id, status, visual_style, style_pick, insert_styles, script_segments, voiced, archived
    ("wb_proposed", "TOPIC_PROPOSED", "whiteboard", "", "", "", False, None),
    ("wb_approved", "TOPIC_APPROVED", "auto", "whiteboard", "", "", False, None),
    ("wb_script", "SCRIPT_READY", "whiteboard", "whiteboard", "[]", "", False, None),
    ("wb_topic_revision", "REVISION_REQUESTED", "whiteboard", "", "", "", False, None),
    ("wb_voiced", "VOICE_READY", "whiteboard", "whiteboard", "[]", "", True, None),
    ("wb_ready", "VIDEO_READY", "whiteboard", "", "[]", "", True, None),
    ("wb_approved_video", "VIDEO_APPROVED", "whiteboard", "", "[]", "", True, None),
    ("wb_voiced_revision", "REVISION_REQUESTED", "whiteboard", "", "[]", "", True, None),
    ("sf_legacy_rendering", "RENDER_QUEUED", "system_flow", "system_flow", "[]", "", True, None),
    ("stick_ins_approved", "TOPIC_APPROVED", "stick", "stick", '["system_flow"]', "", False, None),
    ("stick_ins_script", "SCRIPT_READY", "stick", "stick", '["system_flow", "code_scenes"]', SEGS_SF,
     False, None),
    ("stick_ins_voiced", "VIDEO_READY", "stick", "stick", '["terminal_doc"]',
     SEGS_SF.replace("system_flow", "terminal_doc"), True, None),
    ("stick_marks_only", "VOICE_READY", "stick", "stick", "[]", SEGS_SF, True, None),
    ("stick_code_voiced", "VIDEO_READY", "stick", "stick", '["code_scenes"]', SEGS_CS, True, None),
    ("wb_scheduled", "SCHEDULED", "whiteboard", "", "[]", "", True, None),
    ("wb_published", "PUBLISHED", "whiteboard", "", "[]", "", True, None),
    ("wb_failed", "FAILED", "whiteboard", "", "[]", "", True, None),
    ("wb_archived", "SCRIPT_READY", "whiteboard", "", "[]", "", False, "2026-01-02T00:00:00Z"),
    ("auto_runner_up", "SCRIPT_READY", "stick", "stick", "[]", "", False, None),
]


@pytest.fixture(autouse=True)
def _backups_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setenv("TUBEMATIC_BACKUPS_DIR", str(tmp_path / "backups"))


def _db_at_0031(tmp_path) -> pathlib.Path:
    older = tmp_path / "migrations_to_0031"
    older.mkdir()
    for mig in tdb.discover():
        if mig.version <= 31:
            shutil.copy(mig.path, older / mig.path.name)
    db = tmp_path / "data" / "tubematic.db"
    db.parent.mkdir(parents=True)
    tdb.migrate(db, migrations_dir=older)
    con = sqlite3.connect(db)
    for pid, style in (("p_wb", "whiteboard"), ("p_sf", "system_flow"), ("p_stick", "stick"), ("p_none", "")):
        con.execute("INSERT INTO projects (id, name, default_visual_style, created_at) "
                    "VALUES (?, ?, ?, '2026-01-01T00:00:00Z')", (pid, pid, style))
    for n, (vid, status, style, pick, inserts, segs, voiced, archived) in enumerate(VIDEOS):
        con.execute(
            "INSERT INTO videos (id, topic, status, visual_style, style_pick, style_runner_up, style_reason, "
            "resolved_visual_style, resolved_renderer, formula_pick, formula_runner_up, formula_reason, "
            "insert_styles, insert_reason, script_segments, agent_no_progress_count, archived_at, "
            "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, 'because', 'light', 'dom', 'list', 'story', "
            "'why', ?, ?, ?, 2, ?, ?, '2026-01-01T00:00:00Z')",
            (vid, f"topic {vid}", status, style, pick,
             "terminal_doc" if vid == "auto_runner_up" else "", inserts, "helps" if inserts else "",
             segs, archived, f"2026-01-01T00:00:{n:02d}Z"))
        if voiced:
            con.execute("UPDATE videos SET voice_file_path = '/jobs/x/audio.mp3', timeline_path = '/jobs/x/t.json', "
                        "scene_config_path = '/jobs/x/scene-config.json', video_path = '/jobs/x/v.mp4', "
                        "voiced_speed = 1.1, tts_text = 'x' WHERE id = ?", (vid,))
        if status not in ("TOPIC_PROPOSED", "TOPIC_APPROVED") and vid != "wb_topic_revision":
            con.execute("UPDATE videos SET script = 'A script.' WHERE id = ?", (vid,))
    con.commit()
    con.close()
    return db


def _rows(db) -> dict:
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    out = {r["id"]: dict(r) for r in con.execute("SELECT * FROM videos")}
    for r in out.values():
        r["comments"] = [c[0] for c in con.execute(
            "SELECT content FROM comments WHERE video_id = ? ORDER BY id", (r["id"],))]
    out["_projects"] = {r[0]: r[1] for r in con.execute("SELECT id, default_visual_style FROM projects")}
    con.close()
    return out


def _migration():
    path = next(m.path for m in tdb.discover() if m.version == 32)
    spec = importlib.util.spec_from_file_location("m0032", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _through_0032(tmp_path) -> pathlib.Path:
    """0032 and everything before it: a later migration (0034 removes Stick, the
    surviving style these rows use) must not change what this file checks."""
    upto = tmp_path / "migrations_to_0032"
    if not upto.exists():
        upto.mkdir()
        for mig in tdb.discover():
            if mig.version <= 32:
                shutil.copy(mig.path, upto / mig.path.name)
    return upto


@pytest.fixture
def migrated(tmp_path):
    db = _db_at_0031(tmp_path)
    con = sqlite3.connect(db)
    before = _migration().voiced_videos(con)
    con.close()
    tdb.migrate(db, migrations_dir=_through_0032(tmp_path))
    return db, before


def test_domain_defaults_in_a_removed_style_go_to_auto(migrated):
    projects = _rows(migrated[0])["_projects"]
    assert projects == {"p_wb": "auto", "p_sf": "auto", "p_stick": "stick", "p_none": ""}


@pytest.mark.parametrize("vid,status", [
    ("wb_proposed", "TOPIC_PROPOSED"), ("wb_approved", "TOPIC_APPROVED"), ("wb_script", "TOPIC_APPROVED"),
    ("wb_topic_revision", "REVISION_REQUESTED"), ("wb_voiced", "TOPIC_APPROVED"),
    ("wb_ready", "TOPIC_APPROVED"), ("wb_approved_video", "TOPIC_APPROVED"),
    ("wb_voiced_revision", "TOPIC_APPROVED"), ("sf_legacy_rendering", "TOPIC_APPROVED"),
])
def test_a_video_in_a_removed_style_goes_back_to_auto(migrated, vid, status):
    r = _rows(migrated[0])[vid]
    assert r["status"] == status
    assert (r["visual_style"], r["style_pick"], r["style_runner_up"], r["style_reason"]) == ("auto", "", "", "")
    assert (r["resolved_visual_style"], r["resolved_renderer"]) == ("", "")
    assert (r["formula_pick"], r["formula_runner_up"], r["formula_reason"]) == ("", "", "")
    assert (r["insert_styles"], r["insert_reason"]) == ("", "")
    assert (r["agent_no_progress_count"], r["agent_stuck_at"]) == (0, None)
    assert len(r["comments"]) == 1 and r["comments"][0].startswith("Upgrade to 2.4.0: ")


@pytest.mark.parametrize("vid", ["wb_voiced", "wb_ready", "wb_approved_video", "wb_voiced_revision",
                                 "sf_legacy_rendering", "stick_ins_voiced", "stick_marks_only"])
def test_a_voiced_video_loses_its_voice_and_render_and_says_voicing_is_charged(migrated, vid):
    r = _rows(migrated[0])[vid]
    assert r["status"] == "TOPIC_APPROVED"
    assert (r["voice_file_path"], r["timeline_path"], r["scene_config_path"], r["video_path"], r["tts_text"]) \
        == ("", "", "", "", "")
    assert r["voiced_speed"] is None
    assert "voicing it is charged again" in r["comments"][0]


def test_a_voiced_video_whose_main_style_survives_keeps_it(migrated):
    r = _rows(migrated[0])["stick_ins_voiced"]
    assert (r["visual_style"], r["style_pick"]) == ("stick", "stick")
    assert r["insert_styles"] == ""
    assert "terminal_doc" not in r["script_segments"]
    assert "Terminal Doc insert scenes were removed" in r["comments"][0]


def test_an_unvoiced_scripted_video_keeps_its_script_and_loses_the_insert(migrated):
    r = _rows(migrated[0])["stick_ins_script"]
    assert r["status"] == "SCRIPT_READY" and r["script"] == "A script."
    assert (r["visual_style"], r["formula_pick"]) == ("stick", "list")
    assert json.loads(r["insert_styles"]) == ["code_scenes"]
    assert [s.get("insert") for s in json.loads(r["script_segments"])] == [None, None, None]
    assert "its main style draws them" in r["comments"][0]


def test_an_unscripted_video_decides_its_inserts_again(migrated):
    r = _rows(migrated[0])["stick_ins_approved"]
    assert (r["status"], r["visual_style"], r["insert_styles"]) == ("TOPIC_APPROVED", "stick", "")
    assert "decides its inserts again" in r["comments"][0]


def test_upgrade_lists_exactly_the_voiced_videos(migrated):
    listed = {v["id"]: v for v in migrated[1]}
    assert set(listed) == {"wb_voiced", "wb_ready", "wb_approved_video", "wb_voiced_revision",
                           "sf_legacy_rendering", "stick_ins_voiced", "stick_marks_only"}
    assert listed["wb_ready"]["styles"] == ["Whiteboard"]
    assert listed["stick_ins_voiced"]["styles"] == ["Terminal Doc"]
    assert listed["wb_ready"]["topic"] == "topic wb_ready"


@pytest.mark.parametrize("vid", ["wb_scheduled", "wb_published", "wb_failed", "wb_archived", "stick_code_voiced"])
def test_finished_archived_and_unrelated_videos_do_not_move(migrated, vid):
    r = _rows(migrated[0])[vid]
    assert r["status"] == dict((v[0], v[1]) for v in VIDEOS)[vid]
    assert r["comments"] == []
    if vid != "stick_code_voiced":
        assert r["visual_style"] == "whiteboard"


def test_a_runner_up_in_a_removed_style_is_cleared(migrated):
    r = _rows(migrated[0])["auto_runner_up"]
    assert (r["style_pick"], r["style_runner_up"], r["status"]) == ("stick", "", "SCRIPT_READY")
    assert r["comments"] == []


def test_a_second_run_is_a_no_op(migrated, tmp_path):
    db = migrated[0]
    before = _rows(db)
    con = sqlite3.connect(db)
    _migration().up(con)
    con.commit()
    con.close()
    assert _rows(db) == before
