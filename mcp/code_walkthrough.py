"""Code Walkthrough (TMDEV-262): the checks a Code Walkthrough scene-config
must pass before it is written.

A Code Walkthrough video is one installed `CodeScenes` scene spanning every
frame. Its `props.codeWalkthrough` holds `cards`: each card is one snippet in
the shape of a Code Scenes insert (language, optional file and tag, one to
four steps that change the code, move the highlight, open an error callout or
show an output pane), plus the frame it starts on. The renderer draws the cards
as one editor with a camera: a card whose code is a version of the one before
carries on from it, any other is a cut. The component is the Code Scenes one
(renderer/remotion/src/scenes/installed/CodeScenes.tsx, which hands the cards to
codeScenes/Walkthrough.tsx); the data contract is codeScenes/contract.ts.

Each card is checked by mcp/code_scenes.py::check_insert, as an insert-shaped
entry, so a card obeys every rule an insert does: the same limits, the same
step timing, the same font and header fit. This module adds the whole-video
rules: card 1 starts at frame 0 with its code on screen, card starts land on
words and never inside an insert window, a card is never cut before it can be
read, nothing stays still for long, and the last card ends on its final code,
highlighted, with its output pane.

An output pane is checked against a real run in the sandbox like an insert's
(code_scenes.output_check), but only the last pane of each card and at most
RUN_CAP runs for the whole config, so writing the config stays bounded; the
last card's pane is run first. Any other pane is left to the AI review.

Keep in sync: WALKTHROUGH mirrors contract.ts; both sides run the shared case
in tests/fixtures/code_scenes_contract.json.

Free of the database and of I/O: the caller passes the config, the narration's
fps, word start frames and words, the config's insert windows (`quiet`), the
narration's voiced pauses (`silences`) and the sandbox runner (`run`).
"""
from __future__ import annotations

import code_scenes
from quiet_windows import merged, window_at, window_text

SCENE_SRC = code_scenes.SCENE_SRC
PROPS_KEY = "codeWalkthrough"
STYLE_ID = "code_walkthrough"

WALKTHROUGH = code_scenes.WALKTHROUGH
CARD_KEYS = {"start"} | code_scenes.DATA_KEYS
MAX_ERRORS = code_scenes.MAX_ERRORS
# The most sandbox runs one config may cost.
RUN_CAP = 6


def _int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _seq(v) -> list:
    return v if isinstance(v, list) else []


def is_scene(scene) -> bool:
    return isinstance(scene, dict) and scene.get("src") == SCENE_SRC


def check_scene_use(visual_style: str, scenes: list) -> str:
    """The whole-video rule: a Code Walkthrough video is exactly the one
    CodeScenes scene, and in any other style the component is not a scene
    (code_scenes.check_scene_use says so). "" when the scenes obey it."""
    if (visual_style or "").strip() != STYLE_ID:
        return ""
    uses = [s for s in scenes or [] if is_scene(s)]
    if len(scenes or []) != 1 or not uses or uses[0].get("type") != "generated" \
            or uses[0].get("source") != "installed":
        return ("A Code Walkthrough video is exactly one scene: {\"type\": \"generated\", \"source\": "
                "\"installed\", \"src\": \"CodeScenes\", \"startFrame\": 0, \"durationInFrames\": "
                "<totalFrames>, \"props\": {\"codeWalkthrough\": {\"cards\": [...]}}}. Put every snippet in its cards.")
    return ""


def _data(config: dict) -> dict:
    scenes = _seq(config.get("scenes"))
    props = scenes[0].get("props") if scenes and isinstance(scenes[0], dict) else None
    data = props.get(PROPS_KEY) if isinstance(props, dict) else None
    return data if isinstance(data, dict) else {}


def entries(config: dict) -> list[dict]:
    """Each card as an insert-shaped entry (what code_scenes.check_insert
    reads): the card's window and its data under `props.codeScenes`. Cards
    with a start that is not a whole number, or that does not increase, are
    left out."""
    total = config.get("totalFrames")
    cards = [c for c in _seq(_data(config).get("cards")) if isinstance(c, dict) and _int(c.get("start"))]
    out = []
    for c, nxt in zip(cards, [n["start"] for n in cards[1:]] + [total]):
        if not _int(nxt) or nxt <= c["start"]:
            continue
        out.append({"startFrame": c["start"], "durationInFrames": nxt - c["start"],
                    "props": {code_scenes.PROPS_KEY: {k: v for k, v in c.items() if k != "start"}}})
    return out


# Frames after a step starts that its change, the camera's move and the lines dropping into the output pane take
# to settle (codeScenes/plan.ts: CHANGE, MOVE and FALL). The audit measures text at rest.
SETTLE_FRAMES = 44


def scene_windows(config: dict) -> list[tuple[int, int]]:
    """(settled, end) of every step of every card, for the text-layout audit to
    sample each once the step's morph and pane are in. [] when the config is
    not a Code Walkthrough."""
    scenes = _seq(config.get("scenes"))
    if len(scenes) != 1 or not is_scene(scenes[0]):
        return []
    return [(min(a + SETTLE_FRAMES, b - 1), b) for e in entries(config) for a, b in code_scenes.insert_step_windows(e)]


def event_frames(config: dict) -> list[int]:
    """Every frame something visible starts: each card's start and each of its
    steps, for the picture checks."""
    frames = []
    for c in _seq(_data(config).get("cards")):
        if isinstance(c, dict):
            frames.append(c.get("start"))
            frames += [s.get("at") for s in _seq(c.get("steps")) if isinstance(s, dict)]
    return [f for f in frames if _int(f)]


def first_frame_problem(data: dict) -> str | None:
    """Why the first frame shows no code, or None. The validator refuses what
    this finds; it is the warning of the first-frame check on a config that
    was written before."""
    cards = _seq(data.get("cards"))
    steps = _seq(cards[0].get("steps")) if cards and isinstance(cards[0], dict) else []
    first = steps[0] if steps and isinstance(steps[0], dict) else {}
    if not isinstance(first.get("code"), str) or not first["code"].strip():
        return "card 1 has no code on its first step, so the video opens on an empty card. Put the code on step 1"
    if first.get("reveal") == "type":
        return ("card 1 types its code in, so the video opens on a card with one line. Show the whole code at "
                "once on card 1")
    return None


def check(config: dict, fps: int, word_starts: list[int], words: list[str], quiet=(), run=None,
          silences=()) -> list[str]:
    """Every problem with the config, one sentence each (at most MAX_ERRORS),
    or [] when it may be written. A value of the wrong type is reported with
    the problems found before it, never raised."""
    out: list[str] = []
    try:
        return _check(config, fps, word_starts, words, quiet, run, silences, out)
    except (TypeError, KeyError, AttributeError, IndexError, ValueError):
        return out[:MAX_ERRORS - 1] + ["A field holds a value of the wrong type (a list or an object where a name, a "
                                       "number or true/false belongs); compare the config with the skill's contract."]


def _check(config, fps, word_starts, words, quiet, run, silences, errors) -> list[str]:
    def err(msg: str) -> None:
        if len(errors) < MAX_ERRORS:
            errors.append(msg)

    total = config.get("totalFrames")
    scenes_cfg = _seq(config.get("scenes"))
    use = check_scene_use(STYLE_ID, scenes_cfg)
    if use:
        return [use]
    scene = scenes_cfg[0]
    if not _int(total) or total <= 0:
        return ["totalFrames must be a positive whole number."]
    if scene.get("startFrame") != 0 or scene.get("durationInFrames") != total:
        err(f"The {SCENE_SRC} scene must start at frame 0 and last totalFrames ({total}) frames.")
    props = scene.get("props")
    data = props.get(PROPS_KEY) if isinstance(props, dict) else None
    if not isinstance(data, dict):
        return errors + [f"The scene's props must hold {PROPS_KEY!r}: {{\"cards\": [...]}}."]
    if set(data) != {"cards"}:
        err(f"{PROPS_KEY} holds one key, cards (not {sorted(set(data) - {'cards'})}).")
    cards = data.get("cards")
    if not isinstance(cards, list) or not 1 <= len(cards) <= WALKTHROUGH["maxCards"]:
        return errors + [f"cards must list 1 to {WALKTHROUGH['maxCards']} cards, one per snippet."]
    if not all(isinstance(c, dict) for c in cards):
        return errors + ["Every card must be an object {start, lang, file, tag, steps}."]
    starts = [c.get("start") for c in cards]
    if not all(_int(v) for v in starts):
        return errors + ["Every card needs a whole-number start frame."]
    if starts[0] != 0:
        err("The first card must start at frame 0: the video opens on its code.")
    if any(b <= a for a, b in zip(starts, starts[1:])) or starts[-1] >= total:
        return errors + ["Card starts must increase and stay inside the video."]
    ends = starts[1:] + [total]
    quiet = list(quiet or ())
    snaps = sorted(set(word_starts))
    snap = code_scenes.WORD_SNAP_FRAMES

    cards_ok: list[bool] = []
    for i, c in enumerate(cards):
        where = f"Card {i + 1}"
        before = len(errors)
        extra = sorted(set(c) - CARD_KEYS)
        if extra:
            err(f"{where} has unknown keys {extra}; a card holds start, lang, file, tag and steps.")
        if i and snaps and min(abs(starts[i] - w) for w in snaps) > snap:
            nearest = min(snaps, key=lambda w: abs(starts[i] - w))
            err(f"{where} starts at frame {starts[i]}, which is not on a word: start a card on the word that "
                f"opens its snippet (the nearest word starts at {nearest}).")
        if ends[i] - starts[i] < WALKTHROUGH["minCardFrames"]:
            err(f"{where} lasts {ends[i] - starts[i]} frames; a card needs at least "
                f"{WALKTHROUGH['minCardFrames']} frames ({WALKTHROUGH['minCardFrames'] / fps:.1f} s) to be read. "
                "Keep the snippet on one card, or merge the two.")
        w = window_at(starts[i], quiet)
        if i and w:
            err(f"{where} starts at frame {starts[i]}, inside an insert ({window_text(w)}), where the card is hidden; "
                f"start it at {w[1]} or before {w[0]}.")
        steps = c.get("steps")
        if i == 0 and isinstance(steps, list) and steps and isinstance(steps[0], dict) \
                and steps[0].get("reveal") is not None:
            err("Card 1 shows its code at once: leave reveal out of its first step, so the video never opens on "
                "a card with one line.")
        for s in steps if isinstance(steps, list) else []:
            at = s.get("at") if isinstance(s, dict) else None
            w = window_at(at, quiet) if _int(at) and at != starts[i] else None
            if w:
                err(f"{where}: a step starts at frame {at}, inside an insert ({window_text(w)}), where the card is "
                    f"hidden; time it to a word at {w[1]} or later, or before {w[0]}.")
                break
        # Each card is an insert-shaped entry: every insert rule applies, with the walkthrough's own
        # stillness limit; a voiced pause or an insert window is not stillness.
        entry = {"startFrame": starts[i], "durationInFrames": ends[i] - starts[i],
                 "props": {code_scenes.PROPS_KEY: {k: v for k, v in c.items() if k != "start"}}}
        for problem in code_scenes.check_insert(entry, fps, word_starts, words, None,
                                                max_still=WALKTHROUGH["maxStillSeconds"],
                                                silences=merged(silences, quiet), subject="card"):
            err(f"{where}: {problem}")
        cards_ok.append(len(errors) == before)

    # The payoff: the last card ends on its final code, highlighted, with what it prints.
    if cards_ok[-1]:
        steps = cards[-1]["steps"]
        pane = code_scenes.output_from(steps, len(steps) - 1)
        shown = steps[pane]["output"] if pane is not None else None
        if not steps[-1].get("focus"):
            err(f"Card {len(cards)}'s last step must highlight the lines the payoff is about (focus): the video "
                "ends on them.")
        if not (isinstance(shown, dict) and isinstance(shown.get("lines"), list)
                and any(isinstance(x, str) and x.strip() for x in shown["lines"])):
            err(f"Card {len(cards)}'s last step must show an output pane with what the final code prints (output "
                "with at least one line), unchanged from the step that opened it: the video ends on it.")

    # Real runs, last card first, one pane per card, at most RUN_CAP for the config.
    if run is not None and not errors:
        runs = [0]

        def capped(language, code):
            if runs[0] >= RUN_CAP:
                return None
            runs[0] += 1
            return run(language, code)

        for i in range(len(cards) - 1, -1, -1):
            if runs[0] >= RUN_CAP:
                break
            steps = cards[i]["steps"]
            last = max((k for k in range(len(steps)) if code_scenes.output_from(steps, k) == k
                        and isinstance(steps[k].get("output"), dict)), default=None)
            if last is None:
                continue
            trimmed = [{k: v for k, v in s.items() if k != "output"} if k != last else s
                       for k, s in enumerate(steps)]
            entry = {"startFrame": starts[i], "durationInFrames": ends[i] - starts[i],
                     "props": {code_scenes.PROPS_KEY: {**{k: v for k, v in cards[i].items() if k != "start"},
                                                       "steps": trimmed}}}
            for problem in code_scenes.output_check(entry, capped):
                err(f"Card {i + 1}: {problem}")
    return errors
