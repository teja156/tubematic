/**
 * VideoModal on a Freestyle video (3.0).
 *
 *  1. A Freestyle video with an idea shows it, as three lines, where Auto's
 *     reason used to be. An idea that is empty, not JSON or missing a line
 *     shows no block.
 *  2. A video from before 3.0 can still hold style_pick, style_reason and
 *     style_runner_up: none of them is shown, and no Switch button is offered
 *     (the route is gone). Its style reads as its plain label.
 *  3. A Freestyle video's Inserts row says it takes none.
 */
import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { VideoModal } from "@/components/VideoModal";
import type { Video, VideoStatus } from "@/lib/types";

vi.mock("@/components/TimeZoneProvider", () => ({
  useTimeZone: () => ({ timeZone: "UTC", label: "UTC", degraded: false }),
}));

const IDEA = JSON.stringify({
  opening: "A packet leaves a laptop.", middle: "It crosses three routers.", payoff: "It arrives in 40 ms.",
});

function makeVideo(status: VideoStatus, extra: Partial<Video> = {}): Video {
  return {
    id: "vid-1", project_id: null, title: null, topic: "Test topic", strategy: "curriculum",
    producibility_score: 5, status, script: null, voice_file_path: null, timeline_path: null,
    scene_config_path: null, video_path: null, archived_at: null, video_version: 1,
    gemini_feedback: null, youtube_url: null, voice_id: "", created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z", comments: [], visual_style: "freestyle",
    ...extra,
  };
}

async function renderModal(video: Video) {
  const fetchMock = vi.fn(async (url: unknown) => {
    const u = String(url);
    if (u.endsWith(`/videos/${video.id}`)) return { ok: true, json: async () => video } as Response;
    return { ok: true, json: async () => [] } as Response;
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<VideoModal video={video} onClose={vi.fn()} onAction={vi.fn()} />);
  await screen.findByTestId("video-modal");
  await act(async () => {});
  return fetchMock;
}

describe("VideoModal — a Freestyle video's idea", () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

  it("shows the three lines of the idea", async () => {
    await renderModal(makeVideo("SCRIPT_READY", { idea: IDEA }));
    const block = screen.getByTestId("video-idea");
    expect(block).toHaveTextContent("Opening: A packet leaves a laptop.");
    expect(block).toHaveTextContent("Middle: It crosses three routers.");
    expect(block).toHaveTextContent("Payoff: It arrives in 40 ms.");
    expect(screen.getByText("Idea")).toBeInTheDocument();
  });

  it.each([
    ["no idea", undefined],
    ["an empty idea", ""],
    ["text that is not JSON", "not json"],
    ["an idea with a line missing", JSON.stringify({ opening: "a", middle: "b" })],
  ])("shows no block for %s", async (_name, idea) => {
    await renderModal(makeVideo("SCRIPT_READY", { idea }));
    expect(screen.queryByTestId("video-idea")).not.toBeInTheDocument();
  });
});

describe("VideoModal — a video from before 3.0", () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

  const LEGACY = {
    visual_style: "bean_explainer", style_pick: "bean_explainer", style_runner_up: "motion_graphics",
    style_reason: "A packet's path through a network.",
  } as Partial<Video>;

  it("shows no reason, no runner-up and no switch button, and the plain style label", async () => {
    const fetchMock = await renderModal(makeVideo("SCRIPT_READY", LEGACY));
    expect(screen.queryByTestId("style-pick-reason")).not.toBeInTheDocument();
    expect(screen.queryByTestId("switch-style")).not.toBeInTheDocument();
    expect(screen.queryByText(/Runner-up/)).not.toBeInTheDocument();
    expect(screen.queryByText(/A packet's path through a network/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Switch to / })).not.toBeInTheDocument();
    expect(screen.getAllByText(/^Bean Explainer/).length).toBeGreaterThan(0);
    expect(screen.queryByText(/Auto — /)).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([u]) => String(u).includes("switch-style"))).toBe(false);
  });

  it("reads a mixed-scenes video as Mixed scenes", async () => {
    await renderModal(makeVideo("SCRIPT_READY", { visual_style: "freestyle", style_pick: "scenes" }));
    expect(screen.getByText("Mixed scenes")).toBeInTheDocument();
  });
});

describe("VideoModal — Inserts on a Freestyle video", () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

  it("says the video takes none", async () => {
    await renderModal(makeVideo("SCRIPT_READY"));
    expect(screen.getByTestId("video-inserts")).toHaveTextContent("None (Freestyle takes no inserts)");
  });
});
