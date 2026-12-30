"""Insert scenes (TMDEV-224): the checks a config's `inserts` must pass, what
write_scene_config fills into them, and the tools around the decision
(choose_inserts, get_video's insert_routing, update_video's insert marks).

The limits are the user's: an insert lasts about 8 seconds at most, never
comes back to back, is never the first or the last scene, and inserts take at
most a third of the video. Every refusal below is one that would otherwise
reach a render: an insert over the opening or the payoff takes the main
style's job, and an insert over words the script never marked shows code or a
message the narration is not about.

Run from repo root: pytest mcp/tests/
"""
import copy
import json
import pathlib
from datetime import datetime, timezone

import pytest

import inserts as ins
import server
from tubematic_core import inserts as tinserts
from tubematic_core import visual_styles as tvs

FPS = 30
TOTAL = 1500
# Five segments of 10 s, one word every 10 frames.
SEGMENTS = [{"id": f"s{i + 1}", "startFrame": i * 300, "endFrame": i * 300 + 290} for i in range(5)]
WORDS = [{"word": f"w{k}", "startFrame": k * 10, "endFrame": k * 10 + 8} for k in range(150)]
WORD_STARTS = [w["startFrame"] for w in WORDS]


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


VULN = 'name = input("Name: ")\nsql = ("SELECT * FROM users "\n       f"WHERE name = \'{name}\'")\ncur = db.execute(sql)'
FIXED = 'name = input("Name: ")\nsql = ("SELECT * FROM users "\n       "WHERE name = ?")\ncur = db.execute(sql, (name,))'


def _cs_insert(start=600, dur=240):
    """A sound Code Scenes insert: three steps 90 frames apart."""
    return {"style": "code_scenes", "startFrame": start, "durationInFrames": dur,
            "props": {"codeScenes": {"lang": "python", "file": "users.py", "tag": "SQL injection", "steps": [
                {"at": start, "code": VULN, "label": "the bug", "focus": [3]},
                {"at": start + 90, "focus": [3],
                 "error": {"line": 3, "match": "{name}", "text": "Input is pasted into the SQL"}},
                {"at": start + 180, "code": FIXED, "label": "the fix", "focus": [3, 4],
                 "output": {"lines": [], "label": "0 rows"}}]}}}


def _fp_insert(start=600, dur=240):
    """A sound Format Packs insert: a chat with three messages."""
    return {"style": "format_packs", "startFrame": start, "durationInFrames": dur,
            "props": {"formatPacks": {
                "format": "chat", "title": "The 'Hi Mum' scam",
                "contact": {"name": "Unknown number", "number": "07700 900461"},
                "messages": [{"at": start, "from": "them", "text": "Hi Mum, I dropped my phone, this is my new number"},
                             {"at": start + 60, "from": "me", "text": "Oh no! You ok?"},
                             {"at": start + 120, "from": "them", "text": "I need to pay a bill today, can you send £800?"}],
                "marks": [{"at": start + 90, "message": 0, "match": "new number", "kind": "underline",
                           "label": "New number"},
                          {"at": start + 160, "message": 2, "match": "£800", "kind": "ring", "label": "Money"}]}}}


def _config(*entries, scenes=None):
    return {"totalFrames": TOTAL, "fps": FPS, "canvas": "dark",
            "scenes": scenes or [{"type": "generated", "src": "vid/Main", "startFrame": 0,
                                  "durationInFrames": TOTAL}],
            "inserts": list(entries)}


def _cs_check(e):
    import code_scenes
    return code_scenes.check_insert(e, FPS, WORD_STARTS, [w["word"] for w in WORDS])


def _fp_check(e):
    import format_packs
    return format_packs.check_insert(e, FPS, WORD_STARTS, [w["word"] for w in WORDS])


def _check(config, marks=None, mode="auto", allowed=("code_scenes", "format_packs"), segments=None,
           host=None, styles=False):
    """The window rules; styles=True also runs each insert style's own check."""
    return ins.check(config, fps=FPS, word_starts=WORD_STARTS, segments=segments or SEGMENTS,
                     marks={"s3": "code_scenes"} if marks is None else marks, insert_mode=mode,
                     allowed=None if allowed is None else list(allowed),
                     host=host or {"host": True, "transition": "wipe"}, host_message="no inserts here",
                     style_checks={"code_scenes": _cs_check, "format_packs": _fp_check} if styles else {})


# ── the window rules ─────────────────────────────────────────────────────────

def test_a_sound_insert_passes():
    assert _check(_config(_cs_insert()), styles=True) == []
    assert _check(_config(_fp_insert()), marks={"s3": "format_packs"}, styles=True) == []


def test_no_inserts_and_no_marks_pass():
    assert _check(_config(), marks={}) == []


@pytest.mark.parametrize("entry, fragment", [
    (_cs_insert(dur=300), "at most 9 s"),
    (_cs_insert(dur=45), "at least 2 s"),
    (_cs_insert(start=605), "not on a word"),
    ({**_cs_insert(), "style": "bean_explainer"}, "not an insert style"),
    ({**_cs_insert(), "extra": 1}, "unknown keys"),
    (_cs_insert(start=1450, dur=60), "video (0-1500)"),
])
def test_a_bad_window_is_refused(entry, fragment):
    errors = _check(_config(entry))
    assert any(fragment in e for e in errors), errors


def test_an_insert_must_sit_in_a_segment_marked_with_its_style():
    errors = _check(_config(_cs_insert()), marks={"s3": "format_packs"})
    assert any("does not start inside a segment the script marked as a code_scenes insert" in e
               for e in errors), errors
    errors = _check(_config(_cs_insert(start=900)))
    assert any("does not start inside a segment the script marked" in e for e in errors)


def test_a_marked_segment_needs_an_insert():
    errors = _check(_config(), marks={"s3": "code_scenes"})
    assert any("no insert covers it" in e for e in errors)


def test_an_insert_never_runs_into_the_next_segment():
    errors = _check(_config(_cs_insert(start=700, dur=240)))
    assert any("runs past its segment" in e for e in errors)


def test_the_first_and_last_segments_belong_to_the_main_style():
    errors = _check(_config(_cs_insert(start=0)), marks={"s1": "code_scenes"})
    assert any("first segment" in e for e in errors)
    errors = _check(_config(_cs_insert(start=1200)), marks={"s5": "code_scenes"})
    assert any("last segment" in e for e in errors)


def test_an_insert_never_covers_the_payoffs_first_word():
    segments = [dict(s) for s in SEGMENTS]
    segments[2]["role"] = "payoff"
    errors = _check(_config(_cs_insert()), segments=segments)
    assert any("payoff" in e for e in errors)
    segments[2]["role"] = ""
    segments[3]["role"] = "payoff"
    assert _check(_config(_cs_insert()), segments=segments) == []


def test_inserts_come_with_main_style_between_them():
    segments = [{"id": "a", "startFrame": 0, "endFrame": 290}, {"id": "b", "startFrame": 300, "endFrame": 590},
                {"id": "c", "startFrame": 600, "endFrame": 890}, {"id": "d", "startFrame": 900, "endFrame": 1190},
                {"id": "e", "startFrame": 1200, "endFrame": 1490}]
    two = _config(_cs_insert(start=300, dur=240), _cs_insert(start=560, dur=240))
    errors = _check(two, marks={"b": "code_scenes", "c": "code_scenes"}, segments=segments)
    assert any("overlap" in e or "back to back" in e for e in errors), errors


def test_inserts_take_at_most_a_third_of_the_video():
    short = {**_config(_cs_insert(start=300, dur=240), _cs_insert(start=900, dur=240)), "totalFrames": 1200}
    segments = [{"id": "a", "startFrame": 0, "endFrame": 290}, {"id": "b", "startFrame": 300, "endFrame": 590},
                {"id": "c", "startFrame": 600, "endFrame": 890}, {"id": "d", "startFrame": 900, "endFrame": 1140},
                {"id": "e", "startFrame": 1150, "endFrame": 1199}]
    errors = _check(short, marks={"b": "code_scenes", "d": "code_scenes"}, segments=segments)
    assert any("a third" in e for e in errors), errors


def test_a_main_scene_never_starts_under_an_insert():
    scenes = [{"type": "generated", "src": "vid/A", "startFrame": 0, "durationInFrames": 700},
              {"type": "generated", "src": "vid/B", "startFrame": 700, "durationInFrames": 800}]
    errors = _check(_config(_cs_insert(), scenes=scenes))
    assert any("Scene 2 starts at frame 700, inside insert 1" in e for e in errors)


def test_the_settings_and_the_host_can_forbid_inserts():
    assert "None" in _check(_config(_cs_insert()), mode="none")[0]
    assert _check(_config(_cs_insert()), host={"host": False}) == ["no inserts here"]
    errors = _check(_config(_cs_insert()), allowed=("format_packs",))
    assert any("not one of this video's insert styles (format_packs)" in e for e in errors)


def test_the_insert_styles_own_checks_run_over_the_window():
    bad = _cs_insert()
    bad["props"]["codeScenes"]["steps"][0]["at"] = 640
    errors = _check(_config(bad), styles=True)
    assert any("starts with the insert" in e for e in errors), errors
    fp = _fp_insert()
    fp["props"]["formatPacks"]["contact"]["number"] = "07911 123456"
    errors = _check(_config(fp), marks={"s3": "format_packs"}, styles=True)
    assert any("fiction" in e for e in errors), errors


def test_an_insert_holds_few_steps():
    e = _cs_insert()
    e["props"]["codeScenes"]["steps"] = e["props"]["codeScenes"]["steps"] * 2
    assert any("1 to 4 steps" in x for x in _check(_config(e), styles=True))


# ── the caption shift, the fill and the mascot ───────────────────────────────

def test_captions_low_in_the_frame_leave_the_insert_where_it_is_or_lift_it_a_little():
    assert ins.shift_for("code_scenes", {"position": 0.78, "fontSize": 62}) == 0
    lifted = ins.shift_for("format_packs", {"position": 0.72, "fontSize": 72})
    assert -110 <= lifted < 0


def test_captions_at_the_top_push_the_insert_down_and_it_stays_in_the_frame():
    sh = ins.shift_for("format_packs", {"position": 0.19, "fontSize": 64})
    top, bottom = ins.BLOCKS["format_packs"]
    cap_top, cap_bottom = ins.caption_box({"position": 0.19, "fontSize": 64})
    assert top + sh >= cap_bottom + ins.CAPTION_GAP
    assert bottom + sh <= ins.H - ins.EDGE


def test_no_captions_no_shift():
    assert ins.shift_for("code_scenes", {"enabled": False, "position": 0.19}) == 0


def test_fill_names_the_scene_the_palette_and_the_transition():
    cfg = ins.fill(_config(_cs_insert()), canvas="light", transition="wipe")
    entry = cfg["inserts"][0]
    assert (entry["src"], entry["palette"], cfg["insertTransition"]) == ("CodeScenes", "light", "wipe")
    assert "shift" in entry
    empty = ins.fill({**_config(), "insertTransition": "dip"}, canvas="dark", transition="dip")
    assert "inserts" not in empty and "insertTransition" not in empty


def test_a_mascot_cue_never_lands_under_an_insert():
    assert ins.cue_errors([{"frame": 650}], [(600, 840)])
    assert ins.cue_errors([{"frame": 840}, {"frame": 10}], [(600, 840)]) == []


def test_every_insert_style_has_a_block_inside_the_frame():
    assert set(ins.BLOCKS) == set(tvs.INSERT_STYLES)
    for top, bottom in ins.BLOCKS.values():
        assert ins.EDGE <= top < bottom <= ins.H - ins.EDGE


# ── write_scene_config ───────────────────────────────────────────────────────

@pytest.fixture
def video(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DB_FILE", tmp_path / "test.db")
    monkeypatch.setattr(server, "JOBS_DIR", tmp_path / "jobs")
    monkeypatch.setattr(server, "_scene_claims", {})
    server._init_db()

    def make(vid="vid_ins", style="motion_graphics", marks=None, mode="auto", allowed='["code_scenes"]',
             status="VOICE_READY", pick=""):
        marks = {"s3": "code_scenes"} if marks is None else marks
        segs = [{"id": s["id"], "voice": " ".join(f"w{k}" for k in range(i * 30, i * 30 + 30)),
                 "visual": "v", **({"insert": marks[s["id"]]} if s["id"] in marks else {})}
                for i, s in enumerate(SEGMENTS)]
        with server._conn() as con:
            con.execute(
                "INSERT INTO videos (id, topic, status, visual_style, style_pick, script_segments, insert_mode, "
                "insert_styles, created_at, updated_at) VALUES (?, 't', ?, ?, ?, ?, ?, ?, ?, ?)",
                (vid, status, style, pick, json.dumps(segs), mode, allowed, _now(), _now()))
        d = tmp_path / "jobs" / vid
        d.mkdir(parents=True, exist_ok=True)
        (d / "timeline.json").write_text(json.dumps(
            {"totalFrames": TOTAL, "fps": FPS, "words": WORDS, "segments": SEGMENTS}))
        return vid

    return make


def test_write_scene_config_fills_the_insert_and_writes_it(video):
    vid = video()
    result = server.write_scene_config(vid, copy.deepcopy(_config(_cs_insert())))
    assert "error" not in result, result
    assert result["insert_count"] == 1
    written = json.loads(pathlib.Path(result["path"]).read_text())
    assert written["insertTransition"] == tvs.pack("motion_graphics")["inserts"]["transition"]
    assert written["inserts"][0]["src"] == "CodeScenes"
    assert written["inserts"][0]["palette"] == "dark"  # Photo Explainer's canvas


def test_write_scene_config_refuses_bad_inserts_with_their_reasons(video):
    vid = video()
    result = server.write_scene_config(vid, copy.deepcopy(_config(_cs_insert(dur=300))))
    assert "The insert scenes have problems" in result["error"]


def test_a_marked_segment_left_without_its_insert_is_refused(video):
    vid = video()
    result = server.write_scene_config(vid, copy.deepcopy(_config()))
    assert "no insert covers it" in result["error"]


def _row(vid):
    with server._conn() as con:
        return con.execute("SELECT * FROM videos WHERE id = ?", (vid,)).fetchone()


def test_cartoon_3d_takes_no_inserts(video):
    vid = video(style="cartoon_3d", marks={})
    errors = server._insert_errors(vid, _row(vid), _config(_cs_insert()))
    assert errors == [tvs.PACKS["cartoon_3d"]["messages"]["inserts"]]


def test_a_video_holding_an_insert_style_as_its_own_style_takes_no_inserts(video):
    vid = video(style="code_scenes", marks={}, allowed="[]")
    errors = server._insert_errors(vid, _row(vid), _config(_cs_insert()))
    assert errors == ["This video's style takes no insert scenes: remove config.inserts."]


# ── choose_inserts and get_video ─────────────────────────────────────────────

def test_choose_inserts_records_the_styles_once(video):
    vid = video(status="TOPIC_APPROVED", style="motion_graphics", marks={}, allowed="")
    assert server.get_video(vid)["insert_routing"]["decided"] is False
    out = server.choose_inserts(vid, ["code_scenes"], "The bug is code a viewer reads.")
    assert out["insert_styles"] == ["code_scenes"]
    video_ = server.get_video(vid)
    assert video_["insert_styles"] == ["code_scenes"]
    assert video_["insert_routing"]["decided"] is True
    assert "already chosen" in server.choose_inserts(vid, [], "None help.")["error"]


def test_a_mixed_scenes_video_from_before_freestyle_still_hosts_inserts(video):
    vid = video(status="TOPIC_APPROVED", style="freestyle", pick="scenes", marks={}, allowed="")
    assert server.get_video(vid)["insert_routing"]["host"] is True
    assert server.choose_inserts(vid, ["code_scenes"], "The bug is code a viewer reads.")["insert_styles"] == ["code_scenes"]


def test_a_freestyle_video_takes_no_inserts_in_its_config(video):
    vid = video(style="freestyle", marks={}, allowed="")
    errors = server._insert_errors(vid, _row(vid), _config(_cs_insert()))
    assert errors == [server.FREESTYLE_NO_INSERTS]


def test_choose_inserts_accepts_none(video):
    vid = video(status="TOPIC_APPROVED", style="motion_graphics", marks={}, allowed="")
    assert server.choose_inserts(vid, [], "Nothing in this topic is code or a message.")["insert_styles"] == []


@pytest.mark.parametrize("kw, fragment", [
    (dict(style="freestyle"), server.FREESTYLE_NO_INSERTS),
    (dict(mode="none"), "Inserts setting is None"),
    (dict(style="cartoon_3d"), "Cartoon 3D video takes no insert scenes"),
    (dict(status="SCRIPT_READY"), "at TOPIC_APPROVED"),
])
def test_choose_inserts_refuses_when_there_is_nothing_to_choose(video, kw, fragment):
    vid = video(**{"status": "TOPIC_APPROVED", "style": "motion_graphics", "marks": {}, "allowed": "", **kw})
    assert fragment in server.choose_inserts(vid, [], "reason")["error"]


@pytest.mark.parametrize("styles, fragment", [
    (["bean_explainer"], "not an insert style"),
    (["code_scenes", "format_packs", "x"], "not an insert style"),
])
def test_choose_inserts_refuses_unknown_styles(video, styles, fragment):
    vid = video(status="TOPIC_APPROVED", style="motion_graphics", marks={}, allowed="")
    assert fragment in server.choose_inserts(vid, styles, "reason")["error"]


def test_choose_inserts_refuses_an_insert_style_the_main_style_excludes(video):
    vid = video(status="TOPIC_APPROVED", style="code_walkthrough", marks={}, allowed="")
    refused = server.choose_inserts(vid, ["code_scenes"], "The bug is code a viewer reads.")["error"]
    assert "'code_scenes' is not hosted by Code Walkthrough" in refused and "format_packs" in refused
    assert server.choose_inserts(vid, ["format_packs"], "A scam message is read.")["insert_styles"] == ["format_packs"]


def test_insert_routing_lists_only_the_insert_styles_the_main_style_hosts(video):
    vid = video(status="TOPIC_APPROVED", style="code_walkthrough", marks={}, allowed="")
    routing = server.get_video(vid)["insert_routing"]
    assert [c["id"] for c in routing["candidates"]] == ["format_packs"]


def test_a_config_cannot_carry_an_insert_its_main_style_excludes():
    host = {"host": True, "transition": "dip", "exclude": ["code_scenes"]}
    errors = _check(_config(_cs_insert()), host=host, styles=True)
    assert errors and "does not host 'code_scenes' inserts" in errors[0]
    assert _check(_config(_cs_insert()), host={"host": True, "transition": "dip"}, styles=True) == []


def test_routing_is_decided_when_there_is_nothing_to_decide(video):
    vid = video(status="TOPIC_APPROVED", style="motion_graphics", marks={}, allowed="", mode="none")
    assert server.get_video(vid)["insert_routing"]["decided"] is True
    vid2 = video("vid_c3", status="TOPIC_APPROVED", style="cartoon_3d", marks={}, allowed="")
    routing = server.get_video(vid2)["insert_routing"]
    assert routing["decided"] is True and routing["host"] is False and routing["unavailable_reason"]


def test_insert_routing_lists_every_insert_style(video):
    vid = video(status="TOPIC_APPROVED", style="motion_graphics", marks={}, allowed="")
    routing = server.get_video(vid)["insert_routing"]
    assert [c["id"] for c in routing["candidates"]] == list(tvs.INSERT_STYLES)
    assert routing["transition"] == tvs.pack("motion_graphics")["inserts"]["transition"] and routing["limits"]["max_seconds"] == tinserts.MAX_SECONDS


# ── update_video: marks, styles, the domain default ──────────────────────────

def _segs(*marks):
    return [{"id": f"s{i}", "voice": "Words spoken here.", "visual": "v",
             **({"insert": m} if m else {})} for i, m in enumerate(marks)]


def test_update_video_refuses_marks_the_limits_forbid(video):
    vid = video(status="TOPIC_APPROVED", style="motion_graphics", marks={})
    out = server.update_video(vid, script_segments=_segs("code_scenes", "", ""),
                              publish_title="t", publish_description="d")
    assert "first segment" in out["error"]


def test_update_video_refuses_marks_when_inserts_are_none(video):
    vid = video(status="TOPIC_APPROVED", style="motion_graphics", marks={}, mode="none", allowed="[]")
    out = server.update_video(vid, script_segments=_segs("", "code_scenes", ""),
                              publish_title="t", publish_description="d")
    assert "None" in out["error"]


def test_update_video_warns_about_a_long_insert_segment(video):
    vid = video(status="TOPIC_APPROVED", style="motion_graphics", marks={})
    segs = _segs("", "code_scenes", "")
    segs[1]["voice"] = " ".join(["word"] * 40) + "."
    out = server.update_video(vid, script_segments=segs, publish_title="t", publish_description="d")
    assert "error" not in out, out
    assert "insert_long" in [w["id"] for w in out["warnings"]]


def test_an_insert_style_cannot_become_a_videos_style(video):
    vid = video(status="TOPIC_PROPOSED", style="freestyle", marks={}, allowed="")
    assert "insert style" in server.update_video(vid, visual_style="code_scenes")["error"]


def test_a_domain_cannot_default_to_an_insert_style_and_seeds_its_insert_mode(video):
    video("vid_x", marks={})  # sets up the database
    assert "insert style" in server.upsert_project("dom", "Dom", default_visual_style="code_scenes")["error"]
    out = server.upsert_project("dom", "Dom", default_insert_mode="none")
    assert out["default_insert_mode"] == "none"
    assert "default_insert_mode must be one of" in server.upsert_project("dom", "Dom",
                                                                         default_insert_mode="some")["error"]
    created = server.create_video("dom", "a topic", "manual", 7, title="A topic")
    assert created["insert_mode"] == "none"


# ── the text-layout audit ────────────────────────────────────────────────────

def test_the_text_audit_samples_each_insert_and_names_it():
    import text_audit
    cfg = _config(_cs_insert(), _fp_insert(start=1000, dur=200))
    passes, _ = text_audit.plan_passes(cfg)
    insert_passes = [p for p in passes if p["scene"] >= 1]
    assert {p["scene"] for p in insert_passes} == {1, 2}
    assert all(600 <= p["first"] < 840 for p in insert_passes if p["scene"] == 1)
    assert text_audit._unit_label(cfg, 1) == "insert 1 (code_scenes)"
    assert text_audit._unit_label(cfg, 0) == "scene 0 (vid/Main)"


def test_get_timeline_names_each_segments_insert(video):
    vid = video()
    segs = server.get_timeline(vid)["segments"]
    assert [s["insert"] for s in segs] == ["", "", "code_scenes", "", ""]


def test_the_inserts_skills_worked_example_passes():
    """The example in agent_files/skills/tubematic-inserts is what agents copy;
    it must pass the insert style's own check over its window."""
    import re
    import code_scenes
    skill = (pathlib.Path(__file__).resolve().parents[2]
             / "agent_files/skills/tubematic-inserts/SKILL.md").read_text()
    block = re.findall(r"```json\n(\"inserts\": \[.*?\])\n```", skill, re.S)[-1]
    entry = json.loads("{" + block + "}")["inserts"][0]
    # the example's steps sit on words of its own narration
    words = sorted(set(range(600, 900, 10)) | {st["at"] for st in entry["props"]["codeScenes"]["steps"]})
    assert code_scenes.check_insert(entry, FPS, words, []) == []
    assert entry["durationInFrames"] <= tinserts.TARGET_SECONDS * FPS


# ── review round 1 ───────────────────────────────────────────────────────────

def test_a_segment_ending_on_the_next_ones_first_frame_does_not_capture_the_insert():
    """With no pause between segments, one's endFrame equals the next one's
    startFrame; the insert belongs to the segment that starts there."""
    touching = [{"id": "s1", "startFrame": 0, "endFrame": 300}, {"id": "s2", "startFrame": 300, "endFrame": 600},
                {"id": "s3", "startFrame": 600, "endFrame": 900}, {"id": "s4", "startFrame": 900, "endFrame": 1200},
                {"id": "s5", "startFrame": 1200, "endFrame": 1500}]
    assert _check(_config(_cs_insert(start=600)), segments=touching) == []
    # And an insert starting a frame or two before its segment's first word.
    assert _check(_config(_cs_insert(start=600)), segments=[{**s, "startFrame": s["startFrame"] + 1}
                                                             if s["id"] == "s3" else s for s in touching]) == []


def test_props_that_are_not_an_object_are_refused_with_a_sentence():
    errors = _check(_config({**_cs_insert(), "props": ["x"]}))
    assert any("props must be an object" in e for e in errors)


def test_captions_near_the_middle_that_the_shift_cannot_clear_are_refused():
    cfg = {**_config(_cs_insert()), "subtitles": {"position": 0.62, "fontSize": 62}}
    errors = ins.check(cfg, fps=FPS, word_starts=WORD_STARTS, segments=SEGMENTS, marks={"s3": "code_scenes"},
                       insert_mode="auto", allowed=["code_scenes"], host={"host": True, "transition": "cut"},
                       host_message="", style_checks={}, subtitles=cfg["subtitles"])
    assert any("cannot clear them" in e for e in errors), errors
    assert ins.caption_clash("code_scenes", {"position": 0.78, "fontSize": 62}) == ""
    assert ins.caption_clash("format_packs", {"position": 0.19, "fontSize": 64}) == ""


def test_a_main_scene_starting_on_the_inserts_first_frame_is_refused_like_the_other_validators_do():
    scenes = [{"type": "generated", "src": "vid/A", "startFrame": 0, "durationInFrames": 600},
              {"type": "generated", "src": "vid/B", "startFrame": 600, "durationInFrames": 900}]
    assert any("Scene 2 starts at frame 600" in e for e in _check(_config(_cs_insert(), scenes=scenes)))


def test_an_insert_in_the_segment_that_opens_the_payoff_is_refused_anywhere_in_it():
    segments = [dict(s) for s in SEGMENTS]
    segments[2]["role"] = "payoff"
    errors = _check(_config(_cs_insert(start=620, dur=200)), segments=segments)
    assert any("opens the payoff" in e for e in errors), errors


def test_an_inserts_length_is_held_to_its_packs_limit(monkeypatch):
    pack = dict(tvs.PACKS["code_scenes"])
    monkeypatch.setitem(tvs.PACKS, "code_scenes", {**pack, "insert": {**pack["insert"], "max_seconds": 5}})
    errors = _check(_config(_cs_insert(dur=180)))
    assert any("at most 5 s" in e for e in errors), errors


def test_a_mascot_cue_in_an_inserts_transition_frames_is_refused(video):
    vid = video(style="motion_graphics")
    with server._conn() as con:
        con.execute("INSERT INTO mascots (id, name, status, approved_version, archived, created_at, updated_at) "
                    "VALUES ('moss', 'Moss', 'READY', 1, 0, ?, ?)", (_now(), _now()))
        con.execute("UPDATE videos SET mascot_id = 'moss' WHERE id = ?", (vid,))
    cfg = _config(_cs_insert())
    cfg["mascot"] = [{"frame": 10, "on": True, "x": 0.5, "y": 0.5}, {"frame": 595, "on": True, "x": 0.5, "y": 0.5}]
    result = server.write_scene_config(vid, cfg)
    assert "falls inside an insert" in result.get("error", ""), result



# ── an insert never opens on an empty board (decided 2026-11-12) ────────────

def test_fill_holds_each_inserts_first_element_until_it_has_settled():
    cfg = ins.fill(_config(_cs_insert(), _fp_insert(start=1000, dur=200)), canvas="dark",
                   transition="dip", first_frames={"code_scenes": lambda e: 12})
    held = {e["style"]: e["firstFrames"] for e in cfg["inserts"]}
    assert held == {"code_scenes": 12, "format_packs": 0}  # a style with no settle time holds its first frame


def test_the_hold_is_capped_and_stays_inside_the_window():
    slow = {"code_scenes": lambda e: 500}
    cfg = ins.fill(_config(_cs_insert(dur=240)), canvas="dark", transition="dip", first_frames=slow)
    assert cfg["inserts"][0]["firstFrames"] == tinserts.FIRST_FRAMES_MAX


def test_write_scene_config_writes_the_held_frames(video):
    vid = video()
    result = server.write_scene_config(vid, copy.deepcopy(_config(_cs_insert())))
    written = json.loads(pathlib.Path(result["path"]).read_text())
    assert written["inserts"][0]["firstFrames"] == 0  # Code Scenes draws its card on its first frame
    # A config written back as it was read (a revision) passes with the filled key.
    again = server.write_scene_config(vid, written)
    assert "error" not in again, again


def test_the_text_audit_checks_each_insert_opens_with_its_first_element():
    import text_audit
    cfg = {**_config(_cs_insert(), _fp_insert(start=1000, dur=200)), "insertTransition": "dip"}
    passes = text_audit.insert_open_passes(cfg)
    assert [(p["scene"], p["first"], p["count"]) for p in passes] == [(1, 599, 2), (2, 999, 2)]
    empty = {"scene": 1, "kind": "insert_open", "frames": [
        {"frame": 599, "elements": [{"layer": "scene", "text": "main", "opacity": 1}]}]}
    drawn = {"scene": 1, "kind": "insert_open", "frames": [
        {"frame": 599, "elements": [{"layer": "insert", "text": "Browser", "opacity": 0.8}]},
        {"frame": 600, "elements": [{"layer": "insert", "text": "Browser", "opacity": 1}]}]}
    assert "opens on an empty board" in text_audit.insert_open_findings(empty, cfg)[0]
    assert text_audit.insert_open_findings(drawn, cfg) == []
    out = text_audit.summarise({"passes": [empty]}, cfg)
    assert any("Insert 1 (code_scenes) opens on an empty board" in w for w in out)
