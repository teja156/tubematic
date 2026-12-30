"""Voicing with a speech server of the install's own (TMDEV-271).

Chatterbox ships no server and no login; people run community servers that
answer OpenAI's `POST /v1/audio/speech`. Tubematic talks to that route, so
Chatterbox and any other server that copies it are reached the same way: an
address, an optional key sent as a Bearer header, and a request of
{model, input, voice, response_format}. Nothing else is sent: every server
adds its own extra fields and refuses or ignores the others'.

Such a server returns audio and nothing else, where ElevenLabs returns the
time of every character. Three things here make up for that:

- plan_chunks cuts the text at sentence ends, so each request is one sentence.
  The length of every piece is then known from its samples, and a <break>
  becomes silence put in between two pieces.
- recognise runs a small speech recogniser (Vosk) over each piece and
  place_words matches what it heard to the script's own words. Words it did
  not hear, or heard as something else, are spread by length between the
  words around them.
- With no recogniser model on the machine, every word is spread by length.
  Measured against ElevenLabs' own timings, the recogniser is about 0.06 s off
  at the median and the spread about twice that.

Used by the MCP server's generate_voice and the API's voice preview. numpy,
httpx and vosk are imported where they are used, so onboarding, which runs on
the host, can import this module for its address checks.
"""
from __future__ import annotations

import difflib
import json
import os
import re
import subprocess
import threading
from urllib.parse import urlsplit

from tubematic_core import voice_models as tvoice

# Every piece is decoded to this, the rate ElevenLabs recordings arrive at and
# the one generate_voice joins voices in.
RATE = 44100

# One request is one sentence, so this is the wait for a sentence: minutes on
# a CPU-only server, and a first request also loads the model.
SYNTH_TIMEOUT = 900
PROBE_TIMEOUT = 10

# Chatterbox makes at most about 40 s of audio per request and its demos cap
# the text at 300 characters. A longer sentence is cut at a comma.
MAX_CHUNK_CHARS = 280

# Silence between two pieces, in seconds. Each piece is trimmed to its speech
# first, so these are the whole pause a listener hears.
SENTENCE_GAP = 0.30
CLAUSE_GAP = 0.12
LEAD_IN = 0.05
TAIL_OUT = 0.12
# Kept each side of a piece's speech, so a soft first or last sound is not cut.
TRIM_PAD = 0.04

# Every piece is brought to one loudness: two requests for the same voice can
# differ by 6 dB (measured on Chatterbox Turbo).
TARGET_RMS = 0.10
PEAK_CEILING = 0.89

# Where the backend image keeps the recogniser's model (renderer/Dockerfile).
ALIGN_MODEL_ENV = "TUBEMATIC_SPEECH_ALIGN_MODEL"
ALIGN_MODEL_DIR = "/opt/tubematic/speech-align-model"

_SENTENCE_END_RE = re.compile(r"""[.!?…]["')\]]*$""")
# A full stop that ends no sentence: a title, or initials such as "U.S.".
# Cutting there would send the server "Dr." as a sentence of its own.
_ABBREVIATIONS = frozenset({"mr.", "mrs.", "ms.", "dr.", "prof.", "st.", "sr.", "jr.", "vs.",
                            "etc.", "no.", "mt.", "ft.", "approx.", "inc.", "ltd.", "co."})
_INITIALS_RE = re.compile(r"(?:[A-Za-z]\.)+")
_CLAUSE_END_RE = re.compile(r"""[,;:—–]["')\]]*$""")
# The characters generate_voice counts a word by (mcp/server.py's
# _WORD_BOUNDARY_CHARS). The words made here are checked against that count,
# so a no-break space must stay inside its word here too.
_WORD_BOUNDARY_RE = re.compile(r"[ \n\t]+")
_UNSENDABLE_RE = re.compile(r"[^\x20-\x7e]")
_BREAK_SECONDS_RE = re.compile(r"""time\s*=\s*["']\s*(\d+(?:\.\d+)?|\.\d+)s""")


class SpeechServerError(Exception):
    """A request to the speech server that did not return audio. `status` is
    the HTTP status, or None when the server was never reached."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


# ── The address ────────────────────────────────────────────────────────────────

def address_error(address) -> str | None:
    """Why `address` cannot be the speech server's address, or None.

    A user name or password in the address is refused: the address is shown on
    the dashboard and quoted in errors, and the key has its own field."""
    if not isinstance(address, str) or not address.strip():
        return "the speech server address is empty"
    example = "like http://192.168.1.20:8004"
    # What was typed is quoted back only once it is known to hold no
    # credential: these messages reach the dashboard and the logs.
    try:
        parts = urlsplit(address.strip())
        host, has_login = parts.hostname, bool(parts.username or parts.password)
    except ValueError:          # a malformed [IPv6] host
        return f"the speech server address is not a web address, {example}"
    if has_login or "@" in parts.netloc:
        return ("the speech server address must not hold a user name or password: "
                "put the key in the key field")
    if parts.query or parts.fragment:
        return "the speech server address must not hold a ? or # part"
    shown = f"{example} (got {address!r})"
    if re.search(r"\s", address.strip()):
        return f"the speech server address must not hold a space, {shown}"
    if parts.scheme not in ("http", "https") or not host:
        return ("the speech server address must start with http:// or https:// and name a "
                f"host, {shown}")
    try:
        parts.port          # urlsplit checks the port only when it is read
    except ValueError:
        return f"the speech server address has a port that is not a number, {shown}"
    return None


def base_url(address: str) -> str:
    """The address as requests use it: no trailing slash, ending in the API
    version. `http://host:8004`, `http://host:8004/v1` and a pasted
    `http://host:8004/v1/audio/speech` all name the same server."""
    url = address.strip().rstrip("/")
    for tail in ("/audio/speech", "/audio/voices", "/voices", "/models"):
        if url.endswith(tail):
            url = url[: -len(tail)]
    return url if re.search(r"/v\d+$", url) else url + "/v1"


def request_headers(key: str = "") -> dict:
    """The key travels as a header, never in the address: httpx quotes the
    address in its errors, and those reach the dashboard."""
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    return headers


def voices_from_listing(body) -> list[str]:
    """The voice names in a server's voice listing, whatever its shape.
    Community servers disagree: a list of names, or of objects, bare or under
    "voices" or "data"."""
    if isinstance(body, dict):
        body = next((body[k] for k in ("voices", "data") if isinstance(body.get(k), list)), [])
    names = []
    for item in body if isinstance(body, list) else []:
        if isinstance(item, dict):
            item = next((item[k] for k in ("voice_id", "id", "name", "filename")
                         if isinstance(item.get(k), str) and item[k].strip()), None)
        if isinstance(item, str) and item.strip() and item.strip() not in names:
            names.append(item.strip())
    return names


def _without_key(text: str, key: str) -> str:
    """A server's answer with the key taken out. The server's own words help
    ("voice not found"), and a server or a proxy in front of it may echo the
    request's headers in them: as sent, or escaped inside JSON. Taken out
    before the text is cut, so a key across the cut leaves no part behind."""
    if not key:
        return text
    # Python's own quoting too: an HTTP library reports the bytes it choked on
    # as a repr, which escapes a quote or a backslash in the key.
    forms = {key, json.dumps(key)[1:-1], json.dumps(key, ensure_ascii=False)[1:-1],
             repr(key)[1:-1], repr(key.encode("utf-8", "replace"))[2:-1],
             key.replace("\\", "\\\\").replace("'", "\\'").replace('"', '\\"')}
    for form in sorted(forms, key=len, reverse=True):
        text = text.replace(form, "[key]")
    return text


def synthesize(address: str, key: str, model: str, voice: str, text: str, *,
               timeout: float = SYNTH_TIMEOUT, client=None) -> bytes:
    """One piece of text spoken by the server, as the audio it returned.

    WAV is asked for because every server has it; whatever comes back is
    decoded by ffmpeg, so a server that ignores the field still works."""
    import httpx

    url = base_url(address) + "/audio/speech"
    payload = {"model": model, "input": text, "voice": voice, "response_format": "wav"}
    # A key that cannot be a header value fails inside the HTTP library, whose
    # error quotes the whole header. Refused here, in words that hold no key.
    if key and _UNSENDABLE_RE.search(key):
        raise SpeechServerError("the speech server key holds a character that cannot be sent "
                                "(a line break, a tab or a non-ASCII character): enter it again")
    try:
        if client is not None:
            resp = client.post(url, json=payload, headers=request_headers(key))
        else:
            with httpx.Client(timeout=timeout) as c:
                resp = c.post(url, json=payload, headers=request_headers(key))
    except Exception as e:
        raise SpeechServerError(f"the speech server at {base_url(address)} did not answer: "
                                + _without_key(f"{type(e).__name__}: {e}", key)[:300])
    if resp.status_code != 200:
        hint = ""
        if resp.status_code in (401, 403):
            hint = " The server refused the key."
        elif resp.status_code == 404:
            hint = " Check the address, the voice and the model."
        raise SpeechServerError(f"the speech server answered {resp.status_code}: "
                                f"{_without_key(resp.text, key)[:300]}{hint}", resp.status_code)
    if not resp.content:
        raise SpeechServerError("the speech server answered 200 with no audio", 200)
    return resp.content


# ── What is asked for ──────────────────────────────────────────────────────────

def plan_chunks(tts_text: str) -> list[tuple[str, object]]:
    """The requests and the silences a run of text becomes, in order:
    ("speech", text) is one request and ("silence", seconds) a pause between
    two of them.

    `tts_text` is the text as generate_voice builds it for a voice in respell
    mode: respellings applied, and of all markup only <break> tags left. A
    break is its own silence, on top of the pause after the sentence before."""
    out: list[tuple[str, object]] = []
    pos = 0
    for tag in tvoice.BREAK_TAG_RE.finditer(tts_text):
        _plan_text(tts_text[pos:tag.start()], out)
        secs = _BREAK_SECONDS_RE.search(tag.group(0))
        if secs:
            out.append(("silence", float(secs.group(1))))
        pos = tag.end()
    _plan_text(tts_text[pos:], out)
    # Pauses only between pieces: none before the first or after the last.
    while out and out[0][0] == "silence":
        out.pop(0)
    while out and out[-1][0] == "silence":
        out.pop()
    return out


def _ends_sentence(token: str) -> bool:
    if not _SENTENCE_END_RE.search(token):
        return False
    bare = token.strip("\"'()[]").lower()
    return bare not in _ABBREVIATIONS and not _INITIALS_RE.fullmatch(bare)


def _plan_text(text: str, out: list) -> None:
    current: list[str] = []

    def flush(gap: float | None) -> None:
        if current:
            out.append(("speech", " ".join(current)))
            current.clear()
            if gap:
                out.append(("silence", gap))

    for token in filter(None, _WORD_BOUNDARY_RE.split(text)):
        if current and len(" ".join(current)) + 1 + len(token) > MAX_CHUNK_CHARS:
            # Too long for one request: cut at the last comma, else right here.
            cut = max((i for i, t in enumerate(current) if _CLAUSE_END_RE.search(t)), default=None)
            tail = [] if cut is None else current[cut + 1:]
            if cut is not None:
                del current[cut + 1:]
            flush(CLAUSE_GAP)
            current.extend(tail)
        current.append(token)
        if _ends_sentence(token):
            flush(SENTENCE_GAP)
    # Text that stops without a full stop (a break follows, or the run ends
    # mid-sentence) gets the short pause.
    flush(CLAUSE_GAP)


# ── Audio ──────────────────────────────────────────────────────────────────────

def decode(ffmpeg: str, audio: bytes):
    """Any audio the server returned, as mono 16-bit samples at RATE."""
    import numpy as np

    out = subprocess.run([ffmpeg, "-v", "error", "-i", "pipe:0", "-ac", "1", "-ar", str(RATE),
                          "-f", "s16le", "pipe:1"],
                         input=audio, check=True, capture_output=True, timeout=300).stdout
    return np.frombuffer(out, dtype=np.int16)


def encode_mp3(ffmpeg: str, pcm) -> bytes:
    """Samples at RATE as the 128 kbps mono mp3 every voicing is kept as."""
    return subprocess.run([ffmpeg, "-v", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1",
                           "-i", "pipe:0", "-c:a", "libmp3lame", "-b:a", "128k", "-f", "mp3", "pipe:1"],
                          input=pcm.tobytes(), check=True, capture_output=True, timeout=300).stdout


def silence(seconds: float):
    import numpy as np

    return np.zeros(max(0, round(seconds * RATE)), dtype=np.int16)


def speech_span(pcm) -> tuple[int, int] | None:
    """The first and one-past-last sample of the speech in a piece, or None
    for a piece with no sound in it. Quiet is 35 dB under the piece's own loud
    level, read off 10 ms windows."""
    import numpy as np

    hop = RATE // 100
    n = len(pcm) // hop
    if n == 0:
        return None
    peaks = np.abs(pcm[: n * hop].astype(np.float32)).reshape(n, hop).max(axis=1) / 32768.0
    loud = float(np.percentile(peaks, 95))
    if loud < 0.003:
        return None
    heard = np.nonzero(peaks > loud * 10 ** (-35 / 20))[0]
    return int(heard[0]) * hop, min(len(pcm), (int(heard[-1]) + 1) * hop)


def trim_and_level(pcm) -> tuple[object, float] | None:
    """A piece cut to its speech (TRIM_PAD kept each side) and brought to
    TARGET_RMS, with the seconds cut from its start, or None for a silent one.
    The seconds are what a word time measured in the uncut piece moves by."""
    import numpy as np

    span = speech_span(pcm)
    if span is None:
        return None
    pad = round(TRIM_PAD * RATE)
    start, end = max(0, span[0] - pad), min(len(pcm), span[1] + pad)
    cut = pcm[start:end].astype(np.float32) / 32768.0
    rms = float(np.sqrt((cut ** 2).mean()))
    gain = TARGET_RMS / rms if rms > 0 else 1.0
    peak = float(np.abs(cut).max())
    if peak * gain > PEAK_CEILING:
        gain = PEAK_CEILING / peak
    return np.round(cut * gain * 32767.0).astype(np.int16), start / RATE


# ── Word times ─────────────────────────────────────────────────────────────────

_recogniser_lock = threading.Lock()
_recogniser_model: object = None        # the loaded model
_recogniser_tried = False


def _model():
    """The recogniser's model, loaded once, or None when this machine has
    none (the vosk package or the model folder is missing)."""
    global _recogniser_model, _recogniser_tried
    with _recogniser_lock:
        if not _recogniser_tried:
            _recogniser_tried = True
            path = os.environ.get(ALIGN_MODEL_ENV) or ALIGN_MODEL_DIR
            if os.path.isdir(path):
                try:
                    import vosk
                    vosk.SetLogLevel(-1)
                    _recogniser_model = vosk.Model(path)
                except Exception:
                    _recogniser_model = None
        return _recogniser_model


def recogniser_available() -> bool:
    return _model() is not None


def recognise(pcm) -> list[tuple[str, float, float]] | None:
    """The words heard in a piece, as (word, start, end) in seconds, or None
    when there is no recogniser. An empty list is a real answer: nothing was
    heard."""
    model = _model()
    if model is None:
        return None
    import vosk

    rec = vosk.KaldiRecognizer(model, RATE)
    rec.SetWords(True)
    rec.AcceptWaveform(pcm.tobytes())
    result = json.loads(rec.FinalResult()).get("result", [])
    return [(w["word"], float(w["start"]), float(w["end"])) for w in result]


def _bare(word: str) -> str:
    return re.sub(r"[^\w']", "", word.lower()).strip("'")


def _length(token: str) -> float:
    """How long a word takes to say, in rough letters: a digit is a whole
    word of its own ("7" is "seven"), and every word has a little onset."""
    return sum(3.5 if c.isdigit() else 1.0 for c in re.sub(r"[^\w]", "", token)) + 2.0


def place_words(tokens: list[str], heard, start: float, end: float) -> list[dict]:
    """A time for every token of one piece: [{word, start, end}] in seconds.

    `heard` is recognise's answer for the piece and [start, end] its speech.
    A token the recogniser heard takes the time it was heard at. A run of
    tokens it heard as the same number of other words takes those words'
    times, one for one: a name, or a spelling such as "metres". Everything
    else is spread by length between the timed words around it, so one
    misheard word never moves the rest. Every word comes back in order,
    inside [start, end], and never longer than its neighbours allow."""
    n = len(tokens)
    times: list[tuple[float, float] | None] = [None] * n
    if heard:
        sm = difflib.SequenceMatcher(a=[_bare(t) for t in tokens],
                                     b=[_bare(w) for w, _, _ in heard], autojunk=False)
        for tag, a0, a1, b0, b1 in sm.get_opcodes():
            if tag == "equal" or (tag == "replace" and a1 - a0 == b1 - b0):
                for k in range(a1 - a0):
                    times[a0 + k] = (heard[b0 + k][1], heard[b0 + k][2])
    # Keep the timed words in order and inside the piece, then fill the gaps.
    floor = start
    for i, t in enumerate(times):
        if t is None:
            continue
        s, e = max(floor, min(t[0], end)), max(floor, min(t[1], end))
        times[i] = (s, max(s, e))
        floor = times[i][1]
    i = 0
    while i < n:
        if times[i] is not None:
            i += 1
            continue
        j = i
        while j < n and times[j] is None:
            j += 1
        left = times[i - 1][1] if i else start
        right = times[j][0] if j < n else end
        lengths = [_length(t) for t in tokens[i:j]]
        total, at = sum(lengths), left
        for k, length in enumerate(lengths):
            span = (right - left) * length / total
            times[i + k] = (at, at + span)
            at += span
        i = j
    return [{"word": tok, "start": s, "end": e} for tok, (s, e) in zip(tokens, times)]


# ── A whole run ────────────────────────────────────────────────────────────────

def voice_text(ffmpeg: str, tts_text: str, speak) -> dict:
    """A run of text as one recording: {"pcm", "words", "duration", "aligned",
    "characters"}.

    `speak(text)` returns the server's audio for one piece (synthesize, bound
    to an address, key, model and voice); it raises SpeechServerError, which
    is passed on. `words` are [{word, start, end}] in seconds from the start
    of the run, one per whitespace-separated word of tts_text outside its
    <break> tags. `aligned` is the share of them the recogniser timed, None
    with no recogniser."""
    import numpy as np

    parts, words, at = [silence(LEAD_IN)], [], LEAD_IN
    timed = total = characters = 0
    aligned = recogniser_available()
    for kind, value in plan_chunks(tts_text):
        if kind == "silence":
            parts.append(silence(value))
            at += len(parts[-1]) / RATE
            continue
        characters += len(value)
        pcm = decode(ffmpeg, speak(value))
        cut = trim_and_level(pcm)
        if cut is None:
            raise SpeechServerError(f"the speech server returned silence for {value[:80]!r}", 200)
        speech, cut_from = cut
        seconds = len(speech) / RATE
        heard = recognise(pcm) if aligned else None
        tokens = value.split(" ")
        if heard:
            heard = [(w, s - cut_from, e - cut_from) for w, s, e in heard]
            matched = difflib.SequenceMatcher(a=[_bare(t) for t in tokens],
                                              b=[_bare(w) for w, _, _ in heard], autojunk=False)
            timed += sum(b.size for b in matched.get_matching_blocks())
        total += len(tokens)
        for w in place_words(tokens, heard, min(TRIM_PAD, seconds), max(0.0, seconds - TRIM_PAD)):
            words.append({"word": w["word"], "start": at + w["start"], "end": at + w["end"]})
        parts.append(speech)
        at += seconds
    if not words:
        raise SpeechServerError("there is no text to speak", None)
    parts.append(silence(TAIL_OUT))
    pcm = np.concatenate(parts)
    # The words cover the recording, as an ElevenLabs alignment's do: the
    # recogniser can time the first word late or the last one early (a breath,
    # room noise in a cloned voice), and validate_job allows five frames
    # between each end of the audio and the script's first and last segment.
    words[0]["start"] = 0.0
    words[-1]["end"] = len(pcm) / RATE
    return {"pcm": pcm, "words": words, "duration": len(pcm) / RATE,
            "aligned": (timed / total if total else 0.0) if aligned else None,
            "characters": characters}
