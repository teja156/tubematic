/*
 * What the Isometric Infographic scene shows at a frame: which board, the
 * projection a view of the camera gives, how far each prop has dropped in,
 * what is cut away or exploded, and what the readout reads. Where the camera
 * looks is director.ts's. Pure functions, so vitest can pin them without a
 * browser.
 */
import { BOARD, GEOMETRY, LIMITS, TIMING, type IsometricData, type PropItem } from "./contract";

export const clamp01 = (v: number) => Math.max(0, Math.min(1, v));
export const easeInOut = (t: number) => {
  const x = clamp01(t);
  return x < 0.5 ? 4 * x * x * x : 1 - (-2 * x + 2) ** 3 / 2;
};
export const easeOutBack = (t: number) => {
  const x = clamp01(t);
  const c1 = 1.70158, c3 = c1 + 1;
  return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2;
};
export const ramp = (frame: number, at: number, frames: number) => (frames <= 0 ? (frame >= at ? 1 : 0) : clamp01((frame - at) / frames));
/**
 * The frame a pin, a lift, a cutaway, an explode or a route starts changing from. One given frame 0 has
 * finished on the first frame, so the opening frame shows it; mcp/isometric_infographic.py::settle_frames
 * mirrors this.
 */
export const startOf = (at: number, frames: number) => (at === 0 ? -frames : at);

export function boardIndexAt(data: IsometricData, frame: number): number {
  let idx = 0;
  data.boards.forEach((b, i) => {
    if (frame >= b.start) idx = i;
  });
  return idx;
}

export function boardEnd(data: IsometricData, i: number, total: number): number {
  return i + 1 < data.boards.length ? data.boards[i + 1].start : total;
}

export type View = { x: number; y: number; zoom: number };
/** The whole board's centre, in tiles. */
export const WHOLE: View = { x: BOARD / 2, y: BOARD / 2, zoom: 1 };

/** The projection a view gives: tile size and the screen point of tile (0, 0). */
export function projAt(v: View): { k: number; cx: number; cy: number } {
  const G = GEOMETRY;
  const k = G.k * v.zoom;
  // the screen point of the view's centre stays where the board's centre is at zoom 1
  const C30 = Math.cos(Math.PI / 6);
  const centreX = G.cx, centreY = G.cy + (BOARD / 2) * G.k;
  return { k, cx: centreX - (v.x - v.y) * C30 * k, cy: centreY - (v.x + v.y) * 0.5 * k };
}

/**
 * How strongly the board fades out at the top and the foot of its band (0..1). At zoom 1 the whole board
 * is inside the band and nothing fades; a camera that has moved in pushes the board past the band, and a
 * straight cut there reads as a rendering fault.
 */
export const featherAt = (zoom: number) => clamp01((zoom - 1) / 0.1);

/** The pixels over which the board fades out at the top of its band. */
export const FEATHER = 72;

/** Where the board ends at the top: a tall building at the back of the whole board stands higher than the band a close view keeps to. */
export const headAt = (zoom: number) => GEOMETRY.bandTop - 120 * (1 - featherAt(zoom));

/**
 * Where the board ends at the foot and over how many pixels it fades there. The whole board ends above the
 * caption card; one the camera has moved in on runs on behind the card and fades out below it, unless the
 * legend stands there (`legend` 0..1).
 */
export function footAt(zoom: number, legend: number): { y: number; feather: number } {
  const G = GEOMETRY;
  const low = clamp01((zoom - 1) / 0.4) * (1 - clamp01(legend));
  // at rest the foot sits lower than the board's own shadow, so nothing is cut
  return { y: 1420 + (G.bandLow - 1420) * low, feather: FEATHER + 180 * low };
}

/** The board's drift at rest, in pixels; a camera that has moved in holds still, so the board's edge never shows inside the frame. */
export function driftAt(frame: number, zoom: number): { x: number; y: number } {
  const a = 1 - featherAt(zoom);
  return { x: Math.sin(frame / 95) * 5 * a, y: Math.sin(frame / 70 + 1) * 3.5 * a };
}

/**
 * How far a cloud has drifted sideways from its place at a frame, in pixels. It sways about its place at
 * the edge of the board and never crosses it, so a long video does not end with a cloud over the middle.
 */
export const cloudSway = (frame: number, phase: number) => Math.sin(frame / 260 + phase) * 46;

/**
 * How much of a cloud is drawn (0..1) given what stands on the board: it thins out as it nears a prop or
 * a mover and is gone before it covers one. `things` are screen points with a radius; `reach` is the
 * cloud's own radius.
 */
export function cloudAlpha(cloud: [number, number], reach: number, things: { at: [number, number]; r: number }[]): number {
  let a = 1;
  for (const t of things) a = Math.min(a, clamp01((Math.hypot(cloud[0] - t.at[0], cloud[1] - t.at[1]) - reach - t.r) / 60));
  return a;
}

/** A prop's drop: how high above its tile it still is (tiles) and its squash (0 at rest). */
export function dropAt(p: PropItem, frame: number): { lift: number; squash: number; visible: boolean } {
  if (p.enter === undefined) return { lift: 0, squash: 0, visible: true };
  if (frame < p.enter - TIMING.drop) return { lift: 0, squash: 0, visible: false };
  const fall = 1 - ramp(frame, p.enter - TIMING.drop, TIMING.drop);
  const it = frame - p.enter;
  const squash = it >= 0 ? 0.18 * Math.exp(-it / 4.5) * Math.cos(it * 0.62) : 0;
  return { lift: fall * fall * 2.4, squash, visible: true };
}

/** How far a cutaway or an explode on a prop has gone at a frame (0..1), or 0. */
export function effectAt(list: { prop: string; at: number }[] | undefined, id: string, frame: number, frames: number): number {
  // the latest one that has started, whatever order the config lists them in
  const e = (list ?? []).filter((x) => x.prop === id && x.at <= frame).reduce<{ at: number } | undefined>((a, x) => (!a || x.at >= a.at ? x : a), undefined);
  return e ? easeInOut(ramp(frame, startOf(e.at, frames), frames)) : 0;
}

/** A polyline's cumulative lengths. */
export function lengths(pts: [number, number][]): number[] {
  const acc = [0];
  for (let i = 1; i < pts.length; i++) acc.push(acc[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
  return acc;
}

export function pointAt(pts: [number, number][], acc: number[], s: number): [number, number] {
  const total = acc[acc.length - 1];
  const d = Math.max(0, Math.min(total, s));
  for (let i = 1; i < pts.length; i++) {
    if (d <= acc[i] || i === pts.length - 1) {
      const u = (d - acc[i - 1]) / Math.max(1e-6, acc[i] - acc[i - 1]);
      return [pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * u, pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * u];
    }
  }
  return pts[pts.length - 1];
}

/** The readout's value at a frame: rolling from the last step to the current one over TIMING.roll frames. */
export function readoutAt(data: IsometricData, frame: number): { value: number; red: boolean; shown: boolean } {
  const steps = data.readout?.steps ?? [];
  let i = -1;
  steps.forEach((s, k) => {
    if (frame >= s.at) i = k;
  });
  if (i < 0) return { value: 0, red: false, shown: false };
  const from = i === 0 ? 0 : steps[i - 1].value;
  return { value: from + (steps[i].value - from) * easeInOut(ramp(frame, steps[i].at, TIMING.roll)), red: !!steps[i].red, shown: true };
}

/** How many cubes stand under the readout's number at a frame. */
export function cubesAt(data: IsometricData, frame: number): number {
  const ro = readoutAt(data, frame);
  if (!data.readout?.cubes || !ro.shown) return 0;
  return Math.min(LIMITS.maxCubes, Math.ceil(ro.value / Math.max(1, data.readout.cubes.per) - 1e-6));
}
