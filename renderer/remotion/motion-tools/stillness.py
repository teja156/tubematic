"""For every picture of a strip, how long the screen stays the same from it on (TMDEV-265).

Run by mcp/stillness.py as a subprocess, because no numpy may be imported under mcp/. The strip is what
cartoon-tools/strip.mjs drew: 00000.png, 00001.png, ... evenly spaced in time, captions and watermark off.

    python3 -I stillness.py <folder>

The measure: at 108x192, a picture is the same as an earlier one while at most 2% of its pixels differ from it by more
than 18 of 255 levels in any colour channel. Each picture is compared with the one the run began on, so a slow move that
adds up ends the run, and a flicker, a small loop or a drifting speck does not.

Prints {"runs": [...], "dark": [...]}. runs: for each picture, the number of pictures from it to the first different
one (or to the end of the strip). dark: for each picture, the share of it that is near black (TMDEV-272), which is how
an empty part of the frame is found in a video filmed in 3D. What is too long or too much is mcp/stillness.py's to say.
"""
import argparse
import json
import subprocess
import sys

import numpy as np

WIDTH, HEIGHT = 108, 192
LEVELS = 18          # a pixel differs when a channel moved by more than this
SHARE = 0.02         # the picture is another one when more than this share of its pixels differ
BATCH = 8            # pictures compared at a time
DARK = 18            # a pixel is near black when its luminance is under this, of 255


def load(folder: str) -> np.ndarray:
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-threads", "2", "-start_number", "0", "-i", f"{folder}/%05d.png",
         "-vf", f"scale={WIDTH}:{HEIGHT}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    if proc.returncode != 0:
        raise SystemExit(f"the pictures could not be read: {proc.stderr.decode(errors='replace').strip()[-400:]}")
    return np.frombuffer(proc.stdout, np.uint8).reshape(-1, WIDTH * HEIGHT, 3).astype(np.int16)


def run_lengths(pictures: np.ndarray) -> list[int]:
    """For every picture, how many pictures from it on (itself included) are the same as it."""
    n, runs = len(pictures), []
    for s in range(n):
        end = n
        for a in range(s + 1, n, BATCH):
            share = (np.abs(pictures[a:a + BATCH] - pictures[s]).max(axis=2) > LEVELS).mean(axis=1)
            other = np.flatnonzero(share > SHARE)
            if len(other):
                end = a + int(other[0])
                break
        runs.append(end - s)
    return runs


def dark_shares(pictures: np.ndarray) -> list[float]:
    """For every picture, the share of its pixels that are near black: too dark for a phone to show what is there."""
    luminance = pictures @ np.array([0.2126, 0.7152, 0.0722])
    return [round(float(share), 3) for share in (luminance < DARK).mean(axis=1)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    args = ap.parse_args()
    pictures = load(args.folder)
    if not len(pictures):
        raise SystemExit("there are no pictures")
    json.dump({"runs": run_lengths(pictures), "dark": dark_shares(pictures)}, sys.stdout)


if __name__ == "__main__":
    main()
