import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { LIMITS, type CodeCard } from "./contract";
import { CLOSE_MIN, VIEW, cameraAt, chunks, colsIn, layout, named, plan, type Word } from "./plan";
import { tokenize } from "./tokens";

const EXAMPLE = path.resolve(__dirname, "../../../../../../agent_files/skills/tubematic-code-walkthrough/reference");
const read = (name: string) => JSON.parse(fs.readFileSync(path.join(EXAMPLE, name), "utf8"));
const words = (text: string, gap = 10, from = 0): Word[] => text.split(" ").map((word, i) => ({ word, startFrame: from + i * gap }));
const card = (start: number, code: string, step: object = {}, more: object[] = []): CodeCard =>
  ({ start, lang: "python", steps: [{ at: start, code, ...step }, ...more] }) as CodeCard;

describe("what the marker points at", () => {
  const lines = ["login = lambda pw: q", "pw = \"' OR 1=1 --\"", "print(slot(15, 8))"];
  const pieces = tokenize(lines.join("\n"), "python", "dark");
  const at = (text: string, rows = [0, 1, 2]) => named(words(text), 0, 999, pieces, rows, lines)
    .map((h) => [h.at, lines[h.span.row].slice(h.span.c0, h.span.c1)]);

  it("is what the narration names, on its word", () => {
    expect(at("now fifteen goes there")).toEqual([[10, "15"]]);
    expect(at("the password you type")).toEqual([[10, "pw"]]);
    expect(at("then or one equals one")).toEqual([[10, "OR 1=1"]]);
    expect(at("on line two")).toEqual([[10, lines[1]]]);
  });

  it("is never a word too common to mean the code, or a line the step is not about", () => {
    expect(at("one or a for it")).toEqual([]);
    expect(at("now fifteen goes there", [0, 1])).toEqual([]);
  });

  it("is a line in the pieces a reader takes", () => {
    expect(chunks(["pw = \"pw1\""], 0).map((s) => [s.c0, s.c1])).toEqual([[0, 4], [5, 10]]);
  });
});

describe("the wrapped lines", () => {
  it("keep every character on a drawn line, in order, and never break a word that fits", () => {
    const line = "login = lambda pw: Q + f\" AND p='{pw}'\"";
    const l = layout([line, "x = 1"], 24);
    expect(l.count).toEqual([2, 1]);
    expect(l.cells[0]).toHaveLength(line.length);
    expect(Math.max(...l.cells[0].map((c) => c.col))).toBeLessThan(24);
    expect(l.cells[1][0]).toEqual({ row: 2, col: 0 });
    for (const m of line.matchAll(/\w+/g)) expect(l.cells[0][m.index!].row).toBe(l.cells[0][m.index! + m[0].length - 1].row);
  });
});

describe("the plan", () => {
  it("reads code that is named like a part of JavaScript itself", () => {
    const code = "class Stack {\n  constructor(size) {\n    this.toString = size;\n  }\n}";
    expect(() => plan([{ start: 0, lang: "typescript", steps: [{ at: 0, code, focus: [2, 3] }] } as CodeCard], 200, words("the constructor takes a size and has a valueOf"))).not.toThrow();
  });

  const code = "a = 1\nb = 2\nprint(a + b)";

  it("carries on when a card shows a version of the snippet before it, and cuts when it does not", () => {
    const groups = plan([card(0, code), card(100, code), card(200, code + "\nprint(b)"), card(300, "SELECT = {}\nwhile True: pass")], 400, []);
    expect(groups.map((g) => [g.start, g.end])).toEqual([[0, 300], [300, 400]]);
    expect(groups[0].steps.map((s) => s.morph)).toEqual([false, false, true]);
  });

  it("opens on the whole snippet and goes in to the line being read, at a size a phone can read", () => {
    const long = Array.from({ length: LIMITS.maxLines }, (_, i) => `v${i} = "${"x ".repeat(16)}"`).join("\n");
    const [g] = plan([card(0, long, { focus: [10] })], 120, []);
    const open = cameraAt(g.steps[0].shots, 0);
    expect(open.zoom).toBe(0);
    expect(open.fs * 1.5 * LIMITS.maxLines).toBeLessThanOrEqual(VIEW.bottom - VIEW.top);
    const close = cameraAt(g.steps[0].shots, 40);
    expect(close.zoom).toBe(1);
    expect(close.fs).toBeGreaterThanOrEqual(CLOSE_MIN);
    const { from, count } = g.steps[0].laid.close;
    const y = close.y + (from[9] - close.row) * close.fs * 1.5;
    expect(y).toBeGreaterThanOrEqual(VIEW.top - 1);
    expect(y + count[9] * close.fs * 1.5).toBeLessThanOrEqual(VIEW.bottom + 1);
  });

  it("keeps a word too long to break on one drawn line", () => {
    const [g] = plan([card(0, `print('${"z".repeat(31)}')`, { focus: [1] })], 120, []);
    expect(colsIn(g.steps[0].close)).toBeGreaterThanOrEqual(31 + 8);
  });

  it("keeps an output pane that does not change where it is, and drops a new one in", () => {
    const out = { output: { lines: ["3"] } };
    const [g] = plan([card(0, code, out, [{ at: 60, focus: [3], ...out }, { at: 120, focus: [3], output: { lines: ["4"] } }])], 200, []);
    expect(g.steps.map((s) => s.pane?.at)).toEqual([0, 0, 120]);
  });

  it("changes something on the example at least every four seconds", () => {
    const cfg = read("example-config.json");
    const groups = plan(cfg.scenes[0].props.codeWalkthrough.cards, cfg.totalFrames, read("example-timeline.json").words);
    expect(groups).toHaveLength(1);
    const events = groups.flatMap((g) => g.steps.flatMap((s) => [s.at, ...s.marks.map((m) => m.at), ...s.shots.map((x) => x.at)]));
    const all = [...events, cfg.totalFrames].sort((a, b) => a - b);
    expect(Math.max(...all.slice(1).map((f, i) => f - all[i]))).toBeLessThanOrEqual(120);
  });
});
