/*
 * One camera for the flat stages (Paper Diorama, Bean Explainer, Night
 * Signal, Editorial Collage): it goes to what the narration names.
 *
 * A style turns its own events into looks: from this frame on, the words are
 * about this box of the stage. The camera pushes in on the box, travels to the
 * next one, steps closer or pulls back out when the words stay on one thing,
 * and holds still in between: it moves only when a look gives it a reason, so
 * a frame between two moves costs what a frame of a fixed stage costs.
 *
 * Pure functions of the data, planned once for a whole shot, so a frame never
 * depends on the frames rendered before it.
 */

/** [left, top, right, bottom] in stage pixels. */
export type Box = readonly [number, number, number, number];

/** What the words are about from a frame on; null is the whole stage. */
export interface Look {
  at: number;
  box: Box | null;
  /** A small beat (a hop), a reason to move only when the camera has long been still. */
  weak?: boolean;
  /** A hit (a stamp slamming in): the camera leaves the last framing early for it. */
  strong?: boolean;
  /** What else stands on the stage then: a framing keeps it out from under the captions when it can. */
  others?: Box[];
}

/** A framing: the stage point (x, y) at the view's centre, at a scale, reached `glide` frames after `at`. */
export interface Framing {
  at: number;
  scale: number;
  x: number;
  y: number;
  glide: number;
}

export interface FollowOptions {
  /** The part of the frame a subject may fill: clear of the captions and the safe edges. */
  view: Box;
  /** The stage's own size: the camera never shows past its edge, unless the stage is `open` (a desk that carries on). */
  stage: readonly [number, number];
  open?: boolean;
  maxScale: number;
  /** How much of the view a subject fills once framed, at most. */
  fill?: number;
  /** Frames a framing is held before the camera may leave it. */
  hold?: number;
  /** Frames a move takes. */
  glide?: number;
  /** The first framing is the first look's, not the whole stage: a cut to a close shot. */
  openClose?: boolean;
  /** Where the captions are drawn, in frame pixels: nothing named in a look's `others` is left under them if a nearby framing avoids it. */
  captions?: Box;
  /** The stage's floor line, and the lowest it may be drawn on the frame: for a style whose captions sit on the floor. */
  floor?: { y: number; lowest: number };
}

/** A framing held this long may be left for a weak look. */
const WEAK_AFTER = 75;

/** A close framing with nothing new in it for this long gives the whole stage back. */
const REST = 80;

/** A framing no closer than this is not worth a move. */
const CLOSER = 1.15;

const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));
const easeInOut = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);

export const unionBox = (a: Box, b: Box): Box =>
  [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3])];

/** A framing at a moment: the stage point (x, y) at the view's centre, at a scale. */
export type View = { scale: number; x: number; y: number };

const centre = (o: FollowOptions): [number, number] => [(o.view[0] + o.view[2]) / 2, (o.view[1] + o.view[3]) / 2];

/** The whole stage as it is laid out: scale 1, nothing moved. */
const wide = (o: FollowOptions): View => ({ scale: 1, x: centre(o)[0], y: centre(o)[1] });

/** The framing of a box: as large as `fill` and `maxScale` allow, never past the
 *  stage's edge, smaller where the floor would push the box out of the view.
 *  When that leaves something else under the captions, the nearest framing that
 *  does not is taken instead, if there is one. Barely closer than the whole
 *  stage is the whole stage. */
export function frameBox(box: Box, o: FollowOptions, closer = 1, others: Box[] = []): View {
  const [cx, cy] = centre(o);
  const w = Math.max(1, box[2] - box[0]), h = Math.max(1, box[3] - box[1]);
  const most = Math.min((o.view[2] - o.view[0]) / w, (o.view[3] - o.view[1]) / h);
  const best = clamp(Math.min((o.fill ?? 0.5) * most * closer, 0.94 * most), 1, o.maxScale * closer);
  const [sw, sh] = o.stage;
  const at = (scale: number, lift: number): View => {
    const floor = o.floor ? o.floor.y - (o.floor.lowest - cy) / scale : -Infinity;
    const x = (box[0] + box[2]) / 2, y = Math.max((box[1] + box[3]) / 2 + lift / scale, floor);
    if (o.open) return { scale, x, y };
    return { scale, x: clamp(x, cx / scale, sw - (sw - cx) / scale), y: clamp(y, cy / scale, sh - (sh - cy) / scale) };
  };
  const cap = o.captions;
  const covers = (v: View) => !!cap && others.some((b) => {
    const [l, t, r, d] = onFrame(b, v, o);
    return l < cap[2] && r > cap[0] && t < cap[3] && d > cap[1];
  });
  const tries = [1, 0.9, 1.12, 0.8, 0.7, 0.6].flatMap((k) =>
    (cap ? [0, 110, -110, 220, -220, 330, -330] : [0]).map((lift) => at(clamp(best * k, 1, o.maxScale * closer * 1.12), lift)))
    .filter((v) => holds(box, v, o));
  const f = tries.find((v) => !covers(v)) ?? tries[0];
  return !f || f.scale < CLOSER ? wide(o) : f;
}

/** Where a stage box is on the frame under a framing. */
export function onFrame(box: Box, f: View, o: FollowOptions): Box {
  const [cx, cy] = centre(o);
  return [cx + (box[0] - f.x) * f.scale, cy + (box[1] - f.y) * f.scale, cx + (box[2] - f.x) * f.scale, cy + (box[3] - f.y) * f.scale];
}

function holds(box: Box, f: View, o: FollowOptions): boolean {
  const b = onFrame(box, f, o), slack = 12;
  return b[0] >= o.view[0] - slack && b[1] >= o.view[1] - slack && b[2] <= o.view[2] + slack && b[3] <= o.view[3] + slack;
}

const near = (a: View, b: View) =>
  Math.abs(a.scale / b.scale - 1) < 0.12 && Math.hypot(a.x - b.x, a.y - b.y) * b.scale < 90;

/**
 * The framings of one shot of the stage, from `start` to `end`. A framing is
 * held for `hold` frames; what is named meanwhile is taken in at once when both
 * fit one close framing, and otherwise the camera goes there when the hold is
 * over, unless the words have moved on to something else in view. A look at what
 * is already framed steps closer once, then pulls back to the whole stage: the
 * words stay, the shot size changes. A close framing with nothing new to show
 * pulls back too, so what comes in next is seen coming in.
 */
export function planFollow(looks: Look[], start: number, end: number, o: FollowOptions): Framing[] {
  const hold = o.hold ?? 48, glide = o.glide ?? 15, together = 14;
  const sorted = [...looks].sort((a, b) => a.at - b.at);
  const first = sorted[0];
  const opens = !!first?.box && first.at <= start + 2;
  const close = !!o.openClose && opens;
  const opening = close ? frameBox(first.box!, o, 1, first.others) : wide(o);
  // `plain` is the framing before any step closer: what a later look at the same thing is compared with
  let last: Framing & { box: Box | null; steps: number; plain: View } =
    { at: start, glide: 0, steps: 0, box: close ? first.box : null, plain: opening, ...opening };
  const out = [last];
  // the opening subject is shown in its place first; the camera goes to it when nothing else is named by then
  let pending = (opens && !close ? first : null) as Look | null;

  const go = (look: Look, at: number) => {
    const plain = look.box ? frameBox(look.box, o, 1, look.others) : wide(o);
    let to = plain;
    let steps = 0;
    if (look.box && near(plain, last.plain)) {
      steps = last.steps + 1;
      to = steps === 1 ? frameBox(look.box, o, 1.25, look.others) : wide(o);
      if (near(to, last)) to = wide(o);
    }
    if (near(to, last)) return;
    last = { at, glide, steps: steps > 1 ? 0 : steps, box: to.scale === 1 ? null : look.box, plain: to.scale === 1 ? wide(o) : plain, ...to };
    out.push(last);
  };

  const rest = (until: number) => {
    if (last.box && until - last.at > REST + 20) go({ at: last.at + REST, box: null }, last.at + REST);
  };
  const freeAt = (look: Look): number => last.at + (look.strong ? hold / 2 : hold);
  for (const look of opens ? sorted.slice(1) : sorted) {
    if (pending) {
      const spare = look.at - freeAt(pending);
      // time enough for what was named before, or it is not even in the picture
      if (spare >= (look.strong ? hold / 2 : together) || (spare >= 0 && !look.strong && pending.box && !holds(pending.box, last, o))) {
        go(pending, freeAt(pending));
        pending = null;
      }
    }
    if (!look.box && !last.box) {
      // the whole stage is wanted and already there: it is held afresh, and what was waiting waits on
      if (look.strong) pending = null;
      if (look.at < last.at + last.glide) continue;     // on its way out already: a second reason does not cut the move short
      last = { ...last, at: look.at, glide: 0 };
      out.push(last);
      continue;
    }
    if (look.weak && (pending || look.at - last.at < WEAK_AFTER)) continue;
    if (!pending) rest(look.at);
    if (look.at >= freeAt(look)) {
      pending = null;
      go(look, look.at);
      continue;
    }
    if (last.box && look.box && look.at - last.at < together) {
      const both = unionBox(last.box, look.box), f = frameBox(both, o, 1, look.others);
      if (f.scale >= 1.3) {
        Object.assign(last, f, { box: both, plain: f });
        continue;
      }
      if (look.strong) {
        // a hit right behind another word: the move under way goes to the hit instead
        const hit = frameBox(look.box, o, 1, look.others);
        Object.assign(last, hit, { box: hit.scale === 1 ? null : look.box, plain: hit });
        continue;
      }
    }
    pending = look;
  }
  if (pending && freeAt(pending) < end - glide - 10) go(pending, freeAt(pending));
  rest(end - 20);
  return out.map(({ at, scale, x, y, glide: g }) => ({ at, scale, x, y, glide: g }));
}

/** The camera at a frame: resting on a framing, or on its way to it from the one before. */
export function followAt(plan: Framing[], frame: number): View & { moving: boolean } {
  let k = 0;
  plan.forEach((f, i) => {
    if (frame >= f.at) k = i;
  });
  const to = plan[k];
  const t = k === 0 || to.glide <= 0 ? 1 : clamp((frame - to.at + 1) / to.glide, 0, 1);
  if (t >= 1) return { scale: to.scale, x: to.x, y: to.y, moving: false };
  const from = plan[k - 1], e = easeInOut(t);
  return { scale: from.scale * (to.scale / from.scale) ** e, x: from.x + (to.x - from.x) * e, y: from.y + (to.y - from.y) * e, moving: true };
}

/** The transform (origin 0 0) that shows a framing, or undefined for the stage as
 *  it is laid out; `unit` is "px" for CSS and "" for an SVG transform attribute. */
export function followTransform(f: View, o: FollowOptions, unit: "px" | "" = "px"): string | undefined {
  const [cx, cy] = centre(o);
  const x = cx - f.x * f.scale, y = cy - f.y * f.scale;
  if (f.scale === 1 && Math.abs(x) < 0.05 && Math.abs(y) < 0.05) return undefined;
  return `translate(${x.toFixed(2)}${unit}, ${y.toFixed(2)}${unit}) scale(${f.scale.toFixed(4)})`;
}

/** How much of a piece of text to show: 0 when the framing cuts it at the frame's edge, 1 when it is clear of it.
 *  Text half off the frame reads as a mistake; a prop half off the frame reads as a close shot. */
export function clearOfEdge(box: Box, f: View, o: FollowOptions, margin = 20): number {
  const b = onFrame(box, f, o), [w, h] = o.stage;
  const room = Math.min(b[0], b[1], w - b[2], h - b[3]) - margin;
  return clamp(room / 24 + 1, 0, 1);
}
