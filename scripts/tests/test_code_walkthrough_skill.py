"""The Code Walkthrough skill (TMDEV-262). The operator hands a video to it by
the name its style pack gives (get_video's style.authoring_skill), so the name,
the pack, the operator's routing and uninstall must agree, and the skill must
be loadable by an unattended run. Its limits must be the ones the validators
enforce, and its worked example must pass them: a skill that teaches a refused
value teaches the agent to be refused. It must also keep the style's promises:
code on screen from frame 0, no pictures, a payoff that ends on the output.
"""
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / "agent_files" / "skills" / "tubematic-code-walkthrough"
sys.path.insert(0, str(REPO))
sys.path.append(str(REPO / "mcp"))  # last, so it never shadows a scripts module

from tubematic_core import visual_styles as tvs  # noqa: E402
import code_scenes as cs  # noqa: E402
import code_walkthrough as cw  # noqa: E402


def _text() -> str:
    return " ".join((SKILL / "SKILL.md").read_text().split())


def _contract() -> str:
    return " ".join((SKILL / "reference" / "contract.md").read_text().split())


def test_frontmatter_names_the_skill_and_is_not_explicit_only():
    fm = re.match(r"^---\n(.*?)\n---\n", (SKILL / "SKILL.md").read_text(), re.S).group(1)
    assert re.search(r"^name: tubematic-code-walkthrough$", fm, re.M)
    assert "disable-model-invocation" not in fm
    assert "opencode/autoinvoke" not in fm


def test_the_pack_names_this_skill_and_the_operator_and_uninstall_know_it():
    assert tvs.pack("code_walkthrough")["authoring_skill"] == "tubematic-code-walkthrough"
    operator = (REPO / "agent_files" / "skills" / "tubematic-operator" / "SKILL.md").read_text()
    assert "style.authoring_skill" in operator and "tubematic-code-walkthrough" in operator
    assert '"tubematic-code-walkthrough"' in (REPO / "uninstall.py").read_text()
    assert "`tubematic-code-walkthrough/`" in (REPO / "agent_files" / "skills" / "README.md").read_text()


def test_the_skill_states_the_validators_limits():
    text = _text()
    lim, w = cs.LIMITS, cw.WALKTHROUGH
    for phrase in (f"1 to {w['maxCards']} cards", f"at least {w['minCardFrames']} frames",
                   f"more than {w['maxStillSeconds']} seconds", f"within {cs.WORD_SNAP_FRAMES} frames of a word's start",
                   f"at most {lim['maxLines']} lines of code and {lim['maxCols']} characters per line",
                   f"at least {lim['minStepGap']} frames between steps",
                   f"at least {lim['endHold']} frames before the card ends",
                   f"at most {cw.RUN_CAP} runs", "no `reveal`"):
        assert phrase in text, phrase


def test_the_contract_lists_exactly_the_validators_languages_and_limits():
    row = next(line for line in (SKILL / "reference" / "contract.md").read_text().splitlines()
               if line.startswith("| `lang` |"))
    assert re.findall(r"`([a-z]+)`", row)[1:] == list(cs.LANGS)
    contract = _contract()
    lim, w = cs.LIMITS, cw.WALKTHROUGH
    for phrase in (f"1 to {w['maxCards']} cards", f"at least {w['minCardFrames']} frames",
                   f"more than {w['maxStillSeconds']} seconds", f"at most {lim['errorChars']} characters",
                   f"up to {lim['outputLines']} lines of at most {lim['outputChars']} characters"):
        assert phrase in contract, phrase


def test_the_worked_example_passes_the_validator_and_is_the_documented_one():
    cfg = json.loads((SKILL / "reference" / "example-config.json").read_text())
    tl = json.loads((SKILL / "reference" / "example-timeline.json").read_text())
    starts = [w["startFrame"] for w in tl["words"]]
    assert cfg["totalFrames"] == tl["totalFrames"]
    assert cw.check(cfg, tl["fps"], starts, [w["word"] for w in tl["words"]]) == []
    assert cw.check_scene_use("code_walkthrough", cfg["scenes"]) == ""
    cards = cfg["scenes"][0]["props"]["codeWalkthrough"]["cards"]
    assert cards[0]["start"] == 0 and cards[0]["steps"][0].get("reveal") is None
    last = cards[-1]["steps"][-1]
    assert last.get("focus") and last["output"]["lines"]
    assert cw.first_frame_problem(cfg["scenes"][0]["props"]["codeWalkthrough"]) is None


def test_the_skill_teaches_the_tools_and_no_paid_pictures():
    text = _text()
    for tool in ("get_video", "get_timeline", "write_scene_config", "validate_job", "submit_render",
                 "preview_frames"):
        assert tool in text
    assert "You never call `generate_image` or `generate_character`" in text
    assert "write no closing card" in text


def test_the_skill_says_the_style_hosts_format_packs_and_not_code_scenes():
    text = _text()
    assert "hosts Format Packs inserts only" in text and "does not host Code Scenes inserts" in text
    assert tvs.hosted_insert_styles("code_walkthrough") == ("format_packs",)
