"""tubematic_core.voice_models (TMDEV-121): the model follows the voice.

The checks here decide whether a human may switch a scripted video to another
voice. Too strict blocks approvals for no reason; too loose voices a script
whose pronunciation markup the new model reads aloud or silently drops — and
both a refusal and a silent drop land on a paid voicing. The negative
controls (a compatible switch, a script with no markup) matter as much as the
refusals.
"""
import pathlib
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from tubematic_core import voice_models as vm  # noqa: E402


def _segs(*voices):
    return [{"voice": v, "visual": ""} for v in voices]


@pytest.mark.parametrize("model,mode", [
    ("eleven_multilingual_v2", "respell"),
    ("eleven_v3", "ipa"),
    ("eleven_v4", "ipa"),
    ("eleven_turbo_v2", "phoneme"),
    ("eleven_flash_v2", "phoneme"),
    ("eleven_flash_v2_5", "respell"),
    ("eleven_turbo_v2_5", "respell"),
])
def test_pronunciation_mode_follows_the_model(model, mode):
    assert vm.pronunciation_mode_for_model(model) == mode


def test_the_retired_model_is_not_offered():
    assert "eleven_english_v1" not in vm.DICTIONARY_COMPATIBLE_MODELS


def test_break_tags_work_everywhere_but_v3_and_v4():
    assert vm.BREAK_TAG_COMPATIBLE_MODELS == (
        vm.DICTIONARY_COMPATIBLE_MODELS - {"eleven_v3", "eleven_v4"})


def test_v4_takes_exactly_the_v3_rules():
    """Probed live (TMDEV-172): v4 aligns "/ipa/" and [pause] exactly as v3
    does and takes no SSML, so it sits in every set v3 is in and none it isn't."""
    for models in (vm.IPA_COMPATIBLE_MODELS, vm.V3_PAUSE_MODELS, vm.PHONEME_COMPATIBLE_MODELS,
                   vm.BREAK_TAG_COMPATIBLE_MODELS, vm.DICTIONARY_COMPATIBLE_MODELS):
        assert ("eleven_v4" in models) == ("eleven_v3" in models)


# ── markup_conflict ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("model", sorted(vm.DICTIONARY_COMPATIBLE_MODELS))
def test_a_script_with_no_markup_fits_every_model(model):
    segs = _segs("Plain words only.", "Another sentence here.")
    assert vm.markup_conflict(segs, "", model) is None


def test_ipa_needs_v3_or_v4():
    segs = _segs('Say <ipa ph="ˈmædɪsən">Madison</ipa> now.')
    assert vm.markup_conflict(segs, "", "eleven_v3") is None
    assert vm.markup_conflict(segs, "", "eleven_v4") is None
    err = vm.markup_conflict(segs, "", "eleven_multilingual_v2", voice_label="Rachel")
    assert err and "<ipa>" in err and "Rachel" in err and "eleven_multilingual_v2" in err


def test_bracketed_pauses_need_v3_or_v4():
    segs = _segs("First. [long pause] Second.")
    assert vm.markup_conflict(segs, "", "eleven_v3") is None
    assert vm.markup_conflict(segs, "", "eleven_v4") is None
    assert "[pause]" in vm.markup_conflict(segs, "", "eleven_flash_v2_5")


def test_audio_tags_need_v3_or_v4():
    """Probed live (TMDEV-269): every v2 model reads a tag aloud ("Curious,
    nobody knew..."), so a script that carries one cannot move to such a voice."""
    segs = _segs("First. [curious] Second?")
    assert vm.markup_conflict(segs, "", "eleven_v3") is None
    assert vm.markup_conflict(segs, "", "eleven_v4") is None
    for model in sorted(vm.BREAK_TAG_COMPATIBLE_MODELS):
        err = vm.markup_conflict(segs, "", model, voice_label="Rachel")
        assert err and "[curious]" in err and "Rachel" in err and "read" in err


def test_the_audio_tag_pattern_matches_its_own_tags_and_nothing_else():
    """The list is what was tested, written as tested: lower case, no padding.
    Anything else in brackets stays a stage direction for the script check."""
    for tag in vm.AUDIO_TAGS:
        assert vm.AUDIO_TAG_RE.fullmatch(f"[{tag}]"), tag
    for other in ("[Show Card]", "[Curious]", "[ curious ]", "[angry]", "[curious, excited]",
                  "[pause]", "[whisper]", "curious"):
        assert not vm.AUDIO_TAG_RE.search(other), other
    assert not set(vm.AUDIO_TAGS) & {"pause", "short pause", "long pause"}


# A video's worth of narration: over vm.TAG_COUNT_MIN_WORDS words.
_NARRATION = ("Your phone checks the nearest tower every few seconds and almost nobody knows why. "
              "It is asking one question over and over, which tower is closest right now. "
              "When a closer one answers, the call moves across without a click. "
              "That handover is why a call survives a train ride, and why it drops in a tunnel, "
              "where no tower can answer at all.")
_V4 = {"name": "Bill", "voice_id": "b1", "model_id": "eleven_v4"}
_V2 = {"name": "Rachel", "voice_id": "r1", "model_id": "eleven_multilingual_v2"}


def test_a_v4_script_with_too_few_audio_tags_gets_a_warning():
    """In a live test the agent wrote one tag or none in six scripts of six,
    though its skill asked for three to five. The write says so."""
    assert len(_NARRATION.split()) >= vm.TAG_COUNT_MIN_WORDS
    for voice in (_NARRATION, "[curious] " + _NARRATION, "[curious] " + _NARRATION + " [sighs] Gone."):
        warn = vm.tag_warnings(_segs(voice), _V4, [_V4])
        assert [w["id"] for w in warn] == ["few_voice_tags"], voice[:30]
    message = vm.tag_warnings(_segs("[curious] " + _NARRATION), _V4, [_V4])[0]["message"]
    assert "1 audio tag" in message and "[surprised]" in message


def test_three_audio_tags_or_another_model_or_a_short_text_gets_no_warning():
    three = _NARRATION.replace("It is", "[curious] It is").replace("When a", "[surprised] When a") \
        .replace("That handover", "[thoughtful] That handover")
    assert len(vm.AUDIO_TAG_RE.findall(three)) == vm.TAGS_MIN
    assert vm.tag_warnings(_segs(three), _V4, [_V4]) == []
    # Only eleven_v4 acts on every tag: eleven_v3 hears four of them, the others read them aloud.
    for model in sorted(vm.DICTIONARY_COMPATIBLE_MODELS - {vm.TAG_COUNT_MODEL}):
        other = {"name": "Other", "voice_id": "o1", "model_id": model}
        assert vm.tag_warnings(_segs(_NARRATION), other, [other]) == [], model
    # Too short to be a video's narration, and a video whose voice is not resolved.
    assert vm.tag_warnings(_segs("Your phone checks the nearest tower."), _V4, [_V4]) == []
    assert vm.tag_warnings(_segs(_NARRATION), None, [_V4]) == []
    assert vm.tag_warnings(None, _V4, [_V4]) == []
    # A pause tag is no audio tag, and markup is no word.
    assert vm.tag_warnings(_segs("[pause] " + three.replace("[curious] ", "")), _V4, [_V4])


def test_audio_tags_are_counted_on_the_segments_an_eleven_v4_voice_speaks():
    """A segment with its own voice is counted by that voice's model."""
    own_v2 = [{"voice": _NARRATION, "voice_id": "r1"}]
    assert vm.tag_warnings(own_v2, _V4, [_V4, _V2]) == []
    own_v4 = [{"voice": _NARRATION, "voice_id": "b1"}, {"voice": "And a reply.", "voice_id": ""}]
    assert vm.tag_warnings(own_v4, _V2, [_V4, _V2])
    left_roster = [{"voice": _NARRATION, "voice_id": "gone"}]
    assert vm.tag_warnings(left_roster, _V4, [_V4]) == []


def test_break_tags_are_refused_on_v3_and_v4_only():
    segs = _segs('First. <break time="0.6s" /> Second.')
    assert vm.markup_conflict(segs, "", "eleven_multilingual_v2") is None
    assert "<break/>" in vm.markup_conflict(segs, "", "eleven_v3")
    assert "<break/>" in vm.markup_conflict(segs, "", "eleven_v4")


def test_phoneme_tags_conflict_with_any_model_that_cannot_honour_them():
    """No current-model exemption: when a voice's model is edited in Settings,
    the model the script was written for is gone, and the edited one is both
    "current" and "target" — an exemption keyed on it would wave the switch
    through and generate_voice would strip the tags on a paid request."""
    segs = _segs('Say <phoneme alphabet="ipa" ph="x">word</phoneme>.')
    assert "<phoneme>" in vm.markup_conflict(segs, "", "eleven_v3")
    assert "<phoneme>" in vm.markup_conflict(segs, "", "eleven_v4")
    assert "<phoneme>" in vm.markup_conflict(segs, "", "eleven_multilingual_v2")
    assert vm.markup_conflict(segs, "", "eleven_turbo_v2") is None
    assert vm.markup_conflict(segs, "", "eleven_flash_v2") is None


def test_phoneme_model_error_is_the_write_time_check():
    text = 'Say <phoneme alphabet="ipa" ph="x">word</phoneme>.'
    assert vm.phoneme_model_error(text, "eleven_flash_v2") is None
    assert "Rachel" in vm.phoneme_model_error(text, "eleven_multilingual_v2", "Rachel")
    assert vm.phoneme_model_error("plain", "eleven_multilingual_v2") is None


def test_a_legacy_flat_script_counts_only_ipa():
    # generate_voice's flat path strips pause markup itself, so it can never
    # reach ElevenLabs there and must not block a switch.
    assert vm.markup_conflict(None, 'A <break time="1s" /> B [pause] C', "eleven_v3") is None
    assert vm.markup_conflict(None, 'A <ipa ph="x">B</ipa>', "eleven_multilingual_v2")


def test_an_unscripted_video_never_conflicts():
    assert vm.markup_conflict(None, "", "eleven_v3") is None
    assert vm.markup_conflict([], "", "eleven_multilingual_v2") is None


# ── resolve_voice ────────────────────────────────────────────────────────────

ROSTER = [
    {"name": "Rachel", "voice_id": "r1", "model_id": "eleven_multilingual_v2"},
    {"name": "Adam", "voice_id": "a1", "model_id": "eleven_v3"},
]


def test_the_videos_own_voice_wins():
    v = vm.resolve_voice("a1", "r1", ROSTER)
    assert v["voice_id"] == "a1" and v["model_id"] == "eleven_v3" and v["source"] == "video"


def test_an_empty_video_voice_falls_back_to_the_install_default():
    v = vm.resolve_voice("", "r1", ROSTER)
    assert v["voice_id"] == "r1" and v["source"] == "install"


def test_a_video_voice_that_left_the_roster_does_not_fall_back():
    # Spending against a voice nobody chose is worse than an error.
    assert vm.resolve_voice("gone", "r1", ROSTER) is None


def test_an_install_default_off_the_roster_is_no_default():
    assert vm.resolve_voice("", "gone", ROSTER) is None
    assert vm.resolve_voice("", "", ROSTER) is None


# ── DEFAULT_VOICES (TMDEV-172) ───────────────────────────────────────────────

def test_the_default_voices_are_bill_then_adam():
    assert [(v["name"], v["voice_id"], v["model_id"]) for v in vm.DEFAULT_VOICES] == [
        ("Bill", "iiidtqDt9FBdT1vfBluA", "eleven_v4"),
        ("Adam", "bfGb7JTLUnZebZRiFYyq", "eleven_v3"),
    ]
    assert vm.DEFAULT_VOICE_ID == "iiidtqDt9FBdT1vfBluA"


def test_every_default_voice_is_on_an_offered_model():
    """A roster entry on a model outside the catalog makes every reader drop
    the WHOLE roster, so a bad default would leave a fresh install with none."""
    for v in vm.DEFAULT_VOICES:
        assert set(v) == {"name", "voice_id", "model_id"}
        assert v["model_id"] in vm.DICTIONARY_COMPATIBLE_MODELS


# ── Voices on the install's own speech server (TMDEV-271) ──────────────────────

@pytest.mark.parametrize("model", ["chatterbox", "chatterbox-turbo", "tts-1", "kokoro",
                                   "hexgrad/Kokoro-82M", "gpt-4o-mini-tts", "model:v2"])
def test_any_other_model_name_is_a_speech_server_model(model):
    assert vm.is_server_model(model)
    assert vm.roster_entry_error({"name": "Emily", "voice_id": "Emily.wav", "model_id": model}) is None


@pytest.mark.parametrize("model", [
    "eleven_v4",          # an ElevenLabs model is never the server's
    "eleven_v33",         # a mistyped ElevenLabs model must stay an error
    "eleven_english_v1",  # the retired one too
    "", " chatterbox", "chatter box", "x" * 65, "-leading", None, 7, ["chatterbox"],
])
def test_what_is_not_a_speech_server_model(model):
    assert not vm.is_server_model(model)


@pytest.mark.parametrize("model", ["eleven_v33", "eleven_english_v1", "", "chatter box", ["x"]])
def test_a_roster_entry_with_a_bad_model_is_still_refused(model):
    err = vm.roster_entry_error({"name": "X", "voice_id": "x", "model_id": model})
    assert err and "speech server" in err


def test_a_speech_server_voice_takes_respellings_breaks_and_nothing_else():
    """Its markup is whatever Tubematic can do itself: the lexicon and
    <respell> are text substitution, and generate_voice puts a <break>'s
    silence in between the sentences it asks for. The rest would be read
    aloud by a model that has never heard of it."""
    model = "chatterbox"
    assert vm.pronunciation_mode_for_model(model) == "respell"
    assert vm.markup_conflict(_segs('Wait. <break time="0.6s" /> Then go.'), "", model) is None
    assert vm.markup_conflict(_segs('The <respell as="Vaygar">Vhagar</respell> flew.'), "", model) is None
    assert "[pause]" in vm.markup_conflict(_segs("Wait. [pause] Then go."), "", model)
    assert "<ipa>" in vm.markup_conflict(_segs('The <ipa ph="təˈmɑːtoʊ">tomato</ipa>.'), "", model)
    assert "<phoneme>" in vm.markup_conflict(
        _segs('<phoneme alphabet="cmu-arpabet" ph="M AE1">Mad</phoneme> world.'), "", model)
    # An ElevenLabs audio tag would be read aloud, or sent to a model with
    # tags of its own that mean something else.
    assert "[curious]" in vm.markup_conflict(_segs("[curious] How deep does it go?"), "", model)


@pytest.mark.parametrize("voice_id", [".", "..", "...", ". ."])
def test_a_voice_id_of_only_dots_is_refused(voice_id):
    """The id is a segment of the preview route's address, and a browser
    resolves "." and ".." before the request is made."""
    for model in ("chatterbox", "eleven_v4"):
        assert "only dots" in vm.roster_entry_error({"name": "X", "voice_id": voice_id, "model_id": model})
    assert vm.roster_entry_error({"name": "X", "voice_id": "Emily.wav", "model_id": "chatterbox"}) is None


def test_a_speech_server_voice_is_stretched_to_its_speed():
    """The server is asked for nothing: an OpenAI-style `speed` means something
    different on every server, so the recording is stretched, as on eleven_v4."""
    assert vm.speed_plan(1.15, "chatterbox") == (1.0, 1.15)
    assert vm.roster_entry_error({"name": "Emily", "voice_id": "Emily.wav",
                                  "model_id": "chatterbox", "speed": 1.1}) is None


def test_an_elevenlabs_break_model_still_refuses_what_it_did():
    """The speech-server exemption must not loosen the ElevenLabs rules."""
    assert vm.pause_model_error('a <break time="0.6s" /> b', "eleven_v4")
    assert vm.pause_model_error("a [pause] b", "eleven_multilingual_v2")
