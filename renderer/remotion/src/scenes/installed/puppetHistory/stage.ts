/*
 * What is on screen at a frame: a pure function of the data, so the scene, the
 * sheets and the tests read the same answer.
 *
 * A beat shows from its start until the next beat's, and beats change on a hard
 * cut: nobody carries over from one beat to the next, so each beat's puppets
 * enter in it (an entrance `from: "cut"` puts a puppet there already at the
 * cut). A costume swap lasts: a puppet keeps its new costume in later beats
 * too. The cut is the style's edit; between cuts the camera goes to what is
 * named (setLooks) and rests there.
 */
import { planFollow, unionBox, type Box, type FollowOptions, type Framing, type Look } from "../followCamera";
import { clamp01, ease, hashSeed } from "../characterKit/geometry";
import { GEOMETRY, H, TIMING, W, puppetBox, signWidth, signX, type Costume, type Face, type PHBeat, type PHEvent, type Pose, type PuppetHistoryData } from "./contract";

export function beatAt(data: PuppetHistoryData, frame: number): number {
  let i = -1;
  data.beats.forEach((b, k) => { if (b.start <= frame) i = k; });
  return i;
}

export const beatEnd = (data: PuppetHistoryData, i: number, total: number) => (i + 1 < data.beats.length ? data.beats[i + 1].start : total);

/** Every costume swap in the video, so a swap lasts into later beats. */
export function costumeAt(data: PuppetHistoryData, who: string, frame: number): Costume {
  let c = data.cast.find((a) => a.id === who)?.costume ?? "plain";
  for (const b of data.beats) for (const e of b.events) if (e.type === "swap" && e.who === who && e.frame <= frame) c = e.costume;
  return c;
}

/** A puppet faces the middle of the frame: right from the left and middle slots, left from the right one. */
export const facesLeft = (slot: number) => slot === 2;

const edgeX = (slot: number) => (slot === 2 ? W + 260 : -260);

export type PuppetState = {
  id: string;
  costume: Costume;
  pose: Pose;
  face: Face;
  slot: number;
  /** Where its waist is on screen, its scale for a pop, and whether it is mirrored to face left. */
  x: number;
  pop: number;
  flip: boolean;
  sign: string;
  prop: string;
  propText: string;
  blink: boolean;
  /** The frame it last changed, for a short squash on a change of pose. */
  since: number;
};

export function blinkAt(frame: number, seed: number): boolean {
  const period = 96 + (seed % 31);
  return (frame + (seed % period)) % period < 4;
}

/** The puppets of a set or map beat at a frame. */
export function puppetsAt(data: PuppetHistoryData, beat: PHBeat, frame: number): PuppetState[] {
  const on = new Map<string, PuppetState & { from: number; to: number; moveAt: number; enterAt: number; how: string; exitAt: number }>();
  for (const e of beat.events) {
    if (e.frame > frame) break;
    const p = "who" in e ? on.get(e.who) : undefined;
    switch (e.type) {
      case "enter": {
        const x = GEOMETRY.slots[e.slot];
        // what the video opens on is already there at frame 0
        const how = e.frame <= 0 ? "cut" : e.from ?? "slide";
        on.set(e.who, {
          id: e.who, costume: "plain", pose: e.pose ?? "stand", face: e.face ?? "stern", slot: e.slot, x, pop: 1,
          flip: facesLeft(e.slot), sign: "", prop: "", propText: "", blink: false, since: e.frame,
          from: how === "slide" ? edgeX(e.slot) : x, to: x, moveAt: e.frame, enterAt: e.frame, how, exitAt: -1,
        });
        break;
      }
      case "move":
        if (p) Object.assign(p, { from: GEOMETRY.slots[p.slot], to: GEOMETRY.slots[e.slot], moveAt: e.frame, how: "move", slot: e.slot, flip: facesLeft(e.slot) });
        break;
      case "exit":
        if (p) Object.assign(p, { exitAt: e.frame, from: GEOMETRY.slots[p.slot], to: edgeX(p.slot), moveAt: e.frame, how: "exit" });
        break;
      case "act":
        if (p) Object.assign(p, { pose: e.pose ?? p.pose, face: e.face ?? p.face, since: e.frame });
        break;
      case "sign":
        if (p) Object.assign(p, { sign: e.text, since: e.frame });
        break;
      case "hold":
        if (p) Object.assign(p, { prop: e.prop, propText: e.text ?? "", since: e.frame });
        break;
      default:
        break;
    }
  }
  const out: PuppetState[] = [];
  for (const p of on.values()) {
    const d = frame - p.moveAt;
    if (p.how === "exit" && d >= TIMING.slide) continue;
    let x = p.to, pop = 1;
    if (p.how === "slide" || p.how === "move") {
      const t = clamp01(d / (p.how === "slide" ? TIMING.slide : TIMING.move));
      x = p.from + (p.to - p.from) * (p.how === "slide" ? ease.out(t) : ease.inOut(t));
    } else if (p.how === "exit") {
      x = p.from + (p.to - p.from) * ease.in(clamp01(d / TIMING.slide));
    } else if (p.how === "pop") {
      const t = (frame - p.enterAt) / TIMING.pop;
      pop = t >= 1 ? 1 : t <= 0 ? 0.01 : Math.max(0.01, ease.outBack(t));
    }
    const seed = hashSeed(p.id);
    out.push({
      id: p.id, costume: costumeAt(data, p.id, frame), pose: p.sign ? "sign" : p.pose, face: p.face, slot: p.slot, x, pop,
      flip: p.flip, sign: p.sign, prop: p.sign ? "" : p.prop, propText: p.propText, blink: blinkAt(frame, seed), since: p.since,
    });
  }
  return out;
}

/** A stamp's size before any shrinking, from its text. */
export function stampSize(text: string): { size: number; w: number; h: number } {
  const size = Math.min(110, 560 / Math.max(1, text.length * 0.62));
  return { size, w: Math.max(220, text.length * size * 0.62 + 90), h: size * 1.5 };
}

/** Where stamp `i` of a beat's `n` lands: side by side, each shrunk to its place, so none covers another. */
export function stampPlace(beat: PHBeat, text: string, i: number, n: number): { x: number; y: number; scale: number } {
  const room = 800 / n;
  return {
    x: W / 2 + (i - (n - 1) / 2) * room,
    y: beat.type === "card" ? GEOMETRY.cardStampY : GEOMETRY.stampY,
    scale: n === 1 ? 1 : Math.min(1, (room - 14) / stampSize(text).w),
  };
}

/** The stamps of a beat that have landed by a frame, each in its place, with their kick. */
export function stampsAt(beat: PHBeat, frame: number): { text: string; color: string; kick: number; seed: number; x: number; y: number; scale: number }[] {
  const all = beat.events.filter((e): e is Extract<PHEvent, { type: "stamp" }> => e.type === "stamp");
  return all.filter((e) => e.frame <= frame).map((e, i) => {
    const d = frame - e.frame;
    return {
      text: e.text, color: e.color ?? "red", kick: d < TIMING.stamp ? Math.exp(-d / 2.2) * Math.cos(d * 2.4) : 0, seed: e.frame,
      ...stampPlace(beat, e.text, i, all.length),
    };
  });
}

// ── the camera ───────────────────────────────────────────────────────────────
/** The stage under the captions, which this style has at the top. */
export const CAMERA: FollowOptions = { view: [40, 380, 1040, 1800], stage: [W, H], maxScale: 1.5, fill: 0.86, captions: [80, 200, 1000, 345] };

/** Card line `i`, with the room under it where a new value is scrawled. */
const cardLine = (i: number): Box => {
  const [x, y] = GEOMETRY.card;
  return [x + 40, y + 170 + i * 114, x + 740, y + 290 + i * 114];
};

/**
 * What a beat's words are about, in order: a puppet as it comes in, acts,
 * changes costume or holds something up; a card's line as it is struck out; a
 * stamp as it lands; the whole stage for a date. A map is always shown whole.
 */
export function beatLooks(beat: PHBeat): Look[] {
  if (beat.type === "map") return [];
  const looks: Look[] = [];
  const stamps = beat.events.filter((e) => e.type === "stamp");
  const [cardX, cardY] = GEOMETRY.card;
  // a card's title and lines: never left under the captions, never cut at the side
  const print: Box[] = beat.type === "card"
    ? [[cardX + 40, cardY + 50, cardX + 740, cardY + 125], ...beat.lines.map((_, i): Box => { const [l, t, r] = cardLine(i); return [l, t, r, t + 60]; })]
    : [];
  const slots = new Map<string, number>();
  const body = (slot: number): Box => {
    const [l, t, r, b] = puppetBox(slot);
    return [l - 30, t - 20, r + 30, b];
  };
  for (const e of [...beat.events].sort((a, b) => a.frame - b.frame)) {
    if (e.type === "enter" || e.type === "move") slots.set(e.who, e.slot);
    const others = [...slots.values()].map(body);
    if (e.type === "strike") looks.push({ at: e.frame, box: cardLine(e.line), others: print });
    else if (e.type === "stamp") {
      const p = stampPlace(beat, e.text, stamps.indexOf(e), stamps.length), { w, h } = stampSize(e.text);
      const half = (w * p.scale) / 2 + 20, tall = (h * p.scale) / 2 + 60;
      const box: Box = [p.x - half, p.y - tall, p.x + half, p.y + tall];
      looks.push({ at: e.frame, box: print.length ? unionBox(box, [cardX + 60, box[1], cardX + 720, box[3]]) : box, others: print, strong: true });
    } else if (e.type === "date" || e.type === "exit") looks.push({ at: e.frame, box: null });
    else if ("who" in e && slots.has(e.who)) {
      const slot = slots.get(e.who)!;
      let box = body(slot);
      if (e.type === "sign" && e.text) {
        const x = signX(slot, e.text), half = signWidth(e.text) / 2 + 10;
        box = unionBox(box, [x - half, box[1], x + half, box[3]]);
      }
      looks.push({ at: e.frame, box, others, strong: e.type === "sign" && !!e.text });
    }
  }
  return looks;
}

/** Each beat's framings. A place seen before opens close on whoever is in it; a new one is shown whole first. */
export function beatCameras(data: PuppetHistoryData, total: number): Framing[][] {
  return data.beats.map((b, i) => {
    const seen = b.type === "set" && data.beats.slice(0, i).some((q) => q.type === "set" && q.set === b.set);
    return planFollow(beatLooks(b), b.start, beatEnd(data, i, total), { ...CAMERA, openClose: seen });
  });
}

/** The beat's date tag at a frame, or "". */
export function dateAt(beat: PHBeat, frame: number): string {
  let t = "";
  for (const e of beat.events) if (e.type === "date" && e.frame <= frame) t = e.text;
  return t;
}

/** A card line's strike-out at a frame: how far the line is struck (0-1) and the new value scrawled (0-1). */
export function strikesAt(beat: PHBeat, frame: number): Map<number, { text: string; strike: number; scrawl: number }> {
  const out = new Map<number, { text: string; strike: number; scrawl: number }>();
  for (const e of beat.events) {
    if (e.type !== "strike" || e.frame > frame) continue;
    const d = frame - e.frame;
    out.set(e.line, { text: e.text, strike: ease.out(clamp01(d / TIMING.strike)), scrawl: ease.out(clamp01((d - TIMING.strike / 2) / TIMING.strike)) });
  }
  return out;
}

/** A map beat's fills, arrows and labels at a frame, each with its progress (0-1). */
export function mapAt(beat: PHBeat, frame: number) {
  const fills: { region: string; color: string; t: number }[] = [];
  const arrows: { from: string; to: string; t: number }[] = [];
  const labels: { region: string; text: string; t: number }[] = [];
  for (const e of beat.events) {
    if (e.frame > frame) continue;
    const d = frame - e.frame;
    if (e.type === "fill") fills.push({ region: e.region, color: e.color, t: clamp01(d / TIMING.fill) });
    if (e.type === "arrow") arrows.push({ from: e.from, to: e.to, t: ease.out(clamp01(d / TIMING.arrow)) });
    if (e.type === "label") labels.push({ region: e.region, text: e.text, t: clamp01(d / TIMING.fill) });
  }
  return { fills, arrows, labels };
}
