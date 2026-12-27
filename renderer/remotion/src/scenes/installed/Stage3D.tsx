/*
 * The stage of a Freestyle video's 3D scenes: a three.js canvas that is set up to film in, and nothing to film.
 *
 * A scene puts its own meshes and lights inside and passes the camera of the frame. The stage does the parts
 * that are the same for every 3D scene and easy to get wrong: it moves the camera before the frame is drawn,
 * lights the scene from its surroundings (built in code, nothing is loaded), turns on soft shadows, and runs the
 * lens: focus, bloom, tone mapping and vignette, in that order, on a wide-range buffer.
 *
 * It has no look. Every colour, light and material is the scene's, and so are the surroundings: a scene names the
 * colours of its own sky and ground. Cartoon 3D and Low-Poly Skit have their own engine (src/cartoon3d) with their
 * own looks; nothing here comes from it.
 *
 *   import Stage3D, { KeyLight, cameraPath, screenPoint } from "../../installed/Stage3D";
 *
 *   const move = cameraPath([
 *     { at: 0, position: [0, 1.2, 9], target: [0, 1, 0], fov: 32 },
 *     { at: 150, position: [4, 2.4, 6], target: [0, 1, 0], fov: 32, rest: true },
 *   ]);
 *   ...
 *   <Stage3D camera={move(frame)} surroundings={{ sky: "#1b2a4a", horizon: "#f2a65a", ground: "#2a1c14" }}
 *            background="surroundings" focus bloom={0.6} vignette={0.4}>
 *     <KeyLight position={[6, 8, 4]} color="#ffe2b8" intensity={3} />
 *     <mesh castShadow receiveShadow>...</mesh>
 *   </Stage3D>
 *
 * The frame loop: @remotion/three draws one frame per Remotion frame (frameloop "never", advance() once the React
 * tree of that frame has committed). The one useFrame below runs inside that draw and reads only what the scene
 * passed for this frame, so a frame is the same whenever and in whatever order it is drawn.
 */
import React, { useEffect, useLayoutEffect, useMemo, useRef } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import { ThreeCanvas } from "@remotion/three";
import { BloomEffect, DepthOfFieldEffect, EffectComposer, EffectPass, RenderPass, ToneMappingEffect, ToneMappingMode, VignetteEffect } from "postprocessing";
import { useVideoConfig } from "remotion";
import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { DEFAULT_FOV, poseCamera, type Shot, type Vec3 } from "./stage3dCamera";

export { cameraPath, frameOn, screenPoint, type Framing, type ScreenPoint, type Shot, type ShotKey, type Vec3 } from "./stage3dCamera";

/** What surrounds the scene and lights it from every side: the colours of an open sky and the ground under it,
 *  or `"studio"`, a neutral room with soft lamps (good for an object on a table, wrong for a landscape). */
export type Surroundings = "studio" | { sky: string; horizon?: string; ground: string };

/** The lens's focus. Everything within `sharp` of `distance` is sharp, in front of it and behind it. Beyond that
 *  the blur grows, and it is full `range` further on. */
export interface Focus {
  /** World units from the camera to what is in focus. The distance to the camera's target when left out, so the
   *  focus follows a moving camera by itself. */
  distance?: number;
  /** World units either side of `distance` that stay sharp: at least the depth of the subject. 0.3 of `distance`
   *  when left out. */
  sharp?: number;
  /** World units over which the blur then grows to full. `distance` when left out. */
  range?: number;
  /** How large the blur gets. 3 when left out. */
  blur?: number;
}

export interface Bloom {
  /** How strong the glow is. */
  strength: number;
  /** How bright a pixel must be to glow. 1 is the brightest a lit white surface gets, so at 1 only light sources,
   *  emissive materials above 1 and hard highlights glow. */
  threshold?: number;
  /** How far the glow spreads, 0 to 1. */
  radius?: number;
}

export interface Stage3DProps {
  /** The camera of this frame. Work it out from useCurrentFrame(), usually with cameraPath. */
  camera: Shot;
  /** The scene: meshes, groups and lights. */
  children?: React.ReactNode;
  /** Light from all around, which fills the shadows and shows in every glossy surface. `false` for none (deep
   *  space, a dark room lit by its own lamps). "studio" when left out. */
  surroundings?: Surroundings | false;
  /** How bright the surroundings' light is. 1 when left out. */
  surroundingsStrength?: number;
  /** What is behind everything: a colour, or `"surroundings"` to see the sky and ground that light the scene. */
  background?: string;
  /** Air that hides the distance: things fade into `color` between `near` and `far` world units from the camera. */
  fog?: { color: string; near: number; far: number };
  /** Lights marked castShadow throw soft shadows. On unless `false`. */
  shadows?: boolean;
  /** Overall brightness after lighting, like a camera's exposure. 1 when left out. */
  exposure?: number;
  /** How bright values are folded into what a screen can show: "filmic" rolls highlights off softly and mutes
   *  very saturated colours, "neutral" keeps colours as they were mixed, "agx" is the flattest. "filmic" when left out. */
  tone?: "filmic" | "neutral" | "agx";
  /** Depth of field. `true` focuses on the camera's target. */
  focus?: Focus | boolean;
  /** Glow around what is brighter than white. A number is the strength. */
  bloom?: Bloom | number;
  /** Darkens the corners, 0 to 1. */
  vignette?: number;
  /** The nearest and farthest distance the camera draws. 0.1 and 1000 when left out. */
  near?: number;
  far?: number;
}

const TONES = { filmic: ToneMappingMode.ACES_FILMIC, neutral: ToneMappingMode.NEUTRAL, agx: ToneMappingMode.AGX };

/** The sky and the ground as a ball around the scene, for the light they give. */
const skyBall = (s: Exclude<Surroundings, "studio">): THREE.Scene => {
  const sky = new THREE.Color(s.sky), ground = new THREE.Color(s.ground);
  const horizon = s.horizon ? new THREE.Color(s.horizon) : sky.clone().lerp(ground, 0.5);
  const geo = new THREE.SphereGeometry(50, 48, 32);
  const pos = geo.getAttribute("position");
  const colors = new Float32Array(pos.count * 3);
  const c = new THREE.Color();
  for (let i = 0; i < pos.count; i++) {
    const h = pos.getY(i) / 50; // -1 straight down, 0 the horizon, 1 straight up
    // the horizon's colour is a band: it gives way to the sky quickly, as haze does
    if (h >= 0) c.copy(horizon).lerp(sky, Math.pow(h, 0.45));
    else c.copy(horizon).lerp(ground, Math.pow(-h, 0.35));
    colors.set([c.r, c.g, c.b], i * 3);
  }
  geo.setAttribute("color", new THREE.BufferAttribute(colors, 3));
  const scene = new THREE.Scene();
  scene.add(new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.BackSide })));
  return scene;
};

type Rig = {
  key: string;
  composer: EffectComposer;
  passes: EffectPass[];
  focus: DepthOfFieldEffect | null;
  bloom: BloomEffect | null;
  tone: ToneMappingEffect;
  vignette: VignetteEffect | null;
};
type Lit = { key: string; texture: THREE.Texture | null; target: THREE.WebGLRenderTarget | null };

const size = new THREE.Vector2(), to = new THREE.Vector3();

// The library's focus has no sharp zone: its blur starts growing at the focus distance itself, so a subject with
// any depth is soft on its near and far side. One line of its shader is rewritten to start the blur `focusSharp`
// away. FOCUS_FROM is that line as postprocessing 6.39 ships it; sharpZone() says whether it was found.
const FOCUS_FROM = "smoothstep(0.0,focusRange,abs(signedDistance))";
const FOCUS_TO = "smoothstep(focusSharp,focusSharp+focusRange,abs(signedDistance))";
/** Gives a focus effect its sharp zone. False when the library's shader is not the one this was written for: the
 *  focus then works as the library's own, without the zone. */
export const sharpZone = (focus: DepthOfFieldEffect): boolean => {
  const m = focus.cocMaterial;
  if (!m.fragmentShader.includes(FOCUS_FROM)) return false;
  m.fragmentShader = m.fragmentShader.replace(FOCUS_FROM, FOCUS_TO).replace("uniform float focusRange;", "uniform float focusRange;uniform float focusSharp;");
  m.uniforms.focusSharp = new THREE.Uniform(0);
  m.needsUpdate = true;
  return true;
};

const Lens: React.FC<Omit<Stage3DProps, "children">> = (props) => {
  const { gl, scene, camera } = useThree();
  const now = useRef(props);
  now.current = props;
  const rig = useRef<Rig | null>(null);
  const lit = useRef<Lit>({ key: "", texture: null, target: null });
  useEffect(() => () => {
    rig.current?.composer.dispose();
    lit.current.target?.dispose();
    scene.environment = null;
  }, [scene]);

  useFrame(() => {
    const p = now.current;
    const cam = camera as THREE.PerspectiveCamera;
    gl.getSize(size);
    cam.near = p.near ?? 0.1;
    cam.far = p.far ?? 1000;
    poseCamera(cam, p.camera, size.x / size.y);

    // the surroundings, rebuilt only when the scene names other ones
    const s = p.surroundings ?? "studio";
    const litKey = JSON.stringify(s);
    if (lit.current.key !== litKey) {
      lit.current.target?.dispose();
      let target: THREE.WebGLRenderTarget | null = null;
      if (s) {
        const pmrem = new THREE.PMREMGenerator(gl);
        const around = s === "studio" ? new RoomEnvironment() : skyBall(s);
        target = pmrem.fromScene(around, 0.03);
        pmrem.dispose();
        // only the light it gave is kept: a scene whose sky changes would otherwise leave one ball behind per change
        around.traverse((o) => {
          const mesh = o as THREE.Mesh;
          mesh.geometry?.dispose();
          for (const m of ([] as THREE.Material[]).concat(mesh.material ?? [])) m.dispose();
        });
      }
      lit.current = { key: litKey, texture: target?.texture ?? null, target };
    }
    scene.environment = lit.current.texture;
    scene.environmentIntensity = p.surroundingsStrength ?? 1;
    if (p.background === "surroundings" && lit.current.texture) {
      scene.background = lit.current.texture;
      scene.backgroundIntensity = 1;
    } else {
      const bg = scene.background instanceof THREE.Color ? scene.background : new THREE.Color();
      scene.background = bg.set(p.background && p.background !== "surroundings" ? p.background : "#000000");
    }
    if (p.fog) {
      const fog = scene.fog instanceof THREE.Fog ? scene.fog : new THREE.Fog(p.fog.color);
      fog.color.set(p.fog.color);
      fog.near = p.fog.near;
      fog.far = p.fog.far;
      scene.fog = fog;
    } else scene.fog = null;

    // the lens: one chain per set of effects in use, their amounts set every frame
    const key = `${p.focus ? 1 : 0}${p.bloom ? 1 : 0}${p.vignette ? 1 : 0}${p.tone ?? "filmic"}`;
    if (rig.current?.key !== key) {
      rig.current?.composer.dispose();
      const composer = new EffectComposer(gl, { multisampling: 4, frameBufferType: THREE.HalfFloatType });
      composer.addPass(new RenderPass(scene, cam));
      const passes: EffectPass[] = [];
      const focus = p.focus ? new DepthOfFieldEffect(cam, { resolutionScale: 0.5 }) : null;
      if (focus) {
        sharpZone(focus);
        passes.push(new EffectPass(cam, focus));
      }
      const bloom = p.bloom ? new BloomEffect({ mipmapBlur: true, levels: 7 }) : null;
      const tone = new ToneMappingEffect({ mode: TONES[p.tone ?? "filmic"] });
      const vignette = p.vignette ? new VignetteEffect() : null;
      const last = new EffectPass(cam, ...[bloom, tone, vignette].filter((e): e is NonNullable<typeof e> => !!e));
      last.dithering = true; // a dark sky is a slow gradient, which bands at 8 bits without it
      passes.push(last);
      for (const pass of passes) composer.addPass(pass);
      rig.current = { key, composer, passes, focus, bloom, tone, vignette };
    }
    const r = rig.current;
    gl.getSize(size);
    r.composer.setSize(size.x, size.y, false);
    // an EffectPass copies the camera's near and far when it is built: hand them over, the focus reads depth with them
    for (const pass of r.passes) {
      (pass.fullscreenMaterial as unknown as { uniforms: Record<string, { value: THREE.Vector2 } | undefined> }).uniforms.cameraNearFar?.value.set(cam.near, cam.far);
    }
    if (r.focus) {
      const f: Focus = p.focus === true || !p.focus ? {} : p.focus;
      // the shader measures distance from the camera in a straight line, so the default is the line to the target
      const distance = f.distance ?? Math.max(0.1, to.set(...p.camera.target).distanceTo(cam.position));
      const coc = r.focus.cocMaterial;
      coc.focusDistance = distance;
      coc.focusRange = Math.max(0.001, f.range ?? distance);
      if (coc.uniforms.focusSharp) coc.uniforms.focusSharp.value = f.sharp ?? distance * 0.3;
      // the blur is counted in pixels of the buffer: scaled with it, a small preview is as soft as the full frame
      r.focus.bokehScale = (f.blur ?? 3) * gl.getPixelRatio();
    }
    if (r.bloom) {
      const b: Bloom = typeof p.bloom === "number" ? { strength: p.bloom } : (p.bloom as Bloom);
      r.bloom.intensity = b.strength;
      r.bloom.luminanceMaterial.threshold = b.threshold ?? 1;
      r.bloom.luminanceMaterial.smoothing = 0.2;
      r.bloom.mipmapBlurPass.radius = b.radius ?? 0.7;
    }
    if (r.vignette) {
      r.vignette.darkness = p.vignette ?? 0;
      r.vignette.offset = 0.3;
    }
    gl.toneMapping = THREE.NoToneMapping;
    gl.toneMappingExposure = p.exposure ?? 1;
    gl.outputColorSpace = THREE.SRGBColorSpace;
    gl.shadowMap.enabled = p.shadows !== false;
    gl.shadowMap.type = THREE.PCFSoftShadowMap;
    // a fixed step: no effect here reads the time, and none may start to
    r.composer.render(1 / 30);
  }, 1);
  return null;
};

/** A 3D canvas over the whole frame. See the top of this file. */
const Stage3D: React.FC<Stage3DProps> = ({ children, ...lens }) => {
  const { width, height } = useVideoConfig();
  return (
    <ThreeCanvas
      width={width}
      height={height}
      shadows={lens.shadows !== false}
      // R3F never draws below one buffer pixel per CSS pixel by itself, so a preview at half size or the stillness
      // strip at a fifth would cost a full frame each. The buffer follows the scale the frame is asked at.
      dpr={typeof window === "undefined" ? 1 : window.devicePixelRatio || 1}
      flat
      gl={{ antialias: false, stencil: false, powerPreference: "high-performance", preserveDrawingBuffer: true }}
      camera={{ fov: lens.camera.fov ?? DEFAULT_FOV, near: lens.near ?? 0.1, far: lens.far ?? 1000, position: [...lens.camera.position] }}
    >
      <Lens {...lens} />
      {children}
    </ThreeCanvas>
  );
};

export default Stage3D;

export interface KeyLightProps {
  /** Where the light comes from. Only the direction from `position` to `target` matters: the rays are parallel,
   *  like the sun's. */
  position: Vec3;
  /** What it points at. The origin when left out. */
  target?: Vec3;
  color?: string;
  /** 2 to 4 is daylight on a mid-grey surface. */
  intensity?: number;
  /** The light throws shadows inside a box this many world units across, centred on `target`. Make it just large
   *  enough for what is in view: a larger box gives blurrier shadow edges. 16 when left out. */
  area?: number;
  /** `false` for a light that throws no shadow (a fill or a rim). */
  shadow?: boolean;
}

/** The main light of a scene, with its shadow set up: a directional light whose shadow box follows `target`. */
export const KeyLight: React.FC<KeyLightProps> = ({ position, target = [0, 0, 0], color = "#ffffff", intensity = 3, area = 16, shadow = true }) => {
  const light = useMemo(() => new THREE.DirectionalLight(), []);
  useLayoutEffect(() => {
    light.position.set(...position);
    light.target.position.set(...target);
    light.target.updateMatrixWorld();
    light.color.set(color);
    light.intensity = intensity;
    light.castShadow = shadow;
    const cam = light.shadow.camera;
    const reach = light.position.distanceTo(light.target.position);
    cam.left = cam.bottom = -area / 2;
    cam.right = cam.top = area / 2;
    cam.near = 0.1;
    cam.far = reach + area;
    cam.updateProjectionMatrix();
    light.shadow.mapSize.set(2048, 2048);
    light.shadow.bias = -0.0002;
    light.shadow.normalBias = 0.03;
  });
  useEffect(() => () => light.dispose(), [light]);
  return (
    <>
      <primitive object={light} />
      <primitive object={light.target} />
    </>
  );
};
