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

REFERENCE_3D = SKILLS / "tubematic-freestyle" / "reference" / "3d.md"
STAGE = REPO / "renderer" / "remotion" / "src" / "scenes" / "installed"


def _reference_3d() -> str:
    return REFERENCE_3D.read_text(encoding="utf-8")


def test_the_freestyle_skill_reads_the_videos_3d_setting_and_never_sets_it():
    text = _flat("tubematic-freestyle")
    assert "## 3D" in _text("tubematic-freestyle")
    assert "`three_d.allowed`" in text and "`three_d.reason`" in text and "`three_d.drawn`" in text
    assert "You never set it and you never ask for it" in text
    # off means 2D now, never a wait for the GPU
    assert "draw every scene in 2D" in text and "not waiting for a GPU" in text


def test_with_3d_allowed_the_whole_video_is_filmed_in_3d():
    """Told that 3D was possible, the agent drew a planet flat. Told to sort its pictures into 3D and flat, it drew
    two lightly shaded 3D scenes among four flat diagrams, and the person who had turned the switch on said the
    video did not look 3D at all. So the switch decides the whole video, and the skill says what 3D has to show."""
    text = _flat("tubematic-freestyle")
    assert "When `three_d.allowed` is `true`, this is a 3D video" in text
    assert "Decide once, for the whole video" in text and "A mix is never the answer" in text
    # what is flat by nature goes into the place, it does not get a flat scene of its own
    assert "goes into the place" in text
    assert "Plan a shot list" in text
    assert "a camera that travels, light with a direction and a cast shadow" in text
    # the way out is for the whole video, it is rare, and it is reported
    assert "Only when nothing in the topic can stand in a place at all is the whole video drawn in 2D" in text
    assert "say what place the video is filmed in and how the camera moves through it" in text
    # the old sorting step is gone: it is what produced the mixed video
    assert "**3D** or **flat**" not in text and "3D by nature" not in text


def test_the_freestyle_skill_sends_a_3d_video_to_its_reference_at_every_step():
    text = _flat("tubematic-freestyle")
    assert REFERENCE_3D.is_file()
    # before planning, while looking, and in the list of faults
    assert "Read `reference/3d.md` in this skill's folder before you plan a picture" in text
    assert "read `reference/3d.md` first and write the plan as a shot list" in text
    assert "In a 3D video look at every scene" in text
    assert "A 3D scene that reads as a drawing" in text


def test_the_freestyle_skill_keeps_3d_out_of_the_plain_import_list():
    """The list of what a scene may import is read on its own, so a 3D library named there with no condition
    would be used by a video whose switch is off."""
    text = _text("tubematic-freestyle")
    line = next(l for l in text.splitlines() if l.startswith("- You may import"))
    assert "three" not in line and "Stage3D" not in line
    assert "only when the video allows 3D" in _flat("tubematic-freestyle")


def test_the_freestyle_skill_gives_3d_no_styles_look():
    text = _flat("tubematic-freestyle") + " " + " ".join(_reference_3d().split())
    assert "there is no kit and no house look" in text
    assert "refused in a Freestyle video whatever `three_d` says" in text
    # it names the two 3D styles only to say they are not this, and sends the agent to neither skill
    assert "tubematic-cartoon3d" not in text and "tubematic-lowpoly-skit" not in text
    assert "cartoon_kit" not in text and "cartoon_still" not in text
    # the example shows how the parts connect, and says it is not a look to start from
    assert "Do not start from its ground, its colours or its stones" in text


def test_the_3d_reference_names_what_makes_a_frame_read_as_3d():
    """Craft, with the reason for each point: a list of rules alone produced shaded shapes on a plain ground."""
    text = " ".join(_reference_3d().split())
    for sign in ("**The camera travels.**", "**Light comes from somewhere.**", "**Surfaces answer the light differently.**",
                 "**There is a near, a middle and a far.**", "**It is seen through a lens.**"):
        assert sign in text
    for heading in ("## Build a place, then put the subject in it", "## The camera", "## Light", "## Materials",
                    "## The lens", "## Words and numbers", "## The stage", "## Watching the rushes"):
        assert heading in _reference_3d()
    # a zoom on the picture is not a camera move, which is what the first 3D test video did
    assert "Scaling the picture is not a camera move" in text
    # every scene is looked at, with two frames a second apart for the camera
    assert "Look at every scene, never a sample" in text and "two frames a second apart" in text


def test_the_3d_reference_says_how_to_stage_light_and_keep_the_captions_clear():
    """The first video made from the reference was 3D in every scene and had four faults a person would see: space
    scenes too dark, two planets lined up over floating bars, captions across a walker's legs, a clock shaved by the
    frame's edge. Three of them followed the reference's own advice (a key from behind, things side by side, colours
    mixed darker), so those lines are gone and each fault has its craft."""
    text = " ".join(_reference_3d().split())
    assert "## Staging" in _reference_3d()
    # light: the lit side faces the lens, the subject is exposed, and a dark place is still lit
    assert "**Light the side the camera sees.**" in text and "move the camera round to the lit side, never the light" in text
    assert "**Expose for the subject.**" in text and "raise `exposure`" in text
    assert "**A dark place is lit darkness.**" in text
    assert "Surroundings in near-black colours give no light at all" in text
    assert "`background` is separate from `surroundings`" in text
    # the advice that made the dark and the lined-up frames is gone
    assert "from behind and to one side of the subject" not in text
    assert "two things side by side" not in text
    assert "mix colours a little darker" not in text
    # staging: depth and a three-quarter view, a measure as a thing, whole subjects
    assert "**Stage in depth, never in a row.**" in text and "**A measure is a thing in the world.**" in text
    assert "**Whole, or boldly cut.**" in text and "A thing shaved by the frame's edge looks like a mistake" in text
    # captions: the band is named with its place, and frameOn keeps a subject out of it
    assert "**Keep the caption band free of the subject, in every scene.**" in text
    assert "centred at 0.78 of the frame's height" in text
    assert "a label never enters the caption band" in text
    assert "`subtitles.position`" in text
    # and each is looked for in the stills
    for check in ("Is anything shaved by an edge of the frame?", "Lay a hand over the band from 0.73 to 0.83 of the height",
                  "Look at the still at the size of a thumbnail", "restage it in depth"):
        assert check in text, check
    skill = _flat("tubematic-freestyle")
    assert "**Stage and light each shot for the frame.**" in skill and "`frameOn` frames a subject for you" in skill
    assert "A 3D frame that is dark, flat or crowded" in skill


def test_the_3d_reference_says_how_to_build_a_figure_fill_the_frame_and_what_is_checked():
    """A person who watched the third test video gave it 6 of 10 and named three things for every 3D video: build
    people and objects with more detail or keep them small, fill the whole tall frame with no empty black, and keep
    the subject clear of the captions in every scene. Each is craft in the reference and a check in the machine, and
    the reference states the checks as the code has them."""
    text = " ".join(_reference_3d().split())
    assert "## Figures and things" in _reference_3d()
    # figures: built for their size, or small
    assert "**Build it for the size it is seen at.**" in text and "**Or keep it small.**" in text
    assert "A person is a chain of joints" in text and "A blank ball is not a face" in text
    assert "Never let a simple figure grow large because the camera pushed in" in text
    assert "A machine or an object that is the subject gets its second level of form" in text
    # the frame: filled from top to bottom, no black void, in a cave and in space too
    assert "**Fill the tall frame.**" in text and "Black is not a background" in text
    assert "in a cave and in space too" in text
    # the captions: over the place's foreground, and frameOn is how a camera is placed
    assert "Under that band lies the place's foreground" in text
    assert "every key of a move that has a subject is a `frameOn`" in text
    # what is checked, as the code checks it
    sys.path.insert(0, str(REPO / "mcp"))
    import frame_judge
    import scene_source
    import stillness
    assert (stillness.DARK_SHARE, stillness.DARK_SECS) == (0.25, 2.0)
    assert "a quarter of the frame or more plain black for two seconds fails the round" in text
    assert "about a quarter of it or more is empty" in text and "about a quarter of it or more is plain black" in frame_judge.THREE_D_DEFECTS
    assert "its captions lie across the subject" in text and "The captions lie across the subject" in frame_judge.THREE_D_DEFECTS
    assert "is a few bare shapes" in text and "built from a few bare shapes" in frame_judge.THREE_D_DEFECTS
    assert "`validate_job` warns when no camera in the video is framed with `frameOn`," in text
    assert "none of its cameras is framed with frameOn" in scene_source.FRAMING_WARNING
    # the band the warning and the reference name is one band
    assert "0.73 to 0.83" in scene_source.FRAMING_WARNING and "0.73 to 0.83" in text
    # and each is looked for in the stills before the judges see them
    for check in ("Is the frame filled from top to bottom?", "Is it a capsule with a ball on it?"):
        assert check in text, check
    skill = _flat("tubematic-freestyle")
    assert "**Build a figure for the size it is seen at, or keep it small.**" in skill
    assert "no part of it is a black void" in skill and "above the captions in every scene" in skill
    assert "A 3D frame with a void, or a toy for a person" in skill


def test_the_3d_reference_says_how_a_video_plays_differently_from_its_stills_and_what_finds_it():
    """A finished video had its hall's columns and arches in one heap at the middle of the floor. Every preview
    still and every judge's still showed them in place: the scene set the places of an instanced mesh once in an
    effect, gave the mesh a new geometry in its args, and so lost the places on the second frame it rendered. The
    stills of a 3D video are now drawn as the video plays them and the judge's round measures the difference, and
    the reference says both as the code has them."""
    text = " ".join(_reference_3d().split())
    assert "right the first time it is drawn and wrong in the video" in text
    assert "an `<instancedMesh>` whose `args` hold a `new` geometry" in text
    assert "mount it with `<primitive object={...} />`" in text
    assert "`preview_frames` draws a 3D video's frames the way the video plays them (after the frame before)" in text
    assert "lies in a heap at the middle of the world" in text
    assert "One frame of every scene is drawn twice, alone and as the video plays up to it" in text
    assert "They cannot show what drifts over many frames" in text
    assert "**Never straight down or straight up.**" in text
    assert "when a file builds an object with `new` inside an element's `args`" in text
    sys.path.insert(0, str(REPO / "mcp"))
    import scene_source
    import stillness
    assert "inside `args`" in scene_source.REBUILT[0][1]
    assert 0 < stillness.PLAYED_SHARE <= 0.01 and stillness.PLAYED_MAX >= 6
    # the reference's own example builds what it builds once in useMemo and sets nothing in an effect
    example = re.search(r"```tsx\n(.*?)```", _reference_3d(), re.S).group(1)
    assert "useEffect" not in example and "useLayoutEffect" not in example and "instancedMesh" not in example
    assert scene_source.rebuilt("Example", example) == []
    skill = _flat("tubematic-freestyle")
    assert "A 3D video that plays differently from its stills" in skill


def test_the_3d_reference_says_how_captions_are_read_a_place_is_no_model_and_a_figure_no_toy():
    """Three more faults a person named in finished 3D videos: captions that were hard to read over a bright, busy
    surface, a canal that looked like a model on a table, and a man who looked like a toy. Each is craft in the
    reference, a defect the judges are told of, and (for the captions) a warning from validate_job."""
    text = " ".join(_reference_3d().split())
    sys.path.insert(0, str(REPO / "mcp"))
    import frame_judge
    import scene_source
    # captions: a plate or an outline, and a quiet band under them
    assert "**Make the captions readable over the place.**" in text
    assert 'Set `subtitles.background` to `"outline"`' in text and '`"pill"`' in text
    assert "has no fine bright pattern" in text and "Read every caption in your stills at the size of a thumbnail" in text
    assert scene_source._WEAK_CAPTIONS == ("shadow", "none") and '`"shadow"` and `"none"`' in text
    assert "or are hard to read against the picture" in text and "The captions are hard to read" in frame_judge.THREE_D_DEFECTS
    # a place: what gives a model away, each with what to do
    assert "**A place, never a model of one.**" in text
    for cause in ("**The world ends.**", "**It was shrunk to fit.**", "**Nothing in it is small.**", "**The surfaces are plain.**",
                  "**It is seen from above.**", "**The focus is shallow.**", "**Things move too fast.**"):
        assert cause in text, cause
    assert "Never show the edge of what you built" in text and "Then go down and stand in it" in text
    assert "when the place reads as a model on a table" in text and "The place reads as a model on a table" in frame_judge.THREE_D_DEFECTS
    # a figure: what makes a toy, and its opposite
    assert "Know what makes a figure a toy, and build the opposite" in text
    for part in ("is not a ball: an egg that narrows to the chin", "Limbs are long and thin", "Clothes are layers that stand off the body",
                 "Shiny, bright and smooth is plastic", "a field of cones or pegs is a board game"):
        assert part in text, part
    assert "or reads as a toy" in text and "reads as a toy or a game piece" in frame_judge.THREE_D_DEFECTS
    # the line that asked for a toy is gone
    assert "toy shop" not in text
    # and each is looked for in the stills
    for check in ("Is it a toy:", "or like a model of it on a table?", "Read the captions in every still, small"):
        assert check in text, check
    skill = _flat("tubematic-freestyle")
    assert "**Film a place, never a model of one.**" in skill and "**Captions that can be read.**" in skill
    assert "does not read as a toy" in skill
    assert "3D captions that sink into the picture, a place that is a model, a person who is a toy" in skill


def test_the_3d_references_example_follows_the_checks_on_a_freestyle_scene():
    """The example is what an agent copies: it must pass the source checks it will be held to, stand on the
    installed stage, and count as a 3D scene."""
    sys.path.insert(0, str(REPO / "mcp"))
    import scene_source
    example = re.search(r"```tsx\n(.*?)```", _reference_3d(), re.S).group(1)
    assert scene_source.uses_3d(example)
    assert scene_source.errors("Scene", example) == []
    assert scene_source.three_d_errors("Scene", example, "") == []
    assert "useCurrentFrame()" in example and "useFrame" not in example
    assert 'from "../../installed/Stage3D"' in example and "ThreeCanvas" not in example
    assert "cameraPath(" in example and "screenPoint(" in example and "<KeyLight" in example
    # every key of its move is framed for the clear part of the frame, which is what an agent copies
    assert example.count("...frameOn(") == 3 and "target:" not in example
    # the skill itself carries no second example that could drift from this one
    assert "```tsx" not in _text("tubematic-freestyle")


def _props(source: str, interface: str) -> set[str]:
    body = re.search(r"export interface " + interface + r"\b[^{]*\{(.*?)\n\}", source, re.S).group(1)
    return set(re.findall(r"^  (\w+)\??:", body, re.M))


def test_the_3d_reference_documents_every_prop_of_the_stage():
    """The reference is the only description of the stage an agent has: it cannot read the renderer's source."""
    stage = (STAGE / "Stage3D.tsx").read_text(encoding="utf-8")
    camera = (STAGE / "stage3dCamera.ts").read_text(encoding="utf-8")
    text = _reference_3d()
    props = _props(stage, "Stage3DProps") - {"children"}
    assert {"camera", "surroundings", "background", "fog", "focus", "bloom", "vignette", "exposure", "tone"} <= props
    for name in props | _props(stage, "KeyLightProps") | _props(stage, "Focus") | _props(stage, "Bloom"):
        assert f"`{name}`" in text or f"{name}," in text or f"{name}}}" in text, name
    for name in _props(camera, "Shot") | _props(camera, "ShotKey"):
        assert name in text, name
    framing = _props(camera, "Framing")
    assert {"subject", "radius", "from", "fill", "clear"} <= framing
    assert "`frameOn({" + ", ".join(n for n in ("subject", "radius", "from", "fov", "fill", "clear", "roll")) + "})`" in text
    assert framing == {"subject", "radius", "from", "fov", "fill", "clear", "roll"}
    # the clear part the reference states is the one the code frames to
    assert "CLEAR: readonly [number, number, number, number] = [0.06, 0.1, 0.94, 0.7]" in camera
    assert "`[0.06, 0.1, 0.94, 0.7]` when left out" in " ".join(text.split())
    for value in ('"studio"', '"surroundings"', '"filmic"', '"neutral"', '"agx"'):
        assert value in text and value in stage


def test_the_idea_skill_plans_3d_only_when_the_video_allows_it():
    text = _flat("tubematic-video-idea")
    assert "only when `get_video`'s `three_d.allowed` is `true`" in text
    assert "When it is `false`, plan pictures that work flat" in text
    # allowed means the whole video is filmed in a place, so each picture is planned as a view of it
    assert "the whole video is filmed in a place" in text and "what the camera does" in text
