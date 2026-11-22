"""Each style says what it is (TMDEV-263): its kind, its scope, what it
requires, and, for a template style, what a custom scene is drawn with.

"Style" meant three different things with nothing to tell them apart: scenes
written for the video, one built-in scene filled with data, a 3D world. A
person could not tell that Case File Story works for one kind of story only,
and Auto read every style as a category. These fields are what the picker
shows and what Auto's routing reads, so a pack that leaves one out, or states
it wrongly, misleads both.
"""
import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from tubematic_core import visual_styles as tvs  # noqa: E402


def _pack(**over):
    p = json.loads((tvs.PACKS_DIR / "night_signal.json").read_text())
    p.update(over)
    return p


def _check(p):
    return tvs._check_pack(pathlib.Path(f"{p['id']}.json"), p)


def test_every_built_in_main_style_states_its_scope():
    for sid, p in tvs.MAIN_PACKS.items():
        assert p.get("scope") in tvs.SCOPES, f"{sid} has no scope"


def test_kind_is_read_from_how_the_style_is_authored():
    kinds = {sid: tvs.style_kind(p) for sid, p in tvs.MAIN_PACKS.items()}
    assert {s for s, k in kinds.items() if k == "world"} == set(tvs.WORLD_STYLES)
    assert {s for s, k in kinds.items() if k == "free"} == {"motion_graphics", "stick", "illustrated"}
    assert kinds["case_file_story"] == kinds["bean_explainer"] == "template"
    assert tvs.style_kind(None) == "free" and tvs.style_scope(None) == "broad"


def test_a_style_held_to_one_format_by_its_validator_is_narrow_and_says_what_it_requires():
    """Case File Story's validator refuses a video that does not end on a choice, and Mid-century
    How-To one without 2 to 6 steps: Auto must be able to rule them out on that."""
    for sid in ("case_file_story", "midcentury_howto", "storybook_reveal", "code_walkthrough"):
        p = tvs.PACKS[sid]
        assert p["scope"] == "narrow", sid
        assert p["routing"]["requires"], f"{sid} is narrow but names nothing it requires"
    assert any("choice" in r for r in tvs.PACKS["case_file_story"]["routing"]["requires"])


def test_every_template_style_has_custom_scene_tokens():
    for sid, p in tvs.MAIN_PACKS.items():
        if tvs.style_kind(p) != "template":
            assert "custom_scene" not in p, sid
            continue
        block = p["custom_scene"]
        assert set(block) == set(tvs.CUSTOM_SCENE_KEYS), sid
        assert p["inserts"]["host"], f"{sid}: a custom scene is drawn through the insert layer"


def test_the_picker_rows_carry_the_labels_and_notes():
    rows = {r["id"]: r for r in tvs.public_list(True, "working")}
    cf = rows["case_file_story"]
    assert (cf["kind"], cf["kind_label"], cf["scope"], cf["scope_label"]) == ("template", "Template", "narrow", "One format")
    assert cf["kind_note"] and cf["scope_note"] == "Works only for topics that fit its format."
    assert rows["auto"]["kind"] is None and rows["auto"]["scope"] is None
    # an insert style is never a video's style, so it has neither
    assert rows["code_scenes"]["kind"] is None and "kind_label" not in rows["code_scenes"]


@pytest.mark.parametrize("over, fragment", [
    ({"scope": "tiny"}, "scope, when present"),
    ({"custom_scene": {"background": "#111316"}}, "exactly the keys"),
    ({"custom_scene": {"background": "black", "ink": "#FFFFFF", "accents": ["#D0303A"], "font": "X", "look": "y"}},
     "#RRGGBB"),
    ({"custom_scene": {"background": "#111316", "ink": "#FFFFFF", "accents": [], "font": "X", "look": "y"}},
     "one to five"),
    ({"custom_scene": {"background": "#111316", "ink": "#FFFFFF", "accents": ["#D0303A"], "font": "", "look": "y"}},
     "non-empty strings"),
])
def test_a_bad_scope_or_custom_scene_block_is_refused(over, fragment):
    with pytest.raises(tvs.PackError, match=fragment):
        _check(_pack(**over))


def test_custom_scenes_are_for_template_styles_that_host_inserts():
    block = tvs.PACKS["night_signal"]["custom_scene"]
    no_host = _pack(inserts={"host": False}, custom_scene=block)
    no_host["messages"] = dict(no_host.get("messages", {}), inserts="none here")
    with pytest.raises(tvs.PackError, match="hosts inserts"):
        _check(no_host)
    with pytest.raises(tvs.PackError, match="template style"):
        _check(_pack(authoring_skill=tvs.FREE_SKILL, custom_scene=block))


def test_requires_must_be_a_list_of_sentences():
    p = _pack()
    p["routing"] = dict(p["routing"], requires="ends on a choice")
    with pytest.raises(tvs.PackError, match="routing.requires"):
        _check(p)


def test_a_pack_written_before_these_keys_still_loads():
    p = _pack()
    for key in ("scope", "custom_scene"):
        p.pop(key, None)
    assert tvs.style_scope(_check(p)) == tvs.DEFAULT_SCOPE


def test_no_main_style_says_which_other_style_a_topic_should_go_to():
    """Each avoid_for line used to end "(X fits it)". Auto read that as a verdict and sent the topic to
    X, most often one of the plain general styles, without comparing the two videos. A style states
    where it is weak; which style is stronger there is decided by the comparison."""
    labels = [p["label"] for p in tvs.PACKS.values()] + [tvs.SCENES_LABEL.lower(), "Motion Graphics"]
    for sid, routing in [(s, p["routing"]) for s, p in tvs.MAIN_PACKS.items()] + [(tvs.SCENES, tvs.SCENES_ROUTING)]:
        for line in routing["avoid_for"]:
            assert "fits it" not in line and "fits them" not in line, (sid, line)
            for label in labels:
                assert label not in line, (sid, line)
