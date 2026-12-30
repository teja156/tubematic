// The camera of a Freestyle video's 3D scenes (stage3dCamera.ts): a move is one curve through its keys, a frame's
// camera depends on the frame alone, and a label placed with screenPoint lands where the lens puts the thing.
import { describe, expect, it } from "vitest";
import * as THREE from "three";
import { CLEAR, DEFAULT_FOV, cameraPath, frameOn, poseCamera, screenPoint, type Framing, type Shot, type ShotKey } from "./stage3dCamera";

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

describe("a camera that frames a thing", () => {
  const W = 1080, H = 1920;
  // The outline of a ball as the camera sees it: the circle where its sight lines touch the ball, which lies a
  // little towards the camera and is a little smaller than the ball. Its extremes on the frame, from 72 points.
  const rim = (f: Framing, shot: Shot) => {
    const s = new THREE.Vector3(...f.subject), c = new THREE.Vector3(...shot.position);
    const to = c.clone().sub(s), d = to.length();
    to.normalize();
    const a = new THREE.Vector3().crossVectors(to, Math.abs(to.y) < 0.9 ? new THREE.Vector3(0, 1, 0) : new THREE.Vector3(1, 0, 0)).normalize();
    const b = new THREE.Vector3().crossVectors(to, a);
    const mid = s.clone().addScaledVector(to, (f.radius * f.radius) / d), ring = f.radius * Math.sqrt(1 - (f.radius / d) ** 2);
    const e = { left: Infinity, right: -Infinity, top: Infinity, bottom: -Infinity };
    for (let i = 0; i < 72; i++) {
      const p = mid.clone().addScaledVector(a, ring * Math.cos((i * Math.PI) / 36)).addScaledVector(b, ring * Math.sin((i * Math.PI) / 36));
      const q = screenPoint(shot, [p.x, p.y, p.z]);
      e.left = Math.min(e.left, q.x); e.right = Math.max(e.right, q.x); e.top = Math.min(e.top, q.y); e.bottom = Math.max(e.bottom, q.y);
    }
    return e;
  };
  const cases: Framing[] = [
    { subject: [0, 1, 0], radius: 1.2, from: [0, 0, 1] },
    { subject: [4, 0.5, -3], radius: 0.4, from: [-3, 1, 6], fov: 28 },
    { subject: [0, 20, 0], radius: 9, from: [1, 0.3, 1], fov: 50 },
    { subject: [-2, 3, 5], radius: 2, from: [0.4, 2, 0.3] },
    { subject: [0, 0, 0], radius: 1, from: [0, 1, 0] },
    { subject: [1, 1, 1], radius: 0.7, from: [2, -1, 3], fill: 0.5 },
    // as large as it goes: the ball's outline, wider than its radius seen from this near, still fits
    { subject: [0, 1, 0], radius: 1, from: [0, 0, 1], fill: 1 },
    { subject: [3, 2, -4], radius: 2.5, from: [-1, 0.5, 2], fov: 55, fill: 1 },
  ];

  it.each(cases)("puts the subject in the middle of the clear part of the frame", (f) => {
    const p = screenPoint(frameOn(f), f.subject);
    expect(p.x).toBeCloseTo(((CLEAR[0] + CLEAR[2]) / 2) * W, 6);
    expect(p.y).toBeCloseTo(((CLEAR[1] + CLEAR[3]) / 2) * H, 6);
    expect(p.depth).toBeGreaterThan(f.radius);
  });

  it.each(cases)("keeps all of it above the captions and inside the edges", (f) => {
    const e = rim(f, frameOn(f));
    expect(e.left).toBeGreaterThanOrEqual(CLEAR[0] * W - 1);
    expect(e.right).toBeLessThanOrEqual(CLEAR[2] * W + 1);
    expect(e.top).toBeGreaterThanOrEqual(CLEAR[1] * H - 1);
    expect(e.bottom).toBeLessThanOrEqual(CLEAR[3] * H + 1);
    // the captions are drawn around 0.78 of the height: the ball ends well above them
    expect(e.bottom).toBeLessThan(0.72 * H);
  });

  it("makes the subject as large as the fill says, and the frame's width decides", () => {
    const f: Framing = { subject: [0, 1, 0], radius: 1.2, from: [0, 0, 1] };
    const e = rim(f, frameOn(f));
    const across = (e.right - e.left) / ((CLEAR[2] - CLEAR[0]) * W);
    expect(across).toBeGreaterThan(0.8);
    expect(across).toBeLessThanOrEqual(0.86);
    const full = rim(f, frameOn({ ...f, fill: 1 }));
    expect((full.right - full.left) / ((CLEAR[2] - CLEAR[0]) * W)).toBeGreaterThan(0.96);
    const wide = rim(f, frameOn({ ...f, fill: 0.4 }));
    expect((wide.right - wide.left) / (e.right - e.left)).toBeCloseTo(0.4 / 0.85, 1);
  });

  it("looks the way it is told, whatever the length of the direction, and steps aside without turning", () => {
    const a = frameOn({ subject: [0, 1, 0], radius: 1, from: [3, 0, 4] }), b = frameOn({ subject: [0, 1, 0], radius: 1, from: [30, 0, 40] });
    for (let i = 0; i < 3; i++) {
      expect(a.position[i]).toBeCloseTo(b.position[i], 9);
      expect(a.target[i]).toBeCloseTo(b.target[i], 9);
    }
    // its line of sight is `from` reversed: (-3, 0, -4) over 5
    const d = [a.target[0] - a.position[0], a.target[1] - a.position[1], a.target[2] - a.position[2]], len = Math.hypot(...d);
    expect(d[0] / len).toBeCloseTo(-0.6, 9);
    expect(d[1] / len).toBeCloseTo(0, 9);
    expect(d[2] / len).toBeCloseTo(-0.8, 9);
    // and it stands below the subject's height, which is what lifts the subject above the middle of the frame
    expect(a.position[1]).toBeLessThan(1);
  });

  it("lands every subject where it should from every side and with every lens", () => {
    // A sweep of 3000 framings from a fixed seed: all directions, straight up and down among them, lenses from 12
    // to 100 degrees, clear parts anywhere on the frame. An aim that is turned into place misses many of these.
    let seed = 7;
    const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
    const tries: Framing[] = [
      { subject: [0, 1, 0], radius: 1, from: [0, 1, 0] }, { subject: [0, 1, 0], radius: 1, from: [0, -1, 0] },
      { subject: [0, 1, 0], radius: 1, from: [0.09, 0.55, -0.27], fov: 29 }, { subject: [0, 1, 0], radius: 1, from: [0.24, 0.86, -0.5], fov: 44 },
    ];
    for (let i = 0; i < 3000; i++) {
      const l = rnd() * 0.6, t = rnd() * 0.6;
      tries.push({
        subject: [rnd() * 20 - 10, rnd() * 20 - 10, rnd() * 20 - 10], radius: 0.2 + rnd() * 5, fov: 12 + rnd() * 88, fill: 0.3 + rnd() * 0.7,
        from: [rnd() * 2 - 1, rnd() * 2 - 1, rnd() * 2 - 1 || 0.5],
        clear: i % 2 ? undefined : [l, t, Math.min(1, l + 0.15 + rnd() * 0.5), Math.min(1, t + 0.15 + rnd() * 0.5)],
      });
    }
    for (const f of tries) {
      const c = f.clear ?? CLEAR, shot = frameOn(f), p = screenPoint(shot, f.subject);
      expect(Math.hypot(p.x - ((c[0] + c[2]) / 2) * W, p.y - ((c[1] + c[3]) / 2) * H)).toBeLessThan(0.01);
      const e = rim(f, shot);
      expect(e.left).toBeGreaterThanOrEqual(c[0] * W - 1);
      expect(e.right).toBeLessThanOrEqual(c[2] * W + 1);
      expect(e.top).toBeGreaterThanOrEqual(c[1] * H - 1);
      expect(e.bottom).toBeLessThanOrEqual(c[3] * H + 1);
    }
  });

  it("frames to another clear part when the video moves its captions", () => {
    const f: Framing = { subject: [0, 1, 0], radius: 1, from: [0, 0, 1], clear: [0.06, 0.3, 0.94, 0.95] };
    const p = screenPoint(frameOn(f), f.subject);
    expect(p.y).toBeCloseTo(0.625 * H, 0);
    const e = rim(f, frameOn(f));
    expect(e.top).toBeGreaterThanOrEqual(0.3 * H - 1);
  });

  it("keeps the whole outline inside a clear part far from the frame's middle, where a ball is drawn stretched", () => {
    for (const clear of [[0.1, 0.8, 0.9, 1], [0.05, 0, 0.5, 0.3], [0.5, 0.6, 1, 1]] as const) {
      const f: Framing = { subject: [0, 1, 0], radius: 1, from: [0, 0, 1], fill: 1, fov: 50, clear };
      const e = rim(f, frameOn(f));
      expect(e.left).toBeGreaterThanOrEqual(clear[0] * W - 1);
      expect(e.right).toBeLessThanOrEqual(clear[2] * W + 1);
      expect(e.top).toBeGreaterThanOrEqual(clear[1] * H - 1);
      expect(e.bottom).toBeLessThanOrEqual(clear[3] * H + 1);
    }
  });

  it("works as a key of a move", () => {
    const f: Framing = { subject: [0, 1, 0], radius: 1, from: [0, 0, 1] };
    const move = cameraPath([{ at: 0, ...frameOn(f) }, { at: 90, ...frameOn({ ...f, from: [1, 0.4, 1], fill: 0.6 }), rest: true }]);
    expect(move(0)).toEqual(frameOn(f));
    expect(screenPoint(move(90), f.subject).visible).toBe(true);
  });

  it("refuses a thing with no size, no direction or no clear part", () => {
    expect(() => frameOn({ subject: [0, 0, 0], radius: 0, from: [0, 0, 1] })).toThrow(/radius/);
    expect(() => frameOn({ subject: [0, 0, 0], radius: 1, from: [0, 0, 0] })).toThrow(/direction/);
    expect(() => frameOn({ subject: [0, 0, 0], radius: 1, from: [0, 0, 1], clear: [0.5, 0.1, 0.4, 0.7] })).toThrow(/clear/);
    expect(() => frameOn({ subject: [0, 0, 0], radius: 1, from: [0, 0, 1], fov: 0 })).toThrow(/lens/);
    expect(() => frameOn({ subject: [0, 0, 0], radius: 1, from: [NaN, 0, 1] })).toThrow(/finite/);
    expect(() => frameOn({ subject: [0, 0, 0], radius: 1, from: [0, 0, 1], fill: NaN })).toThrow(/finite/);
    expect(() => frameOn({ subject: [0, 0, 0], radius: 1, from: [0, 0, 1] }, 0, 1920)).toThrow(/size/);
  });
});
