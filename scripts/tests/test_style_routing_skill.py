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
    for field in ("best_for", "avoid_for", "cannot_show", "holds", "signals", "moods", "images", "available",
                  "unavailable_reason", "style_routing.candidates", "style_routing.decided",
                  "style_routing.domain"):
        assert field in text, field
    candidate = tvs.routing_candidates(True, "working", False)[0]
    assert set(candidate["routing"]) >= {"best_for", "avoid_for", "cannot_show", "signals", "moods", "images"}


def test_the_fallback_it_names_is_the_real_one():
    assert f"`{tvs.FREE}`" in _text()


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
    step6 = text.split("## Step 6")[1].split("## Step 7")[0]
    assert step6.index("yields_ties") < step6.index("Scope")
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
    step3 = _text().split("## Step 3")[1].split("## Step 4")[0]
    for ground in ("`available` is `false`", "`cannot_show`", "`routing.requires`", "domain's description rules it out"):
        assert ground in step3, ground
    assert "An `avoid_for` entry does not remove a candidate" in step3


def test_the_idea_is_written_before_any_style_is_looked_at():
    """A style picked first made the idea shrink to fit it (TMDEV-267): the pictures come first."""
    text = _text()
    step2 = text.split("## Step 2")[1].split("## Step 3")[0]
    assert "Before you look at any candidate" in step2 and "Name no style" in step2
    for line in ("**Opening:**", "**Middle:**", "**Payoff:**"):
        assert line in step2, line
    assert text.index("## Step 2: Write the idea") < text.index("## Step 3: Remove") < text.index("## Step 5: Can it draw the idea?")


def test_a_style_is_picked_only_when_it_draws_the_idea():
    step5 = _text().split("## Step 5")[1].split("## Step 6")[0]
    for line in ("**Opening:**", "**Payoff:**", "**Cannot draw:**", "**Weakest beat:**", "`holds`"):
        assert line in step5, line
    assert "**Every style loses something:** pick `free_drawing`" in step5 and "never rewrite the idea to fit one" in step5
    assert "Cost, the number of images, the order of the list and how new a style is never count" in step5
    assert "Never pick for variety" in step5
    text = _text()
    assert "points" not in text and "clear fit" not in text     # nothing is scored


def test_the_free_drawing_skill_is_short_and_keeps_every_check():
    """Free drawing works from one page: the long scene guide is what it replaces."""
    skill = (REPO / "agent_files" / "skills" / tvs.FREE_DRAWING_SKILL / "SKILL.md").read_text()
    assert len(skill.split()) < 1200
    for needed in ("useCurrentFrame()", "validate_job", "preview_frames", "judge_frames", "Never draw the narration yourself",
                   "Auto picked", "## Revising"):
        assert needed in skill, needed
    assert f'"{tvs.FREE_DRAWING_SKILL}"' in (REPO / "uninstall.py").read_text()
    assert f"`{tvs.FREE_DRAWING_SKILL}/`" in (REPO / "agent_files" / "skills" / "README.md").read_text()
    operator = (REPO / "agent_files" / "skills" / "tubematic-operator" / "SKILL.md").read_text()
    row = next(line for line in operator.splitlines() if line.startswith("| `VOICE_READY` | **Invoke"))
    assert f"**{tvs.FREE_DRAWING_SKILL}**" in row


def test_no_tie_is_broken_by_cost_or_by_list_order():
    step6 = _text().split("## Step 6")[1].split("## Step 7")[0]
    assert "Cost" not in step6 and "Order" not in step6
    assert "`narrow` beats `medium` beats `broad`" in step6


def test_the_skill_hands_its_sketches_to_the_tool():
    text = _text()
    assert 'treatments=[{"style": <id>, "opening": "...", "payoff": "...", "cannot_draw": "...", "weakest": "..."}, ...]' in text
    assert 'idea={"opening": "...", "middle": "...", "payoff": "..."}' in text
    assert "two to four entries" in text
    assert (tvs.TREATMENTS_MIN, tvs.TREATMENTS_MAX) == (2, 4)
