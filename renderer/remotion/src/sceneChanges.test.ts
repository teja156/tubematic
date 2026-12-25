import { describe, expect, it } from "vitest";
import { crossfadeFrames, overlapFrames, type SceneSpan } from "./sceneChanges";

const scene = (startFrame: number, durationInFrames: number, fade?: number, type = "generated"): SceneSpan => ({
  type, startFrame, durationInFrames, ...(fade === undefined ? {} : { transitionToNext: { durationInFrames: fade } }),
});

describe("how a scene gives way to the next", () => {
  it("is a hard cut unless the scene asks for a crossfade", () => {
    for (const first of [scene(0, 100), scene(0, 100, 0), { ...scene(0, 100), transitionToNext: {} }]) {
      expect(crossfadeFrames([first, scene(100, 50)], 0)).toBe(0);
      expect(overlapFrames([first, scene(100, 50)], 0)).toBe(0);
    }
  });

  it("keeps the leaving scene under the whole of the next one's fade, so no frame is empty", () => {
    const scenes = [scene(0, 100, 12), scene(100, 50)];
    expect(crossfadeFrames(scenes, 0)).toBe(12);
    expect(overlapFrames(scenes, 0)).toBe(12);
    // a gap between the two is covered too, and scenes that already overlap are held only as long as needed
    expect(overlapFrames([scene(0, 90, 12), scene(100, 50)], 0)).toBe(22);
    expect(overlapFrames([scene(0, 106, 12), scene(100, 50)], 0)).toBe(6);
    expect(overlapFrames([scene(0, 200, 12), scene(100, 50)], 0)).toBe(0);
  });

  it("never fades longer than the next scene lasts, out of the last scene, or beside a TextReveal", () => {
    expect(crossfadeFrames([scene(0, 100, 40), scene(100, 20)], 0)).toBe(20);
    expect(crossfadeFrames([scene(0, 100, 8)], 0)).toBe(0);
    expect(crossfadeFrames([scene(0, 100, 8), scene(100, 50, undefined, "TextReveal")], 0)).toBe(0);
    expect(crossfadeFrames([scene(0, 100, -3), scene(100, 50)], 0)).toBe(0);
  });
});
