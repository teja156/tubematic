"""Sound effects (TMDEV-261): which moments of a video make a sound, which sound, and how loud.

Every style shares this one model. A cue is a frame, a role and a sound from
the earshot bank (sounds stored as synthesis code, rendered when the video is
submitted by renderer/remotion/sound-tools/sfx_mix.py). Cues come from two places:

- structure, for every style: a top-level scene change, an insert coming in
  and going out, and the ending (the last spoken word);
- a style pack's optional `sound` block: events read from the style's own
  props (a prop path, the field holding the frame, an offset so the sound lands
  where the motion lands) and a palette naming the bank sound for each role.

The level belongs to the role, never to the style: an effect's loudest 50 ms
sits ROLES[role] dB from the voice's median speech level (the TMDEV-247 spike's
"medium" level raised 6 dB, chosen by the owner by ear), moved at most +/-3 dB by a
palette's gain_db. A style can pick sounds and silence roles; it cannot set
its own loudness.

Pure Python and free of I/O beyond reading the bank's id list once: the pack
checker (visual_styles), the MCP server and the gallery scan all import it,
and none of them may need numpy.
"""
import itertools
import json
import math
import pathlib
import re

from . import inserts as tinserts

# Role -> dB against the voice's median speech level (loudest 50 ms of the effect). The owner chose these by
# ear on 2026-11-20: the spike's "medium" level raised 6 dB (medium sounded too low in the finished mix).
ROLES = {
    "payoff_hit": 3, "drop": 1, "threat": 0, "stamp": 0, "message_in": 0, "tear": -1,
    "check": -2, "cross": -2, "message_sent": -2, "glitch_cut": -3, "insert_in": -3, "ending": -3,
    "pop_in": -4, "swap": -5, "bubble": -6, "zoom": -6, "insert_out": -7, "mark": -7,
    "cut": -8, "glitch_tail": -8, "slide": -9, "label": -9, "step": -10, "ring": -10,
    "route": -10, "exit": -10, "scene_change": -10, "move": -11, "connector": -12,
}

# Where a sound's frame sits on the take: its attack (onset) or its loudest moment (peak).
ALIGNS = ("onset", "peak")


def _p(sid: str, align: str = "onset", **knobs) -> dict:
    return {"id": sid, "align": align, **knobs}


# The sound each role makes when a style's palette does not name one (the spike's choices).
DEFAULT_PALETTE = {
    "payoff_hit": _p("cut_hit/punch"), "drop": _p("knock/desk"), "threat": _p("cut_hit/sub"),
    "stamp": _p("shutter/snap"), "message_in": _p("pro_notify/ding_2045"), "tear": _p("swipe/paper", "peak"),
    "check": _p("pro_notify/ding_1930"), "cross": _p("knock/snap"), "message_sent": _p("pro_pop/thup"),
    "glitch_cut": _p("glitch/mid", "peak"), "insert_in": _p("swipe/glide", "peak"),
    "ending": _p("mallet/marimba", pitch="G4"), "pop_in": _p("pro_pop_in/round"), "swap": _p("toggle/micro"),
    "bubble": _p("pro_pop/tink"), "zoom": _p("whoosh_fast/tight", "peak"), "insert_out": _p("swipe/flick", "peak"),
    "mark": _p("swipe/cloth", "peak"), "cut": _p("fit/land.light/fingertip_book"),
    "glitch_tail": _p("pro_glitch/sparse"), "slide": _p("swish/soft", "peak"), "label": _p("pro_pop/tink"),
    "step": _p("swish/flick", "peak"), "ring": _p("swipe/cloth", "peak"), "route": _p("swipe/glide", "peak"),
    "exit": _p("pro_zip/down", "peak"), "scene_change": _p("swish/soft", "peak"), "move": _p("swish/stick", "peak"),
    "connector": _p("swipe/flick", "peak"),
}

# A cue this many frames or fewer from a louder one is dropped: two sounds on one motion read as a mistake.
# Structural cues (STRUCTURAL) are never dropped and never drop another: they mark the cut itself.
SPACING_FRAMES = 3
STRUCTURAL = ("scene_change", "insert_in", "insert_out", "ending")
MAX_IDS = 4
NUDGE_DB = 3.0
OFFSET_RANGE = (-30, 90)
MAX_EVENTS = 40
# A video's cues are capped: a package's event paths walk lists its own schema sizes, and the walk runs in
# the MCP process, before the engine's timeout applies. Ten cues a second over three minutes is far past any style.
MAX_CUES = 1800
# ...and so is the walk itself: an event whose `when` matches nothing yields no cue but still visits every item.
MAX_VISITS = 50000
CLOCKS = ("scene", "video")

BANK_IDS = frozenset(json.loads((pathlib.Path(__file__).resolve().parent / "sfx_bank_ids.json")
                                .read_text(encoding="utf-8")))

_NAME = r"[A-Za-z_][A-Za-z0-9_]*"
PATH_RE = re.compile(rf"{_NAME}(\[\])?(\.{_NAME}(\[\])?)*")
FIELD_RE = re.compile(_NAME)
_EVENT_KEYS = {"path", "frame", "offset", "role", "when"}
_SOUND_KEYS = {"clock", "events", "palette"}
_PALETTE_KEYS = {"id", "align", "dur", "pitch", "gain_db"}
_PITCH_RE = re.compile(r"[A-G][#b]?[0-8]")


def check_sound(block, fail) -> None:
    """Refuse a malformed `sound` block through the pack checker's fail()."""
    if not isinstance(block, dict) or not block:
        fail("sound, when present, must be an object with events and/or palette")
    extra = set(block) - _SOUND_KEYS
    if extra:
        fail(f"sound has only the keys {sorted(_SOUND_KEYS)} (not {sorted(extra)})")
    if block.get("clock", "scene") not in CLOCKS:
        fail(f"sound.clock must be one of {CLOCKS}: frames counted from the scene's start or the video's")
    events = block.get("events", [])
    if not isinstance(events, list) or len(events) > MAX_EVENTS:
        fail(f"sound.events must be a list of at most {MAX_EVENTS} events")
    for i, ev in enumerate(events):
        where = f"sound.events[{i}]"
        if not isinstance(ev, dict) or set(ev) - _EVENT_KEYS or not {"path", "role"} <= set(ev):
            fail(f"{where} must be {{path, role}} plus optional frame, offset and when")
        if not isinstance(ev["path"], str) or not PATH_RE.fullmatch(ev["path"]):
            fail(f"{where}.path must be prop keys joined by dots, [] after a key that holds a list "
                 f"(for example \"card.lines[]\")")
        if "frame" in ev and not (isinstance(ev["frame"], str) and FIELD_RE.fullmatch(ev["frame"])):
            fail(f"{where}.frame must name the field that holds the frame (leave it out when the path "
                 f"ends on the frame numbers themselves)")
        off = ev.get("offset", 0)
        if not isinstance(off, int) or isinstance(off, bool) or not OFFSET_RANGE[0] <= off <= OFFSET_RANGE[1]:
            fail(f"{where}.offset must be a whole number of frames from {OFFSET_RANGE[0]} to {OFFSET_RANGE[1]}")
        if ev["role"] not in ROLES:
            fail(f"{where}.role must be one of {sorted(ROLES)}")
        when = ev.get("when", {})
        if not isinstance(when, dict) or any(not FIELD_RE.fullmatch(str(k)) for k in when):
            fail(f"{where}.when must map field names to a value or a list of values (null = field absent)")
        for value in when.values():
            for v in value if isinstance(value, list) else [value]:
                if not (v is None or isinstance(v, (str, int, float, bool))):
                    fail(f"{where}.when values must be strings, numbers, true/false or null")
    palette = block.get("palette", {})
    if not isinstance(palette, dict):
        fail("sound.palette must map roles to a bank sound")
    for role, entry in palette.items():
        where = f"sound.palette.{role}"
        if role not in ROLES:
            fail(f"{where}: unknown role (roles are {sorted(ROLES)})")
        if entry is None:
            continue  # the role is silent in this style
        if isinstance(entry, str):
            fail(f"{where} must be {{\"id\": ...}} or null; own sound files are not supported, "
                 f"name a sound from the bank")
        if not isinstance(entry, dict) or set(entry) - _PALETTE_KEYS or "id" not in entry:
            fail(f"{where} must be {{id}} plus optional align, dur, pitch and gain_db, or null to silence it "
                 f"(id may list up to {MAX_IDS} bank sounds, used in turn)")
        ids = entry["id"] if isinstance(entry["id"], list) else [entry["id"]]
        if not ids or len(ids) > MAX_IDS:
            fail(f"{where}.id must be one bank sound id, or a list of up to {MAX_IDS} taken in turn")
        for sid in ids:
            if not isinstance(sid, str) or sid not in BANK_IDS:
                fail(f"{where}.id {sid!r} is not a bank sound; own sound files are not supported "
                     f"(the bank's ids are listed in the create-style skill's reference/sounds.md)")
        if entry.get("align", "onset") not in ALIGNS:
            fail(f"{where}.align must be one of {ALIGNS}")
        dur = entry.get("dur")
        if dur is not None and (not isinstance(dur, (int, float)) or isinstance(dur, bool) or not 0.02 <= dur <= 4):
            fail(f"{where}.dur must be a length in seconds from 0.02 to 4")
        pitch = entry.get("pitch")
        if pitch is not None and not (isinstance(pitch, str) and _PITCH_RE.fullmatch(pitch)):
            fail(f"{where}.pitch must be a note name such as \"G4\"")
        gain = entry.get("gain_db", 0)
        if not isinstance(gain, (int, float)) or isinstance(gain, bool) or not math.isfinite(gain) \
                or abs(gain) > NUDGE_DB:
            fail(f"{where}.gain_db must be a number from -{NUDGE_DB:g} to {NUDGE_DB:g}: the level belongs to the role")


def path_root(path: str) -> str:
    """The first prop key of an event path ("card" for "card.lines[]")."""
    return path.split(".", 1)[0].removesuffix("[]")


def _walk(node, parts, budget):
    """Every element a path reaches from `node` (a scene's props). Each list item visited spends one of
    budget[0]; the walk stops when it is spent."""
    if not parts:
        yield node
        return
    head, rest = parts[0], parts[1:]
    many = head.endswith("[]")
    value = node.get(head.removesuffix("[]")) if isinstance(node, dict) else None
    if many:
        if budget[0] <= 0 or not isinstance(value, list):
            return
        for item in value:  # checked after each visit, so a spent budget fetches no further item
            budget[0] -= 1
            yield from _walk(item, rest, budget)
            if budget[0] <= 0:
                return
    elif value is not None:
        yield from _walk(value, rest, budget)


def _matches(element, when: dict) -> bool:
    for field, wanted in when.items():
        options = wanted if isinstance(wanted, list) else [wanted]
        have = element.get(field) if isinstance(element, dict) else None
        if have not in options:
            return False
    return True


def _frame_of(element, field):
    value = element if field is None else (element.get(field) if isinstance(element, dict) else None)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return value


def event_frames(block: dict, props: dict, origin: int, budget=None):
    """(frame, role) for every event of a `sound` block in one scene's props.
    `origin` is the scene's first video frame; a "video" clock ignores it. `budget` ([n], shared across
    a video's scenes) caps the list items walked."""
    budget = budget if budget is not None else [MAX_VISITS]
    base = 0 if block.get("clock", "scene") == "video" else origin
    for ev in block.get("events", []):
        for el in _walk(props, ev["path"].split("."), budget):
            if not _matches(el, ev.get("when", {})):
                continue
            frame = _frame_of(el, ev.get("frame"))
            if frame is not None:
                yield int(round(base + frame + ev.get("offset", 0))), ev["role"]


def _sound(role: str, palette: dict):
    """The palette entry for a role (the style's, else the default), or None when silenced."""
    entry = palette[role] if role in palette else DEFAULT_PALETTE[role]
    if entry is None:
        return None
    return {"id": entry["id"], "align": entry.get("align", "onset"), "dur": entry.get("dur"),
            "pitch": entry.get("pitch"), "level_db": ROLES[role] + entry.get("gain_db", 0)}


def cues(config: dict, timeline: dict, main_pack, insert_pack_for) -> list[dict]:
    """The video's cues: [{frame, role, id, align, dur, pitch, level_db}], by frame.

    main_pack is the video style's pack (None for Freestyle or mixed scenes);
    insert_pack_for(style) gives an insert style's pack."""
    total = int(config.get("totalFrames") or timeline.get("totalFrames") or 0)
    main_sound = (main_pack or {}).get("sound") or {}
    palette = main_sound.get("palette", {})
    # (frame, role, palette). Structural cues are kept apart so a style's events can never crowd them out.
    structural, events, budget = [], [], [MAX_VISITS]

    def add_events(block, props, start, pal):
        room = max(0, MAX_CUES - len(events))
        events.extend((f, r, pal) for f, r in itertools.islice(event_frames(block, props, start, budget), room))

    scenes = [s for s in config.get("scenes") or [] if isinstance(s, dict)]
    for i, scene in enumerate(scenes):
        start = int(scene.get("startFrame") or 0)
        if i > 0:
            structural.append((start, "scene_change", palette))
        if main_sound and isinstance(scene.get("props"), dict):
            add_events(main_sound, scene["props"], start, palette)

    t = tinserts.TRANSITION_FRAMES.get(config.get("insertTransition") or "cut", 0) // 2
    for ins in config.get("inserts") or []:
        if not isinstance(ins, dict):
            continue
        start, length = int(ins.get("startFrame") or 0), int(ins.get("durationInFrames") or 0)
        # the way in runs over the n frames before the window and the way out over the n after it
        # (renderer/remotion/src/inserts/transitions.ts): each sound sits halfway through its transition
        structural.append((start - t, "insert_in", palette))
        structural.append((start + length + t, "insert_out", palette))
        own = (insert_pack_for(ins.get("style") or "") or {}).get("sound") or {}
        if own and isinstance(ins.get("props"), dict):
            add_events(own, ins["props"], start, own.get("palette", {}))

    words = [w for w in timeline.get("words") or [] if isinstance(w, dict) and "endFrame" in w]
    if words:
        structural.append((int(words[-1]["endFrame"]), "ending", palette))

    raw = structural + events  # events are capped as they are walked (add_events)
    out, turns = [], {}
    for frame, role, pal in sorted(raw, key=lambda r: r[0]):
        if not 0 < frame < total:  # nothing on the very first frame or past the end
            continue
        snd = _sound(role, pal)
        if snd:
            ids = snd["id"] if isinstance(snd["id"], list) else [snd["id"]]
            n = turns[(role, id(pal))] = turns.get((role, id(pal)), -1) + 1
            out.append({"frame": frame, "role": role, **snd, "id": ids[n % len(ids)]})
    return _spaced(sorted(out, key=lambda c: (c["frame"], -c["level_db"])))


def _spaced(cues_by_frame: list[dict]) -> list[dict]:
    """Drop an event cue within SPACING_FRAMES of a kept event cue at least as loud: the loudest
    are placed first, and of equals the earlier one."""
    kept = []
    for c in sorted(cues_by_frame, key=lambda c: (-c["level_db"], c["frame"])):
        if c["role"] in STRUCTURAL or not any(
                o["role"] not in STRUCTURAL and abs(o["frame"] - c["frame"]) <= SPACING_FRAMES for o in kept):
            kept.append(c)
    return sorted(kept, key=lambda c: (c["frame"], -c["level_db"]))
