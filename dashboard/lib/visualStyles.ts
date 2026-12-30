import type { GpuStatus, Video, VisualStyleInfo } from "./types";

/**
 * Labels and picker options for the visual styles, and the one place that
 * decides how a video's style reads once the choice is frozen.
 *
 * The list is data: one style pack per style on the API side
 * (tubematic_core/style_packs/), served by GET /visual-styles and shared by
 * VisualStylesProvider. "freestyle" is not a pack: it is no style at all, and the
 * agent draws the whole video for its topic. A pack applies only when a person
 * picks it. Every function here takes the fetched list, and `null` while it has
 * not loaded.
 */

/** The id of the style that is no style (the API's first row, and the default). */
export const FREESTYLE = "freestyle";

/** What a pre-3.0 page may still hold in memory for Freestyle. Read, never sent. */
const LEGACY_AUTO = "auto";

/** A stored style value read for display or grouping: "", nothing, and the
 *  pre-3.0 "auto" all mean Freestyle. */
export function normalizeStyle(value: string | undefined | null): string {
  return !value || value === LEGACY_AUTO ? FREESTYLE : value;
}

/** Only on videos from before 3.0: style_pick "scenes" under Freestyle. */
const MIXED_SCENES_LABEL = "Mixed scenes";

/** Whether this video is a mixed-scenes video (a pre-3.0 video; it has no pack). */
export function isMixedScenes(video: Pick<Video, "visual_style" | "style_pick">): boolean {
  return normalizeStyle(video.visual_style) === FREESTYLE && (video.style_pick ?? "") === "scenes";
}

export interface VideoIdea { opening: string; middle: string; payoff: string }

/** videos.idea: a JSON string of three lines, or "" when there is none. Null unless it
 *  parses to an object whose opening, middle and payoff are all non-empty strings. */
export function parseIdea(raw: string | null | undefined): VideoIdea | null {
  if (typeof raw !== "string" || raw.trim() === "") return null;
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return null;
  }
  if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) return null;
  const o = parsed as Record<string, unknown>;
  const { opening, middle, payoff } = o;
  if (![opening, middle, payoff].every((x) => typeof x === "string" && x.trim() !== "")) return null;
  return { opening: opening as string, middle: middle as string, payoff: payoff as string };
}

/**
 * Whether a style that needs an OpenAI key can be produced on this install.
 *
 * GET /settings masks every secret to "" when unset and to a dotted mask
 * otherwise, so this reads set-versus-unset without ever seeing the key. One
 * known mismatch: a key supplied only through the API's environment (the test
 * stack does this) reads as unset here while the API accepts it. Settings not
 * loaded (undefined) counts as available, leaving the API, the authority, to
 * refuse with its own message rather than greying out a valid option.
 */
export function illustratedAvailable(
  settings: { openai_api_key?: string } | null | undefined,
): boolean {
  if (!settings) return true;
  return (settings.openai_api_key ?? "") !== "";
}

/**
 * Whether a GPU-only style can be produced: only while the renderers' GPU
 * status says "working". A page that has not loaded GET /render/gpu counts it
 * as available and leaves the refusal to the API.
 */
export function cartoon3dAvailable(gpu: Pick<GpuStatus, "status"> | null | undefined): boolean {
  if (!gpu) return true;
  return gpu.status === "working";
}

/** A style's display label: its pack label, marked when it is experimental. */
function labelOf(s: VisualStyleInfo): string {
  return s.experimental ? `${s.label} (experimental)` : s.label;
}

/** Why a style cannot be chosen on this install right now, or "". */
function unavailableReason(
  s: VisualStyleInfo,
  canUseOpenAI: boolean,
  gpu: Pick<GpuStatus, "status"> | null | undefined,
): string {
  // An installed external style's package problems are known to the API alone (TMDEV-252).
  if (s.external && s.available === false && !s.needs.openai_key && !s.needs.gpu) {
    return s.unavailable_reason || "unavailable";
  }
  if (s.needs.openai_key && !canUseOpenAI) return "needs an OpenAI key";
  if (s.needs.gpu && !cartoon3dAvailable(gpu)) {
    return gpu?.status === "unknown" ? "GPU not tested yet" : "needs a working GPU";
  }
  return "";
}

/** One row of the style picker (TMDEV-226). */
export interface StyleRow {
  value: string;
  label: string;
  experimental: boolean;
  gpu: boolean;
  /** Why the install cannot make it now, or "". */
  why: string;
  /** False for an insert style and for one the install cannot make: shown, never picked. */
  choosable: boolean;
  /** Stem of the preview files, or null when there is none (Freestyle, a value the list lacks). */
  preview: string | null;
  dimension: "2d" | "3d" | null;
  tagline: string;
  /** What the style is, for the preview window: its kind and its scope, each a label and a
   *  sentence. Empty for Freestyle, an insert style and an API that does not send them. */
  what?: { label: string; note: string }[];
  insert: boolean;
  /** An installed external style: its preview is served from its package. */
  external?: boolean;
}

export interface StyleGroup {
  key: "top" | "2d" | "3d" | "insert";
  title: string;
  note: string;
  rows: StyleRow[];
}

/** URL of a style's preview loop and poster, served from dashboard/public. */
export function previewUrls(stem: string, external = false): { video: string; poster: string } {
  // A built-in style's previews are static files of the dashboard image; an
  // installed external style's live in its package, behind the API (TMDEV-252).
  if (external) {
    return { video: `/external-style-previews/${stem}/preview.mp4`,
             poster: `/external-style-previews/${stem}/preview.webp` };
  }
  return { video: `/style-previews/${stem}.mp4`, poster: `/style-previews/${stem}.webp` };
}

function rowOf(s: VisualStyleInfo, canUseOpenAI: boolean, gpu: Pick<GpuStatus, "status"> | null | undefined): StyleRow {
  const insert = s.role === "insert";
  const why = unavailableReason(s, canUseOpenAI, gpu);
  return {
    value: s.id, label: s.label, experimental: s.experimental, gpu: s.needs.gpu, why,
    choosable: !insert && why === "", preview: s.preview ?? null,
    dimension: s.dimension ?? null, tagline: s.tagline ?? "", insert, external: s.external === true,
    what: [[s.kind_label, s.kind_note], [s.scope_label, s.scope_note]]
      .filter((pair): pair is [string, string] => !!pair[0] && !!pair[1])
      .map(([label, note]) => ({ label, note })),
  };
}

/**
 * The style picker's groups, in order: Freestyle (and the optional "none" row the
 * caller adds), the 2D styles, the 3D styles, then the insert styles, which are
 * listed so a person can see them but are never a video's style. Every group
 * comes from the pack fields (dimension, role, needs.gpu), so a new pack lands
 * in the right place by itself; a style an older API sends without a dimension
 * counts as 2D, and one without a role as a main style. Empty groups are left
 * out. Until the list loads, the only row is the value held, so the button
 * still names it.
 */
export function styleGroups(
  styles: VisualStyleInfo[] | null,
  canUseOpenAI: boolean,
  gpu?: Pick<GpuStatus, "status"> | null,
  current: string = "",
): StyleGroup[] {
  if (!styles) {
    if (!current) return [];
    return [{ key: "top", title: "", note: "", rows: [{
      value: current, label: styleLabel(current, null), experimental: false, gpu: false, why: "",
      choosable: true, preview: null, dimension: null, tagline: "", insert: false,
    }] }];
  }
  const rows = styles.map((s) => rowOf(s, canUseOpenAI, gpu));
  const top = rows.filter((r) => r.value === FREESTYLE);
  const rest = rows.filter((r) => r.value !== FREESTYLE);
  const groups: StyleGroup[] = [
    { key: "top", title: "", note: "", rows: top },
    { key: "2d", title: "2D", note: "", rows: rest.filter((r) => !r.insert && r.dimension !== "3d") },
    { key: "3d", title: "3D", note: "", rows: rest.filter((r) => !r.insert && r.dimension === "3d") },
    { key: "insert", title: "Inserts", note: "scenes inside another style, never a whole video",
      rows: rest.filter((r) => r.insert) },
  ];
  return groups.filter((g) => g.rows.length > 0);
}

/** Every style with a preview, in picker order: what the preview window steps through. */
export function previewableRows(groups: StyleGroup[]): StyleRow[] {
  return groups.flatMap((g) => g.rows).filter((r) => r.preview);
}

/** The built-in styles a release removed. The list from the API no longer holds
 *  them, and a published video still names one, so their names are kept here.
 *  Keep in sync with tubematic_core/visual_styles.py REMOVED_STYLE_LABELS. */
const REMOVED_STYLE_LABELS: Record<string, string> = {
  system_flow: "System Flow", terminal_doc: "Terminal Doc", whiteboard: "Whiteboard",
  stick: "Stick Explainer",
  process_cast: "Process Cast", comic_panels: "Comic Panels", archive_engraving: "Archive and Engraving",
};

/** The label for a stored value. A style a release removed reads as its name
 *  with "(removed)". Any other value the list does not hold (not loaded yet,
 *  or written by a newer backend) shows as itself rather than vanishing.
 *  Nothing reads as Freestyle. */
export function styleLabel(value: string | undefined | null, styles: VisualStyleInfo[] | null): string {
  const id = normalizeStyle(value);
  const s = styles?.find((x) => x.id === id);
  if (s) return labelOf(s);
  if (id in REMOVED_STYLE_LABELS) return `${REMOVED_STYLE_LABELS[id]} (removed)`;
  return id === FREESTYLE ? "Freestyle" : id;
}

/** How a Freestyle video's canvas reads. The stored value is a canvas, not a
 *  style name: a video on a dark canvas may still contain figures, so naming
 *  it "Photo Explainer" would be wrong. */
const CANVAS_LABELS: Record<string, string> = {
  dark: "dark canvas",
  light: "light canvas",
};

/** The style a video's frozen style row names, for its preview: the pack a
 *  person chose, or Cartoon 3D on a very old Freestyle video; "" for Freestyle and mixed
 *  scenes, which have no pack and no preview. Follows videoStyleLabel's reading. */
export function videoStyleId(
  video: Pick<Video, "visual_style" | "resolved_renderer" | "style_pick">,
): string {
  const chosen = normalizeStyle(video.visual_style);
  if (chosen !== FREESTYLE) return chosen;
  if (isMixedScenes(video)) return "";
  if (video.resolved_renderer === "cartoon_3d") return "cartoon_3d";
  return "";
}

/**
 * How a video's style reads on a card once the pickers are gone: a pack's
 * label; "Mixed scenes" for a video from before 3.0; Cartoon 3D for a very old
 * Freestyle video that settled on that renderer; otherwise "Freestyle", with
 * the canvas once the agent has chosen it ("Freestyle — dark canvas").
 */
export function videoStyleLabel(
  video: Pick<Video, "visual_style" | "resolved_visual_style" | "resolved_renderer" | "style_pick">,
  styles: VisualStyleInfo[] | null,
): string {
  const chosen = normalizeStyle(video.visual_style);
  if (chosen !== FREESTYLE) return styleLabel(chosen, styles);
  // A Cartoon 3D world has no canvas worth naming.
  if (video.resolved_renderer === "cartoon_3d" && !isMixedScenes(video)) return styleLabel("cartoon_3d", styles);
  const name = isMixedScenes(video) ? MIXED_SCENES_LABEL : styleLabel(FREESTYLE, styles);
  const canvas = CANVAS_LABELS[video.resolved_visual_style ?? ""];
  return canvas ? `${name} — ${canvas}` : name;
}
