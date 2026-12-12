"""Auto compares before it picks (TMDEV-263): choose_visual_style asks for the
treatments the agent sketched, and leaves them in the video's comments.

Auto used to classify a topic and take the style whose list of topics matched
it, which sent most topics to the plain, general styles. Now it sketches the
video each of the strongest few styles would make and picks the best one. The
tool cannot judge the sketches, but it can refuse a pick made without them, so
the comparison happens on every video and a person can read it.

Run from repo root: pytest mcp/tests/
"""
from datetime import datetime, timezone

import pytest

import server
from tubematic_core import visual_styles as tvs

VID = "vid_1"
AVAILABLE = {"motion_graphics", "night_signal", "bean_explainer", "scenes"}


def _t(style, **over):
    return {"style": style, "opening": "A phone lights up in the dark.", "payoff": "The message turns red.",
            "weakest": "none", **over}


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(server, "DB_FILE", tmp_path / "test.db")
    monkeypatch.setattr(server, "JOBS_DIR", tmp_path / "jobs")
    server._init_db()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with server._conn() as con:
        con.execute("INSERT INTO videos (id, topic, status, visual_style, created_at, updated_at) "
                    "VALUES (?, 'a topic', 'TOPIC_APPROVED', 'auto', ?, ?)", (VID, now, now))


def test_sound_treatments_pass():
    assert tvs.treatment_errors([_t("night_signal"), _t("motion_graphics")], "night_signal", "motion_graphics", AVAILABLE) == ""
    assert tvs.treatment_errors([_t("night_signal"), _t("motion_graphics"), _t("scenes"), _t("bean_explainer")],
                                "night_signal", "", AVAILABLE) == ""


@pytest.mark.parametrize("treatments, style, runner_up, fragment", [
    (None, "motion_graphics", "", "treatments must be a list"),
    ([_t("motion_graphics")], "motion_graphics", "", "treatments must be a list"),
    ([_t(s) for s in ("motion_graphics", "night_signal", "bean_explainer", "scenes", "motion_graphics")], "motion_graphics", "", "treatments must be a list"),
    ([_t("motion_graphics"), {"style": "night_signal", "opening": "x"}], "motion_graphics", "", "exactly the keys"),
    ([_t("motion_graphics"), _t("night_signal", payoff="  ")], "motion_graphics", "", "exactly the keys"),
    ([_t("motion_graphics"), _t("cartoon_3d")], "motion_graphics", "", "not a candidate this video can have now"),
    ([_t("motion_graphics"), _t("motion_graphics")], "motion_graphics", "", "twice"),
    ([_t("motion_graphics"), _t("night_signal", opening="x" * 300)], "motion_graphics", "", "longer than"),
    ([_t("bean_explainer"), _t("night_signal")], "motion_graphics", "", "no entry for the style you picked"),
    ([_t("motion_graphics"), _t("night_signal")], "motion_graphics", "bean_explainer", "no entry for the runner-up"),
])
def test_bad_treatments_are_refused(treatments, style, runner_up, fragment):
    assert fragment in tvs.treatment_errors(treatments, style, runner_up, AVAILABLE)


def test_a_pick_without_treatments_is_refused_and_changes_nothing(db):
    out = server.choose_visual_style(VID, "night_signal", "A scam text read message by message.", "motion_graphics")
    assert "treatments must be a list" in out["error"]
    with server._conn() as con:
        assert con.execute("SELECT visual_style, style_pick FROM videos WHERE id = ?", (VID,)).fetchone()[:] == ("auto", "")
        assert con.execute("SELECT COUNT(*) FROM comments").fetchone()[0] == 0


def test_a_pick_with_treatments_is_recorded_and_the_comparison_is_left_as_a_comment(db):
    out = server.choose_visual_style(
        VID, "night_signal", "A scam text read message by message.", "motion_graphics",
        treatments=[_t("motion_graphics", weakest="The phone screen is only a drawn box."),
                    _t("night_signal", weakest="The bank's reply, a custom scene.")])
    assert out.get("error") is None and out["visual_style"] == "night_signal"
    with server._conn() as con:
        comment = con.execute("SELECT author, content FROM comments WHERE video_id = ?", (VID,)).fetchone()
    assert comment["author"] == "agent"
    lines = comment["content"].split("\n")
    assert lines[0] == "Auto picked Night Signal after comparing 2 styles for this topic."
    # the picked style first, whatever order the agent gave them in
    assert lines[1].startswith("- Night Signal. Opening: A phone lights up") and "a custom scene." in lines[1]
    assert lines[2].startswith("- Photo Explainer. Opening:")


def test_the_candidates_say_what_each_style_is(db):
    cands = {c["id"]: c for c in server.get_video(VID)["style_routing"]["candidates"]}
    assert (cands["case_file_story"]["kind"], cands["case_file_story"]["scope"]) == ("template", "narrow")
    assert cands["case_file_story"]["custom_scenes"] is True
    assert cands["case_file_story"]["routing"]["requires"]
    assert (cands["motion_graphics"]["kind"], cands["motion_graphics"]["custom_scenes"]) == ("free", False)
    assert cands["cartoon_3d"]["kind"] == "world"
    assert (cands["scenes"]["kind"], cands["scenes"]["scope"], cands["scenes"]["custom_scenes"]) == ("free", "broad", False)
