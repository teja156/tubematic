// The camera the flat styles share (followCamera.ts): it goes to what the words name, holds still in
// between, never shows past the stage and never leaves a named thing off the frame.
import { describe, expect, it } from "vitest";
import { clearOfEdge, followAt, followTransform, frameBox, onFrame, planFollow, type Box, type FollowOptions, type Look } from "./followCamera";

const O: FollowOptions = { view: [50, 300, 1030, 1400], stage: [1080, 1920], maxScale: 1.9 };
const LEFT: Box = [80, 900, 280, 1200], RIGHT: Box = [800, 900, 1000, 1200];
const inside = (b: Box, v: Box) => b[0] >= v[0] - 13 && b[1] >= v[1] - 13 && b[2] <= v[2] + 13 && b[3] <= v[3] + 13;

describe("a framing", () => {
  it("brings a small thing close and never shows past the stage", () => {
    const f = frameBox(LEFT, O);
    expect(f.scale).toBeGreaterThan(1.7);
    const stage = onFrame([0, 0, 1080, 1920], f, O);
    expect(stage[0]).toBeLessThanOrEqual(0.01);
    expect(stage[2]).toBeGreaterThanOrEqual(1079.99);
    expect(inside(onFrame(LEFT, f, O), O.view)).toBe(true);
  });
  it("is the whole stage when it would barely be closer", () => {
    expect(frameBox([60, 320, 1020, 1390], O).scale).toBe(1);
  });
  it("keeps the floor above the captions, smaller if it must", () => {
    const o: FollowOptions = { ...O, floor: { y: 1300, lowest: 1345 } };
    const f = frameBox([100, 540, 400, 1000], o);
    expect(onFrame([0, 1300, 0, 1300], f, o)[1]).toBeLessThanOrEqual(1345.01);
    expect(inside(onFrame([100, 540, 400, 1000], f, o), o.view)).toBe(true);
  });
  it("moves another thing out from under the captions when a near framing can", () => {
    const o: FollowOptions = { ...O, captions: [100, 1450, 980, 1580] };
    const other: Box = [480, 1180, 600, 1300];
    const hidden = (f: { scale: number; x: number; y: number }) => {
      const b = onFrame(other, f, o);
      return b[1] < 1580 && b[3] > 1450;
    };
    const thing: Box = [440, 800, 640, 1000];
    expect(hidden(frameBox(thing, o))).toBe(true);
    expect(hidden(frameBox(thing, o, 1, [other]))).toBe(false);
  });
});

describe("a plan", () => {
  it("opens on the whole stage and goes to its first subject when nothing else is named", () => {
    const plan = planFollow([{ at: 0, box: LEFT }], 0, 200, O);
    expect(plan[0]).toMatchObject({ at: 0, scale: 1 });
    expect(plan[1].at).toBe(48);
    expect(plan[1].scale).toBeGreaterThan(1.5);
  });
  it("cuts straight to a close shot when asked", () => {
    expect(planFollow([{ at: 100, box: LEFT }], 100, 200, { ...O, openClose: true })[0].scale).toBeGreaterThan(1.5);
  });
  it("travels to each thing named, on its word, with all of it on the frame", () => {
    const looks: Look[] = [{ at: 60, box: LEFT }, { at: 130, box: RIGHT }];
    const plan = planFollow(looks, 0, 300, O);
    expect(plan.map((f) => f.at)).toEqual([0, 60, 130, 210]);
    for (const l of looks) expect(inside(onFrame(l.box!, followAt(plan, l.at + 20), O), O.view)).toBe(true);
  });
  it("holds a framing before it leaves, then still goes to what was named meanwhile", () => {
    const plan = planFollow([{ at: 60, box: LEFT }, { at: 85, box: RIGHT }], 0, 300, O);
    expect(plan[2].at).toBe(60 + 48);
    expect(inside(onFrame(RIGHT, followAt(plan, 130), O), O.view)).toBe(true);
    const hit = planFollow([{ at: 60, box: LEFT }, { at: 85, box: RIGHT, strong: true }], 0, 300, O);
    expect(hit[2].at).toBe(85);
    const straight = planFollow([{ at: 60, box: LEFT }, { at: 70, box: RIGHT, strong: true }], 0, 300, O);
    expect(inside(onFrame(RIGHT, followAt(straight, 80), O), O.view)).toBe(true);
  });
  it("changes the shot size when the words stay on one thing", () => {
    const small: Box = [400, 800, 700, 1200];
    const plan = planFollow([{ at: 60, box: small }, { at: 120, box: small }, { at: 180, box: small }], 0, 230, O);
    const s = plan.map((f) => f.scale);
    expect(s[2]).toBeGreaterThan(s[1]);
    expect(s[3]).toBe(1);
  });
  it("gives the stage back when a close framing has nothing new to show", () => {
    const plan = planFollow([{ at: 60, box: LEFT }], 0, 400, O);
    expect(plan[plan.length - 1]).toMatchObject({ at: 140, scale: 1 });
  });
  it("does not move for a small beat until it has been still for long", () => {
    expect(planFollow([{ at: 60, box: LEFT, weak: true }], 0, 100, O)).toHaveLength(1);
    expect(planFollow([{ at: 80, box: LEFT, weak: true }], 0, 100, O)).toHaveLength(2);
  });
  it("goes all the way out when a second reason to leave comes while it is leaving", () => {
    for (let gap = 1; gap <= 15; gap++) {
      const p = planFollow([{ at: 60, box: LEFT }, { at: 173, box: null }, { at: 173 + gap, box: null }], 0, 400, O);
      for (let f = 160; f < 215; f++) expect(Math.abs(Math.log(followAt(p, f).scale / followAt(p, f - 1).scale)), `gap ${gap} frame ${f}`).toBeLessThan(0.14);
      expect(followAt(p, 210).scale).toBe(1);
    }
  });
  it("rests between moves and never jumps", () => {
    const plan = planFollow([{ at: 60, box: LEFT }, { at: 130, box: RIGHT }], 0, 300, O);
    expect(followAt(plan, 100)).toEqual({ ...followAt(plan, 120), moving: false });
    for (let f = 1; f < 300; f++) {
      const a = onFrame([540, 900, 540, 900], followAt(plan, f - 1), O), b = onFrame([540, 900, 540, 900], followAt(plan, f), O);
      expect(Math.hypot(a[0] - b[0], a[1] - b[1])).toBeLessThan(260);
    }
    expect(followTransform(followAt(plan, 0), O)).toBeUndefined();
  });
});

it("hides text the frame's edge would cut", () => {
  const f = frameBox(LEFT, O);
  expect(clearOfEdge(LEFT, f, O)).toBe(1);
  expect(clearOfEdge([540, 900, 760, 960], f, O)).toBe(0);
});
