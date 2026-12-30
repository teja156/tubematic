"""What a freely drawn scene's source may not contain (TMDEV-267).

A template is drawn by code that was tested once for every video. A freely drawn video is new code each time, so
what a template can be trusted with is read from its source here: a frame must come out the same whenever it is
drawn (the renderer draws them out of order and in parallel), and nothing may be fetched while it draws. validate_job
reports these as errors. What only makes a render slow is a warning.

Text matching over the source with its comments taken out: it finds the usual spellings and proves nothing.
"""
import re

# Any web address, but for the exact names SVG and XML give their vocabularies. A bare "http://" on a drawn address bar
# is not one, and neither is a drawn "//comment".
_NAMESPACES = r"http://www\.w3\.org/(?:2000/svg|1999/xlink|1999/xhtml|2000/xmlns/|1998/Math/MathML|XML/1998/namespace)(?![\w./-])"
WEB_ADDRESS = (r"(?i:(?!" + _NAMESPACES + r")\b(?:https?|wss?)://[\w\[]"
               r"|(?:^|[\"'`(])//(?:\[|[\w-]+(?:\.[\w-]+|:\d+|/)))")
_ADDRESS = re.compile(WEB_ADDRESS)
_COMMENT = re.compile(r"/\*.*?\*/|(?<![:\"'`\w/])//[^\n]*", re.S)

ERRORS = (
    (re.compile(r"\bMath\.random\b|\bDate\.now\b|\bnew Date\s*\(\s*\)|\bperformance\.now\b|\bcrypto\s*\."),
     "uses randomness or the clock, so the picture flickers from frame to frame. Use random(\"a seed\") from remotion"),
    (re.compile(r"\bset(?:Timeout|Interval)\s*\(|\brequestAnimationFrame\s*\("),
     "uses a timer. A frame is drawn from useCurrentFrame() alone"),
    (re.compile(r"@keyframes\b|(?<![\w.])animation(?:Name)?\s*:\s*[\"'`]|(?<![\w.])transition\s*:\s*[\"'`]|\banimate-[a-z]"),
     "animates with CSS, which the renderer does not play. Work the value out from useCurrentFrame()"),
    (re.compile(r"\buseFrame\s*\("),
     "uses useFrame, which runs on the browser's clock. Pass the frame into the 3D parts"),
    (re.compile(r"\bfetch\s*\(|\bXMLHttpRequest\b|" + WEB_ADDRESS),
     "loads something from the network. Draw it, or use an image made with generate_image"),
)
SLOW = (
    (re.compile(r"<feTurbulence\b|<feDisplacementMap\b|\bbackdropFilter\b"),
     "uses a turbulence, displacement or backdrop filter. On a renderer without a GPU one over the whole frame can take "
     "longer to draw than everything else in the video. Draw the texture from a few still shapes"),
)


# What a scene imports (TMDEV-272). A Freestyle video is 2D unless its Allow 3D switch is on, and in either
# position it never mounts a 3D style's world, so two kinds of import are read from the source:
# - the 3D libraries, which every 3D scene needs (three.js, its React bindings, its post-processing passes), and
#   the installed 3D stage (scenes/installed/Stage3D), which is a canvas of them and needs no library import;
# - the Cartoon 3D engine (renderer/remotion/src/cartoon3d), which holds the Cartoon 3D and Low-Poly Skit looks.
_IMPORT = re.compile(r"""(?:\bfrom\s*|\bimport\s*\(?\s*|\brequire\s*\(\s*)["'`]([^"'`\n]+)["'`]""")
_3D_LIBRARY = re.compile(r"^(?:three(?:/.*)?|@remotion/three|@react-three/.+|postprocessing"
                         r"|(?:\.\.?/)+installed/Stage3D(?:\.tsx?)?)$")
_STYLE_WORLD = re.compile(r"(?:^|/)cartoon3d(?:/|$)")
STYLE_WORLD_ERROR = ("imports the Cartoon 3D engine, which is the look of the Cartoon 3D and Low-Poly Skit styles. A "
                     "Freestyle video never takes a style's look: a person picks one of those styles at the topic")


def imports(source: str) -> list[str]:
    """Every module a source names in an import, a dynamic import or a require, comments left out."""
    return _IMPORT.findall(_COMMENT.sub(" ", source))


def uses_3d(source: str) -> bool:
    """Whether a source imports a 3D library, which is what makes a scene a 3D one."""
    return any(_3D_LIBRARY.match(m.strip()) for m in imports(source))


def three_d_errors(name: str, source: str, refusal: str) -> list[str]:
    """Why a Freestyle video's file may not be as it is, as far as 3D goes: it imports a 3D style's engine
    (always refused), or it imports a 3D library while 3D is not allowed for the video (`refusal` says why,
    "" when it is allowed)."""
    found = [m.strip() for m in imports(source)]
    out = []
    if any(_STYLE_WORLD.search(m) for m in found):
        out.append(f"Scene '{name}' {STYLE_WORLD_ERROR}.")
    libs = sorted({m for m in found if _3D_LIBRARY.match(m)})
    if libs and refusal:
        out.append(f"Scene '{name}' is a 3D scene (it imports {', '.join(libs)}). {refusal}")
    return out


# A camera placed by hand has put a 3D video's subject under the captions and against the frame's edge (TMDEV-272).
# frameOn (scenes/installed/stage3dCamera.ts) frames a subject whole in the clear part of the frame, so a 3D video
# that never calls it is told. A warning: a camera worked out some other way can be a good one.
_FRAME_ON = re.compile(r"\bframeOn\s*\(")
FRAMING_WARNING = (
    "This video is filmed in 3D and none of its cameras is framed with frameOn. Cameras placed by hand have put "
    "the subject under the captions and against the frame's edge. Frame the keys of each move with "
    "frameOn({subject, radius, from}), or look at every scene's stills for a subject under the captions (the band "
    "from 0.73 to 0.83 of the frame's height) before the judges do: they fail a frame whose captions cross its subject.")


def framing_warnings(sources) -> list[str]:
    """What a Freestyle video is told about how its 3D scenes are framed, from all of its files together: one
    warning when it has a 3D scene and no file calls frameOn."""
    sources = list(sources)
    if any(uses_3d(s) for s in sources) and not any(_FRAME_ON.search(_COMMENT.sub(" ", s)) for s in sources):
        return [FRAMING_WARNING]
    return []


# A scene is drawn again for every frame. An object built with `new` inside a 3D element's `args` makes the element
# again each time, and whatever was set on it once (the places of an instanced mesh, in an effect) is gone from the
# second frame on. A still is the first draw, so no still shows it: a finished video lost a hall's columns that way
# (TMDEV-272). The frame judge measures it (mcp/stillness.py); this names the usual cause when the file is checked.
REBUILT = (
    (re.compile(r"\bargs\s*=\s*\{\s*\[[^\]]*?\bnew\s"),
     "builds an object with `new` inside `args`, so the thing it belongs to is made again on every frame. That is slow, "
     "and whatever an effect or a ref set on it once (the places of an instanced mesh) is lost from the second frame "
     "on, which no still shows and the finished video does. Build the object once in useMemo and pass that"),
)

# Captions over a filmed place need something that parts the words from the picture (TMDEV-272): a finished video's
# white captions with a soft shadow could not be read over a bright honeycomb.
_WEAK_CAPTIONS = ("shadow", "none")
CAPTION_WARNING = (
    "This video is filmed in 3D and its captions have subtitles.background \"{background}\", which puts nothing "
    "between the words and the picture. Over a bright or busy part of a place they cannot be read. Use \"outline\" "
    "(a thick dark edge round each letter) or \"pill\" (a plate behind the words), unless every scene keeps the "
    "caption band (0.73 to 0.83 of the frame's height) dark and calm: the judges fail a frame whose captions are hard "
    "to read.")


def caption_warnings(sources, config) -> list[str]:
    """What a Freestyle video filmed in 3D is told about its captions' look: one warning when they have neither a
    plate nor an outline."""
    subtitles = config.get("subtitles") if isinstance(config, dict) else None
    background = subtitles.get("background") if isinstance(subtitles, dict) else None
    if background in _WEAK_CAPTIONS and subtitles.get("enabled") is not False and any(uses_3d(s) for s in sources):
        return [CAPTION_WARNING.format(background=background)]
    return []


def _found(rules, name: str, source: str) -> list[str]:
    text = _COMMENT.sub(" ", source)
    return [f"Scene '{name}' {why}." for rx, why in rules if rx.search(text)]


def errors(name: str, source: str) -> list[str]:
    return _found(ERRORS, name, source)


def addresses(name: str, strings) -> list[str]:
    """The strings a scene is given in the config that are web addresses: the source that receives one never spells it."""
    return [f"Scene '{name}' is given {s[:80]!r}, a web address. Nothing may be loaded while a video renders."
            for s in strings if _ADDRESS.search(s.strip())]


def slow(name: str, source: str) -> list[str]:
    return _found(SLOW, name, source)


def rebuilt(name: str, source: str) -> list[str]:
    return _found(REBUILT, name, source)
