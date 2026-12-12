"""Auto's style routing (TMDEV-203): the candidate list and the topic set.

Routing itself is the agent's judgement, made by the tubematic-style-routing
skill from data, so no test here can run it; scripts/eval_style_routing.py
does, by hand. What CI can hold is everything around that judgement:

- the candidate list is read from the packs (a new pack is a candidate with no
  edit anywhere) and its gates match the ones that refuse a choice;
- the fixed topic set names only real outcomes, and every pack is the expected
  answer for enough topics that the eval measures it. A new pack fails here
  until its ticket adds its topics, which is what keeps the set growing with
  the packs instead of going stale.
"""
import json
import pathlib
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from tubematic_core import visual_styles as tvs  # noqa: E402

CASES_PATH = pathlib.Path(__file__).resolve().parent / "fixtures" / "style_routing_cases.json"
CASES = json.loads(CASES_PATH.read_text())["cases"]
MIN_CASES_PER_OUTCOME = 3


def _by_id(**kw):
    return {c["id"]: c for c in tvs.routing_candidates(**kw)}


# ── the candidate list ───────────────────────────────────────────────────────

def test_every_main_pack_and_mixed_scenes_is_a_candidate_in_pack_order():
    ids = [c["id"] for c in tvs.routing_candidates(True, "working", False)]
    assert ids == list(tvs.MAIN_PACKS) + [tvs.SCENES]
    assert tvs.ROUTE_CHOICES == tuple(ids)


def test_an_insert_style_is_never_a_candidate_for_the_main_style():
    ids = {c["id"] for c in tvs.routing_candidates(True, "working", False)}
    assert tvs.INSERT_STYLES and not ids & set(tvs.INSERT_STYLES)


def test_every_insert_pack_is_an_insert_candidate_in_pack_order():
    rows = tvs.insert_candidates(True, "working")
    assert [r["id"] for r in rows] == list(tvs.INSERT_PACKS)
    for r in rows:
        for key in ("best_for", "avoid_for", "signals", "moods"):
            assert key in r["routing"], (r["id"], key)
        assert r["max_seconds"] == tvs.PACKS[r["id"]]["insert"]["max_seconds"]
        assert r["authoring_skill"] and r["available"]


def test_a_main_style_only_gets_the_insert_candidates_it_hosts():
    rows = tvs.insert_candidates(True, "working", "code_walkthrough")
    assert [r["id"] for r in rows] == ["format_packs"]
    assert "code_scenes" not in [r["id"] for r in tvs.insert_candidates(True, "working", "code_walkthrough")]
    assert [r["id"] for r in tvs.insert_candidates(True, "working", "bean_explainer")] == list(tvs.INSERT_PACKS)


def test_a_main_style_that_hosts_no_inserts_gets_no_insert_candidates():
    """get_video would otherwise offer inserts that choose_inserts refuses."""
    host_false = [sid for sid, p in tvs.MAIN_PACKS.items() if not p["inserts"]["host"]]
    assert host_false
    for sid in host_false:
        assert tvs.hosted_insert_styles(sid) == ()
        assert tvs.insert_candidates(True, "working", sid) == []


def test_a_new_pack_becomes_a_candidate_with_no_other_edit(monkeypatch):
    extra = json.loads((tvs.PACKS_DIR / "motion_graphics.json").read_text())
    extra.update(id="zz_new", label="New Style", order=999)
    monkeypatch.setitem(tvs.MAIN_PACKS, "zz_new", tvs._check_pack(pathlib.Path("zz_new.json"), extra))
    ids = [c["id"] for c in tvs.routing_candidates(True, "working", False)]
    assert ids[-2:] == ["zz_new", tvs.SCENES]


def test_each_candidate_carries_its_routing_block_and_cost():
    for c in tvs.routing_candidates(True, "working", False):
        for key in ("best_for", "avoid_for", "cannot_show", "signals", "moods", "images"):
            assert key in c["routing"], (c["id"], key)
        assert isinstance(c["routing"]["cannot_show"], str) and c["routing"]["cannot_show"].strip(), c["id"]
        assert c["images"] == c["routing"]["images"]
        assert c["authoring_skill"]
    assert _by_id(openai_key_set=True, gpu_status="working", has_mascot=False)["bean_explainer"]["images"] == 0


@pytest.mark.parametrize("key, gpu, mascot, unavailable", [
    (True, "working", False, {}),
    (False, "working", False, {"illustrated": "needs an OpenAI key", "under_the_hood": "needs an OpenAI key",
                                "case_file_story": "needs an OpenAI key",
                                "archive_engraving": "needs an OpenAI key",
                                "editorial_collage": "needs an OpenAI key",
                                "storybook_reveal": "needs an OpenAI key"}),
    (True, "unknown", False, {"cartoon_3d": "GPU not tested yet"}),
    (True, "not_usable", False, {"cartoon_3d": "needs a working GPU"}),
    (True, "working", True, {"cartoon_3d": tvs.MASCOT_EXCLUDES_3D, "under_the_hood": tvs.MASCOT_EXCLUDED,
                             "case_file_story": tvs.MASCOT_EXCLUDED, "paper_diorama": tvs.MASCOT_EXCLUDED,
                             "archive_engraving": tvs.MASCOT_EXCLUDED,
                             "editorial_collage": tvs.MASCOT_EXCLUDED,
                             "storybook_reveal": tvs.MASCOT_EXCLUDED, "midcentury_howto": tvs.MASCOT_EXCLUDED,
                             "comic_panels": tvs.MASCOT_EXCLUDED, "process_cast": tvs.MASCOT_EXCLUDED,
                             "puppet_history": tvs.MASCOT_EXCLUDED, "night_signal": tvs.MASCOT_EXCLUDED, "low_poly_skit": tvs.MASCOT_EXCLUDES_3D,
                             "flat_vector_science": tvs.MASCOT_EXCLUDED, "isometric_infographic": tvs.MASCOT_EXCLUDED,
                             "code_walkthrough": tvs.MASCOT_EXCLUDED}),
])
def test_the_gates_match_what_refuses_the_choice(key, gpu, mascot, unavailable):
    rows = _by_id(openai_key_set=key, gpu_status=gpu, has_mascot=mascot)
    got = {sid: r["unavailable_reason"] for sid, r in rows.items() if not r["available"]}
    assert got == unavailable
    assert rows[tvs.SCENES]["available"]  # the fallback is always there


def test_a_candidate_list_never_shares_state_with_the_packs():
    rows = tvs.routing_candidates(True, "working", False)
    rows[0]["routing"]["best_for"].append("mutated")
    rows[-1]["routing"]["signals"].append("mutated")
    again = tvs.routing_candidates(True, "working", False)
    assert "mutated" not in again[0]["routing"]["best_for"]
    assert "mutated" not in tvs.PACKS[again[0]["id"]]["routing"]["best_for"]
    assert "mutated" not in again[-1]["routing"]["signals"]
    assert "mutated" not in tvs.SCENES_ROUTING["signals"]


def test_route_labels():
    assert tvs.route_label(tvs.SCENES) == "Mixed scenes"
    assert tvs.route_label("code_scenes") == "Code Scenes"


def test_scenes_cannot_be_a_pack():
    data = json.loads((tvs.PACKS_DIR / "motion_graphics.json").read_text())
    data["id"] = tvs.SCENES
    with pytest.raises(tvs.PackError, match="mixed scene system"):
        tvs._check_pack(pathlib.Path("scenes.json"), data)


# ── the fixed topic set ──────────────────────────────────────────────────────

def test_every_case_names_only_real_outcomes():
    for case in CASES:
        assert case["title"].strip() and case["brief"].strip()
        assert case["expect"], case["title"]
        for sid in case["expect"] + case["ok"]:
            assert sid in tvs.ROUTE_CHOICES, (case["title"], sid)
        assert not set(case["expect"]) & set(case["ok"]), case["title"]


def test_titles_are_unique():
    titles = [c["title"] for c in CASES]
    assert len(titles) == len(set(titles))


@pytest.mark.parametrize("outcome", tvs.ROUTE_CHOICES)
def test_every_outcome_is_the_expected_answer_for_enough_topics(outcome):
    n = sum(1 for c in CASES if c["expect"][0] == outcome)
    assert n >= MIN_CASES_PER_OUTCOME, (
        f"{outcome!r} is the first expectation of {n} topics in {CASES_PATH.name}; add at least "
        f"{MIN_CASES_PER_OUTCOME} so the routing eval measures it (see "
        "docs/developer/test-suites/style-routing.md)")


# ── the insert step (TMDEV-224) ─────────────────────────────────────────────

def test_every_insert_expectation_names_only_insert_styles():
    for case in CASES:
        expect = case.get("inserts_expect", "any")
        assert expect == "any" or (isinstance(expect, list) and set(expect) <= set(tvs.INSERT_STYLES)), \
            case["title"]
        ok = case.get("inserts_ok", [])
        assert isinstance(ok, list) and set(ok) <= set(tvs.INSERT_STYLES), case["title"]
        if isinstance(expect, list):
            assert not set(expect) & set(ok), case["title"]


def test_no_topic_expects_an_insert_style_as_its_main_style():
    for case in CASES:
        assert not set(case["expect"] + case["ok"]) & set(tvs.INSERT_STYLES), case["title"]


def test_every_insert_style_is_expected_as_an_insert_often_enough():
    counts = {sid: 0 for sid in tvs.INSERT_STYLES}
    for case in CASES:
        for sid in case.get("inserts_expect", []) if isinstance(case.get("inserts_expect"), list) else []:
            counts[sid] += 1
    assert all(n >= MIN_CASES_PER_OUTCOME for n in counts.values()), counts


def test_no_inserts_has_negative_controls():
    """Most videos need no insert: the eval must be able to see an insert step
    that adds one for variety."""
    assert sum(1 for c in CASES if c.get("inserts_expect") == []) >= MIN_CASES_PER_OUTCOME
