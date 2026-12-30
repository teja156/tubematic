"""The 0034 migration (TMDEV-264): Stick Explainer is removed, so nothing
unfinished may still name it.

The cases that matter: a domain default moves to Auto; a Stick video not yet
voiced goes back to Auto (and for a new script once it has one); a video
already voiced, rendered, scheduled, publishing or failed keeps all its work
and becomes a mixed-scenes video on the light canvas, without a new
updated_at (which would notify a ready video a second time); published,
rejected and archived videos are history and never move; a second run changes
nothing.
"""
import pathlib
import shutil
import sqlite3
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from tubematic_core import db as tdb  # noqa: E402

VIDEOS = [
    # id, status, visual_style, style_pick, voiced, scripted, archived
    ("proposed", "TOPIC_PROPOSED", "stick", "", False, False, None),
    ("approved", "TOPIC_APPROVED", "auto", "stick", False, False, None),
    ("script", "SCRIPT_READY", "stick", "stick", False, True, None),
    ("topic_revision", "REVISION_REQUESTED", "stick", "", False, False, None),
    ("script_revision", "REVISION_REQUESTED", "stick", "stick", False, True, None),
    ("voicing", "VOICING", "stick", "stick", False, True, None),
    ("voiced", "VOICE_READY", "stick", "stick", True, True, None),
    ("queued", "RENDER_QUEUED", "stick", "", True, True, None),
    ("ready", "VIDEO_READY", "stick", "stick", True, True, None),
    ("voiced_revision", "REVISION_REQUESTED", "stick", "", True, True, None),
    ("video_approved", "VIDEO_APPROVED", "stick", "", True, True, None),
    ("scheduled", "SCHEDULED", "stick", "", True, True, None),
    ("failed", "FAILED", "stick", "stick", True, True, None),
    ("published", "PUBLISHED", "stick", "stick", True, True, None),
    ("partly", "PARTIALLY_PUBLISHED", "stick", "", True, True, None),
    ("rejected", "TOPIC_REJECTED", "stick", "", False, False, None),
    ("archived", "SCRIPT_READY", "stick", "", False, True, "2026-01-02T00:00:00Z"),
    ("bean", "VIDEO_READY", "bean_explainer", "bean_explainer", True, True, None),
    ("runner_up", "SCRIPT_READY", "bean_explainer", "bean_explainer", False, True, None),
]
BACK_TO_AUTO = ("proposed", "approved", "script", "topic_revision", "script_revision")
RELABELLED = ("voicing", "voiced", "queued", "ready", "voiced_revision", "video_approved", "scheduled", "failed")
UNTOUCHED = ("published", "partly", "rejected", "archived", "bean")
STAMP = "2026-01-01T00:00:00Z"


@pytest.fixture(autouse=True)
def _backups_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setenv("TUBEMATIC_BACKUPS_DIR", str(tmp_path / "backups"))


def _db_before_0034(tmp_path) -> pathlib.Path:
    older = tmp_path / "migrations_before_0034"
    older.mkdir()
    for mig in tdb.discover():
        if mig.version < 34:
            shutil.copy(mig.path, older / mig.path.name)
    db = tmp_path / "data" / "tubematic.db"
    db.parent.mkdir(parents=True)
    tdb.migrate(db, migrations_dir=older)
    con = sqlite3.connect(db)
    for pid, style in (("p_stick", "stick"), ("p_bean", "bean_explainer"), ("p_none", "")):
        con.execute("INSERT INTO projects (id, name, default_visual_style, created_at) "
                    "VALUES (?, ?, ?, ?)", (pid, pid, style, STAMP))
    for n, (vid, status, style, pick, voiced, scripted, archived) in enumerate(VIDEOS):
        con.execute(
            "INSERT INTO videos (id, topic, status, visual_style, style_pick, style_runner_up, style_reason, "
            "resolved_visual_style, resolved_renderer, formula_pick, formula_runner_up, formula_reason, "
            "insert_styles, insert_reason, agent_no_progress_count, archived_at, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 'because', '', 'dom', 'list', 'story', 'why', ?, 'helps', 2, ?, ?, ?)",
            (vid, f"topic {vid}", status, style, pick, "stick" if vid == "runner_up" else "bean_explainer",
             '["code_scenes"]', archived, f"2026-01-01T00:00:{n:02d}Z", STAMP))
        if scripted:
            con.execute("UPDATE videos SET script = 'A script.' WHERE id = ?", (vid,))
        if voiced:
            con.execute("UPDATE videos SET voice_file_path = '/jobs/x/audio.mp3', timeline_path = '/jobs/x/t.json', "
                        "scene_config_path = '/jobs/x/scene-config.json', video_path = '/jobs/x/v.mp4' "
                        "WHERE id = ?", (vid,))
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
    db = _db_before_0034(tmp_path)
    before = _rows(db)
    # Only up to 0034: this file asserts what 0034 writes ('auto'). Running on to 0036 would
    # rename it to 'freestyle', which test_freestyle_migration.py holds.
    upto = tmp_path / "migrations_to_0034"
    upto.mkdir()
    for mig in tdb.discover():
        if mig.version <= 34:
            shutil.copy(mig.path, upto / mig.path.name)
    result = tdb.migrate(db, migrations_dir=upto)
    assert 34 in result.applied
    return db, before


def test_a_domain_default_of_stick_goes_to_auto(migrated):
    assert _rows(migrated[0])["_projects"] == {"p_stick": "auto", "p_bean": "bean_explainer", "p_none": ""}


@pytest.mark.parametrize("vid, status", [
    ("proposed", "TOPIC_PROPOSED"), ("approved", "TOPIC_APPROVED"), ("script", "TOPIC_APPROVED"),
    ("topic_revision", "REVISION_REQUESTED"), ("script_revision", "TOPIC_APPROVED")])
def test_a_video_not_yet_voiced_goes_back_to_auto(migrated, vid, status):
    db, before = migrated
    row = _rows(db)[vid]
    assert row["status"] == status
    assert (row["visual_style"], row["style_pick"], row["style_runner_up"], row["style_reason"]) == ("auto", "", "", "")
    assert (row["resolved_renderer"], row["resolved_visual_style"]) == ("", "")
    assert (row["formula_pick"], row["formula_runner_up"], row["formula_reason"]) == ("", "", "")
    assert (row["insert_styles"], row["insert_reason"]) == ("", "")
    assert len(row["comments"]) == 1 and "Stick Explainer" in row["comments"][0] and "back on Auto" in row["comments"][0]
    # the clock and the stuck counter move only with the status: a row that stays put is not re-announced
    moved = status != before[vid]["status"]
    assert (row["updated_at"] != STAMP) is moved
    assert row["agent_no_progress_count"] == (0 if moved else 2)


@pytest.mark.parametrize("vid", RELABELLED)
def test_a_voiced_or_later_video_keeps_its_work_as_mixed_scenes(migrated, vid):
    db, before = migrated
    row, was = _rows(db)[vid], before[vid]
    assert (row["visual_style"], row["style_pick"], row["style_runner_up"]) == ("auto", "scenes", "")
    assert row["resolved_visual_style"] == "light" and "removed in 2.4.0" in row["style_reason"]
    for kept in ("status", "script", "voice_file_path", "timeline_path", "scene_config_path", "video_path",
                 "resolved_renderer", "formula_pick", "insert_styles", "insert_reason",
                 "agent_no_progress_count", "updated_at"):
        assert row[kept] == was[kept], kept
    assert len(row["comments"]) == 1 and "keeps its script, voice and scenes" in row["comments"][0]


@pytest.mark.parametrize("vid", UNTOUCHED)
def test_history_archived_and_other_styles_do_not_move(migrated, vid):
    db, before = migrated
    row = _rows(db)[vid]
    assert row == before[vid]


def test_a_runner_up_of_stick_is_cleared(migrated):
    row = _rows(migrated[0])["runner_up"]
    assert row["style_runner_up"] == "" and (row["visual_style"], row["status"]) == ("bean_explainer", "SCRIPT_READY")
    assert row["comments"] == []


def test_nothing_unfinished_names_stick_afterwards(migrated):
    con = sqlite3.connect(migrated[0])
    left = [r[0] for r in con.execute(
        "SELECT id FROM videos WHERE 'stick' IN (visual_style, style_pick, style_runner_up) ORDER BY id")]
    con.close()
    assert left == ["archived", "partly", "published", "rejected"]


def test_a_second_run_is_a_no_op(migrated, tmp_path):
    db, _before = migrated
    first = _rows(db)
    result = tdb.migrate(db, migrations_dir=tmp_path / "migrations_to_0034")
    assert result.applied == [] and _rows(db) == first


def test_a_videos_table_without_the_later_columns_does_not_stop_the_migration():
    """A database adopted from a very old install reaches this migration before
    start-up adds its missing columns (the API and MCP suites build such tables)."""
    import importlib.util
    path = next(m.path for m in tdb.discover() if m.version == 34)
    spec = importlib.util.spec_from_file_location("m0034", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE projects (id TEXT, default_visual_style TEXT)")
    con.execute("CREATE TABLE videos (id TEXT, status TEXT, visual_style TEXT, archived_at TEXT, created_at TEXT)")
    con.execute("CREATE TABLE comments (id INTEGER PRIMARY KEY, video_id TEXT, author TEXT, content TEXT, "
                "created_at TEXT)")
    con.execute("ALTER TABLE videos ADD COLUMN updated_at TEXT")
    for vid, status in (("old", "PUBLISHED"), ("proposed", "TOPIC_PROPOSED"), ("script", "SCRIPT_READY"),
                        ("ready", "VIDEO_READY")):
        con.execute("INSERT INTO videos VALUES (?, ?, 'stick', NULL, '2026-01-01T00:00:00Z', NULL)", (vid, status))
    mod.up(con)
    rows = dict(con.execute("SELECT id, visual_style || ' ' || status FROM videos"))
    assert rows == {"old": "stick PUBLISHED", "proposed": "auto TOPIC_PROPOSED", "script": "auto TOPIC_APPROVED",
                    "ready": "auto VIDEO_READY"}
