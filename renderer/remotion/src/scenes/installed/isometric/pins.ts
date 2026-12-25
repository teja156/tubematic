/*
 * Isometric Infographic's pin layout. A pin is a dot on a prop, a leader going
 * up and a rule with a label (and a big number) at its top. Two props that
 * stand close on the board would put their labels on top of each other, so each
 * board's pins are laid out once, for the whole board in view: a pin keeps the
 * side its `side` or the default gives it while that is free, and otherwise
 * takes the other side or rises a label height or more. The layout does not depend on the frame, so a label never jumps when
 * another pin builds or the camera moves. As the camera goes in the props spread
 * apart and a raised label comes down to its place, and pinsAt thins out a label
 * that would leave the frame or stand on the readout or on a newer label.
 */
import { GEOMETRY, TIMING, W, grouped, type Board, type IsometricData, type PropItem } from "./contract";
import { dimOf, liftedAt, subjectsAt, viewAt, type Plan } from "./director";
import { pinAnchor } from "./draw";
import { project } from "./kit";
import { WHOLE, clamp01, cubesAt, easeInOut, featherAt, projAt, ramp, readoutAt, startOf } from "./stage";
import { sizeOf } from "./story";

/** Where a pin's rule and label sit relative to its default place. */
export interface PinSlot {
  right: boolean;
  /** How many label heights the rule rises above its default height. */
  lane: number;
}

export const PIN = { up: 150, rule: 220, laneStep: 122, maxLane: 3, gap: 8, vgap: 20, labelPx: 29, valuePx: 36, unitPx: 24 } as const;

interface Rect { x0: number; y0: number; x1: number; y1: number; line?: true }

// the vertical gap is wider: a lifted prop carries its pin about 18 px higher than the layout assumes
// two thin lines (leaders, rules) crossing or running together are not a clash; a line through a label is
const overlaps = (a: Rect, b: Rect) =>
  !(a.line && b.line) && a.x0 < b.x1 + PIN.gap && b.x0 < a.x1 + PIN.gap && a.y0 < b.y1 + PIN.vgap && b.y0 < a.y1 + PIN.vgap;

/** The title and the readout (with its row of cubes) over the left of the frame: a label there is kept for last. */
const KEEP_OUT: Rect = { x0: 60, y0: GEOMETRY.titleTop, x1: 640, y1: GEOMETRY.bandTop + 30 };
const inFrame = (r: Rect) => r.x0 >= GEOMETRY.safeLeft && r.x1 <= GEOMETRY.safeRight;

/** The label's estimated width: caps at 40 px with letter spacing, the number at 64 px, its unit at 40 px. */
export function labelWidth(label: string, value?: string, unit?: string): number {
  const l = label.length * PIN.labelPx;
  const v = value ? value.length * PIN.valuePx + (unit ? unit.length * PIN.unitPx + 8 : 0) : 0;
  return Math.max(l, v);
}

/** The rects a pin takes at a slot: the label, the leader (thin) and the rule (thin). */
function rects(ax: number, ay: number, w: number, hasValue: boolean, slot: PinSlot): Rect[] {
  const top = ay - PIN.up - slot.lane * PIN.laneStep;
  const rule = slot.right ? PIN.rule : Math.max(PIN.rule, w + 14);
  return [
    textRect(ax, top, w, hasValue, slot.right),
    { x0: ax - 2, y0: top, x1: ax + 2, y1: ay, line: true },
    { x0: slot.right ? ax : ax - rule, y0: top - 2, x1: slot.right ? ax + rule : ax, y1: top + 2, line: true },
  ];
}

/** The rect of a pin's text under its rule at `top`: it stands clear of the leader on either side. */
function textRect(ax: number, top: number, w: number, hasValue: boolean, right: boolean): Rect {
  const left = right ? ax + 14 : ax - 14 - w;
  return { x0: left, y0: top + 4, x1: left + w, y1: top + 52 + (hasValue ? 78 : 0) };
}

/** Where a prop stands on screen, a little inside its outline. */
function bodyRect(data: IsometricData, p: PropItem, pr: { k: number; cx: number; cy: number }): Rect {
  const { half, height } = sizeOf(data, p);
  const [x, y] = project(pr, p.at[0], p.at[1]);
  return { x0: x - 1.4 * half * pr.k, y0: y - height * pr.k, x1: x + 1.4 * half * pr.k, y1: y + 0.5 * half * pr.k };
}

/** What a slot costs a pin: a label height of leader is 1. */
const COST = { flip: 0.6, flipSide: 4.5, title: 3, covers: 6, clash: 40 } as const;

/**
 * One slot per pin of the board, in the pins' order: of every way to place them, the one with the shortest
 * leaders in which no two touch, none leaves the frame, and, as far as there is room, none stands on the title,
 * the readout or another place that has a pin. Of two equal ways, the one that moves a later pin wins.
 */
export function pinLayout(data: IsometricData, b: Board): PinSlot[] {
  const pr = projAt(WHOLE);
  const pins = (b.pins ?? []).map((pin) => {
    const prop = b.props.find((p) => p.id === pin.on);
    const height = prop ? sizeOf(data, prop).height : 0;
    const [x, y] = prop ? project(pr, prop.at[0], prop.at[1]) : [0, 0];
    const right = pin.side ? pin.side === "right" : !(x > W * 0.62);
    const body = prop ? bodyRect(data, prop, pr) : { x0: 0, y0: 0, x1: 0, y1: 0 };
    return { prop, right, body, x, top: y - (height + 0.15) * pr.k, flip: pin.side ? COST.flipSide : COST.flip, w: labelWidth(pin.label, pin.value, pin.unit), hasValue: !!pin.value };
  });
  const options = pins.map((p, i) => {
    if (!p.prop) return [{ slot: { right: p.right, lane: 0 }, rs: [] as Rect[], cost: 0 }];
    const out: { slot: PinSlot; rs: Rect[]; cost: number }[] = [];
    for (let lane = 0; lane <= PIN.maxLane; lane++) {
      for (const right of [p.right, !p.right]) {
        const rs = rects(p.x, p.top, p.w, p.hasValue, { right, lane });
        let cost = (lane + (right === p.right ? 0 : p.flip)) * (1 - 0.01 * i);
        if (!rs.every(inFrame)) cost += COST.clash;
        if (rs.some((r) => overlaps(r, KEEP_OUT))) cost += COST.title;
        for (const q of pins) if (q !== p && q.prop && gapOf(rs[0], q.body) < 0) cost += COST.covers;
        out.push({ slot: { right, lane }, rs, cost });
      }
    }
    return out.sort((x, y) => x.cost - y.cost);
  });
  let best: PinSlot[] = [], bestCost = Infinity;
  const place = (i: number, chosen: (typeof options)[number], cost: number) => {
    if (cost >= bestCost) return;
    if (i === options.length) {
      best = chosen.map((c) => c.slot);
      bestCost = cost;
      return;
    }
    for (const o of options[i]) {
      const clash = chosen.filter((c) => c.rs.some((r) => o.rs.some((q) => overlaps(r, q)))).length;
      place(i + 1, [...chosen, o], cost + o.cost + clash * COST.clash);
    }
  };
  place(0, [], 0);
  return best;
}

/** A pin as it stands at a frame. */
export interface PinState {
  x: number;
  y: number;
  /** How high its rule stands over the prop, and which way it and its text run. */
  up: number;
  rule: number;
  right: boolean;
  /** How far it has built (0..1) and how much of it is shown. */
  built: number;
  alpha: number;
}

/** How far apart two rects stand, in pixels: negative when they overlap. */
const gapOf = (a: Rect, b: Rect) => Math.max(a.x0 - b.x1, b.x0 - a.x1, a.y0 - b.y1, b.y0 - a.y1);

/** What the readout covers at a frame: its number, and the row of cubes under it. */
function readoutRects(data: IsometricData, frame: number): Rect[] {
  const ro = readoutAt(data, frame);
  if (!data.readout || !ro.shown) return [];
  const top = GEOMETRY.readoutTop;
  const cubes = cubesAt(data, frame);
  return [
    { x0: 60, y0: top, x1: 90 + grouped(ro.value).length * 82 + data.readout.unit.length * 44, y1: top + 190 },
    ...(cubes ? [{ x0: 60, y0: top + 215, x1: 60 + cubes * 42, y1: top + 270 }] : []),
  ];
}

/**
 * Every pin of a board at a frame, in the pins' order, null before it builds. A label is shown whole inside
 * the frame's margins and thins out past them, so nothing is ever cut; where two would touch, the newer one
 * stays, and none stands over the place the camera has gone to.
 */
export function pinsAt(data: IsometricData, plan: Plan, slots: PinSlot[], frame: number): (PinState | null)[] {
  const pins = plan.board.pins ?? [];
  const out: (PinState | null)[] = pins.map(() => null);
  const view = viewAt(plan, frame), zoom = view.zoom;
  const wide = clamp01((1.8 - zoom) / 0.6);
  const lifted = liftedAt(plan, frame);
  const readout = readoutRects(data, frame);
  const pr = projAt(view);
  const close = [...subjectsAt(plan, frame)].flatMap(([id, weight]) => {
    const p = plan.board.props.find((q) => q.id === id);
    return p ? [{ id, weight, rect: bodyRect(data, p, pr) }] : [];
  });
  const newer: { rect: Rect; shown: number }[] = [];
  const order = pins.map((_, i) => i).sort((a, c) => pins[c].at - pins[a].at || c - a);
  for (const i of order) {
    const pin = pins[i];
    const prop = plan.board.props.find((p) => p.id === pin.on);
    if (!prop || frame < pin.at) continue;
    const [x, y] = pinAnchor(data, plan, prop, frame);
    const { right, lane } = slots[i];
    const w = labelWidth(pin.label, pin.value, pin.unit);
    const up = PIN.up + lane * PIN.laneStep * wide;
    const text = textRect(x, y - up, w, !!pin.value, right);
    const built = ramp(frame, startOf(pin.at, TIMING.pin), TIMING.pin);
    const inside = Math.min(text.x0 - 60, W - 60 - text.x1, text.y0 - (GEOMETRY.titleTop + 70), GEOMETRY.bandBottom - y);
    // a pin goes with its place when a close view leaves that past the top of the band
    const gone = featherAt(zoom) * clamp01((GEOMETRY.bandTop + 24 - y) / 16);
    let alpha = Math.min(clamp01(1 + inside / 16), 1 - gone);
    for (const r of readout) alpha = Math.min(alpha, clamp01(1 + gapOf(text, r) / 20));
    for (const c of close) if (c.id !== prop.id) alpha = Math.min(alpha, 1 - c.weight * clamp01(-gapOf(text, c.rect) / 20));
    for (const n of newer) alpha = Math.min(alpha, 1 - n.shown * clamp01(-gapOf(text, n.rect) / 20));
    newer.push({ rect: text, shown: alpha * easeInOut((built - 0.4) / 0.4) });
    out[i] = { x, y, up, rule: right ? PIN.rule : Math.max(PIN.rule, w + 14), right, built, alpha: alpha * (1 - 0.5 * dimOf(lifted, pin.on)) };
  }
  return out;
}
