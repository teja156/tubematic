/*
 * The camera of a Freestyle video's 3D scenes (Stage3D.tsx): where it stands, what it looks at and how long its
 * lens is, at a frame.
 *
 * A scene describes a move as a few keys (at this frame the camera is here, looking there) and reads the camera
 * of any frame from them. The path through the keys is one smooth curve: the camera passes a key without
 * stopping unless the key says `rest`, so a move in three legs is one move and not three.
 *
 * Pure functions of the frame, so a frame never depends on the frames drawn before it. `screenPoint` runs the
 * same camera over a point of the world, which is how a DOM label stays on the thing it names.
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
  // straight up or down has no "up" of its own: lean on the z axis there
  up.set(0, 1, 0);
  if (Math.abs(fwd.y) > 0.999) up.set(0, 0, -1);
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
