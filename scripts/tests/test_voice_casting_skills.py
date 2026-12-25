"""The agent picks voices from their descriptions (TMDEV-268).

Settings tells the person that the agent chooses a video's voice, and each
character's, by what a voice's description says. That is only true while the
skills read the description from where the tools put it and follow the same
limits the tools and the dashboard assume:

- the agent picks the VIDEO's voice only when get_video's voice_pick is
  "agent". A voice a person or a domain chose is never re-cast, which is also
  what the dashboard's "Agent picks" option promises;
- the pick travels with the script in one update_video call, because a script
  is checked against the model of the voice it is written for;
- a dialogue gives each speaker one voice on every line, with no cap of one
  extra voice (the cap is what kept a two-character skit in a single voice).

This file keeps the skills, the tool docstrings and the dashboard's wording
from drifting apart.
"""
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKILLS = REPO / "agent_files" / "skills"


def _flat(text: str) -> str:
    """The text with its line breaks folded, so a phrase can span two lines."""
    return " ".join(text.split())


def _skill(name: str) -> str:
    return _flat((SKILLS / name / "SKILL.md").read_text(encoding="utf-8"))


WRITER = "tubematic-script-writing-skill"


def test_the_writer_decides_the_voices_before_it_drafts():
    text = (SKILLS / WRITER / "SKILL.md").read_text(encoding="utf-8")
    assert text.index("## Step 1b — The voices") < text.index("## Step 2 — Who decides what")
    flat = _flat(text)
    assert "Read `voice_pick` from the `get_video` result and each voice's `description`" in flat
    assert "the markup you may write follows the model of the voice that speaks it" in flat


def test_the_writer_picks_the_video_voice_only_when_the_tool_says_so():
    text = _skill(WRITER)
    assert "`voice_pick` is `\"agent\"`: nobody chose this video's voice, so you choose it now." in text
    # "set", and an older tool server with no voice_pick, both mean hands off.
    assert ("`voice_pick` is `\"set\"`, or `get_video` has no `voice_pick` (an older tool server): "
            "the voice is decided") in text
    assert "Write for `get_video`'s `voice` and never pass `voice_id`." in text


def test_the_writer_keeps_the_default_when_no_description_fits():
    text = _skill(WRITER)
    assert "When no description fits this video clearly better than the others, keep the install default" in text
    assert "Never rotate voices for variety." in text
    assert "A description that limits a voice" in text


def test_the_pick_travels_with_the_script_in_one_call():
    text = _skill(WRITER)
    assert "pass its `voice_id` in the Step 10 call, in the same call as the script" in text
    assert "`voice_id=<your pick>` only when Step 1b had you pick a voice other than" in text


def test_a_dialogue_gives_each_speaker_one_voice():
    text = _skill(WRITER)
    assert "A script with one speaker has one voice. Never add a second voice for variety." in text
    assert "Every other speaker gets one voice from `elevenlabs_voices`, chosen by description" in text
    assert "A speaker keeps the same voice on every line." in text
    assert "A segment has one speaker." in text
    # The old limit, which kept every skit in one voice plus at most one more.
    assert "at most one voice besides" not in text


def test_a_styles_one_narrator_line_does_not_stop_the_casting():
    """A style package written before voices per speaker existed may say one
    narrator reads every character; the writer still casts when it can."""
    text = _skill(WRITER)
    assert ("A voice per speaker replaces a line in `style.script` that says one narrator reads "
            "every character, unless the list has no second voice.") in text


def test_the_writer_reports_the_voices_it_chose():
    text = _skill(WRITER)
    assert "When you picked the video's voice, name it and say in one clause why." in text
    assert "list who speaks in which voice" in text


def test_the_tools_say_what_the_skill_reads():
    server = _flat((REPO / "mcp" / "server.py").read_text(encoding="utf-8"))
    assert 'voice_pick says who picks the video\'s voice: "agent" when nobody chose one' in server
    assert "and description on a voice that has one" in server
    assert "A script may use as many roster voices as it has speakers" in server


def test_both_copies_of_the_submit_command_show_descriptions():
    for agent in ("claude", "opencode"):
        text = _flat((REPO / "agent_files" / agent / "commands"
                      / "tubematic-submit-new-job.md").read_text(encoding="utf-8"))
        assert "where a voice has one, its description" in text
        assert 'also offer "let the agent pick": leave voice_id blank' in text


def test_the_operator_shows_descriptions_when_a_person_picks_a_voice():
    assert "list the names with their models and descriptions" in _skill("tubematic-operator")


def test_the_operators_script_write_carries_the_voices_the_writer_chose():
    """The operator spells out the update_video call that stores a script. If
    that shape left the voices out, an agent following it would drop the pick
    and every speaker's voice."""
    text = _skill("tubematic-operator")
    assert "plus `voice_id=<the skill's pick>` in this same call when the skill picked the video's voice" in text
    assert "a segment's `voice_id` is the voice of the speaker the skill cast for that line" in text


def test_the_dashboard_and_the_core_agree_on_when_the_agent_picks():
    """Two copies of one rule: a second voice and at least one description."""
    core = (REPO / "tubematic_core" / "voice_models.py").read_text(encoding="utf-8")
    lib = (REPO / "dashboard" / "lib" / "voices.ts").read_text(encoding="utf-8")
    assert "len(roster) >= 2" in core and "any(voice_description(v) for v in roster)" in core
    assert "voices.length >= 2" in lib and 'voices.some((v) => (v.description ?? "").trim() !== "")' in lib
    settings = (REPO / "dashboard" / "app" / "settings" / "page.tsx").read_text(encoding="utf-8")
    assert "const VOICE_DESCRIPTION_MAX_LEN = 300;" in settings
    assert "DESCRIPTION_MAX_LEN = 300" in core
