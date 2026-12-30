/*
 * What the Night Signal scene shows at a frame: which scene, whether a glitch
 * tear is running, the slow push, and how far each item, connector, bubble,
 * mark and card part has come. Pure functions, so vitest can pin them without
 * a browser, and mcp/night_signal.py mirrors the ones the checks need.
 */
import { clearOfEdge, followAt, planFollow, unionBox, type Box, type FollowOptions, type Framing, type Look } from "../followCamera";
import { CAMERA, GEOMETRY, TIMING, W, eventFrames, type Item, type NightSignalData, type Scene, type Slot } from "./contract";
import { libraryShapes, shapesBox } from "./parts";

export const clamp01 = (v: number) => Math.max(0, Math.min(1, v));
export const easeInOut = (t: number) => {
  const x = clamp01(t);
  return x < 0.5 ? 4 * x * x * x : 1 - (-2 * x + 2) ** 3 / 2;
};
/** Ease out with a small overshoot past 1 before settling (a pop). */
export const easeOutBack = (t: number) => {
  const x = clamp01(t);
  const c1 = 1.70158, c3 = c1 + 1;
  return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2;
};

/** Progress from 0 to 1 over `frames` frames starting at `at` (1 once past, 0 before). */
export const ramp = (frame: number, at: number, frames: number) => (frames <= 0 ? (frame >= at ? 1 : 0) : clamp01((frame - at) / frames));

/** The index of the scene on screen at `frame` (the last one started). */
export function sceneIndexAt(data: NightSignalData, frame: number): number {
  let idx = 0;
  data.scenes.forEach((s, i) => {
    if (frame >= s.start) idx = i;
  });
  return idx;
}

/** The end frame of scene `i`. */
export function sceneEnd(data: NightSignalData, i: number, total: number): number {
  return i + 1 < data.scenes.length ? data.scenes[i + 1].start : total;
}

/**
 * The glitch tear running at `frame`, if any: the index of the scene coming in
 * and how far the tear has gone (0..1). A tear runs from TIMING.tearBefore
 * frames before a scene's start to TIMING.tearAfter after it; a hard cut has none.
 */
export function tearAt(data: NightSignalData, frame: number): { into: number; progress: number } | null {
  const { tearBefore, tearAfter } = TIMING;
  for (let k = 1; k < data.scenes.length; k++) {
    const s = data.scenes[k];
    if ((s.cut ?? "glitch") !== "glitch") continue;
    if (frame >= s.start - tearBefore && frame <= s.start + tearAfter) {
      return { into: k, progress: (frame - (s.start - tearBefore) + 0.5) / (tearBefore + tearAfter + 1) };
    }
  }
  return null;
}

/** The band's scale for the slow push over a scene, 1 at its start, CAMERA.push at its end. */
export function pushAt(start: number, end: number, frame: number): number {
  return 1 + (CAMERA.push - 1) * easeInOut((frame - start) / Math.max(1, end - start));
}

/** How the camera follows a picture scene, inside the band. */
export const FOLLOW: FollowOptions = { view: [50, 36, 1030, 744], stage: [W, GEOMETRY.bandHeight], maxScale: 1.9, fill: 0.74 };

/** The box a bubble's tile and tail fill over a slot, in band pixels. */
export function bubbleBox(over: Slot): Box {
  const x = Math.min(W - 40 - 110, Math.max(40 + 110, GEOMETRY.slotX[over] + 60));
  return [x - 105, 24, x + 105, 330];
}

/** Where a named part stands on the ground of a tableau, in band pixels. */
function partBox(data: NightSignalData, what: string, x: number): Box {
  const shapes = data.customParts?.find((c) => c.id === what)?.shapes ?? libraryShapes(what);
  const [l, t, r, b] = shapes ? shapesBox(shapes) : [-100, -200, 100, 0];
  return [x + l, GEOMETRY.ground + t, x + r, GEOMETRY.ground + b];
}

/**
 * What a picture scene's words are about, in order: an item when it pops in,
 * steps or turns red, a bubble with whoever it hangs over, both ends of a
 * connector; on a phone, its lines, then the mark; on a rule card, the ring as
 * it is struck. The other scenes are cards of text, which a closer framing would cut.
 */
export function sceneLooks(data: NightSignalData, s: Scene): Look[] {
  if (s.kind === "phone") {
    const looks: Look[] = [{ at: s.start, box: [528, 200, 892, 610] }];
    // the last line of a message or a link is the one that gives it away
    const n = s.lines.length - 1;
    const last = s.screen === "link" ? 384 + n * 64 : s.screen === "qr" || s.screen === "call" ? null : (s.screen === "alert" ? 410 : 210) + n * 110;
    if (last !== null) looks.push({ at: s.start + 124, box: [538, last - 20, 882, last + 100], weak: true });
    if (s.mark) looks.push({ at: s.mark.at, box: null, strong: true });
    return looks;
  }
  if (s.kind === "rule") return [{ at: s.slashAt ?? s.start + TIMING.slashDelay, box: [540, 155, 1000, 615], strong: true }];
  if (s.kind !== "tableau") return [];
  const at = (it: Item, frame: number) => partBox(data, it.what, itemAt(it, frame + TIMING.step).x);
  const inSlot = (slot: Slot, frame: number): Box => {
    const it = s.items.find((i) => (i.to && frame >= i.to.at ? i.to.slot : i.slot) === slot);
    return it ? at(it, frame) : [GEOMETRY.slotX[slot] - 80, 380, GEOMETRY.slotX[slot] + 80, GEOMETRY.ground];
  };
  const looks: Look[] = [];
  for (const it of s.items) {
    // the scene opens on its first item; the rest that are there from the start are the setting
    if (it.at !== undefined || it === s.items[0]) looks.push({ at: it.at ?? s.start, box: at(it, it.at ?? s.start) });
    if (it.to) looks.push({ at: it.to.at, box: at(it, it.to.at) });
    if (it.redAt !== undefined) looks.push({ at: it.redAt, box: at(it, it.redAt) });
  }
  if (s.connector) looks.push({ at: s.connector.at, box: unionBox(inSlot(s.connector.from, s.connector.at), inSlot(s.connector.to, s.connector.at)) });
  if (s.bubble) looks.push({ at: s.bubble.at, box: unionBox(bubbleBox(s.bubble.over), inSlot(s.bubble.over, s.bubble.at)) });
  return looks;
}

/** Each scene's framings: every other tableau cuts straight to its first item, so two in a row never open alike. */
export function sceneCameras(data: NightSignalData, total: number): Framing[][] {
  return data.scenes.map((s, i) => planFollow(sceneLooks(data, s), s.start, sceneEnd(data, i, total), { ...FOLLOW, openClose: s.kind === "tableau" && i % 2 === 1 }));
}

/** The band's view at a frame: the framing the words ask for, under the scene's slow push. */
export function bandView(data: NightSignalData, plans: Framing[][], i: number, total: number, frame: number): { scale: number; x: number; y: number } {
  const s = data.scenes[i];
  const view = followAt(plans[i], frame);
  return { scale: view.scale * pushAt(s.start, sceneEnd(data, i, total), frame), x: view.x, y: view.y };
}

/** How much of a rule card's words show: they leave the picture whole, never cut by its edge. */
export const ruleWords = (view: { scale: number; x: number; y: number }): number =>
  clearOfEdge([96, 210, 520, 630], view, FOLLOW, -10);

export interface ItemState {
  visible: boolean;
  /** 0..~1.08 while popping in, 1 after. */
  scale: number;
  x: number;
  /** 0..1: how red the item is (always 0 for an item that is not the threat). */
  red: number;
  /** -1 faces left, 1 faces right. */
  facing: number;
}

/** An item at a frame: where it is, how far it has popped in, how red it is. */
export function itemAt(item: Item, frame: number, slotX: (s: Slot) => number = (s) => GEOMETRY.slotX[s]): ItemState {
  const T = TIMING;
  const visible = item.at === undefined || frame >= item.at;
  const scale = item.at === undefined ? 1 : Math.max(0, easeOutBack(ramp(frame, item.at, T.pop)));
  let x = slotX(item.slot);
  if (item.to) x += (slotX(item.to.slot) - x) * easeInOut(ramp(frame, item.to.at, T.step));
  const red = item.threat ? (item.redAt === undefined ? 1 : ramp(frame, item.redAt, T.redden)) : 0;
  return { visible, scale, x, red, facing: item.face === "left" ? -1 : 1 };
}

/** The HUD's progress squares at a frame: how many there are, and which is current. */
export function squaresAt(data: NightSignalData, frame: number): { count: number; current: number } {
  return { count: data.scenes.length, current: sceneIndexAt(data, frame) };
}

/**
 * The stretches in which nothing new happens apart from the running loops and
 * the slow push, as [from, to] frames: from each event of a scene (contract.ts
 * eventFrames) to the next, and from the last to the scene's end. The
 * validator refuses one longer than LIMITS.maxStillSeconds.
 */
export function quietSpans(data: NightSignalData, total: number): [number, number][] {
  const spans: [number, number][] = [];
  data.scenes.forEach((s: Scene, i) => {
    const frames = [...eventFrames(s).filter((f) => f < sceneEnd(data, i, total)), sceneEnd(data, i, total)];
    for (let k = 1; k < frames.length; k++) spans.push([frames[k - 1], frames[k]]);
  });
  return spans;
}
