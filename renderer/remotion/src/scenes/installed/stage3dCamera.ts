/*
 * The camera of a Freestyle video's 3D scenes (Stage3D.tsx): where it stands, what it looks at and how long its
 * lens is, at a frame.
 *
 * A scene describes a move as a few keys (at this frame the camera is here, looking there) and reads the camera
 * of any frame from them. The path through the keys is one smooth curve: the camera passes a key without
 * stopping unless the key says `rest`, so a move in three legs is one move and not three.
 *
 * Pure functions of the frame, so a frame never depends on the frames drawn before it. `screenPoint` runs the
 * same camera over a point of the world, which is how a DOM label stays on the thing it names. `frameOn` goes the
 * other way: from a thing of the world to a camera that holds all of it in the part of the frame that is clear of
 * the captions and the edges.
 */
import * as THREE from "three";

export type Vec3 = readonly [number, number, number];

/** A camera at one frame. */
export interface Shot {
  position: Vec3;
  /** The point the camera looks at. */
  target: Vec3;
  /** The lens: the vertical angle of view in degrees. 35 when left out. A portrait frame is narrow: at 35 it
   *  sees only about 20 degrees across. */
  fov?: number;
  /** Degrees the camera is tilted around its own view axis. 0 when left out. */
  roll?: number;
}

/** A key of a move: the camera of frame `at`. With `rest` the camera comes to a stop here; without it the move
 *  runs through the key, and through the first and the last key too (a cut then lands on a camera in motion). */
export interface ShotKey extends Shot {
  at: number;
  rest?: boolean;
}

export const DEFAULT_FOV = 35;

const numbers = (k: Shot): number[] => [...k.position, ...k.target, k.fov ?? DEFAULT_FOV, k.roll ?? 0];
const shotOf = (v: number[]): Required<Shot> => ({ position: [v[0], v[1], v[2]], target: [v[3], v[4], v[5]], fov: v[6], roll: v[7] });

/**
 * A camera move through `keys` (in rising `at` order). Returns the camera of a frame. Before the first key and
 * after the last one the camera holds that key.
 */
export const cameraPath = (keys: readonly ShotKey[]): ((frame: number) => Required<Shot>) => {
  if (!keys.length) throw new Error("cameraPath needs at least one key");
  for (let i = 1; i < keys.length; i++) {
    if (!(keys[i].at > keys[i - 1].at)) throw new Error("cameraPath keys must be in rising `at` order");
  }
  const p = keys.map(numbers);
  const n = keys.length;
  const slope = (a: number, b: number) => p[b].map((v, d) => (v - p[a][d]) / (keys[b].at - keys[a].at));
  // the speed through each key, per frame: nothing at a rest, the pace of the one leg at an end, and in between
  // the two legs' paces weighted so that the nearer key counts more (a Catmull-Rom tangent on uneven times)
  const m = keys.map((k, i): number[] => {
    if (k.rest || n === 1) return p[i].map(() => 0);
    if (i === 0) return slope(0, 1);
    if (i === n - 1) return slope(n - 2, n - 1);
    const before = keys[i].at - keys[i - 1].at, after = keys[i + 1].at - keys[i].at;
    const a = slope(i - 1, i), b = slope(i, i + 1);
    return a.map((v, d) => (v * after + b[d] * before) / (before + after));
  });
  return (frame: number) => {
    if (frame <= keys[0].at) return shotOf(p[0]);
    if (frame >= keys[n - 1].at) return shotOf(p[n - 1]);
    let i = 0;
    while (frame > keys[i + 1].at) i++;
    const h = keys[i + 1].at - keys[i].at, s = (frame - keys[i].at) / h, s2 = s * s, s3 = s2 * s;
    const h00 = 2 * s3 - 3 * s2 + 1, h10 = s3 - 2 * s2 + s, h01 = -2 * s3 + 3 * s2, h11 = s3 - s2;
    return shotOf(p[i].map((v, d) => h00 * v + h10 * h * m[i][d] + h01 * p[i + 1][d] + h11 * h * m[i + 1][d]));
  };
};

const fwd = new THREE.Vector3(), up = new THREE.Vector3();

/** Puts a three.js camera where a shot says. Stage3D and screenPoint share it, so a label lands where the lens does. */
export const poseCamera = (camera: THREE.PerspectiveCamera, shot: Shot, aspect: number): void => {
  camera.position.set(...shot.position);
  fwd.set(...shot.target).sub(camera.position).normalize();
  // straight up or down has no "up" of its own: lean on the z axis there, and come to it by degrees, so a camera
  // that tips over the top of a thing turns smoothly and a small change of aim never spins the picture
  const steep = Math.min(1, Math.max(0, (Math.abs(fwd.y) - 0.8) / 0.19));
  const lean = steep * steep * (3 - 2 * steep);
  up.set(0, 1 - lean, -lean).normalize();
  if (shot.roll) up.applyAxisAngle(fwd, THREE.MathUtils.degToRad(shot.roll));
  camera.up.copy(up);
  camera.lookAt(shot.target[0], shot.target[1], shot.target[2]);
  camera.fov = shot.fov ?? DEFAULT_FOV;
  camera.aspect = aspect;
  camera.updateProjectionMatrix();
  camera.updateMatrixWorld(true);
};

const probe = new THREE.PerspectiveCamera(), v = new THREE.Vector3();

/** Where a point of the world is on the frame. */
export interface ScreenPoint {
  /** Pixels from the frame's left and top. */
  x: number;
  y: number;
  /** How far in front of the camera the point is, along its view. Negative behind it. */
  depth: number;
  /** Frame pixels that one world unit covers at that depth: size a label with it so it shrinks with distance. */
  scale: number;
  /** False when the point is behind the camera or off the frame. */
  visible: boolean;
}

/** Where `point` lands on a `width` by `height` frame seen by `shot`. For a DOM label that follows a 3D thing. */
export const screenPoint = (shot: Shot, point: Vec3, width = 1080, height = 1920): ScreenPoint => {
  poseCamera(probe, shot, width / height);
  const depth = v.set(...point).applyMatrix4(probe.matrixWorldInverse).z * -1;
  v.set(...point).project(probe);
  const x = ((v.x + 1) / 2) * width, y = ((1 - v.y) / 2) * height;
  const scale = depth > 0 ? height / (2 * depth * Math.tan(THREE.MathUtils.degToRad(probe.fov) / 2)) : 0;
  return { x, y, depth, scale, visible: depth > 0 && x >= 0 && x <= width && y >= 0 && y <= height };
};

/** A thing to frame: a ball of the world that holds all of it. */
export interface Framing {
  /** The middle of what must be in the picture. */
  subject: Vec3;
  /** World units from `subject` to the farthest part of it that must be in the picture. */
  radius: number;
  /** Where the camera stands, seen from the subject: only the direction counts, the distance is worked out. */
  from: Vec3;
  /** The lens. 35 when left out. */
  fov?: number;
  /** How much of the clear part of the frame the ball takes, 0 to 1. 0.85 when left out; lower is a wider view. */
  fill?: number;
  /** The part of the frame the ball stays inside, as [left, top, right, bottom] in fractions of the frame. When
   *  left out it is clear of the edges, the watermark and the captions at their usual height: [0.06, 0.1, 0.94, 0.7].
   *  A video that moves its captions gives its own. */
  clear?: readonly [number, number, number, number];
  roll?: number;
}

export const CLEAR: readonly [number, number, number, number] = [0.06, 0.1, 0.94, 0.7];

const right = new THREE.Vector3(), upward = new THREE.Vector3(), aim = new THREE.Vector3();

/**
 * The camera that shows all of a thing, as large as `fill` allows, in the clear part of the frame: above the
 * captions and inside the edges. It stands off in the direction `from` and aims beside the subject, so the subject
 * sits in the middle of the clear part and not in the middle of the frame. A key of cameraPath can be one:
 * `{ at: 0, ...frameOn({ subject, radius, from }) }`.
 */
export const frameOn = (f: Framing, width = 1080, height = 1920): Required<Shot> => {
  if (!(f.radius > 0)) throw new Error("frameOn needs a radius above 0");
  const [l, t, r, b] = f.clear ?? CLEAR;
  if (!(r > l && b > t)) throw new Error("frameOn's clear part is [left, top, right, bottom] with right > left and bottom > top");
  const fov = f.fov ?? DEFAULT_FOV, fill = Math.min(1, Math.max(0.05, f.fill ?? 0.85));
  if (![...f.subject, ...f.from, f.radius, fov, fill, f.roll ?? 0, l, t, r, b, width, height].every(Number.isFinite)
    || fov <= 0 || fov >= 180 || width <= 0 || height <= 0) {
    throw new Error("frameOn needs finite numbers, a lens between 0 and 180 degrees and a frame with a size");
  }
  const tan = Math.tan(THREE.MathUtils.degToRad(fov) / 2), aspect = width / height;
  // Far enough that the ball fits the clear part both ways (the frame is narrow, so the width usually decides).
  // A ball seen from d away looks as wide as one of radius r / sqrt(1 - (r/d)^2) drawn flat at its middle, so the
  // distance comes from its outline and not from its radius. Away from the middle of the frame a ball is drawn
  // stretched, by 1 / cos^2 of the angle it stands off the lens's axis, and more on its outer side than its inner:
  // `off` allows twice that stretch for where it will sit.
  const half = fill * tan * Math.min(b - t, (r - l) * aspect);
  const off = 1 + 2 * (((l + r - 1) * tan * aspect) ** 2 + ((1 - (t + b)) * tan) ** 2);
  const distance = f.radius * Math.sqrt(1 + 1 / (half * half)) * off * 1.02;
  aim.set(...f.from);
  if (aim.lengthSq() === 0) throw new Error("frameOn needs a direction in `from`");
  aim.normalize().multiplyScalar(distance);
  const position: Vec3 = [f.subject[0] + aim.x, f.subject[1] + aim.y, f.subject[2] + aim.z];
  // where the subject should land, from the frame's middle: right and up, in half frames
  const wantX = l + r - 1, wantY = 1 - (t + b);
  const shot: Required<Shot> = { position, target: [...f.subject] as unknown as Vec3, fov, roll: f.roll ?? 0 };
  // aim beside the subject until it lands there: turning the camera moves it a little less than the sum says
  for (let i = 0; i < 6; i++) {
    poseCamera(probe, shot, aspect);
    v.set(...f.subject).project(probe);
    right.setFromMatrixColumn(probe.matrixWorld, 0);
    upward.setFromMatrixColumn(probe.matrixWorld, 1);
    const dx = (v.x - wantX) * tan * aspect * distance, dy = (v.y - wantY) * tan * distance;
    shot.target = [shot.target[0] + right.x * dx + upward.x * dy, shot.target[1] + right.y * dx + upward.y * dy,
      shot.target[2] + right.z * dx + upward.z * dy];
  }
  return shot;
};
