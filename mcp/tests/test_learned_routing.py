"""Learned routing through the MCP surface (TMDEV-217): get_video's
formula_routing.learned and each candidate's learned points, and the record
choose_script_formula stores for the dashboard.

The rule itself is tested in tubematic_core/tests/test_watch_evidence.py. Here:
the points reach the router only where the setting and publishing are both on
and the domain has evidence; the record is computed by the server, never taken
from the agent; every fourth pick in a domain is a trial pick; a return to the
topic clears the record with the pick.

Run from repo root: pytest mcp/tests/
"""
import json
from datetime import datetime, timedelta, timezone

import pytest

import server
from tubematic_core import formulas as tf
from tubematic_core import watch

REASON = "A request moves through fixed stages, each handing on to the next."
# Every pick in these tests is in one domain, so a formula repeats.
REPEAT = "No other formula fits this topic."
GOOD, POOR, OTHER = "follow-the-flow", "paradox-mechanism-reframe", "scene-story"
OLD = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
MIN = watch.WATCH_MIN_GROUP


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _setting(key, value):
    with server._conn() as con:
        con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DB_FILE", tmp_path / "test.db")
    monkeypatch.setattr(server, "JOBS_DIR", tmp_path / "jobs")
    server._init_db()
    with server._conn() as con:
        for pid in ("dom", "empty"):
            con.execute("INSERT INTO projects (id, name, created_at) VALUES (?, ?, ?)",
                        (pid, pid, _now()))
    _setting("publishing_enabled", "true")
    return tmp_path / "test.db"


def _published(formula, share, count, hook="paradox", project="dom"):
    """`count` published videos in `project`, each with one month-old snapshot."""
    with server._conn() as con:
        start = con.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
        for i in range(start, start + count):
            vid = f"pub{i}"
            con.execute(
                "INSERT INTO videos (id, project_id, topic, status, formula_id, hook_type, "
                "duration_secs, created_at, updated_at) VALUES (?, ?, 't', 'PUBLISHED', ?, ?, 60, "
                "?, ?)", (vid, project, formula, hook, OLD, OLD))
            con.execute(
                "INSERT INTO video_publications (id, video_id, platform, social_account_id, "
                "status, published_at, created_at, updated_at) VALUES (?, ?, 'youtube', 'yt1', "
                "'PUBLISHED', ?, ?, ?)", (f"p{vid}", vid, OLD, OLD, OLD))
            con.execute(
                "INSERT INTO video_metrics (publication_id, fetched_at, raw_json) VALUES (?, ?, ?)",
                (f"p{vid}", OLD, json.dumps({"views": 100, "averageViewPercentage": share})))


@pytest.fixture
def evidence(db):
    _published(GOOD, 60, MIN, hook="paradox")
    _published(POOR, 40, MIN, hook="problem")
    return db


def _video(vid="vid_1", status="TOPIC_APPROVED", project="dom", choice=""):
    with server._conn() as con:
        con.execute(
            "INSERT INTO videos (id, project_id, topic, status, visual_style, style_pick, "
            "formula_choice, created_at, updated_at) VALUES (?, ?, 'a topic', ?, 'motion_graphics', "
            "'', ?, ?, ?)", (vid, project, status, choice, _now(), _now()))
    return vid


def _evidence(vid="vid_1"):
    with server._conn() as con:
        return con.execute("SELECT formula_evidence FROM videos WHERE id = ?",
                           (vid,)).fetchone()[0]


def _stamp(vid="vid_1"):
    """The stamp the skill passes: get_video's formula_routing.learned.stamp."""
    return server.get_video(vid)["formula_routing"]["learned"]["stamp"]


def _candidates(routing):
    return {c["id"]: c for c in routing["candidates"]}


# ── what the router reads ────────────────────────────────────────────────────

def test_candidates_carry_the_domains_points_and_the_writer_gets_the_openings(evidence):
    _video()
    routing = server.get_video("vid_1")["formula_routing"]
    learned = routing["learned"]
    assert learned["active"] is True and learned["mode"] == "learned"
    assert learned["measure"] == "watched_pct" and learned["min_group"] == MIN
    assert "formulas" not in learned
    assert [o["type"] for o in learned["openings"]] == ["paradox", "problem"]
    cands = _candidates(routing)
    assert cands[GOOD]["learned"] == {"points": 2, "standing": "better", "videos": MIN}
    assert cands[POOR]["learned"]["points"] == -1
    assert cands[OTHER]["learned"] == {"points": 0, "standing": watch.THIN, "videos": 0}
    assert set(cands) == set(tf.FORMULAS)


@pytest.mark.parametrize("key, value", [("learned_routing", "false"),
                                        ("publishing_enabled", "false")])
def test_learning_off_or_publishing_off_gives_no_points(evidence, key, value):
    _setting(key, value)
    _video()
    routing = server.get_video("vid_1")["formula_routing"]
    assert routing["learned"]["active"] is False
    assert all(c["learned"]["points"] == 0 for c in routing["candidates"])
    out = server.choose_script_formula("vid_1", GOOD, REASON)
    assert out["learned"] == {} and _evidence() == ""


def test_a_domain_with_no_evidence_routes_as_before(evidence):
    _video(project="empty")
    routing = server.get_video("vid_1")["formula_routing"]
    assert routing["learned"]["active"] is False and routing["learned"]["openings"] == []
    assert routing["learned"]["stamp"] == ""
    server.choose_script_formula("vid_1", GOOD, REASON)
    assert _evidence() == ""


def test_the_figures_are_not_read_where_nothing_is_picked_or_written(evidence):
    _video(status="SCRIPT_READY")
    assert server.get_video("vid_1")["formula_routing"]["learned"] == {"active": False}


# ── what the pick records ────────────────────────────────────────────────────

def test_the_pick_records_what_the_figures_said_about_it(evidence):
    _video()
    stamp = _stamp()
    assert stamp.startswith("learned-")
    out = server.choose_script_formula("vid_1", GOOD, REASON, runner_up=OTHER,
                                       learned_stamp=stamp)
    record = json.loads(_evidence())
    assert record == {"formula": GOOD, "mode": "learned", "measure": "watched_pct",
                      "standing": "better", "points": 2, "videos": MIN, "accounts": 1,
                      "min_group": MIN}
    assert out["learned"] == record


def test_a_pick_the_figures_do_not_favour_still_records_them(evidence):
    _video()
    server.choose_script_formula("vid_1", OTHER, REASON, learned_stamp=_stamp())
    assert json.loads(_evidence())["standing"] == watch.THIN


def test_with_a_persons_choice_no_record_is_stored_and_nothing_is_checked(evidence):
    # The script is written in the person's formula whatever the figures say,
    # so nothing leaned on them, the pick must not use up a trial slot, and a
    # stale stamp is no reason to refuse it.
    _video(choice=OTHER)
    out = server.choose_script_formula("vid_1", GOOD, REASON, learned_stamp="learned-stale")
    assert out["formula_pick"] == OTHER and out["learned"] == {}
    assert _evidence() == ""
    _video("vid_2")
    assert server.get_video("vid_2")["formula_routing"]["learned"]["mode"] == "learned"


def test_a_pick_made_without_a_stamp_stores_no_record(evidence):
    # An older skill, or a session that read learning as inactive: it added no
    # points, so the dashboard must not say the pick leaned on figures.
    _video()
    out = server.choose_script_formula("vid_1", GOOD, REASON)
    assert "error" not in out and out["learned"] == {} and _evidence() == ""


def _no_pick():
    with server._conn() as con:
        return con.execute("SELECT formula_pick FROM videos WHERE id = 'vid_1'").fetchone()[0] == ""


def test_a_pick_recorded_in_between_is_refused_and_nothing_is_written(evidence):
    # A session reads several videos first, then picks: by the time it picks
    # the last one, the earlier picks have moved the trial count.
    for n in range(3):
        _video(f"v{n}")
    _video()
    seen = _stamp()
    for n in range(3):
        assert "error" not in server.choose_script_formula(
            f"v{n}", OTHER, REASON, repeat_reason=REPEAT, learned_stamp=_stamp(f"v{n}"))
    out = server.choose_script_formula("vid_1", GOOD, REASON, learned_stamp=seen)
    assert "watch figures changed" in out["error"] and "explore-" in out["error"]
    assert _evidence() == "" and _no_pick()


def test_new_figures_since_the_read_are_refused(evidence):
    # Same mode, other points: the record would describe figures the agent
    # did not score with.
    _video()
    seen = _stamp()
    _published(OTHER, 70, MIN)
    out = server.choose_script_formula("vid_1", GOOD, REASON, learned_stamp=seen)
    assert "watch figures changed" in out["error"] and _no_pick()


def test_a_stamp_with_learning_now_off_is_refused(evidence):
    _video()
    seen = _stamp()
    _setting("learned_routing", "false")
    out = server.choose_script_formula("vid_1", GOOD, REASON, learned_stamp=seen)
    assert "watch figures changed" in out["error"] and _no_pick()


def test_every_fourth_pick_in_the_domain_is_a_trial_pick(evidence):
    modes = []
    for n in range(5):
        vid = _video(f"v{n}")
        learned = server.get_video(vid)["formula_routing"]["learned"]
        modes.append(learned["mode"])
        out = server.choose_script_formula(vid, OTHER, REASON, repeat_reason=REPEAT,
                                           learned_stamp=learned["stamp"])
        assert "error" not in out
        assert json.loads(_evidence(vid))["mode"] == modes[-1]
    assert modes == ["learned", "learned", "learned", "explore", "learned"]


def test_a_trial_pick_gives_the_points_to_thin_formulas_and_sets_openings_aside(evidence):
    for n in range(3):
        vid = _video(f"v{n}")
        assert "error" not in server.choose_script_formula(vid, OTHER, REASON,
                                                           repeat_reason=REPEAT,
                                                           learned_stamp=_stamp(vid))
    _video()
    routing = server.get_video("vid_1")["formula_routing"]
    cands = _candidates(routing)
    assert cands[GOOD]["learned"]["points"] == 0
    assert cands[OTHER]["learned"]["points"] == 2
    assert routing["learned"]["openings"] == []


def test_a_return_to_the_topic_clears_the_record_with_the_pick(evidence):
    _video()
    server.choose_script_formula("vid_1", GOOD, REASON, learned_stamp=_stamp())
    assert _evidence() != ""
    with server._conn() as con:
        con.execute("UPDATE videos SET status = 'SCRIPT_READY' WHERE id = 'vid_1'")
    out = server.set_video_status("vid_1", "TOPIC_PROPOSED")
    assert "error" not in out
    assert _evidence() == ""


def test_a_trial_picks_openings_stay_aside_after_later_picks_move_the_count(evidence):
    for n in range(3):
        vid = _video(f"v{n}")
        server.choose_script_formula(vid, OTHER, REASON, repeat_reason=REPEAT,
                                     learned_stamp=_stamp(vid))
    _video()
    assert server.choose_script_formula("vid_1", OTHER, REASON, repeat_reason=REPEAT,
                                        learned_stamp=_stamp())["learned"]["mode"] == "explore"
    vid = _video("v_after")
    server.choose_script_formula(vid, GOOD, REASON, learned_stamp=_stamp(vid))
    # The script of the trial pick is still to be written: no openings.
    assert server.get_video("vid_1")["formula_routing"]["learned"]["openings"] == []


def test_a_pick_with_no_record_keeps_its_openings_at_a_trial_position(evidence):
    # A person's choice never stores a record, so it was never a trial pick,
    # whatever position the domain's count is at when its script is written.
    for n in range(3):
        vid = _video(f"v{n}")
        server.choose_script_formula(vid, OTHER, REASON, repeat_reason=REPEAT,
                                     learned_stamp=_stamp(vid))
    _video(choice=GOOD)
    server.choose_script_formula("vid_1", GOOD, REASON, learned_stamp=_stamp())
    assert _evidence() == ""
    learned = server.get_video("vid_1")["formula_routing"]["learned"]
    assert learned["mode"] == "explore" and learned["openings"]


# ── what the figures can decide ──────────────────────────────────────────────
# The server never picks: the agent applies the routing skill's Steps 3b, 4.1
# and 5 to its own fit scores and the server's points. `_skill_decides` is that
# rule as the skill writes it (pinned below), so these tests run the real server
# end to end with the agent's scoring given: points from get_video, the
# decision, the pick and its record through choose_script_formula. Of Step 5's
# rules only the first (the figures) and the last (list order) are mechanical;
# the ones between need the agent's judgement and are left out here.

SKILL = (__import__("pathlib").Path(__file__).resolve().parents[2]
         / "agent_files/skills/tubematic-formula-routing/SKILL.md")
CLEAR_FIT = 3  # the skill's clear fit: 3 or more fit points
RANK = {"better": 2, "even": 1, "mixed": 1, watch.THIN: 1, "worse": 0}


def _skill_decides(fit, learned, order, mode="learned"):
    """Step 3b: learned points go to clear fits only. Step 4.1: the most points
    wins; two within 1 point go to Step 5, whose first rule in learned mode is
    the standing, then (here) list order."""
    total = {f: s + (learned[f]["points"] if s >= CLEAR_FIT else 0)
             for f, s in fit.items() if s >= CLEAR_FIT}
    best = max(total.values())
    tied = [f for f in order if f in total and best - total[f] <= 1]
    if mode == "learned":
        top = max(RANK[learned[f]["standing"] or watch.THIN] for f in tied)
        tied = [f for f in tied if RANK[learned[f]["standing"] or watch.THIN] == top]
    return tied[0]


def _learned(vid="vid_1"):
    return {f: c["learned"] for f, c in _candidates(server.get_video(vid)["formula_routing"]).items()}


def test_the_rule_in_these_tests_is_the_one_the_skill_states():
    text = SKILL.read_text()
    assert "**only to the clear fits**" in text
    assert ("Take the clear fit with the most points, counting Step 3b. When two are within "
            "1 point, break the tie (Step 5).") in text
    step5 = text.split("## Step 5")[1].split("## Step 6")[0]
    assert step5.index("1. **The figures.**") < step5.index("2. **The opening.**")
    assert ("`better`, then `even`, `mixed` and `thin` alike, then `worse`") in step5
    assert "Skip it in `\"explore\"` mode" in step5
    assert "6. **Order.** The earlier candidate in the list." in step5


def test_the_figures_flip_a_close_call_and_the_record_says_so(evidence):
    # The figures' worse formula leads on fit by 3 and comes first in the list:
    # without the figures it wins, with them the better one is picked.
    fit = {POOR: 7, GOOD: 4}
    order = [POOR, GOOD]
    _video()
    learned = _learned()
    assert (learned[GOOD]["points"], learned[POOR]["points"]) == (2, -1)
    off = {f: {"points": 0, "standing": ""} for f in learned}
    assert _skill_decides(fit, off, order, mode="") == POOR
    pick = _skill_decides(fit, learned, order)
    assert pick == GOOD
    out = server.choose_script_formula("vid_1", pick, REASON, runner_up=POOR,
                                       learned_stamp=_stamp())
    assert out["formula_pick"] == GOOD
    record = json.loads(_evidence())
    assert (record["mode"], record["standing"], record["points"]) == ("learned", "better", 2)


@pytest.mark.parametrize("gap, flips", [(0, True), (2, True), (4, True), (5, False), (8, False)])
def test_the_figures_decide_up_to_a_fit_gap_of_four(evidence, gap, flips):
    # better +2 against worse -1 is the widest swing, 3. A gap of 4 ends 1 point
    # apart, a tie the standing breaks; from 5 the better fit keeps the pick.
    _video()
    fit = {POOR: 4 + gap, GOOD: 4}
    assert (_skill_decides(fit, _learned(), [POOR, GOOD]) == GOOD) is flips


def test_on_a_trial_pick_the_standing_breaks_no_tie(evidence):
    for n in range(3):
        vid = _video(f"v{n}")
        server.choose_script_formula(vid, OTHER, REASON, repeat_reason=REPEAT,
                                     learned_stamp=_stamp(vid))
    _video()
    learned = _learned()
    assert server.get_video("vid_1")["formula_routing"]["learned"]["mode"] == "explore"
    assert learned[GOOD]["points"] == 0
    assert _skill_decides({POOR: 6, GOOD: 6}, learned, [POOR, GOOD], mode="explore") == POOR
