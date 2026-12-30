/**
 * The New Video page (TMDEV-118): a human submits a video without an agent
 * harness. What matters is the POST body — an untouched picker must send the
 * value that means "the default", never a guess:
 *
 *  - agent: no agent_id at all, so the API deals one by weight, exactly as it
 *    does for every other new video;
 *  - model: "" under Automatic (the agent is not known until it is dealt), the
 *    picked agent's default otherwise — pinned, as approving a topic pins it;
 *  - effort: "", which follows the agent's own level.
 */
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/components/VoicePreviewButton", () => ({ VoicePreviewButton: () => null }));

import NewVideoPage from "@/app/new-video/page";
import type { Agent, ScriptProfile } from "@/lib/types";
import { isStyleDisabled, pickStyle, styleValue } from "./stylePickerHelpers";

function agent(over: Partial<Agent>): Agent {
  return {
    id: "claude", name: "Claude Code", binary: "/usr/local/bin/claude", run_path: "/home/u/.a",
    install_scope: "user", models: ["sonnet", "opus"], effort: "high", is_default: true,
    weight: 1, verified_at: "2026-01-01T00:00:00Z", archived_at: null,
    created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z",
    ...over,
  } as Agent;
}

const AGENTS: Agent[] = [
  agent({}),
  agent({ id: "codex", name: "Codex", models: ["gpt-5"], effort: "medium", is_default: false }),
  agent({ id: "old", name: "Old", archived_at: "2026-02-01T00:00:00Z", is_default: false }),
];

function profile(over: Partial<ScriptProfile>): ScriptProfile {
  return {
    id: "p1", name: "My voice", status: "READY", source_urls: [], error: "", attempt_count: 1,
    archived: false, created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z",
    ...over,
  };
}

function ok(body: unknown, status = 200) {
  return Promise.resolve({
    ok: status < 400, status, json: () => Promise.resolve(body),
  } as Response);
}

function mockApi({
  agents = AGENTS as Agent[] | "fail",
  openaiKey = "",
  projects = [] as unknown[],
  post = { status: 201, body: { id: "v1", title: "T", status: "TOPIC_APPROVED" } as unknown },
  angleKinds = null as unknown,
  gpuStatus = null as string | null,
  voiceDescription = "",
} = {}) {
  return vi.spyOn(global, "fetch").mockImplementation((url, init) => {
    const u = url.toString();
    if ((init?.method ?? "GET").toUpperCase() === "POST") return ok(post.body, post.status);
    if (u.endsWith("/agents")) return agents === "fail" ? Promise.reject(new Error("x")) : ok(agents);
    if (u.endsWith("/settings")) {
      return ok({
        elevenlabs_voices: [{ name: "Narrator", voice_id: "n1", model_id: "eleven_multilingual_v2" },
                            { name: "Other", voice_id: "o2", model_id: "eleven_multilingual_v2",
                              ...(voiceDescription ? { description: voiceDescription } : {}) }],
        elevenlabs_voice_id: "n1",
        openai_api_key: openaiKey,
      });
    }
    if (u.endsWith("/projects")) return ok(projects);
    if (u.endsWith("/render/gpu") && gpuStatus) return ok({ status: gpuStatus });
    if (u.endsWith("/angle-kinds")) return angleKinds === null ? ok({}, 500) : ok(angleKinds);
    if (u.endsWith("/script-profiles")) {
      return ok([profile({}), profile({ id: "p2", name: "Building", status: "GENERATING" })]);
    }
    if (u.endsWith("/script-formulas")) {
      return ok({
        formulas: [{ id: "scene-story", label: "Scene Story", experimental: false },
                   { id: "news-take", label: "News Take", experimental: true }],
        hook_types: [],
      });
    }
    return ok({});
  });
}

function posted(spy: ReturnType<typeof mockApi>) {
  const call = spy.mock.calls.find(([, init]) => init?.method === "POST");
  if (!call) throw new Error("no POST was made");
  expect(call[0].toString()).toBe("/api/proxy/videos/manual");
  return JSON.parse(call[1]!.body as string);
}

function fill(title = "How DNS resolves a name", topic = "Walk a DNS lookup end to end") {
  fireEvent.change(screen.getByLabelText("Title"), { target: { value: title } });
  fireEvent.change(screen.getByLabelText("Topic"), { target: { value: topic } });
}

async function ready() {
  render(<NewVideoPage />);
  await waitFor(() => expect(screen.getByRole("option", { name: "Codex" })).toBeTruthy());
}

describe("NewVideoPage", () => {
  afterEach(() => vi.restoreAllMocks());

  // TMDEV-121: "Default" is what the API will actually seed — the manual
  // domain's own voice when it has one still in the roster, else the install's.
  it("names the install default voice when the manual domain has none", async () => {
    mockApi();
    await ready();
    await waitFor(() => expect(screen.getByRole("option", { name: "Default (Narrator)" })).toBeTruthy());
  });

  it("names the manual domain's default voice when it has one", async () => {
    mockApi({ projects: [{ id: "manual", name: "Manual Videos", default_voice_id: "o2" }] });
    await ready();
    await waitFor(() => expect(screen.getByRole("option", { name: "Default (Other)" })).toBeTruthy());
  });

  it("ignores a manual-domain voice that has left the roster, as the API does", async () => {
    mockApi({ projects: [{ id: "manual", name: "Manual Videos", default_voice_id: "gone" }] });
    await ready();
    await waitFor(() => expect(screen.getByRole("option", { name: "Default (Narrator)" })).toBeTruthy());
  });

  // TMDEV-268: with a described voice in the roster and no manual-domain
  // voice, leaving the picker alone means the agent picks, and the option says
  // so. A manual-domain voice is a person's choice and still wins.
  it("says the agent picks when a voice is described and the manual domain has no voice", async () => {
    mockApi({ voiceDescription: "Horror stories." });
    await ready();
    await waitFor(() => expect(screen.getByRole("option", { name: "Agent picks" })).toBeTruthy());
    expect(screen.queryByRole("option", { name: "Default (Narrator)" })).toBeNull();
  });

  it("still names the manual domain's voice when voices are described", async () => {
    mockApi({ voiceDescription: "Horror stories.",
              projects: [{ id: "manual", name: "Manual Videos", default_voice_id: "o2" }] });
    await ready();
    await waitFor(() => expect(screen.getByRole("option", { name: "Default (Other)" })).toBeTruthy());
    expect(screen.queryByRole("option", { name: "Agent picks" })).toBeNull();
  });

  // TMDEV-207: Automatic on this page is the manual domain's agent when it has
  // a live one. The page only names it; the API does the seeding, so the
  // request for an untouched picker stays what it was.
  const MANUAL = {
    id: "manual", name: "Manual Videos", default_agent_id: "codex",
    default_agent_model: "gpt-5", default_agent_effort: "max",
  };

  function blank(testId: string) {
    return (screen.getByTestId(testId) as HTMLSelectElement).options[0].textContent;
  }

  it("names the manual domain's agent, model and effort as what Automatic means", async () => {
    const spy = mockApi({ projects: [MANUAL] });
    await ready();
    await waitFor(() => expect(blank("new-video-agent")).toBe("Domain default (Codex)"));
    expect(blank("new-video-model")).toBe("gpt-5 (domain default)");
    expect(blank("new-video-effort")).toBe("max (domain default)");
    fill();
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    await waitFor(() => expect(posted(spy)).toMatchObject({ agent_model: "", agent_effort: "" }));
    expect(posted(spy)).not.toHaveProperty("agent_id");
  });

  it("reads as the weighted deal when the manual domain names no agent", async () => {
    mockApi({ projects: [{ id: "manual", name: "Manual Videos" }] });
    await ready();
    await waitFor(() => screen.getByRole("option", { name: "Codex" }));
    expect(blank("new-video-agent")).toBe("Automatic (dealt by weight)");
    expect(blank("new-video-model")).toBe("Agent default");
    expect(blank("new-video-effort")).toBe("Agent default");
  });

  it("ignores a manual-domain agent that is uninstalled, as the API does, but keeps its effort", async () => {
    mockApi({ projects: [{ ...MANUAL, default_agent_id: "old", default_agent_model: "sonnet" }] });
    await ready();
    await waitFor(() => expect(blank("new-video-effort")).toBe("max (domain default)"));
    expect(blank("new-video-agent")).toBe("Automatic (dealt by weight)");
    expect(blank("new-video-model")).toBe("Agent default");
  });

  it("names the domain agent's own model and effort when the domain sets neither", async () => {
    mockApi({ projects: [{ ...MANUAL, default_agent_model: "", default_agent_effort: "" }] });
    await ready();
    await waitFor(() => expect(blank("new-video-agent")).toBe("Domain default (Codex)"));
    expect(blank("new-video-model")).toBe("Agent default");
    expect(blank("new-video-effort")).toBe("medium (agent default)");
  });

  it("says only that the domain has an agent when the agent list cannot be loaded", async () => {
    // Whether that agent is live is unknown here, and the API decides either
    // way, so the page must not claim the weighted deal.
    mockApi({ agents: "fail", projects: [MANUAL] });
    render(<NewVideoPage />);
    await waitFor(() => expect(blank("new-video-agent")).toBe("Domain default"));
    expect(blank("new-video-model")).toBe("Domain default");
    expect(blank("new-video-effort")).toBe("max (domain default)");
  });

  it("a picked agent with no usable model list does not show the domain's model", async () => {
    mockApi({
      agents: [...AGENTS, agent({ id: "bare", name: "Bare", models: [], is_default: false })],
      projects: [MANUAL],
    });
    await ready();
    await waitFor(() => expect(blank("new-video-model")).toBe("gpt-5 (domain default)"));
    fireEvent.change(screen.getByTestId("new-video-agent"), { target: { value: "bare" } });
    expect(blank("new-video-model")).toBe("Agent default");
  });

  it("a picked agent takes nothing from the manual domain", async () => {
    mockApi({ projects: [MANUAL] });
    await ready();
    await waitFor(() => expect(blank("new-video-agent")).toBe("Domain default (Codex)"));
    fireEvent.change(screen.getByTestId("new-video-agent"), { target: { value: "claude" } });
    expect(blank("new-video-effort")).toBe("high (agent default)");
    expect((screen.getByTestId("new-video-model") as HTMLSelectElement).value).toBe("sonnet");
  });

  it("sends the defaults for untouched pickers, approved", async () => {
    const spy = mockApi();
    await ready();
    fill();
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    await waitFor(() => expect(posted(spy)).toEqual({
      title: "How DNS resolves a name",
      topic: "Walk a DNS lookup end to end",
      approve: true,
      agent_model: "",
      agent_effort: "",
      script_profile_id: "",
      formula_choice: "",
      visual_style: "freestyle",
      voice_id: "",
    }));
  });

  it("sends the picked agent, and pins its default model when the model is untouched", async () => {
    const spy = mockApi();
    await ready();
    fill();
    fireEvent.change(screen.getByLabelText("Agent"), { target: { value: "codex" } });
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    await waitFor(() => {
      const body = posted(spy);
      expect(body.agent_id).toBe("codex");
      expect(body.agent_model).toBe("gpt-5");
    });
  });

  it("sends every explicit pick", async () => {
    const spy = mockApi({ openaiKey: "••••" });
    await ready();
    fill();
    fireEvent.change(screen.getByLabelText("Agent"), { target: { value: "claude" } });
    fireEvent.change(screen.getByLabelText("Model"), { target: { value: "opus" } });
    fireEvent.change(screen.getByLabelText("Effort"), { target: { value: "max" } });
    fireEvent.change(screen.getByLabelText("Script profile"), { target: { value: "p1" } });
    pickStyle("new-video-style", "illustrated");
    fireEvent.change(screen.getByLabelText("Voice"), { target: { value: "o2" } });
    fireEvent.click(screen.getByLabelText(/automatically approve topic/i));
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    await waitFor(() => expect(posted(spy)).toEqual({
      title: "How DNS resolves a name",
      topic: "Walk a DNS lookup end to end",
      approve: false,
      agent_id: "claude",
      agent_model: "opus",
      agent_effort: "max",
      script_profile_id: "p1",
      formula_choice: "",
      visual_style: "illustrated",
      voice_id: "o2",
    }));
  });

  it("offers Auto and every formula, and sends the one picked", async () => {
    const spy = mockApi();
    await ready();
    const select = screen.getByLabelText("Formula") as HTMLSelectElement;
    await waitFor(() => expect([...select.options].map((o) => o.textContent)).toEqual(
      ["Auto", "Scene Story", "News Take (experimental)"]));
    expect(select.value).toBe("");
    fill();
    fireEvent.change(select, { target: { value: "news-take" } });
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    await waitFor(() => expect(posted(spy).formula_choice).toBe("news-take"));
  });

  it("disables the model picker under Automatic", async () => {
    mockApi();
    await ready();
    expect((screen.getByLabelText("Model") as HTMLSelectElement).disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Agent"), { target: { value: "claude" } });
    expect((screen.getByLabelText("Model") as HTMLSelectElement).disabled).toBe(false);
  });

  it("offers only live agents and READY profiles", async () => {
    mockApi();
    await ready();
    expect(screen.queryByRole("option", { name: "Old" })).toBeNull();
    expect(screen.getByRole("option", { name: "My voice" })).toBeTruthy();
    expect(screen.queryByRole("option", { name: "Building" })).toBeNull();
  });

  it("disables Illustrated when no OpenAI key is stored", async () => {
    mockApi({ openaiKey: "" });
    await ready();
    expect(isStyleDisabled("new-video-style", "illustrated")).toBe(true);
  });

  it("disables the agent picker when the agent list cannot be loaded", async () => {
    mockApi({ agents: "fail" });
    render(<NewVideoPage />);
    await waitFor(() => expect(screen.getByText(/agent list not loaded/i)).toBeTruthy());
    expect((screen.getByLabelText("Agent") as HTMLSelectElement).disabled).toBe(true);
  });

  it("will not submit without a title and a topic, or with a title over 70", async () => {
    mockApi();
    await ready();
    const submit = screen.getByRole("button", { name: /submit/i }) as HTMLButtonElement;
    expect(submit.disabled).toBe(true);
    fill("x".repeat(70));
    expect(submit.disabled).toBe(false);
    expect(screen.getByText(/^70\/70/)).toBeTruthy();
    fill("x".repeat(71));
    expect(submit.disabled).toBe(true);
    fill("A title", "   ");
    expect(submit.disabled).toBe(true);
  });

  it("counts the title in code points, as the API does", async () => {
    mockApi();
    await ready();
    // 69 letters + one emoji: 70 code points (the API's len()), 71 UTF-16 units.
    fill("x".repeat(69) + "🚀");
    expect(screen.getByText(/^70\/70/)).toBeTruthy();
    expect((screen.getByRole("button", { name: /submit/i }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("shows the API's refusal and keeps what was typed", async () => {
    mockApi({ post: { status: 400, body: { error: "agent_id 'ghost' is not an installed agent" } } });
    await ready();
    fill();
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    await waitFor(() =>
      expect(screen.getByTestId("new-video-error").textContent).toContain("not an installed agent"));
    expect((screen.getByLabelText("Title") as HTMLInputElement).value).toBe("How DNS resolves a name");
  });

  // ── The angle (TMDEV-214): optional, and never a reason to refuse ─────────

  const KINDS = [
    { id: "paradox", label: "Paradox", means: "Something works in a way that seems impossible." },
    { id: "incident", label: "Incident", means: "A real outage with a timeline." },
  ];

  it("sends no angle when the field is left empty", async () => {
    const spy = mockApi({ angleKinds: KINDS });
    await ready();
    await screen.findByTestId("new-video-angle");
    fill();
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    await waitFor(() => expect(posted(spy)).not.toHaveProperty("angle"));
    expect(posted(spy)).not.toHaveProperty("angle_kind");
  });

  it("sends the sentence and its kind together", async () => {
    const spy = mockApi({ angleKinds: KINDS });
    await ready();
    fill();
    fireEvent.change(await screen.findByTestId("new-video-angle"),
      { target: { value: "  The backup reported success for a year.  " } });
    fireEvent.change(screen.getByTestId("new-video-angle-kind"), { target: { value: "incident" } });
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    await waitFor(() => expect(posted(spy)).toMatchObject({
      angle: "The backup reported success for a year.", angle_kind: "incident",
    }));
  });

  it("will not submit a sentence without a kind, or one over the limit", async () => {
    mockApi({ angleKinds: KINDS });
    await ready();
    fill();
    const submit = screen.getByRole("button", { name: /submit/i }) as HTMLButtonElement;
    const kind = await screen.findByTestId("new-video-angle-kind") as HTMLSelectElement;
    // Nothing typed: the kind is not asked for.
    expect(kind.disabled).toBe(true);
    expect(submit.disabled).toBe(false);
    fireEvent.change(screen.getByTestId("new-video-angle"), { target: { value: "A sentence." } });
    expect(kind.disabled).toBe(false);
    expect(submit.disabled).toBe(true);
    fireEvent.change(kind, { target: { value: "paradox" } });
    expect(submit.disabled).toBe(false);
    fireEvent.change(screen.getByTestId("new-video-angle"), { target: { value: "x".repeat(301) } });
    expect(screen.getByText(/^301\/300/)).toBeTruthy();
    expect(submit.disabled).toBe(true);
  });

  it("gives the angle and its kind a label each", async () => {
    mockApi({ angleKinds: KINDS });
    await ready();
    // One label around both controls would name the text box after every kind.
    expect((await screen.findByLabelText("Angle (optional)")).getAttribute("data-testid")).toBe("new-video-angle");
    expect(screen.getByLabelText("Angle kind").getAttribute("data-testid")).toBe("new-video-angle-kind");
  });

  it("does not offer the angle while the kinds cannot be loaded, and still submits", async () => {
    const spy = mockApi();
    await ready();
    expect(screen.queryByTestId("new-video-angle")).toBeNull();
    fill();
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    await waitFor(() => expect(posted(spy)).not.toHaveProperty("angle"));
  });

  it("clears the angle with the rest of the form after a submission", async () => {
    mockApi({ angleKinds: KINDS });
    await ready();
    fill();
    fireEvent.change(await screen.findByTestId("new-video-angle"), { target: { value: "A sentence." } });
    fireEvent.change(screen.getByTestId("new-video-angle-kind"), { target: { value: "paradox" } });
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    await waitFor(() => expect(screen.getByTestId("new-video-success")).toBeTruthy());
    expect((screen.getByTestId("new-video-angle") as HTMLTextAreaElement).value).toBe("");
    expect((screen.getByTestId("new-video-angle-kind") as HTMLSelectElement).value).toBe("");
  });

  it("confirms the submission and clears the form", async () => {
    mockApi({ post: { status: 201, body: { id: "v1", title: "How DNS resolves a name", status: "TOPIC_APPROVED" } } });
    await ready();
    fill();
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    await waitFor(() =>
      expect(screen.getByTestId("new-video-success").textContent).toContain("TOPIC_APPROVED"));
    expect((screen.getByLabelText("Title") as HTMLInputElement).value).toBe("");
    expect((screen.getByLabelText("Topic") as HTMLTextAreaElement).value).toBe("");
  });
});

describe("NewVideoPage — Inserts (TMDEV-224)", () => {
  afterEach(() => vi.restoreAllMocks());

  it("shows the manual domain's setting and sends none while untouched", async () => {
    const spy = mockApi({ projects: [{ id: "manual", name: "Manual Videos", default_insert_mode: "none" }] });
    await ready();
    const select = screen.getByLabelText("Inserts") as HTMLSelectElement;
    expect([...select.options].map((o) => o.textContent)).toEqual(["Auto", "None"]);
    await waitFor(() => expect(select.value).toBe("none"));
    fill();
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    await waitFor(() => expect(posted(spy)).not.toHaveProperty("insert_mode"));
  });

  it("sends the setting once it is picked", async () => {
    const spy = mockApi();
    await ready();
    pickStyle("new-video-style", "motion_graphics");
    const select = screen.getByLabelText("Inserts") as HTMLSelectElement;
    expect(select.value).toBe("auto");
    fill();
    fireEvent.change(select, { target: { value: "none" } });
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    await waitFor(() => expect(posted(spy).insert_mode).toBe("none"));
  });

  it("starts on Freestyle, locks the setting to None with its reason, and never sends \"auto\"", async () => {
    const spy = mockApi();
    await ready();
    expect(styleValue("new-video-style")).toBe("freestyle");
    const select = screen.getByTestId("new-video-inserts-select") as HTMLSelectElement;
    expect(select.disabled).toBe(true);
    expect(select.value).toBe("none");
    expect(select.title).toBe("Freestyle takes no insert scenes: the agent draws every scene itself.");
    fill();
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    await waitFor(() => expect(posted(spy).visual_style).toBe("freestyle"));
    expect(JSON.stringify(posted(spy))).not.toContain('"auto"');
  });

  it("locks the setting to None for a style that takes no inserts", async () => {
    mockApi();
    await ready();
    pickStyle("new-video-style", "cartoon_3d");
    const select = screen.getByTestId("new-video-inserts-select") as HTMLSelectElement;
    expect(select.disabled).toBe(true);
    expect(select.value).toBe("none");
    expect(select.title).toBe("Cartoon 3D takes no inserts.");
  });
});

describe("NewVideoPage — Allow 3D (TMDEV-272)", () => {
  afterEach(() => vi.restoreAllMocks());

  it("offers the switch under Freestyle, off, and sends nothing while untouched", async () => {
    const spy = mockApi({ gpuStatus: "working" });
    await ready();
    const input = screen.getByTestId("new-video-allow-3d") as HTMLInputElement;
    await waitFor(() => expect(input.disabled).toBe(false));
    expect(input.checked).toBe(false);
    fill();
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    await waitFor(() => expect(posted(spy)).not.toHaveProperty("allow_3d"));
  });

  it("sends the switch once it is turned on", async () => {
    const spy = mockApi({ gpuStatus: "working" });
    await ready();
    const input = screen.getByTestId("new-video-allow-3d") as HTMLInputElement;
    await waitFor(() => expect(input.disabled).toBe(false));
    fireEvent.click(input);
    fill();
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    await waitFor(() => expect(posted(spy)).toMatchObject({ allow_3d: true, visual_style: "freestyle" }));
  });

  it("shows the manual domain's default while a GPU works", async () => {
    mockApi({ gpuStatus: "working", projects: [{ id: "manual", name: "Manual Videos", default_allow_3d: 1 }] });
    await ready();
    await waitFor(() => expect((screen.getByTestId("new-video-allow-3d") as HTMLInputElement).checked).toBe(true));
  });

  it.each(["not_usable", "unknown"])("cannot be turned on while the GPU is %s, and shows off", async (status) => {
    mockApi({ gpuStatus: status, projects: [{ id: "manual", name: "Manual Videos", default_allow_3d: 1 }] });
    await ready();
    const input = screen.getByTestId("new-video-allow-3d") as HTMLInputElement;
    await waitFor(() => expect(screen.getByTestId("new-video-allow-3d-note")).toBeTruthy());
    expect(input.disabled).toBe(true);
    // the API starts the video 2D while no GPU works, so that is what shows
    expect(input.checked).toBe(false);
  });

  it("hides the switch for a picked style and sends nothing for it", async () => {
    const spy = mockApi({ gpuStatus: "working" });
    await ready();
    const input = screen.getByTestId("new-video-allow-3d") as HTMLInputElement;
    await waitFor(() => expect(input.disabled).toBe(false));
    fireEvent.click(input);
    pickStyle("new-video-style", "motion_graphics");
    expect(screen.queryByTestId("new-video-allow-3d")).toBeNull();
    fill();
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    await waitFor(() => expect(posted(spy).visual_style).toBe("motion_graphics"));
    expect(posted(spy)).not.toHaveProperty("allow_3d");
  });
});
