"""tubematic_core.speech_server (TMDEV-271): voicing with a speech server of
the install's own, which returns audio and no timings.

What is guarded here is what replaces ElevenLabs' alignment: one sentence per
request, a time for every word of the script whatever the recogniser heard,
and the address and key handling that keeps a key out of error text. ffmpeg
and the recogniser are replaced: the host this suite runs on has neither.
"""
import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
np = pytest.importorskip("numpy")
httpx = pytest.importorskip("httpx")
from tubematic_core import speech_server as ts  # noqa: E402


# ── The address ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("address,base", [
    ("http://10.0.0.5:8004", "http://10.0.0.5:8004/v1"),
    ("http://10.0.0.5:8004/", "http://10.0.0.5:8004/v1"),
    ("http://10.0.0.5:8004/v1", "http://10.0.0.5:8004/v1"),
    ("http://10.0.0.5:8004/v1/", "http://10.0.0.5:8004/v1"),
    ("http://10.0.0.5:8004/v1/audio/speech", "http://10.0.0.5:8004/v1"),
    (" https://tts.example.com/chatterbox ", "https://tts.example.com/chatterbox/v1"),
    ("https://api.example.com/v2", "https://api.example.com/v2"),
])
def test_every_way_of_writing_the_address_names_the_same_server(address, base):
    assert ts.address_error(address) is None
    assert ts.base_url(address) == base


@pytest.mark.parametrize("address", [
    "", "   ", "10.0.0.5:8004", "ftp://10.0.0.5", "http://", None, 8004,
    "http://user:secret@10.0.0.5:8004",   # a credential in the address would be shown and logged
    "http://10.0.0.5:8004/v1?key=secret", "http://10.0.0.5:8004/#x",
    # Stored, these would only fail at the first preview or voicing.
    "http://host:notaport", "http://exa mple.com", "http://host/has space", "http://host:99999",
    "http://[::1", "http://[zz::1]:8004",      # urlsplit raises on these
])
def test_an_address_that_cannot_be_used_is_refused(address):
    assert ts.address_error(address)


@pytest.mark.parametrize("address", [
    "http://user:s3cr3t-pw@host:notaport", "http://user:s3cr3t-pw@ho st:8004",
    "http://host:notaport?key=s3cr3t-pw", "http://ho st/v1?key=s3cr3t-pw#s3cr3t-pw",
    "ftp://user:s3cr3t-pw@host", "http://s3cr3t-pw@[::1",
])
def test_a_refused_address_never_quotes_a_credential_back(address):
    """The refusal is shown on the dashboard and written to the logs. A
    credential pasted into the address must not come back in it, whatever
    else is wrong with the address."""
    err = ts.address_error(address)
    assert err and "s3cr3t-pw" not in err


def test_the_key_is_a_header_and_absent_without_one():
    assert ts.request_headers("sk-1")["Authorization"] == "Bearer sk-1"
    assert "Authorization" not in ts.request_headers("")


@pytest.mark.parametrize("body,names", [
    ({"status": "ok", "voices": ["Emily.wav", "Ryan.wav"]}, ["Emily.wav", "Ryan.wav"]),   # devnen
    ({"voices": [{"name": "narrator", "language": "en"}]}, ["narrator"]),                # travisvn
    ({"data": [{"id": "alloy"}, {"id": "alloy"}, {"id": "echo"}]}, ["alloy", "echo"]),
    (["af_heart", " am_adam "], ["af_heart", "am_adam"]),
    ({"voices": "nope"}, []), (None, []), ({"voices": [7, {}, ""]}, []),
])
def test_voice_names_are_read_from_any_listing_shape(body, names):
    assert ts.voices_from_listing(body) == names


# ── One request ────────────────────────────────────────────────────────────────

def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_a_request_is_openai_shaped_and_carries_nothing_else():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, content=b"RIFFaudio")

    audio = ts.synthesize("http://tts:8004", "sk-1", "chatterbox", "Emily.wav", "Hello there.",
                          client=_client(handler))
    assert audio == b"RIFFaudio"
    assert seen["url"] == "http://tts:8004/v1/audio/speech"
    assert seen["auth"] == "Bearer sk-1"
    # No speed, seed or exaggeration: each server has its own extras and
    # refuses or ignores the others'.
    assert seen["body"] == {"model": "chatterbox", "input": "Hello there.", "voice": "Emily.wav",
                            "response_format": "wav"}


@pytest.mark.parametrize("status,needle", [(401, "refused the key"), (403, "refused the key"),
                                           (404, "Check the address"), (500, "answered 500")])
def test_a_refusal_says_what_to_look_at_and_never_the_key(status, needle):
    with pytest.raises(ts.SpeechServerError) as exc:
        ts.synthesize("http://tts:8004", "sk-secret", "m", "v", "Hi.",
                      client=_client(lambda r: httpx.Response(status, text="nope")))
    assert exc.value.status == status
    assert needle in str(exc.value) and "sk-secret" not in str(exc.value)


def test_a_server_that_echoes_the_request_does_not_get_the_key_into_the_error():
    """The error reaches the dashboard as a comment or a preview message. A
    server, or a proxy in front of it, may answer with the headers it got."""
    echo = lambda r: httpx.Response(500, text="debug: Authorization: Bearer sk-secret-123 refused")
    with pytest.raises(ts.SpeechServerError) as exc:
        ts.synthesize("http://tts:8004", "sk-secret-123", "m", "v", "Hi.", client=_client(echo))
    assert "sk-secret-123" not in str(exc.value) and "refused" in str(exc.value)


@pytest.mark.parametrize("key,body", [
    ('k"ey\\1', lambda k: json.dumps({"headers": {"authorization": "Bearer " + k}})),   # escaped in JSON
    ("sk-" + "a" * 40, lambda k: "x" * 290 + k),                                        # across the cut
    ("sk-ünï", lambda k: json.dumps({"auth": k})),                                      # \u-escaped
])
def test_the_key_is_taken_out_before_the_answer_is_cut_and_in_its_escaped_forms(key, body):
    with pytest.raises(ts.SpeechServerError) as exc:
        ts.synthesize("http://tts:8004", key, "m", "v", "Hi.",
                      client=_client(lambda r: httpx.Response(500, text=body(key))))
    shown = str(exc.value)
    assert key not in shown and json.dumps(key)[1:-1] not in shown
    assert key[:12] not in shown


def test_a_server_that_cannot_be_reached_is_an_error_with_no_status():
    def handler(request):
        raise httpx.ConnectError("connection refused")
    with pytest.raises(ts.SpeechServerError) as exc:
        ts.synthesize("http://tts:8004", "sk-secret", "m", "v", "Hi.", client=_client(handler))
    assert exc.value.status is None
    assert "did not answer" in str(exc.value) and "sk-secret" not in str(exc.value)


@pytest.mark.parametrize("key", ["sk-abc\x00def", "sk-abc\ndef", "sk-ünï-secret", "sk\tabc"])
def test_a_key_that_cannot_be_a_header_is_refused_without_being_quoted(key):
    """The HTTP library's own error for such a key quotes the whole header."""
    def handler(request):
        raise AssertionError("no request may be made")
    with pytest.raises(ts.SpeechServerError) as exc:
        ts.synthesize("http://tts:8004", key, "m", "v", "Hi.", client=_client(handler))
    assert "cannot be sent" in str(exc.value)
    assert key not in str(exc.value) and "abc" not in str(exc.value) and "secret" not in str(exc.value)


def test_a_transport_error_that_quotes_the_key_is_cleaned():
    def handler(request):
        raise httpx.ProtocolError("Illegal header value b'Bearer sk-secret-123'")
    with pytest.raises(ts.SpeechServerError) as exc:
        ts.synthesize("http://tts:8004", "sk-secret-123", "m", "v", "Hi.", client=_client(handler))
    assert "sk-secret-123" not in str(exc.value) and "did not answer" in str(exc.value)


@pytest.mark.parametrize("key", ["sk-ab'\"cd-secret", "sk-ab\\cd-secret", "sk-ab'cd-secret"])
def test_a_key_quoted_the_way_python_quotes_bytes_is_cleaned_too(key):
    """A protocol error reports the bytes it choked on as a repr, which
    escapes quotes and backslashes in an echoed key."""
    for shown in (repr(key), repr(key.encode()), repr("Bearer " + key), repr(b"Bearer " + key.encode())):
        def handler(request, shown=shown):
            raise httpx.RemoteProtocolError(f"malformed response: {shown}")
        with pytest.raises(ts.SpeechServerError) as exc:
            ts.synthesize("http://tts:8004", key, "m", "v", "Hi.", client=_client(handler))
        assert "cd-secret" not in str(exc.value), shown


def test_an_empty_200_is_not_audio():
    with pytest.raises(ts.SpeechServerError):
        ts.synthesize("http://tts:8004", "", "m", "v", "Hi.",
                      client=_client(lambda r: httpx.Response(200, content=b"")))


# ── What is asked for ──────────────────────────────────────────────────────────

def test_one_sentence_is_one_request():
    plan = ts.plan_chunks("How deep does it go? Deeper than you think. A diver stops at forty metres.")
    assert plan == [
        ("speech", "How deep does it go?"), ("silence", ts.SENTENCE_GAP),
        ("speech", "Deeper than you think."), ("silence", ts.SENTENCE_GAP),
        ("speech", "A diver stops at forty metres."),
    ]


def test_a_break_is_its_own_silence_on_top_of_the_sentence_pause():
    plan = ts.plan_chunks('Wait for it. <break time="0.8s" /> There. And <break time=\'.5s\'/> gone.')
    assert plan == [
        ("speech", "Wait for it."), ("silence", ts.SENTENCE_GAP), ("silence", 0.8),
        ("speech", "There."), ("silence", ts.SENTENCE_GAP),
        ("speech", "And"), ("silence", ts.CLAUSE_GAP), ("silence", 0.5),
        ("speech", "gone."),
    ]


def test_no_pause_before_the_first_piece_or_after_the_last():
    plan = ts.plan_chunks('<break time="1s" /> Only this. <break time="1s" />')
    assert plan == [("speech", "Only this.")]


def test_a_title_or_initials_do_not_end_a_sentence():
    """Cutting there would send "Dr." to the server as a sentence of its own."""
    plan = ts.plan_chunks('Dr. Ballard found it in the U.S. Navy files, "by luck." Then he left.')
    assert [v for k, v in plan if k == "speech"] == [
        'Dr. Ballard found it in the U.S. Navy files, "by luck."', "Then he left."]


def test_a_sentence_too_long_for_one_request_is_cut_at_a_comma():
    clause = "the pressure doubles and doubles again"
    text = ", ".join([clause] * 12) + "."
    speech = [v for k, v in ts.plan_chunks(text) if k == "speech"]
    assert len(speech) > 1 and all(len(s) <= ts.MAX_CHUNK_CHARS for s in speech)
    assert all(s.endswith(",") for s in speech[:-1])
    # Nothing is lost or reordered: the words of the pieces are the words of the text.
    assert " ".join(speech).split() == text.split()


def test_a_run_of_words_with_no_comma_is_still_cut():
    text = " ".join(["word"] * 200)
    speech = [v for k, v in ts.plan_chunks(text) if k == "speech"]
    assert len(speech) > 1 and all(len(s) <= ts.MAX_CHUNK_CHARS for s in speech)
    assert " ".join(speech).split() == text.split()


# ── Audio ──────────────────────────────────────────────────────────────────────

def _tone(seconds, amp=0.3, lead=0.0, tail=0.0):
    t = np.arange(int(seconds * ts.RATE)) / ts.RATE
    body = (np.sin(2 * np.pi * 220 * t) * amp * 32767).astype(np.int16)
    return np.concatenate([ts.silence(lead), body, ts.silence(tail)])


def test_a_piece_is_cut_to_its_speech_and_brought_to_one_loudness():
    quiet, cut_quiet = ts.trim_and_level(_tone(1.0, amp=0.05, lead=0.5, tail=0.7))
    loud, cut_loud = ts.trim_and_level(_tone(1.0, amp=0.6, lead=0.2, tail=0.1))
    for pcm in (quiet, loud):
        assert abs(len(pcm) / ts.RATE - (1.0 + 2 * ts.TRIM_PAD)) < 0.03
    assert abs(cut_quiet - (0.5 - ts.TRIM_PAD)) < 0.02 and abs(cut_loud - (0.2 - ts.TRIM_PAD)) < 0.02
    rms = [float(np.sqrt((p.astype(np.float32) / 32768) ** 2).mean()) for p in (quiet, loud)]
    assert abs(rms[0] - rms[1]) < 0.01          # 12x apart going in
    assert max(int(np.abs(p).max()) for p in (quiet, loud)) <= 32767 * ts.PEAK_CEILING + 1


def test_a_piece_with_no_sound_is_none():
    assert ts.trim_and_level(ts.silence(1.0)) is None
    assert ts.trim_and_level(ts.silence(0.0)) is None


# ── Word times ─────────────────────────────────────────────────────────────────

def _check_order(words, start, end):
    at = start
    for w in words:
        assert at - 1e-9 <= w["start"] <= w["end"] <= end + 1e-9
        at = w["end"]


def test_a_heard_word_takes_the_time_it_was_heard_at():
    tokens = ["How", "deep", "does", "it", "go?"]
    heard = [("how", 0.10, 0.30), ("deep", 0.30, 0.55), ("does", 0.55, 0.70), ("it", 0.70, 0.80),
             ("go", 0.80, 1.20)]
    words = ts.place_words(tokens, heard, 0.05, 1.25)
    assert [w["word"] for w in words] == tokens      # the script's words, never the recogniser's
    assert [(w["start"], w["end"]) for w in words] == [(s, e) for _, s, e in heard]


def test_a_word_heard_as_another_keeps_its_place():
    """A name, a number or another spelling is heard as something else. One
    for one, it takes that word's time; otherwise it is spread between the
    words around it. The rest must not move."""
    tokens = ["Vaygar", "stops", "at", "1700", "metres."]
    heard = [("vague", 0.1, 0.5), ("stops", 0.5, 0.9), ("at", 0.9, 1.0),
             ("seventeen", 1.0, 1.5), ("hundred", 1.5, 1.9), ("meters", 1.9, 2.4)]
    words = ts.place_words(tokens, heard, 0.05, 2.5)
    by = {w["word"]: (w["start"], w["end"]) for w in words}
    assert by["Vaygar"] == (0.1, 0.5) and by["stops"] == (0.5, 0.9) and by["at"] == (0.9, 1.0)
    # "1700 metres." against three heard words: spread over what is left.
    assert by["1700"][0] == 1.0 and by["metres."][1] == 2.5
    assert by["1700"][1] == by["metres."][0]
    _check_order(words, 0.05, 2.5)


def test_with_nothing_heard_the_words_are_spread_by_length():
    tokens = ["A", "considerably", "longer", "word."]
    for heard in (None, []):
        words = ts.place_words(tokens, heard, 0.2, 2.2)
        assert words[0]["start"] == 0.2 and abs(words[-1]["end"] - 2.2) < 1e-9
        spans = [w["end"] - w["start"] for w in words]
        assert spans[1] > spans[2] > spans[0]
        _check_order(words, 0.2, 2.2)


def test_times_outside_the_piece_or_out_of_order_are_pulled_in():
    tokens = ["one", "two", "three"]
    heard = [("one", -0.2, 0.3), ("two", 0.25, 0.2), ("three", 0.9, 5.0)]
    words = ts.place_words(tokens, heard, 0.0, 1.0)
    _check_order(words, 0.0, 1.0)
    assert words[-1]["end"] == 1.0


# ── A whole run ────────────────────────────────────────────────────────────────

@pytest.fixture
def run_env(monkeypatch):
    """ffmpeg's decode is replaced: the "audio" a fake server returns is
    already samples. The recogniser is switched by the test."""
    monkeypatch.setattr(ts, "decode", lambda ffmpeg, audio: np.frombuffer(audio, dtype=np.int16))
    state = {"heard": None}
    monkeypatch.setattr(ts, "recogniser_available", lambda: state["heard"] is not None)
    monkeypatch.setattr(ts, "recognise", lambda pcm: state["heard"](pcm) if state["heard"] else None)
    return state


def test_a_run_is_one_recording_with_a_time_for_every_word(run_env):
    asked = []

    def speak(text):
        asked.append(text)
        return _tone(1.0, lead=0.3, tail=0.3).tobytes()

    text = 'How deep? <break time="0.5s" /> Deeper than you think.'
    out = ts.voice_text("ffmpeg", text, speak)
    assert asked == ["How deep?", "Deeper than you think."]
    assert [w["word"] for w in out["words"]] == ["How", "deep?", "Deeper", "than", "you", "think."]
    piece = 1.0 + 2 * ts.TRIM_PAD
    expected = ts.LEAD_IN + piece + ts.SENTENCE_GAP + 0.5 + piece + ts.TAIL_OUT
    assert abs(out["duration"] - expected) < 0.05
    assert abs(len(out["pcm"]) / ts.RATE - out["duration"]) < 1e-9
    _check_order(out["words"], 0.0, out["duration"])
    # The second sentence starts after the first, its pause and the break.
    assert out["words"][2]["start"] >= ts.LEAD_IN + piece + ts.SENTENCE_GAP + 0.5
    assert out["aligned"] is None and out["characters"] == len("How deep?") + len("Deeper than you think.")


def test_heard_times_move_with_the_cut_and_the_place_in_the_run(run_env):
    lead = 0.30
    run_env["heard"] = lambda pcm: [("hello", lead + 0.10, lead + 0.40), ("world", lead + 0.50, lead + 0.90)]
    out = ts.voice_text("ffmpeg", "Hello world.", lambda t: _tone(1.0, lead=lead, tail=0.2).tobytes())
    # A time measured in the uncut piece, less what was cut, plus the lead-in.
    cut = lead - ts.TRIM_PAD
    assert abs(out["words"][0]["end"] - (ts.LEAD_IN + lead + 0.40 - cut)) < 0.02
    assert abs(out["words"][1]["start"] - (ts.LEAD_IN + lead + 0.50 - cut)) < 0.02
    assert out["aligned"] == 1.0


def test_the_words_of_a_run_cover_the_whole_recording(run_env):
    """validate_job allows five frames between each end of the recording and
    the first and last word. A recogniser can time a word well inside its
    piece (a breath before it, room noise after it in a cloned voice), which
    left a voiced video that could never be queued for render. So the first
    word starts with the recording and the last ends with it, as the words of
    an ElevenLabs alignment do."""
    lead = 0.30
    run_env["heard"] = lambda pcm: [("hello", lead + 0.25, lead + 0.40), ("world", lead + 0.50, lead + 0.60)]
    out = ts.voice_text("ffmpeg", "Hello world.", lambda t: _tone(1.0, lead=lead, tail=0.2).tobytes())
    assert out["words"][0]["start"] == 0.0
    assert out["words"][-1]["end"] == out["duration"]
    # The times between the two ends stay as heard.
    cut = lead - ts.TRIM_PAD
    assert abs(out["words"][0]["end"] - (ts.LEAD_IN + lead + 0.40 - cut)) < 0.02
    assert abs(out["words"][1]["start"] - (ts.LEAD_IN + lead + 0.50 - cut)) < 0.02


def test_a_silent_piece_or_a_failed_request_stops_the_run(run_env):
    with pytest.raises(ts.SpeechServerError, match="returned silence"):
        ts.voice_text("ffmpeg", "Hello there.", lambda t: ts.silence(1.0).tobytes())

    def refused(text):
        raise ts.SpeechServerError("the speech server answered 500: boom", 500)
    with pytest.raises(ts.SpeechServerError, match="answered 500"):
        ts.voice_text("ffmpeg", "Hello there.", refused)
