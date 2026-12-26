"""Freestyle keeps the checks (TMDEV-267, TMDEV-270): a Freestyle video is new code each time, so what a template can be
trusted with is checked on it, and it goes through the same validation, captions and judges. The skill that draws it, the
guidance its script is written to and the look the judges are told are Freestyle's; a style a person chose and a mixed-scenes
video from before 3.0 (style_pick "scenes") are neither.

Run from repo root: pytest mcp/tests/
"""
import json
from datetime import datetime, timezone

import pytest

import frame_judge
import picture_checks
import scene_source
import server
import text_audit
from tubematic_core import visual_styles as tvs

VID = "vid_1"


@pytest.fixture
def video(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DB_FILE", tmp_path / "test.db")
    monkeypatch.setattr(server, "JOBS_DIR", tmp_path / "jobs")
    monkeypatch.setattr(server, "SCENES_DIR", tmp_path / "scenes")
    server._init_db()
    (tmp_path / "jobs" / VID).mkdir(parents=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def make(pick="", style="freestyle"):
        with server._conn() as con:
            con.execute("INSERT INTO videos (id, topic, status, visual_style, style_pick, created_at, updated_at) "
                        "VALUES (?, 'a topic', 'VOICE_READY', ?, ?, ?, ?)", (VID, style, pick, now, now))
        return VID
    return make


def _config(**over):
    return {"totalFrames": 900, "fps": 30, "canvas": "dark", "sfx": [],
            "scenes": [{"type": "generated", "src": f"{VID}/Main", "startFrame": 0, "durationInFrames": 900}], **over}


# ── who draws it ─────────────────────────────────────────────────────────────

def test_the_agent_is_sent_to_the_freestyle_skill_with_its_guidance(video):
    style = server.get_video(video())["style"]
    assert style["authoring_skill"] == tvs.FREESTYLE_SKILL == "tubematic-freestyle" and style["label"] == "Freestyle"
    assert style["script"] == tvs.FREESTYLE_SCRIPT and style["picture"] == tvs.FREESTYLE_PICTURE
    assert style["inserts"] == {"host": False}


def test_the_name_before_3_0_is_read_as_freestyle():
    assert tvs.normalize("auto") == "freestyle" == tvs.normalize(" AUTO ") == tvs.normalize("freestyle")
    assert tvs.normalize("night_signal") == "night_signal"


def test_a_mixed_scenes_video_from_before_freestyle_keeps_the_scene_system(video):
    """A video the old Auto left to the mixed scene system holds the pick "scenes": it was scripted for that system, so
    an upgrade does not hand it to Freestyle."""
    style = server.get_video(video(pick="scenes"))["style"]
    assert style["authoring_skill"] == "tubematic-scene-config" and style["script"] == "" and style["label"] == "Mixed scenes"
    assert style["inserts"]["host"] is True
    assert not tvs.is_freestyle("freestyle", "scenes") and tvs.is_mixed_scenes("freestyle", "scenes")


def test_a_style_a_person_chose_is_never_freestyle(video):
    """A person's style is the video's style: nothing in the pick or the idea reaches it."""
    got = server.get_video(video(pick="", style="night_signal"))
    assert got["style"]["id"] == "night_signal" and got["idea_owed"] is False
    assert not tvs.is_freestyle("night_signal", "") and not tvs.is_freestyle("night_signal", "scenes")


def test_mixed_scenes_is_not_a_style_a_person_can_pick():
    assert tvs.SCENES not in tvs.VISUAL_STYLES and tvs.VISUAL_STYLES[0] == tvs.FREESTYLE
    rows = tvs.public_list(True, "working")
    assert rows[0]["id"] == "freestyle" and rows[0]["label"] == "Freestyle"
    assert not any(row["label"] == tvs.SCENES_LABEL for row in rows)


# ── captions ─────────────────────────────────────────────────────────────────

def test_captions_cannot_be_turned_off_on_a_freestyle_video(video):
    out = server.write_scene_config(video(), _config(subtitles={"enabled": False}))
    assert "keeps the renderer's captions" in out["error"]
    out = server.write_scene_config(VID, _config(subtitles={"maxWords": 3, "background": "outline"}))
    assert "error" not in out, out


def test_other_videos_may_still_turn_them_off(video):
    assert "error" not in server.write_scene_config(video(pick="scenes"), _config(subtitles={"enabled": False}))



# ── the scenes' source ───────────────────────────────────────────────────────

@pytest.mark.parametrize("line, why", [
    ("const x = Math.random() * 10;", "randomness"),
    ("const t = Date.now();", "clock"),
    ("setTimeout(() => go(), 10);", "timer"),
    ("<div style={{animation: 'spin 2s linear infinite'}} />", "CSS"),
    ("<div style={{transition: `opacity 0.3s`}} />", "CSS"),
    ("const css = `@keyframes a { from { top: 0 } }`;", "CSS"),
    ("useFrame(() => { mesh.rotation.x += 0.1 });", "useFrame"),
    ("fetch('/data.json')", "network"),
    ('<Img src="https://example.com/a.png" />', "network"),
    ('const remote = "https://example.com/a.png"; <Img src={remote} />', "network"),
    ('const remote = "HTTPS://example.com/a.png";', "network"),
    ('const remote = "//example.com/a.png";', "network"),
    ('const remote = "https://www.w3.org/assets/a.png";', "network"),
    ('const remote = "http://www.w3.org/2000/svg/remote.png";', "network"),
    ('const remote = "//localhost:4455/image";', "network"),
    ('const remote = "//cdn/image";', "network"),
    ('const remote = "//[::1]:4455/image";', "network"),
])
def test_what_makes_a_frame_come_out_differently_is_an_error(line, why):
    found = scene_source.errors("Main", f"export default function Main() {{ {line} }}")
    assert len(found) == 1 and why in found[0] and "'Main'" in found[0]


@pytest.mark.parametrize("line", [
    'const x = random("star-" + i);',
    "// Math.random() would flicker here",
    "/* no fetch( and no setTimeout( */",
    'const NS = "http://www.w3.org/2000/svg";',
    'const X = "http://www.w3.org/1999/xlink";',
    'const half = a //b.c',
    '<text>{"http://"}</text>',
    '<text>{"//comment"}</text>',
    "const url = `url(#${id})`;",
    "const transition = interpolate(frame, [0, 10], [0, 1]);",
    "const s = {transition: t * 2, animation: 3};",
    "const { transitionToNext } = props;",
])
def test_ordinary_code_is_not(line):
    assert scene_source.errors("Main", line) == []


def test_a_full_frame_turbulence_filter_is_a_warning_and_never_an_error():
    line = '<filter id="g"><feTurbulence baseFrequency="0.8" /></filter>'
    assert scene_source.errors("Main", line) == [] and "longer to draw" in scene_source.slow("Main", line)[0]


@pytest.mark.parametrize("pick, style, refused", [("", "freestyle", True), ("scenes", "freestyle", False),
                                                  ("", "night_signal", False)])
def test_validate_job_reads_the_source_of_a_freestyle_video(video, monkeypatch, pick, style, refused):
    video(pick=pick, style=style)
    monkeypatch.setattr(server, "_typecheck_video", lambda *a: "")
    monkeypatch.setattr(server, "_get_setting", lambda key, default="": "false" if key == "text_layout_audit_enabled" else default)
    job = server.JOBS_DIR / VID
    (job / "audio.mp3").write_bytes(b"x" * 60_000)
    (job / "timeline.json").write_text(json.dumps({"totalFrames": 900, "fps": 30, "audioDurationSeconds": 30, "words": []}))
    (job / "scene-config.json").write_text(json.dumps(_config()))
    folder = server.SCENES_DIR / VID
    folder.mkdir(parents=True)
    # the entry only passes on a second file, which is where the faults are
    (folder / "Main.tsx").write_text('export { default } from "./Picture"')
    (folder / "Picture.tsx").write_text("export default () => <b>{Math.random()}<feTurbulence /></b>")
    config = _config()
    config["scenes"][0]["props"] = {"picture": {"from": "https://example.com/render-image"}}
    (job / "scene-config.json").write_text(json.dumps(config))
    with server._conn() as con:
        con.execute("UPDATE videos SET voice_file_path='a', timeline_path='b', scene_config_path='c'")
    out = server.validate_job(VID)
    assert any("randomness" in e for e in out["errors"]) is refused
    assert any("web address" in e for e in out["errors"]) is refused
    assert any("turbulence" in w for w in out["warnings"]) is refused


def test_a_web_address_handed_to_a_scene_in_the_config_is_an_error():
    assert "web address" in scene_source.addresses("Main", ["ok", "https://example.com/render-image"])[0]
    assert scene_source.addresses("Main", ["/public/vid_1/images/a.png", "50 // 50", "a//b", "http:// is a prefix", "// a comment"]) == []


# ── the picture checks and the judges ────────────────────────────────────────

SEGMENTS = [{"id": "s1", "startFrame": 0, "endFrame": 400}, {"id": "s2", "startFrame": 410, "endFrame": 880}]
SCRIPT = [{"id": "s1", "voice": "a", "beat": "Hook"}, {"id": "s2", "voice": "b", "beat": "Turn"}]


def test_a_turn_inside_one_long_scene_is_left_to_the_judges():
    """One continuous scene cuts nowhere, so the data cannot tell whether the picture turns: a warning on every beat
    would teach the agent to ignore warnings."""
    args = (_config(), SEGMENTS, SCRIPT, {"Turn": "turn"}, 30)
    assert any("The turn at" in w for w in picture_checks.check(*args))
    assert not any("The turn at" in w for w in picture_checks.check(*args, free_drawing=True))


def test_a_turn_no_scene_of_its_own_covers_is_still_warned():
    config = _config(scenes=[{"type": "generated", "src": "StepFlowDiagram", "source": "installed", "startFrame": 0, "durationInFrames": 900}])
    assert any("The turn at" in w for w in picture_checks.check(config, SEGMENTS, SCRIPT, {"Turn": "turn"}, 30, free_drawing=True))


def test_the_judges_are_told_there_is_no_house_style(video):
    video()
    assert server._judge_look(VID) == tvs.FREESTYLE_REVIEW
    with server._conn() as con:
        con.execute("UPDATE videos SET style_pick = 'scenes'")
    assert server._judge_look(VID) == frame_judge.GENERIC_LOOK


def test_the_text_of_one_scene_that_runs_all_video_is_measured_throughout():
    passes, _ = text_audit.plan_passes(_config(totalFrames=1950, scenes=[
        {"type": "generated", "src": f"{VID}/Main", "startFrame": 0, "durationInFrames": 1950}]))
    frames = [passes[0]["first"] + passes[0]["step"] * k for k in range(passes[0]["count"])]
    assert max(b - a for a, b in zip(frames, frames[1:])) <= 75 and frames[-1] <= 1949 and 1949 - frames[-1] < 75
