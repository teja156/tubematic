"""The frame judge (TMDEV-263): every video is judged before it is queued.

The author of a video looks at its frames with preview_frames, but an author
passes its own work. The judge is somebody else: fresh subagents that see
only stills of the composed video, each paired with the words the narrator is
saying at that moment, and answer two questions for every still. Does the
picture show what is being said, and is the frame free of defects (overlap,
clipping, an empty frame, a broken image, another style's look)?

It is the Cartoon 3D beat gate (mcp/cartoon.py) made general. The 3D worlds
keep that gate, which knows their beats; every other video takes this one.
Two judges must agree on every frame, a frame they split on goes to a third,
and submit_render refuses a video without a pass.

A frame can pass on its own sentence while the video as a whole drifts from
its subject: a stand-in on every frame, or the planned picture never drawn. So
each judge also answers for the whole video (TMDEV-270): do the pictures, taken
together, match the narration, and, for a Freestyle video, is the idea it was
written from on screen? A style used to keep the pictures on one track; a video
with no style has only this. Both answers are decided like a frame is.

Separate stills cannot show that nothing moved between them, so each round also
measures how long the screen stays the same (stillness.py, TMDEV-265). A video
that stands still too long fails the round like a frame the judges failed, and
the findings are listed together. A video that could not be measured is judged
on its stills alone, and the status says so.

A video filmed in 3D (a Freestyle video with 3D scenes, TMDEV-272) is held to more, because each was a fault a
person saw in a finished one: the captions lay across the subject, a third of the frame was a black void, a figure
that filled the frame was a capsule with a ball on it or a toy, captions could not be read over a bright honeycomb,
and a canal looked like a model on a table. The judges are told of the five as defects of a frame
(THREE_D_DEFECTS), and the strip that measures stillness also measures how much of the frame is plain black
(stillness.py). A stretch that is found empty fails the round like a still one. Its stills are drawn as the video
plays them (after the frame before), and the strip also finds a frame that the playing video draws differently
from a frame drawn alone, which no still can show: that fails the round too.

A video that the judges fail MAX_ROUNDS times is handed to a person instead of
being held: submit_render lets it through and says so, with the open
findings, so a video the agent cannot fix reaches a human and never loops.
A round the author leaves after a judge failed a frame, by changing the video
before the judges have decided, is a failed round too: the limit would
otherwise never be reached by an author that fixes after the first judge.

The stills are drawn by frame_preview into <video>/preview/judge/, which the
stills server already accepts. The record is one JSON file there. The verdict
is keyed to the scene-config, the timeline and the video's own scene source,
so anything that changes the picture is judged again.

Free of the database: the caller passes what it read from it.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import cartoon
import frame_preview
import stillness
from tubematic_core import inserts as tinserts
from tubematic_core import jobfiles as tjobs

JUDGE_DIR = "judge"
RECORD_FILE = "judge.json"
MAX_FRAMES = 12
MAX_ROUNDS = 3
# Where in a segment its frame is taken: late enough that what the sentence
# builds is on screen, before the cut to the next.
SEGMENT_POINT = 0.65
# A caption fades in over its first frames (Subtitles.tsx), and every caption starts on a word. A frame
# taken this soon after a word starts is moved past it, so the judges never see a caption half faded in.
CAPTION_SETTLE = 4
ANSWER_KEYS = {"frame", "seen", "shows", "clean", "why", "fix"}
# The whole-video questions, in the order asked. "idea" is asked only of a video that has one.
NARRATION, IDEA = "narration", "idea"
VIDEO_CHECKS = (NARRATION, IDEA)
VIDEO_FAILS = {NARRATION: "the pictures do not match the narration", IDEA: "the video does not show its idea"}
VIDEO_KEYS = set(VIDEO_CHECKS) | {"why", "fix"}
TEXT_MAX_CHARS = 400

GENERIC_LOOK = (
    "- The video is drawn scene by scene in a mix of treatments (photographs, drawn figures, diagrams, text), on one "
    "ground colour throughout. A change of treatment between scenes is intended.\n"
)


# What a judge is told of a video filmed in 3D, after the defects every frame is held to.
THREE_D_DEFECTS = (
    "This video is filmed in 3D: a place with depth and light, seen through a moving camera. For it, clean is also "
    "false for any of these five:\n"
    "   a. The captions lie across the subject: across a person, an animal or a face, across the thing the narrator "
    "is naming, or across a label. Captions belong over ground, a floor, water, sky or a plain part of a large thing. "
    "They may cross the plain lower part of something tall, never the part the words are about.\n"
    "   b. A large part of the frame is empty: about a quarter of it or more is plain black, or one flat colour with "
    "nothing in it, above, below or beside the subject. A lit ground, a sky with haze or clouds and a wall with a "
    "surface are not empty. A black area with a few specks or stars on it is.\n"
    "   c. A person, an animal or an object that is large in the frame is built from a few bare shapes, such as a "
    "capsule for a body and a ball for a head, with none of the parts a viewer expects at that size (limbs with "
    "joints, hands, a face or a visor, clothing, the fittings of a machine), or it has its parts and still reads as "
    "a toy or a game piece: a big round head, a body of one tube, cone or box, short thick limbs, a shiny finish "
    "in bright flat colours, a stiff pose. A figure that is small or far away may be simple, but a crowd of "
    "cones or pegs is a defect at any size.\n"
    "   d. The captions are hard to read: the picture behind the words is bright, patterned or busy and nothing "
    "parts the words from it, so a viewer on a phone would have to look twice. Read the caption as that viewer "
    "would, at a glance.\n"
    "   e. The place reads as a model on a table and not as a place: land or water that ends at a cut edge or a "
    "slab that stands in empty sea or space, the whole of a large place seen small from above with no horizon, "
    "ground or water of one plain colour, nothing in the frame that gives its size (people, doors, windows, "
    "trees with trunks), or a blurred foreground and distance that make a wide view look like a miniature. A "
    "view from the air with a horizon, haze and a textured ground that runs out of the frame is a place.\n"
)


class JudgeError(Exception):
    """A refusal with a reason the caller can act on."""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _folder(jobs_dir, video_id: str) -> Path:
    return cartoon._below(jobs_dir, video_id, frame_preview.PREVIEW_DIR, JUDGE_DIR)


def frame_file(jobs_dir, video_id: str, frame: int) -> Path:
    """The still of one frame the judges were asked about: a frame of the
    current record, never a picture an older round left in the folder."""
    listed = [f.get("frame") for f in _read(jobs_dir, video_id).get("frames") or [] if isinstance(f, dict)]
    if isinstance(frame, bool) or not isinstance(frame, int) or frame not in listed:
        raise JudgeError("frame must be one of the frame numbers the judge prompt lists"
                         + (f" ({', '.join(map(str, listed))})" if listed else ""))
    return _folder(jobs_dir, video_id) / f"f{frame:04d}.png"


def note_read(jobs_dir, video_id: str, frame: int) -> None:
    """Remember that a still was opened since the last judge recorded. record
    asks for every frame to have been opened, so answers cannot be recorded
    for stills nobody looked at. It cannot tell who looked: that a judge is a
    fresh subagent is the skills' rule, as it is for the 3D beat gate."""
    lock = cartoon._lock_for(video_id)
    if not lock.acquire(timeout=cartoon.RECORD_WAIT_SECS):
        return
    try:
        rec = _read(jobs_dir, video_id)
        if rec.get("status") == "ok" and frame in [f["frame"] for f in rec.get("frames") or []] \
                and frame not in (rec.get("reads") or []):
            rec["reads"] = (rec.get("reads") or []) + [frame]
            try:
                _write(jobs_dir, video_id, rec)
            except JudgeError:
                pass
    finally:
        lock.release()


# ── What is judged ───────────────────────────────────────────────────────────

# Raised when a release changes what the round looks at or how the built-in scenes draw: a verdict given before it says
# nothing about the video the new version would render. 2: the stillness check, the cameras and the hard cuts (TMDEV-265).
# 3: the whole-video questions (TMDEV-270).
JUDGED_AS = "3"


def content_key(jobs_dir, video_id: str, scenes_dir) -> str:
    """What a verdict is about: the scene-config and timeline (and an external
    style's package), as the look step hashes them, plus every source file of
    the video's own scenes, which a rewrite changes without touching the config; and JUDGED_AS."""
    config_path, timeline_path, _audio = cartoon._job_files(jobs_dir, video_id)
    h = hashlib.sha256(f"{JUDGED_AS} {frame_preview._content_hash(config_path, timeline_path)}".encode())
    try:
        root = tjobs.scene_dir(scenes_dir, video_id)
        files = sorted(p for p in root.rglob("*") if p.is_file() and not p.is_symlink()) if root.is_dir() else []
    except (tjobs.UnsafePath, OSError):
        files = []
    for p in files:
        h.update(p.relative_to(root).as_posix().encode() + b"\0")
        h.update(p.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def _says(words: list, start: int, end: int) -> str:
    return " ".join(str(w.get("word", "")) for w in words
                    if isinstance(w, dict) and isinstance(w.get("startFrame"), int) and start <= w["startFrame"] < end).strip()


def pick_frames(config: dict, timeline: dict) -> list[dict]:
    """The frames the judges see, in time order: [{frame, what, says}]. The
    opening frame, one frame late in every narrated segment, the middle of
    every insert, and the last frame; at most MAX_FRAMES, thinning the segment
    frames evenly when there are more. A segment's or an insert's frame that
    falls on a caption fading in is moved just past it. `says` is the
    narration of the segment the frame falls in."""
    total = timeline.get("totalFrames")
    if isinstance(total, bool) or not isinstance(total, int) or total < 1:
        raise JudgeError("timeline.json has no totalFrames")
    words = timeline.get("words") if isinstance(timeline.get("words"), list) else []
    segments = [s for s in timeline.get("segments") or []
                if isinstance(s, dict) and isinstance(s.get("startFrame"), int) and isinstance(s.get("endFrame"), int)
                and s["endFrame"] > s["startFrame"]]
    if not segments:
        segments = [{"startFrame": 0, "endFrame": total}]
    bounds = [(s["startFrame"], segments[i + 1]["startFrame"] if i + 1 < len(segments) else total)
              for i, s in enumerate(segments)]

    def says_at(frame: int) -> str:
        for a, b in bounds:
            if a <= frame < b:
                return _says(words, a, b)
        return _says(words, *bounds[0]) if frame < bounds[0][0] else _says(words, *bounds[-1])

    starts = sorted({w["startFrame"] for w in words if isinstance(w, dict) and isinstance(w.get("startFrame"), int)})

    def settled(frame: int, hi: int) -> int:
        """`frame`, or the first frame after it (below `hi`) that no caption is fading in on."""
        f = frame
        while True:
            near = [w for w in starts if w <= f < w + CAPTION_SETTLE]
            if not near:
                return f
            f = near[-1] + CAPTION_SETTLE
            if f >= hi:
                return frame

    ends = {0: "the opening frame", total - 1: "the last frame"}
    mids: dict[int, str] = {}
    for e in config.get("inserts") or []:
        if isinstance(e, dict) and isinstance(e.get("startFrame"), int) and isinstance(e.get("durationInFrames"), int):
            mid = max(0, min(total - 1, e["startFrame"] + e["durationInFrames"] // 2))
            mid = settled(mid, min(total - 1, e["startFrame"] + e["durationInFrames"]))
            if mid not in ends:
                mids.setdefault(mid, "a custom scene" if e.get("style") == tinserts.CUSTOM else "an insert scene")
    # Both ends are always seen. More inserts than there is room for are thinned evenly, like the sentences.
    room = MAX_FRAMES - len(ends)
    keep = sorted(mids)
    if len(keep) > room:
        keep = [keep[int(k * len(keep) / room)] for k in range(room)]
    fixed = {**ends, **{f: mids[f] for f in keep}}
    late: dict[int, int] = {}
    for i, s in enumerate(segments):
        f = min(total - 1, s["startFrame"] + int((s["endFrame"] - s["startFrame"]) * SEGMENT_POINT))
        f = settled(f, min(total - 1, bounds[i][1]))
        if f not in fixed:
            late.setdefault(f, i)
    room = max(0, MAX_FRAMES - len(fixed))
    keep = sorted(late)
    if len(keep) > room:
        keep = [keep[int(k * len(keep) / room)] for k in range(room)]
    picked = dict(fixed)
    picked.update({f: f"sentence {late[f] + 1}" for f in keep})
    return [{"frame": f, "what": picked[f], "says": says_at(f)} for f in sorted(picked)]


# ── The record ───────────────────────────────────────────────────────────────

def _read(jobs_dir, video_id: str) -> dict:
    """The record, or {} when there is none (or it cannot be read)."""
    try:
        folder = _folder(jobs_dir, video_id)
        dir_fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fd = os.open(RECORD_FILE, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=dir_fd)
        finally:
            os.close(dir_fd)
        with os.fdopen(fd, "r", encoding="utf-8") as fh:
            rec = json.load(fh)
    except (OSError, ValueError, cartoon.CartoonError, tjobs.UnsafePath):
        return {}
    return rec if isinstance(rec, dict) else {}


def _write(jobs_dir, video_id: str, rec: dict) -> None:
    """Beside a folder handle opened without following a link, to a new name
    and renamed into place. Raises JudgeError: a verdict that cannot be kept
    would be asked for again on every submit."""
    try:
        os.close(frame_preview._open_folder(cartoon._below(jobs_dir, video_id, frame_preview.PREVIEW_DIR)))
        dir_fd = frame_preview._open_folder(_folder(jobs_dir, video_id))
        try:
            tmp = RECORD_FILE + ".tmp"
            try:
                os.unlink(tmp, dir_fd=dir_fd)
            except FileNotFoundError:
                pass
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=dir_fd)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(rec, fh)
            os.replace(tmp, RECORD_FILE, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
        finally:
            os.close(dir_fd)
    except (OSError, cartoon.CartoonError, tjobs.UnsafePath) as e:
        raise JudgeError(f"the judge's record could not be written: {e}")


# ── The verdict ──────────────────────────────────────────────────────────────

def _ok(a) -> bool:
    return bool(a.get("shows")) and bool(a.get("clean"))


def _finding(frame: int, said: dict) -> str:
    what = "does not show what is said" if not said.get("shows") else "has a defect"
    return f"frame {frame} {what}: {said.get('why', '')}" + (f" Fix: {said['fix']}" if said.get("fix") else "")


def _checks(rec: dict) -> list[str]:
    """The whole-video questions this record's judges were asked; [] on a record from before them."""
    return [c for c in rec.get("checks") or [] if c in VIDEO_CHECKS]


def _video_ok(judge: dict, check: str) -> bool:
    return bool((judge.get("video") or {}).get(check))


def _video_finding(check: str, said: dict) -> str:
    return f"{VIDEO_FAILS[check]}: {said.get('why', '')}" + (f" Fix: {said['fix']}" if said.get("fix") else "")


def _still(rec: dict) -> list[str]:
    """The stillness check's findings for the record's video; [] when it passed, could not be measured or (a record
    from before the check) was not."""
    return (rec.get("stillness") or {}).get("findings") or []


def _empty(rec: dict) -> list[str]:
    """The stretches in which part of a 3D video's frame is plain black; [] for every other video, when none was
    found, or when the strip could not be measured."""
    return (rec.get("stillness") or {}).get("empty") or []


def _played(rec: dict) -> list[str]:
    """The frames of a 3D video that the playing video draws differently from a still; [] for every other video, when
    none was found, or when the strip could not be measured."""
    return (rec.get("stillness") or {}).get("played") or []


def verdict(rec: dict) -> dict:
    """What the judges have decided for the record's frames and for the video
    as a whole, together with the stillness check: {passed, need, judges, tie,
    fails, findings, summary}. Two judges must agree on every frame and on each
    whole-video question; one they split on goes to a third and the majority
    decides. tie and fails list frame numbers, then the whole-video questions
    ("narration", "idea"). One judge that says it judged its own work (an agent
    that cannot start a subagent) decides alone, and the summary says so."""
    frames = [f["frame"] for f in rec.get("frames") or []]
    judges = rec.get("judges") or []
    n = len(judges)
    out = {"passed": False, "need": None, "judges": n, "tie": [], "fails": [], "findings": [], "summary": ""}
    if rec.get("status") == "unavailable":
        out.update(passed=True, summary="the frames could not be drawn, so nothing was judged: " + (rec.get("why") or ""))
        return out
    solo = n == 1 and bool(judges[0].get("self_judged"))
    if n == 0:
        out.update(need="two judges", summary="no judge has answered yet: two fresh judges must")
        return out
    if n == 1 and not solo:
        out.update(need="a second judge", summary="1 of 2 judges recorded: a second fresh judge must answer the same prompt")
        return out

    checks = _checks(rec)
    yes = {f: sum(_ok(j["answers"][i]) for j in judges) for i, f in enumerate(frames)}
    yes.update({c: sum(_video_ok(j, c) for j in judges) for c in checks})
    tie = [x for x in frames + checks if yes[x] * 2 == n]
    if tie:
        on = [f"frame {x}" if x in frames else f"whether {VIDEO_FAILS[x]}" for x in tie]
        out.update(need="a third judge to break the tie", tie=tie,
                   summary=f"{n} judges split on {', '.join(on)}: a third fresh judge breaks the tie")
        return out
    fails = [f for f in frames if yes[f] * 2 < n]
    findings = []
    for i, f in enumerate(frames):
        if f in fails:
            findings.append(_finding(f, next((j["answers"][i] for j in judges if not _ok(j["answers"][i])), {})))
    off = [c for c in checks if yes[c] * 2 < n]
    for c in off:
        findings.append(_video_finding(c, next((j["video"] for j in judges if not _video_ok(j, c)), {})))
    who = "the author judged its own frames (no subagent)" if solo else f"{n} judges"
    still, empty, played = _still(rec), _empty(rec), _played(rec)
    failed = ([f"frame{'s' if len(fails) > 1 else ''} {', '.join(map(str, fails))} ({who})"] if fails else []) \
        + [VIDEO_FAILS[c] for c in off] + (["the picture stands still too long"] if still else []) \
        + (["part of the frame is empty black"] if empty else []) \
        + (["the video plays differently from its stills"] if played else [])
    whole = "".join({NARRATION: ", the pictures match the narration", IDEA: " and the idea is on screen"}[c] for c in checks)
    out.update(passed=not failed, fails=fails + off, findings=findings + still + empty + played,
               summary="FAIL: " + "; ".join(failed) if failed
               else f"PASS: {who}, every one of {len(frames)} frames shows what is said and is clean{whole}")
    return out


def _left_round(rec: dict) -> dict | None:
    """The failed round an older record stands for when the video changed
    before its judges had decided: a judge had failed a frame or a whole-video
    question, or the picture stood still, so the change is the author acting on
    those findings. None
    when the round was decided (record counted it) or neither a judge nor the
    stillness check had failed anything."""
    if rec.get("status") != "ok" or not verdict(rec)["need"]:
        return None
    judges = rec.get("judges") or []
    fails, findings = [], []
    for i, f in enumerate(f["frame"] for f in rec.get("frames") or []):
        said = next((j["answers"][i] for j in judges if not _ok(j["answers"][i])), None)
        if said:
            fails.append(f)
            findings.append(_finding(f, said))
    for c in _checks(rec):
        said = next((j.get("video") for j in judges if not _video_ok(j, c)), None)
        if said:
            fails.append(c)
            findings.append(_video_finding(c, said))
    findings += _still(rec) + _empty(rec) + _played(rec)
    if not findings:
        return None
    return {"key": rec.get("key"), "at": _now(), "fails": fails, "findings": findings, "judges": len(judges)}


def _status(rec: dict, video_id: str, look: str) -> dict:
    v = verdict(rec)
    failed_rounds = len(rec.get("rounds") or [])
    out = {**v, "frames": [f["frame"] for f in rec.get("frames") or []], "failed_rounds": failed_rounds,
           "max_rounds": MAX_ROUNDS}
    if rec.get("status") == "unavailable":
        out["unavailable"] = rec.get("why") or "the frames could not be drawn"
        return out
    still = rec.get("stillness") or {}
    if still.get("status") == "unavailable":
        out["stillness"] = (f"not measured, so nothing is held against the video for it: {still.get('why')}. Look for "
                            "stretches where the picture does not change yourself."
                            + (" Nothing compared the playing video with its stills either: look at two frames of every "
                               "scene far apart for a thing that is missing or lies in a heap." if rec.get("three_d") else ""))
    elif v["need"] and _still(rec):
        out["stillness"] = _still(rec)
        out["stillness_note"] = STILLNESS_NOTE
    if still.get("status") == "ok" and still.get("why"):
        out["played_not_compared"] = still["why"]
    if v["need"] and _empty(rec):
        out["empty"] = _empty(rec)
        out["empty_note"] = EMPTY_NOTE
    if v["need"] and _played(rec):
        out["played"] = _played(rec)
        out["played_note"] = PLAYED_NOTE
    if v["need"]:
        out["judge_prompt"] = judge_prompt(video_id, rec.get("frames") or [], look,
                                           rec.get("idea") if IDEA in _checks(rec) else None, bool(rec.get("three_d")))
        out["how"] = HOW
    elif not v["passed"]:
        out["next"] = (
            f"Round {failed_rounds} of {MAX_ROUNDS} failed. " + (
                "The video goes to a person as it is: submit_render now queues it and records the open findings. "
                "Fix what you still can first; a fix is judged again."
                if failed_rounds >= MAX_ROUNDS else
                "Fix each finding in the scene-config or the scene source, look with preview_frames, then call "
                "judge_frames again: the changed video gets new stills and two new judges."))
    return out


STILLNESS_NOTE = (
    "The picture stands still too long, so this round will fail whatever the judges say. Still have both judges answer "
    "before you change anything: their findings and these are then fixed together and cost one round. A change made now "
    "counts as a failed round too."
)

EMPTY_NOTE = (
    "Part of the frame is plain black for the stretches listed, so this round will fail whatever the judges say. Still "
    "have both judges answer before you change anything: their findings and these are then fixed together and cost one "
    "round. A change made now counts as a failed round too."
)

PLAYED_NOTE = (
    "The video plays differently from its stills at the frames listed, so this round will fail whatever the judges say, "
    "and what the judges are looking at may not be what a viewer will see. Still have both judges answer before you change "
    "anything: their findings and these are then fixed together and cost one round. A change made now counts as a failed "
    "round too."
)

HOW = (
    "Start a FRESH subagent whose entire prompt is judge_prompt, verbatim, with nothing before or after it. It reads "
    "the stills and records its own answers. When it has finished, call judge_frames again: the status says whether "
    "another judge is owed (two must agree; a frame they split on goes to a third). One judge per subagent, each a "
    "new one. Never answer the prompt yourself, never edit or relay a judge's answers, never re-run a judge whose "
    "answer you dislike. A video changed after a judge failed a frame (or a still picture was found) and before the round is decided counts as a "
    "failed round. Only when your agent has no way at all to start a subagent: answer the prompt yourself once, as "
    "strictly as a stranger would, and record it with \"self_judged\": true."
)


def judge_prompt(video_id: str, frames: list[dict], look: str, idea: dict | None = None, three_d: bool = False) -> str:
    """What one judge is given. `idea` is a Freestyle video's {"opening", "middle", "payoff"}; None asks
    the whole-video narration question alone. `three_d` adds the three defects a video filmed in 3D is held to."""
    lines = [
        "You are the frame judge for a narrated vertical Short (1080x1920). You have no other context and need "
        "none. You are given still frames of the finished video, each with the words the narrator is saying at "
        "that moment. You answer two questions about each frame, then "
        + ("two questions" if idea else "one question") + " about the video as a whole. You are not the author: "
        "judge only what you see, never what was probably intended, and do not be generous.",
        "",
        "Captions (the narration's words, burned in) and a small watermark in a top corner are part of every "
        "frame and are not defects. Neither is a caption caught fading in or changing to its next words.",
        "",
        "The video's intended look. None of this is a defect:",
        look.rstrip() or GENERIC_LOOK.rstrip(),
        "",
        f"See each frame with judge_read_frame(\"{video_id}\", <frame>). For each frame answer:",
        "1. shows: does the picture show what the narrator is saying at that moment, or something a viewer "
        "connects to it at once? false when the frame is a bare title or an empty ground, shows something else, "
        "or shows the previous sentence's picture with nothing of this one.",
        "2. clean: is the frame free of visible defects? false for any of: text or shapes overlapping so that one "
        "cannot be read; anything cut off by the frame's edge or covered by another element; text too small to "
        "read on a phone; content hidden under the captions or the watermark; an empty or nearly empty frame; a "
        "missing or broken image (a grey box, a placeholder, an error message); garbled lettering; a drawing or "
        "colours that plainly belong to a different style from the other frames.",
    ]
    if three_d:
        lines.append("   " + THREE_D_DEFECTS.rstrip())
    lines += [
        "",
        "The frames:",
    ]
    for f in frames:
        lines.append(f"- frame {f['frame']} ({f['what']}). The narrator is saying: \"{f['says']}\"")
    lines += [
        "",
        "Then the video as a whole. Go through what you saw in every frame, in order, beside what was being said:",
        "3. narration: taken together, do the pictures show what this narration is about, the things it names "
        "and what it says happens to them? false when something the narrator keeps talking about is never on "
        "screen; when most frames show a stand-in that would fit any script (a title, an icon, a word in a box, "
        "a decorative background); or when the pictures tell a different story from the words. A frame can pass "
        "question 1 and the video still fail this one.",
    ]
    if idea:
        lines += [
            "4. idea: this video was planned as three pictures.",
            f"   Opening: {idea['opening']}",
            f"   Middle: {idea['middle']}",
            f"   Payoff: {idea['payoff']}",
            "   Is each one on screen where it belongs: the opening in the opening frame, the middle across the "
            "sentence frames, the payoff in the last frames? false when one of them is missing, or is there only "
            "as a word, a label or a symbol of itself, or so small or so brief that a viewer would not describe "
            "it. A picture that shows the same thing better than planned counts as shown.",
        ]
    video = '"narration": true or false, ' + ('"idea": true or false, ' if idea else "")
    lines += [
        "",
        f"When you have judged every frame, call judge_frames_record(\"{video_id}\", <your JSON>) yourself, with one "
        "entry per frame in the order above, then the whole video:",
        '{"frames": [{"frame": <number>, "seen": "<what is on screen, one sentence>", "shows": true or false, '
        '"clean": true or false, "why": "<one sentence>", "fix": "<what to change; only when either answer is false>"}], '
        '"video": {' + video + '"why": "<one sentence>", "fix": "<what to change; only when an answer is false>"}}',
        "Then reply with the summary the tool returned and nothing else.",
    ]
    return "\n".join(lines)


# ── The tools' work ──────────────────────────────────────────────────────────

def judge(jobs_dir, video_id: str, remotion_dir: Path, scenes_dir, *, watermark: bool, mascot_code: str | None,
          look: str, idea: dict | None = None, three_d: bool = False) -> dict:
    """The status of the video's verdict, drawing the stills first when the
    video has changed since the last ones (which starts a new round: the old
    judges' answers were about another picture). `idea` is the video's written
    idea, or None when it has none: the judges are then asked about the
    narration alone. `three_d` says the video is filmed in 3D: its judges are told of
    the three 3D defects and its strip is measured for empty black, and a record made
    without them is drawn again. A round left that way after a
    judge failed a frame, or the picture stood still, is counted as failed, and
    `note` says so. Raises JudgeError."""
    try:
        config_path, timeline_path, _audio = cartoon._job_files(jobs_dir, video_id)
        config = json.loads(config_path.read_text(encoding="utf-8"))
        timeline = json.loads(timeline_path.read_text(encoding="utf-8"))
        key = content_key(jobs_dir, video_id, scenes_dir)
    except (cartoon.CartoonError, tjobs.UnsafePath, OSError, ValueError) as e:
        raise JudgeError(str(e))
    if cartoon.is_cartoon(config):
        raise JudgeError("this is a 3D world video: its judges are the beat gate's (cartoon_beat_gate)")
    rec = _read(jobs_dir, video_id)
    checks = [NARRATION] + ([IDEA] if idea else [])
    if (rec.get("key") == key and rec.get("frames") and (rec.get("idea") or None) == (idea or None)
            and bool(rec.get("three_d")) == bool(three_d)):
        return _status(rec, video_id, look)
    frames = pick_frames(config, timeline)
    left = _left_round(rec)
    new = {"key": key, "at": _now(), "frames": frames, "judges": [], "reads": [], "checks": checks, "idea": idea or None,
           "three_d": bool(three_d), "rounds": (rec.get("rounds") or []) + ([left] if left else []), "status": "ok", "why": ""}
    try:
        frame_preview.preview(jobs_dir, video_id, remotion_dir, [f["frame"] for f in frames], watermark=watermark,
                              mascot_code=mascot_code, subdir=JUDGE_DIR, most=MAX_FRAMES, played=bool(three_d))
    except frame_preview.PreviewUnavailable as e:
        new.update(status="unavailable", why=str(e)[:500])
    except frame_preview.PreviewError as e:
        raise JudgeError(str(e))
    else:
        new["stillness"] = stillness.check(jobs_dir, video_id, remotion_dir, config, timeline,
                                           (frame_preview.PREVIEW_DIR, JUDGE_DIR), mascot=bool(mascot_code),
                                           three_d=bool(three_d))
    _write(jobs_dir, video_id, new)
    out = _status(new, video_id, look)
    if left:
        frames_left = [f for f in left["fails"] if f not in VIDEO_CHECKS]
        why = (f"a judge failed frame{'s' if len(frames_left) > 1 else ''} {', '.join(map(str, frames_left))}"
               if frames_left else "a judge found that " + VIDEO_FAILS[left["fails"][0]]
               if left["fails"] else "the picture was found to stand still, to be partly empty or to play differently")
        out["note"] = (f"You changed the video after {why} and before the judges had decided that round, so it counts as "
                       f"failed round {len(new['rounds'])} of {MAX_ROUNDS}.")
    return out


def _check_video(answers, checks: list[str]) -> dict:
    """The whole-video answers of one judge, cleaned. Raises JudgeError."""
    if not checks:
        return {}
    said = answers.get("video")
    shape = ('answers.video must be {' + ", ".join(f'"{c}"' for c in checks) + ', "why", "fix"?}: '
             + " and ".join(checks) + " each true or false, about the video as a whole")
    if not isinstance(said, dict) or not set(said) <= VIDEO_KEYS or not all(isinstance(said.get(c), bool) for c in checks):
        raise JudgeError(shape)
    if not isinstance(said.get("why"), str) or not said["why"].strip():
        raise JudgeError("answers.video.why must be one sentence")
    if "fix" in said and not isinstance(said["fix"], str):
        raise JudgeError("answers.video.fix must be a sentence")
    if not all(said[c] for c in checks) and not (said.get("fix") or "").strip():
        raise JudgeError("answers.video: an answer that is false needs a fix line saying what to change")
    return {**{c: said[c] for c in checks}, "why": said["why"].strip()[:TEXT_MAX_CHARS],
            "fix": (said.get("fix") or "").strip()[:TEXT_MAX_CHARS]}


def _check_answers(answers, frames: list[int]) -> list[dict]:
    shape = ('answers must be {"frames": [{"frame", "seen", "shows", "clean", "why", "fix"?}, ...], "video": {...}}, one '
             f"frames entry for each of the {len(frames)} frames in the prompt's order")
    if not isinstance(answers, dict) or not isinstance(answers.get("frames"), list) or len(answers["frames"]) != len(frames):
        raise JudgeError(shape)
    clean = []
    for want, a in zip(frames, answers["frames"]):
        if not isinstance(a, dict) or not set(a) <= ANSWER_KEYS or a.get("frame") != want:
            raise JudgeError(f"{shape}; the entry where frame {want} belongs is wrong")
        if not isinstance(a.get("shows"), bool) or not isinstance(a.get("clean"), bool):
            raise JudgeError(f"frame {want}: shows and clean must each be true or false")
        if not all(isinstance(a.get(k), str) and a[k].strip() for k in ("seen", "why")):
            raise JudgeError(f"frame {want}: seen and why must each be one sentence")
        if "fix" in a and not isinstance(a["fix"], str):
            raise JudgeError(f"frame {want}: fix must be a sentence")
        if not (a["shows"] and a["clean"]) and not (a.get("fix") or "").strip():
            raise JudgeError(f"frame {want}: a frame that fails needs a fix line saying what to change")
        clean.append({"frame": want, "seen": a["seen"].strip()[:TEXT_MAX_CHARS], "shows": a["shows"], "clean": a["clean"],
                      "why": a["why"].strip()[:TEXT_MAX_CHARS], "fix": (a.get("fix") or "").strip()[:TEXT_MAX_CHARS]})
    return clean


def record(jobs_dir, video_id: str, scenes_dir, answers, look: str) -> dict:
    """Keep one judge's answers for the stills as they were drawn, and return
    the status after it. Raises JudgeError."""
    lock = cartoon._lock_for(video_id)
    if not lock.acquire(timeout=cartoon.RECORD_WAIT_SECS):
        raise JudgeError(f"another tool is still running for {video_id}; record again in a moment")
    try:
        rec = _read(jobs_dir, video_id)
        if not rec.get("frames") or rec.get("status") != "ok":
            raise JudgeError("there are no stills to judge: the author calls judge_frames first")
        try:
            key = content_key(jobs_dir, video_id, scenes_dir)
        except (cartoon.CartoonError, tjobs.UnsafePath, OSError) as e:
            raise JudgeError(str(e))
        if key != rec.get("key"):
            raise JudgeError("the video changed after these stills were drawn, so they show an older picture: "
                             "the author calls judge_frames again for new stills and new judges")
        before = verdict(rec)
        if not before["need"]:
            raise JudgeError("the judges have already decided this video: " + before["summary"])
        clean = _check_answers(answers, [f["frame"] for f in rec["frames"]])
        whole = _check_video(answers, _checks(rec))
        unread = [f["frame"] for f in rec["frames"] if f["frame"] not in (rec.get("reads") or [])]
        if unread:
            raise JudgeError("a judge looks at every still before it answers, and since the last answers were "
                             f"recorded nobody has opened frame{'s' if len(unread) > 1 else ''} "
                             f"{', '.join(map(str, unread))}: call judge_read_frame for each, then record")
        if any(j.get("answers") == clean and (j.get("video") or {}) == whole for j in rec["judges"]):
            raise JudgeError("these answers are identical to a judge's already recorded: the next judge is a "
                             "different, fresh one that reads the stills itself")
        solo = bool(answers.get("self_judged"))
        if solo and rec["judges"]:
            raise JudgeError("self_judged is for an agent with no subagents, which records one answer alone")
        rec["judges"].append({"at": _now(), "self_judged": solo, "answers": clean, "video": whole})
        rec["reads"] = []       # the next judge opens the stills itself
        after = verdict(rec)
        if not after["need"] and not after["passed"]:
            # the findings go with the round: the next round's stills replace these judges' answers, and a
            # person reading a handed-over video's record wants to see what was tried
            rec["rounds"] = (rec.get("rounds") or []) + [{"key": rec["key"], "at": _now(), "fails": after["fails"],
                                                          "findings": after["findings"]}]
        _write(jobs_dir, video_id, rec)
    finally:
        lock.release()
    out = _status(rec, video_id, look)
    out.pop("judge_prompt", None)
    out.pop("how", None)
    out["recorded"] = [f"frame {a['frame']}: {'ok' if a['shows'] and a['clean'] else 'NO'} - {a['why']}" for a in clean] \
        + [f"{c}: {'ok' if whole[c] else 'NO'} - {whole['why']}" for c in _checks(rec)]
    return out


# ── What submit_render asks ──────────────────────────────────────────────────

def gate(jobs_dir, video_id: str, scenes_dir) -> tuple[str, list[str]]:
    """Whether the video as it is now may be queued, and the open findings:
    "passed" (the judges passed its frames and the video as a whole and it does
    not stand still, or the frames could not be drawn),
    "handed_over" (they failed it MAX_ROUNDS times: it is queued for a person
    to see, with the findings), "failed" (fix and judge again), "owed" (a
    judge has still to answer) or "missing" (not judged as it is now)."""
    try:
        key = content_key(jobs_dir, video_id, scenes_dir)
    except (cartoon.CartoonError, tjobs.UnsafePath, OSError):
        return "missing", []
    rec = _read(jobs_dir, video_id)
    if rec.get("key") != key or not rec.get("frames"):
        return "missing", []
    v = verdict(rec)
    if v["passed"]:
        return "passed", []
    if v["need"]:
        return "owed", []
    return ("handed_over" if len(rec.get("rounds") or []) >= MAX_ROUNDS else "failed"), v["findings"]
