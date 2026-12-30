"""The stillness check (TMDEV-265): does the picture change while the words go on?

What matters here:

  * Only a stillness that was seen to last its limit fails. The strip is sampled,
    so a stretch is known to a third of a second, and a video must not fail on
    the third nobody looked at.
  * A slow move that adds up is change, and a flicker or a small loop is not.
  * A finding is enough to act on: the seconds, the words, and a fix line that
    rules out the empty change (scenery, a camera move over nothing new).
  * Whatever goes wrong while drawing or measuring ends as "unavailable", never
    as a failed video and never as an exception out of judge_frames.

Run from repo root: pytest mcp/tests/
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import cartoon
import stillness as st

REMOTION = Path(__file__).resolve().parents[2] / "renderer" / "remotion"
VID = "vid_still"
TIMELINE = {"totalFrames": 600, "words": [{"word": f"w{k}", "startFrame": k * 15} for k in range(40)]}   # two words a second
RATE = st.FPS / st.EVERY


def _runs(*lengths):
    """The measure's answer for a video of pictures shown for `lengths` samples each."""
    return [n - i for n in lengths for i in range(n)]


# ── what is too long ─────────────────────────────────────────────────────────

def test_a_stretch_fails_once_it_was_seen_to_last_four_seconds():
    assert RATE == 3
    # 12 samples span 3.7 s and end by 4.0 s; the 13th is the first proof of 4 s
    assert st.still_stretches(_runs(3, 12, 3), RATE) == []
    assert st.still_stretches(_runs(3, 13, 3), RATE) == [(1.0, 16 / 3)]
    # the end of the video ends a stretch too
    assert st.still_stretches(_runs(3, 13), RATE) == [(1.0, 16 / 3)]


def test_the_opening_has_three_seconds():
    assert st.still_stretches(_runs(9, 5), RATE) == []
    assert st.still_stretches(_runs(10, 5), RATE) == [(0.0, 10 / 3)]
    # a card that lands in the first half second and then stands is still nothing new
    assert st.still_stretches(_runs(1, 9, 5), RATE) == [(1 / 3, 10 / 3)]


def test_a_stretch_that_goes_on_past_the_opening_one_is_said_to_its_end():
    lengths = [8, 10, 9, 9, 9, 20] + [3] * 30      # the opening holds to 3.7 s, and from 1.7 s the picture holds to 8.3 s
    assert st.still_stretches(lengths, 3) == [(1 / 3, 11 / 3), (11 / 3, 25 / 3)]
    # and never hides a longer one that follows
    ends = [12] * 2 + [17] * 11 + [27] * 14 + [28 + i for i in range(20)]
    assert (13 / 3, 9.0) in st.still_stretches([e - i for i, e in enumerate(ends)], 3)
    # the same three seconds later in the video are fine
    assert st.still_stretches(_runs(3, 10, 5), RATE) == []


def test_stretches_that_overlap_are_reported_once_by_the_longest():
    # each picture is compared with its own start, so neighbours start stretches that overlap
    lengths = [2, 2, 14, 16, 15, 14, 13] + [12 - i for i in range(12)]
    assert st.still_stretches(lengths, RATE) == [(1.0, 19 / 3)]


def test_a_finding_names_the_seconds_and_the_words_and_rules_out_the_empty_fix():
    opening, later, fix = st.findings([(0.0, 5.0), (10.0, 16.0)], TIMELINE)
    assert opening.startswith("0.0-5.0 s: nothing new appears in the opening") and '"w0 w1 ' in opening and "within 3 s" in opening
    assert later.startswith("10.0-16.0 s: the picture stays the same for 6.0 s") and '"w20 ' in later and 'w31"' in later
    assert "These are not fixes" in fix and "camera move" in fix and "scenery" in fix
    assert st.findings([], TIMELINE) == []
    assert "while nothing is said" in st.findings([(10.0, 16.0)], {})[0]


def test_a_video_with_many_stretches_lists_the_longest_and_counts_the_rest():
    spans = [(i * 10.0, i * 10.0 + 4.5 + i / 10) for i in range(1, 12)]
    out = st.findings(spans, {})
    assert len(out) == st.MAX_LISTED + 2 and out[0].startswith("40.0-") and out[-2].startswith("3 shorter")


# ── the measure ──────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def engine():
    pytest.importorskip("numpy")
    spec = importlib.util.spec_from_file_location("stillness_engine", REMOTION / "motion-tools" / "stillness.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _pictures(engine, *shares):
    """Pictures in which that share of the screen is lit, from the top."""
    n = engine.WIDTH * engine.HEIGHT
    out = engine.np.zeros((len(shares), n, 3), engine.np.int16)
    for i, share in enumerate(shares):
        out[i, :round(share * n), 1] = 200
    return out


def test_two_percent_of_the_picture_is_the_line(engine):
    assert engine.run_lengths(_pictures(engine, 0, .019, .019)) == [3, 2, 1]
    assert engine.run_lengths(_pictures(engine, 0, .021, .021)) == [1, 2, 1]
    faint = _pictures(engine, 0, .5)
    faint[1] = faint[1] // 200 * engine.LEVELS      # a change of tone nobody sees
    assert engine.run_lengths(faint) == [2, 1]


def test_a_slow_move_adds_up_and_a_small_loop_does_not(engine):
    slow = [i * .005 for i in range(20)]
    assert max(engine.run_lengths(_pictures(engine, *slow))) == 5
    loop = [.01 * (i % 2) for i in range(20)]
    assert engine.run_lengths(_pictures(engine, *loop))[0] == 20


# ── drawing it ───────────────────────────────────────────────────────────────

CONFIG = {"totalFrames": 600, "scenes": [], "subtitles": {"maxWords": 3}}


@pytest.fixture
def drawing(tmp_path, monkeypatch):
    """A job whose judge folder exists, and a stand-in for the command line that draws the strip."""
    jobs = tmp_path / "jobs"
    judge = jobs / VID / "preview" / "judge"
    judge.mkdir(parents=True)
    seen = {}

    def run_cli(remotion_dir, name, args, *, timeout, props, public_dir, external_style, video_id):
        folder = Path(args[0])
        seen.update(name=name, args=args, props=props, folder=folder, config=json.loads((folder / "scene-config.json").read_text()))
        return subprocess.CompletedProcess(args, seen.get("code", 0), json.dumps({"drawn": 3}) + "\n", "it broke")
    monkeypatch.setattr(cartoon, "run_cli", run_cli)
    monkeypatch.setattr(st, "_measure", lambda remotion_dir, folder: [3, 2, 1])
    return {"jobs": jobs, "judge": judge, "seen": seen}


def _check(d, mascot=False):
    return st.check(d["jobs"], VID, REMOTION, CONFIG, TIMELINE, ("preview", "judge"), mascot)


def test_the_strip_is_the_video_without_captions_and_watermark(drawing):
    assert _check(drawing, mascot=True) == {"status": "ok", "why": "", "findings": []}
    seen = drawing["seen"]
    assert seen["config"] == {**CONFIG, "subtitles": {"enabled": False}}
    assert seen["props"]["watermark"] is False
    assert seen["props"]["sceneConfigPath"] == f"/public/{VID}/preview/judge/strip/scene-config.json"
    assert seen["props"]["timelinePath"] == f"/public/{VID}/timeline.json"
    assert seen["props"]["mascotPath"] == f"/public/{VID}/preview/judge/mascot.js"
    assert seen["name"] == "strip" and not seen["folder"].exists()      # nothing is left behind


def test_whatever_goes_wrong_is_unavailable_and_never_a_failed_video(drawing, monkeypatch):
    drawing["seen"]["code"] = 1
    out = _check(drawing)
    assert out["status"] == "unavailable" and "it broke" in out["why"] and out["findings"] == []
    drawing["seen"]["code"] = 0
    monkeypatch.setattr(st, "_measure", lambda *a: [2, 1])
    assert "3 pictures were drawn and 2 could be read" in _check(drawing)["why"]

    def boom(*a, **k):
        raise subprocess.TimeoutExpired("x", 1)
    monkeypatch.setattr(st, "_measure", boom)
    assert _check(drawing)["status"] == "unavailable"
    lock = cartoon._lock_for(VID)
    assert lock.acquire(blocking=False)                                  # released after every failure
    try:
        assert "another tool" in _check(drawing)["why"]
    finally:
        lock.release()


def test_a_link_in_the_strips_place_is_not_followed(drawing, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep").write_text("x")
    (drawing["judge"] / "strip").symlink_to(outside)
    assert _check(drawing)["status"] == "unavailable" and [p.name for p in outside.iterdir()] == ["keep"]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_the_engine_reads_a_strip_as_the_command_line_writes_it(tmp_path, monkeypatch):
    pytest.importorskip("numpy")
    monkeypatch.setenv("PATH", os.pathsep.join((os.path.dirname(sys.executable), os.environ["PATH"])))   # the python with numpy
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=216x384:r=3:d=2", "-f", "lavfi", "-i",
                    "color=white:s=216x384:r=3:d=1", "-filter_complex", "concat=n=2", "-start_number", "0",
                    str(tmp_path / "%05d.png")], check=True)
    assert st._measure(REMOTION, tmp_path) == [6, 5, 4, 3, 2, 1, 3, 2, 1]
