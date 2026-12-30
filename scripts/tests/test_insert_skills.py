"""Insert scenes in the skills. A video has one main style and may carry short
insert scenes (Code Scenes, Format Packs) inside segments its script marks.

The skills that make such a video are separate files read at separate steps,
so each must agree with the others and with the server: the operator runs
insert routing between style routing and formula routing, the script writer
keeps the marks within the rules update_video enforces, every main style that
takes inserts sends its author to tubematic-inserts, and the insert styles'
own skills say what an insert leaves out. A skill that misses one of these
teaches the agent a step the server refuses, or skips one it needs.
"""
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKILLS = REPO / "agent_files" / "skills"
sys.path.insert(0, str(REPO))
sys.path.append(str(REPO / "mcp"))  # last, so it never shadows a scripts module

from tubematic_core import inserts as tinserts  # noqa: E402
from tubematic_core import visual_styles as tvs  # noqa: E402


def _skill(name: str) -> str:
    return (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")


def _flat(name: str) -> str:
    return " ".join(_skill(name).split())


def _row(text: str, start: str) -> str:
    return next(line for line in text.splitlines() if line.startswith(start))


# --- the operator -----------------------------------------------------------

def test_the_operator_routes_inserts_between_the_style_and_the_formula():
    row = _row(_skill("tubematic-operator"), "| `TOPIC_APPROVED` | **First")
    order = [row.index(s) for s in ("tubematic-style-routing", "tubematic-insert-routing",
                                    "tubematic-formula-routing", "tubematic-script-writing-skill")]
    assert order == sorted(order)
    assert "`insert_routing.decided` is `false`" in row


def test_the_operator_treats_every_insert_style_as_an_insert_style():
    text = _skill("tubematic-operator")
    row = _row(text, "| `VOICE_READY` | **Invoke")
    assert "tubematic-inserts" in row
    assert "legacy" not in row.lower()
    flat = " ".join(text.split())
    sentence = flat[:flat.index("are **insert styles**")].rsplit(".", 1)[-1]
    for sid in tvs.INSERT_STYLES:
        assert f"`{sid}`" in sentence, sid


# --- the weakest beat --------------------------------------------------------

def test_insert_routing_decides_what_shows_the_weakest_beat():
    """A custom scene was a paragraph an author could pass over, and in a live
    test no agent wrote one unprompted. The routing step that already lists the
    beats now has to name the one the style shows worst and say what covers it,
    and the script guidance and the placing skill both point back at that."""
    text = _flat("tubematic-insert-routing")
    step = text[text.index("## Step 4: the weakest beat"):text.index("## Step 5: record it")]
    for needed in ("`get_video(video_id).style.custom_scene` is not `null`", "starts `Auto picked`",
                   "`Weakest beat:`", "a person chose the style", "**An insert**", "**A custom scene**",
                   "**A part of the style**", "never has more than two"):
        assert needed in step, needed
    record = text[text.index("## Step 5: record it"):]
    assert "Weakest beat:" in record and "Covered by:" in record
    # the comment the step reads is the one choose_visual_style writes
    comment = tvs.treatments_comment(
        [{"style": "motion_graphics", "opening": "a", "payoff": "b", "cannot_draw": "", "weakest": "c"},
         {"style": "night_signal", "opening": "a", "payoff": "b", "cannot_draw": "", "weakest": "c"}], "motion_graphics",
        {"opening": "a", "middle": "b", "payoff": "c"})
    assert comment.startswith("Auto picked") and "Weakest beat:" in comment
    # the script guidance and the placing skill name the same hand-over
    # ... and the script step makes the decision itself when routing never ran with this step
    # (insert_routing.decided was already true): the script guidance is read for every such video
    script = " ".join(tvs.CUSTOM_SCENE_SCRIPT.split())
    assert "starts `Weakest beat:`" in script and "When no comment on the video has such a line" in script
    assert "put the `Weakest beat:` line in your script comment" in script
    # the guidance rides on the style, not the video, so it has to rule out Inserts = None itself:
    # mcp/inserts.py refuses a custom scene there
    assert "skip this paragraph when the video's `insert_routing.mode` is `none`" in script
    assert "the insert-routing step names the beat the style shows worst" in _flat("tubematic-inserts")


# --- the script writer ------------------------------------------------------

def test_the_script_writer_keeps_the_marks_inside_the_rules_update_video_enforces():
    text = _flat("tubematic-script-writing-skill")
    marks = text[text.index("### Insert marks"):text.index("### No stage directions")]
    for rule in ("Never the first or the last segment", "Never two marked segments in a row",
                 "Never the segment that carries the payoff", "`insert_styles` is `[]` or `None`",
                 "only an id in `insert_styles`", "insert_routing.candidates", "`script` text"):
        assert rule in marks, rule
    assert f"about {tinserts.TARGET_SECONDS:.0f} seconds spoken" in marks
    # the warning it names is the one the server returns for a long marked segment
    long_seg = [{"voice": "word " * 60, "insert": "code_scenes"}]
    assert [w["id"] for w in tinserts.mark_warnings(long_seg)] == ["insert_long"]
    assert "`insert_long`" in marks


def test_the_script_writers_segment_shape_names_the_insert_key():
    text = _skill("tubematic-script-writing-skill")
    shape = text[text.index("### The segments list"):text.index("### Insert marks")]
    assert "- **`insert`** — optional" in shape


# --- the main styles' authors -----------------------------------------------

def _hosting_authoring_skills() -> set:
    skills = {"tubematic-scene-config"}  # auto: the mixed scene system hosts inserts
    for sid, pack in tvs.PACKS.items():
        if pack["role"] == "main" and tvs.hosts_inserts(sid).get("host"):
            skills.add(pack["authoring_skill"])
    return skills


def test_every_main_style_that_takes_inserts_sends_its_author_to_the_inserts_skill():
    skills = _hosting_authoring_skills()
    assert {"tubematic-bean-explainer", "tubematic-storybook-atlas",
            "tubematic-under-the-hood", "tubematic-case-file-story"} <= skills
    for name in skills:
        text = _flat(name)
        assert "invoke the **tubematic-inserts** skill" in text, name
        assert "any `inserts`" in text, name


def test_case_file_story_keeps_inserts_off_its_cards_and_its_ending():
    text = _flat("tubematic-case-file-story")
    step = text[text.index("## Inserts"):text.index("## Step 6")]
    for phrase in ("only over shots before the term card", "never over a card", "never in the choice"):
        assert phrase in step, phrase


def test_the_scene_system_draws_a_marked_beat_as_the_insert():
    text = _flat("tubematic-scene-config")
    assert "marked with an insert style is drawn by the insert" in text
    assert "no scene starts inside an insert's window" in text


def test_cartoon_3d_takes_no_inserts():
    assert not tvs.hosts_inserts("cartoon_3d").get("host")
    text = _flat("tubematic-cartoon3d")
    assert "takes no insert scenes" in text
    assert "tubematic-inserts" not in text


# --- the insert styles' own skills ------------------------------------------

def test_the_insert_styles_skills_open_with_an_as_an_insert_section():
    for sid in tvs.INSERT_STYLES:
        name = tvs.PACKS[sid]["authoring_skill"]
        text = _skill(name)
        assert text.index("## As an insert") < text.index("## What you are making"), name
        section = " ".join(text[text.index("## As an insert"):text.index("## What you are making")].split())
        for phrase in ("tubematic-inserts", "one entry of the config's `inserts`, not a scene",
                       "insert's `startFrame`", "Leave `subtitles` alone", "No mascot cue"):
            assert phrase in section, (name, phrase)


# --- the index and the ticket rule ------------------------------------------

def test_the_skills_readme_lists_the_insert_skills():
    readme = (SKILLS / "README.md").read_text(encoding="utf-8")
    for name in ("tubematic-insert-routing", "tubematic-inserts"):
        assert f"| `{name}/` |" in readme, name


def test_the_skills_that_teach_inserts_carry_no_ticket_id():
    names = {"tubematic-operator", "tubematic-script-writing-skill", "tubematic-cartoon3d",
             "tubematic-insert-routing", "tubematic-inserts",
             *_hosting_authoring_skills(), *(tvs.PACKS[s]["authoring_skill"] for s in tvs.INSERT_STYLES)}
    for name in names:
        assert not re.search(r"\b(TMDEV|VQA|EXQA)-\d+", _skill(name)), name


def test_photo_explainer_draws_no_diagram_scene_of_its_own():
    """Its diagrams are a labelled photograph, never a vector scene (TMDEV-225)."""
    text = (SKILLS / "tubematic-scene-config" / "SKILL.md").read_text()
    rule = text.split("Under `motion_graphics` (Photo Explainer) a DIAGRAM beat is not yours to draw")[1][:600]
    assert "HYBRID" in rule and "Never a vector diagram scene" in rule
