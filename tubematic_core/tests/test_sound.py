"""Sound effects (TMDEV-261): the cue model every style shares (tubematic_core/sound.py).

What these guard:
- The owner approved the sounds BY EAR, on the TMDEV-247 spike's hand-made cue sheets
  (fixtures/sound/spike-cues.json). The packs' `sound` blocks must reproduce them; the few
  deviations the general rules cause are listed here, so a new one is a decision, not a drift.
- An event's offset is where the sound lands inside the component's own animation, so it must
  stay inside that animation's length (the component's TIMING): a shortened animation would
  otherwise leave the sound playing after the motion.
- Every built-in event path must reach something in the style's own example config, so a typo
  in a prop path (which yields no cue, not an error) cannot ship.
- A `sound` block is checked by the one pack checker that built-in packs, external packages, the
  gallery scan and the create-style skill all use: bank ids only, levels owned by the role.
"""
import json
import pathlib
import re
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from tubematic_core import sound  # noqa: E402
from tubematic_core import visual_styles as tvs  # noqa: E402

FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures" / "sound"
SPIKE = json.loads((FIXTURES / "spike-cues.json").read_text())

# The owner raised every level 6 dB over the spike's "medium" sheets after hearing the finished mix (2026-11-20).
# The sheets stay as approved; this is the one offset between them and ROLES.
ABOVE_SPIKE = 6

# Where the general rules part from the spike's hand-made sheets (frame, id, level on the sheet's scale).
DEVIATIONS = {
    # a bubble 3 frames after a louder threat, and the glitch tail under the payoff punch: the spacing rule
    "night_signal": ({(1211, "pro_pop/tink", -12), (1354, "pro_glitch/sparse", -14)}, set()),
    # a plain cut loses to a pop on the same motion (the spike dropped the pop by hand); the ending chime
    # moved from the last drop to the last spoken word, which these timeline-free checks leave out
    "paper_diorama": ({(240, "fit/land.light/fingertip_book", -14), (749, "fit/land.light/fingertip_book", -14),
                       (1435, "mallet/marimba", -9)},
                      {(243, "knock/wood", -10), (752, "knock/wood", -10)}),
    # the insert's wipe runs over the 12 frames before its window and the 12 after it (transitions.ts): the
    # spike put both sounds inside the window, 12 frames late going in and 12 early going out (review round 1)
    "hi_mum": ({(560, "swipe/glide", -9), (755, "swipe/flick", -13)},
               {(548, "swipe/glide", -9), (767, "swipe/flick", -13)}),
}


def _cues(name, style, timeline=None):
    config = json.loads((FIXTURES / f"{name}.json").read_text())
    return sound.cues(config, timeline or {}, tvs.pack(style) if style else None, tvs.pack)


@pytest.mark.parametrize("name,style", [("night_signal", "night_signal"), ("paper_diorama", "paper_diorama"),
                                        ("hi_mum", None)])
def test_the_packs_reproduce_the_approved_spike_cue_sheets(name, style):
    ours = {(c["frame"], c["id"], c["level_db"] - ABOVE_SPIKE) for c in _cues(name, style)}
    spike = {tuple(c) for c in SPIKE[name]}
    missing, extra = DEVIATIONS[name]
    assert spike - ours == missing
    assert ours - spike == extra


def test_the_ending_lands_on_the_last_spoken_word_and_a_palette_can_silence_it():
    words = {"words": [{"word": "a", "startFrame": 10, "endFrame": 20}, {"word": "end", "startFrame": 1400,
                                                                     "endFrame": 1430}]}
    pd = [c for c in _cues("paper_diorama", "paper_diorama", words) if c["role"] == "ending"]
    assert [(c["frame"], c["id"], c["pitch"], c["level_db"]) for c in pd] == [(1430, "mallet/marimba", "G4", -3)]
    assert not [c for c in _cues("night_signal", "night_signal", words) if c["role"] == "ending"]


def _timing_ts(rel: str) -> dict:
    src = (REPO_ROOT / rel).read_text()
    body = re.sub(r"//.*", "", re.search(r"export const TIMING = \{(.*?)\}", src, re.S).group(1))
    return {k: float(v) for k, v in re.findall(r"(\w+):\s*([\d.]+)", body)}


TIMINGS = {
    "night_signal": (json.loads((REPO_ROOT / "mcp/tests/fixtures/night_signal_contract.json").read_text())
                     ["constants"]["TIMING"],
                     {"pop_in": "pop", "step": "step", "connector": "connector", "bubble": "pop", "check": "mark",
                      "cross": "mark", "payoff_hit": "slashFrames", "threat": "redden", "glitch_cut": "tearAfter"}),
    "paper_diorama": (_timing_ts("renderer/remotion/src/scenes/installed/paperDiorama/contract.ts"),
                      {"pop_in": "pop", "slide": "slide", "drop": "drop", "stamp": "stamp", "ring": "ring",
                       "route": "route", "label": "label", "zoom": "zoomIn", "move": "move", "tear": "tear",
                       "exit": "exit", "swap": "swap", "cut": "snap"}),
    "format_packs": (json.loads((REPO_ROOT / "mcp/tests/fixtures/format_packs_contract.json").read_text())["timing"],
                     {"message_in": "bubbleIn", "message_sent": "bubbleIn", "mark": "mark", "pop_in": "optionIn",
                      "check": "lock"}),
}


@pytest.mark.parametrize("style", sorted(TIMINGS))
def test_every_event_offset_stays_inside_its_animation(style):
    timing, key_of = TIMINGS[style]
    for ev in tvs.pack(style)["sound"]["events"]:
        assert ev["role"] in key_of, f"{style}: map {ev['role']} to the TIMING entry of its animation"
        assert 0 <= ev.get("offset", 0) <= timing[key_of[ev["role"]]], (style, ev)


def _example_configs(style: str) -> list[dict]:
    skill = REPO_ROOT / "agent_files" / "skills" / tvs.pack(style)["authoring_skill"] / "reference"
    found = []
    for f in sorted(skill.glob("example*.json")):
        d = json.loads(f.read_text())
        found += [d["insert"]] if "insert" in d else d.get("scenes", [])
    fixture = FIXTURES / f"{style}.json"
    if fixture.exists():
        found += json.loads(fixture.read_text())["scenes"]
    return [s for s in found if isinstance(s.get("props"), dict)]


@pytest.mark.parametrize("style", sorted(s for s, p in tvs.PACKS.items() if "sound" in p))
def test_every_built_in_event_path_reaches_its_frame_field_in_an_example(style):
    scenes = _example_configs(style)
    assert scenes, f"{style} has no example config to check its sound block against"
    for ev in tvs.pack(style)["sound"]["events"]:
        reached = [el for s in scenes for el in sound._walk(s["props"], ev["path"].split("."), [sound.MAX_VISITS])]
        assert reached, f"{style}: {ev['path']} reaches nothing in the examples"
        if "frame" in ev:
            assert any(isinstance(el, dict) and ev["frame"] in el for el in reached), \
                f"{style}: no {ev['path']} in the examples has {ev['frame']}"


def _bad(block):
    with pytest.raises(ValueError) as e:
        sound.check_sound(block, lambda msg: (_ for _ in ()).throw(ValueError(msg)))
    return str(e.value)


@pytest.mark.parametrize("block,needle", [
    ({"events": [{"path": "card.lines[]", "role": "kaboom"}]}, "role must be one of"),
    ({"events": [{"path": "card..lines", "role": "pop_in"}]}, "path must be prop keys"),
    ({"events": [{"path": "card", "role": "pop_in", "offset": 500}]}, "offset must be"),
    ({"events": [{"path": "card", "role": "pop_in", "when": {"kind": {"a": 1}}}]}, "when values"),
    ({"palette": {"pop_in": "sounds/pop.wav"}}, "own sound files are not supported"),
    ({"palette": {"pop_in": {"id": "sounds/pop.wav"}}}, "own sound files are not supported"),
    ({"palette": {"pop_in": {"id": ["knock/wood"] * 5}}}, "up to 4"),
    ({"palette": {"pop_in": {"id": "knock/wood", "gain_db": 6}}}, "the level belongs to the role"),
    ({"palette": {"pop_in": {"id": "knock/wood", "volume": 1}}}, "plus optional"),
    ({"palette": {"pop_in": {"id": "knock/wood", "pitch": "loud"}}}, "note name"),
    ({"palette": {"kaboom": None}}, "unknown role"),
    ({"clock": "beats"}, "sound.clock"),
    ({"music": {}}, "has only the keys"),
    ({}, "must be an object"),
])
def test_a_malformed_sound_block_is_refused_with_a_reason(block, needle):
    assert needle in _bad(block)


def test_a_pack_with_a_bad_sound_block_is_refused_by_the_shared_pack_checker():
    pack = dict(tvs.pack("motion_graphics"), sound={"palette": {"pop_in": {"id": "nope/nope"}}})
    with pytest.raises(tvs.PackError, match="not a bank sound"):
        tvs._check_pack(pathlib.Path("motion_graphics.json"), pack)


def _config(scenes, inserts=(), transition="wipe", total=600):
    return {"totalFrames": total, "fps": 30, "insertTransition": transition, "scenes": list(scenes),
            "inserts": list(inserts)}


def test_structural_cues_need_no_sound_block():
    config = _config([{"startFrame": 0}, {"startFrame": 120}, {"startFrame": 300}],
                     [{"style": "format_packs", "startFrame": 200, "durationInFrames": 60, "props": {}}])
    got = [(c["frame"], c["role"]) for c in sound.cues(config, {"words": [{"endFrame": 580}]}, None, tvs.pack)]
    # a wipe is 12 frames, run just outside the insert's window (200-259): the sounds sit in the middle of
    # the wipe in (188-199) and the wipe out (260-271)
    assert got == [(120, "scene_change"), (194, "insert_in"), (266, "insert_out"), (300, "scene_change"),
                   (580, "ending")]


def test_frames_count_from_the_scene_unless_the_clock_is_the_video():
    pack = {"sound": {"events": [{"path": "card.lineAt[]", "role": "label"}]}}
    config = _config([{"startFrame": 0, "props": {"card": {"lineAt": [10]}}},
                      {"startFrame": 100, "props": {"card": {"lineAt": [10, 40]}}}])
    assert [c["frame"] for c in sound.cues(config, {}, pack, tvs.pack) if c["role"] == "label"] == [10, 110, 140]
    pack["sound"]["clock"] = "video"
    assert [c["frame"] for c in sound.cues(config, {}, pack, tvs.pack) if c["role"] == "label"] == [10, 40]


def test_when_null_matches_an_absent_field_and_ids_are_taken_in_turn():
    pack = {"sound": {"events": [{"path": "p.items[]", "frame": "at", "role": "pop_in",
                                  "when": {"enter": ["pop", None]}}],
                      "palette": {"pop_in": {"id": ["knock/wood", "knock/desk"]}}}}
    items = [{"at": 10}, {"at": 50, "enter": "pop"}, {"at": 90, "enter": "slide"}, {"at": 130}]
    got = sound.cues(_config([{"startFrame": 0, "props": {"p": {"items": items}}}]), {}, pack, tvs.pack)
    assert [(c["frame"], c["id"]) for c in got] == [(10, "knock/wood"), (50, "knock/desk"), (130, "knock/wood")]


def test_nothing_sounds_on_the_first_frame_or_past_the_end():
    pack = {"sound": {"events": [{"path": "p.at[]", "role": "pop_in"}]}}
    got = sound.cues(_config([{"startFrame": 0, "props": {"p": {"at": [0, 5, 600, 700]}}}]), {}, pack, tvs.pack)
    assert [c["frame"] for c in got] == [5]


def test_spacing_drops_the_quieter_event_but_never_a_structural_cue():
    pack = {"sound": {"events": [{"path": "p.hits[]", "role": "payoff_hit"}, {"path": "p.pops[]", "role": "pop_in"}]}}
    config = _config([{"startFrame": 0, "props": {"p": {"hits": [100], "pops": [102, 104, 300]}}},
                      {"startFrame": 301}])
    got = [(c["frame"], c["role"]) for c in sound.cues(config, {}, pack, tvs.pack)]
    # 102 is 2 frames from a louder hit; 104 is 4; the pop at 300 keeps its place beside the scene change
    assert got == [(100, "payoff_hit"), (104, "pop_in"), (300, "pop_in"), (301, "scene_change")]


def test_a_package_cannot_expand_its_events_past_the_cue_cap():
    # 40 events over a list the package's own schema sizes would otherwise walk without end in the MCP process
    pack = {"sound": {"events": [{"path": "p.items[]", "role": "scene_change"}] * sound.MAX_EVENTS}}
    config = _config([{"startFrame": 0, "props": {"p": {"items": list(range(1, 50001))}}}], total=10 ** 6)
    assert len(sound.cues(config, {}, pack, tvs.pack)) == sound.MAX_CUES


def test_the_walk_itself_is_capped_even_when_nothing_matches():
    # review round 2: an event whose `when` matches nothing yields no cue, so a cue cap alone never stops it
    class Counting(list):
        seen = 0

        def __iter__(self):
            for x in super().__iter__():
                Counting.seen += 1
                yield x
    pack = {"sound": {"events": [{"path": "p.items[]", "frame": "at", "role": "pop_in", "when": {"kind": "x"}}]
                      * sound.MAX_EVENTS}}
    one_long = [{"startFrame": 0, "props": {"p": {"items": Counting({"at": i} for i in range(200000))}}}]
    sound.cues(_config(one_long, total=10 ** 6), {}, pack, tvs.pack)
    assert Counting.seen == sound.MAX_VISITS
    # and many short lists: a spent budget fetches nothing more, scene after scene, event after event
    Counting.seen = 0
    many_short = [{"startFrame": i, "props": {"p": {"items": Counting([{"at": 1}])}}} for i in range(3000)]
    sound.cues(_config(many_short, total=10 ** 6), {}, pack, tvs.pack)
    assert Counting.seen == sound.MAX_VISITS


def test_structural_cues_and_capped_events_never_crowd_each_other_out():
    pack = {"sound": {"events": [{"path": "p.at[]", "role": "pop_in"}]}}
    scenes = [{"startFrame": 0, "props": {"p": {"at": list(range(4, 4 * 1801, 4))}}}]
    scenes += [{"startFrame": 8000 + 10 * i} for i in range(100)]
    got = sound.cues(_config(scenes, total=10 ** 5), {}, pack, tvs.pack)
    assert sum(c["role"] == "pop_in" for c in got) == sound.MAX_CUES
    assert sum(c["role"] == "scene_change" for c in got) == 100


def test_events_at_the_cap_never_crowd_out_structural_cues():
    pack = {"sound": {"events": [{"path": "p.at[]", "role": "pop_in"}]}}
    config = _config([{"startFrame": 0, "props": {"p": {"at": list(range(1, 1900))}}}, {"startFrame": 1950}],
                     total=3000)
    got = sound.cues(config, {"words": [{"endFrame": 1990}]}, pack, tvs.pack)
    roles = [(c["frame"], c["role"]) for c in got if c["role"] != "pop_in"]
    assert roles == [(1950, "scene_change"), (1990, "ending")]


def test_a_non_finite_number_is_refused_or_ignored():
    # Python's JSON reader accepts NaN and Infinity; abs(NaN) > 3 is false
    assert "gain_db" in _bad({"palette": {"label": {"id": "pro_pop/tink", "gain_db": float("nan")}}})
    assert "gain_db" in _bad({"palette": {"label": {"id": "pro_pop/tink", "gain_db": float("inf")}}})
    pack = {"sound": {"events": [{"path": "p.at[]", "role": "pop_in"}]}}
    got = sound.cues(_config([{"startFrame": 0, "props": {"p": {"at": [float("nan"), float("inf"), 9]}}}]), {},
                     pack, tvs.pack)
    assert [c["frame"] for c in got] == [9]


def test_a_3d_world_pack_takes_no_sound_block():
    # its soundtrack comes whole from cartoon_soundtrack; a block would be accepted and never heard
    pack = dict(tvs.pack("cartoon_3d"), sound={"palette": {"ending": None}})
    with pytest.raises(tvs.PackError, match="cartoon_soundtrack"):
        tvs._check_pack(pathlib.Path("cartoon_3d.json"), pack)


def test_every_role_has_a_level_and_a_default_sound_from_the_bank():
    assert set(sound.ROLES) == set(sound.DEFAULT_PALETTE)
    assert all(-12 <= level <= 3 for level in sound.ROLES.values())
    for entry in sound.DEFAULT_PALETTE.values():
        assert entry["id"] in sound.BANK_IDS and entry["align"] in sound.ALIGNS


def test_the_bank_lists_match_the_installed_bank():
    bank = pytest.importorskip("earshot.forge.bank", reason="earshot is installed in the image (sound-tools)")
    sys.path.insert(0, str(REPO_ROOT / "renderer" / "remotion" / "sound-tools"))
    import gen_refs
    assert json.loads((REPO_ROOT / "tubematic_core" / "sfx_bank_ids.json").read_text()) == sorted(bank.ids())
    assert gen_refs.SOUNDS.read_text() == gen_refs.sounds_md()
