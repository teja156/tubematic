"""Every video is looked at before it is queued (TMDEV-241).

preview_frames draws chosen frames of the composed scene, and submit_render
refuses a video whose current scene-config nobody looked at. The refusal is
the backstop; the skills are what make the agent look on purpose, at the right
frames, and fix what it sees. A style whose skill never mentions the step
sends its agent into a refusal it has not been told about, so every style that
a person or Auto can pick must carry it, and a style added later cannot ship
without it.
"""
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKILLS = REPO / "agent_files" / "skills"
sys.path.insert(0, str(REPO))

from tubematic_core import visual_styles as tvs  # noqa: E402

# The 3D worlds (Cartoon 3D, Low-Poly Skit) draw their world from source and have their own look, cartoon_still,
# which their beat gate requires.
OWN_LOOK = set(tvs.WORLD_STYLES)
# Insert styles are scenes inside another style's video and are looked at in that style's step.


def _skill(name: str) -> str:
    return (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")


def _authoring_skills() -> dict[str, str]:
    out = {}
    for sid, pack in tvs.PACKS.items():
        if sid in OWN_LOOK:
            continue
        if pack["role"] == "main":
            out[sid] = pack["authoring_skill"]
    return out


def test_every_main_style_names_the_look_step():
    skills = _authoring_skills()
    assert skills, "no style found"
    for sid, name in skills.items():
        body = _skill(name)
        assert "`preview_frames" in body, f"{name} ({sid}) never tells the agent to look with preview_frames"
        assert "preview_not_taken" in body, f"{name} ({sid}) does not name the refusal an unlooked video meets"
        assert "Look before you submit" in body, f"{name} ({sid}) has no 'Look before you submit' step"


def test_the_look_comes_before_submit_render_in_each_skills_closing_steps():
    look_re = re.compile(r"^(\d+)\. \*\*Look before you submit", re.M)
    submit_re = re.compile(r"^(\d+)\. `submit_render\(video_id\)`", re.M)
    for sid, name in _authoring_skills().items():
        body = _skill(name)
        look = look_re.search(body)
        assert look, f"{name}: no numbered 'Look before you submit' step"
        submit = submit_re.search(body)
        if submit:      # the shared scene-config skill hands back to the operator instead of submitting
            assert int(look.group(1)) < int(submit.group(1)), f"{name}: the look step must precede its submit_render step"


# ── every video is judged, too (TMDEV-263) ───────────────────────────────────
# The look is the author's own. The frame judges are somebody else, and submit_render refuses a
# video they have not passed, so a skill that never names the step sends its agent into that refusal.

def test_every_main_style_names_the_judge_step_between_the_look_and_the_submit():
    look_re = re.compile(r"^(\d+)\. \*\*Look before you submit", re.M)
    judge_re = re.compile(r"^(\d+)\. \*\*Have it judged", re.M)
    submit_re = re.compile(r"^(\d+)\. `submit_render\(video_id\)`", re.M)
    for sid, name in {**_authoring_skills(), "external": "tubematic-external-style"}.items():
        body = _skill(name)
        assert "`judge_frames" in body, f"{name} ({sid}) never tells the agent to have the video judged"
        assert "judge_not_passed" in body, f"{name} ({sid}) does not name the refusal an unjudged video meets"
        submit = submit_re.search(body)
        if not submit:      # the shared scene-config skill hands back to the operator, which runs the step
            continue
        judge = judge_re.search(body)
        assert judge, f"{name}: no numbered 'Have it judged' step"
        assert int(look_re.search(body).group(1)) < int(judge.group(1)) < int(submit.group(1)), name
        assert "fresh subagent" in body and "never answer the prompt" in body, name


def test_the_operator_has_every_video_judged_and_judged_again_after_a_revision():
    text = _skill("tubematic-operator")
    assert "preview_frames, judge_frames, submit_render" in text      # the state table row
    assert "**have it judged**" in text                               # the VOICE_READY row
    assert "judged again with `judge_frames`" in text                 # the render revision row
    assert text.count("`preview_frames`, `judge_frames`, `submit_render`") >= 2   # the voice revisions


def test_the_3d_worlds_keep_their_beat_gate_as_their_judge():
    for sid in tvs.WORLD_STYLES:
        body = _skill(tvs.PACKS[sid]["authoring_skill"])
        assert "cartoon_beat_gate" in body and "judge_frames" not in body, sid


# ── a template style's skill says how to reach for a custom scene ─────────────

def test_every_style_that_takes_custom_scenes_sends_its_agent_to_the_inserts_skill_for_one():
    for sid, pack in tvs.MAIN_PACKS.items():
        if "custom_scene" not in pack:
            continue
        body = _skill(pack["authoring_skill"])
        assert "**A custom scene.**" in body and "*A custom scene*" in body, sid
        assert "style.custom_scene" in body, sid
    inserts = _skill("tubematic-inserts")
    assert "## A custom scene" in inserts
    for must in ('"style": "custom"', "style.custom_scene.background", "style.custom_scene.font", "at most two"):
        assert must in inserts, must


def test_the_3d_worlds_keep_their_own_look():
    for sid in tvs.WORLD_STYLES:
        body = _skill(tvs.PACKS[sid]["authoring_skill"])
        assert "cartoon_still" in body, sid
        assert "preview_frames" not in body.replace("cartoon_still", ""), sid


def test_the_operator_looks_at_a_new_video_and_again_after_a_revision():
    text = _skill("tubematic-operator")
    assert "preview_frames, judge_frames, submit_render" in text   # the state table row
    assert "look at the video" in text                       # the VOICE_READY row
    assert "look again with `preview_frames`" in text        # the render revision row
    # the voice revisions re-enter the flow through it
    assert text.count("`preview_frames`, `judge_frames`, `submit_render`") >= 2


def test_the_scene_config_skill_says_what_a_failed_tool_and_a_rewrite_mean():
    body = _skill("tubematic-scene-config")
    assert "preview_not_taken" in body and "records that it could not draw" in body
