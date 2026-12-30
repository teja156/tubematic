"""The 0036 migration (TMDEV-270): Freestyle replaces Auto.

What matters: 'auto' is renamed on every row (finished and archived ones too);
videos.idea exists afterwards; the setting that listed the styles Auto could
pick is gone; an old-Auto video that already has a script is marked as the
mixed scene system it was written with, unless it is a Cartoon 3D one or is
waiting at the topic for a new script (a video sent back from a removed style
keeps its old text and is a Freestyle video); a style
Auto picked for a scripted video stays (its script was written for it); an
unfinished video Auto picked for that has no script yet goes back to Freestyle,
with the pick dropped and one comment; a style a person chose is never touched;
and no row gets a new updated_at (the worker would announce it a second time).
"""
import pathlib
import shutil
import sqlite3
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from tubematic_core import db as tdb  # noqa: E402

STAMP = "2026-01-01T00:00:00Z"
PICKED = ("style_pick", "style_runner_up", "style_reason", "resolved_renderer", "resolved_visual_style",
          "insert_styles", "insert_reason")
# The formula picked for the old style. A person's own choice (formula_choice) is not among them.
FORMULA = ("formula_pick", "formula_runner_up", "formula_reason", "formula_evidence")
# id, status, visual_style, style_pick, scripted, resolved_renderer, archived_at
VIDEOS = [
    # Scripted, written with no pick: the mixed scene system (Cartoon 3D excepted).
    ("scripted_nopick", "SCRIPT_READY", "auto", "", True, "", None),
    ("scripted_blank", "SCRIPT_READY", "", "", True, "dom", None),
    ("scripted_cartoon", "SCRIPT_READY", "auto", "", True, "cartoon_3d", None),
    ("scripted_scenes", "SCRIPT_READY", "auto", "scenes", True, "", None),
    # Scripted, Auto picked a pack: kept to the end.
    ("scripted_pack", "SCRIPT_READY", "bean_explainer", "bean_explainer", True, "dom", None),
    # Unfinished and unscripted, Auto picked: back to Freestyle.
    ("unscripted_pack", "TOPIC_APPROVED", "bean_explainer", "bean_explainer", False, "dom", None),
    ("unscripted_scenes", "TOPIC_APPROVED", "auto", "scenes", False, "dom", None),
    ("unscripted_cartoon", "REVISION_REQUESTED", "cartoon_3d", "cartoon_3d", False, "cartoon_3d", None),
    # Unscripted and finished or archived: history, only the rename.
    ("finished_scenes", "PUBLISHED", "auto", "scenes", False, "dom", None),
    ("finished_pack", "FAILED", "bean_explainer", "bean_explainer", False, "dom", None),
    ("archived_scenes", "TOPIC_APPROVED", "auto", "scenes", False, "dom", "2026-01-02T00:00:00Z"),
    ("archived_pack", "TOPIC_APPROVED", "bean_explainer", "bean_explainer", False, "dom", "2026-01-02T00:00:00Z"),
    # Scripted, with a pick that is not the mixed-scenes mark: the pick is kept as it is.
    ("scripted_auto_pack_pick", "SCRIPT_READY", "auto", "bean_explainer", True, "dom", None),
    # Unfinished and unscripted, but the pick is not the style: not Auto's pick, left as it is.
    ("unscripted_other_pick", "TOPIC_APPROVED", "bean_explainer", "night_signal", False, "dom", None),
    # A style a person chose (style_pick ''): never touched.
    ("chosen_unscripted", "TOPIC_APPROVED", "bean_explainer", "", False, "dom", None),
    ("chosen_scripted", "SCRIPT_READY", "bean_explainer", "", True, "dom", None),
    # No style and nothing to mark.
    ("auto_proposed", "TOPIC_PROPOSED", "auto", "", False, "", None),
    # Waiting at the topic for a new script, with the old text still on the row (0035 and the
    # earlier style removals send a video back that way): a Freestyle video, never marked.
    ("sent_back_scripted", "TOPIC_APPROVED", "auto", "", True, "", None),
    # A script revision of a pick-less old-Auto video: its script stands, so it is marked.
    ("scripted_revision", "REVISION_REQUESTED", "auto", "", True, "", None),
]
REWRITTEN = ("unscripted_pack", "unscripted_scenes", "unscripted_cartoon")


@pytest.fixture(autouse=True)
def _backups_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setenv("TUBEMATIC_BACKUPS_DIR", str(tmp_path / "backups"))


def _through(tmp_path, version) -> pathlib.Path:
    out = tmp_path / f"migrations_to_{version}"
    out.mkdir()
    for mig in tdb.discover():
        if mig.version <= version:
            shutil.copy(mig.path, out / mig.path.name)
    return out


def _db_at_0035(tmp_path) -> pathlib.Path:
    db = tmp_path / "data" / "tubematic.db"
    db.parent.mkdir(parents=True)
    tdb.migrate(db, migrations_dir=_through(tmp_path, 35))
    con = sqlite3.connect(db)
    for pid, style in (("p_auto", "auto"), ("p_bean", "bean_explainer"), ("p_none", "")):
        con.execute("INSERT INTO projects (id, name, default_visual_style, created_at) VALUES (?, ?, ?, ?)",
                    (pid, pid, style, STAMP))
    con.executemany("INSERT INTO settings (key, value) VALUES (?, ?)",
                    [("external_styles_in_auto", '["ext_one"]'), ("watermark_enabled", "1")])
    for n, (vid, status, style, pick, scripted, renderer, archived) in enumerate(VIDEOS):
        con.execute(
            "INSERT INTO videos (id, topic, status, visual_style, style_pick, style_runner_up, style_reason, "
            "resolved_visual_style, resolved_renderer, insert_styles, insert_reason, archived_at, created_at, "
            "updated_at) VALUES (?, ?, ?, ?, ?, 'night_signal', 'because', 'light', ?, '[\"code_scenes\"]', "
            "'helps', ?, ?, ?)",
            (vid, f"topic {vid}", status, style, pick, renderer, archived, f"2026-01-01T00:00:{n:02d}Z",
             f"2026-01-03T00:00:{n:02d}Z"))
        if scripted:
            con.execute("UPDATE videos SET script = 'A script.' WHERE id = ?", (vid,))
    con.execute("UPDATE videos SET formula_pick = 'follow-the-flow', formula_runner_up = 'escalating-ladder', "
                "formula_reason = 'suits the style', formula_evidence = '{}', formula_choice = 'incident-file'")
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
    con.close()
    return out


@pytest.fixture
def migrated(tmp_path):
    db = _db_at_0035(tmp_path)
    before = _rows(db)
    assert "idea" not in next(iter(before.values()))
    # Only up to 0036: this file compares whole rows, and a later migration adds columns of its own
    # (0037's allow_3d, which test_freestyle_allow_3d_migration.py holds).
    upto = tmp_path / "migrations_to_0036"
    upto.mkdir()
    for mig in tdb.discover():
        if mig.version <= 36:
            shutil.copy(mig.path, upto / mig.path.name)
    result = tdb.migrate(db, migrations_dir=upto)
    assert 36 in result.applied
    return db, before, _rows(db)


def test_the_idea_column_is_added_and_empty_everywhere(migrated):
    _db, _before, after = migrated
    assert {r["idea"] for r in after.values()} == {""}


def test_auto_is_renamed_on_every_video_finished_and_archived_included(migrated):
    _db, _before, after = migrated
    assert not [vid for vid, r in after.items() if r["visual_style"] == "auto"]
    for vid in ("scripted_nopick", "scripted_cartoon", "scripted_scenes", "unscripted_scenes", "finished_scenes",
                "archived_scenes", "auto_proposed"):
        assert after[vid]["visual_style"] == "freestyle", vid


def test_a_blank_style_is_left_blank(migrated):
    assert migrated[2]["scripted_blank"]["visual_style"] == ""


def test_a_domain_default_of_auto_becomes_freestyle(migrated):
    con = sqlite3.connect(migrated[0])
    got = dict(con.execute("SELECT id, default_visual_style FROM projects"))
    con.close()
    assert got["p_auto"] == "freestyle" and got["p_bean"] == "bean_explainer" and got["p_none"] == ""


def test_the_setting_that_listed_auto_s_external_styles_is_deleted(migrated):
    con = sqlite3.connect(migrated[0])
    keys = {r[0] for r in con.execute("SELECT key FROM settings")}
    con.close()
    assert "external_styles_in_auto" not in keys and "watermark_enabled" in keys


@pytest.mark.parametrize("vid", ["scripted_nopick", "scripted_blank", "scripted_revision"])
def test_a_scripted_old_auto_video_with_no_pick_is_marked_mixed_scenes(migrated, vid):
    assert migrated[2][vid]["style_pick"] == "scenes"


def test_a_video_waiting_at_the_topic_for_a_new_script_is_a_freestyle_video(migrated):
    _db, before, after = migrated
    row = after["sent_back_scripted"]
    assert (row["status"], row["visual_style"], row["style_pick"]) == ("TOPIC_APPROVED", "freestyle", "")
    assert row["script"] == before["sent_back_scripted"]["script"] and row["comments"] == []


# id, status, removed style, voiced
SENT_BACK = [("removed_script_ready", "SCRIPT_READY", "comic_panels", False),
             ("removed_script_revision", "REVISION_REQUESTED", "process_cast", False),
             ("removed_voiced", "VOICE_READY", "archive_engraving", True)]


def test_a_scripted_video_0035_sent_back_from_a_removed_style_ends_as_freestyle(tmp_path):
    """The two migrations of one upgrade, in a row: 0035 sends a scripted video in a removed style
    back to the topic and keeps its old script text, and 0036 must not take that text for a
    mixed-scenes script. The upgrade notes and the comment on the video say it has no style."""
    db = tmp_path / "data" / "tubematic.db"
    db.parent.mkdir(parents=True)
    tdb.migrate(db, migrations_dir=_through(tmp_path, 34))
    con = sqlite3.connect(db)
    for vid, status, style, voiced in SENT_BACK:
        con.execute(
            "INSERT INTO videos (id, topic, status, visual_style, script, script_segments, voice_file_path, "
            "created_at, updated_at) VALUES (?, ?, ?, ?, 'A script.', '[{\"voice\": \"A script.\"}]', ?, ?, ?)",
            (vid, f"topic {vid}", status, style, f"/jobs/{vid}/audio.mp3" if voiced else "", STAMP, STAMP))
    con.commit()
    con.close()
    upto = tmp_path / "upto_0036"
    upto.mkdir()
    for mig in tdb.discover():
        if mig.version <= 36:
            shutil.copy(mig.path, upto / mig.path.name)
    result = tdb.migrate(db, migrations_dir=upto)
    assert {35, 36} <= set(result.applied)
    after = _rows(db)
    for vid, _status, _style, _voiced in SENT_BACK:
        row = after[vid]
        assert (row["status"], row["visual_style"], row["style_pick"]) == ("TOPIC_APPROVED", "freestyle", ""), vid
        assert row["script"] == "A script." and len(row["comments"]) == 1 and "no style" in row["comments"][0], vid


def test_a_scripted_cartoon_3d_video_is_not_marked(migrated):
    row = migrated[2]["scripted_cartoon"]
    assert row["style_pick"] == "" and row["resolved_renderer"] == "cartoon_3d"


def test_a_video_already_marked_keeps_its_mark_and_everything_else(migrated):
    _db, before, after = migrated
    row = after["scripted_scenes"]
    assert row["style_pick"] == "scenes" and row["comments"] == []
    assert (row["style_runner_up"], row["style_reason"], row["resolved_renderer"], row["insert_styles"]) == \
        tuple(before["scripted_scenes"][c] for c in ("style_runner_up", "style_reason", "resolved_renderer",
                                                     "insert_styles"))


def test_a_scripted_video_with_a_pick_is_never_overwritten_with_the_mixed_scenes_mark(migrated):
    row = migrated[2]["scripted_auto_pack_pick"]
    assert (row["visual_style"], row["style_pick"]) == ("freestyle", "bean_explainer") and row["comments"] == []


def test_a_pick_that_is_not_the_videos_own_style_is_left_as_it_is(migrated):
    _db, before, after = migrated
    row = after["unscripted_other_pick"]
    assert (row["visual_style"], row["style_pick"]) == ("bean_explainer", "night_signal")
    assert row["comments"] == [] and {c: row[c] for c in PICKED} == {c: before["unscripted_other_pick"][c] for c in PICKED}


def test_a_video_that_keeps_its_style_keeps_its_formula(migrated):
    _db, _before, after = migrated
    for vid in ("scripted_pack", "chosen_unscripted", "finished_pack", "scripted_nopick"):
        assert after[vid]["formula_pick"] == "follow-the-flow" and after[vid]["formula_evidence"] == "{}"


def test_a_scripted_video_auto_picked_a_pack_for_keeps_its_style_and_pick(migrated):
    _db, before, after = migrated
    row = after["scripted_pack"]
    assert (row["visual_style"], row["style_pick"]) == ("bean_explainer", "bean_explainer")
    assert {c: row[c] for c in PICKED} == {c: before["scripted_pack"][c] for c in PICKED}
    assert row["comments"] == []


@pytest.mark.parametrize("vid", REWRITTEN)
def test_an_unfinished_unscripted_pick_goes_back_to_freestyle_with_one_comment(migrated, vid):
    _db, before, after = migrated
    row = after[vid]
    assert row["visual_style"] == "freestyle"
    assert {c: row[c] for c in PICKED} == {c: "" for c in PICKED}
    # the formula was picked for the style that is gone: it is picked again, for the idea. A person's choice stays
    assert {c: row[c] for c in FORMULA} == {c: "" for c in FORMULA}
    assert row["formula_choice"] == "incident-file"
    assert row["status"] == before[vid]["status"] and row["topic"] == before[vid]["topic"]
    assert len(row["comments"]) == 1 and "Freestyle" in row["comments"][0]
    assert "choose that style at the topic" in row["comments"][0]


@pytest.mark.parametrize("vid, style", [("finished_scenes", "freestyle"), ("finished_pack", "bean_explainer"),
                                        ("archived_scenes", "freestyle"), ("archived_pack", "bean_explainer")])
def test_a_finished_or_archived_unscripted_video_is_left_alone_but_for_the_rename(migrated, vid, style):
    _db, before, after = migrated
    row = after[vid]
    assert row["visual_style"] == style and row["comments"] == []
    assert {c: row[c] for c in PICKED} == {c: before[vid][c] for c in PICKED}


@pytest.mark.parametrize("vid", ["chosen_unscripted", "chosen_scripted"])
def test_a_style_a_person_chose_is_never_touched(migrated, vid):
    _db, before, after = migrated
    assert after[vid] == {**before[vid], "idea": ""}


def test_a_video_with_nothing_to_mark_gets_no_comment_and_no_pick(migrated):
    row = migrated[2]["auto_proposed"]
    assert row["style_pick"] == "" and row["comments"] == []


def test_updated_at_is_unchanged_on_every_row(migrated):
    _db, before, after = migrated
    assert {vid: r["updated_at"] for vid, r in after.items()} == {vid: r["updated_at"] for vid, r in before.items()}
    assert len(after) == len(VIDEOS)
