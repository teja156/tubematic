/*
 * What a Code Walkthrough shows when, worked out from its cards and the
 * narration's words: which cards carry on from the one before, what the marker
 * points at, which values travel, how the lines wrap and where the camera is.
 * Pure: the same cards and words give the same plan, and Walkthrough.tsx draws
 * a frame of it.
 *
 * Code columns and rows count from 0. A line of 40 characters fits the frame's
 * width only at about 40 px, too small on a phone, so the camera shows the whole
 * snippet at that size for a moment and then goes in to the lines being read,
 * where long lines wrap the way an editor wraps them: no character is cut off.
 */
import {
  ADVANCE, BAND, LAYOUT, LIMITS, codeAt, codeLines, outputAt,
  type CodeCard, type CodeError, type CodeOutput, type Lang,
} from "./contract";
import { easeInOutCubic, matchPieces } from "./morph";
import { tokenize, type Piece } from "./tokens";
import { valuesFor, type Span, type Value } from "./values";

/** The code's window: under the title bar, above the captions. */
export const VIEW = { left: 36, right: 1056, top: LAYOUT.cardY + LAYOUT.titleH + 14, bottom: BAND.bottom } as const;
/** The sizes a line is read at up close: the largest up to MAX at which it fits, or when that is under UNWRAPPED, a size
 *  between CLOSE_MIN and CLOSE_MAX with the line wrapped. */
const MAX = 72;
const UNWRAPPED = 52;
export const CLOSE_MIN = 56;
const CLOSE_MAX = 66;
export const LINE = 1.5;
export const CALLOUT = 92;
/** Frames: a camera move, a value's flight, a code change, an output line's fall, a value or a line opening up. */
export const MOVE = 20;
export const FLY = 22;
export const CHANGE = 26;
export const FALL = 16;
export const OPEN = 10;
/** Frames the marker rests on one thing before it reads on: at least, and at most. */
const PACE = 26;
const PACE_MAX = 54;
/** Frames the last thing read is held before the camera steps back. */
const REST = 56;
/** The least size of the whole snippet that is worth stepping back to. */
const LEAST = 36;

export type Word = { word: string; startFrame: number };
export type Mark = { at: number; span: Span | null; tone: "read" | "error" | "change" };
/** The camera: the code's size, `zoom` from the whole snippet's lines (0) to the wrapped ones (1), and drawn line `row`
 *  standing at `y` on the screen. */
export type Shot = { at: number; fs: number; zoom: number; row: number; y: number };
/** Where a line's characters are drawn: the drawn line and column of each, once values are in and long lines wrapped. */
export type Layout = { cells: { row: number; col: number }[][]; from: number[]; count: number[]; total: number };
export type Layouts = { wide: Layout; close: Layout };
export type Pane = CodeOutput & { at: number; top: number; height: number; fs: number; rows: number[] };
export type PlannedStep = {
  at: number;
  end: number;
  card: CodeCard;
  index: number;
  lines: string[];
  pieces: Piece[];
  /** The code changes into this step's. */
  morph: boolean;
  focus: number[] | null;
  error: (CodeError & { at: number }) | null;
  pane: Pane | null;
  values: Value[];
  /** When this step's new values land; the ones before `fresh` were there already. */
  land: number;
  fresh: number;
  /** The code before the new values are in, and after. */
  before: Layouts;
  after: Layouts;
  /** The code's size up close. */
  close: number;
  marks: Mark[];
  shots: Shot[];
};
/** A run of cards that show versions of one snippet: the video cuts between groups, and carries on inside one. */
export type Group = { start: number; end: number; lang: Lang; steps: PlannedStep[] };

export const gutterFor = (fs: number) => Math.round(fs * 1.1) + 24;
export const colsIn = (fs: number) => Math.floor((VIEW.right - VIEW.left - gutterFor(fs)) / (fs * ADVANCE));
const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));

/** Whether `b` is a version of `a`: at least half of the larger one's pieces are in both. */
export function sameSnippet(a: Piece[], b: Piece[]): boolean {
  return matchPieces(a, b).filter((p) => p.from && p.to).length * 2 >= Math.max(a.length, b.length);
}

/** Where a line of `text` breaks to stay within `cols`: after a space, else before a word. `text` has its values
 *  blanked to letters, so no value breaks. */
function breaks(text: string, cols: number, hang: number): number[] {
  const starts = [0];
  for (;;) {
    const s = starts[starts.length - 1];
    const width = starts.length > 1 ? cols - hang : cols;
    if (text.length - s <= width) return starts;
    const line = text.slice(s, s + width + 1);
    const inner = line.search(/\S/) + 1;
    const space = line.lastIndexOf(" ") + 1;
    const mark = Math.max(...["(", ",", "[", "{", "."].map((c) => line.slice(0, width).lastIndexOf(c) + 1));
    starts.push(s + (space > Math.max(inner, width / 3) ? space : mark > inner ? mark : width));
  }
}

export function layout(lines: string[], values: Value[], cols: number): Layout {
  const out: Layout = { cells: [], from: [], count: [], total: 0 };
  lines.forEach((line, row) => {
    // The line with its values in, and where each of the code's own columns went.
    let text = "";
    const to: number[] = [];
    for (let c = 0; c < line.length; ) {
      const v = values.find((x) => x.at.row === row && x.at.c0 === c);
      if (!v) {
        to.push(text.length);
        text += line[c++];
        continue;
      }
      const n = v.at.c1 - v.at.c0;
      for (let i = 0; i < n; i++) to.push(text.length + (i === n - 1 ? v.text.length - 1 : Math.min(i, v.text.length - 1)));
      text += "x".repeat(v.text.length);
      c = v.at.c1;
    }
    const hang = Math.min(8, Math.max(0, line.search(/\S/)) + 2);
    const starts = breaks(text, cols, hang);
    out.cells.push(to.map((i) => {
      const r = starts.filter((s) => s <= i).length - 1;
      return { row: out.total + r, col: i - starts[r] + (r > 0 ? hang : 0) };
    }));
    out.from.push(out.total);
    out.count.push(starts.length);
    out.total += starts.length;
  });
  return out;
}

const NUMBERS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven",
  "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty"];
const SAID: Record<string, string[]> = {
  "%": ["percent", "remainder", "modulo"], "?": ["question"], "=": ["equals", "equal"], "+": ["plus"],
  "*": ["star", "times"], "'": ["quote"], def: ["function"], f: ["f-string"], "#": ["comment"],
  // The short names the skill asks for, said in full.
  pw: ["password"], db: ["database"], q: ["query"], cur: ["cursor"], conn: ["connection"], idx: ["index"], i: ["index"],
  msg: ["message"], res: ["result"], fn: ["function"], arr: ["array"], str: ["string"], num: ["number"], len: ["length"],
  val: ["value"], err: ["error"], req: ["request"],
};
/** Words too common to point at anything when they stand alone. */
const COMMON = new Set(["a", "an", "and", "as", "in", "is", "not", "or", "if", "for", "from", "with", "the", "to", "one", "it"]);
const plain = (w: string) => w.toLowerCase().replace(/^[^\w%]+|[^\w%]+$/g, "");
const stem = (w: string) => (w.length > 3 ? w.replace(/s$/, "") : w);

function says(word: string, piece: string): boolean {
  const p = piece.toLowerCase();
  if (Object.prototype.hasOwnProperty.call(SAID, p) && SAID[p].includes(word)) return true;   // code has names like `constructor`
  if (/^\d+$/.test(p)) return word === p || word === NUMBERS[Number(p)];
  return p.split("_").some((part) => part !== "" && stem(part) === stem(word));
}

/** The things on `rows` the narration names between two frames, each on its word: a run of pieces said in a row,
 *  one piece with a word of its own, or a whole line said by its number ("line two"). */
export function named(words: Word[], from: number, to: number, pieces: Piece[], rows: number[], lines: string[]): { at: number; span: Span }[] {
  const said = words.map((w) => ({ at: w.startFrame, w: plain(w.word) })).filter((w) => w.at >= from && w.at < to);
  const pool = pieces.filter((p) => rows.includes(p.row));
  const out: { at: number; span: Span }[] = [];
  for (let i = 0; i < said.length; ) {
    const n = said[i].w === "line" && said[i + 1] ? Math.max(NUMBERS.indexOf(said[i + 1].w), Number(said[i + 1].w) || 0) : 0;
    if (n >= 1 && lines[n - 1]?.trim()) {
      out.push({ at: said[i].at, span: lineSpan(lines, n - 1) });
      i += 2;
      continue;
    }
    let best = 0;
    let from0 = 0;
    pool.forEach((_, j) => {
      let k = 0;
      while (said[i + k] && pool[j + k]?.row === pool[j].row && says(said[i + k].w, pool[j + k].text)) k++;
      if (k > best) {
        best = k;
        from0 = j;
      }
    });
    if (best > 1 || (best === 1 && !COMMON.has(said[i].w))) {
      const a = pool[from0];
      const b = pool[from0 + best - 1];
      out.push({ at: said[i].at, span: { row: a.row, c0: a.col, c1: b.col + b.text.length } });
    }
    i += Math.max(1, best);
  }
  return out;
}

const lineSpan = (lines: string[], row: number): Span => ({ row, c0: lines[row].search(/\S/), c1: lines[row].trimEnd().length });

/** A line in the pieces a reader takes at a time: words of code, short ones joined. */
export function chunks(lines: string[], row: number): Span[] {
  const out: Span[] = [];
  for (const m of lines[row].matchAll(/\S+/g)) {
    const last = out[out.length - 1];
    const c1 = m.index! + m[0].length;
    if (last && last.c1 - last.c0 < 4) last.c1 = c1;
    else out.push({ row, c0: m.index!, c1 });
  }
  return out;
}

/** The marker's stops over a step: what the narration names, and between those the line read on from there, piece by
 *  piece. It never goes back to the start of a line it has read. */
function marksFor(fixed: Mark[], hits: { at: number; span: Span }[], from: number, to: number, reading: Span[], drawn: Layout): Mark[] {
  const marks: Mark[] = [...fixed];
  for (const h of hits) {
    const last = marks[marks.length - 1];
    if (last?.span && last.span.row === h.span.row && last.span.c0 === h.span.c0) continue;
    if (h.at >= from && (!last || h.at - last.at >= 12)) marks.push({ ...h, tone: "read" });
  }
  const out: Mark[] = [];
  const stops = [...marks, { at: to, span: null, tone: "read" as const }];
  let next = 0;
  let clock = from;
  stops.forEach((m, i) => {
    const room = Math.floor((m.at - clock) / PACE) - (i > 0 ? 1 : 0);
    const left = reading.slice(next);
    const n = Math.min(room, left.length);
    if (n > 0) {
      // As many stops as there is time for; the pieces of a line that do not get their own are read together.
      const pace = Math.min(PACE_MAX, (m.at - clock) / (n + (i > 0 ? 1 : 0)));
      for (let k = 0; k < n; k++) {
        const group = left.slice(Math.round((k * left.length) / n), Math.round(((k + 1) * left.length) / n))
          .filter((s, _, all) => drawn.cells[s.row][s.c0].row === drawn.cells[all[0].row][all[0].c0].row);
        out.push({ at: Math.round(clock + pace * (k + (i > 0 ? 1 : 0))), tone: "read",
          span: { row: group[0].row, c0: group[0].c0, c1: group[group.length - 1].c1 } });
      }
      next = reading.length;
    }
    if (m.span) {
      out.push(m);
      const passed = reading.findIndex((s) => s.row === m.span!.row && s.c0 >= m.span!.c1);
      next = passed >= 0 ? passed : reading.length;
      clock = m.at;
    }
  });
  return out;
}

/** The camera's place on `rows` up close, or on `span` alone when they do not all fit; `rows` null is the whole snippet. */
function shot(at: number, step: PlannedStep, wide: number, rows: number[] | null, span: Span | null): Shot {
  const drawn = rows ? step.after.close : step.after.wide;
  const extra = step.error ? CALLOUT : 0;
  const floor = step.pane ? step.pane.top - 30 : VIEW.bottom;
  const area = floor - VIEW.top - extra;
  const fs = rows ? step.close : Math.min(wide, Math.floor(area / (drawn.total * LINE)));
  const lh = fs * LINE;
  const seen = area / lh;
  const n = drawn.total;
  // A short snippet stands right above its output, so the two read as one thing.
  if (n <= seen) return { at, fs, zoom: rows ? 1 : 0, row: n / 2, y: step.pane ? floor - extra - (n * lh) / 2 : VIEW.top + area / 2 };
  const reach = (rs: number[]) => {
    const lo = Math.min(...rs);
    const hi = Math.max(...rs);
    return [drawn.from[lo], drawn.from[hi] + drawn.count[hi]];
  };
  let [lo, hi] = reach(rows ?? step.lines.map((_, i) => i));
  if (hi - lo > seen) [lo, hi] = reach([(span ?? step.values[step.fresh]?.at ?? { row: rows?.[0] ?? 0 }).row]);
  return { at, fs, zoom: rows ? 1 : 0, row: clamp((lo + hi) / 2, seen / 2, n - seen / 2), y: VIEW.top + area / 2 };
}

function paneFor(output: CodeOutput, at: number, rows: number[], count: number): Pane {
  const longest = Math.max(1, ...output.lines.map((l) => l.length));
  const fs = Math.floor(Math.min(64, 960 / (ADVANCE * longest)));
  const height = 66 + output.lines.length * Math.round(fs * 1.35) + (output.lines.length ? 26 : 6);
  const code = Math.min(count * 72 * LINE, VIEW.bottom - VIEW.top);
  const mid = (VIEW.top + VIEW.bottom) / 2;
  return { ...output, at, rows, fs, height, top: Math.min(VIEW.bottom - height, Math.round(mid + (code + 34 - height) / 2)) };
}

/** The size `rows` are read at up close. `word` is the longest run of characters that must stay on one drawn line. */
export function closeSize(lines: string[], values: Value[], rows: number[], word: number): number {
  const longest = Math.max(...rows.map((r) => layout(lines, values, Infinity).cells[r].reduce((m, c) => Math.max(m, c.col + 1), 0)));
  let most: number = MAX;
  while (colsIn(most) < Math.min(word + 8, LIMITS.maxCols)) most--;
  let fs = most;
  while (fs > UNWRAPPED && colsIn(fs) < longest) fs--;
  if (colsIn(fs) >= longest) return fs;
  const taken = (size: number) => {
    const l = layout(lines, values, colsIn(size));
    return rows.reduce((n, r) => n + l.count[r], 0);
  };
  let best = Math.min(CLOSE_MAX, most);
  for (let size = best - 1; size >= CLOSE_MIN; size--) if (taken(size) < taken(best)) best = size;
  return best;
}

export function plan(cards: CodeCard[], total: number, words: Word[]): Group[] {
  const runs: PlannedStep[][] = [];
  let before: PlannedStep | null = null;
  cards.forEach((card, c) => {
    card.steps.forEach((s, i) => {
      const lines = codeLines(codeAt(card, i));
      const pieces = tokenize(lines.join("\n"), card.lang, "dark");
      const at = s.at;
      const end = card.steps[i + 1]?.at ?? cards[c + 1]?.start ?? total;
      const carries: boolean = !!before && (i > 0 || (before.card.lang === card.lang && sameSnippet(before.pieces, pieces)));
      const prev: PlannedStep | null = carries ? before : null;
      const same = !!prev && prev.lines.join("\n") === lines.join("\n");
      const focus = s.focus ? s.focus.map((n) => n - 1).filter((r) => r < lines.length) : null;
      const rows = focus?.length ? focus : lines.map((_, r) => r).filter((r) => lines[r].trim());

      const out = outputAt(card, i)?.output;
      const held: Pane | null = prev?.pane && out && prev.pane.label === out.label
        && prev.pane.lines.join("\n") === out.lines.join("\n") ? prev.pane : null;
      const pane = out ? held ?? paneFor(out, at, rows, lines.length) : null;
      const sameError = !!s.error && !!prev?.error && prev.error.line === s.error.line && prev.error.text === s.error.text;
      const morph = !!prev && !same;
      const settle = morph ? CHANGE : 8;

      // Values already in place stay; the others fly in, unless output drops at the same time or the step is too short.
      const all = focus ? valuesFor(lines, card.lang, s.focus!, !!pane) : [];
      const stay = all.filter((v) => same && prev!.values.some((o) => o.at.row === v.at.row && o.at.c0 === v.at.c0 && o.text === v.text));
      const land = at + settle + FLY;
      const come = land < end - 15 && !(pane && pane !== held) ? all.filter((v) => !stay.includes(v)) : [];

      const values = [...stay, ...come];
      const about = [...new Set([...rows, ...(s.error ? [s.error.line - 1] : []), ...values.map((v) => v.at.row)])];
      const size = closeSize(lines, values, about, Math.max(...pieces.map((p) => p.text.length), ...values.map((v) => v.text.length)));
      const laid = (vs: Value[]) => ({ wide: layout(lines, vs, Infinity), close: layout(lines, vs, colsIn(size)) });

      // The marker: the characters at fault, the change or the value that lands first, then what is named, then the
      // line read on.
      const fixed: Mark[] = [];
      if (morph) {
        const added = matchPieces(prev!.pieces, pieces).filter((p) => !p.from).map((p) => p.to!);
        const first = added.filter((p) => p.row === added[0].row);
        if (first.length) fixed.push({ at: at + CHANGE - 8, tone: "change",
          span: { row: first[0].row, c0: first[0].col, c1: Math.max(...first.map((p) => p.col + p.text.length)) } });
      }
      if (s.error && !sameError && !morph) {
        const c0 = lines[s.error.line - 1].indexOf(s.error.match);
        if (c0 >= 0) fixed.push({ at: at + 4, tone: "error", span: { row: s.error.line - 1, c0, c1: c0 + s.error.match.length } });
      }
      const lead = come.length ? land : 0;
      const from = Math.min(end, Math.max(at + settle, lead ? lead + 24 : 0));
      const hits = named(words, at - 2, end - 8, pieces, rows, lines)
        .map((h) => ({ ...h, at: Math.max(h.at, at + 2) })).filter((h) => !lead || h.at > lead + 8);
      const marks = marksFor(fixed, hits, from, end - 6, rows.flatMap((r) => chunks(lines, r)), laid(values).close);

      const step: PlannedStep = {
        at, end, card, index: i, lines, pieces, morph, focus, pane, marks, land, values, fresh: stay.length,
        before: laid(stay), after: laid(values), close: size, shots: [],
        error: s.error ? { ...s.error, at: sameError ? prev!.error!.at : at } : null,
      };
      if (prev) runs[runs.length - 1].push(step);
      else runs.push([step]);
      before = step;
    });
  });
  return runs.map((steps) => {
    // The whole snippet's size: one for every version of it.
    const longest = Math.max(...steps.flatMap((s) => s.lines.map((l) => l.length)));
    let wide: number = MAX;
    while (colsIn(wide) < longest) wide--;
    wide = Math.min(wide, Math.floor((VIEW.bottom - VIEW.top) / (Math.max(...steps.map((s) => s.lines.length)) * LINE)));
    // The camera: a new snippet opens on the whole, then in to the lines being read, and to the one the marker is on
    // when they do not all fit.
    steps.forEach((step, i) => {
      const rows = step.focus || step.error ? [...new Set([...(step.focus ?? []),
        ...(step.error ? [step.error.line - 1] : []), ...step.values.map((v) => v.at.row)])] : null;
      if (i === 0) step.shots.push(shot(step.at, step, wide, null, null));
      step.shots.push(shot(i === 0 ? step.at + 12 : step.at, step, wide, rows, step.marks[0]?.span ?? null));
      for (const m of rows ? step.marks : []) {
        const next = shot(m.at - 4, step, wide, rows, m.span);
        const last = step.shots[step.shots.length - 1];
        if (next.at > last.at + 6 && Math.abs(next.row - last.row) > 0.5) step.shots.push(next);
      }
      // A long rest after the line is read goes to a look at the whole snippet.
      const read = (step.marks[step.marks.length - 1]?.at ?? step.at) + REST;
      const back = shot(read, step, wide, null, null);
      if (rows && step.end - read > 40 && back.fs >= LEAST) step.shots.push(back);
    });
    return { start: steps[0].at, end: steps[steps.length - 1].end, lang: steps[0].card.lang, steps };
  });
}

/** The camera at a frame: each move starts where the one before it had got to. */
export function cameraAt(shots: Shot[], frame: number): Shot {
  let cur = shots[0];
  const move = (a: Shot, b: Shot, f: number): Shot => {
    const k = easeInOutCubic(clamp((f - b.at) / MOVE, 0, 1));
    const mix = (x: number, y: number) => x + (y - x) * k;
    return { at: b.at, fs: mix(a.fs, b.fs), zoom: mix(a.zoom, b.zoom), row: mix(a.row, b.row), y: mix(a.y, b.y) };
  };
  for (let i = 1; i < shots.length && shots[i].at <= frame; i++) {
    cur = move(cur, shots[i], Math.min(frame, shots[i + 1]?.at ?? frame));
  }
  return cur;
}
