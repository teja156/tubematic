"""The 0033 migration (TMDEV-263): videos.judge_verdict, what the frame judges
decided for the video submit_render queued.

No backfill: '' means "not judged", which is true of every video queued before
the upgrade. What matters is that existing videos keep what they had, that
none of them is read as handed over (Auto Pilot holds those back), and that a
re-run is a no-op.
"""
import pathlib
import shutil
import sqlite3
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from tubematic_core import db as tdb  # noqa: E402

KEPT = ("status", "visual_style", "voice_file_path", "scene_config_path")


@pytest.fixture(autouse=True)
def _backups_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setenv("TUBEMATIC_BACKUPS_DIR", str(tmp_path / "backups"))


def _db_before_0033(tmp_path) -> pathlib.Path:
    older = tmp_path / "migrations_before_0033"
    older.mkdir()
    for mig in tdb.discover():
        if mig.version < 33:
            shutil.copy(mig.path, older / mig.path.name)
    db = tmp_path / "data" / "tubematic.db"
    db.parent.mkdir(parents=True)
    tdb.migrate(db, migrations_dir=older)
    con = sqlite3.connect(db)
    for vid, status in (("ready", "VIDEO_READY"), ("voiced", "VOICE_READY"), ("queued", "RENDER_QUEUED")):
        con.execute("INSERT INTO videos (id, topic, status, visual_style, voice_file_path, scene_config_path, "
                    "created_at, updated_at) VALUES (?, 't', ?, 'night_signal', '/jobs/a.mp3', '/jobs/s.json', "
                    "'2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')", (vid, status))
    con.commit()
    con.close()
    return db


def _rows(db, cols) -> dict:
    con = sqlite3.connect(db)
    out = {r[0]: tuple(r[1:]) for r in con.execute(f"SELECT id, {', '.join(cols)} FROM videos")}
    con.close()
    return out


def test_every_existing_video_is_unjudged_and_otherwise_untouched(tmp_path):
    db = _db_before_0033(tmp_path)
    before = _rows(db, KEPT)
    result = tdb.migrate(db)
    assert 33 in result.applied
    assert _rows(db, KEPT) == before
    assert set(_rows(db, ("judge_verdict",)).values()) == {("",)}


def test_a_new_video_starts_unjudged(tmp_path):
    db = _db_before_0033(tmp_path)
    tdb.migrate(db)
    con = sqlite3.connect(db)
    con.execute("INSERT INTO videos (id, topic, created_at, updated_at) VALUES ('new', 't', 'x', 'x')")
    con.commit()
    assert con.execute("SELECT judge_verdict FROM videos WHERE id = 'new'").fetchone() == ("",)
    con.close()


def test_a_second_run_is_a_no_op(tmp_path):
    db = _db_before_0033(tmp_path)
    tdb.migrate(db)
    again = tdb.migrate(db)
    assert again.applied == [] and again.backup_path is None
