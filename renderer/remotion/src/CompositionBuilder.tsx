import React, { useEffect, useState } from "react";
import {
  AbsoluteFill,
  Audio,
  Freeze,
  Sequence,
  continueRender,
  delayRender,
  interpolate,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { TextRevealScene, TimelineWord } from "./scenes/TextRevealScene";
import Subtitles, { SubtitleConfig } from "./scenes/installed/Subtitles";
import Watermark from "./Watermark";
import { MascotCue, MascotLayer } from "./mascot/MascotLayer";
import { TRANSITION_FRAMES, activeInsert, heldFrame, insertLook, transitionOf, type InsertWindow } from "./inserts/transitions";

// ── Types (the shape of scene-config.json; docs/developer/09-remotion-project.md) ───

interface MusicConfig {
  src: string;
  volume: number;
  startFrame: number;
  fadeOutFrames: number;
}

interface SfxEntry {
  src: string;
  startFrame: number;
  volume: number;
}

/** Controls the crossfade OUT of this scene into the next. */
interface TransitionConfig {
  /** Frames for the crossfade. Default: 8. Set to 0 to hard-cut. */
  durationInFrames?: number;
}

interface TextRevealSceneConfig {
  type: "TextReveal";
  startFrame: number;
  durationInFrames: number;
  fontSize?: number;
  lineHeight?: number;
  color?: string;
  backgroundColor?: string;
}

interface GeneratedSceneConfig {
  type: "generated";
  src: string;
  startFrame: number;
  durationInFrames: number;
  props?: Record<string, unknown>;
  /**
   * Which scenes/ subdirectory `src` resolves against.
   * "generated" (default) — agent-authored, bind-mounted, per-video.
   * "installed" — curated, committed library, baked into the image.
   * "external" — an installed external style package (TMDEV-252), `src` is
   *   `<style id>/components/<Name>`. A bundle compiles only its video's style
   *   (webpack-override.mjs).
   */
  source?: "generated" | "installed" | "external";
  /**
   * Crossfade transition OUT of this scene into the next.
   * Omit for the default 8-frame fade. Set durationInFrames: 0 to hard-cut.
   */
  transitionToNext?: TransitionConfig;
}

type SceneConfig = TextRevealSceneConfig | GeneratedSceneConfig;

/**
 * One insert scene (TMDEV-224): a short scene from an insert style (Code
 * Scenes, Format Packs) drawn over the main style's scenes and under the
 * captions. The agent writes `style`, the window and `props`; write_scene_config
 * fills `src` (the installed scene that draws the style), `palette` (the
 * video's canvas, which the insert follows) and `shift` (pixels the insert's
 * layout moves down, or up when negative, to stay clear of the main style's
 * captions). Its data is timed on the video's own frames, like the main's.
 */
interface InsertConfig {
  /** An insert style's id, or "custom": a scene written for this one video
   *  (`source` "generated"), full frame, on the video's clock from its window's
   *  first frame. */
  style: string;
  src: string;
  /** Which scenes/ folder `src` is in. Absent means "installed". */
  source?: "installed" | "generated";
  startFrame: number;
  durationInFrames: number;
  props?: Record<string, unknown>;
  palette?: Canvas;
  shift?: number;
  /** Frames the insert's first element takes to settle (filled by
   *  write_scene_config from the insert style's module). The scene holds that
   *  frame through its way in and its first frames: no insert opens empty. */
  firstFrames?: number;
}

/** What an insert scene is given beside its own data. */
export interface InsertPlacement {
  /** The insert's first frame on the video's clock: its data's frames are absolute. */
  origin: number;
  /** Frames the scene's Sequence starts before `origin` (the way in); the scene
   *  holds its first frame through them and its last frame through as many
   *  after its window (the way out). */
  lead: number;
  palette: Canvas;
  shift: number;
}

/**
 * The ground painted under every scene (TMDEV-101). A whole-video property,
 * never a per-scene one: alternating white and dark scenes flashes. Omitted
 * means "dark", which is what every video produced before the Stick Explainer
 * register used. Keep in sync: mcp/server.py's VALID_CANVASES /
 * CANVAS_BY_STYLE.
 */
type Canvas = "dark" | "light";

const CANVAS_COLOR: Record<Canvas, string> = {
  dark: "#0f0f0f",
  light: "#ffffff",
};

const DEFAULT_CANVAS: Canvas = "dark";

interface SceneConfigFile {
  totalFrames: number;
  fps: number;
  canvas?: Canvas;
  /**
   * Burned-in captions. Whole-video, like `canvas`, and ON when the key is
   * absent — an old scene-config.json written before this existed still gets
   * subtitles. Opting out is an explicit `{"enabled": false}`.
   */
  subtitles?: SubtitleConfig;
  music?: MusicConfig;
  /**
   * The mascot's cue track (a bare list), on a video that has a mascot. Data
   * only: the drawing code comes from the mascotPath render prop.
   */
  mascot?: MascotCue[];
  scenes: SceneConfig[];
  sfx: SfxEntry[];
  /** Insert scenes over the main style, in time order (TMDEV-224). */
  inserts?: InsertConfig[];
  /** The main style's transition into and out of an insert. */
  insertTransition?: string;
}

interface Timeline {
  totalFrames: number;
  fps: number;
  audioDurationSeconds: number;
  words: TimelineWord[];
}

// ── Props passed in via --props from server.py ─────────────────────────────

interface CompositionBuilderProps {
  sceneConfigPath: string;
  timelinePath: string;
  audioPath: string;
  /**
   * The watermark_enabled setting, passed by the render worker. Drawn unless
   * this is exactly false, so a caller that sends nothing (Studio preview, the
   * text audit) gets the mark. Deliberately a render prop and NOT a
   * scene-config.json key: that file is the agent's.
   */
  watermark?: boolean;
  /**
   * The video's mascot code, staged by the render worker under public/<id>/,
   * only on a video that has a mascot. Like `watermark`, a render prop and
   * never a scene-config.json key: the agent writes cues, never drawing code.
   * The text audit never passes it, so it never boots the mascot's page.
   */
  mascotPath?: string;
}

// ── Crossfade wrapper ───────────────────────────────────────────────────────
//
// Fades a scene in at its start and out at its end, using Remotion's
// useCurrentFrame() (which is rebased to 0 inside each <Sequence>).
// This gives every scene-boundary a smooth dissolve without touching the
// absolute startFrame positions, so audio sync is preserved exactly.

const DEFAULT_FADE = 8; // frames

const SceneWithFades: React.FC<{
  children: React.ReactNode;
  durationInFrames: number;
  fadeInFrames: number;
  fadeOutFrames: number;
}> = ({ children, durationInFrames, fadeInFrames, fadeOutFrames }) => {
  const frame = useCurrentFrame();

  // Each ramp only calls interpolate() when its own fade is non-zero, so the
  // input range is always strictly increasing (no degenerate [0,0,...] or
  // [...,N,N] case — this is what crashed before whenever a scene had no
  // preceding/following scene to fade from/into, i.e. almost always).
  // Math.min() combines the two ramps into one envelope and naturally handles
  // overlapping ramps on very short scenes too — no separate clamp needed.
  const fadeInOpacity =
    fadeInFrames > 0
      ? interpolate(
          frame,
          [0, Math.min(fadeInFrames, durationInFrames)],
          [0, 1],
          { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
        )
      : 1;

  const fadeOutOpacity =
    fadeOutFrames > 0
      ? interpolate(
          frame,
          [durationInFrames - Math.min(fadeOutFrames, durationInFrames), durationInFrames],
          [1, 0],
          { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
        )
      : 1;

  const opacity = Math.min(fadeInOpacity, fadeOutOpacity);

  // data-tm-layer marks the scene layer apart from the captions, watermark and
  // mascot drawn over it, so the text-layout audit can measure what the scene
  // itself shows on its first frame. An attribute changes nothing on screen.
  return (
    <AbsoluteFill style={{ opacity }} data-tm-layer="scene">
      {children}
    </AbsoluteFill>
  );
};

// ── Generated scene registry / lazy loader ─────────────────────────────────

const GeneratedScene: React.FC<{
  src: string;
  source?: "generated" | "installed" | "external";
  durationInFrames: number;
  props?: Record<string, unknown>;
  words: TimelineWord[];
}> = ({ src, source = "generated", durationInFrames, props = {}, words }) => {
  const [Component, setComponent] = useState<React.ComponentType<Record<string, unknown>> | null>(null);
  const [handle] = useState(() => delayRender(`Loading ${source} scene: ${src}`));

  useEffect(() => {
    // One explicit import() per source directory — webpack requires a
    // statically analyzable path per context; a single `${dir}/${src}` template
    // does not bundle every directory.
    const load =
      source === "installed"
        ? import(`./scenes/installed/${src}.tsx`)
        : source === "external"
          ? import(`./scenes/external/${src}.tsx`)
          : import(`./scenes/generated/${src}.tsx`);

    load
      .then((mod) => {
        const comp = mod.default ?? Object.values(mod)[0];
        setComponent(() => comp as React.ComponentType<Record<string, unknown>>);
        continueRender(handle);
      })
      .catch((err) => {
        console.error(`Failed to load ${source} scene "${src}":`, err);
        continueRender(handle);
      });
  }, [src, source, handle]);

  // Transparent, not dark: the canvas below already paints the video's own
  // ground, and hardcoding a dark fill here would punch a black rectangle
  // through a light-canvas video. Under the dark canvas this looks identical
  // to what it always did.
  if (!Component) return <AbsoluteFill />;
  return <Component durationInFrames={durationInFrames} words={words} {...props} />;
};

// ── Inserts (TMDEV-224) ─────────────────────────────────────────────────────
//
// The main layer wraps every scene. During an insert's transition it slides
// (push) or is veiled in the canvas colour (dip); while the insert covers the
// frame it is hidden with visibility, which skips its paint but keeps it
// mounted, so it resumes on the picture its frame gives it.

const MainLayer: React.FC<{
  children: React.ReactNode;
  windows: InsertWindow[];
  transition: ReturnType<typeof transitionOf>;
  canvasColor: string;
}> = ({ children, windows, transition, canvasColor }) => {
  const frame = useCurrentFrame();
  const at = windows.length ? activeInsert(frame, windows, transition) : null;
  const look = at ? insertLook(transition, at.progress, 1080, frame) : null;
  return (
    <AbsoluteFill
      style={{
        visibility: look?.covers ? "hidden" : undefined,
        transform: look && look.mainShiftX !== 0 ? `translateX(${look.mainShiftX}px)` : undefined,
      }}
    >
      {children}
      {look && look.veilOpacity > 0 && (
        <AbsoluteFill style={{ backgroundColor: canvasColor, opacity: look.veilOpacity }} />
      )}
    </AbsoluteFill>
  );
};

/** One insert, inside its own Sequence, which starts `lead` frames before the
 *  window (so the frame here is local to that). */
const InsertFrame: React.FC<{
  children: React.ReactNode;
  durationInFrames: number;
  startFrame: number;
  lead: number;
  transition: ReturnType<typeof transitionOf>;
}> = ({ children, durationInFrames, startFrame, lead, transition }) => {
  const local = useCurrentFrame();
  const frame = local + startFrame - lead;
  const at = activeInsert(frame, [{ startFrame, durationInFrames }], transition);
  const look = insertLook(transition, at ? at.progress : 0, 1080, frame);
  if (look.insertOpacity <= 0) return null;
  return (
    <AbsoluteFill
      data-tm-layer="insert"
      style={{
        opacity: look.insertOpacity < 1 ? look.insertOpacity : undefined,
        transform: look.insertShiftX !== 0 ? `translateX(${look.insertShiftX}px)` : undefined,
        clipPath: look.insertClipPath ?? (look.insertClipLeft > 0 ? `inset(0 0 0 ${look.insertClipLeft}px)` : undefined),
      }}
    >
      {children}
    </AbsoluteFill>
  );
};

/** A custom scene's clock, inside its insert's Sequence (which starts `lead`
 *  frames before the window). The scene sees frame 0 at the window's first
 *  frame, like any scene of the video. It holds the frame its first element
 *  has settled on (`firstFrames`) through the way in and until then, and its
 *  last frame through the way out, so it never opens or closes empty. */
const CustomSceneClock: React.FC<{ children: React.ReactNode; lead: number; firstFrames: number; durationInFrames: number }> = ({
  children,
  lead,
  firstFrames,
  durationInFrames,
}) => {
  const local = useCurrentFrame() - lead;
  const held = heldFrame(0, firstFrames, durationInFrames);
  return <Freeze frame={Math.min(Math.max(local, held), durationInFrames - 1)}>{children}</Freeze>;
};

/** Hides what it wraps (the mascot) for the whole of every insert window and
 *  its transition frames on either side, `lead` frames each. */
const HiddenDuringInserts: React.FC<{ children: React.ReactNode; windows: InsertWindow[]; lead: number }> = ({
  children,
  windows,
  lead,
}) => {
  const frame = useCurrentFrame();
  const inside = windows.some((w) => frame >= w.startFrame - lead && frame < w.startFrame + w.durationInFrames + lead);
  return <AbsoluteFill style={{ visibility: inside ? "hidden" : undefined }}>{children}</AbsoluteFill>;
};

// ── Main composition ────────────────────────────────────────────────────────

export const CompositionBuilder: React.FC<CompositionBuilderProps> = ({
  sceneConfigPath,
  timelinePath,
  audioPath,
  watermark,
  mascotPath,
}) => {
  const [sceneConfig, setSceneConfig] = useState<SceneConfigFile | null>(null);
  const [timeline, setTimeline] = useState<Timeline | null>(null);
  // delayRender tells Remotion to pause frame rendering until continueRender is called.
  // Without this, all frames render before useEffect fires, showing only black.
  const [handle] = useState(() => delayRender("Loading scene config and timeline"));
  const { durationInFrames } = useVideoConfig();

  useEffect(() => {
    Promise.all([
      fetch(sceneConfigPath).then((r) => r.json()),
      fetch(timelinePath).then((r) => r.json()),
    ])
      .then(([cfg, tl]) => {
        setSceneConfig(cfg as SceneConfigFile);
        setTimeline(tl as Timeline);
        continueRender(handle);
      })
      .catch((err) => {
        console.error("CompositionBuilder: failed to load assets", err);
        continueRender(handle);
      });
  }, [sceneConfigPath, timelinePath, handle]);

  if (!sceneConfig || !timeline) {
    return <AbsoluteFill style={{ backgroundColor: "#0f0f0f" }} />;
  }

  // Painted under every scene. A scene that sets its own opaque background
  // still covers this, so nothing that predates the canvas key changes; a
  // scene built for the light register simply leaves its background alone.
  const canvasColor = CANVAS_COLOR[sceneConfig.canvas ?? DEFAULT_CANVAS];
  const inserts = sceneConfig.inserts ?? [];
  const transition = transitionOf(sceneConfig.insertTransition);

  return (
    <AbsoluteFill style={{ backgroundColor: canvasColor }}>
      {/* Voice audio — always mounted; audioPath is a direct prop */}
      <Audio src={audioPath} volume={1} />

      {/* ── Background music ─────────────────────────────────────────────── */}
      {sceneConfig.music && (
        <Sequence from={sceneConfig.music.startFrame}>
          <Audio
            src={sceneConfig.music.src}
            volume={(f) => {
              const music = sceneConfig.music!;
              const fadeStart = durationInFrames - music.fadeOutFrames;
              if (f < fadeStart) return music.volume;
              return music.volume * Math.max(0, 1 - (f - fadeStart) / music.fadeOutFrames);
            }}
            endAt={durationInFrames - (sceneConfig.music.startFrame ?? 0)}
          />
        </Sequence>
      )}

      {/* ── SFX ──────────────────────────────────────────────────────────── */}
      {(sceneConfig.sfx ?? []).map((sfx, i) => (
        <Sequence key={i} from={sfx.startFrame}>
          <Audio src={sfx.src} volume={sfx.volume ?? 0.6} />
        </Sequence>
      ))}

      {/* ── Scenes (the main style) ──────────────────────────────────────── */}
      <MainLayer windows={inserts} transition={transition} canvasColor={canvasColor}>
      {sceneConfig.scenes.map((scene, i) => {
        if (scene.type === "TextReveal") {
          return (
            <Sequence
              key={i}
              from={scene.startFrame}
              durationInFrames={scene.durationInFrames}
            >
              <TextRevealScene
                words={timeline.words}
                startFrame={scene.startFrame}
                durationInFrames={scene.durationInFrames}
                fontSize={scene.fontSize}
                lineHeight={scene.lineHeight}
                color={scene.color}
                backgroundColor={scene.backgroundColor}
              />
            </Sequence>
          );
        }

        if (scene.type === "generated") {
          // Crossfade: fade-in duration comes from the PREVIOUS scene's
          // transitionToNext (they share the same overlap window).
          // Fade-out duration comes from THIS scene's transitionToNext.
          const prev = sceneConfig.scenes[i - 1];
          const fadeInFrames =
            prev?.type === "generated"
              ? (prev.transitionToNext?.durationInFrames ?? DEFAULT_FADE)
              : 0;
          const fadeOutFrames =
            i < sceneConfig.scenes.length - 1
              ? (scene.transitionToNext?.durationInFrames ?? DEFAULT_FADE)
              : 0; // no fade-out on the last scene

          return (
            <Sequence
              key={i}
              from={scene.startFrame}
              durationInFrames={scene.durationInFrames}
            >
              <SceneWithFades
                durationInFrames={scene.durationInFrames}
                fadeInFrames={fadeInFrames}
                fadeOutFrames={fadeOutFrames}
              >
                <GeneratedScene
                  src={scene.src}
                  source={scene.source}
                  durationInFrames={scene.durationInFrames}
                  props={scene.props}
                  words={timeline.words}
                />
              </SceneWithFades>
            </Sequence>
          );
        }

        return null;
      })}
      </MainLayer>

      {/* ── Inserts ──────────────────────────────────────────────────────── */}
      {/* Over the main style and under the mascot and the captions, which
          stay on screen through an insert. */}
      {inserts.map((ins, i) => {
        // The Sequence also holds the transition frames on either side of
        // the window (see transitions.ts), during which the scene holds its
        // first and its last frame.
        const lead = TRANSITION_FRAMES[transition];
        const placement: InsertPlacement = {
          origin: ins.startFrame,
          lead,
          palette: ins.palette ?? sceneConfig.canvas ?? DEFAULT_CANVAS,
          shift: ins.shift ?? 0,
        };
        return (
          <Sequence key={`insert-${i}`} from={ins.startFrame - lead} durationInFrames={ins.durationInFrames + 2 * lead}>
            <InsertFrame durationInFrames={ins.durationInFrames} startFrame={ins.startFrame} lead={lead}
                         transition={transition}>
              {/* No insert opens on an empty board: until its first element has
                  settled, the scene shows the frame on which it has, through the
                  way in and its first frames. One place for every insert style. */}
              {ins.style === "custom" ? (
                <CustomSceneClock lead={lead} firstFrames={ins.firstFrames ?? 0} durationInFrames={ins.durationInFrames}>
                  <AbsoluteFill data-tm-custom-scene="">
                    <GeneratedScene
                      src={ins.src}
                      source="generated"
                      durationInFrames={ins.durationInFrames}
                      props={ins.props}
                      words={timeline.words}
                    />
                  </AbsoluteFill>
                </CustomSceneClock>
              ) : (
              <Freeze frame={heldFrame(lead, ins.firstFrames, ins.durationInFrames)}
                      active={(f) => f < heldFrame(lead, ins.firstFrames, ins.durationInFrames)}>
                <GeneratedScene
                  src={ins.src}
                  source={ins.source ?? "installed"}
                  durationInFrames={ins.durationInFrames}
                  props={{ ...(ins.props ?? {}), insert: placement }}
                  words={timeline.words}
                />
              </Freeze>
              )}
            </InsertFrame>
          </Sequence>
        );
      })}

      {/* ── Mascot ───────────────────────────────────────────────────────── */}
      {/* Over every scene and under the captions, outside any Sequence (its
          cue frames are absolute, like the word timings). Only when the
          worker staged code AND the config has cues. */}
      {mascotPath && Array.isArray(sceneConfig.mascot) && sceneConfig.mascot.length > 0 && (
        <HiddenDuringInserts windows={inserts} lead={TRANSITION_FRAMES[transition]}>
          <MascotLayer mascotPath={mascotPath} cues={sceneConfig.mascot} />
        </HiddenDuringInserts>
      )}

      {/* ── Subtitles ────────────────────────────────────────────────────── */}
      {/*
        Last, so it paints over every scene, and deliberately NOT inside a
        Sequence: a Sequence would rebase useCurrentFrame() while the word
        timings stay absolute, and SceneWithFades would dissolve the captions
        at every scene boundary. Default-on — an absent key is enabled.
      */}
      <Subtitles
        words={timeline.words}
        canvas={sceneConfig.canvas ?? DEFAULT_CANVAS}
        {...(sceneConfig.subtitles ?? {})}
      />

      {/* ── Watermark ────────────────────────────────────────────────────── */}
      {/* Last and outside any Sequence, like the captions. Takes nothing from
          scene-config.json — see Watermark.tsx. */}
      {watermark !== false && <Watermark />}
    </AbsoluteFill>
  );
};
