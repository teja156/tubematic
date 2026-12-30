// How one scene of the scene-config gives way to the next (CompositionBuilder.tsx draws it). Pure, so it is tested
// without a browser; mcp/text_audit.py::settled_window mirrors it to know when a scene is on screen alone.

export interface SceneSpan {
  type: string;
  startFrame: number;
  durationInFrames: number;
  transitionToNext?: { durationInFrames?: number };
}

/** Frames the scene after scene `i` takes to fade in over it: 0, a hard cut, unless scene `i` asks for a crossfade
 *  (`transitionToNext`) and both are generated scenes. Never longer than the next scene. */
export const crossfadeFrames = (scenes: SceneSpan[], i: number): number => {
  const scene = scenes[i];
  const next = scenes[i + 1];
  if (!next || scene.type !== "generated" || next.type !== "generated") return 0;
  return Math.max(0, Math.min(scene.transitionToNext?.durationInFrames ?? 0, next.durationInFrames));
};

/** Frames scene `i` stays on screen past its own end, so the next scene's fade has a picture under it to the last
 *  frame, a gap between the two included. */
export const overlapFrames = (scenes: SceneSpan[], i: number): number => {
  const fade = crossfadeFrames(scenes, i);
  if (!fade) return 0;
  const { startFrame, durationInFrames } = scenes[i];
  return Math.max(0, scenes[i + 1].startFrame + fade - (startFrame + durationInFrames));
};
