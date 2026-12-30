"""For every picture of a strip, how long the screen stays the same from it on (TMDEV-265).

Run by mcp/stillness.py as a subprocess, because no numpy may be imported under mcp/. The strip is what
cartoon-tools/strip.mjs drew: 00000.png, 00001.png, ... evenly spaced in time, captions and watermark off.

    python3 -I stillness.py <folder>

The measure: at 108x192, a picture is the same as an earlier one while at most 2% of its pixels differ from it by more
than 18 of 255 levels in any colour channel. Each picture is compared with the one the run began on, so a slow move that
adds up ends the run, and a flicker, a small loop or a drifting speck does not.

Prints {"runs": [...], "dark": [...], "alone": [...]}. runs: for each picture, the number of pictures from it to the
first different one (or to the end of the strip). dark: for each picture, the share of it that is near black (TMDEV-272),
which is how an empty part of the frame is found in a video filmed in 3D. alone: for each picture the strip's folder
alone/ holds (the same frame drawn again on a page that had drawn nothing before), [its number, the share of it that
differs from the strip's picture of that frame]; a scene that draws a frame from its number alone gives 0. What is too
long or too much is mcp/stillness.py's to say.
"""
import argparse
import json
import os
import re
import subprocess
import sys

import numpy as np

WIDTH, HEIGHT = 108, 192
LEVELS = 18          # a pixel differs when a channel moved by more than this
SHARE = 0.02         # the picture is another one when more than this share of its pixels differ
BATCH = 8            # pictures compared at a time
DARK = 18            # a pixel is near black when its luminance is under this, of 255
ALONE = "alone"      # the folder of the frames drawn a second time, alone (cartoon-tools/strip.mjs)


def read(source: list[str]) -> np.ndarray:
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-threads", "2", *source,
         "-vf", f"scale={WIDTH}:{HEIGHT}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    if proc.returncode != 0:
        raise SystemExit(f"the pictures could not be read: {proc.stderr.decode(errors='replace').strip()[-400:]}")
    return np.frombuffer(proc.stdout, np.uint8).reshape(-1, WIDTH * HEIGHT, 3).astype(np.int16)


def load(folder: str) -> np.ndarray:
    return read(["-start_number", "0", "-i", f"{folder}/%05d.png"])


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
    return [float(share) for share in (luminance < DARK).mean(axis=1)]


def differing(a: np.ndarray, b: np.ndarray) -> float:
    """The share of the pixels of two pictures that differ."""
    return float((np.abs(a - b).max(axis=1) > LEVELS).mean())


def alone_shares(pictures: np.ndarray, folder: str) -> list[list]:
    """[number, share] for every picture of <folder>/alone/ that the strip has too: how much of the frame drawn alone
    differs from the same frame drawn as the strip plays."""
    try:
        names = sorted(n for n in os.listdir(os.path.join(folder, ALONE)) if re.fullmatch(r"\d{5}\.png", n))
    except OSError:
        return []
    out = []
    for name in names:
        index = int(name[:5])
        if index < len(pictures):
            out.append([index, differing(read(["-i", os.path.join(folder, ALONE, name)])[0], pictures[index])])
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    args = ap.parse_args()
    pictures = load(args.folder)
    if not len(pictures):
        raise SystemExit("there are no pictures")
    json.dump({"runs": run_lengths(pictures), "dark": dark_shares(pictures), "alone": alone_shares(pictures, args.folder)},
              sys.stdout)


if __name__ == "__main__":
    main()
