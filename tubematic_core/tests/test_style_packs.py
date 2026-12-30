"""Style packs (TMDEV-196): the style list and each style's rules as data.

The truth table below is the point of this file. It is what the hand-written
gates in mcp/server.py and renderer/api/pipeline.py answered before the packs
existed, for every style that existed then, plus "freestyle", a blank value and an
unknown one. Moving the rules into data must not change one answer: each of
them decides what an agent may draw or what the AI review is told is intended,
and a flipped answer shows up only after a render.
"""
import json
import pathlib
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from tubematic_core import inserts as tinserts  # noqa: E402
from tubematic_core import visual_styles as tvs  # noqa: E402

# style: (figures, line_art, generated_characters, fixed canvas, needs key, needs GPU)
BEFORE_PACKS = {
    "freestyle": (True, True, True, None, False, False),
    "motion_graphics": (False, False, False, "dark", False, False),
    "illustrated": (True, False, True, None, True, False),
    "cartoon_3d": (True, False, False, "dark", False, True),
    "": (True, False, False, None, False, False),
    "nonsense": (True, False, False, None, False, False),
}


@pytest.mark.parametrize("style", list(BEFORE_PACKS))
def test_the_existing_styles_answer_as_they_did_before_packs(style):
    figures, line_art, characters, canvas, key, gpu = BEFORE_PACKS[style]
    assert tvs.figures_allowed(style) is figures
    assert tvs.line_art_allowed(style) is line_art
    assert tvs.characters_allowed(style) is characters
    assert tvs.CANVAS_BY_STYLE.get(style) == canvas
    assert tvs.needs_openai_key(style) is key
    assert tvs.needs_gpu(style) is gpu


def test_surrounding_whitespace_is_ignored():
    assert tvs.figures_allowed("  motion_graphics ") is False
    assert tvs.line_art_allowed(" freestyle ") is True


def test_the_list_starts_with_freestyle_and_holds_every_pack():
    assert tvs.VISUAL_STYLES[0] == "freestyle"
    assert set(tvs.VISUAL_STYLES[1:]) == {p.stem for p in tvs.PACKS_DIR.glob("*.json")}
    assert {"motion_graphics", "illustrated", "cartoon_3d",
            "bean_explainer", "storybook_atlas",
            "under_the_hood", "case_file_story"} <= set(tvs.VISUAL_STYLES)
    # the retired styles are no longer packs, so they are not styles
    assert not {"system_flow", "terminal_doc", "whiteboard", "process_cast", "comic_panels",
                "archive_engraving"} & set(tvs.VISUAL_STYLES)


def test_effective_canvas():
    assert tvs.effective_canvas("bean_explainer", "dark") == "light"  # a forced canvas wins
    assert tvs.effective_canvas("freestyle", "") == ""
    assert tvs.effective_canvas("freestyle", " light ") == "light"
    assert tvs.effective_canvas("illustrated", "dark") == "dark"  # illustrated leaves it to the agent
    assert tvs.effective_canvas("under_the_hood", "") == "dark"


def test_the_refusals_come_from_the_packs():
    assert tvs.openai_key_error("illustrated") == tvs.ILLUSTRATED_NEEDS_OPENAI_KEY
    assert tvs.openai_key_error("bean_explainer") == ""
    assert "onboard.py --step gpu" in tvs.CARTOON3D_NEEDS_GPU
    assert "Test GPU" in tvs.CARTOON3D_GPU_UNKNOWN
    assert tvs.cartoon_3d_gpu_error("cartoon_3d", "unknown") == tvs.CARTOON3D_GPU_UNKNOWN
    assert tvs.cartoon_3d_gpu_error("cartoon_3d", "not_usable") == tvs.CARTOON3D_NEEDS_GPU
    assert tvs.cartoon_3d_gpu_error("cartoon_3d", "working") == ""
    assert tvs.cartoon_3d_gpu_error("bean_explainer", "unknown") == ""



def test_bean_explainer():
    p = tvs.pack("bean_explainer")
    assert p["renderer"] == "dom" and p["canvas"] == "light"
    assert p["authoring_skill"] == "tubematic-bean-explainer"
    assert p["experimental"] is True
    # its bean is a figure, but neither line art nor a generated character
    assert tvs.figures_allowed("bean_explainer") is True
    assert tvs.line_art_allowed("bean_explainer") is False
    assert tvs.characters_allowed("bean_explainer") is False
    assert not any(p["needs"].values())
    assert "review" in p and "captions" in p
    assert len(p["extra"]["props"]) >= 40
    assert tvs.effective_canvas("bean_explainer", "dark") == "light"


def test_storybook_atlas():
    p = tvs.pack("storybook_atlas")
    assert p["renderer"] == "dom" and p["canvas"] == "light"
    assert p["authoring_skill"] == "tubematic-storybook-atlas"
    assert p["experimental"] is True
    # its guide and people are figures of its own, neither line art nor generated characters
    assert tvs.figures_allowed("storybook_atlas") is True
    assert tvs.line_art_allowed("storybook_atlas") is False
    assert tvs.characters_allowed("storybook_atlas") is False
    assert not any(p["needs"].values())
    assert "review" in p and "captions" in p and "script" in p
    assert p["captions"]["background"] == "label"
    assert len(p["extra"]["props"]) >= 40 and len(p["extra"]["backdrops"]) >= 10
    assert tvs.effective_canvas("storybook_atlas", "dark") == "light"


def test_under_the_hood():
    p = tvs.pack("under_the_hood")
    assert p["renderer"] == "dom" and p["canvas"] == "dark"
    assert p["authoring_skill"] == "tubematic-under-the-hood"
    assert p["experimental"] is True
    # its presenter is a figure drawn by the scene, never a generated character
    assert tvs.figures_allowed("under_the_hood") is True
    assert tvs.line_art_allowed("under_the_hood") is False
    assert tvs.characters_allowed("under_the_hood") is False
    # built on generated photographs: refused without an OpenAI key, like Illustrated
    assert tvs.needs_openai_key("under_the_hood") is True and tvs.needs_gpu("under_the_hood") is False
    assert "OpenAI" in tvs.openai_key_error("under_the_hood")
    assert p["routing"]["images"] == 12
    assert p["captions"]["look"] == "selection"
    assert tvs.effective_canvas("under_the_hood", "light") == "dark"
    # its own presenter stands where a mascot would: no mascot, like Cartoon 3D
    assert p["mascot"] is False and "presenter" in p["messages"]["mascot"]
    assert set(tvs.NO_MASCOT_STYLES) == {"cartoon_3d", "under_the_hood", "case_file_story", "paper_diorama",
                                         "editorial_collage", "storybook_reveal", "midcentury_howto", "puppet_history",
                                         "night_signal", "flat_vector_science", "isometric_infographic", "low_poly_skit",
                                         "code_walkthrough"}
    rows = {r["id"]: r for r in tvs.public_list(openai_key_set=True, gpu_status="working")}
    assert rows["under_the_hood"]["mascot"] is False and rows["cartoon_3d"]["mascot"] is False
    assert rows["freestyle"]["mascot"] is True and rows["bean_explainer"]["mascot"] is True


def test_paper_diorama():
    p = tvs.pack("paper_diorama")
    assert p["renderer"] == "dom" and p["canvas"] == "light" and p["role"] == "main"
    assert p["authoring_skill"] == "tubematic-paper-diorama"
    assert p["experimental"] is True and p["order"] == 110
    assert p["inserts"] == {"host": True, "transition": "cut"}
    # code-drawn paper: no images, no key, no GPU, its own critter in place of a mascot
    assert tvs.needs_openai_key("paper_diorama") is False and tvs.needs_gpu("paper_diorama") is False
    assert p["routing"]["images"] == 0 and "pictures" not in p
    assert "paper_diorama" in tvs.NO_MASCOT_STYLES and "critter" in p["messages"]["mascot"]
    assert p["captions"]["look"] == "tags" and p["captions"]["maxWords"] == 3
    assert "a list of separate tips" in " ".join(p["routing"]["avoid_for"])
    assert "acted out by generic roles" in " ".join(p["routing"]["avoid_for"])
    for phrase in ("room", "banner", "stressed word", "brand"):
        assert phrase in p["script"], phrase


def test_editorial_collage():
    p = tvs.pack("editorial_collage")
    assert p["renderer"] == "dom" and p["canvas"] == "light" and p["role"] == "main"
    assert p["authoring_skill"] == "tubematic-editorial-collage"
    assert p["experimental"] is True and p["order"] == 120 and p["dimension"] == "2d"
    assert p["inserts"] == {"host": True, "transition": "cut"}
    # built on generated prints and cut-outs: refused without an OpenAI key, no GPU, no mascot
    assert tvs.needs_openai_key("editorial_collage") is True and tvs.needs_gpu("editorial_collage") is False
    assert "OpenAI" in tvs.openai_key_error("editorial_collage")
    assert tvs.characters_allowed("editorial_collage") is False and tvs.figures_allowed("editorial_collage") is True
    assert "editorial_collage" in tvs.NO_MASCOT_STYLES and p["mascot"] is False
    # ten stills, each baked as a print or a sticker, in the shape the agent asks for
    assert p["routing"]["images"] == 10
    pics = p["pictures"]
    assert pics["treatments"] == ["print", "sticker"] and "still_aspect" not in pics
    assert "{count}" in pics["cap_message"] and "{cap}" in pics["cap_message"]
    for phrase in ("No text, no letters, no logos, no watermark, no brand names", "no detailed face"):
        assert phrase in pics["still_style"], phrase
    caps = p["captions"]
    assert caps["look"] == "highlight" and caps["position"] == 0.73 and caps["maxWords"] == 4
    assert "Source Serif 4" in caps["fontFamily"]
    assert "face" in p["routing"]["cannot_show"] and "logo" in p["routing"]["cannot_show"]
    for phrase in ("station", "dates", "numbers", "never describe a face", "newspaper"):
        assert phrase in p["script"], phrase


def test_storybook_reveal():
    p = tvs.pack("storybook_reveal")
    assert p["renderer"] == "dom" and p["canvas"] == "light" and p["role"] == "main"
    assert p["authoring_skill"] == "tubematic-storybook-reveal"
    assert p["experimental"] is True and p["order"] == 140 and p["dimension"] == "2d"
    assert p["inserts"] == {"host": True, "transition": "wipe"}
    # built on generated pages: refused without an OpenAI key, no GPU, no mascot
    assert tvs.needs_openai_key("storybook_reveal") is True and tvs.needs_gpu("storybook_reveal") is False
    assert "OpenAI" in tvs.openai_key_error("storybook_reveal")
    assert tvs.characters_allowed("storybook_reveal") is False and tvs.figures_allowed("storybook_reveal") is True
    assert "storybook_reveal" in tvs.NO_MASCOT_STYLES and p["mascot"] is False
    # twelve pages and the hero sheet in a slot of its own, made from a description alone (no house file)
    assert p["routing"]["images"] == 13
    pics = p["pictures"]
    assert pics["apart"] == ["hero"] and pics["sheet"]["name"] == "hero" and "house" not in pics["sheet"]
    assert pics["treatments"] == ["pencil"] and pics["still_aspect"] == "1:1"
    assert pics["still_lead"].startswith("The character from the reference picture")
    for phrase in ("coloured pencil", "watercolour", "cream paper", "No text"):
        assert phrase in pics["still_style"], phrase
    assert p["captions"]["look"] == "fill" and p["captions"]["background"] == "none"
    assert p["captions"]["position"] == 0.72 and p["captions"]["maxWords"] == 5
    assert "real people" in p["routing"]["cannot_show"]
    for phrase in ("one protagonist", "moral", "brand"):
        assert phrase in p["script"], phrase


def test_isometric_infographic():
    p = tvs.pack("isometric_infographic")
    assert p["renderer"] == "dom" and p["canvas"] == "light"
    assert p["authoring_skill"] == "tubematic-isometric-infographic"
    assert p["experimental"] is True and p["order"] == 200 and p["dimension"] == "2d"
    assert tvs.figures_allowed("isometric_infographic") is False
    assert tvs.needs_openai_key("isometric_infographic") is False and tvs.needs_gpu("isometric_infographic") is False
    assert p["routing"]["images"] == 0 and p["mascot"] is False
    assert p["inserts"] == {"host": True, "transition": "push"}
    assert p["captions"]["background"] == "card"
    assert len(p["extra"]["props"]) >= 40


def test_flat_vector_science():
    p = tvs.pack("flat_vector_science")
    assert p["renderer"] == "dom" and p["canvas"] == "dark"
    assert p["authoring_skill"] == "tubematic-flat-vector-science"
    assert p["experimental"] is True and p["order"] == 190 and p["dimension"] == "2d"
    # every subject is a prop the scene draws: no figures from the scene system, no generated characters
    assert tvs.figures_allowed("flat_vector_science") is False
    assert tvs.characters_allowed("flat_vector_science") is False
    # no images, no key, no GPU: the props are drawn in code (the user's choice over generated cut-outs)
    assert tvs.needs_openai_key("flat_vector_science") is False and tvs.needs_gpu("flat_vector_science") is False
    assert p["routing"]["images"] == 0
    assert p["mascot"] is False and p["messages"]["mascot"]
    assert p["inserts"] == {"host": True, "transition": "dip"}
    assert len(p["extra"]["boxes"]) >= 40


def test_night_signal():
    p = tvs.pack("night_signal")
    assert p["renderer"] == "dom" and p["canvas"] == "dark"
    assert p["authoring_skill"] == "tubematic-night-signal"
    assert p["experimental"] is True and p["order"] == 210 and p["dimension"] == "2d"
    # its pictograms are drawn by the scene: no figures from the scene system, no generated characters
    assert tvs.figures_allowed("night_signal") is False
    assert tvs.line_art_allowed("night_signal") is False
    assert tvs.characters_allowed("night_signal") is False
    # zero images and no GPU: it needs nothing the install could lack
    assert tvs.needs_openai_key("night_signal") is False and tvs.needs_gpu("night_signal") is False
    assert p["routing"]["images"] == 0
    assert tvs.effective_canvas("night_signal", "light") == "dark"
    # the one red threat is the only coloured figure: no mascot
    assert p["mascot"] is False and "red threat" in p["messages"]["mascot"]
    # it goes into an insert through a glitch tear, as it changes its own scenes
    assert p["inserts"] == {"host": True, "transition": "glitch"}
    assert p["captions"]["uppercase"] is True and p["captions"]["letterSpacing"] > 0
    rows = {r["id"]: r for r in tvs.public_list(openai_key_set=False, gpu_status="unknown")}
    assert rows["night_signal"]["available"] and rows["night_signal"]["mascot"] is False


def test_code_walkthrough():
    p = tvs.pack("code_walkthrough")
    assert p["role"] == "main" and p["renderer"] == "dom" and p["canvas"] == "dark"
    assert p["authoring_skill"] == "tubematic-code-walkthrough"
    assert p["experimental"] is True and p["order"] == 250 and p["dimension"] == "2d"
    assert p["preview"] == "code_walkthrough"
    # the whole video is code on a card: no figures, no generated characters, no pictures, no GPU
    assert tvs.figures_allowed("code_walkthrough") is False
    assert tvs.line_art_allowed("code_walkthrough") is False
    assert tvs.characters_allowed("code_walkthrough") is False
    assert tvs.needs_openai_key("code_walkthrough") is False and tvs.needs_gpu("code_walkthrough") is False
    assert p["routing"]["images"] == 0
    assert tvs.effective_canvas("code_walkthrough", "light") == "dark"
    # a mascot would sit over the code being read
    assert p["mascot"] is False and "code" in p["messages"]["mascot"]
    # it hosts Format Packs but not Code Scenes: its cards already look the same
    assert p["inserts"] == {"host": True, "transition": "dip", "exclude": ["code_scenes"]}
    assert tvs.hosted_insert_styles("code_walkthrough") == ("format_packs",)
    assert tvs.hosted_insert_styles("bean_explainer") == tvs.INSERT_STYLES
    assert tvs.hosted_insert_styles("freestyle") == ()  # Freestyle looks at no style, so it hosts no insert
    assert tvs.hosted_insert_styles("freestyle", "scenes") == tvs.INSERT_STYLES  # a mixed-scenes video from before 3.0
    # it draws the card the Code Scenes insert draws, with its captions
    assert p["captions"] == tvs.pack("code_scenes")["captions"]
    assert p["sound"]["clock"] == "video"
    rows = {r["id"]: r for r in tvs.public_list(openai_key_set=False, gpu_status="unknown")}
    assert rows["code_walkthrough"]["available"] and rows["code_walkthrough"]["mascot"] is False
    assert rows["code_walkthrough"]["inserts"]["exclude"] == ["code_scenes"]


def test_the_insert_candidates_leave_out_what_the_main_style_excludes():
    every = [r["id"] for r in tvs.insert_candidates(True, "working", "", "scenes")]
    assert every == list(tvs.INSERT_PACKS)
    assert tvs.insert_candidates(True, "working") == []
    assert tvs.insert_candidates(True, "working", "freestyle") == []
    assert [r["id"] for r in tvs.insert_candidates(True, "working", "freestyle", "scenes")] == every
    assert [r["id"] for r in tvs.insert_candidates(True, "working", "bean_explainer")] == every
    assert [r["id"] for r in tvs.insert_candidates(True, "working", "code_walkthrough")] == ["format_packs"]


def test_low_poly_skit():
    p = tvs.pack("low_poly_skit")
    # it shares Cartoon 3D's engine (the generated world, the beat gate), and has its own authoring skill
    assert p["renderer"] == "cartoon_3d" and p["canvas"] == "dark" and p["role"] == "main"
    assert p["authoring_skill"] == "tubematic-lowpoly-skit"
    assert p["experimental"] is True and p["order"] == 240 and p["dimension"] == "3d"
    assert tvs.WORLD_STYLES == ("cartoon_3d", "low_poly_skit")
    # flat shading and no ink, shadow or lens passes make it cheap enough for a CPU: it is not GPU only
    assert tvs.needs_gpu("low_poly_skit") is False and tvs.needs_gpu("cartoon_3d") is True
    assert tvs.needs_openai_key("low_poly_skit") is False and p["routing"]["images"] == 0
    assert tvs.figures_allowed("low_poly_skit") is True and tvs.characters_allowed("low_poly_skit") is False
    assert p["mascot"] is False and "house figure" in p["messages"]["mascot"]
    assert p["inserts"] == {"host": False} and "insert" in p["messages"]["inserts"]
    # word-by-word captions: white turning yellow, centred 65 % down
    assert p["captions"]["look"] == "karaoke" and p["captions"]["accent"] == "#FFD221" and p["captions"]["position"] == 0.65
    assert "karaoke" in __import__("pathlib").Path(__file__).resolve().parents[2].joinpath("mcp", "server.py").read_text(encoding="utf-8")
    # available with no GPU at all, unlike Cartoon 3D
    rows = {r["id"]: r for r in tvs.public_list(openai_key_set=False, gpu_status="none")}
    assert rows["low_poly_skit"]["available"] and rows["low_poly_skit"]["mascot"] is False
    assert not rows["cartoon_3d"]["available"]


def test_case_file_story():
    p = tvs.pack("case_file_story")
    assert p["renderer"] == "dom" and p["canvas"] == "dark"
    assert p["authoring_skill"] == "tubematic-case-file-story"
    assert p["experimental"] is True and p["order"] == 100
    # its lead is painted into generated stills, never a cut-out from generate_character
    assert tvs.figures_allowed("case_file_story") is True
    assert tvs.line_art_allowed("case_file_story") is False
    assert tvs.characters_allowed("case_file_story") is False
    # built on generated stills: refused without an OpenAI key, like Illustrated
    assert tvs.needs_openai_key("case_file_story") is True and tvs.needs_gpu("case_file_story") is False
    assert "OpenAI" in tvs.openai_key_error("case_file_story")
    # sixteen stills and the lead sheet
    assert p["routing"]["images"] == 17
    assert p["captions"]["look"] == "fill"
    assert tvs.effective_canvas("case_file_story", "light") == "dark"
    # the story has its own lead: no mascot
    assert p["mascot"] is False and "lead" in p["messages"]["mascot"]
    rows = {r["id"]: r for r in tvs.public_list(openai_key_set=False, gpu_status="working")}
    assert rows["case_file_story"]["mascot"] is False
    assert rows["case_file_story"]["unavailable_reason"] == "needs an OpenAI key"
    # what generate_image adds to this style's prompts
    pics = p["pictures"]
    assert pics["still_lead"].strip() and pics["still_style"].strip() and pics["still_aspect"] == "9:16"
    assert pics["sheet"]["name"] == "lead" and pics["sheet"]["house"] == "house" and pics["apart"] == ["lead"]
    assert pics["sheet"]["lead"].strip() and pics["sheet"]["style"].strip()
    # the script text carries the ending and the subject line the user set
    script = p["script"]
    for phrase in ("second person", "the last sentence is only the two options", "invented",
                   "Never write it as instructions", "No violence", "at most sixteen pictures",
                   # the cards' limits, so the script names things the cards can show
                   "at most 26 characters", "at most 16 characters", "at most 10 characters"):
        assert phrase in script, phrase
    assert "comes before the ending" in script
    # what is real and what belongs to the invented situation
    assert "Every law, limit, threshold, penalty and term in it is real" in script
    assert "belong to the invented situation" in script
    # the choice question varies from video to video, and a closing line the preferences ask for follows it
    assert "starts with the first option" in script and "a closing line the preferences ask for" in script
    assert "close-ups and the closing choice" in p["review"]


def test_a_pack_that_takes_no_mascot_must_say_why():
    data = json.loads((tvs.PACKS_DIR / "motion_graphics.json").read_text())
    data["mascot"] = False
    with pytest.raises(tvs.PackError, match="messages.mascot"):
        tvs._check_pack(pathlib.Path("motion_graphics.json"), data)
    data["mascot"] = "no"
    with pytest.raises(tvs.PackError, match="mascot, when present"):
        tvs._check_pack(pathlib.Path("motion_graphics.json"), data)


def test_the_public_list_says_why_a_style_is_unavailable():
    rows = {r["id"]: r for r in tvs.public_list(openai_key_set=False, gpu_status="unknown")}
    assert list(rows)[0] == "freestyle" and rows["freestyle"]["available"]
    assert rows["illustrated"]["unavailable_reason"] == "needs an OpenAI key"
    assert rows["under_the_hood"]["unavailable_reason"] == "needs an OpenAI key"
    assert rows["cartoon_3d"]["unavailable_reason"] == "GPU not tested yet"
    assert rows["bean_explainer"]["available"] and rows["code_scenes"]["available"]
    rows = {r["id"]: r for r in tvs.public_list(openai_key_set=True, gpu_status="not_usable")}
    assert rows["illustrated"]["available"]
    assert rows["cartoon_3d"]["unavailable_reason"] == "needs a working GPU"
    rows = {r["id"]: r for r in tvs.public_list(openai_key_set=True, gpu_status="working")}
    assert all(r["available"] for r in rows.values())


def test_the_agent_view_names_the_authoring_skill():
    assert tvs.agent_view("code_scenes")["authoring_skill"] == "tubematic-code-scenes"
    assert tvs.agent_view("bean_explainer")["authoring_skill"] == "tubematic-bean-explainer"
    assert tvs.agent_view("cartoon_3d")["authoring_skill"] == "tubematic-cartoon3d"
    assert tvs.agent_view("motion_graphics")["authoring_skill"] == "tubematic-scene-config"
    assert tvs.agent_view("freestyle")["authoring_skill"] == "tubematic-freestyle"
    assert tvs.agent_view("")["id"] == "freestyle"


# ── the schema check ─────────────────────────────────────────────────────────

def _valid(**over):
    data = json.loads((tvs.PACKS_DIR / "motion_graphics.json").read_text())
    data.update(over)
    return data


@pytest.mark.parametrize("over, fragment", [
    ({"id": "other"}, "must equal the file name"),
    ({"label": ""}, "label"),
    ({"order": "1"}, "order"),
    ({"renderer": "webgl"}, "renderer"),
    ({"canvas": "blue"}, "canvas"),
    ({"allows": {"figures": True}}, "allows"),
    ({"needs": {"openai_key": True, "gpu": False}}, "messages.openai_key"),
    ({"routing": {"best_for": [], "avoid_for": []}}, "routing.signals"),
    ({"routing": {"best_for": ["a"], "avoid_for": [], "signals": []}}, "routing.cannot_show"),
    ({"routing": {"best_for": ["a"], "avoid_for": [], "signals": [], "cannot_show": " "}}, "routing.cannot_show"),
    ({"review": ""}, "review"),
    ({"script": "  "}, "script"),
    ({"picture": None}, "picture"),
    ({"picture": {"opening": "a", "turn": "b", "payoff": "c"}}, "picture"),
    ({"picture": {"opening": "a", "turn": "b", "payoff": "c", "ending": " "}}, "picture"),
    ({"dimension": "2.5d"}, "dimension"),
    ({"dimension": None}, "dimension"),
    ({"preview": ""}, "preview"),
    ({"preview": "../motion_graphics"}, "preview"),
    ({"preview": "Motion_Graphics.mp4"}, "preview"),
    ({"tagline": " "}, "tagline"),
])
def test_a_malformed_pack_is_refused(over, fragment):
    with pytest.raises(tvs.PackError, match=fragment.replace(".", r"\.")):
        tvs._check_pack(pathlib.Path("motion_graphics.json"), _valid(**over))


def _pictured(**pics):
    """Case File Story's pack with its pictures block changed."""
    data = json.loads((tvs.PACKS_DIR / "case_file_story.json").read_text())
    data["pictures"] = {**data["pictures"], **pics}
    return data


@pytest.mark.parametrize("pics, fragment", [
    ({"cap_message": "too many"}, "cap_message"),
    ({"still_style": ""}, "still_style"),
    ({"still_aspect": "4:3"}, "still_aspect"),
    ({"treatments": ["sepia"]}, "treatments"),
    ({"treatments": ["print", "print"]}, "treatments"),
    ({"apart": []}, "sheet.name must be in pictures.apart"),
    ({"sheet": {"name": "lead", "lead": "a", "style": "b", "house": "house"}}, "house and house_file"),
    ({"sheet": {"name": "lead", "lead": "a"}}, "pictures.sheet must have"),
    ({"colour": "red"}, "has only the keys"),
])
def test_a_malformed_pictures_block_is_refused(pics, fragment):
    with pytest.raises(tvs.PackError, match=fragment.replace(".", r"\.")):
        tvs._check_pack(pathlib.Path("case_file_story.json"), _pictured(**pics))


def test_a_pictures_block_needs_an_openai_key_and_a_cap():
    data = _pictured()
    data["needs"] = {"openai_key": False, "gpu": False}
    with pytest.raises(tvs.PackError, match="needs.openai_key"):
        tvs._check_pack(pathlib.Path("case_file_story.json"), data)
    data = _pictured()
    data["routing"] = {**data["routing"], "images": 0}
    with pytest.raises(tvs.PackError, match="routing.images"):
        tvs._check_pack(pathlib.Path("case_file_story.json"), data)


@pytest.mark.parametrize("sid", ["freestyle", "auto"])
def test_freestyle_and_the_old_auto_cannot_be_a_pack(sid):
    with pytest.raises(tvs.PackError, match="not a style"):
        tvs._check_pack(pathlib.Path(f"{sid}.json"), _valid(id=sid))


@pytest.mark.parametrize("sid", ["scenes", "free_drawing"])
def test_the_names_an_older_version_stored_cannot_be_a_pack(sid):
    with pytest.raises(tvs.PackError, match="older version stored"):
        tvs._check_pack(pathlib.Path(f"{sid}.json"), _valid(id=sid))


def test_every_shipped_pack_passes():
    for path in tvs.PACKS_DIR.glob("*.json"):
        tvs._check_pack(path, json.loads(path.read_text()))


@pytest.mark.parametrize("routing_over, fragment", [
    ({"images": -1}, "routing.images"),
    ({"images": True}, "routing.images"),
    ({"images": "3"}, "routing.images"),
    ({"moods": ["calm", ""]}, "routing.moods"),
    ({"images_per_video": 3}, "routing.images_per_video"),
])
def test_the_optional_routing_fields_are_checked_when_present(routing_over, fragment):
    data = _valid()
    data["routing"] = {**data["routing"], **routing_over}
    with pytest.raises(tvs.PackError, match=fragment.replace(".", r"\.")):
        tvs._check_pack(pathlib.Path("motion_graphics.json"), data)


def test_a_pack_written_before_the_optional_fields_still_loads():
    data = _valid()
    data["routing"] = {k: data["routing"][k] for k in ("best_for", "avoid_for", "signals", "cannot_show")}
    data.pop("script", None)
    tvs._check_pack(pathlib.Path("motion_graphics.json"), data)


def test_every_style_says_how_it_shows_the_opening_the_turn_and_the_payoff():
    # The scene author reads these to put a change on each turn and re-opening
    # and the strongest picture on the payoff; a style without them leaves
    # the beats with nothing on screen.
    for sid, pack in tvs.PACKS.items():
        assert set(pack["picture"]) == set(tvs.PICTURE_KEYS), sid
        view = tvs.agent_view(sid)["picture"]
        assert view == pack["picture"] and view is not pack["picture"], sid
    assert tvs.agent_view("freestyle")["picture"] == tvs.FREESTYLE_PICTURE
    assert tvs.agent_view("")["picture"] == tvs.FREESTYLE_PICTURE
    assert tvs.agent_view("freestyle", "scenes")["picture"] == tvs.SCENES_PICTURE


def test_a_style_with_its_own_ending_says_so():
    # The user's decision: Case File Story ends on its choice card; every
    # other style holds on the payoff.
    assert "choice card" in tvs.PACKS["case_file_story"]["picture"]["ending"]
    assert "No closing card" in tvs.SCENES_PICTURE["ending"]


def test_the_agent_view_carries_the_style_script_guidance():
    assert "code" in tvs.agent_view("code_scenes")["script"]
    assert tvs.agent_view("motion_graphics")["script"] == ""
    assert tvs.agent_view("freestyle")["script"] == tvs.FREESTYLE_SCRIPT
    assert tvs.agent_view("freestyle", "scenes")["script"] == ""


# ── main styles and insert styles (TMDEV-224) ────────────────────────────────

def test_the_insert_styles_are_the_insert_only_styles_and_the_rest_are_main():
    # The user's decision (TMDEV-223): these are only ever scenes inside another
    # style's video, never a whole video.
    assert set(tvs.INSERT_STYLES) == {"code_scenes", "format_packs"}
    assert tvs.MAIN_STYLES == ("freestyle",) + tuple(s for s in tvs.PACKS if s not in tvs.INSERT_STYLES)
    assert set(tvs.INSERT_STYLES) <= set(tvs.VISUAL_STYLES)


def test_every_main_style_hosts_inserts_except_the_3d_worlds():
    hosts = {sid: tvs.hosts_inserts(sid)["host"] for sid in tvs.MAIN_PACKS}
    assert {sid for sid, host in hosts.items() if not host} == set(tvs.WORLD_STYLES)
    assert tvs.hosts_inserts("freestyle") == {"host": False}
    assert tvs.hosts_inserts("") == {"host": False}
    assert tvs.hosts_inserts("freestyle", "scenes") == tvs.SCENES_INSERTS
    assert tvs.hosts_inserts("", "scenes") == tvs.SCENES_INSERTS
    # a pick only matters to a video with no style: a chosen pack answers for itself
    assert tvs.hosts_inserts("cartoon_3d", "scenes") == {"host": False}
    assert tvs.hosts_inserts("bean_explainer", "scenes") == tvs.PACKS["bean_explainer"]["inserts"]
    assert tvs.hosts_inserts("code_scenes") == {"host": False}  # an insert style is never a video's own style
    for sid, p in tvs.MAIN_PACKS.items():
        if p["inserts"]["host"]:
            assert p["inserts"]["transition"] in tinserts.TRANSITIONS, sid
    assert all(tvs.PACKS[sid]["messages"]["inserts"] for sid in tvs.WORLD_STYLES)


def test_an_insert_style_is_refused_as_a_video_style_with_a_reason():
    assert "insert style" in tvs.insert_style_error("code_scenes")
    assert "Format Packs" in tvs.insert_style_error(" format_packs ")
    assert tvs.insert_style_error("bean_explainer") == ""
    assert tvs.insert_style_error("freestyle") == ""


def test_the_public_list_and_the_agent_view_carry_the_role():
    rows = {r["id"]: r for r in tvs.public_list(True, "working")}
    assert rows["code_scenes"]["role"] == "insert"
    assert rows["bean_explainer"]["role"] == "main" and rows["bean_explainer"]["inserts"]["host"] is True
    assert rows["cartoon_3d"]["inserts"] == {"host": False}
    assert rows["freestyle"]["role"] == "main" and rows["freestyle"]["inserts"] == {"host": False}
    view = tvs.agent_view("bean_explainer")
    assert view["role"] == "main" and view["inserts"] == {"host": True, "transition": "wipe"}
    assert tvs.agent_view("freestyle")["inserts"] == {"host": False}
    assert tvs.agent_view("freestyle", "scenes")["inserts"] == tvs.SCENES_INSERTS


def _insert_pack(**over):
    data = json.loads((tvs.PACKS_DIR / "code_scenes.json").read_text())
    data.update(over)
    return data


@pytest.mark.parametrize("make, fragment", [
    (lambda: _valid(role="side"), "role must be one of"),
    (lambda: {k: v for k, v in _valid().items() if k != "inserts"}, "inserts: {host"),
    (lambda: _valid(inserts={"host": True}), "inserts.transition"),
    (lambda: _valid(inserts={"host": True, "transition": "spin"}), "inserts.transition"),
    (lambda: _valid(inserts={"host": False, "transition": "cut"}), "only the key host"),
    (lambda: _valid(inserts={"host": False}), "messages.inserts"),
    (lambda: _valid(inserts={"host": True, "transition": "cut", "extra": 1}), "inserts.transition"),
    (lambda: _valid(inserts={"host": False, "exclude": ["code_scenes"]}), "only the key host"),
    (lambda: _valid(inserts={"host": True, "transition": "cut", "exclude": "code_scenes"}), "inserts.exclude"),
    (lambda: _valid(inserts={"host": True, "transition": "cut", "exclude": ["code_scenes", "code_scenes"]}),
     "inserts.exclude"),
    (lambda: _valid(inserts={"host": True, "transition": "cut", "exclude": [""]}), "inserts.exclude"),
    (lambda: _valid(id="motion_graphics", inserts={"host": True, "transition": "cut", "exclude": ["motion_graphics"]}),
     "inserts.exclude"),
    (lambda: _valid(insert={"max_seconds": 8}), 'no "insert" block'),
    (lambda: _insert_pack(inserts={"host": True, "transition": "cut"}), 'no "inserts" block'),
    (lambda: _insert_pack(insert={"max_seconds": 8}), "insert: {max_seconds"),
    (lambda: _insert_pack(insert={"max_seconds": 20, "palettes": ["dark"], "props_key": "x", "component": "X", "block": [200, 1300], "review": "r"}),
     "insert.max_seconds"),
    (lambda: _insert_pack(insert={"max_seconds": 8, "palettes": ["blue"], "props_key": "x", "component": "X", "block": [200, 1300], "review": "r"}),
     "insert.palettes"),
    (lambda: _insert_pack(insert={"max_seconds": 8, "palettes": ["dark"], "props_key": "", "component": "X", "block": [200, 1300], "review": "r"}),
     "insert.props_key"),
    (lambda: _insert_pack(insert={"max_seconds": 8, "palettes": ["dark"], "props_key": "x", "component": " ", "block": [200, 1300], "review": "r"}),
     "insert.component"),
    (lambda: _insert_pack(insert={"max_seconds": 8, "palettes": ["dark"], "props_key": "x", "component": "X", "review": "r"}),
     "insert: {max_seconds"),
    (lambda: _insert_pack(insert={"max_seconds": 8, "palettes": ["dark"], "props_key": "x", "component": "X",
                                  "block": [1300, 200], "review": "r"}), "insert.block"),
    (lambda: _insert_pack(insert={"max_seconds": 8, "palettes": ["dark"], "props_key": "x", "component": "X",
                                  "block": [0.1, 0.6], "review": "r"}), "insert.block"),
    (lambda: _insert_pack(insert={"max_seconds": 8, "palettes": ["dark"], "props_key": "x", "component": "X",
                                  "block": [200, 2000], "review": "r"}), "insert.block"),
])
def test_a_malformed_role_block_is_refused(make, fragment):
    data = make()
    name = "code_scenes.json" if data.get("id") == "code_scenes" else "motion_graphics.json"
    with pytest.raises(tvs.PackError, match=fragment.replace(".", r"\.")):
        tvs._check_pack(pathlib.Path(name), data)


# ── what the dashboard's picker shows (TMDEV-226) ─────────────────────────────

PREVIEW_DIR = REPO_ROOT / "dashboard" / "public" / "style-previews"
# The previews ship inside the dashboard image, so their size is part of every
# install's download. Each loop is a ~6 s, 540x960, silent H.264 clip; the
# folder budget leaves room for the 2.3.x round's new styles. Raise it only on
# purpose: scripts/make_style_preview.py re-encodes a clip that comes out over.
PREVIEW_MAX_BYTES = 400 * 1024
POSTER_MAX_BYTES = 40 * 1024
FOLDER_MAX_BYTES = 12 * 1024 * 1024


def test_the_picker_fields_come_from_the_packs():
    rows = {r["id"]: r for r in tvs.public_list(openai_key_set=True, gpu_status="working")}
    assert rows["freestyle"]["dimension"] is None and rows["freestyle"]["preview"] is None
    assert rows["freestyle"]["tagline"] == tvs.FREESTYLE_TAGLINE
    assert rows["cartoon_3d"]["dimension"] == "3d"
    for sid, p in tvs.PACKS.items():
        assert rows[sid]["dimension"] == p["dimension"]
        assert rows[sid]["preview"] == p["preview"]
        assert rows[sid]["tagline"] == p["tagline"]
    # the GPU tag reads needs.gpu, which only Cartoon 3D sets today
    assert [sid for sid, r in rows.items() if r["needs"]["gpu"]] == ["cartoon_3d"]


@pytest.mark.parametrize("sid", list(tvs.PACKS))
def test_every_pack_ships_its_preview_within_budget(sid):
    stem = tvs.PACKS[sid]["preview"]
    clip, poster = PREVIEW_DIR / f"{stem}.mp4", PREVIEW_DIR / f"{stem}.webp"
    assert clip.is_file(), f"{clip} is missing: make it with scripts/make_style_preview.py"
    assert poster.is_file(), f"{poster} is missing: make it with scripts/make_style_preview.py"
    assert clip.stat().st_size <= PREVIEW_MAX_BYTES, f"{clip.name} is over {PREVIEW_MAX_BYTES} bytes"
    assert poster.stat().st_size <= POSTER_MAX_BYTES, f"{poster.name} is over {POSTER_MAX_BYTES} bytes"


def test_the_preview_folder_stays_within_budget():
    total = sum(f.stat().st_size for f in PREVIEW_DIR.iterdir() if f.is_file())
    assert total <= FOLDER_MAX_BYTES, f"style previews total {total} bytes, over {FOLDER_MAX_BYTES}"
    stems = {f.stem for f in PREVIEW_DIR.iterdir() if f.suffix in (".mp4", ".webp")}
    for stem in stems:
        assert (PREVIEW_DIR / f"{stem}.mp4").is_file() and (PREVIEW_DIR / f"{stem}.webp").is_file(), stem


# ── Photo Explainer (TMDEV-225) ─────────────────────────────────────────────

def test_motion_graphics_is_labelled_photo_explainer_and_yields_close_calls():
    p = tvs.pack("motion_graphics")
    assert p["label"] == "Photo Explainer"  # the stored id is unchanged
    assert p["routing"]["yields_ties"] is True
    # A diagram is no picture duty of this style: nothing asks it to build one.
    assert "diagram" not in " ".join(p["picture"].values()).lower()
    others = [sid for sid, q in tvs.MAIN_PACKS.items() if q["routing"].get("yields_ties")]
    assert others == ["motion_graphics"]


def test_yields_ties_is_checked_when_present():
    data = _valid()
    data["routing"] = {**data["routing"], "yields_ties": "yes"}
    with pytest.raises(tvs.PackError, match=r"routing\.yields_ties"):
        tvs._check_pack(pathlib.Path("motion_graphics.json"), data)


def test_midcentury_howto():
    p = tvs.pack("midcentury_howto")
    assert p["renderer"] == "dom" and p["canvas"] == "light" and p["dimension"] == "2d"
    assert p["authoring_skill"] == "tubematic-midcentury-howto"
    assert p["experimental"] is True and p["order"] == 160 and p["role"] == "main"
    assert p["inserts"] == {"host": True, "transition": "wipe"}
    # its presenter and objects are drawn in code: no generated characters or line art, no keys, no GPU
    assert tvs.figures_allowed("midcentury_howto") is True
    assert tvs.line_art_allowed("midcentury_howto") is False
    assert tvs.characters_allowed("midcentury_howto") is False
    assert tvs.needs_openai_key("midcentury_howto") is False and tvs.needs_gpu("midcentury_howto") is False
    assert p["routing"]["images"] == 0
    assert p["captions"]["background"] == "label"
    # its presenter holds the stage a mascot would take: no mascot (user, 2026-11-12)
    assert p["mascot"] is False and "presenter" in p["messages"]["mascot"]
    rows = {r["id"]: r for r in tvs.public_list(openai_key_set=False, gpu_status="not_configured")}
    assert rows["midcentury_howto"]["mascot"] is False and rows["midcentury_howto"]["available"] is True
    # the script names the steps by number, so each gets its own medallion
    assert "opened by its number" in p["script"] and "never invent a menu" in p["script"]


def test_puppet_history():
    p = tvs.pack("puppet_history")
    assert p["renderer"] == "dom" and p["canvas"] == "light" and p["dimension"] == "2d"
    assert p["authoring_skill"] == "tubematic-puppet-history"
    assert p["experimental"] is True and p["order"] == 150 and p["role"] == "main"
    assert p["inserts"] == {"host": True, "transition": "cut"}
    assert tvs.figures_allowed("puppet_history") is True
    assert tvs.line_art_allowed("puppet_history") is False and tvs.characters_allowed("puppet_history") is False
    assert tvs.needs_openai_key("puppet_history") is False and tvs.needs_gpu("puppet_history") is False
    assert p["routing"]["images"] == 0 and p["captions"]["background"] == "outline"
    # its cast is house puppets; a mascot would be one character too many (user, 2026-11-12)
    assert p["mascot"] is False and "puppets" in p["messages"]["mascot"]
    # real people only as the house puppet with a name plate; never living; no tragedy for laughs (user, 2026-11-12)
    avoid = " ".join(p["routing"]["avoid_for"])
    assert "living person" in avoid and "tragedy" in avoid
    assert "never a living person" in p["script"] and "Never play a tragedy for laughs" in p["script"]
    # maps show today's countries, and the agent names a historical region by them
    assert "today's countries" in p["routing"]["cannot_show"] and "today's countries" in p["script"]


# ── Freestyle replaces Auto (TMDEV-270) ──────────────────────────────────────

@pytest.mark.parametrize("sent, stored", [
    ("auto", "freestyle"), (" Auto ", "freestyle"), ("AUTO", "freestyle"), ("freestyle", "freestyle"),
    ("bean_explainer", "bean_explainer"), ("cartoon_3d", "cartoon_3d"), ("", ""), (" bean_explainer ", "bean_explainer"),
])
def test_normalize_reads_the_old_auto_as_freestyle_and_leaves_other_ids(sent, stored):
    assert tvs.normalize(sent) == stored


@pytest.mark.parametrize("value", [None, 7, ["auto"], {"a": 1}])
def test_normalize_returns_a_non_string_as_it_is(value):
    assert tvs.normalize(value) is value


@pytest.mark.parametrize("style, pick, freestyle, mixed", [
    ("freestyle", "", True, False),
    ("", "", True, False),          # a blank style counts as Freestyle
    (None, "", True, False),
    ("freestyle", None, True, False),
    (" freestyle ", " ", True, False),
    ("freestyle", "scenes", False, True),
    ("", "scenes", False, True),
    (" freestyle ", " scenes ", False, True),
    ("freestyle", "bean_explainer", True, False),   # only "scenes" is the mixed-scenes mark
    ("bean_explainer", "", False, False),
    ("bean_explainer", "scenes", False, False),     # a pack a person chose is neither
    ("cartoon_3d", "cartoon_3d", False, False),
])
def test_is_freestyle_and_is_mixed_scenes_truth_table(style, pick, freestyle, mixed):
    assert tvs.is_freestyle(style, pick) is freestyle
    assert tvs.is_mixed_scenes(style, pick) is mixed


def test_the_default_style_is_freestyle():
    assert tvs.DEFAULT_VISUAL_STYLE == tvs.FREESTYLE == "freestyle"
    assert tvs.MAIN_STYLES[0] == tvs.VISUAL_STYLES[0] == "freestyle"
    assert not hasattr(tvs, "AUTO") and not hasattr(tvs, "is_free_drawing")


def test_the_agent_view_of_freestyle():
    view = tvs.agent_view("freestyle")
    assert (view["id"], view["label"], view["authoring_skill"]) == ("freestyle", "Freestyle", "tubematic-freestyle")
    assert view["inserts"] == {"host": False}
    assert view["script"] == tvs.FREESTYLE_SCRIPT and view["picture"] == tvs.FREESTYLE_PICTURE
    assert (view["kind"], view["scope"], view["renderer"], view["canvas"]) == ("free", "broad", None, None)
    assert tvs.agent_view("")["id"] == "freestyle" and tvs.agent_view("")["inserts"] == {"host": False}


def test_the_agent_view_of_a_freestyle_video_marked_mixed_scenes():
    view = tvs.agent_view("freestyle", "scenes")
    assert (view["id"], view["label"], view["authoring_skill"]) == ("freestyle", "Mixed scenes", "tubematic-scene-config")
    assert view["inserts"] == tvs.SCENES_INSERTS and view["script"] == ""
    assert view["picture"] == tvs.SCENES_PICTURE


def test_hosted_insert_styles_follow_the_style_pick():
    assert tvs.hosted_insert_styles("freestyle") == ()
    assert tvs.hosted_insert_styles("") == ()
    assert tvs.hosted_insert_styles("freestyle", "scenes") == tvs.INSERT_STYLES
    assert tvs.hosted_insert_styles("bean_explainer", "") == tvs.INSERT_STYLES


def test_freestyle_hosts_no_insert_candidates_and_mixed_scenes_hosts_them_all():
    assert tvs.insert_candidates(True, "working", "freestyle") == []
    assert tvs.insert_candidates(True, "working", "freestyle", "") == []
    rows = tvs.insert_candidates(True, "working", "freestyle", "scenes")
    assert [r["id"] for r in rows] == list(tvs.INSERT_PACKS)


def test_every_insert_pack_is_an_insert_candidate_in_pack_order_with_its_routing():
    rows = tvs.insert_candidates(True, "working", "bean_explainer")
    assert [r["id"] for r in rows] == list(tvs.INSERT_PACKS)
    for r in rows:
        for key in ("best_for", "avoid_for", "signals", "moods"):
            assert key in r["routing"], (r["id"], key)
        assert r["max_seconds"] == tvs.PACKS[r["id"]]["insert"]["max_seconds"]
        assert r["authoring_skill"] and r["available"]


def test_a_main_style_only_gets_the_insert_candidates_it_hosts():
    assert [r["id"] for r in tvs.insert_candidates(True, "working", "code_walkthrough")] == ["format_packs"]
    assert [r["id"] for r in tvs.insert_candidates(True, "working", "bean_explainer")] == list(tvs.INSERT_PACKS)


def test_a_main_style_that_hosts_no_inserts_gets_no_insert_candidates():
    """get_video would otherwise offer inserts that choose_inserts refuses."""
    host_false = [sid for sid, p in tvs.MAIN_PACKS.items() if not p["inserts"]["host"]]
    assert host_false
    for sid in host_false:
        assert tvs.hosted_insert_styles(sid) == ()
        assert tvs.insert_candidates(True, "working", sid) == []


def test_an_insert_candidate_never_shares_state_with_the_packs():
    rows = tvs.insert_candidates(True, "working", "bean_explainer")
    rows[0]["routing"]["best_for"].append("mutated")
    again = tvs.insert_candidates(True, "working", "bean_explainer")
    assert "mutated" not in again[0]["routing"]["best_for"]
    assert "mutated" not in tvs.PACKS[again[0]["id"]]["routing"]["best_for"]


def test_the_public_list_starts_with_freestyle_which_hosts_no_inserts():
    row = tvs.public_list(True, "working")[0]
    assert (row["id"], row["label"], row["inserts"]) == ("freestyle", "Freestyle", {"host": False})
    assert row["role"] == "main" and row["available"] is True and row["tagline"] == tvs.FREESTYLE_TAGLINE
    assert [r["id"] for r in tvs.public_list(False, "unknown")].count("freestyle") == 1


def test_route_label():
    assert tvs.route_label("freestyle") == "Freestyle" and tvs.route_label("scenes") == "Mixed scenes"
    assert tvs.route_label("code_scenes") == "Code Scenes"
    assert tvs.route_label("not_a_style") == "not_a_style"


def test_a_removed_style_reads_by_its_name_and_says_it_is_removed():
    # A published video keeps the style a release removed, so the label is still shown.
    assert tvs.route_label("comic_panels") == "Comic Panels (removed)"
    assert tvs.route_label("stick") == "Stick Explainer (removed)"


def test_the_removed_styles_are_the_ones_the_migrations_removed_and_none_has_a_pack():
    import importlib.util
    migrations = pathlib.Path(tvs.__file__).parent / "migrations"
    removed = {"stick": "Stick Explainer"}  # 0034 removes one style and names it in its text only
    for name in ("0032_retired_styles.py", "0035_remove_still_styles.py"):
        spec = importlib.util.spec_from_file_location(name[:-3], migrations / name)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        removed.update(mod._LABELS)
    assert tvs.REMOVED_STYLE_LABELS == removed
    assert "Stick Explainer" in (migrations / "0034_remove_stick.py").read_text()
    assert not [sid for sid in tvs.REMOVED_STYLE_LABELS if tvs.pack(sid) or sid in tvs.PACKS]


@pytest.mark.parametrize("idea, fragment", [
    (None, "idea must be"),
    ("an idea", "idea must be"),
    ({"opening": "a", "middle": "b"}, "idea must be"),
    ({"opening": "a", "middle": "b", "payoff": "c", "extra": "d"}, "idea must be"),
    ({"opening": "a", "middle": " ", "payoff": "c"}, "idea must be"),
    ({"opening": "a", "middle": 3, "payoff": "c"}, "idea must be"),
    ({"opening": "a", "middle": "b", "payoff": "x" * 241}, "idea.payoff is longer than 240"),
    ({"opening": "x " * 130, "middle": "b", "payoff": "c"}, "idea.opening is longer than 240"),
])
def test_idea_errors_refuse_a_bad_idea(idea, fragment):
    assert fragment in tvs.idea_errors(idea)


def test_idea_errors_accept_a_good_idea_at_the_limit():
    assert tvs.idea_errors({"opening": "a", "middle": "b" * 240, "payoff": "c"}) == ""
    # whitespace is collapsed before the length counts
    assert tvs.idea_errors({"opening": "a" + " " * 300 + "b", "middle": "b", "payoff": "c"}) == ""
    assert tvs.idea_errors({"opening": "a   \n  b", "middle": "b", "payoff": "c"}) == ""


GOOD_IDEA = {"opening": "A  kettle\nboils.", "middle": "Steam lifts the lid.", "payoff": "The lid flies off."}


def test_dump_idea_and_parse_idea_round_trip_with_collapsed_whitespace():
    raw = tvs.dump_idea(GOOD_IDEA)
    assert json.loads(raw) == {"opening": "A kettle boils.", "middle": "Steam lifts the lid.",
                               "payoff": "The lid flies off."}
    assert tvs.parse_idea(raw) == json.loads(raw)
    assert list(tvs.parse_idea(raw)) == ["opening", "middle", "payoff"]


@pytest.mark.parametrize("raw", [
    "", "   ", None, "{not json", "[]", '"text"', "null", 5,
    '{"opening": "a", "middle": "b"}',                       # a key missing
    '{"opening": "a", "middle": "b", "payoff": "  "}',       # a blank value
    '{"opening": "a", "middle": "b", "payoff": 3}',
])
def test_parse_idea_returns_none_when_there_is_no_readable_idea(raw):
    assert tvs.parse_idea(raw) is None


def test_parse_idea_drops_keys_it_does_not_know():
    raw = json.dumps({"opening": "a", "middle": "b", "payoff": "c", "x": "y"})
    assert tvs.parse_idea(raw) == {"opening": "a", "middle": "b", "payoff": "c"}


def test_idea_comment_names_the_three_pictures_in_order():
    assert tvs.idea_comment(GOOD_IDEA) == (
        "The idea for this video. Opening: A kettle boils. Middle: Steam lifts the lid. Payoff: The lid flies off.")
    assert "Payoff: A b." in tvs.idea_comment({**GOOD_IDEA, "payoff": "A \n  b."})


# TOPIC_RESET_SET and style_change_clears_pick are SQL; run them on a real table.
def _styled_db():
    import sqlite3
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE videos (id TEXT, visual_style TEXT, style_pick TEXT, style_runner_up TEXT, "
                "style_reason TEXT, idea TEXT, resolved_renderer TEXT, resolved_visual_style TEXT, "
                "insert_styles TEXT, insert_reason TEXT, status TEXT)")
    rows = [
        ("freestyle", "freestyle", "", "", "", '{"opening":"a"}', "dom", "dark", "[]", "why"),
        ("blank", "", "", "", "", "idea", "cartoon_3d", "light", "", ""),
        ("pack", "bean_explainer", "", "", "", "", "dom", "light", '["code_scenes"]', "helps"),
        ("legacy_pick", "bean_explainer", "bean_explainer", "night_signal", "because", "", "dom", "light", "[]", "x"),
        ("mixed", "freestyle", "scenes", "", "", "", "dom", "dark", "", ""),
        ("insert", "code_scenes", "", "", "", "", "dom", "dark", "", ""),
    ]
    con.executemany("INSERT INTO videos VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'SCRIPT_READY')", rows)
    # every row has the Allow 3D switch on and a 3D scene drawn, so a reset shows which of the two it keeps
    con.execute("ALTER TABLE videos ADD COLUMN allow_3d INTEGER DEFAULT 1")
    con.execute("ALTER TABLE videos ADD COLUMN drawn_in_3d INTEGER DEFAULT 1")
    return con


COLS = "visual_style, style_pick, style_runner_up, style_reason, idea, resolved_renderer, resolved_visual_style, " \
       "insert_styles, insert_reason"


def _row(con, vid):
    return con.execute(f"SELECT {COLS} FROM videos WHERE id = ?", (vid,)).fetchone()


def test_topic_reset_set_clears_a_freestyle_videos_idea_and_recorded_canvas():
    con = _styled_db()
    con.execute(f"UPDATE videos SET {tvs.TOPIC_RESET_SET}")
    for vid in ("freestyle", "blank"):
        assert _row(con, vid)[1:] == ("",) * 8, vid
    assert _row(con, "freestyle")[0] == "freestyle"


def test_topic_reset_set_keeps_a_style_a_person_chose():
    con = _styled_db()
    con.execute(f"UPDATE videos SET {tvs.TOPIC_RESET_SET}")
    # the renderer and canvas of a pack are the pack's own, so they stay; the pick, idea and insert decision go
    assert _row(con, "pack") == ("bean_explainer", "", "", "", "", "dom", "light", "", "")


def test_topic_reset_set_turns_a_legacy_pick_row_into_freestyle():
    con = _styled_db()
    con.execute(f"UPDATE videos SET {tvs.TOPIC_RESET_SET}")
    assert _row(con, "legacy_pick") == ("freestyle", "", "", "", "", "", "", "", "")
    assert _row(con, "mixed") == ("freestyle", "", "", "", "", "", "", "", "")


def test_topic_reset_set_sends_an_insert_style_video_to_freestyle():
    con = _styled_db()
    con.execute(f"UPDATE videos SET {tvs.TOPIC_RESET_SET}")
    assert _row(con, "insert") == ("freestyle", "", "", "", "", "", "", "", "")


def test_style_change_clears_pick_clears_idea_and_the_scene_choices_on_a_changed_value():
    con = _styled_db()
    sql, params = tvs.style_change_clears_pick("bean_explainer")
    con.execute(f"UPDATE videos SET {sql} WHERE id IN ('freestyle', 'legacy_pick')", params)
    # Freestyle -> a pack: the idea, the renderer and the canvas recorded for the old scenes are dropped
    assert _row(con, "freestyle") == ("freestyle", "", "", "", "", "", "", "[]", "why")
    # the same value sent again keeps everything
    assert _row(con, "legacy_pick") == ("bean_explainer", "bean_explainer", "night_signal", "because", "",
                                        "dom", "light", "[]", "x")


def test_style_change_clears_pick_keeps_the_idea_when_the_value_is_the_same():
    con = _styled_db()
    sql, params = tvs.style_change_clears_pick("freestyle")
    con.execute(f"UPDATE videos SET {sql} WHERE id = 'freestyle'", params)
    assert _row(con, "freestyle") == ("freestyle", "", "", "", '{"opening":"a"}', "dom", "dark", "[]", "why")


def test_topic_reset_set_forgets_the_3d_scenes_and_keeps_the_persons_switch():
    con = _styled_db()
    con.execute(f"UPDATE videos SET {tvs.TOPIC_RESET_SET}")
    assert set(con.execute("SELECT allow_3d, drawn_in_3d FROM videos")) == {(1, 0)}


# Freestyle's Allow 3D switch (TMDEV-272)

@pytest.mark.parametrize("status, message", [
    ("working", ""),
    ("unknown", tvs.ALLOW_3D_GPU_UNKNOWN),
    ("not_usable", tvs.ALLOW_3D_NEEDS_GPU),
    ("not_configured", tvs.ALLOW_3D_NEEDS_GPU),
])
def test_allow_3d_can_be_turned_on_only_while_a_gpu_is_working(status, message):
    assert tvs.allow_3d_gpu_error(status) == message


def test_the_two_gpu_refusals_say_what_to_do():
    assert "onboard.py --step gpu" in tvs.ALLOW_3D_NEEDS_GPU and "Test GPU" in tvs.ALLOW_3D_GPU_UNKNOWN


@pytest.mark.parametrize("raw, value", [(None, None), (True, 1), (False, 0), (1, 1), (0, 0)])
def test_allow_3d_arg_reads_a_boolean_and_none_as_not_sent(raw, value):
    assert tvs.allow_3d_arg(raw) == (value, None)


@pytest.mark.parametrize("raw", ["true", "on", 2, [], {}, 1.5])
def test_allow_3d_arg_refuses_anything_else(raw):
    assert tvs.allow_3d_arg(raw) == (None, "allow_3d must be true or false")


def test_three_d_is_only_for_a_freestyle_video():
    assert tvs.three_d("cartoon_3d", "", 1, 0, "working") is None
    assert tvs.three_d("bean_explainer", "", 1, 0, "working") is None
    # a mixed-scenes video from before 3.0 is not a Freestyle one
    assert tvs.three_d("freestyle", "scenes", 1, 0, "working") is None
    assert tvs.three_d("", "", 0, 0, "working")["allowed"] is False


def test_three_d_is_allowed_with_the_switch_on_and_a_working_gpu():
    assert tvs.three_d("freestyle", "", 1, 0, "working") == {"allowed": True, "switch": True, "drawn": False,
                                                             "reason": ""}


def test_three_d_is_refused_with_the_switch_off_whatever_the_gpu():
    for status in ("working", "unknown", "not_usable", "not_configured"):
        assert tvs.three_d("freestyle", "", 0, 0, status) == {"allowed": False, "switch": False, "drawn": False,
                                                              "reason": tvs.ALLOW_3D_OFF}


@pytest.mark.parametrize("status", ["unknown", "not_usable", "not_configured"])
def test_a_gpu_gone_since_the_switch_was_turned_on_means_2d_for_a_video_not_drawn_yet(status):
    view = tvs.three_d("freestyle", "", 1, 0, status)
    assert view == {"allowed": False, "switch": True, "drawn": False, "reason": tvs.ALLOW_3D_GPU_GONE}
    assert "not waiting" in view["reason"]


@pytest.mark.parametrize("status", ["working", "unknown", "not_usable", "not_configured"])
def test_a_video_already_drawn_in_3d_keeps_its_3d_scenes_when_the_gpu_goes(status):
    assert tvs.three_d("freestyle", "", 1, 1, status) == {"allowed": True, "switch": True, "drawn": True,
                                                          "reason": ""}


@pytest.mark.parametrize("status, available, reason", [
    ("working", True, ""), ("unknown", False, "GPU not tested yet"),
    ("not_usable", False, "needs a working GPU"), ("not_configured", False, "needs a working GPU"),
])
def test_only_the_freestyle_row_of_the_public_list_carries_the_switch(status, available, reason):
    rows = tvs.public_list(False, status)
    assert rows[0]["id"] == "freestyle"
    assert rows[0]["allow_3d"] == {"available": available, "unavailable_reason": reason}
    # Freestyle itself stays available: only its switch needs the GPU
    assert rows[0]["available"] is True and rows[0]["needs"]["gpu"] is False
    assert not any("allow_3d" in r for r in rows[1:])
