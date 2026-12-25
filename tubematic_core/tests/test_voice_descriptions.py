"""tubematic_core.voice_models (TMDEV-268): a description on a roster voice, and
who picks a video's voice.

A description is what a person wrote about a voice ("deep, slow, for horror
stories"); the agent picks a video's voice and each character's voice by it.
Like a speed, it is stored only when it says something, so a roster nobody
described keeps the exact shape older versions read (their readers drop a
roster with a key they do not know).

The agent picks a video's voice only while nobody has chosen one AND the roster
gives it something to choose by. The negative controls matter most here: a
video whose voice a person or a domain chose must never be re-cast, and an
install with no descriptions must keep getting its install default.
"""
import pathlib
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from tubematic_core import voice_models as vm  # noqa: E402

BILL = {"name": "Bill", "voice_id": "bill", "model_id": "eleven_v4"}
ADAM = {"name": "Adam", "voice_id": "adam", "model_id": "eleven_v3"}


def test_a_description_is_an_optional_roster_key():
    assert vm.roster_entry_error({**BILL, "description": "Deep and slow, for horror stories."}) is None
    assert vm.roster_entry_error(BILL) is None


def test_a_description_and_a_speed_can_sit_on_one_voice():
    assert vm.roster_entry_error({**BILL, "speed": 1.1, "description": "Fast explainer."}) is None


@pytest.mark.parametrize("description", [7, None, ["calm"], {"a": 1}, True])
def test_a_description_that_is_not_text_is_refused(description):
    assert "description must be text" in vm.roster_entry_error({**BILL, "description": description})


def test_a_description_past_the_limit_is_refused_and_one_at_it_is_not():
    at_limit = "x" * vm.DESCRIPTION_MAX_LEN
    assert vm.roster_entry_error({**BILL, "description": at_limit}) is None
    err = vm.roster_entry_error({**BILL, "description": at_limit + "x"})
    assert "Bill" in err and str(vm.DESCRIPTION_MAX_LEN) in err


def test_the_limit_counts_the_text_as_stored():
    """Padding is not content: a description is stored on one line with single
    spaces, so that is what is measured."""
    padded = "  " + "x" * vm.DESCRIPTION_MAX_LEN + " \n "
    assert vm.roster_entry_error({**BILL, "description": padded}) is None


def test_a_bad_speed_is_still_refused_beside_a_description():
    assert "speed" in vm.roster_entry_error({**BILL, "speed": 3, "description": "ok"})


def test_an_unknown_key_is_still_refused():
    assert vm.roster_entry_error({**BILL, "gender": "male"}) is not None


def test_a_blank_description_is_never_stored():
    """What keeps a rollback safe: a roster nobody described must not gain a
    key an older reader does not know."""
    assert vm.normalize_roster_entry({**BILL, "description": "  \n "}) == BILL
    assert vm.normalize_roster_entry({**BILL, "description": ""}) == BILL
    assert vm.normalize_roster_entry(BILL) == BILL


def test_a_description_is_stored_on_one_line():
    stored = vm.normalize_roster_entry({**BILL, "description": "  Deep,\n slow.\tHorror  stories. "})
    assert stored == {**BILL, "description": "Deep, slow. Horror stories."}


def test_normalizing_keeps_a_speed_beside_a_description():
    stored = vm.normalize_roster_entry({**BILL, "speed": 1.15, "description": "Quick."})
    assert stored == {**BILL, "speed": 1.15, "description": "Quick."}


# ── who picks the video's voice ──────────────────────────────────────────────

DESCRIBED = [BILL, {**ADAM, "description": "Young and bright, for upbeat explainers."}]


def test_the_agent_picks_when_nobody_chose_and_a_voice_is_described():
    assert vm.agent_picks_voice("", DESCRIBED) is True


def test_a_voice_already_on_the_video_is_never_the_agents_to_pick():
    """A person's pick, a domain's voice and the voice a script was written
    for all live in the video's own voice_id."""
    assert vm.agent_picks_voice("bill", DESCRIBED) is False
    assert vm.agent_picks_voice("adam", DESCRIBED) is False


def test_without_a_description_the_install_default_stays():
    assert vm.agent_picks_voice("", [BILL, ADAM]) is False
    assert vm.agent_picks_voice("", [BILL, {**ADAM, "description": "   "}]) is False


def test_a_scripted_video_is_never_picked_again():
    """A script is written for one voice's model. A scripted video with an
    empty voice_id (cleared by hand, or from before scripts recorded their
    voice) keeps the install default; a re-pick would have the next revision
    rewrite the script for another model."""
    assert vm.agent_picks_voice("", DESCRIBED, scripted=True) is False
    assert vm.agent_picks_voice("", DESCRIBED, scripted=False) is True


def test_one_voice_is_no_choice():
    assert vm.agent_picks_voice("", [{**BILL, "description": "The only voice."}]) is False
    assert vm.agent_picks_voice("", []) is False
