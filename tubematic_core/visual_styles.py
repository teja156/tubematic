"""Visual styles: the list and each style's rules, read from one data file per style.

A style pack is a JSON file in `style_packs/`, named for the style's id. It
says what the style is called, which renderer draws it, whether it fixes the
canvas, what the agent may put in it, what the install needs to produce it,
which skill authors it, and what it suits. The
MCP server and the API import this module; the dashboard reads the same data
through GET /visual-styles. That replaces the hand-kept copies of the style
list and its gates that each of those used to carry.

"freestyle" is not a pack. It is the absence of a style (TMDEV-270): the agent
looks at no pack, draws every scene for the video itself and settles the canvas.
A pack applies only when a person chose it, and then it applies to the whole
video.

A video's visual_style is a PERMISSION SET for the scene styles, not a look.
It says which vocabularies the agent may draw from, and which canvas the video
is painted on; the per-beat treatment is still derived from each beat's
subject. Styles whose pack names another authoring skill (Cartoon 3D, System
Flow) replace the scene system with their own, so for them the pack is the
whole description.

The canvas is the one property that cannot vary between the scenes of one
video: alternating light and dark frames flashes, and a viewer reads that as a
broken render rather than a style. It is a single top-level key in
scene-config.json, and the renderer paints it under every scene. The figure
vocabulary is not tied to it: a stick figure is black on light and white on
dark, same geometry either way.

Free of Flask and of I/O beyond reading the packs once at import. A malformed
pack raises at import, so a bad file stops the process at start-up rather than
at the first video that uses it.
"""
import json
import pathlib
import re

from . import inserts as tinserts
from . import sound as tsound

PACKS_DIR = pathlib.Path(__file__).resolve().parent / "style_packs"

# No style: the agent draws the video freely (TMDEV-270). It replaced "auto",
# which picked a pack for the video or drew it freely.
FREESTYLE = "freestyle"
FREESTYLE_LABEL = "Freestyle"
DEFAULT_VISUAL_STYLE = FREESTYLE
# What every version before 3.0 called the default. Migration 0036 rewrote the
# stored ones; a caller that still sends it gets Freestyle (normalize).
LEGACY_AUTO = "auto"


def normalize(visual_style):
    """A style id as it was sent, with "auto" read as Freestyle. Anything that
    is not a string is returned as it is, for the caller's own check."""
    if not isinstance(visual_style, str):
        return visual_style
    sid = visual_style.strip()
    return FREESTYLE if sid.lower() == LEGACY_AUTO else sid

# Keep in sync: renderer/remotion/src/CompositionBuilder.tsx's Canvas.
VALID_CANVASES = ("dark", "light")
DEFAULT_CANVAS = "dark"

# What videos.resolved_visual_style holds: the canvas the agent settled on for
# a video with no pack, and nothing else. Named for the column; what it stores
# is a canvas, because the canvas is the only thing that must stay fixed for
# the life of such a video.
RESOLVED_VISUAL_STYLES = VALID_CANVASES

# What videos.resolved_renderer holds: which renderer a video with no pack
# settled on, written once by the agent before any scene is authored. The renderer is the one thing
# a revision round must not flip, since flipping it discards every scene.
RENDERERS = ("dom", "cartoon_3d")

_ALLOWS = ("figures", "line_art", "generated_characters")
_NEEDS = ("openai_key", "gpu")
_NEED_MESSAGES = {"openai_key": ("openai_key",), "gpu": ("gpu", "gpu_unknown")}
_ROUTING = ("best_for", "avoid_for", "signals")
# How a style shows the script's beats on screen (TMDEV-215): what frame 0 is,
# what a turn or a re-opening looks like, what the payoff gets, how it ends.
# The scene author reads it from get_video's style.picture.
PICTURE_KEYS = ("opening", "turn", "payoff", "ending")

# What a pack is for (TMDEV-224). A "main" style carries a whole video: its
# opening, payoff and ending. An "insert" style is never a video's style: it
# draws short insert scenes inside a main style's video, where the narration
# reaches what it shows best. A video still holding an insert style as its
# visual_style (one voiced before 2.3.0) finishes on the old whole-video path.
ROLES = ("main", "insert")

# What videos.style_pick holds on a video from before 3.0 that the old Auto left
# to the mixed scene system. Nothing writes it any more; the videos that hold it
# are still drawn, revised and labelled as what they are.
SCENES = "scenes"
SCENES_LABEL = "Mixed scenes"

# The built-in styles a release removed, by id. Their packs are gone, and a finished
# video still names one on its row (the removals leave published videos as they are),
# so its name is kept here for display. Add a style in the change that removes it.
# Keep in sync with dashboard/lib/visualStyles.ts REMOVED_STYLE_LABELS.
REMOVED_STYLE_LABELS = {
    "system_flow": "System Flow", "terminal_doc": "Terminal Doc", "whiteboard": "Whiteboard",
    "stick": "Stick Explainer",
    "process_cast": "Process Cast", "comic_panels": "Comic Panels", "archive_engraving": "Archive and Engraving",
}

# How a mixed-scenes video hosts inserts, as a main pack's `inserts` block. A Freestyle video hosts none:
# an insert is a style's scene, and Freestyle looks at no style.
SCENES_INSERTS = {"host": True, "transition": "dip"}


# The picture duties of a mixed-scenes video.
SCENES_PICTURE = {
    "opening": ("Scene 1 shows the subject of the first sentence from frame 0, already moving: a "
                "diagram already building, a photograph already pushing in, a figure mid-action. "
                "Never a title card, a blank or black frame, or an abstract gradient."),
    "turn": ("A new scene starts on the first word of a turn or a re-opening, and its picture is "
             "visibly different from the scene before (a new image, the diagram's next state, a new "
             "place). Never merge that segment into the scene before it."),
    "payoff": ("The payoff scene gets the video's strongest picture: the hero image, the largest "
               "element, the diagram fully built."),
    "ending": ("Hold on the payoff picture to the last frame. No closing card, logo, recap or "
               "sign-off after it."),
}


# The same for Freestyle: the idea is the plan, so these say only what a viewer needs.
FREESTYLE_PICTURE = {
    "opening": ("Frame 0 is the idea's opening picture, already happening: large, about the first sentence, and changing "
                "before 3 seconds. Never a title card, an empty frame or a slow fade in."),
    "turn": ("On the first word of a turn or a re-opening the picture changes so that a viewer with the sound off notices: "
             "a cut, a new state of the same picture, a camera move to somewhere new."),
    "payoff": "The idea's payoff picture, the one a viewer would describe to a friend. Everything before it leads to it.",
    "ending": "Hold on the payoff picture to the last frame. No closing card, logo, recap or sign-off after it.",
}
# What the script writer is told (get_video's style.script).
FREESTYLE_SCRIPT = (
    "This video is drawn from nothing for this topic, so no style limits what a sentence can show. `get_video`'s `idea` "
    "holds the idea: its opening, middle and payoff pictures. Write the narration so those pictures can happen "
    "while it is spoken, and give each segment a `visual` brief that says what is on screen and what changes in it, as a "
    "picture and never as a list of labels. The judges hold the finished video to the idea and to the narration, so "
    "say in every sentence something that can be seen. Keep every fact, number and name on screen to what the narration says."
)
# What the frame judges and the AI review are told is intended.
FREESTYLE_REVIEW = """\
- Every picture in this video was drawn for its topic alone, so there is no house style to hold it to. A change of view,
  colour or treatment between scenes can be intended, and so can plain shapes, flat colours, simple line figures that hold a pose,
  and a plain dark, white or coloured ground around the subject. A plain ground is not a blank frame.
- The captions are drawn by the renderer over the picture.
"""


# The picker's groups (TMDEV-226). A style is 3D when its world is a 3D scene.
DIMENSIONS = ("2d", "3d")
PREVIEW_STEM_RE = re.compile(r"[a-z0-9_]+")

# What a style is (TMDEV-263), so a person can tell one from another.
# kind is how a video of it is authored, read from the pack (style_kind):
# "free" has every scene written for the video, "template" fills one built-in
# scene with the video's content, "world" builds a 3D world for the video.
# scope is how many kinds of topic the style was built for, a pack key:
# "narrow" is one format (its validator or its pages hold the video to it),
# "medium" a family of topics, "broad" most topics.
KINDS = ("free", "template", "world")
SCOPES = ("narrow", "medium", "broad")
DEFAULT_SCOPE = "medium"
KIND_LABELS = {"free": "Free scenes", "template": "Template", "world": "3D world"}
KIND_NOTES = {
    "free": "The agent writes every scene for the video.",
    "template": "One built-in scene, filled with the video's content. A few short custom scenes may sit inside it.",
    "world": "The agent builds a 3D world for the video.",
}
SCOPE_LABELS = {"narrow": "One format", "medium": "A family of topics", "broad": "Most topics"}
SCOPE_NOTES = {
    "narrow": "Works only for topics that fit its format.",
    "medium": "Suits one family of topics.",
    "broad": "Suits most topics.",
}


def what_it_is(p: dict | None) -> dict:
    """The picker's account of a style: its kind and scope, each with the label
    and the sentence shown beside it. One copy, so the dashboard writes none."""
    kind, scope = style_kind(p), style_scope(p)
    return {"kind": kind, "kind_label": KIND_LABELS[kind], "kind_note": KIND_NOTES[kind],
            "scope": scope, "scope_label": SCOPE_LABELS[scope], "scope_note": SCOPE_NOTES[scope]}
FREE_SKILL = "tubematic-scene-config"
# The skill that draws a Freestyle video.
FREESTYLE_SKILL = "tubematic-freestyle"

# A custom scene (TMDEV-263): a short scene written for one video, shown inside
# a template style's video through the insert layer. A pack that has a
# custom_scene block takes them; the block is what the scene must be drawn
# with to look like part of the style.
CUSTOM_SCENE_KEYS = ("background", "ink", "accents", "font", "look")
_HEX_RE = re.compile(r"#[0-9A-Fa-f]{6}")


class PackError(ValueError):
    """A style pack that does not match the schema below."""


def _check_pack(path: pathlib.Path, data) -> dict:
    """Validate one pack; returns it unchanged. Every rule here is one a caller
    relies on, so a pack missing it would fail somewhere far from the cause."""
    where = path.name

    def fail(msg):
        raise PackError(f"style pack {where}: {msg}")

    if not isinstance(data, dict):
        fail("must be a JSON object")
    if data.get("id") != path.stem:
        fail(f"id {data.get('id')!r} must equal the file name {path.stem!r}")
    if data["id"] in (FREESTYLE, LEGACY_AUTO):
        fail(f'"{data["id"]}" is not a style and has no pack')
    if data["id"] in (SCENES, "free_drawing"):
        fail(f'"{data["id"]}" is a name an older version stored for a video with no style and cannot be a pack')
    for key in ("label", "authoring_skill"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            fail(f"{key} must be a non-empty string")
    if not isinstance(data.get("order"), int) or isinstance(data["order"], bool):
        fail("order must be a whole number")
    if not isinstance(data.get("experimental"), bool):
        fail("experimental must be true or false")
    if data.get("role") not in ROLES:
        fail(f"role must be one of {ROLES}")
    if data["role"] == "main":
        if "insert" in data:
            fail('a main style has no "insert" block (that is for insert styles)')
        block = data.get("inserts")
        if not isinstance(block, dict) or not isinstance(block.get("host"), bool):
            fail("a main style needs inserts: {host: true or false, ...}")
        if block["host"]:
            if not {"host", "transition"} <= set(block) <= {"host", "transition", "exclude"} \
                    or block["transition"] not in tinserts.TRANSITIONS:
                fail(f"inserts.transition must be one of {tinserts.TRANSITIONS} when host is true, "
                     "and inserts has no other keys than exclude")
            # Optional: insert styles this main style does not host (a whole-video
            # style that already draws what the insert would, in the same look).
            # The ids are checked against the loaded packs in _load.
            exclude = block.get("exclude", [])
            if not (isinstance(exclude, list) and all(isinstance(i, str) and i.strip() for i in exclude)
                    and len(set(exclude)) == len(exclude)) or data["id"] in exclude:
                fail("inserts.exclude, when present, must list insert style ids once each, never this style's own")
        elif set(block) != {"host"}:
            fail("inserts has only the key host when host is false")
        elif not (isinstance(data.get("messages", {}).get("inserts"), str)
                  and data["messages"]["inserts"].strip()):
            fail("inserts.host is false, so messages.inserts must say why and what to do instead")
    else:
        if "inserts" in data:
            fail('an insert style has no "inserts" block (it cannot host inserts)')
        block = data.get("insert")
        if not isinstance(block, dict) or set(block) != {"max_seconds", "palettes", "props_key", "component",
                                                         "block", "review"}:
            fail("an insert style needs insert: {max_seconds, palettes, props_key, component, block, review}")
        secs = block["max_seconds"]
        if not isinstance(secs, (int, float)) or isinstance(secs, bool) \
                or not 0 < secs <= tinserts.MAX_SECONDS:
            fail(f"insert.max_seconds must be a number above 0 and at most {tinserts.MAX_SECONDS}")
        if not isinstance(block["palettes"], list) or not block["palettes"] \
                or not set(block["palettes"]) <= set(VALID_CANVASES):
            fail(f"insert.palettes must list the canvases it can follow, from {VALID_CANVASES}")
        if not isinstance(block["props_key"], str) or not block["props_key"].strip():
            fail("insert.props_key must name the props key its scene reads")
        if not isinstance(block["component"], str) or not block["component"].strip():
            fail("insert.component must name the installed scene that draws it")
        # Where the insert draws, top and bottom in pixels of the 1920-high
        # frame before it moves clear of the captions (mcp/inserts.py::shift_for).
        band = block["block"]
        if not (isinstance(band, list) and len(band) == 2
                and all(isinstance(v, int) and not isinstance(v, bool) for v in band)
                and 0 <= band[0] < band[1] <= 1920):
            fail("insert.block must be [top, bottom], whole pixels with 0 <= top < bottom <= 1920")
        if not isinstance(block["review"], str) or not block["review"].strip():
            fail("insert.review must tell the AI review what the insert looks like on purpose")
    # What the dashboard's picker shows (TMDEV-226): the group a style sits in,
    # the stem of its preview files in dashboard/public/style-previews/ (a test
    # checks both files exist and stay within the size budget; the API image
    # holds no dashboard files, so nothing here looks for them), and the one
    # line under the preview. Required, so a new pack fills them in itself.
    if data.get("dimension") not in DIMENSIONS:
        fail(f"dimension must be one of {DIMENSIONS}")
    if not isinstance(data.get("preview"), str) or not PREVIEW_STEM_RE.fullmatch(data["preview"]):
        fail("preview must be the stem of the preview files: lowercase letters, digits and underscores")
    if not isinstance(data.get("tagline"), str) or not data["tagline"].strip():
        fail("tagline must be a non-empty string")
    if data.get("renderer") not in RENDERERS:
        fail(f"renderer must be one of {RENDERERS}")
    if data.get("canvas") is not None and data["canvas"] not in VALID_CANVASES:
        fail(f"canvas must be one of {VALID_CANVASES}, or null when the agent chooses it")
    for group, keys in (("allows", _ALLOWS), ("needs", _NEEDS)):
        block = data.get(group)
        if not isinstance(block, dict) or set(block) != set(keys):
            fail(f"{group} must have exactly the keys {keys}")
        if not all(isinstance(v, bool) for v in block.values()):
            fail(f"every {group} value must be true or false")
    messages = data.get("messages", {})
    if not isinstance(messages, dict):
        fail("messages must be an object")
    for need, msg_keys in _NEED_MESSAGES.items():
        if data["needs"][need]:
            for mk in msg_keys:
                if not isinstance(messages.get(mk), str) or not messages[mk].strip():
                    fail(f"needs.{need} is true, so messages.{mk} must say what to do about it")
    for key in ("review",):
        if key in data and not (isinstance(data[key], str) and data[key].strip()):
            fail(f"{key}, when present, must be a non-empty string")
    picture = data.get("picture")
    if not isinstance(picture, dict) or set(picture) != set(PICTURE_KEYS) \
            or not all(isinstance(v, str) and v.strip() for v in picture.values()):
        fail(f"picture must be an object with exactly the keys {PICTURE_KEYS}, each a non-empty string")
    if "captions" in data and not isinstance(data["captions"], dict):
        fail("captions, when present, must be an object (scene-config subtitles defaults)")
    routing = data.get("routing")
    if not isinstance(routing, dict):
        fail("routing must be an object")
    for key in _ROUTING:
        val = routing.get(key)
        if not isinstance(val, list) or not all(isinstance(s, str) and s.strip() for s in val):
            fail(f"routing.{key} must be a list of non-empty strings")
    # The routing block says what a style suits. Insert routing reads an insert
    # pack's, and images caps a video's generated images. Nothing picks a main
    # style for a video since 3.0 (TMDEV-270), so a main pack's other routing
    # keys are read by nobody; they stay in the schema so every package written
    # for it still loads.
    if "moods" in routing and not (isinstance(routing["moods"], list)
                                   and all(isinstance(m, str) and m.strip() for m in routing["moods"])):
        fail("routing.moods, when present, must be a list of non-empty strings")
    # Optional (TMDEV-263): what the script must be able to do for the style to
    # make the video at all (a story that ends on a choice, steps in order).
    if "requires" in routing and not (isinstance(routing["requires"], list)
                                      and all(isinstance(m, str) and m.strip() for m in routing["requires"])):
        fail("routing.requires, when present, must be a list of non-empty strings")
    # What the style cannot put on screen (TMDEV-222).
    if not (isinstance(routing.get("cannot_show"), str) and routing["cannot_show"].strip()):
        fail("routing.cannot_show must be one sentence saying what the style cannot show")
    # Optional (TMDEV-267): how much one video or one moment of a template can hold.
    if "holds" in routing and not (isinstance(routing["holds"], str) and routing["holds"].strip()):
        fail("routing.holds, when present, must be one sentence on how much the style can put on screen")
    # Optional (TMDEV-225): a style that loses a close call to a richer one.
    if "yields_ties" in routing and not isinstance(routing["yields_ties"], bool):
        fail("routing.yields_ties, when present, must be true or false")
    images = routing.get("images", 0)
    if not isinstance(images, int) or isinstance(images, bool) or images < 0:
        fail("routing.images, when present, must be a whole number of generated images, 0 or more")
    if "images_per_video" in routing and not isinstance(routing["images_per_video"], str):
        fail("routing.images_per_video, when present, must be a string")
    if "script" in data and not (isinstance(data["script"], str) and data["script"].strip()):
        fail("script, when present, must be a non-empty string")
    # Optional: false when a video of this style may not carry a mascot (Under
    # the Hood has its own presenter). A 3D-world style never takes one either,
    # by its renderer.
    if "pictures" in data:
        _check_pictures(data, fail)
    # Optional (TMDEV-261): the style's sound-effect events and palette (tubematic_core/sound.py).
    if "sound" in data:
        if data.get("renderer") == "cartoon_3d":
            fail("sound is for scene styles: a 3D world style writes its whole soundtrack with cartoon_soundtrack")
        tsound.check_sound(data["sound"], fail)
    # Optional (TMDEV-263), so a pack written before it still loads; a test
    # holds every built-in main pack to stating it.
    if "scope" in data and data["scope"] not in SCOPES:
        fail(f"scope, when present, must be one of {SCOPES}")
    if "custom_scene" in data:
        block = data["custom_scene"]
        if data["role"] != "main" or not data["inserts"]["host"]:
            fail("custom_scene is for a main style that hosts inserts: a custom scene is drawn through the insert layer")
        if data["authoring_skill"] == FREE_SKILL or data["renderer"] != "dom":
            fail("custom_scene is for a template style: a free or 3D-world style's scenes are already written for the video")
        if not isinstance(block, dict) or set(block) != set(CUSTOM_SCENE_KEYS):
            fail(f"custom_scene must have exactly the keys {CUSTOM_SCENE_KEYS}")
        if not all(isinstance(block[k], str) and _HEX_RE.fullmatch(block[k]) for k in ("background", "ink")):
            fail("custom_scene.background and custom_scene.ink must be #RRGGBB colours")
        if not (isinstance(block["accents"], list) and 1 <= len(block["accents"]) <= 5
                and all(isinstance(c, str) and _HEX_RE.fullmatch(c) for c in block["accents"])):
            fail("custom_scene.accents must list one to five #RRGGBB colours")
        if not all(isinstance(block[k], str) and block[k].strip() for k in ("font", "look")):
            fail("custom_scene.font and custom_scene.look must be non-empty strings")
    if "mascot" in data and not isinstance(data["mascot"], bool):
        fail("mascot, when present, must be true or false")
    if data.get("mascot") is False and not (isinstance(messages.get("mascot"), str) and messages["mascot"].strip()):
        fail("mascot is false, so messages.mascot must say why and what to do instead")
    return data


# The image treatments generate_image's companion tool, treat_image, can bake
# into a still (TMDEV-229/230/231). A pack's pictures.treatments picks from them.
TREATMENTS = ("print", "sticker", "engraving", "pencil")
_PICTURE_TEXT = ("still_style", "still_lead")
_SHEET_KEYS = {"name", "lead", "style"}
_SHEET_OPTIONAL = {"house", "house_file", "join"}


def _check_pictures(data: dict, fail) -> None:
    """The optional `pictures` block: a style built on generated stills. Its
    presence caps a video's new image names at routing.images (names in
    `apart` have a slot of their own), and its prompt texts are added to every
    generate_image prompt. `sheet` names the per-video reference picture the
    other stills are painted from."""
    pics = data["pictures"]
    if not isinstance(pics, dict):
        fail("pictures must be an object")
    allowed = {"cap_message", "apart", "treatments", "still_aspect", "sheet"} | set(_PICTURE_TEXT)
    if not set(pics) <= allowed:
        fail(f"pictures has only the keys {sorted(allowed)}")
    if not data["needs"]["openai_key"]:
        fail("pictures needs needs.openai_key: true (only OpenAI makes the stills)")
    if not data["routing"].get("images"):
        fail("pictures needs routing.images: the most generated images a video may hold")
    msg = pics.get("cap_message")
    if not (isinstance(msg, str) and "{count}" in msg and "{cap}" in msg):
        fail("pictures.cap_message must say what to do instead, with {count} and {cap} in it")
    for key in _PICTURE_TEXT:
        if key in pics and not (isinstance(pics[key], str) and pics[key].strip()):
            fail(f"pictures.{key}, when present, must be a non-empty string")
    if "still_aspect" in pics and pics["still_aspect"] not in ("9:16", "1:1", "16:9"):
        fail("pictures.still_aspect, when present, must be 9:16, 1:1 or 16:9")
    apart = pics.get("apart", [])
    if not (isinstance(apart, list) and all(isinstance(n, str) and n for n in apart)):
        fail("pictures.apart, when present, must list image names")
    treat = pics.get("treatments", [])
    if not (isinstance(treat, list) and set(treat) <= set(TREATMENTS) and len(set(treat)) == len(treat)):
        fail(f"pictures.treatments, when present, must list treatments from {TREATMENTS}")
    sheet = pics.get("sheet")
    if sheet is not None:
        if not isinstance(sheet, dict) or not _SHEET_KEYS <= set(sheet) \
                or not set(sheet) <= _SHEET_KEYS | _SHEET_OPTIONAL \
                or not all(isinstance(v, str) and v.strip() for v in sheet.values()):
            fail(f"pictures.sheet must have the keys {sorted(_SHEET_KEYS)} (and may have "
                 f"{sorted(_SHEET_OPTIONAL)}), each a non-empty string")
        if ("house" in sheet) != ("house_file" in sheet):
            fail("pictures.sheet takes house and house_file together")
        if sheet["name"] not in apart:
            fail("pictures.sheet.name must be in pictures.apart: the sheet is not a still")
        if "still_lead" not in pics:
            fail("pictures.sheet needs pictures.still_lead: the words that paint a still from the sheet")


def _load() -> dict:
    packs = {}
    for path in sorted(PACKS_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise PackError(f"style pack {path.name}: not valid JSON ({exc})") from exc
        packs[path.stem] = _check_pack(path, data)
    if not packs:
        raise PackError(f"no style packs found in {PACKS_DIR}")
    orders = [p["order"] for p in packs.values()]
    if len(set(orders)) != len(orders):
        raise PackError("two style packs share an order value")
    for sid, p in packs.items():
        for ex in (p.get("inserts") or {}).get("exclude", []):
            if (packs.get(ex) or {}).get("role") != "insert":
                raise PackError(f"style pack {sid}.json: inserts.exclude names {ex!r}, which is not an insert style")
    return dict(sorted(packs.items(), key=lambda kv: kv[1]["order"]))


PACKS = _load()

# Every style a stored visual_style may hold. Insert styles are in it, so a
# video voiced before they became inserts still reads as its style.
VISUAL_STYLES = (FREESTYLE,) + tuple(PACKS)

MAIN_PACKS = {sid: p for sid, p in PACKS.items() if p["role"] == "main"}
INSERT_PACKS = {sid: p for sid, p in PACKS.items() if p["role"] == "insert"}
# What a person or a domain default may choose as a video's style.
MAIN_STYLES = (FREESTYLE,) + tuple(MAIN_PACKS)
INSERT_STYLES = tuple(INSERT_PACKS)

# Styles that fix the canvas. A partial map on purpose: membership in it, never
# equality with "freestyle", is the test for "has the canvas been settled".
CANVAS_BY_STYLE = {sid: p["canvas"] for sid, p in PACKS.items() if p["canvas"]}

# Styles whose videos may not carry a mascot: a 3D world (the mascot is a flat
# overlay) and any pack that says "mascot": false.
NO_MASCOT_STYLES = tuple(sid for sid, p in PACKS.items()
                         if p["renderer"] == "cartoon_3d" or p.get("mascot") is False)


def is_insert_style(visual_style: str) -> bool:
    return (visual_style or "").strip() in INSERT_PACKS


def insert_style_error(visual_style: str) -> str:
    """The refusal for choosing an insert style as a video's style, or ""."""
    p = INSERT_PACKS.get((visual_style or "").strip())
    if not p:
        return ""
    return (f"{p['label']} is an insert style: it draws short scenes inside another style's video, "
            f"never a whole video. Choose a main style that takes inserts and leave Inserts on Auto.")


def hosts_inserts(visual_style: str, style_pick: str = "") -> dict:
    """The `inserts` block of the style a video's main scenes are drawn in:
    {host, transition}. A Freestyle video hosts none: the agent draws every
    scene itself. A mixed-scenes video from before 3.0 (style_pick "scenes")
    hosts with SCENES_INSERTS. An insert style is never a video's own style,
    so a video holding one hosts none."""
    p = pack(visual_style)
    if p is None:
        return dict(SCENES_INSERTS) if is_mixed_scenes(visual_style, style_pick) else {"host": False}
    if p["role"] == "insert":
        return {"host": False}
    return dict(p["inserts"])


def pack(visual_style: str) -> dict | None:
    """The pack for a style id, or None for "freestyle", blank or an unknown value.
    An installed external style (TMDEV-252) has its pack here while its
    package is valid, and None while it is not."""
    sid = (visual_style or "").strip()
    p = PACKS.get(sid)
    if p is not None or not is_external(sid):
        return p
    from . import external_styles  # it reads this module's pack check; import late
    found = external_styles.get(sid)
    return found.pack if found and found.ok else None


def is_external(visual_style: str) -> bool:
    """Whether a style id is in the external namespace (ext_...), installed or not."""
    from . import external_styles
    return bool(external_styles.ID_RE.fullmatch((visual_style or "").strip()))


def external_style_error(visual_style: str) -> str:
    """Why an external style id cannot be chosen (its package is broken or not
    installed), or "" for a usable one or any id outside the namespace."""
    from . import external_styles
    sid = (visual_style or "").strip()
    if not is_external(sid):
        return ""
    found = external_styles.get(sid)
    if found and found.ok:
        return ""
    return (f"The external style {sid!r} cannot be used: "
            + (found.reason if found else "its package is not installed") + ".")


def is_known_style(visual_style: str) -> bool:
    """A value a stored visual_style may hold: a built-in style, "freestyle", or
    an installed external style whose package is valid."""
    sid = (visual_style or "").strip()
    return sid in VISUAL_STYLES or (is_external(sid) and pack(sid) is not None)


def is_main_style(visual_style: str) -> bool:
    """What a person or a domain default may choose as a video's style:
    "freestyle", a built-in main style, or a valid installed external style."""
    sid = (visual_style or "").strip()
    return sid in MAIN_STYLES or (is_external(sid) and pack(sid) is not None)


def is_world_style(visual_style: str) -> bool:
    """Whether a style's videos are a generated three.js world (renderer "cartoon_3d")."""
    sid = (visual_style or "").strip()
    if sid in WORLD_STYLES:
        return True
    p = pack(sid) if is_external(sid) else None
    return bool(p and p["renderer"] == "cartoon_3d")


def style_kind(p: dict | None) -> str:
    """How a video of this pack is authored: "world", "free" or "template".
    No pack (Freestyle) is "free"."""
    if not p:
        return "free"
    if p["renderer"] == "cartoon_3d":
        return "world"
    return "free" if p["authoring_skill"] == FREE_SKILL else "template"


def style_scope(p: dict | None) -> str:
    """The pack's scope; Freestyle (no pack) suits most topics."""
    if not p:
        return "broad"
    return p.get("scope", DEFAULT_SCOPE)


def custom_scene(visual_style: str) -> dict | None:
    """What a custom scene in a video of this style is drawn with (the pack's
    custom_scene block), or None when the style takes none."""
    p = pack(visual_style)
    block = p.get("custom_scene") if p else None
    return dict(block, accents=list(block["accents"])) if block else None


# Appended to a template style's script guidance (agent_view), so the script
# may brief a beat the style's own parts cannot draw.
CUSTOM_SCENE_SCRIPT = (
    "\n\nA custom scene (skip this paragraph when the video's `insert_routing.mode` is `none`: that Inserts "
    "setting turns custom scenes off, and the scene check refuses one): when a middle segment says something "
    "this style's parts would show poorly, its `visual` "
    "brief may start with `custom scene:` and describe one picture made for this video alone, in the style's "
    "colours (\"custom scene: two keys sliding together until their teeth lock\"). At most two segments, never "
    "the first, the last or the one that opens the payoff, never two in a row, each about 4 to 8 seconds of "
    "narration. Use one only where it shows the sentence clearly better than the style's own parts would. "
    "The insert-routing step names the beat this style shows worst and what covers it, on a comment line that "
    "starts `Weakest beat:`. When that line says a custom scene, the segment that carries the beat gets this "
    "brief. When no comment on the video has such a line (the inserts were chosen before that step existed, or "
    "a session ended early), name the beat yourself before you write, decide the same way (an insert, a custom "
    "scene, or a part of the style you can name), and put the `Weakest beat:` line in your script comment."
)


def fixed_canvas(visual_style: str) -> str | None:
    """The canvas a style fixes, or None when it leaves the canvas to the agent."""
    sid = (visual_style or "").strip()
    if sid in CANVAS_BY_STYLE:
        return CANVAS_BY_STYLE[sid]
    p = pack(sid) if is_external(sid) else None
    return (p or {}).get("canvas") or None


def _allows(visual_style: str, what: str, unknown: bool) -> bool:
    chosen = (visual_style or "").strip()
    if chosen == FREESTYLE:
        return True
    p = pack(chosen)
    return p["allows"][what] if p else unknown


def effective_canvas(visual_style: str, resolved_visual_style: str) -> str:
    """The canvas a video is painted on, or "" if the agent has not settled it yet.

    A style that fixes the canvas wins outright and the recorded resolution is
    ignored, so a video moved off "freestyle" cannot be held to an older decision.
    Under "freestyle" (and under a style that leaves the canvas to the agent) the
    answer is whatever the agent recorded, and "" until it has recorded
    anything, which callers must handle rather than guessing.
    """
    return fixed_canvas(visual_style) or (resolved_visual_style or "").strip()


def figures_allowed(visual_style: str) -> bool:
    """Whether this video may contain character figures at all, of either kind.

    "freestyle" permits everything. A blank or unknown value counts as allowing
    them, as it always has: only a style that excludes figures says so.
    """
    return _allows(visual_style, "figures", unknown=True)


def line_art_allowed(visual_style: str) -> bool:
    """Whether this video's figures may be simple hand-drawn line art.

    Narrower than figures_allowed, and the difference is the point: Illustrated
    HAS figures, but they are generated artwork, and telling the AI review that
    line art is intended there would license the one mistake that style forbids.
    """
    return _allows(visual_style, "line_art", unknown=False)


def characters_allowed(visual_style: str) -> bool:
    """Whether GENERATED character art (generate_character) is permitted.

    Narrower than figures_allowed: a style can draw its own figures and still
    have no use for generated character art, and letting it reach for some
    would erase the look the human chose.
    """
    return _allows(visual_style, "generated_characters", unknown=False)


def needs_openai_key(visual_style: str) -> bool:
    p = pack(visual_style)
    return bool(p and p["needs"]["openai_key"])


# The styles whose videos are a generated three.js world (renderer "cartoon_3d"): one scene, the beat gate,
# the frozen source. Cartoon 3D and Low-Poly Skit.
WORLD_STYLES = tuple(sorted(i for i, p in PACKS.items() if p["renderer"] == "cartoon_3d"))


def needs_gpu(visual_style: str) -> bool:
    p = pack(visual_style)
    return bool(p and p["needs"]["gpu"])


def openai_key_error(visual_style: str) -> str:
    """The refusal for choosing `visual_style` with no OpenAI key stored, or ""
    when the style needs none. The caller decides whether a key is stored."""
    return pack(visual_style)["messages"]["openai_key"] if needs_openai_key(visual_style) else ""


def gpu_probe_status(raw_probe) -> str:
    """One renderer's GPU state from its stored probe (the JSON in
    renderers.gpu_probe, as the renderer reported it through the render
    gateway): "unknown" (never probed), "not_configured" (no GPU override),
    "working" (configured and the last probe passed) or "not_usable"
    (configured, but renders fall back to the CPU). The gates read the
    install-wide aggregate, tubematic_core.renderers.gpu_status, which uses
    these same values."""
    try:
        probe = json.loads(raw_probe or "null")
    except ValueError:
        probe = None
    if not isinstance(probe, dict):
        return "unknown"
    if not probe.get("configured"):
        return "not_configured"
    return "working" if probe.get("ok") else "not_usable"


def cartoon_3d_gpu_error(visual_style: str, gpu_status: str) -> str:
    """Why `visual_style` may not be chosen while the GPU is in `gpu_status`,
    or "". Only a style that needs a GPU is gated, and only "working" passes.
    Gate on "working", never on "configured": a configured GPU whose renders
    fall back to the CPU is the case the gate must catch. "unknown" gets its
    own message, since its fix is a test, not an install. (The name predates
    packs; Cartoon 3D was the first GPU-only style.)"""
    if not needs_gpu(visual_style) or gpu_status == "working":
        return ""
    messages = pack(visual_style)["messages"]
    return messages["gpu_unknown"] if gpu_status == "unknown" else messages["gpu"]


# Freestyle's Allow 3D switch (TMDEV-272). A Freestyle video has no style, so the agent draws every scene itself.
# With the switch on, the agent films the video in 3D, drawn with three.js through @remotion/three in scenes of the
# video's own (on the installed Stage3D): never the Cartoon 3D or Low-Poly Skit world, which are styles a person picks. With it off, a 3D
# scene is refused. A person turns it on at the topic, and only while some renderer's GPU test has passed
# ("working", the same gate as Cartoon 3D and the mascots).
ALLOW_3D_NEEDS_GPU = (
    "Allow 3D needs a working GPU (a renderer without one draws a 3D scene many times slower). No renderer has "
    "a working GPU: configure one with `python onboard.py --step gpu` or add a GPU renderer, test it under "
    "Settings → Rendering → Renderers on the dashboard, or leave Allow 3D off.")
ALLOW_3D_GPU_UNKNOWN = (
    "Allow 3D needs a working GPU, and no renderer has tested its GPU yet (each does so when it starts, and on "
    "Test GPU under Settings → Rendering → Renderers). Test it first, then turn Allow 3D on.")
ALLOW_3D_FREESTYLE_ONLY = (
    "Allow 3D is a switch of the Freestyle style, where the agent draws every scene itself. A video in a style a "
    "person picked is drawn in that style: choose a 3D style for it, or set its style to Freestyle.")
# What a 3D scene of a Freestyle video is refused with (write_scene_file, validate_job).
ALLOW_3D_OFF = (
    "Allow 3D is off for this video, so every scene is drawn in 2D. A person turns the switch on at the topic.")
ALLOW_3D_GPU_GONE = (
    "Allow 3D is on for this video, but no renderer's GPU is working now, so draw every scene in 2D. The video "
    "is not waiting for the GPU.")


def allow_3d_gpu_error(gpu_status: str) -> str:
    """Why the Allow 3D switch may not be turned on while the GPU is in `gpu_status`, or "".
    Checked when the switch is turned on, never when a stored value is sent again: a GPU gone since
    must not block another edit."""
    if gpu_status == "working":
        return ""
    return ALLOW_3D_GPU_UNKNOWN if gpu_status == "unknown" else ALLOW_3D_NEEDS_GPU


def allow_3d_arg(raw):
    """(value, error) for an Allow 3D switch as a caller sent it: None means "not sent"; otherwise a
    boolean (or 0 / 1)."""
    if raw is None:
        return None, None
    if isinstance(raw, bool) or raw in (0, 1):
        return (1 if raw else 0), None
    return None, "allow_3d must be true or false"


def three_d(visual_style: str, style_pick: str, allow_3d, drawn_in_3d, gpu_status: str) -> dict | None:
    """What get_video tells the agent about 3D in one Freestyle video (None for every other video):
    `allowed` says whether a scene may be drawn in 3D now, `reason` why not, `switch` what the person
    set and `drawn` whether the video already has a 3D scene. A video that has one keeps the right
    to its 3D scenes when the GPU goes away afterwards; one that has none is drawn in 2D until a GPU
    works again."""
    if not is_freestyle(visual_style, style_pick):
        return None
    switch, drawn = bool(allow_3d), bool(drawn_in_3d)
    if drawn:
        reason = ""
    elif not switch:
        reason = ALLOW_3D_OFF
    elif gpu_status != "working":
        reason = ALLOW_3D_GPU_GONE
    else:
        reason = ""
    return {"allowed": not reason, "switch": switch, "drawn": drawn, "reason": reason}


# The refusals of today's two gated styles, under the names callers and tests
# already use. They live in the packs; these are views of them.
ILLUSTRATED_NEEDS_OPENAI_KEY = PACKS["illustrated"]["messages"]["openai_key"]
CARTOON3D_NEEDS_GPU = PACKS["cartoon_3d"]["messages"]["gpu"]
CARTOON3D_GPU_UNKNOWN = PACKS["cartoon_3d"]["messages"]["gpu_unknown"]


def _unavailable_reason(p: dict, openai_key_set: bool, gpu_status: str) -> str:
    if p["needs"]["openai_key"] and not openai_key_set:
        return "needs an OpenAI key"
    if p["needs"]["gpu"] and gpu_status != "working":
        return "GPU not tested yet" if gpu_status == "unknown" else "needs a working GPU"
    return ""


FREESTYLE_TAGLINE = "No style. The agent works out the best pictures for the topic and draws the whole video for it."


def public_list(openai_key_set: bool, gpu_status: str) -> list[dict]:
    """Every style, "freestyle" first, as the dashboard shows them: id, label,
    experimental, the canvas a style fixes (None when it does not), what it
    needs, whether a video of it may carry a mascot, whether this install
    can produce it now (with the reason when it cannot), and what the picker
    shows: its 2D/3D group, its preview stem and its one-line tagline (Freestyle
    has no group and no preview; its row alone carries allow_3d, whether its
    Allow 3D switch can be turned on now). The API is the authority on refusals;
    this only explains them."""
    out = [{"id": FREESTYLE, "label": FREESTYLE_LABEL, "experimental": False, "canvas": None,
            "needs": {k: False for k in _NEEDS}, "mascot": True, "role": "main",
            "inserts": {"host": False}, "available": True, "unavailable_reason": "",
            "dimension": None, "preview": None, "tagline": FREESTYLE_TAGLINE,
            "kind": None, "scope": None,
            # its Allow 3D switch can be turned on only while a GPU works (TMDEV-272)
            "allow_3d": {"available": gpu_status == "working",
                         "unavailable_reason": "" if gpu_status == "working" else
                         "GPU not tested yet" if gpu_status == "unknown" else "needs a working GPU"}}]
    for sid, p in PACKS.items():
        reason = _unavailable_reason(p, openai_key_set, gpu_status)
        out.append({"id": sid, "label": p["label"], "experimental": p["experimental"],
                    "canvas": p["canvas"], "needs": dict(p["needs"]), "mascot": sid not in NO_MASCOT_STYLES,
                    "role": p["role"], "inserts": dict(p.get("inserts") or {"host": False}),
                    "available": not reason, "unavailable_reason": reason,
                    "dimension": p["dimension"], "preview": p["preview"], "tagline": p["tagline"],
                    **(what_it_is(p) if p["role"] == "main" else {"kind": None, "scope": None}),
                    "external": False})
    return out + _external_public_rows(openai_key_set, gpu_status)


def _external_public_rows(openai_key_set: bool, gpu_status: str) -> list[dict]:
    """The installed external styles for the picker, after the built-in ones and
    sorted by label. A package that fails its checks is listed unavailable with
    the reason, so the person sees why their style is missing."""
    from . import external_styles
    rows = []
    for sid, found in external_styles.registry().items():
        p = found.pack
        if not found.ok:
            rows.append({"id": sid, "label": sid, "experimental": True, "canvas": None,
                         "needs": {k: False for k in _NEEDS}, "mascot": False, "role": "main",
                         "inserts": {"host": False}, "available": False,
                         "unavailable_reason": f"the style package has a problem: {found.reason}",
                         "dimension": None, "preview": None, "tagline": "", "kind": None, "scope": None,
                         "external": True})
            continue
        reason = _unavailable_reason(p, openai_key_set, gpu_status)
        rows.append({"id": sid, "label": p["label"], "experimental": p["experimental"],
                     "canvas": p["canvas"], "needs": dict(p["needs"]), "mascot": False,
                     "role": "main", "inserts": {"host": False},
                     "available": not reason, "unavailable_reason": reason,
                     # the dashboard asks the API for a package's previews by the style id
                     "dimension": p["dimension"], "preview": sid, "tagline": p["tagline"],
                     **what_it_is(p),
                     "external": True})
    return sorted(rows, key=lambda r: r["label"].lower())


def is_mixed_scenes(visual_style: str, style_pick: str) -> bool:
    """Whether this is a video from before 3.0 that the old Auto left to the mixed scene system."""
    return ((visual_style or "").strip() or FREESTYLE) == FREESTYLE and (style_pick or "").strip() == SCENES


def is_freestyle(visual_style: str, style_pick: str = "") -> bool:
    """Whether the agent draws this video freely: no style, and not a mixed-scenes video from before 3.0."""
    return ((visual_style or "").strip() or FREESTYLE) == FREESTYLE and (style_pick or "").strip() != SCENES


def agent_view(visual_style: str, style_pick: str = "") -> dict:
    """What the agent needs to know about one video's style, for get_video:
    who authors it, what it may contain, which canvas it fixes, and how it
    shows the script's opening, turns, payoff and ending (picture).
    "freestyle" (or an unknown value) authors through the Freestyle skill, which
    settles the canvas itself. A mixed-scenes video from before 3.0 (style_pick
    "scenes") keeps the scene-config skill."""
    p = pack(visual_style)
    if not p and is_external(visual_style):
        # an installed style whose package is broken or gone: still external, so the agent takes the
        # external skill, which stops on unavailable_reason, and never a mixed-scenes video
        from . import external_styles
        sid = visual_style.strip()
        found = external_styles.get(sid)
        return {"id": sid, "label": sid, "renderer": None, "canvas": None,
                "authoring_skill": external_styles.AUTHORING_SKILL,
                "allows": {k: False for k in _ALLOWS}, "script": "", "picture": dict(SCENES_PICTURE),
                "role": "main", "inserts": {"host": False}, "external": True,
                "kind": "template", "scope": DEFAULT_SCOPE, "custom_scene": None,
                "unavailable_reason": found.reason if found else "the style's package is not installed"}
    if not p:
        chosen = (visual_style or "").strip() or FREESTYLE
        mixed = is_mixed_scenes(chosen, style_pick)
        return {"id": chosen, "label": SCENES_LABEL if mixed else FREESTYLE_LABEL if chosen == FREESTYLE else chosen,
                "renderer": None, "canvas": None,
                "authoring_skill": FREE_SKILL if mixed else FREESTYLE_SKILL,
                "allows": {k: True for k in _ALLOWS}, "script": "" if mixed else FREESTYLE_SCRIPT,
                "picture": dict(SCENES_PICTURE if mixed else FREESTYLE_PICTURE), "role": "main",
                "inserts": hosts_inserts(chosen, style_pick), "external": False,
                "kind": "free", "scope": "broad", "custom_scene": None}
    tokens = custom_scene(p["id"])
    view = {"id": p["id"], "label": p["label"], "renderer": p["renderer"], "canvas": p["canvas"],
            "authoring_skill": p["authoring_skill"], "allows": dict(p["allows"]),
            "script": p.get("script", "") + (CUSTOM_SCENE_SCRIPT if tokens else ""),
            "picture": dict(p["picture"]),
            "role": p["role"], "inserts": hosts_inserts(p["id"]), "external": "external" in p,
            "kind": style_kind(p), "scope": style_scope(p), "custom_scene": tokens}
    if "external" in p:
        view["props_key"] = p["external"]["props_key"]
    return view


def route_label(choice: str) -> str:
    """The label of what a video is drawn in: a pack's label, "Freestyle", or "Mixed scenes".
    A style a release removed reads as its name with "(removed)"; any other unknown value as itself."""
    if choice in (FREESTYLE, SCENES):
        return FREESTYLE_LABEL if choice == FREESTYLE else SCENES_LABEL
    p = pack(choice)
    if p:
        return p["label"]
    return f"{REMOVED_STYLE_LABELS[choice]} (removed)" if choice in REMOVED_STYLE_LABELS else choice


def hosted_insert_styles(visual_style: str, style_pick: str = "") -> tuple[str, ...]:
    """The insert styles a video in `visual_style` may carry: every insert
    style except the ones its pack's inserts.exclude names, and none for a
    style that hosts no inserts (Freestyle among them). A mixed-scenes video
    from before 3.0 hosts them all."""
    block = hosts_inserts(visual_style, style_pick)
    if not block.get("host"):
        return ()
    return tuple(i for i in INSERT_STYLES if i not in (block.get("exclude") or ()))


def insert_candidates(openai_key_set: bool, gpu_status: str, main_style: str = "",
                      style_pick: str = "") -> list[dict]:
    """Every insert style the main style hosts, for get_video's insert_routing: id, label, its
    routing block (what a beat must be about for the insert to fit), the
    longest it may last, the script guidance for narrating an insert segment,
    and whether this install can make it now. Read from the packs, so a new
    insert pack is a candidate the day it ships."""
    out = []
    hosted = hosted_insert_styles(main_style, style_pick)
    for sid, p in INSERT_PACKS.items():
        if sid not in hosted:
            continue
        reason = _unavailable_reason(p, openai_key_set, gpu_status)
        routing = {k: (list(v) if isinstance(v, list) else v) for k, v in p["routing"].items()}
        routing.setdefault("moods", [])
        out.append({"id": sid, "label": p["label"], "experimental": p["experimental"],
                    "authoring_skill": p["authoring_skill"], "routing": routing,
                    "max_seconds": p["insert"]["max_seconds"], "script": p.get("script", ""),
                    "available": not reason, "unavailable_reason": reason})
    return out


# The idea (TMDEV-267, TMDEV-270): a Freestyle video's strongest pictures,
# written before its script and kept in videos.idea. The script and the scenes
# are written from it, and the frame judges hold the finished video to it.
IDEA_KEYS = ("opening", "middle", "payoff")
IDEA_LINE_MAX_CHARS = 240


def _line(v) -> str:
    return " ".join(v.split())


def idea_errors(idea) -> str:
    """Why record_video_idea refuses this idea, or ""."""
    if not isinstance(idea, dict) or set(idea) != set(IDEA_KEYS) \
            or not all(isinstance(idea[k], str) and idea[k].strip() for k in IDEA_KEYS):
        return ('idea must be {"opening", "middle", "payoff"}: what a viewer sees at the start, through the middle and at '
                "the end of the best video of this topic, one sentence each. See the tubematic-video-idea skill.")
    for k in IDEA_KEYS:
        if len(_line(idea[k])) > IDEA_LINE_MAX_CHARS:
            return f"idea.{k} is longer than {IDEA_LINE_MAX_CHARS} characters: one sentence."
    return ""


def dump_idea(idea: dict) -> str:
    """An idea that passed idea_errors, as videos.idea stores it."""
    return json.dumps({k: _line(idea[k]) for k in IDEA_KEYS})


def parse_idea(raw) -> dict | None:
    """The idea a videos.idea value holds, or None when there is none (or it cannot be read)."""
    try:
        idea = json.loads(raw) if isinstance(raw, str) and raw.strip() else None
    except ValueError:
        return None
    if not isinstance(idea, dict) or not all(isinstance(idea.get(k), str) and idea[k].strip() for k in IDEA_KEYS):
        return None
    return {k: idea[k] for k in IDEA_KEYS}


def idea_comment(idea: dict) -> str:
    """The comment record_video_idea leaves, so a person reads the idea beside the script."""
    return (f"The idea for this video. Opening: {_line(idea['opening'])} Middle: {_line(idea['middle'])} "
            f"Payoff: {_line(idea['payoff'])}")


# SET fragments shared by the MCP server and the API, so the two processes
# cannot drift. SQLite evaluates every SET expression against the row as it
# was before the UPDATE, so the order of the assignments does not matter.

# A video going back to TOPIC_PROPOSED (a topic revision) loses what was
# decided for the old topic: its idea, and the scene choices made for it (the
# renderer and canvas of a video with no pack, and its insert decision). A
# style a person chose is kept. A style the old Auto picked for a video before
# 3.0 (style_pick holds it) is given up, and the video becomes a Freestyle one:
# nothing picks a style for a video any more. An insert style a person chose
# before it became one (TMDEV-224) goes the same way: a revised topic gets a
# new script, and a whole video in an insert style is never written again.
# The scenes go with the topic too, so the record that one of them is 3D
# (drawn_in_3d, TMDEV-272) is cleared. The Allow 3D switch is the person's and stays.
_INSERT_STYLE_SQL = "(" + ", ".join(f"'{s}'" for s in INSERT_STYLES) + ")"
_BACK_TO_FREESTYLE = ("(COALESCE(style_pick, '') != '' "
                      f"OR COALESCE(NULLIF(visual_style, ''), '{FREESTYLE}') = '{FREESTYLE}' "
                      f"OR visual_style IN {_INSERT_STYLE_SQL})")
TOPIC_RESET_SET = (
    "visual_style = CASE WHEN COALESCE(style_pick, '') != '' "
    f"OR visual_style IN {_INSERT_STYLE_SQL} THEN '{FREESTYLE}' ELSE visual_style END, "
    f"resolved_renderer = CASE WHEN {_BACK_TO_FREESTYLE} THEN '' ELSE resolved_renderer END, "
    f"resolved_visual_style = CASE WHEN {_BACK_TO_FREESTYLE} THEN '' ELSE resolved_visual_style END, "
    "style_pick = '', style_runner_up = '', style_reason = '', idea = '', "
    "insert_styles = '', insert_reason = '', drawn_in_3d = 0"
)


def renderer_after_style_write_sql(value_expr: str = "?") -> str:
    """The renderer a row will have once a write of visual_style lands, as an
    SQL expression (bind the new value once for "?"): a changed style clears
    the recorded renderer (style_change_clears_pick), so a check made in the
    same UPDATE's WHERE must not judge the pair against the old one."""
    return (f"CASE WHEN COALESCE(videos.visual_style, '') = {value_expr} "
            "THEN COALESCE(videos.resolved_renderer, '') ELSE '' END")


def style_change_clears_pick(value: str) -> tuple[str, list]:
    """SET fragments and their parameters for a write of visual_style by a
    person. A changed value replaces what was decided under the old one: a
    Freestyle video's idea, a pick the old Auto made before 3.0, and the
    renderer and canvas recorded for the old scenes (the style changes only at
    the topic, before a new script and new scenes; a renderer left at
    "cartoon_3d" would still send them to the Cartoon 3D renderer). The same
    value sent again (the dashboard re-sends the picker on every approval)
    keeps everything."""
    cols = ("style_pick", "style_runner_up", "style_reason", "idea", "resolved_renderer",
            "resolved_visual_style")
    sql = ", ".join(f"{col} = CASE WHEN COALESCE(visual_style, '') = ? THEN {col} ELSE '' END"
                    for col in cols)
    return sql, [value] * len(cols)
