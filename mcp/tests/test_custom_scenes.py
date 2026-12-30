"""Custom scenes (TMDEV-263): a scene written for one video, shown inside a
template style's video through the insert layer.

A template style draws the whole video from its own parts, so a beat those
parts cannot draw used to be forced into them. A custom scene is the way out,
and it is held to the insert limits so the style still carries the video: the
opening, the payoff and the ending stay the style's, and a third of the video
at most is anything else. What is checked here is what would otherwise reach a
render: a custom scene in a style that already writes its own scenes, one that
names a file the video does not have, and more of them than a video takes.

Run from repo root: pytest mcp/tests/
"""
import json
from datetime import datetime, timezone

import pytest

import inserts as ins
import server
from tubematic_core import inserts as tinserts
from tubematic_core import visual_styles as tvs

FPS = 30
TOTAL = 1800
# Six segments of 10 s, one word every 10 frames.
SEGMENTS = [{"id": f"s{i + 1}", "startFrame": i * 300, "endFrame": i * 300 + 290} for i in range(6)]
WORD_STARTS = [k * 10 for k in range(180)]


def _custom(start=600, dur=180, scene="two-keys", **more):
    return {"style": "custom", "scene": scene, "startFrame": start, "durationInFrames": dur, **more}


def _config(*entries):
    return {"totalFrames": TOTAL, "fps": FPS,
            "scenes": [{"type": "generated", "source": "installed", "src": "Main", "startFrame": 0,
                        "durationInFrames": TOTAL}],
            "inserts": list(entries)}


def _check(config, *, custom_ok=True, marks=None, mode="auto", missing=(), segments=None, allowed=()):
    return ins.check(config, fps=FPS, word_starts=WORD_STARTS, segments=segments or SEGMENTS, marks=marks or {},
                     insert_mode=mode, allowed=list(allowed), host={"host": True, "transition": "cut"},
                     host_message="no inserts here", style_checks={}, custom_ok=custom_ok,
                     custom_scene_error=lambda name: f"this video has no scene named {name!r}" if name in missing else "")


def test_a_custom_scene_in_an_unmarked_middle_segment_passes():
    assert _check(_config(_custom())) == []
    assert _check(_config(_custom(props={"label": "TLS"}))) == []


def test_it_needs_no_mark_and_no_chosen_insert_style():
    """allowed=[] means the video chose no insert style; a custom scene is not one."""
    assert _check(_config(_custom()), marks={}) == []


def test_a_style_without_custom_scenes_refuses_it():
    errors = _check(_config(_custom()), custom_ok=False)
    assert len(errors) == 1 and "takes no custom scenes" in errors[0]


def test_the_inserts_setting_none_forbids_it_too():
    assert "None" in _check(_config(_custom()), mode="none")[0]


@pytest.mark.parametrize("entry, fragment", [
    (_custom(scene=""), "scene_name you gave"),
    ({"style": "custom", "startFrame": 600, "durationInFrames": 180}, "scene_name you gave"),
    (_custom(props=[1]), "props, when present"),
    (_custom(dur=300), "at most 9 s"),
    (_custom(dur=45), "at least 2 s"),
    (_custom(start=605), "not on a word"),
    (_custom(start=30), "first segment"),
    (_custom(start=1530), "last segment"),
    (_custom(start=880, dur=120), "runs past its segment"),
])
def test_a_bad_custom_scene_is_refused(entry, fragment):
    errors = _check(_config(entry))
    assert any(fragment in e for e in errors), errors


def test_a_scene_the_video_does_not_have_is_refused():
    errors = _check(_config(_custom(scene="ghost")), missing={"ghost"})
    assert errors == ["Insert 1: this video has no scene named 'ghost'"]


def test_it_may_not_sit_in_a_segment_marked_for_an_insert_style():
    errors = _check(_config(_custom()), marks={"s3": "code_scenes"})
    assert any("put the custom scene in an unmarked segment" in e for e in errors)


def test_it_may_not_cover_the_payoff():
    segments = [dict(s, role="payoff" if s["id"] == "s3" else "") for s in SEGMENTS]
    errors = _check(_config(_custom()), segments=segments)
    assert any("payoff" in e for e in errors)


def test_a_video_takes_at_most_two():
    three = _config(_custom(start=330, dur=120, scene="a"), _custom(start=660, dur=120, scene="b"),
                    _custom(start=960, dur=120, scene="c"))
    errors = _check(three)
    assert sum("at most 2 custom scenes" in e for e in errors) == 1
    assert _check(_config(*three["inserts"][:2])) == []


def test_custom_scenes_count_toward_the_third_and_keep_their_distance():
    assert any("at most a third" in e for e in _check(_config(
        _custom(start=330, dur=260, scene="a"), _custom(start=660, dur=260, scene="b"),
        {"style": "code_scenes", "startFrame": 960, "durationInFrames": 260, "props": {}}),
        marks={"s4": "code_scenes"}, allowed=["code_scenes"]))
    close = _check(_config(_custom(start=600, dur=120, scene="a"), _custom(start=730, dur=120, scene="b")))
    assert any("back to back" in e for e in close)


def test_fill_points_it_at_the_videos_own_scene():
    cfg = ins.fill(_config(_custom(), _custom(start=960, scene="b", firstFrames=0)), canvas="dark",
                   transition="cut", video_id="vid_9")
    first, second = cfg["inserts"]
    assert first["src"] == "vid_9/two-keys" and first["source"] == "generated"
    assert first["palette"] == "dark" and first["shift"] == 0
    assert first["firstFrames"] == tinserts.CUSTOM_FIRST_FRAMES
    assert second["firstFrames"] == 0
    assert cfg["insertTransition"] == "cut"
    # what the tool filled may come back in a rewrite of the config
    assert _check({**cfg, "inserts": [dict(first)]}) == []


def test_fill_clamps_a_first_frame_hold():
    cfg = ins.fill(_config(_custom(firstFrames=500)), canvas="dark", transition="cut", video_id="v")
    assert cfg["inserts"][0]["firstFrames"] == tinserts.FIRST_FRAMES_MAX
    cfg = ins.fill(_config(_custom(firstFrames="soon")), canvas="dark", transition="cut", video_id="v")
    assert cfg["inserts"][0]["firstFrames"] == tinserts.CUSTOM_FIRST_FRAMES


# ── which styles take them, and what the agent is told ───────────────────────

def test_every_template_style_takes_custom_scenes_and_no_other_style_does():
    for sid, p in tvs.MAIN_PACKS.items():
        takes = tvs.custom_scene(sid) is not None
        assert takes == (tvs.style_kind(p) == "template"), sid
    assert tvs.custom_scene("freestyle") is None and tvs.custom_scene("") is None


def test_the_style_view_carries_the_tokens_and_the_script_note():
    view = tvs.agent_view("case_file_story")
    assert set(view["custom_scene"]) == set(tvs.CUSTOM_SCENE_KEYS)
    assert "custom scene:" in view["script"]
    assert tvs.agent_view("motion_graphics")["custom_scene"] is None
    assert "custom scene:" not in tvs.agent_view("motion_graphics")["script"]


# ── write_scene_config and validate_job ──────────────────────────────────────

def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def video(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DB_FILE", tmp_path / "test.db")
    monkeypatch.setattr(server, "JOBS_DIR", tmp_path / "jobs")
    monkeypatch.setattr(server, "SCENES_DIR", tmp_path / "scenes")
    server._init_db()

    def make(vid, style):
        (tmp_path / "jobs" / vid).mkdir(parents=True)
        (tmp_path / "jobs" / vid / "timeline.json").write_text(json.dumps({
            "totalFrames": TOTAL, "fps": FPS, "segments": SEGMENTS,
            "words": [{"word": f"w{k}", "startFrame": f, "endFrame": f + 8} for k, f in enumerate(WORD_STARTS)]}))
        with server._conn() as con:
            con.execute("INSERT INTO videos (id, topic, status, visual_style, insert_mode, insert_styles, "
                        "script_segments, created_at, updated_at) VALUES (?, 't', 'VOICE_READY', ?, 'auto', '[]', ?, ?, ?)",
                        (vid, style, json.dumps([{"id": s["id"], "voice": "words"} for s in SEGMENTS]), _now(), _now()))
        return vid
    return make


def _row(vid):
    with server._conn() as con:
        return con.execute("SELECT id, visual_style, resolved_visual_style, resolved_renderer, mascot_id, style_pick, "
                           "insert_mode, insert_styles, script_segments, formula_id FROM videos WHERE id = ?",
                           (vid,)).fetchone()


def test_the_server_asks_for_a_scene_of_this_video(video):
    vid = video("vid_cf", "case_file_story")
    errors = server._insert_errors(vid, _row(vid), _config(_custom()))
    assert len(errors) == 1 and "write_scene_file" in errors[0]
    assert server.write_scene_file(vid, "two-keys", "export default () => null;\n").get("error") is None
    assert server._insert_errors(vid, _row(vid), _config(_custom())) == []
    assert "not a scene name" in server._insert_errors(vid, _row(vid), _config(_custom(scene="../x")))[0]


def test_a_free_scene_style_is_told_to_write_an_ordinary_scene(video):
    vid = video("vid_free", "motion_graphics")
    server.write_scene_file(vid, "two-keys", "export default () => null;\n")
    errors = server._insert_errors(vid, _row(vid), _config(_custom()))
    assert errors and "ordinary scene" in errors[0]
