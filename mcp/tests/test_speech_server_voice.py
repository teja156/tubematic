"""generate_voice with a voice on the install's own speech server (TMDEV-271).

A roster voice whose model is not an ElevenLabs model is spoken by the server
at settings.speech_api_url (Chatterbox, or anything that answers OpenAI's
speech route). The server returns audio and no timings, so what is guarded
here is everything ElevenLabs' alignment used to carry: a time for every word
of the script, the segment spans built from them, and the silences of
<break> tags, and that each run goes to the provider of its own voice with
only the credentials that provider needs.

The server, ffmpeg and the recogniser are replaced; the host has none of them.
Requires the mcp/ package deps. Run from repo root: pytest mcp/tests/
"""
import json
import sqlite3
from datetime import datetime, timezone

import pytest

import server

np = pytest.importorskip("numpy")
ts = server.tspeech

SERVER_VOICE = {"name": "Emily", "voice_id": "Emily.wav", "model_id": "chatterbox"}
ELEVEN_VOICE = {"name": "Bill", "voice_id": "bill-id", "model_id": "eleven_multilingual_v2"}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _tone(seconds: float, lead: float = 0.2, tail: float = 0.2) -> bytes:
    t = np.arange(int(seconds * ts.RATE)) / ts.RATE
    body = (np.sin(2 * np.pi * 220 * t) * 0.3 * 32767).astype(np.int16)
    return np.concatenate([ts.silence(lead), body, ts.silence(tail)]).tobytes()


@pytest.fixture
def env(tmp_path, monkeypatch):
    """A fresh DB and jobs folder, a roster with one server voice (the
    default) and one ElevenLabs voice, the server's address stored, and the
    server, ffmpeg and the recogniser replaced. Returns the list of requests
    the fake server received."""
    monkeypatch.setattr(server, "DB_FILE", tmp_path / "test.db")
    monkeypatch.setattr(server, "JOBS_DIR", tmp_path / "jobs")
    server._init_db()
    server._set_setting("elevenlabs_voices", json.dumps([SERVER_VOICE, ELEVEN_VOICE]))
    server._set_setting("elevenlabs_voice_id", SERVER_VOICE["voice_id"])
    server._set_setting("speech_api_url", "http://tts.local:8004")
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    monkeypatch.delenv("SPEECH_API_KEY", raising=False)

    asked = []

    def synthesize(address, key, model, voice, text, **kwargs):
        asked.append({"address": address, "key": key, "model": model, "voice": voice, "text": text})
        return _tone(0.1 * len(text.split(" ")) + 0.3)   # longer text, longer audio

    monkeypatch.setattr(ts, "synthesize", synthesize)
    monkeypatch.setattr(ts, "decode", lambda ffmpeg, audio: np.frombuffer(audio, dtype=np.int16))
    monkeypatch.setattr(ts, "encode_mp3", lambda ffmpeg, pcm: b"mp3:" + str(len(pcm)).encode())
    monkeypatch.setattr(ts, "recogniser_available", lambda: False)
    monkeypatch.setattr(server.shutil, "which", lambda name: "/usr/bin/" + name)
    return asked


def _video(video_id, segments, voice_id="", status="VOICING", voice_speed=None):
    with server._conn() as con:
        con.execute(
            "INSERT INTO videos (id, topic, status, script, script_segments, voice_id, voice_speed, "
            "created_at, updated_at) VALUES (?, 'topic', ?, '', ?, ?, ?, ?, ?)",
            (video_id, status, json.dumps(segments), voice_id, voice_speed, _now(), _now()))


def _seg(sid, voice, **extra):
    return {"id": sid, "voice": voice, "visual": "", **extra}


def _timeline(video_id):
    return json.loads((server.JOBS_DIR / video_id / "timeline.json").read_text())


def _events(video_id):
    with server._conn() as con:
        con.row_factory = sqlite3.Row
        return [dict(r) for r in con.execute(
            "SELECT e.* FROM usage_events e JOIN usage_event_videos l ON l.event_id = e.id "
            "WHERE l.video_id = ? ORDER BY e.id", (video_id,))]


def test_a_server_voice_is_voiced_one_sentence_per_request(env):
    _video("v1", [_seg("a", "How deep does it go? Deeper than you think."),
                  _seg("b", "A diver stops at forty metres.")])
    out = server.generate_voice("v1", "")
    assert "error" not in out, out
    assert [a["text"] for a in env] == ["How deep does it go?", "Deeper than you think.",
                                        "A diver stops at forty metres."]
    assert {(a["address"], a["model"], a["voice"]) for a in env} == {
        ("http://tts.local:8004/v1", "chatterbox", "Emily.wav")}
    assert out["credits"] == 0 and out["reused_recording"] is False

    tl = _timeline("v1")
    assert [w["word"] for w in tl["words"]] == [
        "How", "deep", "does", "it", "go?", "Deeper", "than", "you", "think.",
        "A", "diver", "stops", "at", "forty", "metres."]
    frames = [(w["startFrame"], w["endFrame"]) for w in tl["words"]]
    assert all(s <= e for s, e in frames) and frames == sorted(frames)
    assert frames[-1][1] <= tl["totalFrames"]
    # The segment spans are built from those words, as for ElevenLabs.
    assert [s["id"] for s in tl["segments"]] == ["a", "b"]
    assert tl["segments"][0]["endFrame"] <= tl["segments"][1]["startFrame"]
    assert (server.JOBS_DIR / "v1" / "audio.mp3").read_bytes().startswith(b"mp3:")
    with server._conn() as con:
        assert con.execute("SELECT status FROM videos WHERE id='v1'").fetchone()[0] == "VOICE_READY"


def test_it_needs_no_elevenlabs_key(env):
    """The whole point: an install with no ElevenLabs key voices a video."""
    assert server._elevenlabs_key() == ""
    _video("v1", [_seg("a", "No key was needed.")])
    assert "error" not in server.generate_voice("v1", "")


def test_the_key_is_sent_only_when_one_is_stored(env):
    _video("v1", [_seg("a", "One.")])
    server.generate_voice("v1", "")
    assert env[-1]["key"] == ""
    server._set_setting("speech_api_key", "sk-own")
    _video("v2", [_seg("a", "Two.")])
    server.generate_voice("v2", "")
    assert env[-1]["key"] == "sk-own"


def test_a_break_is_silence_between_two_requests(env):
    _video("plain", [_seg("a", "Wait for it. There.")])
    _video("held", [_seg("a", 'Wait for it. <break time="1.0s" /> There.')])
    server.generate_voice("plain", "")
    server.generate_voice("held", "")
    assert [a["text"] for a in env] == ["Wait for it.", "There."] * 2     # the tag is never sent
    plain, held = _timeline("plain"), _timeline("held")
    assert [w["word"] for w in held["words"]] == ["Wait", "for", "it.", "There."]
    gap = held["words"][3]["startFrame"] - plain["words"][3]["startFrame"]
    assert abs(gap - server.FPS) <= 1                                     # one second, in frames
    assert held["totalFrames"] - plain["totalFrames"] == pytest.approx(server.FPS, abs=1)


def test_respellings_reach_the_server_and_captions_keep_the_written_word(env):
    server._set_setting("pronunciation_lexicon", json.dumps([{"term": "Targaryen", "respell": "Targarian"}]))
    _video("v1", [_seg("a", 'The <respell as="Vaygar">Vhagar</respell> of house Targaryen flew.')])
    out = server.generate_voice("v1", "")
    assert "error" not in out, out
    assert env[0]["text"] == "The Vaygar of house Targarian flew."
    assert [w["word"] for w in _timeline("v1")["words"]] == ["The", "Vhagar", "of", "house", "Targaryen", "flew."]


@pytest.mark.parametrize("voice,needle", [
    ("Wait. [pause] There.", "[pause]"),
    ("[whispers] Wait. There.", "[whispers]"),      # an ElevenLabs audio tag
    ('The <ipa ph="təˈmɑːtoʊ">tomato</ipa> fell.', "<ipa>"),
    ('<phoneme alphabet="cmu-arpabet" ph="M AE1 D">Mad</phoneme> world.', "<phoneme>"),
])
def test_markup_the_server_would_read_aloud_is_refused_before_any_request(env, voice, needle):
    _video("v1", [_seg("a", voice)])
    out = server.generate_voice("v1", "")
    assert needle in out["error"] and env == []


def test_a_script_cannot_be_written_with_that_markup_either(env):
    """update_video is where the agent meets the rule, long before voicing."""
    _video("v1", [_seg("a", "Placeholder.")], status="TOPIC_APPROVED")
    meta = {"publish_title": "A title", "publish_description": "A description."}
    out = server.update_video("v1", script_segments=[_seg("a", "Wait. [pause] There.")], **meta)
    assert "[pause]" in out["error"]
    out = server.update_video("v1", script_segments=[_seg("a", 'Wait. <break time="0.6s" /> There.')],
                              **meta)
    assert "error" not in out, out


def test_without_an_address_nothing_is_asked_for(env):
    server._set_setting("speech_api_url", "")
    _video("v1", [_seg("a", "Hello there.")])
    out = server.generate_voice("v1", "")
    assert "speech server" in out["error"] and "address" in out["error"] and env == []
    with server._conn() as con:
        assert con.execute("SELECT status FROM videos WHERE id='v1'").fetchone()[0] == "VOICING"


def test_a_refusal_by_the_server_leaves_the_video_at_voicing(env, monkeypatch):
    def refused(address, key, model, voice, text, **kwargs):
        raise ts.SpeechServerError("the speech server answered 404: voice not found", 404)
    monkeypatch.setattr(ts, "synthesize", refused)
    _video("v1", [_seg("a", "Hello there.")])
    out = server.generate_voice("v1", "")
    assert "404" in out["error"] and "Emily" in out["error"]
    assert not (server.JOBS_DIR / "v1" / "audio.mp3").exists()
    assert _events("v1") == []                       # nothing was made, nothing is recorded
    with server._conn() as con:
        assert con.execute("SELECT status FROM videos WHERE id='v1'").fetchone()[0] == "VOICING"


def test_the_call_is_recorded_at_no_cost(env):
    _video("v1", [_seg("a", "Hello there. Goodbye.")])
    server.generate_voice("v1", "")
    (event,) = _events("v1")
    assert (event["service"], event["model"], event["operation"]) == ("speech_server", "chatterbox", "voice")
    assert event["cost_usd"] == 0 and event["cost_basis"] == "reported"
    assert json.loads(event["units"]) == {"characters": len("Hello there.") + len("Goodbye.")}
    assert json.loads(event["raw_usage"])["voice_id"] == "Emily.wav"
    # The video modal reads the model a video was voiced with from the ledger.
    with server._conn() as con:
        assert server.tusage.last_voice_model(con, "v1") == "chatterbox"


def test_a_speed_is_a_stretch_of_the_recording(env, monkeypatch):
    stretched = []

    def stretch(ffmpeg, audio, factor):
        stretched.append(factor)
        return b"stretched", 1.0
    monkeypatch.setattr(server.taudio, "stretch", stretch)
    _video("v1", [_seg("a", "Hello there.")], voice_speed=1.1)
    out = server.generate_voice("v1", "")
    assert "error" not in out, out
    assert stretched == [1.1] and out["voice_speed"] == 1.1
    assert (server.JOBS_DIR / "v1" / "audio.mp3").read_bytes() == b"stretched"


def test_the_recogniser_times_the_words_when_there_is_one(env, monkeypatch):
    monkeypatch.setattr(ts, "recogniser_available", lambda: True)
    monkeypatch.setattr(ts, "recognise", lambda pcm: [("hello", 0.30, 0.50), ("there", 0.90, 1.00)])
    monkeypatch.setattr(ts, "synthesize", lambda *a, **k: _tone(1.0, lead=0.2, tail=0.2))
    _video("v1", [_seg("a", "Hello there.")])
    server.generate_voice("v1", "")
    words = _timeline("v1")["words"]
    # Heard at 0.30 s and 0.90 s of the piece; 0.16 s was cut from its start
    # and the run opens with LEAD_IN.
    cut = 0.2 - ts.TRIM_PAD
    assert words[0]["endFrame"] == round((ts.LEAD_IN + 0.50 - cut) * server.FPS)
    assert words[1]["startFrame"] == round((ts.LEAD_IN + 0.90 - cut) * server.FPS)
    assert json.loads(_events("v1")[0]["raw_usage"])["aligned"] == 1.0


def test_the_segments_of_a_server_voice_reach_both_ends_of_the_recording(env, monkeypatch):
    """validate_job refuses a timeline whose first segment starts, or whose
    last one ends, more than five frames from the ends of the audio. Here the
    recogniser hears the first word 0.3 s into the speech and the last one end
    0.4 s before the speech does, as with a cloned voice that has room noise:
    such a video was voiced and could then never be queued for render."""
    monkeypatch.setattr(ts, "recogniser_available", lambda: True)
    monkeypatch.setattr(ts, "recognise", lambda pcm: [("hello", 0.50, 0.60), ("there", 0.70, 0.80)])
    monkeypatch.setattr(ts, "synthesize", lambda *a, **k: _tone(1.0, lead=0.2, tail=0.2))
    _video("v1", [_seg("a", "Hello there.")])
    server.generate_voice("v1", "")
    tl = _timeline("v1")
    assert tl["segments"][0]["startFrame"] == 0
    assert tl["segments"][-1]["endFrame"] == tl["totalFrames"]


# ── Both providers in one install ─────────────────────────────────────────────

class _ElevenClient:
    """ElevenLabs' /with-timestamps, answering with one character per 0.05 s."""
    calls = []

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def post(self, url, json=None, headers=None):
        import base64
        _ElevenClient.calls.append({"url": url, "text": json["text"], "key": headers["xi-api-key"]})
        chars = list(json["text"])

        class R:
            status_code = 200
            text = ""
            headers = {"character-cost": "10"}

            def json(self):
                return {"audio_base64": base64.b64encode(b"el-audio").decode(), "alignment": {
                    "characters": chars,
                    "character_start_times_seconds": [i * 0.05 for i in range(len(chars))],
                    "character_end_times_seconds": [(i + 1) * 0.05 for i in range(len(chars))]}}
        return R()


@pytest.fixture
def eleven(monkeypatch):
    import httpx
    _ElevenClient.calls = []
    monkeypatch.setattr(httpx, "Client", _ElevenClient)
    return _ElevenClient


def test_each_run_goes_to_the_provider_of_its_voice(env, eleven, monkeypatch):
    monkeypatch.setattr(server, "_elevenlabs_key", lambda: "el-key")
    monkeypatch.setattr(server, "_join_voice_audio",
                        lambda ffmpeg, parts: (b"joined", [1.0] * len(parts)))
    _video("v1", [_seg("a", "The server says this."),
                  _seg("b", "ElevenLabs says this.", voice_id="bill-id"),
                  _seg("c", "And the server again.")])
    out = server.generate_voice("v1", "")
    assert "error" not in out, out
    assert [a["text"] for a in env] == ["The server says this.", "And the server again."]
    assert [c["text"] for c in eleven.calls] == ["ElevenLabs says this."]
    assert "bill-id" in eleven.calls[0]["url"] and eleven.calls[0]["key"] == "el-key"
    assert out["credits"] == 10                       # only ElevenLabs charges
    assert [s["id"] for s in _timeline("v1")["segments"]] == ["a", "b", "c"]
    assert sorted(e["service"] for e in _events("v1")) == ["elevenlabs", "speech_server", "speech_server"]


def test_an_elevenlabs_voice_still_needs_its_key_and_says_so(env, eleven):
    """The key check moved behind the plan of the runs: it must still refuse
    before any request, and only for a video that uses an ElevenLabs voice."""
    _video("v1", [_seg("a", "The server says this."),
                  _seg("b", "ElevenLabs says this.", voice_id="bill-id")])
    out = server.generate_voice("v1", "")
    assert "ElevenLabs API key not set" in out["error"]
    assert env == [] and eleven.calls == []


def test_an_elevenlabs_video_needs_no_speech_server(env, eleven, monkeypatch):
    """Negative control: nothing about the server is asked of an install, or a
    video, that does not use it."""
    monkeypatch.setattr(server, "_elevenlabs_key", lambda: "el-key")
    server._set_setting("speech_api_url", "")
    _video("v1", [_seg("a", "ElevenLabs says this.")], voice_id="bill-id")
    out = server.generate_voice("v1", "")
    assert "error" not in out, out
    assert env == [] and len(eleven.calls) == 1


def test_no_ffmpeg_is_refused_before_any_request(env, monkeypatch):
    monkeypatch.setattr(server.shutil, "which", lambda name: None)
    _video("v1", [_seg("a", "Hello there.")])
    out = server.generate_voice("v1", "")
    assert "ffmpeg" in out["error"] and env == []


def test_a_speed_change_does_not_reuse_another_servers_recording(env, monkeypatch):
    """A re-voice at another speed re-stretches the kept recording for free.
    After a change of address the same voice name is another server's voice,
    so the recording is made again."""
    monkeypatch.setattr(server.taudio, "stretch", lambda ffmpeg, audio, factor: (b"stretched", 1.0))
    _video("v1", [_seg("a", "Hello there.")])
    assert "error" not in server.generate_voice("v1", "")
    assert len(env) == 1

    def revoice(speed):
        with server._conn() as con:
            con.execute("UPDATE videos SET status='VOICING', voice_speed=? WHERE id='v1'", (speed,))
        return server.generate_voice("v1", "")

    out = revoice(1.1)                                   # same server: reused
    assert out["reused_recording"] is True and len(env) == 1
    server._set_setting("speech_api_url", "http://other.local:8004")
    out = revoice(1.2)                                   # another server: asked again
    assert out["reused_recording"] is False and len(env) == 2
    assert env[-1]["address"] == "http://other.local:8004/v1"


def test_a_failed_stretch_of_a_server_run_is_logged_against_the_server(env, monkeypatch):
    """The failure log names the provider that made the recording. A local
    ffmpeg failure on a server voice is not an ElevenLabs failure."""
    logged = []
    monkeypatch.setattr(server, "_provider_failed",
                        lambda service, model, op, **kw: logged.append((service, model)))

    def broken(ffmpeg, audio, factor):
        raise RuntimeError("ffmpeg timed out")
    monkeypatch.setattr(server.taudio, "stretch", broken)
    _video("v1", [_seg("a", "Hello there.")], voice_speed=1.1)
    out = server.generate_voice("v1", "")
    assert "speed could not be changed" in out["error"]
    assert logged == [("speech_server", "chatterbox")]
