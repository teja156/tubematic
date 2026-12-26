"""The video-idea and Freestyle skills (TMDEV-270). A Freestyle video has no
style: the agent writes its idea (three pictures) with tubematic-video-idea
before the script, then draws every scene from it with tubematic-freestyle.

The rule this file keeps: neither skill looks at a style, and the skill that
used to pick one (tubematic-style-routing) is retired, named in no skill or
command the product ships. The skills must also agree with the operator that
hands videos to them, with the uninstaller and with the skills README.
"""
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKILLS = REPO / "agent_files" / "skills"
sys.path.insert(0, str(REPO))

from tubematic_core import visual_styles as tvs  # noqa: E402


def _text(name: str) -> str:
    return (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")


def _flat(name: str) -> str:
    return " ".join(_text(name).split())


def _operator_row(start: str) -> str:
    return next(line for line in _text("tubematic-operator").splitlines() if line.startswith(start))



def test_frontmatter_names_the_skills():
    for name in ("tubematic-video-idea", "tubematic-freestyle"):
        fm = re.match(r"^---\n(.*?)\n---\n", _text(name), re.S).group(1)
        assert re.search(rf"^name: {name}$", fm, re.M)
        assert "disable-model-invocation" not in fm
    assert tvs.FREESTYLE_SKILL == "tubematic-freestyle"


def test_the_idea_skill_looks_at_no_style():
    text = _flat("tubematic-video-idea")
    assert "## Look at no style" in _text("tubematic-video-idea")
    assert "Do not read the style list, a style's skill or another video for this step" in text
    # a style id in backticks or a label as the style is titled; "illustrated" is also an ordinary word
    for sid, pack in tvs.PACKS.items():
        assert f"`{sid}`" not in text, sid
        assert pack["label"] not in text, pack["label"]


def test_the_idea_skill_names_the_tool_and_the_flag_that_calls_it():
    text = _flat("tubematic-video-idea")
    assert "record_video_idea(video_id, idea=" in text
    assert "`idea_owed`" in text and "`domain.description`" in text
    for key in tvs.IDEA_KEYS:
        assert f'"{key}"' in text, key
    assert f"at most {tvs.IDEA_LINE_MAX_CHARS} characters" in text
    assert not re.search(r"\b(TMDEV|VQA|EXQA)-\d+", text)


def test_the_operator_runs_angle_idea_inserts_formula_script_in_that_order():
    row = _operator_row("| `TOPIC_APPROVED` | **First")
    order = [row.index(s) for s in ("angle", "tubematic-video-idea", "tubematic-insert-routing",
                                    "tubematic-formula-routing", "tubematic-script-writing-skill")]
    assert order == sorted(order)
    assert "`idea_owed`" in row and "record_video_idea" in row


def test_the_operator_hands_a_voiced_freestyle_video_to_the_freestyle_skill():
    row = _operator_row("| `VOICE_READY` | **Invoke")
    assert "tubematic-freestyle" in row


def test_the_skill_is_deployed_uninstalled_and_listed():
    uninstall = (REPO / "uninstall.py").read_text(encoding="utf-8")
    for name in ("tubematic-video-idea", "tubematic-freestyle"):
        assert f'"{name}"' in uninstall, name
        assert f"`{name}/`" in (SKILLS / "README.md").read_text(encoding="utf-8"), name
        assert (SKILLS / name / "SKILL.md").is_file()


def test_the_style_routing_skill_is_retired_and_no_longer_shipped():
    uninstall = (REPO / "uninstall.py").read_text(encoding="utf-8")
    agent_install = (REPO / "onboard" / "agent_install.py").read_text(encoding="utf-8")
    retired_u = re.search(r"_RETIRED_SKILLS = \[(.*?)\]", uninstall, re.S).group(1)
    retired_o = re.search(r"RETIRED_SKILLS = \((.*?)\)", agent_install, re.S).group(1)
    assert '"tubematic-style-routing"' in retired_u and '"tubematic-style-routing"' in retired_o
    shipped = re.search(r"_TUBEMATIC_SKILLS = \[(.*?)\]", uninstall, re.S).group(1)
    assert "tubematic-style-routing" not in shipped
    assert not (SKILLS / "tubematic-style-routing").exists()
    assert "`tubematic-style-routing/`" not in (SKILLS / "README.md").read_text(encoding="utf-8")


def test_nothing_shipped_names_a_removed_thing():
    removed = ("tubematic-style-routing", "tubematic-free-drawing", "choose_visual_style", "style_routing")
    for path in (REPO / "agent_files").rglob("*"):
        if path.is_file() and path.suffix in (".md", ".txt", ".json", ".toml", ""):
            text = path.read_text(encoding="utf-8", errors="ignore")
            for word in removed:
                assert word not in text, f"{path.relative_to(REPO)} names {word}"


# ── the Freestyle skill ──────────────────────────────────────────────────────

def test_the_freestyle_skill_draws_the_idea_with_no_inserts_and_no_style():
    text = _flat("tubematic-freestyle")
    assert "`get_video`'s `idea` holds the plan" in text and "Draw them" in text
    assert "Look at no visual style for it" in text
    assert "A Freestyle video takes no insert scenes" in text
    assert "this video has no style, so you draw it" in text.lower()
    assert "`get_video(video_id).style.authoring_skill` is `tubematic-freestyle`" in text


def test_the_freestyle_skill_names_the_two_whole_video_checks():
    text = _flat("tubematic-freestyle")
    assert "whether each of the three is on screen" in text           # the idea
    assert "The whole video shows its subject" in text                 # the narration
    assert "match the narration or the idea" in text or "pictures never show what the narration is about" in text
    assert "judge_frames" in text


def test_freestyle_hosts_no_inserts_and_is_the_skill_the_agent_view_names():
    view = tvs.agent_view("freestyle")
    assert view["authoring_skill"] == "tubematic-freestyle" and view["inserts"] == {"host": False}


# Allow 3D (TMDEV-272): a Freestyle video is 2D unless a person turned its switch on.

def test_the_freestyle_skill_reads_the_videos_3d_setting_and_never_sets_it():
    text = _flat("tubematic-freestyle")
    assert "## 3D" in _text("tubematic-freestyle")
    assert "`three_d.allowed`" in text and "`three_d.reason`" in text and "`three_d.drawn`" in text
    assert "You never set it and you never ask for it" in text
    # off means 2D now, never a wait for the GPU
    assert "draw every scene in 2D" in text and "not waiting for a GPU" in text
    # on means a person asked for 3D where it fits: the pictures are sorted into 3D and flat before a scene is written,
    # which is a step of its own and reported at the hand-back. Worded as an option only, it was read and not used.
    assert "a person asked for 3D where it fits this video" in text
    assert "write **3D** or **flat** beside each segment" in text
    assert "name the scenes you drew in 3D" in text
    assert "A video stays all 2D only when none of its pictures is 3D by nature" in text
    assert "3D is never a decoration" in text


def test_the_freestyle_skill_keeps_3d_out_of_the_plain_import_list():
    """The list of what a scene may import is read on its own, so a 3D library named there with no condition
    would be used by a video whose switch is off."""
    text = _text("tubematic-freestyle")
    line = next(l for l in text.splitlines() if l.startswith("- You may import"))
    assert "three" not in line
    assert "only when the video allows 3D" in _flat("tubematic-freestyle")


def test_the_freestyle_skill_gives_3d_no_styles_look():
    text = _flat("tubematic-freestyle")
    assert "There is no kit and no house look" in text
    assert "refused in a Freestyle video whatever `three_d` says" in text
    # it names the two 3D styles only to say they are not this, and sends the agent to neither skill
    assert "tubematic-cartoon3d" not in text and "tubematic-lowpoly-skit" not in text
    assert "cartoon_kit" not in text and "cartoon_still" not in text


def test_the_freestyle_skills_3d_example_follows_the_checks_on_a_freestyle_scene():
    """The example is what an agent copies: it must pass the source checks it will be held to."""
    sys.path.insert(0, str(REPO / "mcp"))
    import scene_source
    example = re.search(r"```tsx\n(.*?)```", _text("tubematic-freestyle"), re.S).group(1)
    assert scene_source.uses_3d(example)
    assert scene_source.errors("Scene", example) == []
    assert scene_source.three_d_errors("Scene", example, "") == []
    assert "useCurrentFrame()" in example and "useFrame" not in example


def test_the_idea_skill_plans_3d_only_when_the_video_allows_it():
    text = _flat("tubematic-video-idea")
    assert "only when `get_video`'s `three_d.allowed` is `true`" in text
    assert "When it is `false`, plan pictures that work flat" in text
    assert "may be planned as seen in space" in text
