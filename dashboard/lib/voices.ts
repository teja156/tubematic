import type { Video, Voice } from "@/lib/types";

// Voice pickers at the TOPIC_PROPOSED and SCRIPT_READY checkpoints (TMDEV-121,
// TMDEV-127). Each voice has its own ElevenLabs model, and a script's
// pronunciation and pause markup was written for its voice's model, so some
// voices cannot speak a given script. Which ones is decided by the API
// (video.voice_conflicts), with the same check that refuses such a voice with a
// 409 — this file only presents it. At TOPIC_PROPOSED the script is still to be
// written, so any voice goes: that is where a voice on another model is chosen.
//
// Both pickers hold `null` until the human picks, and show
// shownVoice(...) — recomputed every render, so it follows /settings when it
// arrives after the row mounted. Seeding a useState from the default instead
// froze "" when the videos answered first, and the row then showed the
// roster's first voice while sending "".

/** The option label: the voice's name and the model it speaks with. */
export function voiceLabel(v: Voice): string {
  const label = v.model_id ? `${v.name} · ${v.model_id}` : v.name;
  // A speed is shown only when it is not the default (TMDEV-216).
  return v.speed !== undefined && v.speed !== 1 ? `${label} · ${v.speed.toFixed(2)}x` : label;
}

/** Why voiceId cannot speak this segment's markup, or "" when it can
 *  (TMDEV-216). Computed by the API, as voiceConflict is. */
export function segmentVoiceConflict(
  video: Pick<Video, "segment_voice_conflicts">, segmentId: string, voiceId: string,
): string {
  return video.segment_voice_conflicts?.[segmentId]?.[voiceId] ?? "";
}

/** Why this voice cannot speak the video's script, or "" when it can. */
export function voiceConflict(video: Pick<Video, "voice_conflicts">, voiceId: string): string {
  return video.voice_conflicts?.[voiceId] ?? "";
}

/** Whether the agent picks the voice of a video nobody picked one for
 *  (TMDEV-268): the roster has a second voice and at least one description to
 *  choose by. Without a description such a video gets the install default.
 *  Keep in sync: tubematic_core/voice_models.py agent_picks_voice. */
export function agentPicksVoice(voices: Voice[]): boolean {
  return voices.length >= 2 && voices.some((v) => (v.description ?? "").trim() !== "");
}

/** The label of a picker's "no voice picked" option. */
export const AGENT_PICKS_LABEL = "Agent picks";

/** What the pickers read off a video. A script, flat or in segments, means
 *  the video's voice is decided (keep in sync: agent_picks_voice's `scripted`). */
type VoiceSource = Pick<Video, "voice_id" | "status">
  & { script?: string | null; script_segments?: unknown[] | null };

/** Whether this video's voice is still the agent's to pick: a topic nobody
 *  picked a voice for. Once its script is written the voice is on the video,
 *  and a topic that kept an old script keeps the voice it was written for. */
export function voiceOpen(video: VoiceSource, voices: Voice[]): boolean {
  return video.status === "TOPIC_PROPOSED" && !video.voice_id
    && !video.script && !video.script_segments?.length && agentPicksVoice(voices);
}

/** The voice a picker starts on: the video's own, else the install default,
 *  or "" (the agent picks) while the voice is open. */
export function initialVoice(
  video: VoiceSource, defaultVoiceId: string, voices: Voice[] = [],
): string {
  if (voiceOpen(video, voices)) return "";
  return video.voice_id || defaultVoiceId;
}

/** The voice a picker shows: the human's pick, else the one the video starts on. */
export function shownVoice(
  picked: string | null, video: VoiceSource, defaultVoiceId: string, voices: Voice[] = [],
): string {
  return picked ?? initialVoice(video, defaultVoiceId, voices);
}

/** Whether the shown voice has no option of its own — a voice since removed
 *  from the roster, or none at all. The picker then lists it first, disabled,
 *  so it never displays one voice while the video would be voiced with another. */
export function voiceMissing(voices: Voice[], voiceId: string): boolean {
  return !voices.some((v) => v.voice_id === voiceId);
}

/** What approve-topic carries for the voice: nothing unless the human picked
 *  one. An untouched picker must never pin the install default over the voice
 *  the video was seeded with (its project's), nor pin a default that may still
 *  change before the script is written — writing the script pins the voice. */
export function topicVoicePayload(picked: string | null): { voice_id?: string } {
  return picked === null ? {} : { voice_id: picked };
}

/** The speeds a person can give one video at Script Ready (TMDEV-227): 0.90 to
 *  1.25 in steps of 0.05. Keep in sync: tubematic_core/voice_models.py
 *  VIDEO_SPEED_MIN, VIDEO_SPEED_MAX and SPEED_STEP. */
export const VIDEO_SPEED_OPTIONS = Array.from({ length: 8 }, (_, i) => Math.round((0.9 + i * 0.05) * 100) / 100);

/** A speed as the dashboard writes it: "1.10x". */
export function speedLabel(speed: number): string {
  return `${speed.toFixed(2)}x`;
}
