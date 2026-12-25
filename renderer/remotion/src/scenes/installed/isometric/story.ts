/*
 * What on an Isometric Infographic board is the story and what only dresses it:
 * which props the config names, which are hidden behind another, which changes a
 * viewer sees, and how long each mover takes. The camera (director.ts) follows
 * these, and mcp/isometric_infographic.py mirrors all but the last for its rule
 * that nothing may sit still.
 */
import { DECOR, TIMING, type Board, type IsometricData, type PropItem } from "./contract";
import { footprint, propDef } from "./kit";
import { boardEnd, lengths, pointAt } from "./stage";

/** A prop's size on the board: half its footprint's side and its height, in tiles at its scale. */
export function sizeOf(data: IsometricData, p: PropItem): { half: number; height: number } {
  const def = propDef(p.what, data.customProps ?? []);
  const sc = p.scale ?? 1;
  return { half: (def ? footprint(def.solids) : 0.4) * sc, height: (def?.height ?? 1) * sc };
}

/** How far past a prop's walls a route may end and still lead to it, in tiles. */
const NEAR = 0.7;

/** The prop a route's end leads to: the nearest one whose walls it reaches. */
export function propAt(data: IsometricData, b: Board, end: [number, number]): PropItem | null {
  let best: PropItem | null = null, bestD = Infinity;
  for (const p of b.props) {
    if (DECOR.includes(p.what)) continue;
    const d = Math.max(Math.abs(p.at[0] - end[0]), Math.abs(p.at[1] - end[1])) - sizeOf(data, p).half;
    if (d <= NEAR && d < bestD) {
      best = p;
      bestD = d;
    }
  }
  return best;
}

/** The props the config makes part of the story: pinned, lifted, cut away, exploded, focused, or at a route's end. */
export function namedProps(data: IsometricData, b: Board): Set<string> {
  const out = new Set<string>();
  for (const p of b.pins ?? []) out.add(p.on);
  for (const l of [...(b.lifts ?? []), ...(b.cutaways ?? []), ...(b.explodes ?? [])]) out.add(l.prop);
  for (const c of b.camera ?? []) if (c.focus) out.add(c.focus);
  for (const r of b.routes ?? []) {
    for (const end of [r.points[0], r.points[r.points.length - 1]]) {
      const p = propAt(data, b, end);
      if (p) out.add(p.id);
    }
  }
  return out;
}

/**
 * Whether a prop stands behind taller ones at a frame: at least seven tenths of its outline is covered. The
 * outline is the block its footprint and height make; the view is parallel, so a zoom changes nothing.
 */
export function hiddenAt(data: IsometricData, b: Board, p: PropItem, frame: number): boolean {
  const { half: h, height: H } = sizeOf(data, p);
  const u0 = p.at[0] - p.at[1], v0 = (p.at[0] + p.at[1]) / 2;
  const front = b.props.filter((q) => q.id !== p.id && (q.enter ?? 0) <= frame && q.at[0] + q.at[1] > p.at[0] + p.at[1]).map((q) => {
    const s = sizeOf(data, q);
    return { u: q.at[0] - q.at[1], v: (q.at[0] + q.at[1]) / 2, h: s.half, H: s.height };
  });
  const inside = (u: number, v: number, o: { u: number; v: number; h: number; H: number }) => {
    const du = Math.abs(u - o.u);
    return du <= 2 * o.h && v - o.v >= -o.H - o.h + du / 2 && v - o.v <= o.h - du / 2;
  };
  let all = 0, covered = 0;
  for (let i = 0; i <= 8; i++) {
    for (let j = 0; j <= 8; j++) {
      const u = u0 + (i / 4 - 1) * 2 * h, v = v0 + h - (j / 8) * (H + 2 * h);
      if (!inside(u, v, { u: u0, v: v0, h, H })) continue;
      all++;
      if (front.some((o) => inside(u, v, o))) covered++;
    }
  }
  return all > 0 && covered / all >= 0.7;
}

/**
 * The frames at which a viewer sees something of the story change on a board, sorted, from its start. Left out:
 * a prop landing that nothing names or that stands behind another, a camera move that leaves the config's
 * own view as it was, and a lift, a cutaway or an explode given again to the prop that has it already.
 */
export function changeFrames(data: IsometricData, b: Board): number[] {
  const out = [b.start];
  const named = namedProps(data, b);
  const seen = (id: string, at: number) => {
    const p = b.props.find((q) => q.id === id);
    return !!p && !hiddenAt(data, b, p, at);
  };
  for (const p of b.props) if (p.enter !== undefined && named.has(p.id) && seen(p.id, p.enter)) out.push(p.enter);
  for (const r of b.routes ?? []) out.push(r.at);
  for (const m of b.movers ?? []) out.push(m.at);
  for (const p of b.pins ?? []) out.push(p.at);
  let focus = "", zoom = 1;
  for (const c of b.camera ?? []) {
    const f = c.focus ?? "", z = c.zoom ?? (f ? 0 : 1);
    if (f !== focus || Math.abs(z - zoom) >= 0.2) out.push(c.at);
    focus = f;
    zoom = z;
  }
  for (const list of [b.lifts ?? [], b.cutaways ?? [], b.explodes ?? []]) {
    list.forEach((e, i) => {
      if (list[i - 1]?.prop !== e.prop && seen(e.prop, e.at)) out.push(e.at);
    });
  }
  return [...new Set(out)].sort((a, c) => a - c);
}

/** A mover's journey: its route's points from where it sets off, and the frames it sets off and arrives. */
export interface Travel {
  pts: [number, number][];
  acc: number[];
  at: number;
  end: number;
  /** The prop it arrives at, if its route ends at one. */
  to: string | null;
  /** The frame the same thing sets off again from where it stopped, on its next leg. */
  gone: number;
}

/** How far from a building's walls a mover stops and sets off, in tiles: it never stands in them. */
const CLEAR = 0.25;

/** A route from its start to where it reaches the walls of the prop it ends at. */
function toTheWall(data: IsometricData, b: Board, pts: [number, number][]): [number, number][] {
  const p = propAt(data, b, pts[pts.length - 1]);
  if (!p) return pts;
  const reach = sizeOf(data, p).half + CLEAR;
  const acc = lengths(pts);
  const inside = (q: [number, number]) => Math.max(Math.abs(q[0] - p.at[0]), Math.abs(q[1] - p.at[1])) < reach;
  let s = acc[acc.length - 1];
  while (s > 0 && inside(pointAt(pts, acc, s))) s -= 0.05;
  if (s <= 0) return pts;
  return [...pts.filter((_, i) => acc[i] < s), pointAt(pts, acc, s)];
}

/** Frames a mover takes for a tile when nothing hurries it, and the longest a journey lasts. */
const PER_TILE = 30, LONGEST = 130;

/**
 * Each mover's journey, in the config's order (null for one with no route). It takes TIMING.move frames, and
 * longer when its route is long and nothing else is due: it then arrives as the next thing happens.
 */
export function travelsOf(data: IsometricData, b: Board, end: number): (Travel | null)[] {
  const due = [
    ...changeFrames(data, { ...b, camera: [], props: b.props.map((p) => ({ ...p, enter: undefined })) }),
    ...b.props.filter((p) => p.enter !== undefined && !DECOR.includes(p.what)).map((p) => p.enter! - TIMING.drop),
    end - TIMING.readFrames,
  ].sort((a, c) => a - c);
  const travels = (b.movers ?? []).map((m) => {
    const r = (b.routes ?? []).find((q) => q.id === m.route);
    if (!r) return null;
    const there = toTheWall(data, b, r.points);
    const back = toTheWall(data, b, [...there].reverse());
    const pts = m.back ? back : [...back].reverse();
    const acc = lengths(pts);
    const next = due.find((f) => f >= m.at + TIMING.move) ?? m.at + TIMING.move;
    const wish = Math.min(LONGEST, acc[acc.length - 1] * PER_TILE);
    return { pts, acc, at: m.at, end: m.at + Math.round(Math.max(TIMING.move, Math.min(next - m.at, wish))), to: propAt(data, b, m.back ? r.points[0] : r.points[r.points.length - 1])?.id ?? null, gone: Infinity };
  });
  const movers = b.movers ?? [];
  // where a mover stands at a frame's end and the next one of its kind sets off is one place when it is one building,
  // however wide: the two stop at opposite walls of it
  const startsAt = (m: { route: string; back?: boolean }) => {
    const r = (b.routes ?? []).find((q) => q.id === m.route);
    return r ? propAt(data, b, m.back ? r.points[r.points.length - 1] : r.points[0])?.id ?? null : null;
  };
  travels.forEach((t, i) => {
    const [x, y] = t ? t.pts[t.pts.length - 1] : [0, 0];
    movers.forEach((m, j) => {
      const n = travels[j];
      if (!t || !n || n.at <= t.at || m.what !== movers[i].what || m.color !== movers[i].color) return;
      if (Math.hypot(n.pts[0][0] - x, n.pts[0][1] - y) >= 1.5 && !(t.to && t.to === startsAt(m))) return;
      // it is there when the next leg starts, at half its usual time for the way at the least: a truck never darts
      t.gone = Math.min(t.gone, Math.max(n.at, t.at + TIMING.move / 2));
      t.end = Math.min(t.end, t.gone);
    });
  });
  return travels;
}

/**
 * The stretches in which a viewer sees nothing new, as [from, to] frames: between a board's changes (and the
 * legend and the readout's steps that change its number or its colour) and to its end. The camera's own moves
 * and the things already moving do not count.
 */
export function quietSpans(data: IsometricData, total: number): [number, number][] {
  const spans: [number, number][] = [];
  const steps = data.readout?.steps ?? [];
  const rolls = steps.filter((s, i) => i === 0 || s.value !== steps[i - 1].value || !!s.red !== !!steps[i - 1].red);
  const extra = [...rolls.map((s) => s.at), ...(data.legend ? [data.legend.at] : [])];
  data.boards.forEach((b, i) => {
    const end = boardEnd(data, i, total);
    const frames = [...new Set([...changeFrames(data, b), ...extra.filter((f) => f >= b.start && f < end)])].sort((a, c) => a - c);
    frames.push(end);
    for (let k = 1; k < frames.length; k++) spans.push([frames[k - 1], frames[k]]);
  });
  return spans;
}
