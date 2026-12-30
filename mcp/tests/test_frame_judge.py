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
  * The judges also answer for the video as a whole (TMDEV-270): "narration"
    for every video, "idea" for a Freestyle video that has one. Each is decided
    like a frame (two agree, a third breaks a split), fails the round like a
    frame, and counts toward the same three-round hand-over.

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
IDEA = {"opening": "A phone lights up in a dark bedroom.", "middle": "Its light climbs the wall with every message.",
        "payoff": "The whole room is red."}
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
    drawn, as_played = [], []

    def fake_preview(jobs_dir, video_id, remotion_dir, frames, *, watermark, mascot_code, subdir="", most=6, played=False):
        folder = jobs_dir / video_id / "preview" / subdir
        folder.mkdir(parents=True, exist_ok=True)
        drawn.append(list(frames))
        as_played.append(played)
        out = []
        for f in frames:
            (folder / f"f{f:04d}.png").write_bytes(b"png")
            out.append(folder / f"f{f:04d}.png")
        return out
    monkeypatch.setattr(fp, "preview", fake_preview)
    # what the stillness check answers: a test sets still["findings"] or still["status"]
    still = {"status": "ok", "why": "", "findings": []}
    monkeypatch.setattr(stillness, "check", lambda *a, **k: dict(still))
    return {"jobs": jobs, "scenes": scenes, "dir": d, "drawn": drawn, "played": as_played, "still": still}


def _judge(job, idea=None, three_d=False):
    return fj.judge(job["jobs"], VID, None, job["scenes"], watermark=True, mascot_code=None, look="- the look\n",
                    idea=idea, three_d=three_d)


def _video(narration=True, idea=None, **over):
    """A judge's answer for the video as a whole; idea is left out of the answer unless given."""
    said = {"narration": narration, "why": "the pictures follow the words"}
    if idea is not None:
        said["idea"] = idea
    if not narration or idea is False:
        said["fix"] = "draw what the narrator names"
    return {**said, **over}


def _answers(frames, bad=(), seen="a thing", video=None, **more):
    return {"frames": [{"frame": f, "seen": seen, "shows": f not in bad, "clean": True, "why": "because",
                        **({"fix": "show the thing"} if f in bad else {})} for f in frames],
            "video": video if video is not None else _video(), **more}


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


# ── what a judge is asked ────────────────────────────────────────────────────

def test_the_prompt_always_asks_the_narration_question_and_the_idea_only_with_an_idea(job):
    plain = _judge(job)["judge_prompt"]
    assert "3. narration:" in plain and '"narration": true or false' in plain
    assert "4. idea:" not in plain and '"idea"' not in plain and "Opening:" not in plain
    assert "then one question about the video as a whole" in plain
    with_idea = fj.judge_prompt(VID, fj._read(job["jobs"], VID)["frames"], "- the look", IDEA)
    assert "3. narration:" in with_idea and "4. idea:" in with_idea
    for line in (f"Opening: {IDEA['opening']}", f"Middle: {IDEA['middle']}", f"Payoff: {IDEA['payoff']}"):
        assert line in with_idea
    assert '"narration": true or false, "idea": true or false' in with_idea
    assert "then two questions about the video as a whole" in with_idea


def test_the_status_prompt_of_a_video_with_an_idea_carries_it(job):
    status = _judge(job, IDEA)
    assert f"Opening: {IDEA['opening']}" in status["judge_prompt"]
    # asking again for the same video and idea gives the same prompt and draws nothing new
    assert _judge(job, IDEA)["judge_prompt"] == status["judge_prompt"] and len(job["drawn"]) == 1


def test_the_idea_is_kept_in_the_record_and_another_idea_starts_a_new_round(job):
    """The judges' answers were about one idea: with the same files but another idea (or none) they are void."""
    frames = _judge(job, IDEA)["frames"]
    rec = fj._read(job["jobs"], VID)
    assert rec["idea"] == IDEA and rec["checks"] == ["narration", "idea"]
    _record(job, _answers(frames, video=_video(idea=True)))
    other = dict(IDEA, payoff="The room is empty.")
    again = _judge(job, other)
    assert again["need"] == "two judges" and len(job["drawn"]) == 2
    assert fj._read(job["jobs"], VID)["idea"] == other
    # no idea at all asks the narration alone, and is a new round too
    plain = _judge(job)
    assert plain["need"] == "two judges" and len(job["drawn"]) == 3
    rec = fj._read(job["jobs"], VID)
    assert rec["idea"] is None and rec["checks"] == ["narration"]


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
    (lambda a: a["frames"].pop(), "one frames entry for each"),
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


# ── the video as a whole (TMDEV-270) ─────────────────────────────────────────

@pytest.mark.parametrize("idea, mutate, fragment", [
    (None, lambda a: a.pop("video"), "answers.video must be"),
    (None, lambda a: a.update(video="yes"), "answers.video must be"),
    (None, lambda a: a["video"].update(narration="yes"), "answers.video must be"),
    (None, lambda a: a["video"].pop("narration"), "answers.video must be"),
    (None, lambda a: a["video"].update(extra=1), "answers.video must be"),
    (None, lambda a: a["video"].update(why=""), "answers.video.why"),
    (None, lambda a: a["video"].pop("why"), "answers.video.why"),
    (None, lambda a: a["video"].update(narration=False, fix="  "), "needs a fix line"),
    (None, lambda a: a["video"].update(fix=3), "answers.video.fix must be a sentence"),
    (IDEA, lambda a: a["video"].pop("idea"), "answers.video must be"),
    (IDEA, lambda a: a["video"].update(idea="yes"), "answers.video must be"),
    (IDEA, lambda a: a["video"].update(idea=False), "needs a fix line"),
])
def test_malformed_answers_for_the_whole_video_are_refused(job, idea, mutate, fragment):
    a = _answers(_judge(job, idea)["frames"], video=_video(idea=True if idea else None))
    a["video"].pop("fix", None)
    mutate(a)
    with pytest.raises(fj.JudgeError, match=fragment):
        _record(job, a)
    assert fj._read(job["jobs"], VID)["judges"] == []


def test_an_idea_answer_with_no_idea_on_record_is_tolerated_and_decides_nothing(job):
    """_check_video accepts the idea key (the prompt of an idea round was not the prompt of this one) but asks only the
    questions the record holds: a false idea answer here fails nothing and is not stored."""
    frames = _judge(job)["frames"]
    stray = _video(idea=False)
    _record(job, _answers(frames, video=stray))
    done = _record(job, _answers(frames, seen="b", video=_video(idea=False)))
    assert done["passed"] is True and done["fails"] == []
    assert "idea" not in fj._read(job["jobs"], VID)["judges"][0]["video"]
    assert "idea is on screen" not in done["summary"]


def test_a_record_from_before_the_whole_video_questions_asks_for_none_and_still_gets_a_verdict(job):
    frames = _judge(job)["frames"]
    rec = fj._read(job["jobs"], VID)
    del rec["checks"], rec["idea"]
    fj._write(job["jobs"], VID, rec)
    # the same files and no idea: still the round the judges are answering
    assert _judge(job)["need"] == "two judges" and len(job["drawn"]) == 1
    old = _answers(frames)
    del old["video"]
    _record(job, old)
    older = _answers(frames, seen="b")
    del older["video"]
    done = _record(job, older)
    assert done["passed"] is True and done["summary"].startswith("PASS") and "narration" not in done["summary"]
    assert fj.gate(job["jobs"], VID, job["scenes"]) == ("passed", [])
    # a Freestyle idea now exists: the older record is another round
    assert _judge(job, IDEA)["need"] == "two judges" and len(job["drawn"]) == 2


def test_two_judges_who_both_say_yes_pass_and_the_summary_names_the_narration(job):
    frames = _judge(job)["frames"]
    _record(job, _answers(frames))
    done = _record(job, _answers(frames, seen="b"))
    assert done["passed"] is True and done["fails"] == []
    assert done["summary"].endswith("the pictures match the narration") and "idea" not in done["summary"]
    assert "narration: ok - the pictures follow the words" in done["recorded"][-1]


def test_two_judges_who_both_say_yes_pass_and_the_summary_names_the_idea_when_asked(job):
    frames = _judge(job, IDEA)["frames"]
    _record(job, _answers(frames, video=_video(idea=True)))
    done = _record(job, _answers(frames, seen="b", video=_video(idea=True)))
    assert done["passed"] is True
    assert done["summary"].endswith("the pictures match the narration and the idea is on screen")
    assert [r.split(":")[0] for r in done["recorded"][-2:]] == ["narration", "idea"]


def test_two_judges_who_fail_the_narration_fail_the_video_with_the_judges_words(job):
    frames = _judge(job)["frames"]
    bad = _video(narration=False, why="a title card stands in for the router", fix="draw the router")
    _record(job, _answers(frames, video=bad))
    done = _record(job, _answers(frames, seen="b", video=dict(bad, why="stand-ins on every frame")))
    assert done["passed"] is False and done["fails"] == ["narration"] and done["failed_rounds"] == 1
    assert done["findings"][0].startswith(fj.VIDEO_FAILS["narration"])
    assert "a title card stands in for the router" in done["findings"][0] and "Fix: draw the router" in done["findings"][0]
    assert done["summary"] == "FAIL: " + fj.VIDEO_FAILS["narration"]
    state, findings = fj.gate(job["jobs"], VID, job["scenes"])
    assert state == "failed" and findings == done["findings"]
    with pytest.raises(fj.JudgeError, match="already decided"):
        _record(job, _answers(frames, seen="late"))


def test_a_failed_frame_and_a_failed_narration_are_listed_together(job):
    frames = _judge(job)["frames"]
    bad = _video(narration=False)
    _record(job, _answers(frames, bad={58}, video=bad))
    done = _record(job, _answers(frames, bad={58}, seen="b", video=bad))
    assert done["fails"] == [58, "narration"] and "frame 58" in done["findings"][0]
    assert done["findings"][1].startswith(fj.VIDEO_FAILS["narration"])
    assert "frame 58" in done["summary"] and fj.VIDEO_FAILS["narration"] in done["summary"]


def test_a_split_on_the_idea_goes_to_a_third_judge_who_decides_it_either_way(job):
    frames = _judge(job, IDEA)["frames"]
    _record(job, _answers(frames, video=_video(idea=True)))
    split = _record(job, _answers(frames, seen="b", video=_video(idea=False)))
    assert split["need"] == "a third judge to break the tie" and split["tie"] == ["idea"]
    assert "whether " + fj.VIDEO_FAILS["idea"] in split["summary"]
    assert fj.gate(job["jobs"], VID, job["scenes"])[0] == "owed"
    assert _judge(job, IDEA)["judge_prompt"]
    yes = _record(job, _answers(frames, seen="c", video=_video(idea=True)))
    assert yes["passed"] is True and yes["judges"] == 3
    # and the other way: the third judge sides with the one who said it is missing
    _change(job, 1)
    frames = _judge(job, IDEA)["frames"]
    _record(job, _answers(frames, video=_video(idea=True)))
    _record(job, _answers(frames, seen="b", video=_video(idea=False, why="the payoff is never drawn")))
    no = _record(job, _answers(frames, seen="c", video=_video(idea=False)))
    assert no["passed"] is False and no["fails"] == ["idea"]
    assert no["findings"][0].startswith(fj.VIDEO_FAILS["idea"]) and "the payoff is never drawn" in no["findings"][0]


def test_a_split_on_a_frame_and_a_whole_video_question_asks_one_third_judge_for_both(job):
    frames = _judge(job)["frames"]
    _record(job, _answers(frames))
    split = _record(job, _answers(frames, bad={158}, seen="b", video=_video(narration=False)))
    assert split["tie"] == [158, "narration"]
    done = _record(job, _answers(frames, seen="c"))
    assert done["passed"] is True and done["judges"] == 3


def test_a_judge_who_judged_alone_decides_the_whole_video_too(job):
    frames = _judge(job)["frames"]
    done = _record(job, _answers(frames, self_judged=True, video=_video(narration=False)))
    assert done["passed"] is False and done["fails"] == ["narration"]
    assert done["summary"] == "FAIL: " + fj.VIDEO_FAILS["narration"]


def _fail_the_narration(job, n):
    _change(job, n)
    frames = _judge(job)["frames"]
    _record(job, _answers(frames, seen=f"a{n}", video=_video(narration=False)))
    return _record(job, _answers(frames, seen=f"b{n}", video=_video(narration=False)))


def test_a_whole_video_failure_is_a_failed_round_and_the_third_hands_the_video_over(job):
    assert "judge_frames again" in _fail_the_narration(job, 1)["next"]
    assert fj.gate(job["jobs"], VID, job["scenes"])[0] == "failed"
    _fail_the_narration(job, 2)
    assert fj.gate(job["jobs"], VID, job["scenes"])[0] == "failed"
    last = _fail_the_narration(job, 3)
    assert last["failed_rounds"] == fj.MAX_ROUNDS and "goes to a person" in last["next"]
    rounds = fj._read(job["jobs"], VID)["rounds"]
    assert [r["fails"] for r in rounds] == [["narration"]] * 3
    assert all(r["findings"][0].startswith(fj.VIDEO_FAILS["narration"]) for r in rounds)
    state, findings = fj.gate(job["jobs"], VID, job["scenes"])
    assert state == "handed_over" and findings


def test_a_fix_after_one_judge_failed_the_narration_counts_as_a_failed_round(job):
    """Same as a frame: the author acts on the first judge's finding before the second has answered."""
    frames = _judge(job)["frames"]
    assert _record(job, _answers(frames, video=_video(narration=False)))["need"] == "a second judge"
    _change(job, 1)
    again = _judge(job)
    assert again["failed_rounds"] == 1 and again["need"] == "two judges" and "failed round 1 of 3" in again["note"]
    left = fj._read(job["jobs"], VID)["rounds"]
    assert [(r["fails"], r["judges"]) for r in left] == [(["narration"], 1)]
    assert left[0]["findings"][0].startswith(fj.VIDEO_FAILS["narration"])
    assert fj._left_round(fj._read(job["jobs"], VID)) is None     # the new round has no judge yet
    same = _judge(job)
    assert same["failed_rounds"] == 1 and "note" not in same


def test_a_fix_after_one_judge_failed_the_idea_counts_as_a_failed_round(job):
    frames = _judge(job, IDEA)["frames"]
    _record(job, _answers(frames, video=_video(idea=False)))
    rec = fj._read(job["jobs"], VID)
    left = fj._left_round(rec)
    assert left["fails"] == ["idea"] and left["judges"] == 1
    _change(job, 1)
    assert _judge(job, IDEA)["failed_rounds"] == 1


def test_a_change_after_a_judge_who_passed_the_whole_video_counts_nothing(job):
    frames = _judge(job, IDEA)["frames"]
    _record(job, _answers(frames, video=_video(idea=True)))
    assert fj._left_round(fj._read(job["jobs"], VID)) is None
    _change(job, 1)
    assert _judge(job, IDEA)["failed_rounds"] == 0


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


# ── a video filmed in 3D (TMDEV-272) ─────────────────────────────────────────

EMPTY = ["23.0-45.0 s: about 35% of the frame is plain black for 22.0 s.", "To fix it, fill the frame."]


def test_the_judges_of_a_3d_video_are_told_of_its_five_defects_and_no_other_judges_are(job):
    """Captions across the subject, an empty part of the frame, a large figure made of bare shapes or a toy, captions
    that sink into the picture and a place that reads as a model were each in a finished 3D video that two judges had
    passed: the question they were asked did not name them."""
    plain = fj.judge_prompt(VID, [], "- the look\n")
    assert "filmed in 3D" not in plain
    three = fj.judge_prompt(VID, [], "- the look\n", None, True)
    assert fj.THREE_D_DEFECTS.rstrip() in three
    for said in ("The captions lie across the subject", "A large part of the frame is empty",
                 "about a quarter of it or more is plain black", "built from a few bare shapes",
                 "A figure that is small or far away may be simple", "A black area with a few specks or stars on it is",
                 "false for any of these five", "reads as a toy or a game piece",
                 "a crowd of cones or pegs is a defect at any size", "The captions are hard to read",
                 "The place reads as a model on a table", "ends at a cut edge",
                 "A view from the air with a horizon, haze and a textured ground that runs out of the frame is a place"):
        assert said in three
    # they are defects of a frame, asked under "clean", before the frames are listed
    assert three.index("2. clean") < three.index("filmed in 3D") < three.index("The frames:")
    # and the status of a 3D video's round carries that prompt, a 2D video's the plain one
    assert "filmed in 3D" in _judge(job, three_d=True)["judge_prompt"]
    assert fj._read(job["jobs"], VID)["three_d"] is True


def test_a_verdict_given_before_the_video_was_3d_is_judged_again(job):
    frames = _judge(job)["frames"]
    _record(job, _answers(frames))
    assert _record(job, _answers(frames, seen="b"))["passed"] is True
    assert _judge(job)["passed"] is True and len(job["drawn"]) == 1
    # the same files, now known to be filmed in 3D: new stills, the 3D prompt, two new judges
    status = _judge(job, three_d=True)
    assert status["need"] == "two judges" and "filmed in 3D" in status["judge_prompt"] and len(job["drawn"]) == 2
    # a pass counted nothing against the video, so no round is charged
    assert status["failed_rounds"] == 0


def test_an_empty_part_of_the_frame_fails_a_3d_video_whose_frames_all_pass(job):
    job["still"]["empty"] = EMPTY
    status = _judge(job, three_d=True)
    assert status["need"] == "two judges" and status["empty"] == EMPTY
    assert "before you change anything" in status["empty_note"] and "stillness" not in status
    _record(job, _answers(status["frames"]))
    done = _record(job, _answers(status["frames"], seen="b"))
    assert done["passed"] is False and done["fails"] == [] and done["findings"] == EMPTY
    assert done["summary"] == "FAIL: part of the frame is empty black" and done["failed_rounds"] == 1
    assert fj.gate(job["jobs"], VID, job["scenes"]) == ("failed", EMPTY)


def test_an_empty_part_is_listed_after_the_judges_findings_and_the_still_stretches(job):
    job["still"].update(findings=STILL, empty=EMPTY)
    status = _judge(job, three_d=True)
    assert status["stillness"] == STILL and status["empty"] == EMPTY
    _record(job, _answers(status["frames"], bad={58}))
    done = _record(job, _answers(status["frames"], bad={58}, seen="b"))
    assert "frame 58" in done["findings"][0] and done["findings"][1:] == STILL + EMPTY
    assert done["summary"].endswith("the picture stands still too long; part of the frame is empty black")


def test_a_change_made_on_reading_the_empty_stretches_counts_as_a_failed_round(job):
    job["still"]["empty"] = EMPTY
    _judge(job, three_d=True)
    _change(job, 1)
    status = _judge(job, three_d=True)
    assert status["failed_rounds"] == 1 and "stand still, to be partly empty or to play differently" in status["note"]
    assert fj._read(job["jobs"], VID)["rounds"][0]["findings"] == EMPTY


PLAYED = ["13.7 s, frame 410: about 11% of the picture is different when the video plays up to this frame.", "To fix it."]


def test_a_frame_that_plays_differently_fails_a_3d_video_whose_frames_all_pass(job):
    """What no still shows: every frame the judges saw was whole, and the finished video had lost a row of columns."""
    job["still"]["played"] = PLAYED
    status = _judge(job, three_d=True)
    assert status["need"] == "two judges" and status["played"] == PLAYED
    assert "before you change anything" in status["played_note"] and "may not be what a viewer will see" in status["played_note"]
    _record(job, _answers(status["frames"]))
    done = _record(job, _answers(status["frames"], seen="b"))
    assert done["passed"] is False and done["fails"] == [] and done["findings"] == PLAYED
    assert done["summary"] == "FAIL: the video plays differently from its stills" and done["failed_rounds"] == 1
    assert fj.gate(job["jobs"], VID, job["scenes"]) == ("failed", PLAYED)


def test_a_played_frame_is_listed_last_and_a_change_made_on_reading_it_counts(job):
    job["still"].update(findings=STILL, empty=EMPTY, played=PLAYED)
    status = _judge(job, three_d=True)
    _record(job, _answers(status["frames"]))
    done = _record(job, _answers(status["frames"], seen="b"))
    assert done["findings"] == STILL + EMPTY + PLAYED
    job["still"].update(findings=[], empty=[])
    _change(job, 1)
    _judge(job, three_d=True)
    _change(job, 2)
    status = _judge(job, three_d=True)
    assert status["failed_rounds"] == 2 and fj._read(job["jobs"], VID)["rounds"][1]["findings"] == PLAYED


def test_scenes_that_could_not_be_compared_are_said_and_hold_nothing_back(job):
    job["still"]["why"] = "2 of the 6 frames that are drawn alone could not be drawn."
    status = _judge(job, three_d=True)
    assert status["played_not_compared"].startswith("2 of the 6 frames") and "played" not in status
    _record(job, _answers(status["frames"]))
    assert _record(job, _answers(status["frames"], seen="b"))["passed"] is True


def test_the_stills_of_a_3d_video_are_drawn_as_the_video_plays_them(job):
    """A still drawn alone is the first thing its page draws, so it showed the columns that the video had lost."""
    _judge(job)
    _change(job, 1)
    _judge(job, three_d=True)
    assert job["played"] == [False, True]


def test_the_3d_flag_reaches_the_strips_measure(job, monkeypatch):
    seen = []
    monkeypatch.setattr(stillness, "check", lambda *a, **k: seen.append(k.get("three_d")) or {"status": "ok", "why": "", "findings": [], "empty": []})
    _judge(job)
    _change(job, 1)
    _judge(job, three_d=True)
    assert seen == [False, True]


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
    assert "one frames entry for each" in server.judge_frames_record(VID, {"frames": []})["error"]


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


# ── the idea reaches the judges only for a Freestyle video ───────────────────

def _set_style(style, pick="", idea=None):
    with server._conn() as con:
        con.execute("UPDATE videos SET visual_style = ?, style_pick = ?, idea = ? WHERE id = ?",
                    (style, pick, json.dumps(idea) if idea else "", VID))


def test_the_judges_get_the_idea_of_a_freestyle_video_only(queued):
    assert server._judge_idea(VID) is None                      # night_signal: a person's style
    _set_style("freestyle")
    assert server._judge_idea(VID) is None                      # Freestyle, no idea written yet
    _set_style("freestyle", idea=IDEA)
    assert server._judge_idea(VID) == IDEA
    _set_style("freestyle", pick="scenes", idea=IDEA)
    assert server._judge_idea(VID) is None                      # mixed scenes from before 3.0
    _set_style("night_signal", idea=IDEA)
    assert server._judge_idea(VID) is None                      # an idea left on a video a person gave a style
    assert server._judge_idea("vid_none") is None


def test_judge_frames_hands_a_freestyle_videos_idea_to_the_judges(queued):
    _set_style("freestyle", idea=IDEA)
    status = server.judge_frames(VID)
    assert f"Payoff: {IDEA['payoff']}" in status["judge_prompt"]
    assert fj._read(queued["jobs"], VID)["idea"] == IDEA
    # a judge who leaves the idea out is refused
    assert "answers.video must be" in _tool_record(_answers(status["frames"]))["error"]
    assert _tool_record(_answers(status["frames"], video=_video(idea=True)))["need"] == "a second judge"
    # the idea written after a round was drawn is another round
    _set_style("freestyle")
    assert "Opening:" not in server.judge_frames(VID)["judge_prompt"]


def test_a_freestyle_videos_look_is_the_freestyle_review(queued):
    _set_style("freestyle")
    assert server._judge_look(VID) == server.tvs.FREESTYLE_REVIEW
    _set_style("freestyle", pick="scenes")
    assert server._judge_look(VID) == fj.GENERIC_LOOK


def test_submit_render_refuses_a_video_the_judges_failed_only_on_the_whole_video(queued):
    status = server.judge_frames(VID)
    bad = _video(narration=False, why="a bare title stands in on every frame", fix="draw the named things")
    _tool_record(_answers(status["frames"], video=bad))
    done = _tool_record(_answers(status["frames"], seen="b", video=bad))
    assert done["passed"] is False and done["fails"] == ["narration"]
    out = server.submit_render(VID)
    assert out["error"] == "judge_not_passed"
    assert fj.VIDEO_FAILS["narration"] in out["detail"] and "a bare title stands in" in out["detail"]
    assert tuple(_verdict_on_row()) == ("VOICE_READY", "")


def test_a_video_handed_over_on_the_whole_video_is_queued_with_the_findings(queued):
    for n in (1, 2, 3):
        _fail_the_narration(queued, n)
    out = server.submit_render(VID)
    assert out["status"] == "queued" and out["judge"] == "handed_over"
    with server._conn() as con:
        comment = con.execute("SELECT content FROM comments WHERE video_id = ?", (VID,)).fetchone()[0]
    assert "failed this video 3 times" in comment and fj.VIDEO_FAILS["narration"] in comment
