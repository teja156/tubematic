"""A Freestyle video's idea is written before its script (TMDEV-267, TMDEV-270): record_video_idea, get_video's idea,
idea_owed and domain, and the rules that give an idea back.

What matters most here:

  * record_video_idea is the one way an idea is stored, so every condition it checks (TOPIC_APPROVED, a Freestyle video
    that nobody gave a style, no idea yet, not archived) must also hold in the UPDATE itself, or a write racing it lands
    on a video that moved on.
  * A style a person chose is never replaced and is never asked for an idea: the whole video is made in it.
  * The idea is what the script and the judges are held to, so a topic revision (or a new style) gives it back: an idea
    written for the old topic would be checked against a video about another one.
  * "auto", the name before 3.0, is stored as "freestyle" wherever a style is written.

Run from repo root: pytest mcp/tests/
"""
import json
from datetime import datetime, timezone

import pytest

import server
from sample_angle import ANGLE
from builtin_gpu import store_builtin_probe
from tubematic_core import visual_styles as tvs

IDEA = {"opening": "A phone lights up in a dark bedroom.", "middle": "Its light climbs the wall with every message.",
        "payoff": "The whole room is red."}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(server, "DB_FILE", tmp_path / "test.db")
    monkeypatch.setattr(server, "JOBS_DIR", tmp_path / "jobs")
    server._init_db()
    return tmp_path / "test.db"


def _video(vid="vid_1", status="TOPIC_APPROVED", style="freestyle", pick="", idea=None, project=None):
    with server._conn() as con:
        con.execute(
            "INSERT INTO videos (id, project_id, topic, status, visual_style, style_pick, idea, created_at, updated_at) "
            "VALUES (?, ?, 'a topic', ?, ?, ?, ?, ?, ?)",
            (vid, project, status, style, pick, json.dumps(idea) if idea else "", _now(), _now()))
    return vid


def _row(vid="vid_1"):
    with server._conn() as con:
        return dict(con.execute("SELECT status, visual_style, style_pick, idea FROM videos WHERE id = ?",
                                (vid,)).fetchone())


def _comments(vid="vid_1"):
    with server._conn() as con:
        return [dict(r) for r in con.execute("SELECT author, content FROM comments WHERE video_id = ? ORDER BY id",
                                             (vid,)).fetchall()]


def _resolved(vid="vid_1"):
    with server._conn() as con:
        return tuple(con.execute("SELECT resolved_renderer, resolved_visual_style FROM videos WHERE id = ?",
                                 (vid,)).fetchone())


def _set_resolved(renderer, canvas, vid="vid_1"):
    with server._conn() as con:
        con.execute("UPDATE videos SET resolved_renderer = ?, resolved_visual_style = ? WHERE id = ?",
                    (renderer, canvas, vid))


# ── record_video_idea ────────────────────────────────────────────────────────

def test_the_idea_is_stored_commented_and_read_back(db):
    _video()
    assert server.get_video("vid_1")["idea_owed"] is True
    out = server.record_video_idea("vid_1", IDEA)
    assert out["video_id"] == "vid_1" and out["idea"] == IDEA
    assert out["style"]["authoring_skill"] == "tubematic-freestyle" == tvs.FREESTYLE_SKILL
    assert json.loads(_row()["idea"]) == IDEA
    assert _comments() == [{"author": "agent", "content": tvs.idea_comment(IDEA)}]
    got = server.get_video("vid_1")
    assert got["idea"] == IDEA and got["idea_owed"] is False
    assert _row()["status"] == "TOPIC_APPROVED"        # the idea moves nothing along


def test_an_ideas_lines_are_stored_on_one_line_each(db):
    _video()
    server.record_video_idea("vid_1", {**IDEA, "middle": "  Its light\n climbs   the wall.  "})
    assert json.loads(_row()["idea"])["middle"] == "Its light climbs the wall."


@pytest.mark.parametrize("idea", [
    None, "a phone", [], {},
    {"opening": "a", "payoff": "b"},                                   # a key missing
    {**IDEA, "style": "night_signal"},                                 # a key too many
    {**IDEA, "middle": "   "},                                         # blank
    {**IDEA, "payoff": ""},
    {**IDEA, "opening": 3},
    {**IDEA, "payoff": "x" * (tvs.IDEA_LINE_MAX_CHARS + 1)},          # a line over the limit
])
def test_a_badly_shaped_idea_is_refused_and_changes_nothing(db, idea):
    _video()
    out = server.record_video_idea("vid_1", idea)
    assert "error" in out and out["error"].startswith("idea")
    assert _row()["idea"] == "" and _comments() == []


def test_a_line_of_exactly_the_limit_is_taken(db):
    _video()
    assert "error" not in server.record_video_idea("vid_1", {**IDEA, "payoff": "x" * tvs.IDEA_LINE_MAX_CHARS})


def test_an_unknown_video_is_refused(db):
    assert "Video not found" in server.record_video_idea("vid_none", IDEA)["error"]
    assert "error" in server.record_video_idea("../x", IDEA)


def test_an_archived_video_is_refused(db):
    _video()
    with server._conn() as con:
        con.execute("UPDATE videos SET archived_at = ? WHERE id = 'vid_1'", (_now(),))
    assert server.record_video_idea("vid_1", IDEA)["error"] == "video_archived"
    assert _row()["idea"] == ""


def test_a_style_a_person_chose_takes_no_idea_and_is_never_replaced(db):
    _video(style="motion_graphics")
    err = server.record_video_idea("vid_1", IDEA)["error"]
    assert "chosen by a person" in err and "motion_graphics" in err
    assert _row()["visual_style"] == "motion_graphics" and _row()["idea"] == "" and _comments() == []
    assert server.get_video("vid_1")["idea_owed"] is False


def test_a_mixed_scenes_video_takes_no_idea(db):
    _video(pick="scenes")
    assert "mixed-scenes video" in server.record_video_idea("vid_1", IDEA)["error"]
    assert _row()["idea"] == "" and server.get_video("vid_1")["idea_owed"] is False


def test_the_idea_is_written_once(db):
    _video()
    assert "error" not in server.record_video_idea("vid_1", IDEA)
    err = server.record_video_idea("vid_1", {**IDEA, "payoff": "A different ending."})["error"]
    assert "already recorded" in err
    assert json.loads(_row()["idea"]) == IDEA and len(_comments()) == 1


@pytest.mark.parametrize("status", ["TOPIC_PROPOSED", "SCRIPT_READY", "VOICE_READY", "REVISION_REQUESTED", "VIDEO_READY"])
def test_only_at_topic_approved(db, status):
    _video(status=status)
    err = server.record_video_idea("vid_1", IDEA)["error"]
    assert "TOPIC_APPROVED" in err and status in err
    assert _row()["idea"] == ""


def test_the_update_repeats_every_check(db, monkeypatch):
    """The row is read, then the UPDATE runs: a change committed in between (simulated right after the read) must leave the
    video untouched. Mutation-check: dropping any clause of the UPDATE's WHERE makes one of these land."""
    real_row = server._idea_row
    for change in ("UPDATE videos SET status = 'SCRIPT_READY'",
                   "UPDATE videos SET visual_style = 'motion_graphics'",
                   "UPDATE videos SET style_pick = 'scenes'",
                   f"UPDATE videos SET archived_at = '{_now()}'",
                   "UPDATE videos SET idea = '{\"opening\": \"x\", \"middle\": \"y\", \"payoff\": \"z\"}'"):
        with server._conn() as con:
            con.execute("DELETE FROM videos")
        _video()

        def racing(vid, _change=change):
            row = real_row(vid)
            with server._conn() as con:
                con.execute(_change + " WHERE id = 'vid_1'")
            return row

        monkeypatch.setattr(server, "_idea_row", racing)
        err = server.record_video_idea("vid_1", IDEA)
        assert "changed while the call was in flight" in err["error"], change
        assert _comments() == [], change
        assert json.loads(_row()["idea"] or "{}") != IDEA, change


# ── get_video ────────────────────────────────────────────────────────────────

def test_get_video_has_no_style_routing_and_names_the_domain(db):
    with server._conn() as con:
        con.execute("INSERT INTO projects (id, name, description, created_at) VALUES "
                    "('p1', 'Networking', 'How the internet works', ?)", (_now(),))
    _video(project="p1")
    got = server.get_video("vid_1")
    assert "style_routing" not in got
    assert got["domain"] == {"name": "Networking", "description": "How the internet works"}
    assert got["idea"] is None and got["idea_owed"] is True
    assert got["style"]["id"] == "freestyle" and got["style"]["label"] == "Freestyle"


def test_a_video_with_no_domain_has_an_empty_one(db):
    _video()
    assert server.get_video("vid_1")["domain"] == {"name": "", "description": ""}


def test_a_freestyle_video_is_owed_an_idea_whatever_its_status_until_it_has_one(db):
    _video("a", status="TOPIC_PROPOSED")
    _video("b", status="SCRIPT_READY", idea=IDEA)
    assert server.get_video("a")["idea_owed"] is True
    got = server.get_video("b")
    assert got["idea_owed"] is False and got["idea"] == IDEA


def test_an_unreadable_stored_idea_reads_as_none_and_owed(db):
    _video()
    with server._conn() as con:
        con.execute("UPDATE videos SET idea = '{not json'")
    got = server.get_video("vid_1")
    assert got["idea"] is None and got["idea_owed"] is True


def test_a_freestyle_video_takes_no_inserts(db):
    """get_video says the choice is made and nothing is hosted; choose_inserts refuses with the reason."""
    _video()
    routing = server.get_video("vid_1")["insert_routing"]
    assert routing["decided"] is True and routing["host"] is False and routing["unavailable_reason"]
    assert server.choose_inserts("vid_1", [], "No insert helps.")["error"] == server.FREESTYLE_NO_INSERTS
    assert server.choose_inserts("vid_1", ["code_scenes"], "Code.")["error"] == server.FREESTYLE_NO_INSERTS


# ── the name before 3.0 ──────────────────────────────────────────────────────

def test_update_video_stores_auto_as_freestyle(db):
    _video(status="TOPIC_PROPOSED", style="motion_graphics")
    assert "error" not in server.update_video("vid_1", visual_style="auto")
    assert _row()["visual_style"] == "freestyle"


def test_upsert_project_stores_an_auto_default_as_freestyle(db):
    out = server.upsert_project("dom", "Dom", default_visual_style="auto")
    assert out["default_visual_style"] == "freestyle"
    with server._conn() as con:
        assert con.execute("SELECT default_visual_style FROM projects WHERE id = 'dom'").fetchone()[0] == "freestyle"
    assert server.create_video("dom", "A topic", "curriculum", 7, **ANGLE)["visual_style"] == "freestyle"


# ── giving an idea back ──────────────────────────────────────────────────────

def test_a_topic_revision_gives_the_idea_back(db):
    _video(status="REVISION_REQUESTED", idea=IDEA)
    assert server.get_video("vid_1")["idea_owed"] is False
    assert server.set_video_status("vid_1", "TOPIC_PROPOSED")["status"] == "TOPIC_PROPOSED"
    assert _row() == {"status": "TOPIC_PROPOSED", "visual_style": "freestyle", "style_pick": "", "idea": ""}
    assert server.get_video("vid_1")["idea_owed"] is True and server.get_video("vid_1")["idea"] is None


def test_the_guarded_status_write_gives_it_back_too(db):
    _video(status="REVISION_REQUESTED", idea=IDEA)
    server.set_video_status("vid_1", "TOPIC_PROPOSED", only_if_current_status="REVISION_REQUESTED")
    assert _row()["idea"] == ""


def test_a_person_chosen_style_survives_a_topic_revision(db):
    _video(status="REVISION_REQUESTED", style="motion_graphics")
    server.set_video_status("vid_1", "TOPIC_PROPOSED")
    assert _row()["visual_style"] == "motion_graphics"


def test_a_revision_gives_a_pick_from_before_3_0_back_to_freestyle(db):
    """The old Auto's pick is given up: nothing picks a style for a video any more."""
    _video(status="REVISION_REQUESTED", style="bean_explainer", pick="bean_explainer")
    server.set_video_status("vid_1", "TOPIC_PROPOSED")
    assert (_row()["visual_style"], _row()["style_pick"]) == ("freestyle", "")
    _video("vid_2", status="REVISION_REQUESTED", style="freestyle", pick="scenes")
    server.set_video_status("vid_2", "TOPIC_PROPOSED")
    assert (_row("vid_2")["visual_style"], _row("vid_2")["style_pick"]) == ("freestyle", "")


def test_other_transitions_keep_the_idea(db):
    _video(idea=IDEA)
    server.set_video_status("vid_1", "SCRIPT_READY")
    assert json.loads(_row()["idea"]) == IDEA


def test_a_new_style_at_the_topic_clears_the_idea_and_the_same_one_keeps_it(db):
    _video(status="TOPIC_PROPOSED", idea=IDEA)
    assert "error" not in server.update_video("vid_1", visual_style="freestyle")
    assert json.loads(_row()["idea"]) == IDEA
    assert "error" not in server.update_video("vid_1", visual_style="auto")        # the same style, by its old name
    assert json.loads(_row()["idea"]) == IDEA
    assert "error" not in server.update_video("vid_1", visual_style="bean_explainer")
    assert _row() == {"status": "TOPIC_PROPOSED", "visual_style": "bean_explainer", "style_pick": "", "idea": ""}
    # and a pack a person chose keeps whatever it holds when sent again
    assert "error" not in server.update_video("vid_1", visual_style="bean_explainer")
    assert _row()["visual_style"] == "bean_explainer"


def test_changing_the_style_clears_a_pick_from_before_3_0(db):
    _video(status="TOPIC_PROPOSED", style="bean_explainer", pick="bean_explainer")
    assert "error" not in server.update_video("vid_1", visual_style="bean_explainer")
    assert _row()["style_pick"] == "bean_explainer"
    assert "error" not in server.update_video("vid_1", visual_style="motion_graphics")
    assert _row()["style_pick"] == ""


# ── a new decision starts the scene choices over ─────────────────────────────

def test_a_topic_revision_clears_the_scene_choices_of_a_freestyle_video(db):
    _video(status="REVISION_REQUESTED")
    _set_resolved("cartoon_3d", "dark")
    server.set_video_status("vid_1", "TOPIC_PROPOSED")
    assert _resolved() == ("", "")


def test_a_topic_revision_keeps_the_scene_choices_of_a_style_a_person_chose(db):
    _video(status="REVISION_REQUESTED", style="illustrated")
    _set_resolved("", "dark")
    server.set_video_status("vid_1", "TOPIC_PROPOSED")
    assert _resolved() == ("", "dark")


def test_a_person_changing_the_style_clears_the_old_scene_choices(db):
    """A video that settled on Cartoon 3D, back at its topic: a person picks another style, and the recorded renderer
    must go with the old one, or the worker still renders it as Cartoon 3D."""
    _video(status="TOPIC_PROPOSED")
    _set_resolved("cartoon_3d", "dark")
    assert "error" not in server.update_video("vid_1", visual_style="auto")           # the same value
    assert _resolved() == ("cartoon_3d", "dark")
    assert "error" not in server.update_video("vid_1", visual_style="bean_explainer")
    assert _resolved() == ("", "")


def test_a_style_and_a_recorded_renderer_or_canvas_are_never_written_together(db):
    _video(status="TOPIC_PROPOSED")
    err = server.update_video("vid_1", visual_style="freestyle", resolved_visual_style="dark")
    assert "cannot be written in one call" in err["error"]
    assert _resolved() == ("", "")


def test_a_style_change_with_a_mascot_is_not_judged_against_the_old_3d_renderer(db):
    """The same UPDATE clears the renderer, so the clash check must not use it."""
    store_builtin_probe({"configured": True, "ok": True})
    with server._conn() as con:
        con.execute("INSERT INTO mascots (id, name, status, approved_version, archived, created_at, updated_at) "
                    "VALUES ('moss', 'Moss', 'READY', 1, 0, ?, ?)", (_now(), _now()))
        con.execute("INSERT INTO mascot_versions (mascot_id, version, code, created_at, approved_at) "
                    "VALUES ('moss', 1, '// c', ?, ?)", (_now(), _now()))
    _video(status="TOPIC_PROPOSED")
    _set_resolved("cartoon_3d", "")
    out = server.update_video("vid_1", visual_style="motion_graphics", mascot_id="moss")
    assert "error" not in out, out
    assert _resolved() == ("", "") and _row()["visual_style"] == "motion_graphics"
