// The camera of a Freestyle video's 3D scenes (stage3dCamera.ts): a move is one curve through its keys, a frame's
// camera depends on the frame alone, and a label placed with screenPoint lands where the lens puts the thing.
import { describe, expect, it } from "vitest";
import * as THREE from "three";
import { DEFAULT_FOV, cameraPath, poseCamera, screenPoint, type Shot, type ShotKey } from "./stage3dCamera";

const A: ShotKey = { at: 0, position: [0, 1, 10], target: [0, 1, 0] };
const B: ShotKey = { at: 100, position: [10, 3, 10], target: [2, 1, 0], fov: 25, roll: 4 };
const C: ShotKey = { at: 160, position: [10, 9, 0], target: [4, 0, 0], fov: 25 };
const dist = (a: readonly number[], b: readonly number[]) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

describe("a camera move", () => {
  it("is at each key on that key's frame, with the lens and the roll filled in", () => {
    const move = cameraPath([A, B, C]);
    expect(move(0)).toEqual({ position: [0, 1, 10], target: [0, 1, 0], fov: DEFAULT_FOV, roll: 0 });
    expect(move(100).position).toEqual([10, 3, 10]);
    expect(move(100).fov).toBe(25);
    expect(move(100).roll).toBe(4);
    expect(move(160).target).toEqual([4, 0, 0]);
  });

  it("holds the first key before it and the last key after it", () => {
    const move = cameraPath([{ ...A, at: 30 }, B]);
    expect(move(0)).toEqual(move(30));
    expect(move(999)).toEqual(move(100));
  });

  it("runs at one pace between two keys, so a cut lands on a camera in motion", () => {
    const move = cameraPath([A, B]);
    expect(move(25).position[0]).toBeCloseTo(2.5, 9);
    expect(move(50).position).toEqual([5, 2, 10]);
    expect(move(50).fov).toBeCloseTo(30, 9);
    // the same step at the start, in the middle and at the end
    const step = (f: number) => dist(move(f + 1).position, move(f).position);
    expect(step(0)).toBeCloseTo(step(50), 9);
    expect(step(98)).toBeCloseTo(step(50), 9);
  });

  it("comes to a stop at a key marked rest", () => {
    const move = cameraPath([A, { ...B, rest: true }]);
    const step = (f: number) => dist(move(f + 1).position, move(f).position);
    expect(step(99)).toBeLessThan(step(50) / 10);
    expect(step(10)).toBeGreaterThan(step(90)); // it slows down all the way in
  });

  it("passes a middle key without stopping or changing pace at once", () => {
    const move = cameraPath([A, B, C]);
    const step = (f: number) => dist(move(f + 1).position, move(f).position);
    expect(step(99)).toBeGreaterThan(0.05);
    expect(step(100)).toBeGreaterThan(0.05);
    expect(Math.abs(step(100) - step(99)) / step(99)).toBeLessThan(0.1);
  });

  it("gives the same camera for a frame whatever was asked before", () => {
    const move = cameraPath([A, B, C]);
    const first = move(130);
    move(3);
    move(159);
    expect(move(130)).toEqual(first);
  });

  it("refuses keys that are out of order or missing", () => {
    expect(() => cameraPath([])).toThrow(/at least one key/);
    expect(() => cameraPath([B, A])).toThrow(/rising/);
    expect(() => cameraPath([A, { ...B, at: 0 }])).toThrow(/rising/);
  });

  it("holds still with one key", () => {
    const move = cameraPath([B]);
    expect(move(0)).toEqual(move(500));
  });
});

describe("a point on the frame", () => {
  const shot: Shot = { position: [0, 2, 10], target: [0, 2, 0], fov: 40 };

  it("puts what the camera looks at in the middle of the frame", () => {
    const p = screenPoint(shot, [0, 2, 0]);
    expect(p.x).toBeCloseTo(540, 6);
    expect(p.y).toBeCloseTo(960, 6);
    expect(p.depth).toBeCloseTo(10, 6);
    expect(p.visible).toBe(true);
  });

  it("puts a thing to the right on the right and a higher thing higher", () => {
    expect(screenPoint(shot, [1, 2, 0]).x).toBeGreaterThan(540);
    expect(screenPoint(shot, [0, 3, 0]).y).toBeLessThan(960);
  });

  it("says how many pixels a world unit covers at that depth", () => {
    const p = screenPoint(shot, [0, 2, 0]), up = screenPoint(shot, [0, 3, 0]);
    expect(p.scale).toBeCloseTo(960 - up.y, 4);
    // twice as far is half as large
    expect(screenPoint(shot, [0, 2, -10]).scale).toBeCloseTo(p.scale / 2, 6);
  });

  it("marks a point behind the camera or off the frame as not visible", () => {
    expect(screenPoint(shot, [0, 2, 20]).visible).toBe(false);
    expect(screenPoint(shot, [0, 2, 20]).depth).toBeLessThan(0);
    expect(screenPoint(shot, [40, 2, 0]).visible).toBe(false);
  });

  it("uses the frame's size it is given", () => {
    const p = screenPoint(shot, [0, 2, 0], 1920, 1080);
    expect(p.x).toBeCloseTo(960, 6);
    expect(p.y).toBeCloseTo(540, 6);
  });

  it("lands where a three.js camera posed the same way draws the point", () => {
    const rolled: Shot = { position: [3, 4, 8], target: [0, 1, 0], fov: 28, roll: 12 };
    const cam = new THREE.PerspectiveCamera();
    poseCamera(cam, rolled, 1080 / 1920);
    const v = new THREE.Vector3(1.2, 0.4, -0.7).project(cam);
    const p = screenPoint(rolled, [1.2, 0.4, -0.7]);
    expect(p.x).toBeCloseTo(((v.x + 1) / 2) * 1080, 6);
    expect(p.y).toBeCloseTo(((1 - v.y) / 2) * 1920, 6);
  });

  it("tilts the picture when the camera rolls", () => {
    const level = screenPoint(shot, [1, 2, 0]), tilted = screenPoint({ ...shot, roll: 20 }, [1, 2, 0]);
    expect(level.y).toBeCloseTo(960, 6);
    expect(Math.abs(tilted.y - 960)).toBeGreaterThan(10);
  });

  it("looks straight down without losing its bearings", () => {
    const p = screenPoint({ position: [0, 10, 0], target: [0, 0, 0] }, [1, 0, 0]);
    expect(Number.isFinite(p.x) && Number.isFinite(p.y)).toBe(true);
    expect(p.x).toBeGreaterThan(540);
  });
});
