"""The sound-effects engine (sfx_mix.py, TMDEV-261) on a synthetic voice.

What it guards: each effect lands at its signed level from the speech level, below it or above it
(the measure the owner approved by ear), on its frame, with the voice untouched and nothing past -1 dBFS; the mix is
exactly as long as the voice, because the renderer plays it in the voice's place.
Skips without numpy, soundfile and the earshot bank (they are in the image; see the test-suites page).
"""
import json
import pathlib
import subprocess
import sys

import pytest

np = pytest.importorskip("numpy")
sf = pytest.importorskip("soundfile")
pytest.importorskip("earshot.forge.bank")

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import sfx_mix  # noqa: E402

SR = sfx_mix.SR


def _voice(seconds=6.0, rms_db=-20.0):
    """Speech-like bursts: 0.4 s of tone, 0.2 s of silence."""
    t = np.arange(int(seconds * SR)) / SR
    on = (t % 0.6) < 0.4
    amp = 10 ** (rms_db / 20) * np.sqrt(2)
    m = (amp * np.sin(2 * np.pi * 220 * t) * on).astype(np.float32)
    return np.stack([m, m], axis=1)


def _loudest_db(x):
    return sfx_mix.loudest_50ms_db(x)


def test_each_effect_sits_at_its_role_level_from_the_speech_level_above_or_below():
    voice = _voice()
    cues = [{"frame": 30, "role": "pop_in", "id": "knock/wood", "align": "onset", "level_db": -4},
            {"frame": 90, "role": "payoff_hit", "id": "cut_hit/punch", "align": "onset", "level_db": 3},
            {"frame": 150, "role": "connector", "id": "swipe/flick", "align": "peak", "level_db": -12}]
    out, ref, rows, warnings, _ = sfx_mix.mix(voice, 30, cues)
    assert abs(ref - (-20.0)) < 0.5
    fx = out - voice
    for c in cues:
        a = int(c["frame"] / 30 * SR) - SR // 4
        got = _loudest_db(fx[max(0, a):a + SR // 2 + SR // 2])
        assert abs(got - (ref + c["level_db"])) < 1.0, (c, got)
    assert len(out) == len(voice) and np.abs(out).max() <= 0.999
    assert [r[0] for r in rows] == [30, 90, 150]


def test_a_sum_past_minus_one_dbfs_is_softened_and_the_quiet_voice_is_left_alone():
    voice = _voice(rms_db=-6.0)
    out, *_ = sfx_mix.mix(voice, 30, [{"frame": 45, "role": "payoff_hit", "id": "cut_hit/punch",
                                       "align": "onset", "level_db": 3}])
    assert np.abs(out).max() <= 0.999
    late = slice(int(4.5 * SR), len(voice))  # no effect here: the voice exactly as it was
    assert np.array_equal(out[late], voice[late])


def test_the_command_writes_the_mix_and_a_cue_sheet(tmp_path):
    sf.write(tmp_path / "voice.wav", _voice(3.0), SR, subtype="PCM_16")
    (tmp_path / "cues.json").write_text(json.dumps({"fps": 30, "cues": [
        {"frame": 20, "role": "label", "id": "pro_pop/tink", "align": "onset", "level_db": -9},
        {"frame": 60, "role": "payoff_hit", "id": "cut_hit/punch", "align": "onset", "level_db": 3}]}))
    p = subprocess.run([sys.executable, "-I", str(HERE / "sfx_mix.py"), "--voice", str(tmp_path / "voice.wav"),
                        "--cues", str(tmp_path / "cues.json"), "--out", str(tmp_path)],
                       capture_output=True, text=True, timeout=300)
    assert p.returncode == 0, p.stderr
    assert json.loads(p.stdout)["cues"] == 2
    mixed, sr = sf.read(tmp_path / "mix.wav")
    assert sr == SR and mixed.shape == (3 * SR, 2)
    sheet = (tmp_path / "cues.md").read_text()
    assert "`pro_pop/tink`" in sheet and "| -9 |" in sheet and "| +3 |" in sheet and "positive above" in sheet
