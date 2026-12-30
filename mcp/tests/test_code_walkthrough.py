"""Code Walkthrough (TMDEV-262): the scene-config checks that keep an unattended
agent from shipping a video that opens on an empty card, cuts a card before it
can be read, sits still, starts a card under an insert, or ends without its
payoff, and their place in write_scene_config, the text audit and the picture
checks.

The cards themselves are checked by code_scenes.check_insert (test_code_scenes);
these tests cover what the whole video adds: card 1 at frame 0 with its code and
no typed reveal, card starts on words and outside insert windows, a minimum card
length, the style's own stillness limit with voiced pauses and insert windows taken
out, a payoff that holds focus and an output pane, and a bound on the sandbox
runs one config may cost.

Run from repo root: pytest mcp/tests/
"""
import copy
import json
import pathlib
from datetime import datetime, timezone

import pytest

import code_scenes as cs
import code_walkthrough as cw
import picture_checks
import server
import text_audit
from tubematic_core import visual_styles as tvs

REPO = pathlib.Path(__file__).resolve().parents[2]
REF = REPO / "agent_files/skills/tubematic-code-walkthrough/reference"
EXAMPLE = json.loads((REF / "example-config.json").read_text())
TIMELINE = json.loads((REF / "example-timeline.json").read_text())
WORD_STARTS = [w["startFrame"] for w in TIMELINE["words"]]
WORDS = [w["word"] for w in TIMELINE["words"]]
FPS = 30


def _cards(cfg):
    return cfg["scenes"][0]["props"]["codeWalkthrough"]["cards"]


def _with(change):
    cfg = copy.deepcopy(EXAMPLE)
    change(cfg)
    return cfg


def _check(cfg=None, quiet=(), run=None, silences=(), starts=WORD_STARTS):
    return cw.check(cfg or EXAMPLE, FPS, starts, WORDS, quiet=quiet, run=run, silences=silences)


# ── agreement with the renderer and the pack ─────────────────────────────────

def test_the_limits_match_the_shared_fixture_and_the_component_is_the_code_scenes_one():
    fixture = json.loads((pathlib.Path(__file__).parent / "fixtures/code_scenes_contract.json").read_text())
    assert cw.WALKTHROUGH == fixture["walkthrough"]
    assert cw.SCENE_SRC == cs.SCENE_SRC == "CodeScenes"
    assert cw.PROPS_KEY == "codeWalkthrough" and cw.STYLE_ID == "code_walkthrough"
    assert cw.CARD_KEYS == {"start", "lang", "file", "tag", "steps"}


def test_the_pack_and_the_example_agree_with_the_module():
    p = tvs.pack(cw.STYLE_ID)
    assert p["authoring_skill"] == "tubematic-code-walkthrough" and p["canvas"] == "dark"
    assert [e["path"] for e in p["sound"]["events"]] == [f"{cw.PROPS_KEY}.cards[].steps[]"]
    assert p["captions"] == tvs.pack("code_scenes")["captions"]


# ── the checks ───────────────────────────────────────────────────────────────

def test_the_example_passes_and_is_not_changed_by_the_check():
    before = copy.deepcopy(EXAMPLE)
    assert _check() == []
    assert EXAMPLE == before


@pytest.mark.parametrize("change, fragment", [
    (lambda c: c["scenes"][0].update(src="Other"), "exactly one scene"),
    (lambda c: c["scenes"].append(copy.deepcopy(c["scenes"][0])), "exactly one scene"),
    (lambda c: c["scenes"][0].update(durationInFrames=700), "last totalFrames"),
    (lambda c: c["scenes"][0]["props"].pop("codeWalkthrough"), "props must hold 'codeWalkthrough'"),
    (lambda c: c["scenes"][0]["props"]["codeWalkthrough"].update(extra=1), "holds one key"),
    (lambda c: c["scenes"][0]["props"]["codeWalkthrough"].update(cards=[]), "1 to 10 cards"),
    (lambda c: c["scenes"][0]["props"]["codeWalkthrough"].update(cards=[_cards(c)[0]] * 11), "1 to 10 cards"),
    (lambda c: _cards(c)[0].update(start=30), "first card must start at frame 0"),
    (lambda c: _cards(c)[1].update(start=0), "Card starts must increase"),
    (lambda c: _cards(c)[1].update(start=5000), "Card starts must increase"),
    (lambda c: _cards(c)[-1].update(start=490), "not on a word"),
    (lambda c: _cards(c)[-1].update(bogus=1), "unknown keys"),
    (lambda c: _cards(c)[0]["steps"][0].update(reveal="type"), "Card 1 shows its code at once"),
    (lambda c: _cards(c)[0]["steps"][0].pop("code"), "Step 1 must hold the code"),
    (lambda c: _cards(c)[0].update(lang="bash"), "codeScenes.lang must be one of"),
    (lambda c: _cards(c)[0]["steps"][1].update(at=_cards(c)[0]["steps"][0]["at"] + 20), "at least 45"),
    (lambda c: _cards(c)[-1]["steps"][-1].pop("focus"), "last step must highlight"),
    (lambda c: _cards(c)[-1]["steps"][-1].pop("output"), "must show an output pane"),
    (lambda c: _cards(c)[-1]["steps"][-1].update(output={"lines": [], "label": "no output"}), "must show an output pane"),
])
def test_a_broken_config_is_refused_with_the_reason(change, fragment):
    problems = _check(_with(change))
    assert problems and any(fragment in p for p in problems), problems


def test_a_card_that_is_cut_before_it_can_be_read_is_refused():
    def short(c):
        _cards(c)[-1].update(start=705)
        _cards(c)[-1]["steps"] = _cards(c)[-1]["steps"][:1]
        _cards(c)[-1]["steps"][0]["at"] = 705
    problems = _check(_with(short))
    assert any("lasts" in p and "at least 90 frames" in p for p in problems), problems


def test_the_stillness_limit_is_four_seconds_and_a_voiced_pause_does_not_count():
    # card 2 runs from 262 to 469 (6.9 s); with its first step alone nothing changes in it
    def still(c):
        _cards(c)[1]["steps"] = _cards(c)[1]["steps"][:1]
    problems = _check(_with(still))
    assert any(p.startswith("Card 2: Nothing changes for the last 6.9 s of the card") for p in problems), problems
    assert _check(_with(still), silences=[(300, 400)]) == []
    # 121 frames between two steps are refused and 120 are not
    def gap(at):
        def change(c):
            _cards(c)[0]["steps"][1]["at"] = at
        return cw.check(_with(change), FPS, WORD_STARTS + [at], WORDS)
    assert gap(120) == []
    assert any("the longest still stretch is 4 s" in p for p in gap(121)), gap(121)


def test_nothing_may_start_inside_an_insert_window():
    assert _check(quiet=[(210, 250)]) == []                # the example has no start in 210-249
    problems = _check(quiet=[(460, 480)])                  # card 3 starts at 469
    assert any("Card 3 starts at frame 469, inside an insert (460-479)" in p for p in problems), problems
    problems = _check(quiet=[(100, 130)])                  # step 2 of card 1 starts at 118
    assert any("a step starts at frame 118, inside an insert (100-129)" in p for p in problems), problems


def test_an_insert_window_is_not_stillness():
    def still(c):
        _cards(c)[0]["steps"] = _cards(c)[0]["steps"][:1]      # 0 to 262: 8.7 s without a change
    cfg = _with(still)
    assert any("Nothing changes" in p for p in _check(cfg))
    assert not any("Nothing changes" in p for p in _check(cfg, quiet=[(20, 200)]))


def test_the_payoff_may_use_the_output_a_step_before_it_opened():
    def inherit(c):
        steps = _cards(c)[-1]["steps"]
        steps[2]["output"] = {"lines": ["['a']", "['b']"], "label": "2 calls"}
        steps[-1].pop("output")
    assert _check(_with(inherit)) == []


def test_a_final_step_that_changes_the_code_clears_the_pane():
    def clears(c):
        steps = _cards(c)[-1]["steps"]
        steps[2]["output"] = {"lines": ["['a']", "['b']"], "label": "2 calls"}
        steps[-1].pop("output")
        steps[-1]["code"] = steps[0]["code"] + "\nx = 1"
    assert any("must show an output pane" in p for p in _check(_with(clears)))


def test_a_payoff_pane_of_blank_lines_is_refused():
    """A blank line passes the pane's own shape check, and would end the video
    on an empty pane."""
    cfg = _with(lambda c: _cards(c)[-1]["steps"][-1].update(output={"lines": ["   "]}))
    assert any("must show an output pane" in p for p in _check(cfg))


def test_a_value_of_the_wrong_type_is_a_sentence_not_an_exception():
    cfg = _with(lambda c: _cards(c)[0].update(steps="no"))
    assert _check(cfg)
    cfg = _with(lambda c: c["scenes"][0]["props"]["codeWalkthrough"].update(cards={"a": 1}))
    assert _check(cfg)


# ── the sandbox runs ─────────────────────────────────────────────────────────

def _ok(language, code):
    return {"exit_code": 0, "stdout": "['a']\n['b']\n" if "None" in code else "['a']\n['a', 'b']\n"}


def test_the_last_pane_of_each_card_is_run_and_a_difference_is_refused_with_the_real_output():
    seen = []

    def run(language, code):
        seen.append(language)
        return _ok(language, code)
    assert _check(run=run) == []
    assert seen == ["python", "python"]                    # card 1 shows no pane
    bad = _with(lambda c: _cards(c)[-1]["steps"][-1].update(output={"lines": ["['a']", "['a', 'b']"]}))
    problems = _check(bad, run=_ok)
    assert any(p.startswith("Card 3:") and "running the code prints" in p for p in problems), problems


def test_a_run_that_could_not_happen_refuses_nothing():
    assert _check(run=lambda language, code: None) == []
    assert _check(run=lambda language, code: {"exit_code": 1, "stdout": ""}) == []


def _many_cards(n):
    cards = []
    for i in range(n):
        step = {"at": i * 150, "code": f"print({i})", "focus": [1], "output": {"lines": [str(i)]}}
        cards.append({"start": i * 150, "lang": "python", "steps": [step]})
    return {"totalFrames": n * 150, "scenes": [{"type": "generated", "source": "installed", "src": "CodeScenes",
                                                "startFrame": 0, "durationInFrames": n * 150,
                                                "props": {"codeWalkthrough": {"cards": cards}}}]}


def test_a_config_costs_at_most_six_runs_and_the_last_card_is_run_first():
    cfg = _many_cards(10)
    ran = []

    def run(language, code):
        ran.append(code)
        return {"exit_code": 0, "stdout": code[6:-1] + "\n"}
    assert cw.check(cfg, FPS, [], [], run=run) == []
    assert len(ran) == cw.RUN_CAP == 6
    assert ran[0] == "print(9)" and ran[-1] == "print(4)"


# ── the scene rule and the helpers ───────────────────────────────────────────

def test_only_a_code_walkthrough_video_uses_the_one_scene():
    assert cw.check_scene_use("code_walkthrough", EXAMPLE["scenes"]) == ""
    assert cw.check_scene_use("motion_graphics", EXAMPLE["scenes"]) == ""      # code_scenes.check_scene_use refuses it there
    assert "CodeScenes is never one of this video's scenes" in cs.check_scene_use(EXAMPLE["scenes"], "motion_graphics")
    assert cs.check_scene_use(EXAMPLE["scenes"], "code_walkthrough") == ""
    assert "exactly one scene" in cw.check_scene_use("code_walkthrough", [])
    assert "exactly one scene" in cw.check_scene_use("code_walkthrough", [{"src": "Other"}])


def test_cards_become_insert_shaped_entries_and_step_windows():
    entries = cw.entries(EXAMPLE)
    assert [(e["startFrame"], e["durationInFrames"]) for e in entries] == [(0, 262), (262, 207), (469, 291)]
    assert "start" not in entries[0]["props"]["codeScenes"]
    windows = cw.scene_windows(EXAMPLE)
    assert len(windows) == sum(len(c["steps"]) for c in _cards(EXAMPLE))
    assert windows[0] == (44, 118) and windows[-1] == (733, 760)   # settled 44 frames in, to the next step
    assert cw.scene_windows({"scenes": [{"src": "Other"}]}) == []
    assert cw.event_frames(EXAMPLE)[:3] == [0, 0, 118]


def test_the_first_frame_problem_names_what_is_missing():
    data = copy.deepcopy(_cards(EXAMPLE) and EXAMPLE["scenes"][0]["props"]["codeWalkthrough"])
    assert cw.first_frame_problem(data) is None
    data["cards"][0]["steps"][0]["reveal"] = "type"
    assert "types its code in" in cw.first_frame_problem(data)
    data["cards"][0]["steps"][0].pop("code")
    assert "empty card" in cw.first_frame_problem(data)


# ── the text audit and the picture checks ────────────────────────────────────

def test_the_text_audit_samples_each_step_once_it_has_settled():
    passes, _ = text_audit.plan_passes(EXAMPLE)
    windows = cw.scene_windows(EXAMPLE)
    assert [p["first"] for p in passes] == [w[0] for w in windows]
    assert all(p["scene"] == 0 for p in passes)


def test_the_picture_checks_read_a_code_walkthrough_config():
    assert picture_checks.style_of(EXAMPLE) == "code_walkthrough"
    assert picture_checks.first_frame_warnings(EXAMPLE) == []
    broken = _with(lambda c: _cards(c)[0]["steps"][0].update(reveal="type"))
    assert any("types its code in" in w for w in picture_checks.first_frame_warnings(broken))
    assert picture_checks.change_frames("code_walkthrough", EXAMPLE) == cw.event_frames(EXAMPLE)
    segments = [{"id": "s1", "startFrame": 469, "role": "turn", "beat": "fix"}]
    assert picture_checks.change_warnings(EXAMPLE, segments, [{"id": "s1", "voice": "The fix is None"}], FPS) == []
    segments = [{"id": "s1", "startFrame": 300, "role": "turn", "beat": "fix"}]
    warned = picture_checks.change_warnings(EXAMPLE, segments, [], FPS)
    assert warned and "Cut to a new card there" in warned[0]


# ── write_scene_config ───────────────────────────────────────────────────────

def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def make_video(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DB_FILE", tmp_path / "test.db")
    server._init_db()
    monkeypatch.setattr(server, "JOBS_DIR", tmp_path / "jobs")
    monkeypatch.setattr(server, "SCENES_DIR", tmp_path / "generated")
    monkeypatch.setattr(server, "_snippet_runner", _ok)

    def make(video_id, style="code_walkthrough"):
        with server._conn() as con:
            con.execute(
                "INSERT INTO videos (id, project_id, topic, status, visual_style, created_at, updated_at) "
                "VALUES (?, NULL, 'the mutable default argument', 'VOICE_READY', ?, ?, ?)",
                (video_id, style, _now(), _now()))
        d = tmp_path / "jobs" / video_id
        d.mkdir(parents=True, exist_ok=True)
        (d / "timeline.json").write_text(json.dumps(TIMELINE))
        return video_id

    return make


def test_a_sound_config_is_written_with_the_styles_captions(make_video):
    vid = make_video("vid_cw1")
    result = server.write_scene_config(vid, copy.deepcopy(EXAMPLE))
    assert "error" not in result, result
    written = json.loads(pathlib.Path(result["path"]).read_text())
    assert written["subtitles"] == tvs.pack("code_walkthrough")["captions"]


def test_a_broken_config_is_refused_before_anything_is_written(make_video):
    vid = make_video("vid_cw2")
    cfg = _with(lambda c: _cards(c)[0]["steps"][0].update(reveal="type"))
    result = server.write_scene_config(vid, cfg)
    assert "Code Walkthrough video has problems" in result["error"]
    assert not (server.JOBS_DIR / vid / "scene-config.json").exists()


def test_a_pane_that_is_not_what_the_code_prints_is_refused_with_the_real_output(make_video, monkeypatch):
    vid = make_video("vid_cw3")
    monkeypatch.setattr(server, "_snippet_runner", lambda language, code: {"exit_code": 0, "stdout": "9\n"})
    result = server.write_scene_config(vid, copy.deepcopy(EXAMPLE))
    assert "running the code prints" in result["error"] and "['9']" in result["error"]


def test_another_style_cannot_use_the_scene_as_its_own(make_video):
    vid = make_video("vid_cw4", style="motion_graphics")
    assert "never one of this video's scenes" in server.write_scene_config(vid, copy.deepcopy(EXAMPLE))["error"]


def test_a_code_walkthrough_video_cannot_use_any_other_scene(make_video):
    vid = make_video("vid_cw5")
    cfg = copy.deepcopy(EXAMPLE)
    cfg["scenes"] = [{"type": "generated", "src": "vid_cw5/Main", "startFrame": 0, "durationInFrames": 760}]
    assert "exactly one scene" in server.write_scene_config(vid, cfg)["error"]



def test_a_cut_to_a_new_card_sounds_once():
    """A card's first step starts with the card, so a card-level cue as well
    would put two swishes on the same frame at every cut."""
    import json as _json
    import pathlib as _pathlib
    from tubematic_core import sound
    from tubematic_core import visual_styles as tvs
    ref = _pathlib.Path(__file__).resolve().parents[2] / "agent_files/skills/tubematic-code-walkthrough/reference"
    config = _json.loads((ref / "example-config.json").read_text())
    props = config["scenes"][0]["props"]
    frames = [f for f, _ in sound.event_frames(tvs.PACKS["code_walkthrough"]["sound"], props, 0)]
    starts = [c["start"] for c in props["codeWalkthrough"]["cards"]]
    assert set(starts) <= set(frames)
    assert len(frames) == len(set(frames))
