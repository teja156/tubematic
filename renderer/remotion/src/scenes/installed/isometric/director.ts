/*
 * Isometric Infographic's camera. The config says what happens and when; this
 * file decides what the camera looks at, so a video whose config moves the
 * camera little or not at all still goes to each thing as the narration
 * reaches it:
 *
 * - a pin, a landing, a lift, a cutaway or an explode is framed at a size a
 *   phone shows well, closer for what is inside than for the place itself;
 * - a mover is followed along its route;
 * - the whole board is shown when a board opens, at the legend, at a readout's
 *   red total with nothing else to look at, and when the story rests on one
 *   place for long.
 *
 * The config's own camera moves are played at their frames; the director works
 * around them. planBoard works a board out once, from the config alone, and
 * viewAt reads it at a frame, so every frame renders the same on its own.
 */
import { BOARD, DECOR, GEOMETRY, TIMING, type Board, type IsometricData, type PropItem } from "./contract";
import { project } from "./kit";
import { WHOLE, boardEnd, clamp01, easeInOut, pointAt, projAt, ramp, startOf, type View } from "./stage";
import { hiddenAt, namedProps, sizeOf, travelsOf, type Travel } from "./story";

export interface Shot {
  /** The frame the camera starts to move and how long it takes to get there. */
  at: number;
  frames: number;
  /** The prop it is about, or null for the whole board or a route. */
  subject: string | null;
  /** Where it ends up; a shot that follows a mover moves on with it. */
  view: View;
  follow?: Travel;
  /** The config's own camera move. */
  own?: true;
}

export interface Plan {
  board: Board;
  shots: Shot[];
  /** Each lift with the frame its prop is set down again: once the camera has gone on to something else. */
  lifts: { prop: string; at: number; until: number }[];
  travels: (Travel | null)[];
}

const K = GEOMETRY.k;
/** How many frames before a thing happens the camera sets off, so the viewer sees it happen. */
const LEAD = 18;
/** The shortest time between two moves of the camera, and the longest it stays put before it moves on. */
const HOLD = 60, REST = 105;
/** How late the camera may still set off for something that happened while it was busy. */
const LATE = 40;
/** The closest the camera goes for a place, for a lift and for the inside of a thing. */
const CLOSE = { place: 2.8, lift: 3.1, inside: GEOMETRY.zoomMax } as const;
/** The size that shows a place with what stands around it. */
const AROUND = 1.7;
/** The room over a prop for its pin's leader and text, in pixels. */
const PIN_ROOM = 160;

/** The view that frames a prop: the prop and its pin centred in the band, as large as fits up to `closest`. */
export function viewOf(data: IsometricData, p: PropItem, closest: number, zoom?: number): View {
  const { half, height } = sizeOf(data, p);
  const top = height + 0.15 + (closest === CLOSE.inside ? OPEN_LIFT : 0);
  const room = GEOMETRY.bandBottom - GEOMETRY.bandTop - 20;
  const z = zoom ?? Math.max(1.4, Math.min(closest, (room - PIN_ROOM) / (top + half) / K, 700 / (4 * half * Math.cos(Math.PI / 6)) / K));
  const k = K * z;
  const middle = (GEOMETRY.bandTop + 20 + GEOMETRY.bandBottom) / 2;
  const ground = middle + (PIN_ROOM + (top - half) * k) / 2;
  const d = (ground - projAt(WHOLE).cy - (BOARD / 2) * K) / k;
  return { x: p.at[0] - d, y: p.at[1] - d, zoom: z };
}

/** How far the upper part of a building rises off its ground floor when it is cut away, in tiles at its scale. */
export const OPEN_LIFT = 0.45;

/** The view that frames a stretch of ground, given its points. */
function viewAround(pts: [number, number][]): View {
  const us = pts.map((p) => (p[0] - p[1]) * Math.cos(Math.PI / 6)), vs = pts.map((p) => (p[0] + p[1]) / 2);
  const u = (Math.min(...us) + Math.max(...us)) / 2 / Math.cos(Math.PI / 6), v = (Math.min(...vs) + Math.max(...vs)) / 2;
  const wide = Math.max(1, Math.max(...us) - Math.min(...us)), tall = Math.max(1, Math.max(...vs) - Math.min(...vs));
  return { x: v + u / 2, y: v - u / 2, zoom: Math.max(1.2, Math.min(2.2, 760 / wide / K, 440 / tall / K)) };
}

/** Whether a view shows all of these ground points well inside the band. */
function shows(v: View, pts: [number, number][]): boolean {
  const pr = projAt(v);
  return pts.every((p) => {
    const [x, y] = project(pr, p[0], p[1]);
    return x > 110 && x < 970 && y > GEOMETRY.bandTop + 90 && y < GEOMETRY.bandBottom - 40;
  });
}

const smooth = (t: number) => t * t * (3 - 2 * t);
/** Where a mover is at a frame: it eases off and in, so nothing starts or stops dead. */
export function moverAt(t: Travel, frame: number): [number, number] {
  const k = ramp(frame, t.at, t.end - t.at);
  return pointAt(t.pts, t.acc, t.acc[t.acc.length - 1] * (0.3 * k + 0.7 * smooth(k)));
}

/** The view that follows a mover: a little ahead of it, its corners rounded, held back when it is fast. */
function followView(t: Travel, frame: number): View {
  let x = 0, y = 0;
  for (let f = -10; f <= 14; f += 4) {
    const p = moverAt(t, frame + f);
    x += p[0] / 7;
    y += p[1] / 7;
  }
  const zoom = Math.max(1.5, Math.min(2.3, 13 / ((t.acc[t.acc.length - 1] / (t.end - t.at)) * K)));
  const d = 50 / (K * zoom);
  return { x: x - d, y: y - d, zoom };
}

const targetOf = (s: Shot, frame: number): View => (s.follow ? followView(s.follow, frame) : s.view);

/**
 * From view `a` to view `b`. A move in or out runs as one straight zoom on screen; a pan between two far places
 * draws back on the way, so the viewer sees how they lie.
 */
function glide(a: View, b: View, t: number): View {
  if (t <= 0) return a;
  if (t >= 1) return b;
  const ratio = Math.abs(Math.log(b.zoom / a.zoom));
  const zooming = clamp01((ratio - 0.1) / 0.3);
  const z = a.zoom * (b.zoom / a.zoom) ** t;
  const w = zooming > 0 ? t + zooming * ((1 / a.zoom - 1 / z) / (1 / a.zoom - 1 / b.zoom) - t) : t;
  const far = Math.hypot(b.x - a.x, b.y - a.y) * K * Math.min(a.zoom, b.zoom);
  const back = (1 - zooming) * Math.min(0.4, Math.max(0, far - 300) / 2200);
  return { x: a.x + (b.x - a.x) * w, y: a.y + (b.y - a.y) * w, zoom: Math.max(1, z * (1 - back * Math.sin(Math.PI * t))) };
}

/** Where the camera looks at a frame. A shot that starts while the last one still moves takes over from it without a jump. */
export function viewAt(plan: Plan, frame: number): View {
  const at = (i: number): View => {
    const s = plan.shots[i];
    const t = smooth(ramp(frame, s.at, s.frames));
    return i === 0 || t >= 1 ? targetOf(s, frame) : glide(at(i - 1), targetOf(s, frame), t);
  };
  let i = 0;
  plan.shots.forEach((s, k) => {
    if (frame >= s.at) i = k;
  });
  return at(i);
}

/** How much a prop is the camera's subject at a frame (0..1), changing hands as the camera glides. */
export function subjectsAt(plan: Plan, frame: number): Map<string, number> {
  const out = new Map<string, number>();
  let left = 1;
  for (const s of plan.shots.filter((q) => q.at <= frame).reverse()) {
    const w = left * smooth(ramp(frame, s.at, s.frames));
    if (s.subject) out.set(s.subject, (out.get(s.subject) ?? 0) + w);
    left -= w;
    if (left <= 0) break;
  }
  return out;
}

interface Cue {
  /** The frame the thing happens. */
  hit: number;
  /** The frame the camera would set off for it. */
  want: number;
  /** How much it matters when two things ask for the camera at once. */
  weight: number;
  subject: string | null;
  view: View;
  follow?: Travel;
  /** Go only when the thing is not already on screen. */
  unlessShown?: [number, number][];
}

function cuesOf(data: IsometricData, b: Board, end: number, travels: (Travel | null)[]): Cue[] {
  const cues: Cue[] = [];
  const byId = (id: string | null) => b.props.find((p) => p.id === id);
  const named = namedProps(data, b);
  const place = (id: string, hit: number, closest: number, weight: number, lead = LEAD) => {
    const p = byId(id);
    if (p) cues.push({ hit, want: hit - lead, weight, subject: id, view: viewOf(data, p, closest) });
  };
  for (const p of b.props) {
    if (p.enter === undefined || p.enter <= b.start || hiddenAt(data, b, p, p.enter)) continue;
    const lead = LEAD + TIMING.drop;
    if (named.has(p.id)) place(p.id, p.enter, CLOSE.place, 2, lead);
    else if (!DECOR.includes(p.what)) cues.push({ hit: p.enter, want: p.enter - lead, weight: 0, subject: p.id, view: viewOf(data, p, AROUND + 0.3), unlessShown: [p.at] });
  }
  // what is already there when the board opens is gone to once the whole board has been seen
  const seen = (at: number) => (at > b.start ? at : b.start + LEAD + 24);
  for (const p of b.pins ?? []) place(p.on, seen(p.at), CLOSE.place, p.at > b.start ? 2 : 1);
  for (const l of b.lifts ?? []) place(l.prop, seen(l.at), CLOSE.lift, 2);
  for (const c of [...(b.cutaways ?? []), ...(b.explodes ?? [])]) place(c.prop, seen(c.at), CLOSE.inside, 3);
  travels.forEach((t) => {
    if (t) cues.push({ hit: t.at, want: t.at - LEAD, weight: 3, subject: t.to, view: followView(t, t.end), follow: t, unlessShown: t.acc[t.acc.length - 1] < 1.2 ? t.pts : undefined });
  });
  for (const r of b.routes ?? []) {
    const led = (b.movers ?? []).some((m) => m.route === r.id && m.at < r.at + HOLD + LEAD);
    if (!led) cues.push({ hit: r.at, want: r.at - LEAD, weight: 1, subject: null, view: viewAround(r.points) });
  }
  const alone = (f: number) => !cues.some((c) => c.hit !== f && Math.abs(c.hit - f) < 45);
  const red = data.readout?.steps.find((s) => s.red && s.at > b.start && s.at < end);
  if (red && alone(red.at) && !cues.some((c) => c.hit === red.at)) cues.push({ hit: red.at, want: red.at - LEAD, weight: 2, subject: null, view: WHOLE });
  if (data.legend && data.legend.at > b.start && data.legend.at < end) cues.push({ hit: data.legend.at, want: data.legend.at - LEAD, weight: 4, subject: null, view: WHOLE });
  cues.sort((p, q) => p.want - q.want || q.weight - p.weight);
  // a board whose first event is some way off opens on the place that event is about, if it stands there
  const first = cues[0];
  const p = byId(first?.subject ?? null);
  if (first && p && p.enter === undefined && first.want > seen(b.start) + 20) {
    cues.unshift({ hit: seen(b.start), want: seen(b.start) - LEAD, weight: 1, subject: p.id, view: viewOf(data, p, CLOSE.place) });
  }
  return cues;
}

/** Whether two views are the same picture to a viewer. */
const same = (a: View, b: View) =>
  Math.abs(Math.log(a.zoom / b.zoom)) < 0.06 && Math.hypot(a.x - b.x, a.y - b.y) * K * Math.min(a.zoom, b.zoom) < 60;

const travelFrames = (a: View, b: View) => Math.round(Math.max(26, Math.min(46, 24 + 4 * Math.hypot(a.x - b.x, a.y - b.y))));

function shotsOf(data: IsometricData, b: Board, end: number, travels: (Travel | null)[]): Shot[] {
  const cues = cuesOf(data, b, end, travels);
  const shots: Shot[] = [{ at: b.start, frames: 0, subject: null, view: WHOLE }];
  const last = () => shots[shots.length - 1];
  const settled = (s: Shot) => (s.follow ? Math.max(s.at + s.frames, s.follow.end) : s.at + s.frames);
  const free = (s: Shot) => (s === shots[0] ? s.at + 24 : s.follow ? Math.max(s.at + 45, s.follow.end - LEAD) : s.at + HOLD);
  const add = (at: number, c: { subject: string | null; view: View; follow?: Travel }) => {
    const from = targetOf(last(), at);
    shots.push({ at, frames: travelFrames(from, c.follow ? followView(c.follow, at) : c.view), subject: c.subject, view: c.view, follow: c.follow });
  };

  const own = (b.camera ?? []).map((c) => {
    const p = b.props.find((q) => q.id === c.focus);
    const zoom = c.zoom;
    return { at: c.at, subject: p?.id ?? null, view: p ? viewOf(data, p, CLOSE.place, zoom) : { ...WHOLE, zoom: zoom ?? 1 } };
  });
  const takeOwn = (o: (typeof own)[number]) => {
    // the config's move wins over one the director has only just started
    if (shots.length > 1 && !last().own && o.at - last().at < 30) shots.pop();
    if (!same(targetOf(last(), o.at), o.view)) shots.push({ at: o.at, frames: TIMING.glide, subject: o.subject, view: o.view, own: true });
  };

  cues.forEach((c, i) => {
    while (own.length && own[0].at <= c.want) takeOwn(own.shift()!);
    const at = Math.max(c.want, free(last()));
    while (own.length && own[0].at < at) takeOwn(own.shift()!);
    const start = Math.max(c.want, free(last()));
    if (start > c.hit + LATE || start > end - 30 || (own.length && own[0].at < start + HOLD - 5)) return;
    if (c.follow && c.follow.end - start < LATE) return;
    // something that matters more is due before this one could be read
    if (cues.slice(i + 1).some((n) => n.weight > c.weight && n.want < start + HOLD - 10 && (n.subject !== c.subject || n.follow))) return;
    const now = targetOf(last(), start);
    if (c.unlessShown && shows(now, c.unlessShown)) return;
    // on the same place the camera only goes closer
    if (!c.follow && c.subject && last().subject === c.subject && !last().follow && c.view.zoom < now.zoom * 1.06) return;
    if (!c.follow && same(now, c.view)) return;
    add(start, c);
  });
  own.forEach(takeOwn);

  // A stretch with nothing to go to: the camera draws back to the whole board, on a readout's step if one falls
  // there, and goes in again if the stretch lasts.
  const steps = (data.readout?.steps ?? []).map((s) => s.at);
  const events = [...(b.pins ?? []), ...[...(b.lifts ?? []), ...(b.cutaways ?? []), ...(b.explodes ?? [])].map((e) => ({ on: e.prop, at: e.at }))];
  const out: Shot[] = [];
  let place: Shot | null = null;
  for (let i = 0; i < shots.length; i++) {
    out.push(shots[i]);
    const next = i + 1 < shots.length ? shots[i + 1].at : end + 15;
    for (;;) {
      const s = out[out.length - 1];
      if (s.subject) place = s;
      const still = settled(s);
      if (next - still <= REST) break;
      const step = steps.find((f) => f - LEAD >= still + 30 && f - LEAD <= Math.min(still + REST, next - HOLD));
      const at = step !== undefined ? step - LEAD : still + Math.round(Math.min(REST - 15, (next - still) / 2));
      const wide = same(targetOf(s, at), WHOLE);
      const p = b.props.find((q) => q.id === (place?.subject ?? [...namedProps(data, b)][0]) && (q.enter ?? 0) <= at);
      // the board the legend stands under stays whole
      if (wide && (!p || (data.legend && at >= data.legend.at - HOLD))) break;
      // out to the whole board, unless that is where the camera goes next or this place has more to show: then
      // only as far as the place's surroundings
      const wideNext = !wide && p && ((i + 1 < shots.length && (same(shots[i + 1].view, WHOLE) || shots[i + 1].subject === p.id)) || events.some((e) => e.on === p.id && e.at > at && e.at < next));
      const around = p && viewOf(data, p, CLOSE.place, AROUND);
      const view = p && (wide || (wideNext && same(targetOf(s, at), around!))) ? viewOf(data, p, CLOSE.place) : wideNext ? around! : WHOLE;
      const subject = view === WHOLE ? null : p!.id;
      out.push({ at, frames: travelFrames(targetOf(s, at), view), subject, view });
    }
  }
  return out;
}

function liftsOf(data: IsometricData, b: Board, shots: Shot[]): Plan["lifts"] {
  const lifts = [...(b.lifts ?? [])].sort((a, c) => a.at - c.at);
  return lifts.map((l, i) => {
    const gone = shots.find((s) => s.at >= l.at + 45 && s.subject !== l.prop)?.at ?? Infinity;
    // the legend stands under the whole board in its colours
    const ends = data.legend && data.legend.at > l.at ? data.legend.at : Infinity;
    return { prop: l.prop, at: l.at, until: Math.min(gone, ends, lifts[i + 1]?.at ?? Infinity) };
  });
}

/** How far each lifted prop is up at a frame (0..1): it is set down once the camera has gone on. */
export function liftedAt(plan: Plan, frame: number): Map<string, number> {
  const out = new Map<string, number>();
  for (const l of plan.lifts) {
    if (frame < l.at) continue;
    const up = easeInOut(ramp(frame, startOf(l.at, TIMING.lift), TIMING.lift)) * (1 - easeInOut(ramp(frame, l.until, TIMING.lift)));
    if (up > 0) out.set(l.prop, Math.max(up, out.get(l.prop) ?? 0));
  }
  return out;
}

/** How far everything but `id` has stepped back: the strongest lift of another prop. */
export function dimOf(lifted: Map<string, number>, id: string | null): number {
  let d = 0;
  for (const [prop, up] of lifted) if (prop !== id) d = Math.max(d, up);
  return d;
}

export function planBoard(data: IsometricData, index: number, total: number): Plan {
  const board = data.boards[index];
  const end = boardEnd(data, index, total);
  const travels = travelsOf(data, board, end);
  const shots = shotsOf(data, board, end, travels);
  return { board, shots, lifts: liftsOf(data, board, shots), travels };
}
