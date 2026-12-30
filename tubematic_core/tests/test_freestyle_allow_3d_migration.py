"""The 0037 migration (TMDEV-272): videos.allow_3d, videos.drawn_in_3d and
projects.default_allow_3d, Freestyle's Allow 3D switch.

No backfill. What matters is that nothing that exists starts drawing in 3D
(every switch is off after the upgrade), that existing rows keep what they
had, and that a re-run is a no-op.
"""
import pathlib
import shutil
import sqlite3
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from tubematic_core import db as tdb  # noqa: E402

KEPT = ("status", "visual_style", "style_pick", "resolved_renderer", "idea")


@pytest.fixture(autouse=True)
def _backups_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setenv("TUBEMATIC_BACKUPS_DIR", str(tmp_path / "backups"))


def _db_before_0037(tmp_path) -> pathlib.Path:
    older = tmp_path / "migrations_before_0037"
    older.mkdir()
    for mig in tdb.discover():
        if mig.version < 37:
            shutil.copy(mig.path, older / mig.path.name)
    db = tmp_path / "data" / "tubematic.db"
    db.parent.mkdir(parents=True)
    tdb.migrate(db, migrations_dir=older)
    con = sqlite3.connect(db)
    con.execute("INSERT INTO projects (id, name, created_at) VALUES ('space', 'Space', '2026-01-01T00:00:00Z')")
    for vid, status, style, renderer in (("free", "TOPIC_PROPOSED", "freestyle", ""),
                                         ("drawn", "VOICE_READY", "freestyle", "dom"),
                                         ("world", "VIDEO_READY", "cartoon_3d", "")):
        con.execute("INSERT INTO videos (id, topic, status, visual_style, resolved_renderer, created_at, "
                    "updated_at) VALUES (?, 't', ?, ?, ?, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')",
                    (vid, status, style, renderer))
    con.commit()
    con.close()
    return db


def _rows(db, table, cols) -> dict:
    con = sqlite3.connect(db)
    out = {r[0]: tuple(r[1:]) for r in con.execute(f"SELECT id, {', '.join(cols)} FROM {table}")}
    con.close()
    return out


def test_every_switch_is_off_after_the_upgrade_and_nothing_else_changes(tmp_path):
    db = _db_before_0037(tmp_path)
    before = _rows(db, "videos", KEPT)
    result = tdb.migrate(db)
    assert 37 in result.applied
    assert _rows(db, "videos", KEPT) == before
    # a Cartoon 3D video is not "drawn in 3D": that column is about a Freestyle video's own scenes
    assert set(_rows(db, "videos", ("allow_3d", "drawn_in_3d")).values()) == {(0, 0)}
    assert _rows(db, "projects", ("default_allow_3d",))["space"] == (0,)


def test_a_new_video_and_a_new_domain_start_with_the_switch_off(tmp_path):
    db = _db_before_0037(tmp_path)
    tdb.migrate(db)
    con = sqlite3.connect(db)
    con.execute("INSERT INTO videos (id, topic, created_at, updated_at) VALUES ('new', 't', 'x', 'x')")
    con.execute("INSERT INTO projects (id, name, created_at) VALUES ('new', 'New', 'x')")
    con.commit()
    assert con.execute("SELECT allow_3d, drawn_in_3d FROM videos WHERE id = 'new'").fetchone() == (0, 0)
    assert con.execute("SELECT default_allow_3d FROM projects WHERE id = 'new'").fetchone() == (0,)
    con.close()


def test_a_second_run_is_a_no_op(tmp_path):
    db = _db_before_0037(tmp_path)
    tdb.migrate(db)
    again = tdb.migrate(db)
    assert again.applied == [] and again.backup_path is None
