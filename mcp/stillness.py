"""Does the picture really change (TMDEV-265)? The stillness check of the frame judge (mcp/frame_judge.py).

The judges see a dozen separate stills, so none of them can see that nothing moved between two, and a
style's own "never still" rule counts scheduled events, which may change nothing a viewer notices. This
check draws the composed video small and at a few pictures a second, captions and watermark off, and
measures how long the screen stays the same (renderer/remotion/motion-tools/stillness.py, a subprocess:
no numpy may be imported under mcp/). A stretch over STILL_SECS fails the round, and so does an opening
in which nothing new appears for OPENING_SECS. The findings name the seconds, the words spoken meanwhile
and what to change.

The measure is a floor. A change that says nothing would pass it, so the fix line rules the empty ones out and
the judges look at a frame of every sentence again in the next round.

The same strip answers a second question for a video filmed in 3D (TMDEV-272): is part of the frame empty? The engine
gives the share of every picture that is near black, and a stretch of DARK_SECS in which DARK_SHARE of the frame or more
is black fails the round like a still stretch. A person who turned Allow 3D on watched a cave video whose lower third
was a black void for half a minute. A video drawn in 2D on a dark canvas is not measured this way: black is its ground.

And a third, also for a video filmed in 3D: does the video play the way its stills looked? A still is the first thing
its page draws; the finished video draws frame after frame on one page, as the strip does. A scene that builds a mesh
anew on every draw and sets its places once looks right in every still and loses them in the video: an elevator hall
whose columns and arches lay in one heap at the origin was rendered that way after every preview and every judge had
seen it whole. So one frame of every scene is drawn a second time, alone (cartoon-tools/strip.mjs), and a frame of
which PLAYED_SHARE or more differs from the strip's picture of it fails the round.

The captions are turned off in a copy of the scene-config and not with a render prop, so a renderer
older than this check draws the strip too. A strip that cannot be drawn or measured is reported and
never blocks (Unmeasured).
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import cartoon
import frame_preview
from tubematic_core import external_styles
from tubematic_core import jobfiles as tjobs

STRIP_DIR = "strip"
STILL_SECS = 4.0
OPENING_SECS = 3.0
# The opening may settle (a card lands, a pop ends) in this long and still have shown nothing new.
SETTLE_SECS = 0.5
# One picture every EVERY frames of a 30 fps video: 3 a second. A stretch is then known to a third of a second, and
# only one proven to last the limit fails. 2 a second lost stretches near the limit; 5 cost half as much again.
EVERY = 10
FPS = 30
SCALE = 0.2             # of 1080x1920; the measure shrinks it to 108x192
BUDGET_SECS = 300       # drawing time after which the check gives up
MEASURE_SECS = 120
MAX_LISTED = 8
# Near-black pixels of the frame at or over this share, for this long, are an empty part of a 3D video's frame.
# Measured on the test videos: a black sky or a black void under a cave ceiling is 0.30 to 0.90 of the frame,
# and a frame filled with ground, floor or haze is 0.00 to 0.21 (shadows and the vignette's corners).
DARK_SHARE = 0.25
DARK_SECS = 2.0
# A frame drawn alone and the same frame drawn as the video plays are one picture when the scene is a function of
# the frame. PLAYED_SHARE of the frame differing fails. Measured on three 3D videos, drawn in software: 0 in every
# scene of the two sound ones (the pictures are the same to the pixel), 0.07 to 0.11 in every scene of the one whose
# instanced columns were rebuilt on each draw.
PLAYED_SHARE = 0.005
# How many frames are drawn a second time: one of every scene, at most this many.
PLAYED_MAX = 12
SAYS_CHARS = 160
# What the strip's command says when its time budget is spent (cartoon-tools/strip.mjs::drawStrip).
OUT_OF_TIME = "the strip was not drawn within"

FIX = (
    "To fix a still stretch, make the picture tell the quoted words as they are spoken, so that a viewer with the sound "
    "off learns what they say: bring in the thing they name, build or change it step by step, or cut or go to it and show "
    "what it does. These are not fixes, though they would move pixels: a camera move over a picture that stays the same, a "
    "drifting or pulsing background, scenery or decoration the words do not name, the same thing shown again. The judges "
    "see a frame of every sentence again after the change, and one that does not show its words fails."
)


EMPTY_FIX = (
    "To fix an empty stretch, fill the frame from its top to its bottom with the place: lit ground, a floor, water or a "
    "wall under the subject and running towards the camera, sky, a ceiling or haze above it, and something near the lens. "
    "A place without a ground (space, deep water, a cave's void) gets a surface that belongs to it, or a camera that "
    "stands higher and looks down so the ground fills the lower frame. Lighter fill is part of it: surroundings in a "
    "deep colour that is still a colour, and exposure. These are not fixes: specks, stars or dust scattered over the "
    "black, a vignette, a gradient laid over the picture, or the subject stretched until it fills the frame."
)


PLAYED_FIX = (
    "To fix a frame that plays differently, find what the scene keeps from one draw to the next. A scene is drawn again "
    "for every frame and must come out the same from the frame number alone, whatever was drawn before. The usual causes "
    "in a 3D scene: a geometry, a material or an instanced mesh made anew on every draw (`args={[new THREE...]}`), with "
    "places or colours that an effect set once, so the second draw has lost them: make it once with useMemo and set the "
    "places in an effect that depends on it; a position, a turn or a count that is added to in useFrame, in a ref or in "
    "state; a random number without a fixed seed; the clock. Then look with preview_frames, which draws a 3D video's "
    "frames the way the video plays them. Covering the place, cutting the scene or moving the camera away is no fix."
)


NOT_COMPARED = (
    "{missing} of the {asked} frames that are drawn alone to compare with the playing video could not be drawn, so "
    "those scenes were not compared and nothing is held against the video for them. Look at them yourself: "
    "preview_frames draws a 3D video's frames as the video plays them."
)


class Unmeasured(Exception):
    """The strip could not be drawn or measured: nothing is known about the video, and nothing is held against it."""


class NotDrawn(Unmeasured):
    """The command that draws the strip ran and failed. A second try can succeed (a browser that did not start on a
    busy host); a missing tool, a busy video or a time limit would only fail the same way again."""


def _measure(remotion_dir: Path, folder: Path) -> dict:
    """{"runs": [...], "dark": [...], "alone": [...]} from the engine: runs and dark have one entry per picture of the
    strip, alone one [picture, share] per frame that was drawn a second time."""
    engine = remotion_dir / "motion-tools" / "stillness.py"
    python = shutil.which("python3") or shutil.which("python")
    if not engine.is_file() or not python or not shutil.which("ffmpeg"):
        raise Unmeasured("the stillness measure, python3 or ffmpeg is missing from this container")
    proc = subprocess.run([python, "-I", str(engine), str(folder)], capture_output=True, text=True, timeout=MEASURE_SECS)
    if proc.returncode != 0:
        raise Unmeasured(f"the strip could not be measured: {cartoon._fail_text(proc)[-300:]}")
    out = json.loads(proc.stdout)
    return {"runs": out["runs"], "dark": out.get("dark") or [], "alone": out.get("alone") or []}


def measure(jobs_dir, video_id: str, remotion_dir: Path, config: dict, parent: tuple[str, ...], mascot: bool,
            alone: list[int] | None = None) -> dict:
    """Draw the strip and measure it: {"runs", "dark", "alone"}. runs is, for each picture, how many pictures the screen
    stays the same from it on; dark is the share of each picture that is near black; alone is, for each of the frames
    `alone` that could be drawn a second time by itself, [the picture's number, the share of it that differs].
    `parent` is the folder under the job (the judge's) that the strip's folder is made in and removed from again;
    `mascot` says the judge's stills staged the mascot's code there. Raises Unmeasured."""
    try:
        folder = cartoon._below(jobs_dir, video_id, *parent, STRIP_DIR)
        style = external_styles.config_style(config)
    except (cartoon.CartoonError, tjobs.UnsafePath, ValueError) as e:
        raise Unmeasured(str(e))
    rel = "/".join(("/public", video_id, *parent))
    lock = cartoon._lock_for(video_id)
    if not lock.acquire(blocking=False):
        raise Unmeasured(f"another tool was drawing {video_id}")
    try:
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
        (folder / tjobs.SCENE_CONFIG).write_text(json.dumps({**config, "subtitles": {"enabled": False}}), encoding="utf-8")
        props = {**cartoon._props(video_id), "sceneConfigPath": f"{rel}/{STRIP_DIR}/{tjobs.SCENE_CONFIG}"}
        if mascot:
            props["mascotPath"] = f"{rel}/{frame_preview.MASCOT_FILE}"
        proc = cartoon.run_cli(remotion_dir, "strip", [str(folder), str(EVERY), str(SCALE), str(BUDGET_SECS), *([",".join(map(str, alone))] if alone else [])],
                               timeout=BUDGET_SECS + 120, props=props, public_dir=Path(jobs_dir), external_style=style,
                               video_id=video_id)
        if proc.returncode != 0:
            # a strip that ran out of its time (cartoon-tools/strip.mjs says so) would run out of it again
            spent = OUT_OF_TIME in (proc.stderr or "") + (proc.stdout or "")
            raise (Unmeasured if spent else NotDrawn)(f"the strip could not be drawn: {cartoon._fail_text(proc)[-300:]}")
        drawn = cartoon._last_json(proc.stdout).get("drawn")
        found = _measure(remotion_dir, folder)
        if not found["runs"] or len(found["runs"]) != drawn:
            raise Unmeasured(f"{drawn} pictures were drawn and {len(found['runs'])} could be read")
        return found
    except (cartoon.CartoonError, OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
        raise Unmeasured(str(e) or e.__class__.__name__)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
        lock.release()


def still_stretches(lengths: list[int], rate: float) -> list[tuple[float, float]]:
    """The stretches that fail, in time order, as (from, to) in seconds, none overlapping, the longest first choice. A
    stretch ends at the first picture that is a different one. It counts from its last picture that is still the same,
    so only a stillness that was seen to last the limit fails."""
    def seen(i: int) -> float:
        return (lengths[i] - 1) / rate

    taken: list[tuple[int, int]] = []
    first = rest = None
    opening = max((i for i in range(len(lengths)) if i / rate <= SETTLE_SECS), key=lambda i: i + lengths[i], default=None)
    if opening is not None and opening / rate + seen(opening) >= OPENING_SECS:
        first = (opening, opening + lengths[opening])
        taken.append(first)
    for i in sorted(range(len(lengths)), key=lambda i: -lengths[i]):
        if seen(i) < STILL_SECS:
            break
        a, b = i, i + lengths[i]
        if first and first[0] <= a < first[1] < b:
            rest = rest or (first[1], b)    # began inside the opening one and went on
            continue
        if all(b <= x or a >= y for x, y in taken):
            taken.append((a, b))
    # what is left of that one, when no longer stretch says it already
    if rest and rest[1] - rest[0] >= rate and all(rest[1] <= x or rest[0] >= y for x, y in taken):
        taken.append(rest)
    return [(a / rate, b / rate) for a, b in sorted(taken)]


def _says(timeline: dict, start: float, end: float) -> str:
    words = [w for w in timeline.get("words") or [] if isinstance(w, dict) and isinstance(w.get("startFrame"), int)]
    text = " ".join(str(w.get("word", "")) for w in words if start * FPS <= w["startFrame"] < end * FPS).strip()
    return text if len(text) <= SAYS_CHARS else text[:SAYS_CHARS].rsplit(" ", 1)[0] + " ..."


def findings(stretches: list[tuple[float, float]], timeline: dict) -> list[str]:
    """One line per stretch, then the one on how to fix them; [] when there is none. A video with many lists the
    longest MAX_LISTED."""
    listed = sorted(sorted(stretches, key=lambda s: s[0] - s[1])[:MAX_LISTED])
    out = []
    for a, b in listed:
        said = _says(timeline, a, b)
        meanwhile = f' while the narrator says "{said}"' if said else " while nothing is said"
        if a <= SETTLE_SECS:
            out.append(f"{a:.1f}-{b:.1f} s: nothing new appears in the opening until {b:.1f} s{meanwhile}. Something the "
                       f"first words name must arrive, change or happen within {OPENING_SECS:.0f} s.")
        else:
            out.append(f"{a:.1f}-{b:.1f} s: the picture stays the same for {b - a:.1f} s{meanwhile}.")
    if len(stretches) > len(listed):
        out.append(f"{len(stretches) - len(listed)} shorter still stretches are not listed.")
    return out + [FIX] if out else []


def dark_stretches(shares: list[float], rate: float) -> list[tuple[float, float, float]]:
    """The stretches in which DARK_SHARE of the frame or more is near black for DARK_SECS or longer, in time order, as
    (from, to, share) with the seconds and the stretch's mean share."""
    out, start = [], None
    for i, share in enumerate(list(shares) + [0.0]):
        if share >= DARK_SHARE:
            start = i if start is None else start
        elif start is not None:
            if (i - start) / rate >= DARK_SECS:
                out.append((start / rate, i / rate, sum(shares[start:i]) / (i - start)))
            start = None
    return out


def empty_findings(stretches: list[tuple[float, float, float]], timeline: dict) -> list[str]:
    """One line per empty stretch, then the one on how to fix them; [] when there is none. A video with many lists the
    longest MAX_LISTED."""
    listed = sorted(sorted(stretches, key=lambda s: s[0] - s[1])[:MAX_LISTED])
    out = []
    for a, b, share in listed:
        said = _says(timeline, a, b)
        meanwhile = f' while the narrator says "{said}"' if said else " while nothing is said"
        out.append(f"{a:.1f}-{b:.1f} s: about {round(share * 100)}% of the frame is plain black for {b - a:.1f} s{meanwhile}.")
    if len(stretches) > len(listed):
        out.append(f"{len(stretches) - len(listed)} shorter empty stretches are not listed.")
    return out + [EMPTY_FIX] if out else []


def alone_frames(config: dict) -> list[int]:
    """The frames to draw a second time, alone: one of every scene, the picture of the strip nearest two thirds of the
    way through it (by then the scene has been drawn many times, so what a second draw loses is lost) and never the
    scene's first frame, which the playing video draws first too. A scene so short that the strip has no picture of it
    after its first frame gives none. Of more scenes than PLAYED_MAX, that many spread evenly over the video."""
    out = []
    for scene in config.get("scenes") or []:
        if not isinstance(scene, dict):
            continue
        start, length = scene.get("startFrame"), scene.get("durationInFrames")
        if not all(isinstance(v, int) and not isinstance(v, bool) for v in (start, length)) or start < 0 or length < 1:
            continue
        inside = range((start // EVERY + 1) * EVERY, start + length, EVERY)
        if inside:
            out.append(min(inside, key=lambda f: abs(f - (start + length * 2 / 3))))
    if len(out) > PLAYED_MAX:
        out = [out[i * len(out) // PLAYED_MAX] for i in range(PLAYED_MAX)]
    return out


def played_findings(alone: list, timeline: dict) -> list[str]:
    """One line per frame that plays differently from how it is drawn alone, then the one on how to fix them; [] when
    there is none."""
    out = []
    for index, share in sorted(alone):
        if share >= PLAYED_SHARE:
            at = index * EVERY / FPS
            said = _says(timeline, at - 1, at + 1)
            meanwhile = f' (the narrator says "{said}")' if said else ""
            out.append(f"{at:.1f} s, frame {index * EVERY}{meanwhile}: about {max(1, round(share * 100))}% of the picture is "
                       "different when the video plays up to this frame from when the frame is drawn alone. The finished "
                       "video shows the played picture.")
    return out + [PLAYED_FIX] if out else []


def check(jobs_dir, video_id: str, remotion_dir: Path, config: dict, timeline: dict, parent: tuple[str, ...],
          mascot: bool, three_d: bool = False) -> dict:
    """What the frame judge's record keeps: {status: "ok", why: "", findings, empty, played}, or {status: "unavailable",
    why, findings: [], empty: [], played: []} when the video could not be measured. `empty` and `played` are filled only
    for a video filmed in 3D (`three_d`): the stretches in which part of its frame is plain black, and the frames that
    the playing video draws differently from a still. When some of a 3D video's frames could not be drawn alone (the
    strip's time ran out, or the renderer is older than the measure), `why` says how many: nothing is held against the
    video for them, and nobody should think they were compared. A 3D video whose strip cannot be drawn is tried once
    more before it is given up as unavailable."""
    asked = alone_frames(config) if three_d else []
    def draw() -> dict:
        return measure(jobs_dir, video_id, remotion_dir, config, parent, mascot, asked)
    try:
        try:
            found = draw()
        except NotDrawn:
            # A 3D video's strip is drawn a second time when the drawing itself fails: nothing else compares the
            # playing video with its stills, and a browser that did not start on a busy host has failed a drawing
            # that worked a minute later.
            if not three_d:
                raise
            found = draw()
    except Unmeasured as e:
        return {"status": "unavailable", "why": str(e)[:500], "findings": [], "empty": [], "played": []}
    rate = FPS / EVERY
    missing = len(asked) - len(found["alone"])
    return {"status": "ok", "why": NOT_COMPARED.format(missing=missing, asked=len(asked)) if missing > 0 else "",
            "findings": findings(still_stretches(found["runs"], rate), timeline),
            "empty": empty_findings(dark_stretches(found["dark"], rate), timeline) if three_d else [],
            "played": played_findings(found["alone"], timeline) if three_d else []}
