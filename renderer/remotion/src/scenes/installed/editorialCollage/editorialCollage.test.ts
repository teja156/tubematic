// The Editorial Collage contract (TMDEV-229): the shared cases mcp/editorial_collage.py also runs, the
// desk's glide and string, and the notes no data can hide.
import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { DESK, NOTES, TIMING, ZONES, type HeadlineLayoutKind, type Station } from "./contract";
import { onFrame } from "../followCamera";
import {
  FOLLOW, cameraView, cleanWord, countProgress, figureText, headlineLayout, heroBox, penEllipse, stationCameras, stationCenter,
  stationLooks, stepped,
  stringPoints, typeFrames, typedChars, upTo,
} from "./stage";

const CASES = JSON.parse(
  fs.readFileSync(path.resolve(__dirname, "../../../../../../mcp/tests/fixtures/editorial_collage_contract.json"), "utf8"),
);

describe("the shared cases", () => {
  it("steps the pieces the same way", () => {
    for (const c of CASES.stepped) expect(stepped(c.frame)).toBeCloseTo(c.stepped, 9);
  });
  it("lays the stations out the same way", () => {
    for (const c of CASES.station_center) expect(stationCenter(c.i)).toEqual(c.xy);
  });
  it("lays the headline out the same way", () => {
    for (const c of CASES.headline_layout) {
      expect(headlineLayout(c.text, c.kind as HeadlineLayoutKind, c.kicker)).toEqual({ size: c.size, lines: c.lines, fits: c.fits });
    }
  });
  it("types an index line the same way", () => {
    for (const c of CASES.typed_chars) expect(typedChars(c.text, c.at, c.frame)).toBe(c.n);
    for (const c of CASES.type_frames) expect(typeFrames(c.text)).toBe(c.frames);
  });
  it("writes a figure the same way", () => {
    for (const c of CASES.figure_text) expect(figureText(c.value, c.prefix, c.suffix, c.k)).toBe(c.text);
  });
  it("reads a headline word the same way", () => {
    for (const c of CASES.clean_word) expect(cleanWord(c.word)).toBe(c.clean);
  });
});

describe("the desk", () => {
  it("zig-zags down the desk, a column each side", () => {
    expect(stationCenter(0)).toEqual([0, 0]);
    expect(stationCenter(1)).toEqual([DESK.dx, DESK.dy]);
    expect(stationCenter(2)).toEqual([0, 2 * DESK.dy]);
  });
  const stations: Station[] = [
    { start: 0, headline: { text: "Slower growth", kind: "clipping" }, hero: { kind: "figure", value: 2.2, prefix: "+", suffix: "%", label: "Growth", countAt: 60 },
      events: [{ at: 130, do: "highlight", word: "growth" }] },
    { start: 260, headline: { text: "The range", kind: "clipping" }, hero: { kind: "index", lines: [{ text: "one line", at: 330 }] } },
  ];
  const plans = stationCameras(stations, 500, {});
  it("pushes in on the figure as it counts and on the headline when a word of it is marked", () => {
    expect(cameraView(stations, plans, 0).scale).toBe(1);
    expect(cameraView(stations, plans, 100).scale).toBeGreaterThan(1.15);
    const [count, mark] = stationLooks(stations[0], {});
    expect([count.at, mark.at]).toEqual([60, 130]);
    const seen = onFrame(mark.box!, cameraView(stations, plans, 160), FOLLOW);
    expect(seen[0]).toBeGreaterThanOrEqual(0);
    expect(seen[2]).toBeLessThanOrEqual(1080);
  });
  it("glides for TIMING.glide frames from the last framing to the whole of the next station, without a jump", () => {
    const before = cameraView(stations, plans, 259), first = cameraView(stations, plans, 260);
    expect(Math.hypot(first.x - before.x, first.y - before.y)).toBeLessThan(5);
    const there = cameraView(stations, plans, 260 + TIMING.glide);
    expect(there.scale).toBe(1);
    expect(there.x - cameraView(stations, plans, 0).x).toBeCloseTo(DESK.dx, 6);
    expect(there.y - cameraView(stations, plans, 0).y).toBeCloseTo(DESK.dy, 6);
  });
  it("moves the pieces on twelve steps a second", () => {
    expect(new Set([0, 1, 2].map(stepped)).size).toBe(1);
    expect(stepped(3)).toBe(2.5);
  });
  it("sags the string below the straight line between its pins", () => {
    const pts = stringPoints([0, 0], [600, 200]);
    expect(pts[0]).toEqual([0, 0]);
    expect(pts[pts.length - 1][0]).toBeCloseTo(600, 6);
    expect(pts[20][1]).toBeGreaterThan(100);
    expect(upTo(pts, 0)).toEqual([]);
    expect(upTo(pts, 1)).toHaveLength(pts.length);
  });
  it("draws the pen ellipse as an unclosed stroke of points", () => {
    const pts = penEllipse(500, 900, 300, 200, 1);
    const [a, b] = [pts[0], pts[pts.length - 1]];
    expect(Math.hypot(a[0] - b[0], a[1] - b[1])).toBeGreaterThan(5);
  });
  it("counts a figure up from zero over TIMING.count frames", () => {
    expect(countProgress(50, 49)).toBe(0);
    expect(countProgress(50, 50)).toBe(0);
    expect(countProgress(50, 50 + TIMING.count)).toBe(1);
    expect(figureText(4, "", "hours", 0)).toBe("0 hours");
  });
  it("keeps every hero inside the station's zones", () => {
    const heroes = [
      { kind: "print" as const, image: "a", caption: "x" },
      { kind: "sticker" as const, image: "b" },
      { kind: "index" as const, lines: [1, 2, 3, 4].map((n) => ({ text: "x".repeat(34), at: n })) },
      { kind: "figure" as const, value: 999999999.99, prefix: "$", suffix: "x".repeat(10), label: "x", countAt: 0 },
      { kind: "stack" as const, items: [{ image: "a" }, { image: "b" }, { image: "a" }] },
    ];
    for (const aspect of [9 / 16, 1, 16 / 9]) {
      for (const h of heroes) {
        const [x, y, w, hh] = heroBox(h, { a: aspect, b: aspect });
        expect(x, h.kind).toBeGreaterThanOrEqual(ZONES.left - 1);
        expect(x + w, h.kind).toBeLessThanOrEqual(ZONES.right + 1);
        expect(y, h.kind).toBeGreaterThanOrEqual(ZONES.heroTop - 1);
        expect(y + hh, h.kind).toBeLessThanOrEqual(ZONES.heroBottom + 1);
      }
    }
  });
});

describe("the notes", () => {
  it("paints the notes the server cannot switch off", () => {
    expect(NOTES).toEqual({ print: "Illustration", recreation: "Recreation" });
    const paint = fs.readFileSync(path.resolve(__dirname, "paint.ts"), "utf8");
    expect(paint).toContain("note(g, NOTES.print,");
    expect(paint).toContain("g.fillText(NOTES.recreation,");
  });
  it("has no field for a person's face", () => {
    const src = fs.readFileSync(path.resolve(__dirname, "contract.ts"), "utf8");
    const fields = src.slice(src.indexOf("export interface Headline")).replace(/\/\/.*/g, "");
    expect(fields).not.toMatch(/\b(face|portrait|person|likeness|photo)\b/);
  });
});
