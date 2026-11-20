"""Mix sound effects from the earshot bank under a video's narration (TMDEV-261).

    python3 -I sfx_mix.py --voice voice.wav --cues cues.json --out DIR

cues.json is {"fps": 30, "cues": [{frame, role, id, align, dur, pitch, level_db}]}, as
tubematic_core/sound.py::cues makes it (the MCP server writes it at submit_render and runs this as
a subprocess: no numpy may be imported under mcp/). Writes DIR/mix.wav (the voice untouched plus the
effects, 48 kHz stereo, as long as the voice) and DIR/cues.md, and prints a JSON summary.

Each effect's loudest 50 ms is set level_db from the voice's median 50 ms speech level (the frames
above -45 dBFS; negative is below it, positive above): the measure the owner approved by ear. Three takes per sound
(seeds) are cycled so a repeated sound is never the same sample twice. Where the sum would pass
-1 dBFS the excess is softened; the voice is never turned down.

Needs numpy, soundfile and the earshot bank (requirements.txt; numba makes rendering ~15x faster).
"""
import argparse
import json
import sys
import time

import numpy as np
import soundfile as sf
from earshot.forge import bank

SR = 48000
WIN = SR // 20          # 50 ms
SPEECH_FLOOR_DB = -45.0
NO_SPEECH_DB = -20.0    # a video with no measurable speech: a typical voice level
CEIL = 10 ** (-1 / 20)
TAKES = 3


def speech_db(voice: np.ndarray) -> float:
    m = voice.mean(axis=1)
    n = len(m) // WIN
    if n == 0:
        return NO_SPEECH_DB
    db = 20 * np.log10(np.sqrt(np.mean(m[:n * WIN].reshape(n, WIN) ** 2, axis=1) + 1e-12))
    talking = db[db > SPEECH_FLOOR_DB]
    return float(np.median(talking)) if len(talking) else NO_SPEECH_DB


def loudest_50ms_db(y: np.ndarray) -> float:
    m = y.mean(axis=1)
    if len(m) < WIN:
        m = np.pad(m, (0, WIN - len(m)))
    c = np.convolve(m ** 2, np.ones(WIN) / WIN, mode="valid")
    return float(10 * np.log10(c.max() + 1e-12))


def mix(voice: np.ndarray, fps: float, cues: list[dict]):
    """(mix, rows, warnings): the voice plus every cue's take at its level."""
    ref = speech_db(voice)
    fx = np.zeros_like(voice)
    takes, counts, rows, warnings = {}, {}, [], []
    for c in cues:
        k = counts.get(c["id"], 0)
        counts[c["id"]] = k + 1
        slot = k % TAKES
        key = (c["id"], slot, c.get("pitch"), c.get("dur"))
        if key not in takes:
            seed = None if slot == 0 else int(bank.get(c["id"])["seed"]) + 1000 * slot
            y, meta = bank.render(c["id"], seed=seed, pitch=c.get("pitch"), dur=c.get("dur"))
            if meta.get("checks") and not meta["checks"]["ok"]:
                warnings.append(f"{c['id']} seed {seed}: {meta['checks']['summary']}")
            y = y if y.ndim == 2 else np.stack([y, y], axis=1)
            takes[key] = (y.astype(np.float32), bank.times(y))
        y, tm = takes[key]
        anchor = tm["peak_s"] if c.get("align") == "peak" else tm["onset_s"]
        start = int(round((c["frame"] / fps - float(anchor)) * SR))
        gain = 10 ** ((ref + c["level_db"] - loudest_50ms_db(y)) / 20)
        a, b = max(0, start), min(len(fx), start + len(y))
        if b > a:
            fx[a:b] += gain * y[a - start:b - start]
        rows.append((c["frame"], c["frame"] / fps, c["id"], c["role"], c["level_db"]))
    out = voice + fx
    over = np.abs(out) > CEIL
    if over.any():  # soften only the excess; the voice is never turned down
        out = np.where(over, np.sign(out) * (CEIL + (np.abs(out) - CEIL) * 0.2), out)
        out = np.clip(out, -0.999, 0.999)
    return out.astype(np.float32), ref, rows, warnings, len(takes)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", required=True)
    ap.add_argument("--cues", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    spec = json.loads(open(args.cues, encoding="utf-8").read())
    voice, sr = sf.read(args.voice, dtype="float32", always_2d=True)
    if sr != SR:
        raise SystemExit(f"the voice must be {SR} Hz, not {sr}")
    if voice.shape[1] == 1:
        voice = np.repeat(voice, 2, axis=1)
    t0 = time.time()
    out, ref, rows, warnings, takes = mix(voice[:, :2], float(spec.get("fps") or 30), spec.get("cues") or [])
    sf.write(f"{args.out}/mix.wav", out, SR, subtype="PCM_16")
    with open(f"{args.out}/cues.md", "w", encoding="utf-8") as fh:
        fh.write(f"# Sound effects: {len(rows)} cues, {takes} takes\n\n"
                 f"Speech level (median 50 ms RMS while talking): {ref:.1f} dBFS. Level = the effect's loudest "
                 f"50 ms in dB from it (negative is below the voice, positive above).\n\n| frame | time | sound | role | level dB from the voice |\n|---|---|---|---|---|\n")
        fh.writelines(f"| {r[0]} | {r[1]:.2f} s | `{r[2]}` | {r[3]} | {r[4]:+g} |\n" for r in rows)
        if warnings:
            fh.write("\n## Bank audit warnings\n\n" + "".join(f"- {w}\n" for w in warnings))
    print(json.dumps({"cues": len(rows), "takes": takes, "speech_db": round(ref, 1),
                      "seconds": round(time.time() - t0, 1), "warnings": warnings}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
