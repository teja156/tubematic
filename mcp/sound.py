"""Sound effects at submit_render (TMDEV-261): cue the video, mix the effects under its voice.

The cues come from tubematic_core/sound.py (structure, plus the style pack's `sound` block); the
mixing runs as a subprocess, renderer/remotion/sound-tools/sfx_mix.py, because no numpy may be
imported under mcp/ (mcp/tests/test_removed_tools.py). The result is <job>/sound/mix.wav, which
the render gateway ships and the renderer plays in place of the voice while it is at least as new
as audio.mp3 (a re-voiced video makes it stale until the next submit). Cartoon 3D and Low-Poly Skit
write their own soundtrack (cartoon_soundtrack) and never come here.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

from tubematic_core import jobfiles as tjobs
from tubematic_core import sound as tsound
from tubematic_core import visual_styles as tvs

TIMEOUT_SECS = 120
SOUND_DIR, MIX_WAV = tjobs.SOUNDTRACK


class SoundError(Exception):
    pass


def _engine(remotion_dir: Path) -> Path:
    return remotion_dir / "sound-tools" / "sfx_mix.py"


def _fail_text(proc) -> str:
    return ((proc.stderr or "") + (proc.stdout or "")).strip()[-600:]


def cue_list(config: dict, timeline: dict, visual_style: str) -> list[dict]:
    """The video's cues for its style (Auto or mixed scenes: structural cues only)."""
    return tsound.cues(config, timeline, tvs.pack(visual_style), tvs.pack)


def build(jobs_dir, video_id: str, remotion_dir: Path, visual_style: str) -> dict:
    """Mix the effects under the voice into <job>/sound/mix.wav. Returns {"cues": n}; raises SoundError."""
    paths = [tjobs.job_file(jobs_dir, video_id, n) for n in (tjobs.SCENE_CONFIG, tjobs.TIMELINE, tjobs.AUDIO)]
    for p in paths:
        if p.is_symlink() or not p.is_file():
            raise SoundError(f"{p.name} is missing or a symlink")
    config_path, timeline_path, audio = paths
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
        timeline = json.loads(timeline_path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise SoundError(f"the scene-config or timeline is not JSON: {e}") from None
    if not isinstance(config, dict) or not isinstance(timeline, dict):
        raise SoundError("the scene-config or timeline is not a JSON object")
    try:
        cues = cue_list(config, timeline, visual_style)
    except (TypeError, ValueError, AttributeError, KeyError, OverflowError) as e:  # a hand-edited file: the voice alone
        raise SoundError(f"the scene-config or timeline has a field of the wrong kind: {e}") from None
    engine = _engine(remotion_dir)
    python, ffmpeg = shutil.which("python3") or shutil.which("python"), shutil.which("ffmpeg")
    if not engine.is_file() or not python or not ffmpeg:
        raise SoundError("the sound-effects engine, python3 or ffmpeg is missing from this container")
    live = tjobs.join_below(jobs_dir, video_id, SOUND_DIR)
    new = tjobs.join_below(jobs_dir, video_id, f"{SOUND_DIR}.new")
    old = tjobs.join_below(jobs_dir, video_id, f"{SOUND_DIR}.old")
    for d in (new, old):
        if d.is_symlink():
            raise SoundError(f"{d.name} is a symlink, refused")
        shutil.rmtree(d, ignore_errors=True)
    new.mkdir(parents=True)
    try:
        voice = new / "voice.wav"
        conv = subprocess.run([ffmpeg, "-v", "error", "-y", "-i", str(audio), "-ar", "48000", "-ac", "2",
                               "-c:a", "pcm_s16le", str(voice)], capture_output=True, text=True, timeout=TIMEOUT_SECS)
        if conv.returncode != 0 or not voice.is_file():
            raise SoundError(f"the voice could not be decoded: {_fail_text(conv)}")
        fps = config.get("fps") or timeline.get("fps") or 30
        (new / "cues.json").write_text(json.dumps({"fps": fps, "cues": cues}, indent=1), encoding="utf-8")
        proc = subprocess.run([python, "-I", str(engine), "--voice", str(voice), "--cues", str(new / "cues.json"),
                               "--out", str(new)], cwd=str(engine.parent), capture_output=True, text=True,
                              timeout=TIMEOUT_SECS)
        if proc.returncode != 0 or not (new / MIX_WAV).is_file():
            raise SoundError(f"the effects could not be mixed: {_fail_text(proc)}")
        voice.unlink()
        # swapped in whole: a failed run never leaves a partial mix where the renderer would play it
        if live.is_symlink():
            raise SoundError(f"{live.name} is a symlink, refused")
        if live.exists():
            os.replace(live, old)
        os.replace(new, live)
        os.utime(live / MIX_WAV)  # newer than the voice by construction
    except subprocess.TimeoutExpired:
        raise SoundError(f"the effects did not finish within {TIMEOUT_SECS} s") from None
    except OSError as e:
        raise SoundError(f"the mix could not be written: {e}") from None
    finally:
        shutil.rmtree(new, ignore_errors=True)
        shutil.rmtree(old, ignore_errors=True)
    return {"cues": len(cues)}


def remove(jobs_dir, video_id: str) -> None:
    """Take a video's mix away (effects off, or the build failed): the renderer then plays the voice."""
    for name in (SOUND_DIR, f"{SOUND_DIR}.new", f"{SOUND_DIR}.old"):
        d = tjobs.join_below(jobs_dir, video_id, name)
        if d.is_symlink():
            d.unlink()
        else:
            shutil.rmtree(d, ignore_errors=True)
