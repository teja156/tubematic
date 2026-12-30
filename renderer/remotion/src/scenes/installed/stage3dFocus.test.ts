// The sharp zone of the 3D stage's focus (Stage3D.tsx::sharpZone) is one rewritten line of the postprocessing
// library's own shader. This holds the rewrite to the installed library.
import { describe, expect, it } from "vitest";
import { DepthOfFieldEffect } from "postprocessing";
import * as THREE from "three";
import { sharpZone } from "./Stage3D";

describe("the stage's focus", () => {
  it("finds the library's blur line and starts the blur a sharp zone away", () => {
    const focus = new DepthOfFieldEffect(new THREE.PerspectiveCamera());
    expect(sharpZone(focus)).toBe(true);
    const shader = focus.cocMaterial.fragmentShader;
    expect(shader).toContain("uniform float focusSharp;");
    expect(shader).toContain("smoothstep(focusSharp,focusSharp+focusRange,abs(signedDistance))");
    expect(shader).not.toContain("smoothstep(0.0,focusRange");
    expect(focus.cocMaterial.uniforms.focusSharp.value).toBe(0);
  });

  it("leaves a shader it does not know as it is", () => {
    const focus = new DepthOfFieldEffect(new THREE.PerspectiveCamera());
    focus.cocMaterial.fragmentShader = "void main(){}";
    expect(sharpZone(focus)).toBe(false);
    expect(focus.cocMaterial.fragmentShader).toBe("void main(){}");
    expect(focus.cocMaterial.uniforms.focusSharp).toBeUndefined();
  });
});
