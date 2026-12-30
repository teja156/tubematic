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
SAYS_CHARS = 160

FIX = (
    "To fix a still stretch, make the picture tell the quoted words as they are spoken, so that a viewer with the sound "
    "off learns what they say: bring in the thing they name, build or change it step by step, or cut or go to it and show "
    "what it does. These are not fixes, though they would move pixels: a camera move over a picture that stays the same, a "
    "drifting or pulsing background, scenery or decoration the words do not name, the same thing shown again. The judges "
    "see a frame of every sentence again after the change, and one that does not show its words fails."
)


class Unmeasured(Exception):
    """The strip could not be drawn or measured: nothing is known about the video, and nothing is held against it."""


def _measure(remotion_dir: Path, folder: Path) -> list[int]:
    engine = remotion_dir / "motion-tools" / "stillness.py"
    python = shutil.which("python3") or shutil.which("python")
    if not engine.is_file() or not python or not shutil.which("ffmpeg"):
        raise Unmeasured("the stillness measure, python3 or ffmpeg is missing from this container")
    proc = subprocess.run([python, "-I", str(engine), str(folder)], capture_output=True, text=True, timeout=MEASURE_SECS)
    if proc.returncode != 0:
        raise Unmeasured(f"the strip could not be measured: {cartoon._fail_text(proc)[-300:]}")
    return json.loads(proc.stdout)["runs"]


def runs(jobs_dir, video_id: str, remotion_dir: Path, config: dict, parent: tuple[str, ...], mascot: bool) -> list[int]:
    """Draw the strip and measure it: for each picture, how many pictures the screen stays the same from it on.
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
        proc = cartoon.run_cli(remotion_dir, "strip", [str(folder), str(EVERY), str(SCALE), str(BUDGET_SECS)],
                               timeout=BUDGET_SECS + 120, props=props, public_dir=Path(jobs_dir), external_style=style,
                               video_id=video_id)
        if proc.returncode != 0:
            raise Unmeasured(f"the strip could not be drawn: {cartoon._fail_text(proc)[-300:]}")
        drawn = cartoon._last_json(proc.stdout).get("drawn")
        found = _measure(remotion_dir, folder)
        if not found or len(found) != drawn:
            raise Unmeasured(f"{drawn} pictures were drawn and {len(found)} could be read")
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


def check(jobs_dir, video_id: str, remotion_dir: Path, config: dict, timeline: dict, parent: tuple[str, ...],
          mascot: bool) -> dict:
    """What the frame judge's record keeps: {status: "ok", why: "", findings}, or {status: "unavailable", why,
    findings: []} when the video could not be measured."""
    try:
        lengths = runs(jobs_dir, video_id, remotion_dir, config, parent, mascot)
    except Unmeasured as e:
        return {"status": "unavailable", "why": str(e)[:500], "findings": []}
    return {"status": "ok", "why": "", "findings": findings(still_stretches(lengths, FPS / EVERY), timeline)}
