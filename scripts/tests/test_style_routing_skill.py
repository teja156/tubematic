"""The style-routing skill (TMDEV-203). Auto picks a video's style with it,
before the script, from the candidates get_video's style_routing lists.

The rule this file exists to keep: the skill reads the styles from data and
names none of them, so a new style pack is pickable the day it ships with no
edit to the skill. A skill that named styles would quietly prefer the ones it
knew about. It must also agree with the tool it calls and with the operator
that hands videos to it.
"""
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / "agent_files" / "skills" / "tubematic-style-routing"
sys.path.insert(0, str(REPO))

from tubematic_core import visual_styles as tvs  # noqa: E402


def _text() -> str:
    return (SKILL / "SKILL.md").read_text()


def test_frontmatter_names_the_skill_and_is_not_explicit_only():
    fm = re.match(r"^---\n(.*?)\n---\n", _text(), re.S).group(1)
    assert re.search(r"^name: tubematic-style-routing$", fm, re.M)
    assert "disable-model-invocation" not in fm
    assert "opencode/autoinvoke" not in fm


def test_the_skill_names_no_style():
    text = _text().lower()
    for sid, pack in tvs.PACKS.items():
        assert not re.search(rf"\b{re.escape(sid)}\b", text), sid
        assert pack["label"].lower() not in text, pack["label"]


def test_the_skill_reads_every_routing_field_the_candidates_carry():
    text = _text()
    for field in ("best_for", "avoid_for", "cannot_show", "signals", "moods", "images", "available",
                  "unavailable_reason", "style_routing.candidates", "style_routing.decided",
                  "style_routing.domain"):
        assert field in text, field
    candidate = tvs.routing_candidates(True, "working", False)[0]
    assert set(candidate["routing"]) >= {"best_for", "avoid_for", "cannot_show", "signals", "moods", "images"}


def test_the_fallback_it_names_is_the_real_one():
    assert f"`{tvs.SCENES}`" in _text()


def test_the_skill_calls_the_tool_with_its_real_arguments_and_limit():
    text = _text()
    assert "choose_visual_style(video_id, style=" in text
    assert "runner_up=" in text
    assert f"at most {tvs.STYLE_REASON_MAX_CHARS} characters" in text


def test_the_operator_runs_it_before_the_script():
    operator = (REPO / "agent_files" / "skills" / "tubematic-operator" / "SKILL.md").read_text()
    row = next(line for line in operator.splitlines() if line.startswith("| `TOPIC_APPROVED` | **First"))
    assert row.index("tubematic-style-routing") < row.index("tubematic-script-writing-skill")
    assert "style_routing.decided" in row


def test_the_script_writer_follows_the_style_guidance():
    writer = (REPO / "agent_files" / "skills" / "tubematic-script-writing-skill" / "SKILL.md").read_text()
    assert "style.script" in writer


def test_the_uninstaller_and_the_readme_know_the_skill():
    assert '"tubematic-style-routing"' in (REPO / "uninstall.py").read_text()
    assert "`tubematic-style-routing/`" in (REPO / "agent_files" / "skills" / "README.md").read_text()


def test_a_style_that_yields_loses_a_tie_first():
    """Photo Explainer loses close calls to the richer styles (TMDEV-225): the
    rule is a pack field, read as the first tie-break, so no style is named."""
    text = _text()
    step5 = text.split("## Step 5")[1].split("## Step 6")[0]
    assert step5.index("yields_ties") < step5.index("Scope")
    assert any(p["routing"].get("yields_ties") for p in tvs.MAIN_PACKS.values())


# ── Auto picks the best video, never the safest category (TMDEV-263) ─────────

def test_the_skill_reads_what_each_style_is():
    text = _text()
    candidate = tvs.routing_candidates(True, "working", False)[0]
    for field in ("kind", "scope", "custom_scenes"):
        assert field in candidate and f"`{field}`" in text, field
    assert "`routing.requires`" in text
    for word in tvs.KINDS + tvs.SCOPES:
        assert f"`{word}`" in text, word


def test_only_what_makes_the_video_impossible_removes_a_candidate():
    """avoid_for used to remove a candidate on one plain match. The rich styles carry five to nine
    such lines and the plain ones one to three, so the plain styles survived far more often."""
    step2 = _text().split("## Step 2")[1].split("## Step 3")[0]
    for ground in ("`available` is `false`", "`cannot_show`", "`routing.requires`", "domain's description rules it out"):
        assert ground in step2, ground
    assert "An `avoid_for` entry does not remove a candidate" in step2


def test_the_pick_is_made_by_comparing_sketches_of_the_video():
    text = _text()
    step4 = text.split("## Step 4")[1].split("## Step 5")[0]
    for line in ("**Opening:**", "**Payoff:**", "**Weakest beat:**"):
        assert line in step4, line
    assert "pick the candidate whose video is the best one" in step4
    assert "Cost, the number of images, the order of the list and how new a style is never count" in step4
    assert "Never pick for variety" in step4
    # nothing is scored, and no threshold sends a topic to the mixed scene system
    assert "points" not in text and "clear fit" not in text


def test_no_tie_is_broken_by_cost_or_by_list_order():
    step5 = _text().split("## Step 5")[1].split("## Step 6")[0]
    assert "Cost" not in step5 and "Order" not in step5
    assert "`narrow` beats `medium` beats `broad`" in step5


def test_the_skill_hands_its_sketches_to_the_tool():
    text = _text()
    assert 'treatments=[{"style": <id>, "opening": "...", "payoff": "...", "weakest": "..."}, ...]' in text
    assert "two to four entries" in text
    assert (tvs.TREATMENTS_MIN, tvs.TREATMENTS_MAX) == (2, 4)
