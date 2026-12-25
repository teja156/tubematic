/*
 * The Code Walkthrough video: one code editor that fills the frame above the
 * captions, and a camera that reads it. It opens on a whole snippet, goes in to
 * the lines the narration is about, and moves a marker to each thing as it is
 * named. A name is swapped for its value by the value itself, flying in from
 * where it is written. A change types in where the old code was, an error opens
 * under its line, and what the code prints drops out of the line that prints it.
 *
 * plan.ts works all of that out from the cards and the words; this file draws
 * one frame of the plan.
 */
import React, { useMemo } from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { ADVANCE, BAND, HEADER_RIGHT, LAYOUT, TIMING, WALKTHROUGH, type CodeCard, type CodeScenesData } from "./contract";
import { fitFontSize } from "../fitText";
import { MONO, SANS, useCodeFonts } from "./fonts";
import { easeInOutCubic, matchPieces, type Pair } from "./morph";
import {
  CALLOUT, CHANGE, FALL, FLY, LINE, MOVE, OPEN, VIEW, cameraAt, gutterFor, plan,
  type Group, type Layouts, type Mark, type Pane, type PlannedStep, type Word,
} from "./plan";
import { PALETTES, type Palette } from "./tokens";
import type { Span } from "./values";

export const clamp01 = (v: number) => Math.max(0, Math.min(1, v));
export const easeOut = (t: number) => 1 - Math.pow(1 - clamp01(t), 3);
const P = PALETTES.dark;
const TONES: Record<Mark["tone"], string> = { read: P.focusEdge, error: P.error, change: "#7FD1B9" };
/** Lines the step is not about: quiet, and still readable. */
const DIM = 0.42;
/** The top of the code's window: what scrolls up goes under the title bar. */
const WINDOW = LAYOUT.cardY + LAYOUT.titleH;

export function Walkthrough({ cards, total, words }: { cards: CodeCard[]; total: number; words: Word[] }) {
  useCodeFonts("CodeScenes");
  const frame = useCurrentFrame();
  const groups = useMemo(() => plan(cards, total, words), [cards, total, words]);
  if (groups.length === 0) return <AbsoluteFill style={{ background: P.canvas }} />;
  const g = Math.max(0, groups.filter((x) => x.start <= frame).length - 1);
  const group = groups[g];
  const step = group.steps[stepAt(group, frame)];
  const out = 1 - (frame - group.start) / WALKTHROUGH.fade;
  return (
    <AbsoluteFill style={{ background: P.canvas, overflow: "hidden" }}>
      <Header data={step.card} si={step.index} since={frame - step.at} P={P} />
      <div style={{ position: "absolute", left: 0, top: LAYOUT.cardY, width: 1080, height: BAND.bottom - LAYOUT.cardY,
        background: P.card }}>
        <div style={{ height: LAYOUT.titleH, background: P.chrome, display: "flex", alignItems: "center", paddingLeft: LAYOUT.cardX }}>
          {P.dots.map((c) => (
            <div key={c} style={{ width: 16, height: 16, borderRadius: 8, background: c, marginRight: 12 }} />
          ))}
          <div style={{ marginLeft: 18, fontFamily: MONO, fontWeight: 500, fontSize: 32, color: P.muted }}>{step.card.file ?? ""}</div>
        </div>
      </div>
      <div style={{ position: "absolute", left: 0, top: WINDOW, width: 1080, height: BAND.bottom - WINDOW, overflow: "hidden" }}>
      <div style={{ position: "absolute", left: 0, top: -WINDOW, width: 1080, height: BAND.bottom }}>
        {g > 0 && out > 0 ? (
          <AbsoluteFill style={{ opacity: out }}>
            <Editor group={groups[g - 1]} frame={group.start - 1} />
          </AbsoluteFill>
        ) : null}
        <Editor group={group} frame={frame} enter={g > 0} />
      </div>
      </div>
    </AbsoluteFill>
  );
}

function stepAt(group: Group, frame: number): number {
  return Math.max(0, group.steps.filter((s) => s.at <= frame).length - 1);
}

function Editor({ group, frame, enter = false }: { group: Group; frame: number; enter?: boolean }) {
  const shots = useMemo(() => group.steps.flatMap((s) => s.shots), [group]);
  const si = stepAt(group, frame);
  const step = group.steps[si];
  const prev: PlannedStep | undefined = group.steps[si - 1];
  const since = frame - step.at;
  const cam = cameraAt(shots, frame);
  const fs = cam.fs;
  const lh = fs * LINE;
  const adv = fs * ADVANCE;
  const codeLeft = VIEW.left + gutterFor(fs);

  // Where a character is drawn: between the whole view's line and the wrapped one up close, between the code before a
  // value lands and after, and between the last step's and this one's.
  const landed = step.values.length > step.fresh ? easeOut((frame - step.land + 4) / OPEN) : 1;
  const came = easeInOutCubic(clamp01(since / MOVE));
  type Place = { row: number; col: number };
  const mix = (a: Place, b: Place, k: number): Place => ({ row: a.row + (b.row - a.row) * k, col: a.col + (b.col - a.col) * k });
  const inLayouts = (l: Layouts, row: number, col: number) => mix(l.wide.cells[row][col], l.close.cells[row][col], cam.zoom);
  const now = (row: number, col: number) => mix(inLayouts(step.before, row, col), inLayouts(step.after, row, col), landed);
  const old = (row: number, col: number) => inLayouts(prev!.after, row, col);
  const cell = (row: number, col: number) => (prev && !step.morph && came < 1 ? mix(old(row, col), now(row, col), came) : now(row, col));
  /** A line's first drawn line and how many it takes. */
  const extent = (row: number) => {
    const at = (l: Layouts, key: "from" | "count") => l.wide[key][row] + (l.close[key][row] - l.wide[key][row]) * cam.zoom;
    const both = (key: "from" | "count") => {
      const v = at(step.before, key) + (at(step.after, key) - at(step.before, key)) * landed;
      return prev && !step.morph ? at(prev.after, key) + (v - at(prev.after, key)) * came : v;
    };
    return { from: both("from"), count: both("count") };
  };

  // The error callout opens under its line and pushes the lines below it down.
  const err = step.error ?? prev?.error ?? null;
  const open = step.error ? (step.error.at < step.at ? 1 : easeOut(since / TIMING.callout)) : err ? 1 - easeOut(since / TIMING.callout) : 0;
  /** The screen place of a drawn line, for a character of code line `row`. */
  const top = (drawn: number, row: number) => cam.y + (drawn - cam.row) * lh + (lh - fs) / 2 + (err && row >= err.line ? open * CALLOUT : 0);
  const left = (col: number) => codeLeft + col * adv;
  const box = (s: Span) => {
    // The box round a stretch of a line, over every drawn line it takes.
    const cells = Array.from({ length: s.c1 - s.c0 }, (_, i) => cell(s.row, s.c0 + i));
    const cols = cells.map((c) => c.col);
    return { left: left(Math.min(...cols)), right: left(Math.max(...cols) + 1), top: top(cells[0].row, s.row),
      bottom: top(cells[cells.length - 1].row, s.row) + fs };
  };

  const paneIn = step.pane ? easeOut((frame - step.pane.at) / 14) : prev?.pane ? 1 - easeOut(since / 10) : 0;
  const pane: Pane | null = step.pane ?? prev?.pane ?? null;
  const floor = pane ? VIEW.bottom - (VIEW.bottom - pane.top) * paneIn : VIEW.bottom;

  /** Nothing is cut through at the window's edge: a line fades as it reaches it. */
  const inView = (y: number) => clamp01((y - VIEW.top) / (lh * 0.4) + 1) * clamp01((floor - y - fs) / (lh * 0.3));
  // A new snippet's lines arrive one after another.
  const arrived = (row: number) => (enter ? easeOut((frame - group.start - row * 1.5) / 8) : 1);

  const pairs = useMemo(() => (step.morph && prev ? matchPieces(prev.pieces, step.pieces) : null), [step, prev]);
  const drawn: Drawn[] = pairs && since < CHANGE ? changeAt(pairs, since / CHANGE, old, now)
    : step.pieces.map((p, i) => ({ key: `s${i}`, text: p.text, color: p.color, line: p.row, col: p.col, place: cell(p.row, p.col), opacity: 1 }));
  const typed = step.card.steps[0].reveal === "type" && si === 0 ? step.lines[0].length + since / TIMING.typePerChar : Infinity;
  const before = useMemo(() => step.lines.map((_, r) => step.lines.slice(0, r).join("").length), [step]);

  const about = (s: PlannedStep | undefined, row: number) =>
    !s?.focus || s.focus.includes(row) || s.values.some((v) => v.at.row === row) ? 1 : DIM;
  const kFocus = easeOut(since / TIMING.focus);
  // A snippet opens fully lit; the rest dims as the camera goes in.
  const light = (row: number) => (prev ? about(prev, row) * (1 - kFocus) + about(step, row) * kFocus
    : 1 + (about(step, row) - 1) * easeOut((since - 12) / TIMING.focus));
  // Of several highlighted lines, the one being read is the brighter.
  const mi = step.marks.filter((m) => m.at <= frame).length - 1;
  const reading = (row: number) => {
    if ((step.focus?.length ?? 0) < 2 || mi < 0) return 0;
    const k = easeOut((frame - step.marks[mi].at) / 9);
    return (step.marks[mi].span?.row === row ? k : 0) + (step.marks[mi - 1]?.span?.row === row ? 1 - k : 0);
  };
  const errRow = err ? err.line - 1 : 0;
  const errCol = err ? (step.error ? step : prev!).lines[errRow].indexOf(err.match) : -1;
  const errExtent = err && errRow < step.lines.length ? extent(errRow) : { from: 0, count: 1 };
  // The values on show: this step's, and the last step's while they leave.
  const gone = !step.morph && came < 1 ? (prev?.values ?? []).filter((o) => !step.values.some((v) => v.at.row === o.at.row && v.at.c0 === o.at.c0)) : [];
  const chips = [
    ...step.values.map((v, i) => ({ v, k: i < step.fresh ? 1 : landed, t: i < step.fresh ? 1 : (frame - step.land + FLY) / FLY })),
    ...gone.map((v) => ({ v, k: 1 - came, t: 1 })),
  ];

  return (
    <>
      {step.lines.map((_, row) => {
        const { from, count } = extent(row);
        const y = top(from, row);
        const on = (step.focus?.includes(row) ? kFocus : 0) + (prev?.focus?.includes(row) ? 1 - kFocus : 0);
        const barTop = Math.max(VIEW.top - 14, y - (lh - fs) / 2);
        const barBottom = Math.min(floor, y - (lh - fs) / 2 + count * lh);
        return (
          <React.Fragment key={row}>
            {on > 0.01 && barBottom > barTop ? (
              <div style={{ position: "absolute", left: 0, width: 1080, top: barTop, height: barBottom - barTop,
                background: `rgba(255,255,255,${0.07 + 0.11 * reading(row)})`,
                borderLeft: `8px solid ${P.focusEdge}`, boxSizing: "border-box", opacity: Math.min(1, on) }} />
            ) : null}
            {inView(y) > 0 ? (
              <div style={{ position: "absolute", left: VIEW.left - 16, width: gutterFor(fs) - 12, textAlign: "right", top: y + fs * 0.13,
                fontFamily: MONO, fontWeight: 500, fontSize: fs * 0.74, lineHeight: `${fs * 0.74}px`,
                color: on > 0.5 ? P.text : P.lineNo, opacity: inView(y) * arrived(row) }}>{row + 1}</div>
            ) : null}
          </React.Fragment>
        );
      })}

      <Marker step={step} frame={frame} box={box} fs={fs} floor={floor} />

      {drawn.map((d) => {
        const y = top(d.place.row, d.line);
        const chip = chips.find((c) => c.v.at.row === d.line && d.col >= c.v.at.c0 && d.col < c.v.at.c1);
        const op = d.opacity * light(d.line) * arrived(d.line) * (chip ? 1 - chip.k : 1) * inView(y) * (before[d.line] + d.col < typed ? 1 : 0);
        return op < 0.01 ? null : <Code key={d.key} left={left(d.place.col)} top={y} fs={fs} color={d.color} opacity={op} text={d.text} />;
      })}

      {err && errCol >= 0 && open > 0.01 && !step.morph ? <Squiggle {...box({ row: errRow, c0: errCol, c1: errCol + err.match.length })} open={open} /> : null}
      {err && open > 0.01 ? (
        <div style={{ position: "absolute", left: codeLeft - 20, width: VIEW.right - codeLeft + 20,
          top: top(errExtent.from + errExtent.count - 1, errRow) + fs * 1.3, height: (CALLOUT - 14) * open, overflow: "hidden",
          background: "#4A1D30", borderLeft: `8px solid ${P.error}`, boxSizing: "border-box", opacity: Math.min(1, open * 1.5) }}>
          <div style={{ padding: "0 22px", fontFamily: SANS, fontWeight: 700, color: P.errorText, whiteSpace: "nowrap",
            lineHeight: `${CALLOUT - 14}px`, fontSize: fitFontSize(err.text, VIEW.right - codeLeft - 40, 48, LAYOUT.calloutMinFont) }}>
            {err.text}
          </div>
        </div>
      ) : null}

      {chips.map(({ v, k, t }, i) => {
        const to = cell(v.at.row, v.at.c0);
        const y = top(to.row, v.at.row);
        if (t >= 1) return <Chip key={i} left={left(to.col)} top={y} fs={fs} text={v.text} opacity={k * inView(y)} />;
        const from = cell(v.src.row, v.src.c0);
        const sy = Math.max(VIEW.top, Math.min(floor - fs, top(from.row, v.src.row)));
        const e = clamp01(t) * clamp01(t) * (3 - 2 * clamp01(t));
        return (
          <Chip key={i} left={left(from.col + (to.col - from.col) * e)} top={sy + (y - sy) * e - Math.sin(Math.PI * e) * fs * 0.8} fs={fs}
            text={v.text} opacity={clamp01((t + 0.35) / 0.25)} />
        );
      })}

      {pane && paneIn > 0.01 ? <Output pane={pane} top={floor} frame={step.pane ? frame : Infinity} from={(row) => {
        const { from, count } = extent(Math.min(row, step.lines.length - 1));
        return { left: codeLeft, top: top(from + count - 1, row), fs };
      }} /> : null}
    </>
  );
}

type Drawn = { key: string; text: string; color: string; line: number; col: number; place: { row: number; col: number }; opacity: number };

/** A change: what goes turns red and fades, what stays glides, then what is new types in, left to right. */
function changeAt(pairs: Pair[], t: number, old: (row: number, col: number) => { row: number; col: number },
  now: (row: number, col: number) => { row: number; col: number }): Drawn[] {
  const k = easeInOutCubic(clamp01((t - 0.15) / 0.45));
  const fresh = pairs.filter((p) => !p.from).length;
  let n = 0;
  return pairs.map(({ from, to }, i) => {
    if (from && to) {
      const a = old(from.row, from.col);
      const b = now(to.row, to.col);
      return { key: `m${i}`, text: to.text, color: to.color, line: to.row, col: to.col, opacity: 1,
        place: { row: a.row + (b.row - a.row) * k, col: a.col + (b.col - a.col) * k } };
    }
    if (from) return { key: `r${i}`, text: from.text, color: P.errorText, line: from.row, col: -1, place: old(from.row, from.col), opacity: 1 - clamp01(t / 0.35) };
    return { key: `a${i}`, text: to!.text, color: to!.color, line: to!.row, col: to!.col, place: now(to!.row, to!.col), opacity: t > 0.55 + (0.4 * n++) / fresh ? 1 : 0 };
  });
}

const Code: React.FC<{ left: number; top: number; fs: number; color: string; opacity: number; text: string }> = ({
  left, top, fs, color, opacity, text,
}) => (
  <div style={{ position: "absolute", left, top, fontFamily: MONO, fontWeight: 500, fontSize: fs, lineHeight: `${fs}px`,
    whiteSpace: "pre", color, opacity }}>{text}</div>
);

/** A value, on its way or in its name's place. */
const Chip: React.FC<{ left: number; top: number; fs: number; text: string; opacity: number }> = ({ left, top, fs, text, opacity }) => (
  <div style={{ position: "absolute", left: left - 4, top: top - fs * 0.14, padding: `${fs * 0.14}px 4px`, borderRadius: fs * 0.16,
    background: "#F2C14E", color: "#1D1829", fontFamily: MONO, fontWeight: 500, fontSize: fs, lineHeight: `${fs}px`,
    whiteSpace: "pre", opacity }}>{text}</div>
);

/** The box round the thing being read: it glides from one to the next, and lets go once the line is read. */
const Marker: React.FC<{
  step: PlannedStep;
  frame: number;
  box: (s: Span) => { left: number; right: number; top: number; bottom: number };
  fs: number;
  floor: number;
}> = ({ step, frame, box, fs, floor }) => {
  const i = step.marks.filter((m) => m.at <= frame).length - 1;
  const mark = step.marks[i];
  if (!mark?.span) return null;
  const last = step.marks[i - 1]?.span;
  const k = easeOut((frame - mark.at) / 9);
  const b = box(mark.span);
  const a = last ? box(last) : b;
  const mix = (p: number, q: number) => p + (q - p) * k;
  const top = Math.max(VIEW.top - 10, mix(a.top, b.top) - fs * 0.2);
  const bottom = Math.min(floor, mix(a.bottom, b.bottom) + fs * 0.2);
  const left = mix(a.left, b.left) - 8;
  const opacity = (last ? 1 : k) * (step.marks[i + 1] ? 1 : 1 - clamp01((frame - mark.at - 60) / 10));
  if (bottom - top < fs * 0.5 || opacity < 0.01) return null;
  return (
    <div style={{ position: "absolute", left, width: mix(a.right, b.right) + 8 - left, top, height: bottom - top, boxSizing: "border-box",
      borderRadius: fs * 0.2, border: `4px solid ${TONES[mark.tone]}`, background: `${TONES[mark.tone]}38`, opacity }} />
  );
};

const Squiggle: React.FC<{ left: number; right: number; bottom: number; open: number }> = ({ left, right, bottom, open }) => (
  <div style={{ position: "absolute", left, top: bottom + 4, width: (right - left) * clamp01(open * 1.4), height: 12, overflow: "hidden" }}>
    <svg width={right - left} height={12} style={{ display: "block" }}>
      <path d={wave(right - left)} fill="none" stroke={P.error} strokeWidth={5} />
    </svg>
  </div>
);

/** What the code prints: the pane comes up and each line drops into it out of the line that prints it. */
const Output: React.FC<{ pane: Pane; top: number; frame: number; from: (row: number) => { left: number; top: number; fs: number } }> = ({
  pane, top, frame, from,
}) => (
  <>
    <div style={{ position: "absolute", left: 24, top, width: 1032, height: pane.height, background: "#0E0C14", borderRadius: 26,
      border: `3px solid ${P.focusEdge}`, boxSizing: "border-box" }}>
      <div style={{ height: 62, display: "flex", alignItems: "center", justifyContent: "space-between", padding: "0 30px",
        fontFamily: SANS, fontWeight: 600, fontSize: 34, color: P.muted, letterSpacing: 1 }}>
        <span>OUTPUT</span>
        {pane.label ? <span style={{ color: P.accent, fontWeight: 700 }}>{pane.label}</span> : null}
      </div>
    </div>
    {pane.lines.map((line, i) => {
      const k = easeOut((frame - pane.at - 6 - i * 9) / FALL);
      if (k <= 0) return null;
      const a = from(pane.rows.length === pane.lines.length ? pane.rows[i] : pane.rows[pane.rows.length - 1]);
      const y = top + 66 + i * Math.round(pane.fs * 1.35);
      return <Code key={i} left={a.left + (56 - a.left) * k} top={a.top + (y - a.top) * k} fs={a.fs + (pane.fs - a.fs) * k}
        color={P.text} opacity={clamp01(k * 3)} text={line} />;
    })}
  </>
);

export function wave(width: number): string {
  const step = 8;
  let d = `M0 6`;
  for (let x = 0, up = true; x < width; x += step, up = !up) d += ` Q${x + step / 2} ${up ? 0 : 12} ${x + step} 6`;
  return d;
}

export const Header: React.FC<{ data: CodeScenesData; si: number; since: number; P: (typeof PALETTES)[Palette] }> = ({
  data, si, since, P,
}) => {
  const steps = data.steps;
  const n = steps.length;
  const label = steps[si]?.label;
  const segW = n > 1 ? (LAYOUT.cardW - (n - 1) * 14) / n : LAYOUT.cardW;
  return (
    <>
      <div style={{ position: "absolute", left: LAYOUT.cardX, top: BAND.top, width: HEADER_RIGHT - LAYOUT.cardX, height: LAYOUT.headerH,
        display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <div style={{ fontFamily: SANS, fontWeight: 700, fontSize: 40, letterSpacing: 2, color: P.accent,
          textTransform: "uppercase", whiteSpace: "nowrap" }}>
          {data.tag ?? ""}
        </div>
        {n > 1 || label ? (
          <div style={{ fontFamily: SANS, fontWeight: 600, fontSize: 36, color: P.muted, whiteSpace: "nowrap" }}>
            {n > 1 ? <span style={{ color: P.text, fontWeight: 700 }}>{`${si + 1}/${n}`}</span> : null}
            {label ? `${n > 1 ? " · " : ""}${label}` : ""}
          </div>
        ) : null}
      </div>
      {n > 1
        ? steps.map((s, i) => {
          const fill = i < si ? 1 : i === si ? easeOut(since / 10) : 0;
          return (
            <div key={i} style={{ position: "absolute", left: LAYOUT.cardX + i * (segW + 14), top: LAYOUT.progressY,
              width: segW, height: 6, borderRadius: 3, background: P.track, overflow: "hidden" }}>
              <div style={{ width: `${fill * 100}%`, height: 6, background: P.fill }} />
            </div>
          );
        })
        : null}
    </>
  );
};
