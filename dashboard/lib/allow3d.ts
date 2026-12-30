import type { GpuStatus, Video } from "./types";
import { FREESTYLE, isMixedScenes, normalizeStyle } from "./visualStyles";

/**
 * Freestyle's Allow 3D switch (TMDEV-272).
 *
 * A Freestyle video has no style: the agent draws every scene itself. With the
 * switch on, the agent films the whole video in 3D (a lit place and a camera
 * that moves through it); with it off the video is 2D. A person sets it at the topic, beside the style, and
 * only while some renderer's GPU is working (the API is the authority and
 * refuses otherwise). It exists only inside Freestyle: a style a person picks
 * has no switch.
 */

export type Allow3dGate = "ok" | "loading" | "unknown" | "unavailable";

/** Whether the switch can be turned on now. Like the mascots, a page that has
 *  not loaded GET /render/gpu yet counts as NOT able to: an untouched control
 *  must never send what the API would refuse. Turning it off is always possible. */
export function allow3dGate(gpu: Pick<GpuStatus, "status"> | null | undefined): Allow3dGate {
  if (!gpu) return "loading";
  if (gpu.status === "working") return "ok";
  return gpu.status === "unknown" ? "unknown" : "unavailable";
}

/** The tooltip, the same wherever the switch is. */
export const ALLOW_3D_TITLE =
  "The agent films this Freestyle video in 3D: a lit place with a camera that moves through it. " +
  "Off keeps it 2D. Needs a renderer with a working GPU.";

/** A stored or sent switch read as a boolean: the API sends 0 or 1. */
export function allow3dOn(raw: boolean | number | null | undefined): boolean {
  return raw === true || raw === 1;
}

/** Whether the switch belongs beside this style choice: only for Freestyle. On a
 *  domain, "" (no style) counts, because the domain's videos are then Freestyle. */
export function allow3dApplies(styleId: string | null | undefined, blankIsFreestyle = false): boolean {
  if (!styleId) return blankIsFreestyle;
  return normalizeStyle(styleId) === FREESTYLE;
}

/**
 * The line under the switch, or "": why it cannot be turned on, or, when it is
 * on and the GPU has gone since, what that means for new work.
 */
export function allow3dNote(on: boolean, gate: Allow3dGate): string {
  if (gate === "ok") return "";
  if (gate === "loading") return on ? "" : "Checking the GPU…";
  if (on) return "No renderer's GPU is working now. Videos are drawn in 2D until one is.";
  return gate === "unknown" ? "GPU not tested yet" : "Needs a working GPU";
}

/** Whether the control is disabled: off and not able to be turned on. One that
 *  is on stays enabled whatever the GPU says, so a person can turn it off. */
export function allow3dDisabled(on: boolean, gate: Allow3dGate): boolean {
  return !on && gate !== "ok";
}

/**
 * What an approval or a save sends for the switch. Nothing when the style is
 * not Freestyle (the API turns the switch off with the style) and nothing when
 * it is unchanged, so an untouched switch is never judged against a GPU that
 * has gone since.
 */
export function allow3dPayload(
  stored: boolean | number | null | undefined, styleId: string | null | undefined, selected: boolean,
): { allow_3d?: boolean } {
  if (!allow3dApplies(styleId)) return {};
  return selected === allow3dOn(stored) ? {} : { allow_3d: selected };
}

/**
 * The video window's "3D" row once the choice is frozen, or null for a video
 * that is not Freestyle (a picked style, or a mixed-scenes video from before 3.0).
 * The GPU is named only while the video is still to be drawn.
 */
export function allow3dRowText(
  video: Pick<Video, "visual_style" | "style_pick" | "allow_3d" | "drawn_in_3d" | "scene_config_path">,
  gpu: Pick<GpuStatus, "status"> | null | undefined,
): string | null {
  if (normalizeStyle(video.visual_style) !== FREESTYLE || isMixedScenes(video)) return null;
  if (allow3dOn(video.drawn_in_3d)) return "Allowed · this video has 3D scenes";
  if (!allow3dOn(video.allow_3d)) return "Off (2D only)";
  // Its scenes are written, and none is 3D: that is the agent's choice, whatever the GPU says now.
  if (video.scene_config_path) return "Allowed · drawn in 2D";
  const gate = allow3dGate(gpu);
  if (gate === "unknown" || gate === "unavailable") return "Allowed, but no GPU is working now: drawn in 2D";
  return "Allowed";
}
