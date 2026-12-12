"""Sound effects at submit_render (TMDEV-261): mcp/sound.py and server._sound_block.

What these guard:
- A submit never fails for sound: a mix that cannot be built leaves the voice alone (and takes any
  older mix away, whose cues may no longer match the scenes) and says why.
- Effects are on when the setting has no row, as SETTINGS_SPEC says (this copy of the default is
  the MCP server's own); off removes the mix.
- Cartoon 3D keeps the soundtrack its agent wrote with cartoon_soundtrack.
- The mix is published whole into sound/mix.wav: a failed run never leaves a partial file where
  the renderer would play it.
The engine itself (numpy, earshot) is tested in renderer/remotion/sound-tools/tests; here a stand-in
writes the mix and ffmpeg is a stand-in that copies, so this suite needs neither.
"""
import json
import stat
import sys

import pytest

import server
import sound

REAL_SOUND_BLOCK = server._sound_block
VID = "vid-sound"


@pytest.fixture
def job(tmp_path, monkeypatch):
    jobs = tmp_path / "jobs"
    d = jobs / VID
    d.mkdir(parents=True)
    (d / "audio.mp3").write_bytes(b"voice")
    (d / "timeline.json").write_text(json.dumps({"fps": 30, "totalFrames": 300,
                                                 "words": [{"word": "end", "startFrame": 250, "endFrame": 270}]}))
    (d / "scene-config.json").write_text(json.dumps({"totalFrames": 300, "fps": 30, "scenes": [
        {"type": "generated", "src": "a", "startFrame": 0, "durationInFrames": 150},
        {"type": "generated", "src": "b", "startFrame": 150, "durationInFrames": 150}]}))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    ffmpeg = bin_dir / "ffmpeg"  # the last argument is the output: copy the input there
    ffmpeg.write_text(f"#!{sys.executable}\nimport shutil, sys\na = sys.argv\n"
                      "shutil.copy(a[a.index('-i') + 1], a[-1])\n")
    ffmpeg.chmod(ffmpeg.stat().st_mode | stat.S_IEXEC)
    remotion = tmp_path / "remotion"
    (remotion / "sound-tools").mkdir(parents=True)
    engine = remotion / "sound-tools" / "sfx_mix.py"
    engine.write_text("import sys, pathlib\na = sys.argv\nout = pathlib.Path(a[a.index('--out') + 1])\n"
                      "(out / 'mix.wav').write_bytes(b'mixed')\n")
    real_which = sound.shutil.which
    monkeypatch.setattr(sound.shutil, "which", lambda n: str(ffmpeg) if n == "ffmpeg" else real_which(n))
    monkeypatch.setattr(server, "JOBS_DIR", jobs)
    monkeypatch.setattr(server, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(server, "DB_FILE", tmp_path / "test.db")
    monkeypatch.setattr(server, "_sound_block", REAL_SOUND_BLOCK)
    server._init_db()
    with server._conn() as con:
        con.execute("INSERT INTO videos (id, topic, status, visual_style, created_at, updated_at) "
                    "VALUES (?, 't', 'VOICE_READY', 'motion_graphics', 'x', 'x')", (VID,))
    return d, engine


def _set(key, value):
    with server._conn() as con:
        con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))


def test_effects_are_on_without_a_settings_row_and_the_mix_is_published(job):
    d, _ = job
    assert server._sound_block(VID) == {"ok": True, "cues": 2}  # one scene change, the ending
    assert (d / "sound" / "mix.wav").read_bytes() == b"mixed"
    cues = json.loads((d / "sound" / "cues.json").read_text())["cues"]
    assert [(c["frame"], c["role"]) for c in cues] == [(150, "scene_change"), (270, "ending")]
    assert not (d / "sound" / "voice.wav").exists() and not (d / "sound.new").exists()


def test_effects_off_removes_the_mix(job):
    d, _ = job
    server._sound_block(VID)
    _set("sound_effects_enabled", "false")
    assert server._sound_block(VID) == {"ok": False, "reason": "sound effects are off in Settings"}
    assert not (d / "sound").exists()


def test_a_failed_mix_leaves_the_voice_alone_and_removes_the_older_mix(job):
    d, engine = job
    server._sound_block(VID)
    engine.write_text("import sys\nsys.exit('boom')\n")
    got = server._sound_block(VID)
    assert got["ok"] is False and "boom" in got["reason"]
    assert not (d / "sound").exists() and not (d / "sound.new").exists()


def test_cartoon_3d_keeps_its_own_soundtrack(job, monkeypatch):
    d, _ = job
    monkeypatch.setattr(server.cartoon, "is_cartoon", lambda config: True)
    assert server._sound_block(VID)["reason"] == "this style writes its own soundtrack with cartoon_soundtrack"
    assert not (d / "sound").exists()


def test_the_style_pack_sound_block_supplies_the_events(job):
    d, _ = job
    with server._conn() as con:
        con.execute("UPDATE videos SET visual_style = 'paper_diorama' WHERE id = ?", (VID,))
    (d / "scene-config.json").write_text(json.dumps({"totalFrames": 300, "fps": 30, "scenes": [
        {"type": "generated", "source": "installed", "src": "PaperDiorama", "startFrame": 0,
         "durationInFrames": 300, "props": {"paperDiorama": {"sets": [
             {"start": 0, "items": [{"id": "a", "at": 40, "enter": "drop"}],
              "events": [{"at": 120, "do": "stamp", "target": "a"}]}]}}}]}))
    assert server._sound_block(VID)["ok"] is True
    cues = json.loads((d / "sound" / "cues.json").read_text())["cues"]
    assert [(c["frame"], c["role"], c["id"]) for c in cues] == [
        (48, "drop", "knock/desk"), (124, "stamp", "shutter/snap"), (270, "ending", "mallet/marimba")]


def test_submit_render_returns_the_sound_answer_and_queues(job, looked):
    d, _ = job
    with server._conn() as con:
        con.execute("UPDATE videos SET scene_config_path = ? WHERE id = ?", (str(d / "scene-config.json"), VID))
    got = server.submit_render(VID)
    assert got == {"status": "queued", "video_id": VID, "judge": "passed", "sound": {"ok": True, "cues": 2}}


def test_a_submit_that_waited_behind_one_that_queued_leaves_the_mix_alone(job, looked, monkeypatch):
    # Review round 1: two submits both saw VOICE_READY; the second, waiting on the source lock, must not
    # rebuild (or remove) the mix of a video a renderer may already be bundling.
    import contextlib
    d, engine = job
    with server._conn() as con:
        con.execute("UPDATE videos SET scene_config_path = ? WHERE id = ?", (str(d / "scene-config.json"), VID))
    server._sound_block(VID)
    before = (d / "sound" / "mix.wav").stat().st_mtime_ns
    engine.write_text("import sys\nsys.exit('must not run')\n")

    @contextlib.contextmanager
    def first_submit_queued_while_we_waited(video_id):
        server._set_status(video_id, "RENDER_QUEUED", only_if="VOICE_READY")
        yield
    monkeypatch.setattr(server, "_source_lock", first_submit_queued_while_we_waited)
    got = server.submit_render(VID)
    assert got == {"error": "status_mismatch", "current_status": "RENDER_QUEUED", "expected": "VOICE_READY"}
    assert (d / "sound" / "mix.wav").stat().st_mtime_ns == before


def test_a_config_with_fields_of_the_wrong_kind_falls_back_to_the_voice(job):
    d, _ = job
    server._sound_block(VID)
    (d / "scene-config.json").write_text(json.dumps({"totalFrames": "many", "scenes": []}))
    got = server._sound_block(VID)
    assert got["ok"] is False and "wrong kind" in got["reason"]
    assert not (d / "sound").exists()
    (d / "scene-config.json").write_text("[]")
    assert "not a JSON object" in server._sound_block(VID)["reason"]
    # an overflowing JSON number reads as infinity, and int(inf) raises OverflowError (review round 2)
    (d / "scene-config.json").write_text('{"totalFrames": 300, "scenes": [{"startFrame": 1e309}]}')
    assert "wrong kind" in server._sound_block(VID)["reason"]
