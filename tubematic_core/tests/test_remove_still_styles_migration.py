"""The 0035 migration (TMDEV-265): Process Cast, Comic Panels and Archive and
Engraving are removed, so nothing unfinished may still name them.

The cases that matter: a domain default moves to Auto; a video not yet voiced
goes back to Auto (and for a new script once it has one), and one that stays at
its status is not announced again; a voiced or rendered one goes back for a new
script with its voice and render dropped from the row (upgrade.py refuses
before this unless --force, listing exactly voiced_videos()); finished and
archived videos are history and never move; a second run changes nothing.
"""
import importlib.util
import pathlib
import shutil
import sqlite3
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from tubematic_core import db as tdb  # noqa: E402

REMOVED = ("process_cast", "comic_panels", "archive_engraving")
STAMP = "2026-01-01T00:00:00Z"
VIDEOS = [
    # id, status, visual_style, style_pick, voiced, scripted, archived
    ("proposed", "TOPIC_PROPOSED", "process_cast", "", False, False, None),
    ("approved", "TOPIC_APPROVED", "auto", "comic_panels", False, False, None),
    ("script", "SCRIPT_READY", "archive_engraving", "archive_engraving", False, True, None),
    ("topic_revision", "REVISION_REQUESTED", "process_cast", "", False, False, None),
    ("script_revision", "REVISION_REQUESTED", "comic_panels", "", False, True, None),
    ("voicing", "VOICING", "comic_panels", "", False, True, None),
    ("voiced", "VOICE_READY", "process_cast", "process_cast", True, True, None),
    ("queued", "RENDER_QUEUED", "auto", "archive_engraving", True, True, None),
    ("ready", "VIDEO_READY", "comic_panels", "comic_panels", True, True, None),
    ("voiced_revision", "REVISION_REQUESTED", "archive_engraving", "", True, True, None),
    ("video_approved", "VIDEO_APPROVED", "process_cast", "", True, True, None),
    ("scheduled", "SCHEDULED", "process_cast", "", True, True, None),
    ("publishing", "PUBLISHING", "comic_panels", "", True, True, None),
    ("published", "PUBLISHED", "archive_engraving", "", True, True, None),
    ("partly", "PARTIALLY_PUBLISHED", "process_cast", "", True, True, None),
    ("failed", "FAILED", "comic_panels", "", True, True, None),
    ("rejected", "TOPIC_REJECTED", "process_cast", "", False, False, None),
    ("archived", "VIDEO_READY", "process_cast", "", True, True, "2026-01-02T00:00:00Z"),
    ("bean", "VIDEO_READY", "bean_explainer", "bean_explainer", True, True, None),
    ("runner_up", "SCRIPT_READY", "bean_explainer", "bean_explainer", False, True, None),
]
UNVOICED = {"proposed": "TOPIC_PROPOSED", "approved": "TOPIC_APPROVED", "script": "TOPIC_APPROVED",
            "topic_revision": "REVISION_REQUESTED", "script_revision": "TOPIC_APPROVED"}
VOICED = {"voicing": "Comic Panels", "voiced": "Process Cast", "queued": "Archive and Engraving",
          "ready": "Comic Panels", "voiced_revision": "Archive and Engraving", "video_approved": "Process Cast"}
UNTOUCHED = ("scheduled", "publishing", "published", "partly", "failed", "rejected", "archived", "bean")


@pytest.fixture(autouse=True)
def _backups_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setenv("TUBEMATIC_BACKUPS_DIR", str(tmp_path / "backups"))


def _through(tmp_path, version) -> pathlib.Path:
    """The migrations up to `version`: a later one may move these rows again."""
    out = tmp_path / f"migrations_to_{version}"
    out.mkdir()
    for mig in tdb.discover():
        if mig.version <= version:
            shutil.copy(mig.path, out / mig.path.name)
    return out


def _migration():
    path = next(m.path for m in tdb.discover() if m.version == 35)
    spec = importlib.util.spec_from_file_location("m0035", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _db_at_0034(tmp_path) -> pathlib.Path:
    db = tmp_path / "data" / "tubematic.db"
    db.parent.mkdir(parents=True)
    tdb.migrate(db, migrations_dir=_through(tmp_path, 34))
    con = sqlite3.connect(db)
    for style in REMOVED + ("bean_explainer", ""):
        con.execute("INSERT INTO projects (id, name, default_visual_style, created_at) VALUES (?, ?, ?, ?)",
                    (f"p_{style}", f"p_{style}", style, STAMP))
    for n, (vid, status, style, pick, voiced, scripted, archived) in enumerate(VIDEOS):
        con.execute(
            "INSERT INTO videos (id, topic, status, visual_style, style_pick, style_runner_up, style_reason, "
            "resolved_visual_style, resolved_renderer, formula_pick, formula_runner_up, formula_reason, "
            "formula_evidence, insert_styles, insert_reason, agent_no_progress_count, archived_at, created_at, "
            "updated_at) VALUES (?, ?, ?, ?, ?, ?, 'because', 'light', 'dom', 'list', 'story', 'why', 'seen', "
            "'[\"code_scenes\"]', 'helps', 2, ?, ?, ?)",
            (vid, f"topic {vid}", status, style, pick, "comic_panels" if vid == "runner_up" else "bean_explainer",
             archived, f"2026-01-01T00:00:{n:02d}Z", STAMP))
        if scripted:
            con.execute("UPDATE videos SET script = 'A script.' WHERE id = ?", (vid,))
        if voiced:
            con.execute("UPDATE videos SET voice_file_path = '/jobs/x/audio.mp3', timeline_path = '/jobs/x/t.json', "
                        "scene_config_path = '/jobs/x/scene-config.json', video_path = '/jobs/x/v.mp4', "
                        "voiced_speed = 1.1, tts_text = 'x', judge_verdict = 'handed_over' WHERE id = ?", (vid,))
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


@pytest.fixture
def migrated(tmp_path):
    db = _db_at_0034(tmp_path)
    before = _rows(db)
    con = sqlite3.connect(db)
    listed = _migration().voiced_videos(con)
    con.close()
    assert _rows(db) == before  # listing changes nothing
    tdb.migrate(db, migrations_dir=_through(tmp_path, 35))
    return db, before, listed


def test_domain_defaults_in_a_removed_style_go_to_auto(migrated):
    assert _rows(migrated[0])["_projects"] == {
        "p_process_cast": "auto", "p_comic_panels": "auto", "p_archive_engraving": "auto",
        "p_bean_explainer": "bean_explainer", "p_": ""}


@pytest.mark.parametrize("vid", [*UNVOICED, *VOICED])
def test_an_unfinished_video_goes_back_to_auto(migrated, vid):
    row = _rows(migrated[0])[vid]
    assert row["visual_style"] == "auto"
    for cleared in ("style_pick", "style_runner_up", "style_reason", "resolved_renderer", "resolved_visual_style",
                    "formula_pick", "formula_runner_up", "formula_reason", "formula_evidence", "insert_styles",
                    "insert_reason"):
        assert row[cleared] == "", cleared
    assert len(row["comments"]) == 1 and "was removed, so the video has no style now" in row["comments"][0]


@pytest.mark.parametrize("vid, status", UNVOICED.items())
def test_a_video_not_yet_voiced_costs_nothing(migrated, vid, status):
    db, before, _ = migrated
    row = _rows(db)[vid]
    assert row["status"] == status and "charged" not in row["comments"][0]
    # the clock and the stuck counter move only with the status: a row that stays put is not re-announced
    moved = status != before[vid]["status"]
    assert (row["updated_at"] != STAMP) is moved
    assert row["agent_no_progress_count"] == (0 if moved else 2)


@pytest.mark.parametrize("vid", VOICED)
def test_a_voiced_video_loses_its_voice_and_render_and_says_voicing_is_charged(migrated, vid):
    row = _rows(migrated[0])[vid]
    assert row["status"] == "TOPIC_APPROVED"
    for dropped in ("voice_file_path", "timeline_path", "scene_config_path", "video_path", "tts_text",
                    "judge_verdict"):
        assert row[dropped] == "", dropped
    assert row["voiced_speed"] is None
    assert (row["agent_no_progress_count"], row["agent_stuck_at"]) == (0, None) and row["updated_at"] != STAMP
    assert VOICED[vid] in row["comments"][0] and "voicing it is charged again" in row["comments"][0]


def test_upgrade_lists_exactly_the_voiced_videos(migrated):
    listed = {v["id"]: v for v in migrated[2]}
    assert {vid: v["styles"] for vid, v in listed.items()} == {vid: [label] for vid, label in VOICED.items()}
    assert (listed["ready"]["topic"], listed["ready"]["status"]) == ("topic ready", "VIDEO_READY")


@pytest.mark.parametrize("vid", UNTOUCHED)
def test_finished_archived_and_other_styles_do_not_move(migrated, vid):
    db, before, _ = migrated
    assert _rows(db)[vid] == before[vid]


def test_a_runner_up_in_a_removed_style_is_cleared(migrated):
    row = _rows(migrated[0])["runner_up"]
    assert (row["style_pick"], row["style_runner_up"], row["status"]) == ("bean_explainer", "", "SCRIPT_READY")
    assert row["comments"] == []


def test_a_second_run_is_a_no_op(migrated):
    db = migrated[0]
    before = _rows(db)
    con = sqlite3.connect(db)
    _migration().up(con)
    con.commit()
    con.close()
    assert _rows(db) == before


def test_a_videos_table_without_the_later_columns_does_not_stop_the_migration():
    """A database adopted from a very old install reaches this migration before
    start-up adds its missing columns."""
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE projects (id TEXT, default_visual_style TEXT)")
    con.execute("CREATE TABLE videos (id TEXT, topic TEXT, status TEXT, visual_style TEXT, archived_at TEXT, "
                "created_at TEXT, updated_at TEXT)")
    con.execute("CREATE TABLE comments (id INTEGER PRIMARY KEY, video_id TEXT, author TEXT, content TEXT, "
                "created_at TEXT)")
    for vid, status in (("old", "PUBLISHED"), ("proposed", "TOPIC_PROPOSED"), ("script", "SCRIPT_READY"),
                        ("ready", "VIDEO_READY")):
        con.execute("INSERT INTO videos VALUES (?, ?, ?, 'process_cast', NULL, '2026-01-01T00:00:00Z', NULL)",
                    (vid, vid, status))
    _migration().up(con)
    rows = dict(con.execute("SELECT id, visual_style || ' ' || status FROM videos"))
    assert rows == {"old": "process_cast PUBLISHED", "proposed": "auto TOPIC_PROPOSED",
                    "script": "auto TOPIC_APPROVED", "ready": "auto TOPIC_APPROVED"}
