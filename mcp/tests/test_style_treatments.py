"""Auto compares before it picks (TMDEV-263): choose_visual_style asks for the
treatments the agent sketched, and leaves them in the video's comments.

A pick also needs the idea (TMDEV-267): the topic's pictures, written before
the styles are looked at. A style that cannot draw it, by the agent's own
account, is refused, so an idea is never cut down to fit a style.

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
AVAILABLE = {"motion_graphics", "night_signal", "bean_explainer", "free_drawing"}


def _t(style, **over):
    return {"style": style, "opening": "A phone lights up in the dark.", "payoff": "The message turns red.",
            "cannot_draw": "", "weakest": "none", **over}


IDEA = {"opening": "A phone lights up in a dark bedroom.", "middle": "Its light climbs the wall with every message.",
        "payoff": "The whole room is red."}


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
    assert tvs.treatment_errors([_t("night_signal"), _t("motion_graphics"), _t("free_drawing"), _t("bean_explainer")],
                                "night_signal", "", AVAILABLE) == ""


@pytest.mark.parametrize("treatments, style, runner_up, fragment", [
    (None, "motion_graphics", "", "treatments must be a list"),
    ([_t("motion_graphics")], "motion_graphics", "", "treatments must be a list"),
    ([_t(s) for s in ("motion_graphics", "night_signal", "bean_explainer", "free_drawing", "motion_graphics")], "motion_graphics", "", "treatments must be a list"),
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
    out = server.choose_visual_style(VID, "night_signal", "A scam text read message by message.", "motion_graphics", idea=IDEA)
    assert "treatments must be a list" in out["error"]
    with server._conn() as con:
        assert con.execute("SELECT visual_style, style_pick FROM videos WHERE id = ?", (VID,)).fetchone()[:] == ("auto", "")
        assert con.execute("SELECT COUNT(*) FROM comments").fetchone()[0] == 0


def test_a_pick_with_treatments_is_recorded_and_the_comparison_is_left_as_a_comment(db):
    out = server.choose_visual_style(
        VID, "night_signal", "A scam text read message by message.", "motion_graphics", idea=IDEA,
        treatments=[_t("motion_graphics", weakest="The phone screen is only a drawn box."),
                    _t("night_signal", weakest="The bank's reply, a custom scene.")])
    assert out.get("error") is None and out["visual_style"] == "night_signal"
    with server._conn() as con:
        comment = con.execute("SELECT author, content FROM comments WHERE video_id = ?", (VID,)).fetchone()
    assert comment["author"] == "agent"
    lines = comment["content"].split("\n")
    assert lines[0] == "Auto picked Night Signal after comparing 2 ways to draw this idea."
    # the idea the script and the scenes are written from
    assert lines[1] == ("The idea. Opening: A phone lights up in a dark bedroom. Middle: Its light climbs the wall with "
                        "every message. Payoff: The whole room is red.")
    # the picked style first, whatever order the agent gave them in
    assert lines[2].startswith("- Night Signal. Opening: A phone lights up") and "a custom scene." in lines[2]
    assert "Cannot draw" not in lines[2]
    assert lines[3].startswith("- Photo Explainer. Opening:")


def test_the_candidates_say_what_each_style_is(db):
    cands = {c["id"]: c for c in server.get_video(VID)["style_routing"]["candidates"]}
    assert (cands["case_file_story"]["kind"], cands["case_file_story"]["scope"]) == ("template", "narrow")
    assert cands["case_file_story"]["custom_scenes"] is True
    assert cands["case_file_story"]["routing"]["requires"]
    assert (cands["motion_graphics"]["kind"], cands["motion_graphics"]["custom_scenes"]) == ("free", False)
    assert cands["cartoon_3d"]["kind"] == "world"
    assert (cands["free_drawing"]["kind"], cands["free_drawing"]["scope"], cands["free_drawing"]["custom_scenes"]) == ("free", "broad", False)


# ── the idea decides the style (TMDEV-267) ───────────────────────────────────

@pytest.mark.parametrize("idea", [None, "a phone", {}, {"opening": "a", "payoff": "b"},
                                  {**IDEA, "middle": "  "}, {**IDEA, "style": "night_signal"}, {**IDEA, "payoff": "x" * 300}])
def test_a_pick_without_the_whole_idea_is_refused_and_changes_nothing(db, idea):
    out = server.choose_visual_style(VID, "night_signal", "r", "", idea=idea, treatments=[_t("night_signal"), _t("free_drawing")])
    assert out["error"].startswith("idea")
    with server._conn() as con:
        assert con.execute("SELECT style_pick FROM videos WHERE id = ?", (VID,)).fetchone()[0] == ""


def test_a_style_that_cannot_draw_the_idea_is_refused_and_free_drawing_is_offered(db):
    loses = _t("night_signal", cannot_draw="the light climbing the whole wall")
    out = server.choose_visual_style(VID, "night_signal", "r", "free_drawing", idea=IDEA, treatments=[loses, _t("free_drawing")])
    assert "Night Signal cannot draw" in out["error"] and "climbing the whole wall" in out["error"] and "'free_drawing'" in out["error"]
    # it may still be the runner-up: a person can prefer the look
    out = server.choose_visual_style(VID, "free_drawing", "The light fills the frame.", "night_signal", idea=IDEA,
                                     treatments=[loses, _t("free_drawing")])
    assert out["visual_style"] == "auto" and out["style_pick"] == "free_drawing"
    assert out["style"]["authoring_skill"] == tvs.FREE_DRAWING_SKILL
    with server._conn() as con:
        comment = con.execute("SELECT content FROM comments WHERE video_id = ?", (VID,)).fetchone()[0]
    assert comment.startswith("Auto picked Free drawing") and "Cannot draw: the light climbing the whole wall" in comment


def test_a_styles_runner_up_draws_the_idea_too():
    """A person switches to it with one click, so it may not be one the agent knows to lose the idea."""
    loses = _t("motion_graphics", cannot_draw="the wall turning red")
    err = tvs.treatment_errors([_t("night_signal"), loses], "night_signal", "motion_graphics", AVAILABLE)
    assert "runner-up Photo Explainer cannot draw" in err and "'free_drawing'" in err
    assert tvs.treatment_errors([_t("night_signal"), loses], "night_signal", "", AVAILABLE) == ""


def test_free_drawing_draws_all_of_the_idea():
    free = _t("free_drawing", cannot_draw="the crowd")
    assert "draws the idea as you wrote it" in tvs.treatment_errors([free, _t("night_signal")], "free_drawing", "", AVAILABLE)


def test_the_candidates_say_how_much_they_hold(db):
    cands = {c["id"]: c for c in server.get_video(VID)["style_routing"]["candidates"]}
    for sid, c in cands.items():
        assert isinstance(c["routing"].get("holds", ""), str), sid
        if c["kind"] == "template":
            assert c["routing"]["holds"], f"{sid}: a template says how much it can put on screen"


HOLDS = {   # the numbers a pack's routing.holds states, and where its validator keeps them
    "bean_explainer": [("bean_explainer", "maxElementsPerShot", "at most {} props")],
    "case_file_story": [("case_file_story", "maxImages", "at most {} in the video"), ("case_file_story", "maxMeters", "2 or {} number meters"),
                        ("case_file_story", "maxBars", "at most {} bars")],
    "editorial_collage": [("editorial_collage", "maxImages", "at most {} pictures")],
    "flat_vector_science": [("flat_vector_science", "maxItems", "at most {} things")],
    "isometric_infographic": [("isometric_infographic", "maxBoards", "1 to {} boards"), ("isometric_infographic", "maxProps", "at most {} props"),
                              ("isometric_infographic", "maxRoutes", "{} routes"), ("isometric_infographic", "maxMovers", "{} moving things"),
                              ("isometric_infographic", "maxPins", "{} pins")],
    "midcentury_howto": [("midcentury_howto", "maxElementsPerShot", "at most {} objects"), ("midcentury_howto", "maxSteps", "2 to {} numbered steps")],
    "night_signal": [("night_signal", "maxItems", "at most {} pictograms")],
    "paper_diorama": [("paper_diorama", "maxItemsPerSet", "at most {} paper props")],
    "puppet_history": [("puppet_history", "maxCast", "{} in the whole video"), ("puppet_history", "maxArrows", "at most {} arrows")],
    "storybook_atlas": [("storybook_atlas", "onStage", "at most {} people"), ("storybook_atlas", "propsOnStage", "{} props")],
    "storybook_reveal": [("storybook_reveal", "maxImages", "at most {} in the video")],
    "under_the_hood": [("under_the_hood", "maxImages", "at most {} in the video"), ("under_the_hood", "maxElementsPerPlate", "at most {} callouts")],
}


@pytest.mark.parametrize("style", sorted(HOLDS))
def test_what_a_style_holds_is_what_its_validator_allows(style):
    """Auto picks by these numbers, so a limit changed in a validator changes the pack's sentence too."""
    import importlib
    said = tvs.pack(style)["routing"]["holds"]
    for module, key, phrase in HOLDS[style]:
        assert phrase.format(importlib.import_module(module).LIMITS[key]) in said, (key, said)
