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
