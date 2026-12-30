/**
 * lib/allow3d.ts (TMDEV-272): Freestyle's Allow 3D switch. The traps it guards:
 * the switch can be turned on only while a GPU works, yet one that is already
 * on must stay usable (so a person can turn it off) and must never be sent
 * again untouched, or a GPU gone since would refuse every approval; and it
 * exists only inside Freestyle.
 */
import { describe, expect, it } from "vitest";
import {
  allow3dApplies, allow3dDisabled, allow3dGate, allow3dNote, allow3dOn, allow3dPayload, allow3dRowText,
} from "@/lib/allow3d";
import type { GpuStatus, Video } from "@/lib/types";

const gpu = (status: GpuStatus["status"]) => ({ status });
type RowVideo = Parameters<typeof allow3dRowText>[0];
const video = (over: Partial<Video>): RowVideo =>
  ({ visual_style: "freestyle", style_pick: "", allow_3d: 0, drawn_in_3d: 0, scene_config_path: null, ...over });

describe("allow3dGate", () => {
  it("opens only while a GPU is working, and counts a status not loaded yet as closed", () => {
    expect(allow3dGate(gpu("working"))).toBe("ok");
    expect(allow3dGate(gpu("unknown"))).toBe("unknown");
    expect(allow3dGate(gpu("not_usable"))).toBe("unavailable");
    expect(allow3dGate(gpu("not_configured"))).toBe("unavailable");
    expect(allow3dGate(null)).toBe("loading");
    expect(allow3dGate(undefined)).toBe("loading");
  });
});

describe("allow3dOn", () => {
  it("reads the API's 1 and a true as on, everything else as off", () => {
    expect(allow3dOn(1)).toBe(true);
    expect(allow3dOn(true)).toBe(true);
    expect(allow3dOn(0)).toBe(false);
    expect(allow3dOn(false)).toBe(false);
    expect(allow3dOn(undefined)).toBe(false);
    expect(allow3dOn(null)).toBe(false);
  });
});

describe("allow3dApplies", () => {
  it("is true for Freestyle only (a pre-3.0 \"auto\" reads the same)", () => {
    expect(allow3dApplies("freestyle")).toBe(true);
    expect(allow3dApplies("auto")).toBe(true);
    expect(allow3dApplies("cartoon_3d")).toBe(false);
    expect(allow3dApplies("low_poly_skit")).toBe(false);
    expect(allow3dApplies("motion_graphics")).toBe(false);
  });

  it("counts no style as Freestyle only where the caller says so (a domain)", () => {
    expect(allow3dApplies("")).toBe(false);
    expect(allow3dApplies("", true)).toBe(true);
    expect(allow3dApplies(undefined, true)).toBe(true);
    expect(allow3dApplies("motion_graphics", true)).toBe(false);
  });
});

describe("allow3dDisabled and allow3dNote", () => {
  it("lets a person turn it on while the GPU works, with nothing to say", () => {
    expect(allow3dDisabled(false, "ok")).toBe(false);
    expect(allow3dNote(false, "ok")).toBe("");
    expect(allow3dNote(true, "ok")).toBe("");
  });

  it("disables an off switch and says why while no GPU works", () => {
    expect(allow3dDisabled(false, "unavailable")).toBe(true);
    expect(allow3dNote(false, "unavailable")).toBe("Needs a working GPU");
    expect(allow3dDisabled(false, "unknown")).toBe(true);
    expect(allow3dNote(false, "unknown")).toBe("GPU not tested yet");
    expect(allow3dDisabled(false, "loading")).toBe(true);
    expect(allow3dNote(false, "loading")).toBe("Checking the GPU…");
  });

  it("keeps an on switch usable when the GPU has gone since, and says what that means", () => {
    for (const gate of ["unavailable", "unknown"] as const) {
      expect(allow3dDisabled(true, gate)).toBe(false);
      expect(allow3dNote(true, gate)).toBe("No renderer's GPU is working now. Videos are drawn in 2D until one is.");
    }
    // while the status loads, nothing is claimed about a switch that is on
    expect(allow3dDisabled(true, "loading")).toBe(false);
    expect(allow3dNote(true, "loading")).toBe("");
  });
});

describe("allow3dPayload", () => {
  it("sends the switch only when it was changed", () => {
    expect(allow3dPayload(0, "freestyle", false)).toEqual({});
    expect(allow3dPayload(1, "freestyle", true)).toEqual({});
    expect(allow3dPayload(0, "freestyle", true)).toEqual({ allow_3d: true });
    expect(allow3dPayload(1, "freestyle", false)).toEqual({ allow_3d: false });
    expect(allow3dPayload(undefined, "freestyle", true)).toEqual({ allow_3d: true });
  });

  it("sends nothing with a style a person picked, whatever is held underneath", () => {
    expect(allow3dPayload(0, "motion_graphics", true)).toEqual({});
    expect(allow3dPayload(1, "cartoon_3d", false)).toEqual({});
  });
});

describe("allow3dRowText", () => {
  it("has no row for a video that is not Freestyle", () => {
    expect(allow3dRowText(video({ visual_style: "motion_graphics", allow_3d: 1 }), gpu("working"))).toBeNull();
    expect(allow3dRowText(video({ visual_style: "cartoon_3d" }), gpu("working"))).toBeNull();
    expect(allow3dRowText(video({ style_pick: "scenes", allow_3d: 1 }), gpu("working"))).toBeNull();
  });

  it("says off, allowed, and allowed with no GPU", () => {
    expect(allow3dRowText(video({}), gpu("working"))).toBe("Off (2D only)");
    expect(allow3dRowText(video({ allow_3d: 1 }), gpu("working"))).toBe("Allowed");
    expect(allow3dRowText(video({ allow_3d: 1 }), gpu("not_usable")))
      .toBe("Allowed, but no GPU is working now: drawn in 2D");
    expect(allow3dRowText(video({ allow_3d: 1 }), gpu("unknown")))
      .toBe("Allowed, but no GPU is working now: drawn in 2D");
    // not loaded yet: nothing is claimed about the GPU
    expect(allow3dRowText(video({ allow_3d: 1 }), null)).toBe("Allowed");
  });

  it("says drawn in 2D for a video whose scenes are written with none in 3D, whatever the GPU says now", () => {
    const drawnFlat = video({ allow_3d: 1, scene_config_path: "/jobs/v/scene-config.json" });
    expect(allow3dRowText(drawnFlat, gpu("working"))).toBe("Allowed · drawn in 2D");
    expect(allow3dRowText(drawnFlat, gpu("not_usable"))).toBe("Allowed · drawn in 2D");
  });

  it("names a video that has 3D scenes, whatever the GPU says now", () => {
    expect(allow3dRowText(video({ allow_3d: 1, drawn_in_3d: 1 }), gpu("not_usable")))
      .toBe("Allowed · this video has 3D scenes");
  });
});
