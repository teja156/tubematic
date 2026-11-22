import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import {
  BAND, HEADER_RIGHT, LANGS, LIMITS, LAYOUT, TIMING, WALKTHROUGH, cardBottom, cardWindows, codeLines, fontSizeFor, lineHeightFor, outputAt, typeFrames, walkthroughShift,
  type CodeCard, type CodeScenesData,
} from "./contract";
import { matchPieces, morphAt } from "./morph";
import { WATERMARK_BOTTOM, WATERMARK_LEFT } from "../../../watermarkBox";
import { tokenize } from "./tokens";

const ROOT = path.resolve(__dirname, "../../../../../..");
const CASES = JSON.parse(fs.readFileSync(path.join(ROOT, "mcp/tests/fixtures/code_scenes_contract.json"), "utf8"));

describe("the shared contract", () => {
  it("has the fixture's languages, limits, timings and band", () => {
    expect([...LANGS]).toEqual(CASES.langs);
    expect({ ...LIMITS }).toEqual(CASES.limits);
    expect({ ...TIMING }).toEqual(CASES.timing);
    expect([BAND.top, BAND.bottom]).toEqual(CASES.band);
    expect({ ...WALKTHROUGH }).toEqual(CASES.walkthrough);
  });

  it("picks the fixture's font size for each block of code", () => {
    for (const c of CASES.font_sizes) expect(fontSizeFor(c.lines, c.cols)).toBe(c.size);
  });

  it("fits the largest code, a callout and a full output pane inside the band", () => {
    for (let lines = 1; lines <= LIMITS.maxLines; lines++) {
      const fs = fontSizeFor(lines, LIMITS.maxCols);
      expect(fs).toBeGreaterThanOrEqual(32);
      const card = LAYOUT.titleH + 2 * LAYOUT.codePad + lines * lineHeightFor(fs) + LAYOUT.calloutH;
      const pane = LAYOUT.paneHeadH + LIMITS.outputLines * LAYOUT.paneLineH + LAYOUT.panePad;
      expect(LAYOUT.cardY + card + LAYOUT.paneGap + pane).toBeLessThanOrEqual(BAND.bottom);
      expect(LIMITS.maxCols * fs * 0.6).toBeLessThanOrEqual(LAYOUT.textWidth);
    }
  });

  it("types a first step in the fixture's frames", () => {
    for (const c of CASES.type_frames) expect(typeFrames(c.code)).toBe(c.frames);
  });

  it("shows each step the fixture's output pane", () => {
    for (const c of CASES.output_at) {
      const data: CodeScenesData = { lang: "python", steps: c.steps.map((s: object, i: number) => ({ at: i * 60, ...s })) };
      expect(c.steps.map((_: unknown, i: number) => outputAt(data, i)?.from ?? null)).toEqual(c.from);
    }
  });

  it("drops trailing blank lines", () => {
    expect(codeLines("a\nb\n\n")).toEqual(["a", "b"]);
    expect(codeLines("")).toEqual([""]);
  });
});

describe("a Code Walkthrough's cards", () => {
  it("plays each card to the next one's start and the last to the video's end", () => {
    const w = cardWindows([{ start: 0 }, { start: 469 }, { start: 600 }], 760);
    expect(w.map((x) => [x.start, x.end, x.length])).toEqual([[0, 469, 469], [469, 600, 131], [600, 760, 160]]);
  });

  it("holds a card's last frame under the next card for the fade, and only a card with a next one", () => {
    const w = cardWindows([{ start: 0 }, { start: 469 }], 760);
    expect(w.map((x) => x.sequence - x.length)).toEqual([WALKTHROUGH.fade, 0]);
  });

  it("covers the whole video with no gap", () => {
    const w = cardWindows([{ start: 0 }, { start: 100 }, { start: 250 }], 400);
    expect(w[0].start).toBe(0);
    expect(w.every((x, i) => i === 0 || x.start === w[i - 1].end)).toBe(true);
    expect(w[w.length - 1].end).toBe(400);
  });

  it("centres a short card in the band and leaves the tallest one at its top", () => {
    const short: CodeScenesData = { lang: "python", steps: [{ at: 0, code: "x = 1", output: { lines: ["1"] } }] };
    const shift = walkthroughShift(short);
    expect(shift).toBeGreaterThan(0);
    // Equal room above the header row and below the output pane, to a pixel.
    expect(Math.abs(BAND.bottom - (cardBottom(short) + shift) - shift)).toBeLessThanOrEqual(1);
    const tall: CodeScenesData = {
      lang: "python",
      steps: [{ at: 0, code: Array.from({ length: LIMITS.maxLines }, () => "x".repeat(LIMITS.maxCols)).join("\n"),
        error: { line: 1, match: "x", text: "e" }, output: { lines: ["1", "2", "3"] } }],
    };
    expect(cardBottom(tall)).toBeLessThanOrEqual(BAND.bottom);
    expect(cardBottom(tall) + walkthroughShift(tall)).toBeLessThanOrEqual(BAND.bottom);
  });

  it("keeps a card's data the same as an insert's, plus its start", () => {
    const card: CodeCard = { start: 0, lang: "python", steps: [{ at: 0, code: "x = 1" }] };
    const data: CodeScenesData = card;
    expect(data.steps).toHaveLength(1);
  });
});

describe("tokens and the morph", () => {
  it("colours every language without throwing and keeps the columns", () => {
    for (const lang of LANGS) {
      const pieces = tokenize("x = 1\n  y", lang, "dark");
      expect(pieces.length).toBeGreaterThan(0);
    }
    const p = tokenize('name = input("Name: ")', "python", "dark");
    expect(p.map((t) => t.text)).toEqual(["name", "=", "input", "(", '"', "Name", ":", '"', ")"]);
    expect(p.find((t) => t.text === "input")!.col).toBe(7);
  });

  it("colours keywords differently from names", () => {
    const p = tokenize("for row in cur:", "python", "dark");
    expect(p.find((t) => t.text === "for")!.color).not.toBe(p.find((t) => t.text === "row")!.color);
  });

  it("keeps unchanged pieces still and moves the ones a new line pushes down", () => {
    const a = tokenize("a = 1\nprint(a)", "python", "dark");
    const b = tokenize("a = 1\nb = 2\nprint(a)", "python", "dark");
    const pairs = matchPieces(a, b);
    const kept = pairs.filter((p) => p.from && p.to);
    expect(kept.length).toBe(a.length);
    const mid = morphAt(pairs, 0.5);
    const first = mid.find((d) => d.text === "a" && d.row === 0)!;
    expect(first.col).toBe(0);
    const printPiece = mid.find((d) => d.text === "print")!;
    expect(printPiece.row).toBeGreaterThan(1);
    expect(printPiece.row).toBeLessThan(2);
    const added = morphAt(pairs, 0).filter((d) => d.key.startsWith("a"));
    expect(added.every((d) => d.opacity === 0)).toBe(true);
    expect(morphAt(pairs, 1).every((d) => d.key.startsWith("r") ? d.opacity === 0 : d.opacity === 1)).toBe(true);
  });
});

describe("the watermark", () => {
  it("sits where the fixture says, and the header row ends left of it", () => {
    expect(WATERMARK_LEFT).toBe(CASES.watermark.left);
    expect(WATERMARK_BOTTOM).toBe(CASES.watermark.bottom);
    expect(HEADER_RIGHT).toBe(CASES.keep_out_x);
    expect(HEADER_RIGHT).toBeLessThanOrEqual(WATERMARK_LEFT);
  });
});
