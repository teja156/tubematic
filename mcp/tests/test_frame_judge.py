"""The frame judge (TMDEV-263): every video is judged by somebody other than
its author before it is queued.

What matters here:

  * The verdict is two judges agreeing on every frame, a third on a split:
    one opinion on "does this picture show the sentence" is noise.
  * A verdict is about the video as it was drawn. A scene-config, a timeline
    or a scene source written afterwards must need a new one, or a fix (or a
    regression) after a PASS would be queued unjudged.
  * A video the judges keep failing is handed to a person after three rounds
    and never held for good, and submit_render says so on the row, so Auto
    Pilot does not approve it.
  * A tool that cannot draw is not a reason to stop every video.
  * A picture that stands still too long (stillness.py, TMDEV-265) fails the
    round beside the judges' frames, under the same limit, so it cannot trap a
    video either.

Run from repo root: pytest mcp/tests/
"""
import json

import pytest

import frame_judge as fj
import frame_preview as fp
import server
import stillness

VID = "vid_judge"
SEGMENTS = [{"id": f"s{i + 1}", "startFrame": i * 100, "endFrame": i * 100 + 90} for i in range(4)]
WORDS = [{"word": f"w{k}", "startFrame": k * 10, "endFrame": k * 10 + 8} for k in range(40)]
TIMELINE = {"totalFrames": 400, "fps": 30, "segments": SEGMENTS, "words": WORDS}
CONFIG = {"totalFrames": 400, "fps": 30,
          "scenes": [{"type": "generated", "src": f"{VID}/Main", "startFrame": 0, "durationInFrames": 400}]}


@pytest.fixture
def job(tmp_path, monkeypatch):
    """A VOICE_READY video with its three job files and one scene source, and a stand-in for the
    renderer that writes one PNG per frame asked for."""
    jobs, scenes = tmp_path / "jobs", tmp_path / "scenes"
    d = jobs / VID
    d.mkdir(parents=True)
    (d / "scene-config.json").write_text(json.dumps(CONFIG))
    (d / "timeline.json").write_text(json.dumps(TIMELINE))
    (d / "audio.mp3").write_bytes(b"\0" * 10)
    (scenes / VID).mkdir(parents=True)
    (scenes / VID / "Main.tsx").write_text("export default () => null;\n")
    drawn = []

    def fake_preview(jobs_dir, video_id, remotion_dir, frames, *, watermark, mascot_code, subdir="", most=6):
        folder = jobs_dir / video_id / "preview" / subdir
        folder.mkdir(parents=True, exist_ok=True)
        drawn.append(list(frames))
        out = []
        for f in frames:
            (folder / f"f{f:04d}.png").write_bytes(b"png")
            out.append(folder / f"f{f:04d}.png")
        return out
    monkeypatch.setattr(fp, "preview", fake_preview)
    # what the stillness check answers: a test sets still["findings"] or still["status"]
    still = {"status": "ok", "why": "", "findings": []}
    monkeypatch.setattr(stillness, "check", lambda *a, **k: dict(still))
    return {"jobs": jobs, "scenes": scenes, "dir": d, "drawn": drawn, "still": still}


def _judge(job):
    return fj.judge(job["jobs"], VID, None, job["scenes"], watermark=True, mascot_code=None, look="- the look\n")


def _answers(frames, bad=(), seen="a thing", **more):
    return {"frames": [{"frame": f, "seen": seen, "shows": f not in bad, "clean": True, "why": "because",
                        **({"fix": "show the thing"} if f in bad else {})} for f in frames], **more}


def _look(job):
    """What a judge does first: open every still."""
    for f in fj._read(job["jobs"], VID).get("frames") or []:
        fj.note_read(job["jobs"], VID, f["frame"])


def _record(job, answers, look=True):
    if look:
        _look(job)
    return fj.record(job["jobs"], VID, job["scenes"], answers, "- the look\n")


# ── which frames ─────────────────────────────────────────────────────────────

def test_the_frames_are_the_opening_one_late_in_each_sentence_and_the_last():
    frames = fj.pick_frames(CONFIG, TIMELINE)
    assert [f["frame"] for f in frames] == [0, 58, 158, 258, 358, 399]
    assert frames[0]["what"] == "the opening frame" and frames[-1]["what"] == "the last frame"
    assert frames[1]["what"] == "sentence 1"
    # each frame carries the narration of the segment it falls in
    assert frames[1]["says"] == " ".join(f"w{k}" for k in range(10))
    assert frames[2]["says"].startswith("w10 ")


def test_an_insert_and_a_custom_scene_are_seen_at_their_middle():
    cfg = dict(CONFIG, inserts=[{"style": "code_scenes", "startFrame": 100, "durationInFrames": 60},
                                {"style": "custom", "startFrame": 200, "durationInFrames": 80}])
    what = {f["frame"]: f["what"] for f in fj.pick_frames(cfg, TIMELINE)}
    # both middles fall on a word's first frame, where its caption is still fading in
    assert what[130 + fj.CAPTION_SETTLE] == "an insert scene" and what[240 + fj.CAPTION_SETTLE] == "a custom scene"


def test_a_frame_is_never_taken_while_a_caption_fades_in():
    """A caption starts on a word and fades in over its first frames. A judge
    shown that frame calls the caption unreadable, and the video fails on the
    luck of where 65% of a sentence fell."""
    seg = [{"id": "s0", "startFrame": 0, "endFrame": 100}]

    def late(words):
        tl = {"totalFrames": 100, "segments": seg, "words": [{"word": "w", "startFrame": w} for w in words]}
        return fj.pick_frames({}, tl)[1]["frame"]

    assert late([]) == 65 and late([40, 90]) == 65
    # on the word, and one frame before the fade ends
    assert late([65]) == 65 + fj.CAPTION_SETTLE and late([62]) == 62 + fj.CAPTION_SETTLE
    assert late([65 - fj.CAPTION_SETTLE]) == 65
    # words packed tighter than a fade: past the last of the run
    assert late([64, 67, 70]) == 70 + fj.CAPTION_SETTLE
    # nowhere to go before the next sentence starts: the frame stays where it was
    tl = {"totalFrames": 200, "segments": [{"id": "a", "startFrame": 0, "endFrame": 100}, {"id": "b", "startFrame": 67, "endFrame": 200}],
          "words": [{"word": "w", "startFrame": 65}]}
    assert fj.pick_frames({}, tl)[1]["frame"] == 65
    assert "caught fading in" in fj.judge_prompt("v", [{"frame": 0, "what": "the opening frame", "says": "x"}], "")


def test_a_long_video_is_thinned_to_twelve_frames_keeping_both_ends():
    segs = [{"id": f"s{i}", "startFrame": i * 50, "endFrame": i * 50 + 45} for i in range(30)]
    frames = [f["frame"] for f in fj.pick_frames({"scenes": []}, {"totalFrames": 1500, "segments": segs, "words": []})]
    assert len(frames) == fj.MAX_FRAMES and frames[0] == 0 and frames[-1] == 1499
    assert frames == sorted(set(frames))


def test_more_inserts_than_there_is_room_for_never_cost_the_last_frame():
    cfg = {"inserts": [{"style": "code_scenes", "startFrame": 100 + i * 200, "durationInFrames": 60} for i in range(14)]}
    frames = [f["frame"] for f in fj.pick_frames(cfg, {"totalFrames": 3000, "segments": [], "words": []})]
    assert len(frames) == fj.MAX_FRAMES and frames[0] == 0 and frames[-1] == 2999


def test_a_timeline_without_segments_still_gets_its_ends():
    assert [f["frame"] for f in fj.pick_frames({}, {"totalFrames": 90, "words": []})] == [0, 58, 89]


# ── the verdict ──────────────────────────────────────────────────────────────

def test_the_first_call_draws_the_stills_and_asks_for_two_judges(job):
    status = _judge(job)
    assert job["drawn"] == [[0, 58, 158, 258, 358, 399]]
    assert status["need"] == "two judges" and status["passed"] is False
    assert f'judge_read_frame("{VID}", <frame>)' in status["judge_prompt"]
    assert "- the look" in status["judge_prompt"] and "w10 w11" in status["judge_prompt"]
    assert "FRESH subagent" in status["how"]
    # a second call for the same video draws nothing new
    assert _judge(job)["need"] == "two judges" and len(job["drawn"]) == 1


def test_two_judges_who_agree_pass_it(job):
    frames = _judge(job)["frames"]
    assert _record(job, _answers(frames))["need"] == "a second judge"
    done = _record(job, _answers(frames, seen="another view"))
    assert done["passed"] is True and done["need"] is None and done["summary"].startswith("PASS")
    assert fj.gate(job["jobs"], VID, job["scenes"]) == ("passed", [])


def test_a_pass_given_before_an_upgrade_that_draws_differently_is_judged_again(job, monkeypatch):
    """The config, the timeline and the scenes are the same; the release that draws them is not (TMDEV-265)."""
    monkeypatch.setattr(fj, "JUDGED_AS", "1")
    frames = _judge(job)["frames"]
    _record(job, _answers(frames))
    assert _record(job, _answers(frames, seen="another view"))["passed"] is True
    monkeypatch.setattr(fj, "JUDGED_AS", "2")
    again = _judge(job)
    assert again["passed"] is False and again["need"] == "two judges" and again["failed_rounds"] == 0


def test_answers_for_stills_nobody_opened_are_refused(job):
    """Each judge opens every still itself: the reads are forgotten when a judge records."""
    frames = _judge(job)["frames"]
    with pytest.raises(fj.JudgeError, match="nobody has opened frames 0, 58"):
        _record(job, _answers(frames), look=False)
    fj.note_read(job["jobs"], VID, 0)
    with pytest.raises(fj.JudgeError, match="nobody has opened frames 58, 158"):
        _record(job, _answers(frames), look=False)
    assert _record(job, _answers(frames))["need"] == "a second judge"
    with pytest.raises(fj.JudgeError, match="nobody has opened"):
        _record(job, _answers(frames, seen="second"), look=False)
    # a frame that was never drawn is not a read
    fj.note_read(job["jobs"], VID, 59)
    assert 59 not in fj._read(job["jobs"], VID)["reads"]


def test_identical_answers_are_not_a_second_judge(job):
    frames = _judge(job)["frames"]
    _record(job, _answers(frames))
    with pytest.raises(fj.JudgeError, match="identical"):
        _record(job, _answers(frames))


def test_a_split_goes_to_a_third_judge_and_the_majority_decides(job):
    frames = _judge(job)["frames"]
    _record(job, _answers(frames))
    split = _record(job, _answers(frames, bad={158}))
    assert split["need"] == "a third judge to break the tie" and split["tie"] == [158]
    assert fj.gate(job["jobs"], VID, job["scenes"])[0] == "owed"
    assert _judge(job)["judge_prompt"]
    third = _record(job, _answers(frames, seen="third view"))
    assert third["passed"] is True and third["judges"] == 3


def test_two_judges_who_fail_a_frame_fail_the_video_with_the_fix(job):
    frames = _judge(job)["frames"]
    _record(job, _answers(frames, bad={158}))
    done = _record(job, _answers(frames, bad={158}, seen="second view"))
    assert done["passed"] is False and done["fails"] == [158] and done["failed_rounds"] == 1
    assert "frame 158 does not show what is said" in done["findings"][0] and "show the thing" in done["findings"][0]
    state, findings = fj.gate(job["jobs"], VID, job["scenes"])
    assert state == "failed" and findings == done["findings"]
    with pytest.raises(fj.JudgeError, match="already decided"):
        _record(job, _answers(frames, seen="late"))


def test_a_defect_fails_a_frame_that_shows_its_sentence(job):
    frames = _judge(job)["frames"]
    for seen in ("a", "b"):
        a = _answers(frames, seen=seen)
        a["frames"][0].update(clean=False, fix="move the label off the caption")
        done = _record(job, a)
    assert done["fails"] == [0] and "frame 0 has a defect" in done["findings"][0]


@pytest.mark.parametrize("mutate, fragment", [
    (lambda a: a["frames"].pop(), "one entry for each"),
    (lambda a: a["frames"][0].update(frame=7), "frame 0 belongs"),
    (lambda a: a["frames"][0].update(shows="yes"), "true or false"),
    (lambda a: a["frames"][0].update(why=""), "one sentence"),
    (lambda a: a["frames"][0].update(shows=False), "needs a fix line"),
    (lambda a: a["frames"][0].update(extra=1), "frame 0 belongs"),
])
def test_malformed_answers_are_refused(job, mutate, fragment):
    a = _answers(_judge(job)["frames"])
    mutate(a)
    with pytest.raises(fj.JudgeError, match=fragment):
        _record(job, a)


def test_an_agent_without_subagents_records_one_answer_and_the_summary_says_so(job):
    frames = _judge(job)["frames"]
    done = _record(job, _answers(frames, self_judged=True))
    assert done["passed"] is True and "judged its own frames" in done["summary"]


# ── a verdict is for the video as it was drawn ───────────────────────────────

@pytest.mark.parametrize("change", ["config", "timeline", "scene"])
def test_a_change_after_the_verdict_needs_a_new_one(job, change):
    frames = _judge(job)["frames"]
    _record(job, _answers(frames))
    _record(job, _answers(frames, seen="b"))
    assert fj.gate(job["jobs"], VID, job["scenes"])[0] == "passed"
    if change == "config":
        (job["dir"] / "scene-config.json").write_text(json.dumps(dict(CONFIG, canvas="light")))
    elif change == "timeline":
        (job["dir"] / "timeline.json").write_text(json.dumps(dict(TIMELINE, fps=31)))
    else:
        (job["scenes"] / VID / "Main.tsx").write_text("export default () => 1;\n")
    assert fj.gate(job["jobs"], VID, job["scenes"]) == ("missing", [])
    again = _judge(job)
    assert again["need"] == "two judges" and len(job["drawn"]) == 2


def test_a_judge_cannot_record_for_stills_of_an_older_video(job):
    frames = _judge(job)["frames"]
    (job["scenes"] / VID / "Main.tsx").write_text("export default () => 1;\n")
    with pytest.raises(fj.JudgeError, match="changed after these stills"):
        _record(job, _answers(frames))


# ── three failed rounds hand the video to a person ───────────────────────────

def _fail_a_round(job, n):
    (job["scenes"] / VID / "Main.tsx").write_text(f"export default () => {n};\n")
    frames = _judge(job)["frames"]
    _record(job, _answers(frames, bad={0}, seen=f"a{n}"))
    return _record(job, _answers(frames, bad={0}, seen=f"b{n}"))


def test_the_third_failed_round_hands_it_over(job):
    assert fj.gate(job["jobs"], VID, job["scenes"])[0] == "missing"
    assert "judge_frames again" in _fail_a_round(job, 1)["next"]
    assert fj.gate(job["jobs"], VID, job["scenes"])[0] == "failed"
    _fail_a_round(job, 2)
    assert fj.gate(job["jobs"], VID, job["scenes"])[0] == "failed"
    last = _fail_a_round(job, 3)
    assert last["failed_rounds"] == fj.MAX_ROUNDS and "goes to a person" in last["next"]
    # each failed round keeps what the judges found, after its answers are replaced by the next round's
    rounds = fj._read(job["jobs"], VID)["rounds"]
    assert [r["fails"] for r in rounds] == [[0], [0], [0]]
    assert all("frame 0 does not show what is said" in r["findings"][0] for r in rounds)
    state, findings = fj.gate(job["jobs"], VID, job["scenes"])
    assert state == "handed_over" and findings
    # a fix after that is judged again, and a pass is a pass
    (job["scenes"] / VID / "Main.tsx").write_text("export default () => 'fixed';\n")
    assert fj.gate(job["jobs"], VID, job["scenes"])[0] == "missing"
    frames = _judge(job)["frames"]
    _record(job, _answers(frames, seen="x"))
    _record(job, _answers(frames, seen="y"))
    assert fj.gate(job["jobs"], VID, job["scenes"]) == ("passed", [])


# ── a round left before the judges decided it ────────────────────────────────

def _change(job, n):
    (job["scenes"] / VID / "Main.tsx").write_text(f"export default () => 'change {n}';\n")


def test_a_fix_after_one_judge_failed_a_frame_counts_as_a_failed_round(job):
    frames = _judge(job)["frames"]
    assert _record(job, _answers(frames, bad={0}))["need"] == "a second judge"
    _change(job, 1)                                    # the author fixes on the first judge's finding
    again = _judge(job)
    assert again["failed_rounds"] == 1 and again["need"] == "two judges"
    assert "after a judge failed frame 0" in again["note"] and "failed round 1 of 3" in again["note"]
    left = fj._read(job["jobs"], VID)["rounds"]
    assert [(r["fails"], r["judges"]) for r in left] == [([0], 1)]
    assert "frame 0 does not show what is said" in left[0]["findings"][0]
    # asking again for the same video counts nothing more and repeats no note
    same = _judge(job)
    assert same["failed_rounds"] == 1 and "note" not in same


def test_a_fix_while_the_judges_are_split_counts_as_a_failed_round(job):
    frames = _judge(job)["frames"]
    _record(job, _answers(frames))
    assert "third" in _record(job, _answers(frames, bad={58}, seen="b"))["need"]
    _change(job, 1)
    assert _judge(job)["failed_rounds"] == 1
    assert fj._read(job["jobs"], VID)["rounds"][0]["judges"] == 2


def test_a_change_after_a_judge_who_failed_nothing_counts_nothing(job):
    frames = _judge(job)["frames"]
    _record(job, _answers(frames))
    _change(job, 1)
    again = _judge(job)
    assert again["failed_rounds"] == 0 and "note" not in again
    # nor does a change before any judge answered
    _change(job, 2)
    assert _judge(job)["failed_rounds"] == 0


def test_rounds_left_after_the_first_judge_reach_the_limit(job):
    for n in (1, 2, 3):
        _change(job, n)
        _record(job, _answers(_judge(job)["frames"], bad={0}, seen=f"a{n}"))
    _change(job, 4)
    status = _judge(job)
    assert status["failed_rounds"] == fj.MAX_ROUNDS
    assert fj.gate(job["jobs"], VID, job["scenes"])[0] == "owed"
    # the next round the judges fail hands the video over
    _record(job, _answers(status["frames"], bad={0}, seen="a"))
    _record(job, _answers(status["frames"], bad={0}, seen="b"))
    assert fj.gate(job["jobs"], VID, job["scenes"])[0] == "handed_over"


# ── a picture that stands still ──────────────────────────────────────────────

STILL = ["10.0-16.0 s: the picture stays the same for 6.0 s.", "To fix it, show the words."]


def test_a_still_picture_fails_a_video_whose_frames_all_pass(job):
    job["still"]["findings"] = STILL
    status = _judge(job)
    # the author is told at once, and told to let the judges answer before it changes anything
    assert status["need"] == "two judges" and status["stillness"] == STILL
    assert "before you change anything" in status["stillness_note"]
    _record(job, _answers(status["frames"]))
    done = _record(job, _answers(status["frames"], seen="b"))
    assert done["passed"] is False and done["fails"] == [] and done["findings"] == STILL
    assert done["summary"] == "FAIL: the picture stands still too long" and done["failed_rounds"] == 1
    assert fj.gate(job["jobs"], VID, job["scenes"]) == ("failed", STILL)
    # the verdict is about this video: asking again measures and draws nothing new
    job["still"]["findings"] = []
    assert _judge(job)["findings"] == STILL
    # and a changed one is measured again
    _change(job, 1)
    status = _judge(job)
    assert "stillness" not in status and status["failed_rounds"] == 1
    _record(job, _answers(status["frames"], seen="c"))
    assert _record(job, _answers(status["frames"], seen="d"))["passed"] is True


def test_a_still_picture_is_listed_beside_the_judges_findings(job):
    job["still"]["findings"] = STILL
    frames = _judge(job)["frames"]
    _record(job, _answers(frames, bad={58}))
    done = _record(job, _answers(frames, bad={58}, seen="b"))
    assert done["fails"] == [58] and done["findings"][1:] == STILL and "frame 58" in done["findings"][0]
    assert "frame 58" in done["summary"] and "stands still" in done["summary"]
    assert fj._read(job["jobs"], VID)["rounds"][0]["findings"] == done["findings"]


def test_a_still_picture_never_traps_a_video(job):
    """Three failed rounds hand it over, also when the author changes the video as soon as it reads
    the measure. The video as it is then is still looked at by judges first."""
    job["still"]["findings"] = STILL
    _judge(job)
    for n in (1, 2, 3):
        _change(job, n)
        status = _judge(job)
        assert status["failed_rounds"] == n and "found to stand still" in status["note"]
    assert fj.gate(job["jobs"], VID, job["scenes"])[0] == "owed"
    _record(job, _answers(status["frames"]))
    _record(job, _answers(status["frames"], seen="b"))
    assert fj.gate(job["jobs"], VID, job["scenes"]) == ("handed_over", STILL)


def test_a_picture_that_could_not_be_measured_is_said_and_holds_nothing_back(job):
    job["still"].update(status="unavailable", why="the renderer gave up")
    status = _judge(job)
    assert "not measured" in status["stillness"] and "the renderer gave up" in status["stillness"]
    _record(job, _answers(status["frames"]))
    done = _record(job, _answers(status["frames"], seen="b"))
    assert done["passed"] is True and "not measured" in done["stillness"]


def test_a_verdict_from_before_the_check_still_stands(job):
    frames = _judge(job)["frames"]
    rec = fj._read(job["jobs"], VID)
    del rec["stillness"]
    fj._write(job["jobs"], VID, rec)
    _record(job, _answers(frames))
    assert _record(job, _answers(frames, seen="b"))["passed"] is True


# ── a tool that cannot draw ──────────────────────────────────────────────────

def test_stills_that_cannot_be_drawn_are_recorded_and_pass(job, monkeypatch):
    def down(*a, **k):
        raise fp.PreviewUnavailable("the renderer is not ready")
    monkeypatch.setattr(fp, "preview", down)
    status = _judge(job)
    assert status["passed"] is True and "not ready" in status["unavailable"] and "judge_prompt" not in status
    assert fj.gate(job["jobs"], VID, job["scenes"]) == ("passed", [])
    with pytest.raises(fj.JudgeError, match="no stills to judge"):
        _record(job, _answers([0]))


def test_a_refused_request_is_an_error_and_records_nothing(job, monkeypatch):
    def busy(*a, **k):
        raise fp.PreviewError("another preview is still running")
    monkeypatch.setattr(fp, "preview", busy)
    with pytest.raises(fj.JudgeError, match="still running"):
        _judge(job)
    assert fj.gate(job["jobs"], VID, job["scenes"])[0] == "missing"


def test_a_3d_world_video_is_sent_to_its_beat_gate(job):
    (job["dir"] / "scene-config.json").write_text(json.dumps({"scenes": [
        {"type": "generated", "src": f"{VID}/CartoonShort", "props": {"cartoon3d": {"beats": [{}]}}}]}))
    with pytest.raises(fj.JudgeError, match="beat gate"):
        _judge(job)


# ── submit_render and the tools ──────────────────────────────────────────────

@pytest.fixture
def queued(job, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DB_FILE", tmp_path / "test.db")
    monkeypatch.setattr(server, "JOBS_DIR", job["jobs"])
    monkeypatch.setattr(server, "SCENES_DIR", job["scenes"])
    monkeypatch.setattr(fp, "look_recorded", lambda jobs_dir, video_id: True)
    server._init_db()
    with server._conn() as con:
        con.execute("INSERT INTO videos (id, topic, status, visual_style, voice_file_path, timeline_path, "
                    "scene_config_path, created_at, updated_at) VALUES (?, 't', 'VOICE_READY', 'night_signal', "
                    "'a', 't', 's', 'x', 'x')", (VID,))
    return job


def _tool_record(answers):
    """A judge at the tools: open every still, then record."""
    for a in answers["frames"]:
        server.judge_read_frame(VID, a["frame"])
    return server.judge_frames_record(VID, answers)


def _verdict_on_row():
    with server._conn() as con:
        return con.execute("SELECT status, judge_verdict FROM videos WHERE id = ?", (VID,)).fetchone()


def test_submit_render_refuses_a_video_the_judges_have_not_passed(queued):
    out = server.submit_render(VID)
    assert out["error"] == "judge_not_passed" and "judge_frames" in out["detail"]
    status = server.judge_frames(VID)
    assert status["need"] == "two judges"
    # the judges are told the style's own look
    assert "pictogram" in status["judge_prompt"].lower()
    _tool_record(_answers(status["frames"]))
    assert "A judge is still owed" in server.submit_render(VID)["detail"]
    assert _tool_record(_answers(status["frames"], seen="b"))["passed"] is True
    assert server.submit_render(VID)["judge"] == "passed"
    assert tuple(_verdict_on_row()) == ("RENDER_QUEUED", "passed")


def test_a_failed_verdict_is_named_in_the_refusal(queued):
    frames = server.judge_frames(VID)["frames"]
    _tool_record(_answers(frames, bad={0}))
    _tool_record(_answers(frames, bad={0}, seen="b"))
    out = server.submit_render(VID)
    assert out["error"] == "judge_not_passed" and "frame 0 does not show what is said" in out["detail"]
    assert tuple(_verdict_on_row()) == ("VOICE_READY", "")


def test_a_handed_over_video_is_queued_with_the_findings_in_a_comment(queued):
    for n in (1, 2, 3):
        _fail_a_round(queued, n)
    out = server.submit_render(VID)
    assert out["status"] == "queued" and out["judge"] == "handed_over"
    assert tuple(_verdict_on_row()) == ("RENDER_QUEUED", "handed_over")
    with server._conn() as con:
        comment = con.execute("SELECT content FROM comments WHERE video_id = ?", (VID,)).fetchone()[0]
    assert "failed this video 3 times" in comment and "frame 0" in comment


def test_the_judge_reads_only_the_frames_that_were_drawn(queued):
    server.judge_frames(VID)
    seen = server.judge_read_frame(VID, 58)
    assert json.loads(seen[0]) == {"video_id": VID, "frame": 58}
    assert "error" in server.judge_read_frame(VID, 59)
    # a picture an older round left in the folder is not one of this round's frames
    (queued["dir"] / "preview" / "judge" / "f0059.png").write_bytes(b"old")
    assert "58, 158" in server.judge_read_frame(VID, 59)["error"]
    assert "error" in server.judge_read_frame(VID, -1)
    assert "error" in server.judge_read_frame("../x", 0)


def test_the_tools_answer_an_unknown_video_and_bad_answers_with_an_error(queued):
    assert "error" in server.judge_frames("vid_none")
    server.judge_frames(VID)
    assert "one entry for each" in server.judge_frames_record(VID, {"frames": []})["error"]


def test_a_3d_world_video_is_not_asked_for_frame_judges(queued):
    (queued["dir"] / "scene-config.json").write_text(json.dumps({"scenes": [
        {"type": "generated", "src": f"{VID}/CartoonShort", "props": {"cartoon3d": {"beats": [{}]}}}]}))
    assert server._judge_block(VID) == (None, "passed", [])


def test_an_unreadable_config_is_not_a_way_past_the_judges(queued):
    (queued["dir"] / "scene-config.json").write_text("{not json")
    assert server._judge_block(VID)[0]["error"] == "judge_not_passed"


def test_the_inserts_of_a_video_add_their_look_to_the_prompt(queued):
    (queued["dir"] / "scene-config.json").write_text(json.dumps(dict(CONFIG, inserts=[
        {"style": "custom", "scene": "x", "startFrame": 200, "durationInFrames": 80},
        {"style": "code_scenes", "startFrame": 100, "durationInFrames": 60}])))
    look = server._judge_look(VID)
    assert "This is a custom scene" in look and server.tvs.INSERT_PACKS["code_scenes"]["insert"]["review"] in look
