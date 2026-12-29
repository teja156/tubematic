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
  * A video filmed in 3D is also measured for what a still cannot show: a frame
    that the playing video draws differently from the frame drawn alone.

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


# ── an empty part of a 3D video's frame (TMDEV-272) ──────────────────────────

def test_near_black_is_counted_by_what_a_phone_shows(engine):
    """A pixel is near black by its luminance, so a navy that reads as black counts and a dim colour does not."""
    n = engine.WIDTH * engine.HEIGHT
    pictures = engine.np.zeros((4, n, 3), engine.np.int16)
    pictures[1, : n // 4] = (200, 180, 160)                 # a quarter lit: three quarters black
    pictures[2, :] = (11, 16, 48)                           # the navy of a sky that gives no light
    pictures[3, :] = (43, 63, 122)                          # a night blue that is still a colour
    assert engine.dark_shares(pictures) == [1.0, 0.75, 1.0, 0.0]
    # a share is given as it is counted: rounded, 24.96% would read as a quarter and fail a video that is under the line
    under = engine.np.full((1, n, 3), 200, engine.np.int16)
    under[0, :5176] = 0
    assert engine.dark_shares(under)[0] == 5176 / n and engine.dark_shares(under)[0] < st.DARK_SHARE
    # green counts most and blue least, as the eye has it
    edge = engine.np.zeros((2, n, 3), engine.np.int16)
    edge[0, :] = (0, 26, 0)
    edge[1, :] = (0, 0, 240)
    assert engine.dark_shares(edge) == [0.0, 1.0]


def test_a_quarter_of_the_frame_black_for_two_seconds_is_an_empty_stretch():
    assert (st.DARK_SHARE, st.DARK_SECS) == (0.25, 2.0)
    full, void = [0.05], [0.33]
    # six pictures are two seconds at three a second: five are not
    assert st.dark_stretches(full * 3 + void * 5 + full * 3, RATE) == []
    assert st.dark_stretches(full * 3 + void * 6 + full * 3, RATE) == [(1.0, 3.0, pytest.approx(0.33))]
    # the share is the line, and a stretch that runs to the end of the video counts
    assert st.dark_stretches([0.24] * 30, RATE) == []
    assert st.dark_stretches([0.05] * 3 + [0.25] * 9, RATE) == [(1.0, 4.0, pytest.approx(0.25))]
    # one lit picture ends a stretch: two short dark shots are no stretch
    assert st.dark_stretches(void * 5 + full + void * 5, RATE) == []
    # the mean of a stretch is reported, and stretches come in time order
    found = st.dark_stretches([0.3, 0.5, 0.7, 0.7, 0.5, 0.3] + full * 2 + [0.9] * 12, RATE)
    assert found == [(0.0, 2.0, pytest.approx(0.5)), (pytest.approx(8 / 3), pytest.approx(20 / 3), pytest.approx(0.9))]
    assert st.dark_stretches([], RATE) == []


def test_an_empty_stretch_is_named_with_its_seconds_its_share_and_the_words():
    out = st.empty_findings([(3.0, 7.0, 0.352)], TIMELINE)
    assert len(out) == 2 and out[1] == st.EMPTY_FIX
    assert out[0].startswith("3.0-7.0 s: about 35% of the frame is plain black for 4.0 s while the narrator says \"w6 ")
    assert st.empty_findings([(23.0, 45.0, 0.9)], TIMELINE)[0].endswith("for 22.0 s while nothing is said.")
    assert st.empty_findings([], TIMELINE) == []
    many = [(i * 10.0, i * 10.0 + 2 + i * 0.1, 0.4) for i in range(st.MAX_LISTED + 3)]
    listed = st.empty_findings(many, TIMELINE)
    assert len(listed) == st.MAX_LISTED + 2 and listed[-2] == "3 shorter empty stretches are not listed."
    # what does not fix it is said, because each one would pass the measure or hide the fault
    for wrong in ("specks, stars or dust", "a vignette", "the subject stretched"):
        assert wrong in st.EMPTY_FIX


def test_only_a_video_filmed_in_3d_is_measured_for_empty_black(drawing, monkeypatch):
    """A 2D Freestyle video on the dark canvas has black as its ground: nothing is held against it."""
    monkeypatch.setattr(st, "_measure", lambda *a: {"runs": [3, 2, 1], "dark": [0.6, 0.6, 0.6], "alone": []})
    assert _check(drawing)["empty"] == []
    monkeypatch.setattr(st, "_measure", lambda *a: {"runs": [9 - i for i in range(9)], "dark": [0.6] * 9, "alone": []})

    def nine(remotion_dir, name, args, *, timeout, props, public_dir, external_style, video_id):
        return subprocess.CompletedProcess(args, 0, json.dumps({"drawn": 9}) + "\n", "")
    monkeypatch.setattr(cartoon, "run_cli", nine)
    assert _check(drawing)["empty"] == []
    out = _check(drawing, three_d=True)
    assert out["status"] == "ok" and out["empty"][0].startswith("0.0-3.0 s: about 60% of the frame is plain black")
    # an engine from before the measure gives no shares: nothing is found, nothing breaks
    monkeypatch.setattr(st, "_measure", lambda *a: {"runs": [9 - i for i in range(9)], "dark": [], "alone": []})
    assert _check(drawing, three_d=True)["empty"] == []


# ── a frame that plays differently from its still (TMDEV-272) ────────────────

def test_the_engine_measures_how_much_of_a_frame_drawn_alone_differs_from_the_played_one(engine, tmp_path, monkeypatch):
    """A hall's columns lay in a heap in the finished video and stood in every still: 7 to 11% of the frame."""
    played = _pictures(engine, .5, .5, .5, .5)
    alone = {"00001.png": _pictures(engine, .5), "00003.png": _pictures(engine, .58)}
    (tmp_path / "alone").mkdir()
    for name in (*alone, "notes.txt", "00009.png"):               # one that is no picture, one past the strip's end
        (tmp_path / "alone" / name).write_bytes(b"x")
    monkeypatch.setattr(engine, "read", lambda source: alone[os.path.basename(source[-1])])
    found = engine.alone_shares(played, str(tmp_path))
    assert [i for i, _ in found] == [1, 3] and found[0][1] == 0.0 and abs(found[1][1] - 0.08) < 0.001
    # a strip drawn without them (a 2D video, an older renderer) has none
    assert engine.alone_shares(played, str(tmp_path / "nowhere")) == []
    # a change of tone nobody sees is no difference
    faint = _pictures(engine, .5)[0] // 200 * (200 - engine.LEVELS)
    assert engine.differing(faint, played[0]) == 0.0


def test_one_frame_of_every_scene_is_drawn_alone():
    """Two thirds into the scene: by then it has been drawn many times, and it is never the scene's first frame, which
    the playing video draws first too."""
    scenes = [{"startFrame": 0, "durationInFrames": 242}, {"startFrame": 242, "durationInFrames": 260},
              {"startFrame": 502, "durationInFrames": 12}, {"startFrame": 514, "durationInFrames": 300}]
    assert st.alone_frames({"scenes": scenes}) == [160, 420, 510, 710]
    assert all(f % st.EVERY == 0 for f in st.alone_frames({"scenes": scenes}))
    # a scene too short to hold a picture of the strip after its first frame gives none, and nothing breaks on a bad entry
    assert st.alone_frames({"scenes": [{"startFrame": 0, "durationInFrames": 8}, {"startFrame": 10, "durationInFrames": 10},
                                       {"startFrame": "x"}, {}, "x"]}) == []
    # a short scene that holds one picture after its first frame is compared on it
    assert st.alone_frames({"scenes": [{"startFrame": 12, "durationInFrames": 10}, {"startFrame": 22, "durationInFrames": 9}]}) == [20, 30]
    assert st.alone_frames({}) == []
    # a video of many scenes is sampled across its whole length
    many = st.alone_frames({"scenes": [{"startFrame": i * 60, "durationInFrames": 60} for i in range(30)]})
    assert len(many) == st.PLAYED_MAX and many[0] == 40 and many[-1] > 25 * 60 and many == sorted(many)


def test_a_frame_that_plays_differently_is_named_with_its_second_and_how_to_fix_it():
    assert st.played_findings([[16, 0.0], [41, 0.004]], TIMELINE) == []
    found = st.played_findings([[41, 0.1124], [16, 0.0], [75, 0.005]], TIMELINE)
    assert len(found) == 3 and found[-1] == st.PLAYED_FIX
    assert found[0].startswith('13.7 s, frame 410 (the narrator says "w26 w27 w28 w29"): about 11% of the picture is different')
    assert "The finished video shows the played picture." in found[0]
    assert found[1].startswith("25.0 s, frame 750") and "about 1% of the picture" in found[1]
    # the cause that was in a finished video is named, and what would hide the fault is ruled out
    for said in ("args={[new THREE", "useMemo", "preview_frames", "Covering the place, cutting the scene or moving the camera away is no fix"):
        assert said in st.PLAYED_FIX


def test_a_3d_videos_strip_is_drawn_once_more_before_it_is_given_up(drawing, monkeypatch):
    """A browser that did not start on a busy host failed a strip that drew a minute later, and an unmeasured video
    has nothing held against it: for a 3D video that would let through what only the strip can find."""
    calls = []

    def measure(*a):
        calls.append(1)
        if len(calls) % 2:
            raise st.NotDrawn("the strip could not be drawn: the browser did not start")
        return {"runs": [3, 2, 1], "dark": [0.0] * 3, "alone": []}
    monkeypatch.setattr(st, "measure", measure)
    assert _check(drawing, three_d=True)["status"] == "ok" and len(calls) == 2
    out = _check(drawing)                                               # a 2D video is not tried twice
    assert out["status"] == "unavailable" and "browser did not start" in out["why"] and len(calls) == 3
    # only a drawing that failed is tried again: a busy video, a missing tool or a time limit would fail the same way,
    # and the reason given is the one that happened
    again = []

    def busy(*a):
        again.append(1)
        raise st.Unmeasured("another tool was drawing the video")
    monkeypatch.setattr(st, "measure", busy)
    assert _check(drawing, three_d=True) == {"status": "unavailable", "why": "another tool was drawing the video",
                                             "findings": [], "empty": [], "played": []}
    assert len(again) == 1
    # and a drawing that fails twice is given up
    monkeypatch.setattr(st, "measure", lambda *a: (_ for _ in ()).throw(st.NotDrawn("no")))
    assert _check(drawing, three_d=True)["why"] == "no"


def test_the_command_that_fails_is_a_drawing_that_can_be_tried_again(drawing):
    drawing["seen"]["code"] = 1
    with pytest.raises(st.NotDrawn):
        st.measure(drawing["jobs"], VID, REMOTION, CONFIG, ("preview", "judge"), False)
    assert drawing["seen"]["name"] == "strip"


def test_a_strip_that_ran_out_of_time_is_not_tried_again(drawing, monkeypatch):
    """It would run out of time again, and a 3D video would wait twice the budget to learn nothing."""
    calls = []

    def run_cli(remotion_dir, name, args, *, timeout, props, public_dir, external_style, video_id):
        calls.append(name)
        return subprocess.CompletedProcess(args, 1, "", "the strip was not drawn within 300 s (195 pictures were)")
    monkeypatch.setattr(cartoon, "run_cli", run_cli)
    out = _check(drawing, three_d=True)
    assert out["status"] == "unavailable" and "not drawn within 300 s" in out["why"] and calls == ["strip"]
    # the words are the strip tool's own
    assert st.OUT_OF_TIME in (REMOTION / "cartoon-tools" / "strip.mjs").read_text()


def test_only_a_video_filmed_in_3d_has_frames_drawn_alone(drawing, monkeypatch):
    config = {**CONFIG, "scenes": [{"startFrame": 0, "durationInFrames": 300}, {"startFrame": 300, "durationInFrames": 300}]}

    def check(three_d):
        return st.check(drawing["jobs"], VID, REMOTION, config, TIMELINE, ("preview", "judge"), False, three_d=three_d)
    monkeypatch.setattr(st, "_measure", lambda *a: {"runs": [3, 2, 1], "dark": [0.0] * 3, "alone": [[20, 0.09], [50, 0.0]]})
    assert check(False)["played"] == [] and len(drawing["seen"]["args"]) == 4
    out = check(True)
    assert drawing["seen"]["args"][4] == "200,500"
    assert out["status"] == "ok" and out["why"] == ""
    assert len(out["played"]) == 2 and out["played"][0].startswith("6.7 s, frame 200")
    # an engine or a renderer from before the measure, or a strip whose time ran out, draws none or fewer: nothing is
    # found and nothing breaks, and the record says that those scenes were not compared
    monkeypatch.setattr(st, "_measure", lambda *a: {"runs": [3, 2, 1], "dark": [0.0] * 3, "alone": [[20, 0.0]]})
    out = check(True)
    assert out["status"] == "ok" and out["played"] == [] and out["why"].startswith("1 of the 2 frames")
    monkeypatch.setattr(st, "_measure", lambda *a: {"runs": [3, 2, 1], "dark": [0.0] * 3, "alone": []})
    out = check(True)
    assert out["played"] == [] and out["why"].startswith("2 of the 2 frames") and "preview_frames" in out["why"]
    assert check(False)["why"] == ""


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
    monkeypatch.setattr(st, "_measure", lambda remotion_dir, folder: {"runs": [3, 2, 1], "dark": [0.0, 0.0, 0.0], "alone": []})
    return {"jobs": jobs, "judge": judge, "seen": seen}


def _check(d, mascot=False, three_d=False):
    return st.check(d["jobs"], VID, REMOTION, CONFIG, TIMELINE, ("preview", "judge"), mascot, three_d=three_d)


def test_the_strip_is_the_video_without_captions_and_watermark(drawing):
    assert _check(drawing, mascot=True) == {"status": "ok", "why": "", "findings": [], "empty": [], "played": []}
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
    assert out["status"] == "unavailable" and "it broke" in out["why"] and out["findings"] == [] and out["empty"] == []
    assert out["played"] == []
    drawing["seen"]["code"] = 0
    monkeypatch.setattr(st, "_measure", lambda *a: {"runs": [2, 1], "dark": [0.0, 0.0], "alone": []})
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
    (tmp_path / "alone").mkdir()
    shutil.copy(tmp_path / "00007.png", tmp_path / "alone" / "00002.png")      # white where the strip is black
    shutil.copy(tmp_path / "00007.png", tmp_path / "alone" / "00008.png")
    assert st._measure(REMOTION, tmp_path) == {"runs": [6, 5, 4, 3, 2, 1, 3, 2, 1],
                                               "dark": [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.0, 0.0, 0.0],
                                               "alone": [[2, 1.0], [8, 0.0]]}
