import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { LIMITS, type CodeCard } from "./contract";
import { CLOSE_MIN, VIEW, cameraAt, chunks, colsIn, layout, named, plan, type Word } from "./plan";
import { tokenize } from "./tokens";
import { valuesFor } from "./values";

const EXAMPLE = path.resolve(__dirname, "../../../../../../agent_files/skills/tubematic-code-walkthrough/reference");
const read = (name: string) => JSON.parse(fs.readFileSync(path.join(EXAMPLE, name), "utf8"));
const words = (text: string, gap = 10, from = 0): Word[] => text.split(" ").map((word, i) => ({ word, startFrame: from + i * gap }));
const card = (start: number, code: string, step: object = {}, more: object[] = []): CodeCard =>
  ({ start, lang: "python", steps: [{ at: start, code, ...step }, ...more] }) as CodeCard;

describe("the values that travel", () => {
  const seen = (code: string, focus: number[], lang = "python", output = false) =>
    valuesFor(code.split("\n"), lang as "python", focus, output).map((v) => [v.at.row, code.split("\n")[v.at.row].slice(v.at.c0, v.at.c1), v.text, v.src.row]);

  it("puts a call's arguments in the function it calls", () => {
    const code = "def slot(key, size):\n    return hash(key) % size\n\nprint(slot(7, 8))\nprint(slot(15, 8))";
    expect(seen(code, [4])).toEqual([[1, "key", "7", 3], [1, "size", "8", 3]]);
    expect(seen(code, [5])).toEqual([[1, "key", "15", 4], [1, "size", "8", 4]]);
    // Two calls and no way to tell which one is meant: nothing moves.
    expect(seen(code, [2])).toEqual([]);
    expect(seen(code, [4, 5])).toEqual([]);
    // Output is the event of its step.
    expect(seen(code, [4], "python", true)).toEqual([]);
  });

  it("shows a name's value only when nothing can have changed it", () => {
    const none = (code: string, focus: number[], lang = "python") => expect(seen(code, focus, lang), code).toEqual([]);
    none("a = 1\nb = 2\na, b = b, a\nprint(a, b)", [4]);
    none("const a = 1;\nlet b = 2;\n[a, b] = [b, a];\nconsole.log(a, b);", [4], "javascript");
    for (const op of ["n >>= 1", "n <<= 1", "n ^= 1", "n **= 2", "n //= 3", "(n := 3)"]) none(`n = 8\n${op}\nprint(n)`, [3]);
    for (const op of ["++n", "n++", "n ??= 4", "n >>>= 1", "({ n } = box)", "for (n of list) go()"]) none(`let n = 8;\n${op};\nconsole.log(n);`, [3], "javascript");
    none('x = 1\nfor i, x in enumerate("ab"):\n    print(x)', [3]);
    none("x = 1\nys = [x for x in range(3)]\nprint(x)", [2]);
    none("x = 1\nwith open(p) as x:\n    print(x)", [3]);
    none("const x = 1;\n[4, 5].map((x) => x * 2);", [2], "javascript");
    none("const x = 1;\nfunction f({ x }) {\n  return x;\n}", [3], "javascript");
    none("const x = 1;\ntry { go(); } catch (x) { log(x); }", [2], "javascript");
    none("def f(x):\n    x, y = 2, 3\n    return x\n\nf(1)", [5]);
    none("x = 1\nx, y = (\n    2,\n    3)\nprint(x)", [5]);
    // and a plain read is still a read
    expect(seen("n = 8\nif n >= 3 and n != 4:\n    print(n)", [2, 3]).length).toBe(3);
  });

  it("puts an f-string's or a template's value in without its quotes", () => {
    expect(seen("name = 'ann'\nq = f\"n='{name}'\"", [2])).toEqual([[1, "{name}", "ann", 0]]);
    expect(seen("const name = 'ann';\nconst q = `n=${name}`;", [2], "javascript")).toEqual([[1, "${name}", "ann", 0]]);
    expect(seen("login = lambda pw: f\"p='{pw}'\"\npw = \"x1\"\nprint(login(pw))", [1])).toEqual([[0, "{pw}", "x1", 1]]);
    // Not an f-string: the braces are text.
    expect(seen("name = 'ann'\nq = \"n='{name}'\"", [2])).toEqual([]);
  });

  it("leaves a name alone when its value is not certain", () => {
    expect(seen("n = 1\nn = 2\nprint(n)", [3])).toEqual([]);
    expect(seen("n = 1\nn += 1\nprint(n)", [3])).toEqual([]);
    expect(seen("n = 1\nfor n in xs:\n    print(n)", [3])).toEqual([]);
    expect(seen("n = f()\nprint(n)", [2])).toEqual([]);
    expect(seen("if ok:\n    n = 1\nprint(n)", [3])).toEqual([]);
    expect(seen("n = 1\nprint(\"n\", x.n, n2)  # n", [2])).toEqual([]);
    expect(seen("def add(item, bag=[]):\n    bag.append(item)\n\nadd(1)", [4])).toEqual([]);
    expect(seen("def f(n):\n    n = n + 1\n    return n\n\nf(1)", [5])).toEqual([]);
    expect(seen("int n = 1;\nprint(n);", [2], "c")).toEqual([]);
  });

  it("leaves a value too long for the line it would land in", () => {
    expect(seen("q = 'SELECT * FROM users'\nrun(q)", [2])).toEqual([]);
  });
});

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
    const l = layout([line, "x = 1"], [], 24);
    expect(l.count).toEqual([2, 1]);
    expect(l.cells[0]).toHaveLength(line.length);
    expect(Math.max(...l.cells[0].map((c) => c.col))).toBeLessThan(24);
    expect(l.cells[1][0]).toEqual({ row: 2, col: 0 });
    for (const m of line.matchAll(/\w+/g)) expect(l.cells[0][m.index!].row).toBe(l.cells[0][m.index! + m[0].length - 1].row);
  });

  it("make room for a value longer than its name", () => {
    const [v] = valuesFor(["n = 1234567", "print(n, 2)"], "python", [2]);
    const l = layout(["n = 1234567", "print(n, 2)"], [v], Infinity);
    expect(l.cells[1][6].col).toBe(12);          // the name's one column is the value's last
    expect(l.cells[1][7].col).toBe(13);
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
    const { from, count } = g.steps[0].after.close;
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

  it("flies no value while output drops", () => {
    const [g] = plan([card(0, code, { focus: [1] }, [{ at: 60, focus: [3] }, { at: 160, focus: [3], output: { lines: ["3"] } }])], 260, []);
    expect(g.steps[1].values.map((v) => v.text)).toEqual(["1", "2"]);
    expect(g.steps[1].fresh).toBe(0);
    expect(g.steps[2].fresh).toBe(g.steps[2].values.length);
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
