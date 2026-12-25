/**
 * lib/voices.ts — the rules both voice pickers share (TMDEV-121, TMDEV-127).
 *
 * What these guard:
 *  - approve-topic carries a voice only when the human picked one, so an
 *    untouched picker never pins the install default over a project-seeded
 *    voice (topicVoicePayload);
 *  - the shown voice is derived from the pick and the video, not frozen at
 *    mount, so it follows a roster that answers late (shownVoice);
 *  - a shown voice with no option of its own is detected, so the picker can
 *    list it rather than display a different voice (voiceMissing);
 *  - the agent picks a voice only for a topic nobody picked one for, and only
 *    when the roster has a description to choose by (agentPicksVoice,
 *    voiceOpen): a picker must never show "Agent picks" over a voice a person
 *    or a domain chose, nor on an install that described no voice.
 */
import { describe, expect, it } from "vitest";
import { agentPicksVoice, shownVoice, topicVoicePayload, voiceMissing, voiceOpen } from "@/lib/voices";

const ROSTER = [{ name: "Narrator", voice_id: "abc123", model_id: "eleven_multilingual_v2" }];

describe("topicVoicePayload", () => {
  it("sends nothing for an untouched picker", () => {
    expect(topicVoicePayload(null)).toEqual({});
  });

  it("sends the picked voice", () => {
    expect(topicVoicePayload("abc123")).toEqual({ voice_id: "abc123" });
  });
});

describe("shownVoice", () => {
  it("a pick wins over the video's voice and the default", () => {
    expect(shownVoice("x", { voice_id: "own", status: "SCRIPT_READY" }, "def")).toBe("x");
  });

  it("untouched, it is the video's own voice, else the install default", () => {
    expect(shownVoice(null, { voice_id: "own", status: "SCRIPT_READY" }, "def")).toBe("own");
    expect(shownVoice(null, { voice_id: "", status: "SCRIPT_READY" }, "def")).toBe("def");
  });
});

describe("the agent's pick of a voice (TMDEV-268)", () => {
  const PLAIN = { name: "Plain", voice_id: "p1", model_id: "eleven_v4" };
  const DESCRIBED = { name: "Deep", voice_id: "d1", model_id: "eleven_v4", description: "Horror stories." };
  const OPEN_TOPIC = { voice_id: "", status: "TOPIC_PROPOSED" as const };

  it("the agent picks only when the roster has a second voice and a description", () => {
    expect(agentPicksVoice([PLAIN, DESCRIBED])).toBe(true);
    expect(agentPicksVoice([PLAIN, { ...PLAIN, voice_id: "p2" }])).toBe(false);
    expect(agentPicksVoice([DESCRIBED])).toBe(false);
    expect(agentPicksVoice([PLAIN, { ...DESCRIBED, description: "   " }])).toBe(false);
    expect(agentPicksVoice([])).toBe(false);
  });

  it("a topic nobody picked a voice for is the agent's", () => {
    expect(voiceOpen(OPEN_TOPIC, [PLAIN, DESCRIBED])).toBe(true);
    expect(shownVoice(null, OPEN_TOPIC, "p1", [PLAIN, DESCRIBED])).toBe("");
  });

  it("a topic with a voice of its own is not", () => {
    const topic = { voice_id: "p1", status: "TOPIC_PROPOSED" as const };
    expect(voiceOpen(topic, [PLAIN, DESCRIBED])).toBe(false);
    expect(shownVoice(null, topic, "d1", [PLAIN, DESCRIBED])).toBe("p1");
  });

  it("past the topic the voice is on the video, so the pick is never open", () => {
    const scripted = { voice_id: "", status: "SCRIPT_READY" as const };
    expect(voiceOpen(scripted, [PLAIN, DESCRIBED])).toBe(false);
    expect(shownVoice(null, scripted, "p1", [PLAIN, DESCRIBED])).toBe("p1");
  });

  it("a topic that kept an old script keeps the voice it was written for", () => {
    const rewritten = { ...OPEN_TOPIC, script: "An old script." };
    expect(voiceOpen(rewritten, [PLAIN, DESCRIBED])).toBe(false);
    expect(shownVoice(null, rewritten, "p1", [PLAIN, DESCRIBED])).toBe("p1");
    // In segments or flat: either is a script, as the server's rule has it.
    const segmented = { ...OPEN_TOPIC, script: "", script_segments: [{ id: "s1", voice: "Hi.", visual: "" }] };
    expect(voiceOpen(segmented, [PLAIN, DESCRIBED])).toBe(false);
    expect(voiceOpen({ ...OPEN_TOPIC, script: null, script_segments: [] }, [PLAIN, DESCRIBED])).toBe(true);
  });

  it("with no description the topic shows the install default, as before", () => {
    const roster = [PLAIN, { ...PLAIN, voice_id: "p2" }];
    expect(voiceOpen(OPEN_TOPIC, roster)).toBe(false);
    expect(shownVoice(null, OPEN_TOPIC, "p2", roster)).toBe("p2");
  });

  it("a person's pick wins over the agent's", () => {
    expect(shownVoice("d1", OPEN_TOPIC, "p1", [PLAIN, DESCRIBED])).toBe("d1");
  });
});

describe("voiceMissing", () => {
  it("is false for a roster voice and true for a stale or blank one", () => {
    expect(voiceMissing(ROSTER, "abc123")).toBe(false);
    expect(voiceMissing(ROSTER, "ghost")).toBe(true);
    expect(voiceMissing(ROSTER, "")).toBe(true);
  });
});

describe("speed and segment voices (TMDEV-216)", () => {
  it("a voice label names a speed only when it is not the default", async () => {
    const { voiceLabel } = await import("@/lib/voices");
    expect(voiceLabel({ name: "A", voice_id: "a", model_id: "eleven_multilingual_v2" }))
      .toBe("A · eleven_multilingual_v2");
    expect(voiceLabel({ name: "A", voice_id: "a", model_id: "eleven_multilingual_v2", speed: 1.15 }))
      .toBe("A · eleven_multilingual_v2 · 1.15x");
    expect(voiceLabel({ name: "A", voice_id: "a", model_id: "eleven_multilingual_v2", speed: 1 }))
      .toBe("A · eleven_multilingual_v2");
  });

  it("a segment's conflict comes from the API's map", async () => {
    const { segmentVoiceConflict } = await import("@/lib/voices");
    const video = { segment_voice_conflicts: { s1: { r1: "no [pause] on v2" } } };
    expect(segmentVoiceConflict(video, "s1", "r1")).toBe("no [pause] on v2");
    expect(segmentVoiceConflict(video, "s1", "t1")).toBe("");
    expect(segmentVoiceConflict({}, "s2", "r1")).toBe("");
  });
});
