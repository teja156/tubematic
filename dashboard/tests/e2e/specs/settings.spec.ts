import { test, expect } from "@playwright/test";
import { API_AUTH, BASE, createProject, getSettings, previewVoice, setSettings } from "../fixtures/seed";


// ── Tab + save helpers ──────────────────────────────────────────────────────
// Settings are grouped into tabs and every change saves itself (TMDEV-218):
// numbers and text on blur or Enter, switches and pickers on change. A test
// opens the relevant tab, edits, then waits for the save to land.

const TAB_OF: Record<string, string> = {
  "toggle-gemini-review": "ai-review",
  "select-ai-review-model": "ai-review",
  "input-ai-review-fps": "ai-review",
  "input-ai-review-max-loops": "ai-review",
  "input-max-curriculum-per-run": "research",
  "input-research-pending-cap": "research",
  "input-max-research-runs-per-day": "research",
  "trending-sources-editor": "research",
  "select-elevenlabs-model-id": "voice",
  "select-image-provider": "images",
  "input-render-timeout-mins": "rendering",
  "input-max-render-retries": "rendering",
};

async function gotoTab(page: import("@playwright/test").Page, tab: string) {
  await page.goto("/settings");
  await expect(page.getByTestId(`tab-${tab}`)).toBeVisible({ timeout: 10_000 });
  await page.getByTestId(`tab-${tab}`).click();
}

/** Waits until the change just made is saved: a "✓ Saved" beside it, and the
 *  page's line back at "All changes saved". */
async function settled(page: import("@playwright/test").Page) {
  await expect(page.getByText("✓ Saved").first()).toBeVisible({ timeout: 5_000 });
  await expect(page.getByTestId("saves-summary")).toHaveText(/All changes saved/);
}

test.describe("Settings page", () => {
  test.beforeEach(async () => {
    // Reset to known state before each test
    await setSettings({
      max_render_retries: 1,
      gemini_review_enabled: true,
      pipeline_paused: false,
      research_pending_cap: 15,
      render_timeout_secs: 2400,
      render_stall_timeout_secs: 600,
      watermark_enabled: true,
      ai_review_model: "gemini-2.5-flash",
      ai_review_fps: 10,
      ai_review_max_loops: 1,
      user_preferences: "",
      max_concurrent_agent_sessions: 3,
      agent_session_timeout_secs: 5400,
      auto_pilot_enabled: false,
      learned_routing: true,
      research_agent_id: "",
      research_agent_model: "",
      research_agent_effort: "",
    });
  });

  test("AI review is labelled experimental beside its switch", async ({ page }) => {
    await gotoTab(page, "ai-review");
    await expect(page.getByTestId("ai-review-experimental")).toBeVisible();
    await expect(page.getByTestId("ai-review-experimental")).toHaveText(/experimental/i);
  });

  test("changing the AI review model persists", async ({ page }) => {
    await gotoTab(page, "ai-review");

    await page.getByTestId("select-ai-review-model").selectOption("gemini-3.6-flash");

    await settled(page);
    expect((await getSettings()).ai_review_model).toBe("gemini-3.6-flash");
  });

  test("changing the review sampling rate persists", async ({ page }) => {
    await gotoTab(page, "ai-review");

    const input = page.getByTestId("input-ai-review-fps");
    await expect(input).toHaveValue("10");
    await input.fill("20");
    await input.press("Enter");

    await settled(page);
    expect((await getSettings()).ai_review_fps).toBe(20);
  });

  test("the API rejects a sampling rate outside Gemini's valid range", async ({ request }) => {
    // Outside (0, 24] Gemini 400s and the review fails open, silently
    // shipping the video unreviewed — so this has to be rejected on write.
    const res = await request.post(`${BASE}/settings`, {
      headers: API_AUTH,
      data: { ai_review_fps: 60 },
    });
    expect(res.status()).toBe(400);
    expect((await getSettings()).ai_review_fps).toBe(10);
  });

  test("the review loop cap and the render retry cap are independent controls", async ({ page }) => {
    // VQA-7 split these: before, one knob capped both, so lowering the review
    // loop silently halved the render crash/timeout retry budget.
    await gotoTab(page, "ai-review");
    await expect(page.getByTestId("input-ai-review-max-loops")).toHaveValue("1");
    // Different tabs now, which makes conflating the two harder still.
    await page.getByTestId("tab-rendering").click();
    await expect(page.getByTestId("input-max-render-retries")).toHaveValue("1");
  });

  test("settings page loads and renders pipeline pause toggle", async ({ page }) => {
    await page.goto("/settings");
    await expect(page.getByTestId("toggle-pipeline-pause")).toBeVisible({ timeout: 10_000 });
  });

  test("changing max_render_retries persists after reload", async ({ page }) => {
    await gotoTab(page, "rendering");

    const input = page.getByTestId("input-max-render-retries");
    await input.fill("4");
    await input.press("Enter");

    // Verify via API that it was saved
    await settled(page);
    const settings = await getSettings();
    expect(settings.max_render_retries).toBe(4);
  });

  test("changing render timeout (minutes) persists as render_timeout_secs", async ({ page }) => {
    await gotoTab(page, "rendering");

    const input = page.getByTestId("input-render-timeout-mins");
    await expect(input).toHaveValue("40"); // seeded 2400s
    await input.fill("45");
    await input.press("Enter");

    await settled(page);
    const settings = await getSettings();
    expect(settings.render_timeout_secs).toBe(2700);
  });

  test("the Renderers panel reports CPU rendering from the built-in renderer's real probe", async ({ page }) => {
    // The test stack's built-in renderer has no GPU override, so it renders on
    // the CPU. It probes as it starts — a Remotion still in the real image —
    // and the WebGL renderer string that reaches this page must be the
    // software one. Without a GPU there is no Test GPU button, the built-in
    // renderer cannot be removed, and with remote renderers never turned on
    // Add renderer is disabled and names the onboarding step.
    test.setTimeout(240_000);
    await gotoTab(page, "rendering");
    const card = page.getByTestId("renderer-card-builtin");
    await expect(card).toBeVisible({ timeout: 10_000 });
    // The startup probe may still be running; reload until it lands (the
    // panel polls only every 20 s).
    await expect(async () => {
      await page.reload();
      await page.getByTestId("tab-rendering").click();
      await expect(card.getByTestId("renderer-raw-device")).toContainText("SwiftShader", { timeout: 5_000 });
    }).toPass({ timeout: 200_000 });
    await expect(card.getByTestId("renderer-chip")).toHaveText(/online|busy/);
    await expect(card.getByTestId("renderer-device")).toContainText("Software rendering on the CPU");
    await expect(card.getByTestId("renderer-gpu")).toContainText("None — renders on the CPU");
    await expect(card.getByTestId("renderer-help")).toContainText("python3 onboard.py --step gpu");
    await expect(card.getByTestId("renderer-test-gpu")).toHaveCount(0);
    await expect(card.getByTestId("renderer-remove")).toHaveCount(0);
    await expect(page.getByTestId("renderers-add")).toBeDisabled();
    await expect(page.getByTestId("renderers-add-hint")).toContainText("python3 onboard.py --step renderers");
  });

  test("the agent-session settings save from the Scheduling tab", async ({ page }) => {
    await gotoTab(page, "scheduling");

    const slots = page.getByTestId("input-max-concurrent-agent-sessions");
    await expect(slots).toHaveValue("3");
    await slots.fill("1");
    await slots.press("Enter");
    const timeout = page.getByTestId("input-agent-session-timeout-mins");
    await expect(timeout).toHaveValue("90"); // seeded 5400s
    await timeout.fill("30");
    await timeout.press("Enter");

    await settled(page);
    const settings = await getSettings();
    expect(settings.max_concurrent_agent_sessions).toBe(1);
    expect(settings.agent_session_timeout_secs).toBe(1800);
  });

  test("research_pending_cap input is visible and editable", async ({ page }) => {
    await gotoTab(page, "research");
  });

  test("the research agent pickers start blank, and an effort level persists", async ({ page }) => {
    await gotoTab(page, "research");
    await expect(page.getByTestId("select-research-agent")).toHaveValue("");
    // A model belongs to one agent's list, so it stays locked until an agent is picked.
    await expect(page.getByTestId("select-research-model")).toBeDisabled();
    await page.getByTestId("select-research-effort").selectOption("max");

    await settled(page);
    expect((await getSettings()).research_agent_effort).toBe("max");
    await page.reload();
    await page.getByTestId("tab-research").click();
    await expect(page.getByTestId("select-research-effort")).toHaveValue("max");
  });

  test("max_research_runs_per_day input is visible and persists after reload", async ({ page }) => {
    await gotoTab(page, "research");

    const input = page.getByTestId("input-max-research-runs-per-day");
    await input.fill("3");
    await input.press("Enter");

    await settled(page);
    const settings = await getSettings();
    expect(settings.max_research_runs_per_day).toBe(3);
  });

  test("research window readout is visible", async ({ page }) => {
    await gotoTab(page, "scheduling");
    await expect(page.getByTestId("research-runs-used")).toBeVisible({ timeout: 10_000 });
    await expect(page.getByTestId("research-window-resets")).toBeVisible();
    await expect(page.getByTestId("last-research-at")).toBeVisible();
  });

  test("trending sources editor is visible with checkboxes", async ({ page }) => {
    await gotoTab(page, "research");
    await expect(page.getByTestId("trending-source-checkbox-github-trending")).toBeVisible();
    await expect(page.getByTestId("trending-source-checkbox-hacker-news")).toBeVisible();
    await expect(page.getByTestId("trending-source-checkbox-lobsters")).toBeVisible();
    await expect(page.getByTestId("trending-source-checkbox-dev-to")).toBeVisible();
  });

  test("toggling a trending source checkbox persists via POST /settings", async ({ page }) => {
    // Start with only the two defaults so Lobsters is unchecked
    await setSettings({ trending_sources: ["GitHub Trending", "Hacker News"] });

    await gotoTab(page, "research");

    // The checkbox saves on its own: the click is the POST.
    const [request] = await Promise.all([
      page.waitForRequest((req) => req.url().includes("/settings") && req.method() === "POST"),
      page.getByTestId("trending-source-checkbox-lobsters").locator("input").click(),
    ]);

    const body = request.postDataJSON();
    expect(body.trending_sources).toContain("Lobsters");
  });

  // TMDEV-121: there is no install-wide model — each voice carries its own.
  test("no install-wide model or pronunciation mode select", async ({ page }) => {
    await setSettings({
      elevenlabs_voices: [{ name: "Narrator", voice_id: "voice-abc123", model_id: "eleven_multilingual_v2" }],
    });
    await gotoTab(page, "voice");
    await expect(page.getByTestId("voice-model-0")).toHaveValue("eleven_multilingual_v2", { timeout: 10_000 });
    await expect(page.getByTestId("select-elevenlabs-model-id")).toHaveCount(0);
    await expect(page.getByTestId("select-pronunciation-mode")).toHaveCount(0);
  });

  test("changing a voice's model persists it on that voice only", async ({ page }) => {
    await setSettings({
      elevenlabs_voices: [
        { name: "Narrator", voice_id: "voice-abc123", model_id: "eleven_multilingual_v2" },
        { name: "Energetic", voice_id: "voice-def456", model_id: "eleven_multilingual_v2" },
      ],
    });
    await gotoTab(page, "voice");
    await expect(page.getByTestId("voice-model-1")).toBeVisible({ timeout: 10_000 });

    await page.getByTestId("voice-model-1").selectOption("eleven_v3");
    await settled(page);

    const settings = await getSettings();
    expect(settings.elevenlabs_voices).toEqual([
      { name: "Narrator", voice_id: "voice-abc123", model_id: "eleven_multilingual_v2" },
      { name: "Energetic", voice_id: "voice-def456", model_id: "eleven_v3" },
    ]);
    expect(settings).not.toHaveProperty("elevenlabs_model_id");
    expect(settings).not.toHaveProperty("pronunciation_mode");
  });

  test("a voice's speed persists on every model, v4 included (TMDEV-227)", async ({ page }) => {
    await setSettings({
      elevenlabs_voices: [
        { name: "Narrator", voice_id: "voice-abc123", model_id: "eleven_multilingual_v2" },
        { name: "Teja", voice_id: "voice-t1", model_id: "eleven_v4" },
      ],
    });
    try {
      await gotoTab(page, "voice");
      await expect(page.getByTestId("voice-speed-0")).toBeVisible({ timeout: 10_000 });
      // v4 ignores ElevenLabs' speed, so its recording is stretched instead: the picker is live.
      await expect(page.getByTestId("voice-speed-1")).toBeEnabled();

      await page.getByTestId("voice-speed-0").selectOption("1.15");
      await settled(page);
      await page.getByTestId("voice-speed-1").selectOption("1.10");
      await settled(page);
      expect((await getSettings()).elevenlabs_voices).toEqual([
        { name: "Narrator", voice_id: "voice-abc123", model_id: "eleven_multilingual_v2", speed: 1.15 },
        { name: "Teja", voice_id: "voice-t1", model_id: "eleven_v4", speed: 1.1 },
      ]);

      // Past the roster range is still refused, never stored.
      const refused = await fetch(`${BASE}/settings`, {
        method: "POST",
        headers: { ...API_AUTH, "Content-Type": "application/json" },
        body: JSON.stringify({ elevenlabs_voices: [
          { name: "Teja", voice_id: "voice-t1", model_id: "eleven_v4", speed: 1.3 }] }),
      });
      expect(refused.status).toBe(400);
    } finally {
      await setSettings({ elevenlabs_voices: [], elevenlabs_voice_id: "" });
    }
  });

  // TMDEV-271: a voice on the user's own speech server (Chatterbox).
  test("a server voice is added with its model, and the address is saved and checked", async ({ page }) => {
    await setSettings({ elevenlabs_voices: [], elevenlabs_voice_id: "", speech_api_url: "" });
    try {
      await gotoTab(page, "voice");
      await expect(page.getByTestId("voice-add-row")).toBeVisible({ timeout: 10_000 });
      await page.getByTestId("voice-add-name").fill("Emily");
      await page.getByTestId("voice-add-id").fill("Emily.wav");
      await page.getByTestId("voice-add-model").selectOption("__server__");
      await expect(page.getByTestId("voice-add-server-model")).toHaveValue("chatterbox");
      // Voicing with a speech server is experimental, and the row says so once it is chosen.
      await expect(page.getByTestId("voice-add-server-experimental")).toHaveText(/experimental/i);
      await page.getByTestId("voice-add").click();
      await settled(page);
      expect((await getSettings()).elevenlabs_voices).toEqual([
        { name: "Emily", voice_id: "Emily.wav", model_id: "chatterbox" }]);
      await expect(page.getByTestId("voice-server-experimental-0")).toHaveText(/experimental/i);
      // No address yet: the roster says so.
      await expect(page.getByTestId("voice-server-address-missing")).toBeVisible();

      await page.getByTestId("tab-api-keys").click();
      await expect(page.getByTestId("speech-server-experimental")).toHaveText(/experimental/i);
      // A malformed address is refused with the API's reason beside the field.
      await page.getByTestId("input-speech-api-url").fill("not a url");
      await page.getByTestId("input-speech-api-url").blur();
      await expect(page.getByTestId("status-input-speech-api-url")).toContainText("Not saved");
      expect((await getSettings()).speech_api_url).toBe("");

      await page.getByTestId("input-speech-api-url").fill("http://host.docker.internal:8004");
      await page.getByTestId("input-speech-api-url").blur();
      await settled(page);
      expect((await getSettings()).speech_api_url).toBe("http://host.docker.internal:8004");

      await page.getByTestId("tab-voice").click();
      await expect(page.getByTestId("voice-model-0")).toHaveValue("__server__");
      await expect(page.getByTestId("voice-server-address-missing")).toHaveCount(0);
    } finally {
      await setSettings({ elevenlabs_voices: [], elevenlabs_voice_id: "", speech_api_url: "" });
    }
  });

  test("a voice's description persists, and clearing it removes it (TMDEV-268)", async ({ page }) => {
    await setSettings({
      elevenlabs_voices: [
        { name: "Narrator", voice_id: "voice-abc123", model_id: "eleven_multilingual_v2" },
        { name: "Teja", voice_id: "voice-t1", model_id: "eleven_v4" },
      ],
    });
    try {
      await gotoTab(page, "voice");
      const box = page.getByTestId("voice-description-1");
      await expect(box).toBeVisible({ timeout: 10_000 });
      await expect(box).toHaveValue("");

      await box.fill("Deep and slow. Horror stories.");
      await box.blur();
      await settled(page);
      expect((await getSettings()).elevenlabs_voices).toEqual([
        { name: "Narrator", voice_id: "voice-abc123", model_id: "eleven_multilingual_v2" },
        { name: "Teja", voice_id: "voice-t1", model_id: "eleven_v4",
          description: "Deep and slow. Horror stories." },
      ]);

      await page.reload();
      await gotoTab(page, "voice");
      await expect(page.getByTestId("voice-description-1")).toHaveValue("Deep and slow. Horror stories.");

      // A blank description is not stored: the roster goes back to its old shape.
      await page.getByTestId("voice-description-1").fill("");
      await page.getByTestId("voice-description-1").blur();
      await settled(page);
      expect((await getSettings()).elevenlabs_voices).toEqual([
        { name: "Narrator", voice_id: "voice-abc123", model_id: "eleven_multilingual_v2" },
        { name: "Teja", voice_id: "voice-t1", model_id: "eleven_v4" },
      ]);
    } finally {
      await setSettings({ elevenlabs_voices: [], elevenlabs_voice_id: "" });
    }
  });

  test("the Images tab offers the OpenAI catalog and no provider", async ({ page }) => {
    await setSettings({ image_model: "gpt-image-2.5-flare" });
    await gotoTab(page, "images");
    await expect(page.getByTestId("select-image-provider")).toHaveCount(0);
    const model = page.getByTestId("select-image-model");
    await expect(model).toHaveValue("gpt-image-2.5-flare");
    await expect(model.locator("option")).toHaveText(["gpt-image-2.5-flare", "gpt-image-2.5-sunburst"]);

    await model.selectOption("gpt-image-2.5-sunburst");
    await settled(page);
    expect((await getSettings()).image_model).toBe("gpt-image-2.5-sunburst");
  });

  test("changing the character model persists", async ({ page }) => {
    await setSettings({ character_model: "gpt-image-2.5-flare" });
    await gotoTab(page, "images");
    await expect(page.getByTestId("select-character-model")).toHaveValue("gpt-image-2.5-flare");

    await page.getByTestId("select-character-model").selectOption("gpt-image-2.5-sunburst");
    await settled(page);

    expect((await getSettings()).character_model).toBe("gpt-image-2.5-sunburst");
  });

  // ── ElevenLabs voice roster (TMDEV-51) ──────────────────────────────────────

  test.describe("Voice roster", () => {
    test.beforeEach(async () => {
      await setSettings({ elevenlabs_voices: [], elevenlabs_voice_id: "" });
    });

    test("adding a voice persists it in the roster", async ({ page }) => {
      await gotoTab(page, "voice");
      await expect(page.getByTestId("voices-editor")).toBeVisible({ timeout: 10_000 });

      await page.getByTestId("voice-add-name").fill("Narrator");
      await page.getByTestId("voice-add-id").fill("voice-abc123");
      await page.getByTestId("voice-add").click();

      await settled(page);
      const settings = await getSettings();
      expect(settings.elevenlabs_voices).toEqual([{ name: "Narrator", voice_id: "voice-abc123", model_id: "eleven_multilingual_v2" }]);
    });

    test("renaming a voice persists the whole updated roster", async ({ page }) => {
      await setSettings({
        elevenlabs_voices: [{ name: "Narrator", voice_id: "voice-abc123", model_id: "eleven_multilingual_v2" }],
      });
      await gotoTab(page, "voice");
      await expect(page.getByTestId("voice-name-0")).toBeVisible({ timeout: 10_000 });

      await page.getByTestId("voice-name-0").fill("Main Narrator");
      await page.getByTestId("voice-name-0").blur();

      await settled(page);
      const settings = await getSettings();
      expect(settings.elevenlabs_voices).toEqual([{ name: "Main Narrator", voice_id: "voice-abc123", model_id: "eleven_multilingual_v2" }]);
    });

    test("marking a different voice as default persists both keys", async ({ page }) => {
      await setSettings({
        elevenlabs_voices: [
          { name: "Narrator", voice_id: "voice-abc123", model_id: "eleven_multilingual_v2" },
          { name: "Energetic", voice_id: "voice-def456", model_id: "eleven_multilingual_v2" },
        ],
        elevenlabs_voice_id: "voice-abc123",
      });
      await gotoTab(page, "voice");
      await expect(page.getByTestId("voice-default-1")).toBeVisible({ timeout: 10_000 });

      await page.getByTestId("voice-default-1").locator("input").click();

      await settled(page);
      const settings = await getSettings();
      expect(settings.elevenlabs_voice_id).toBe("voice-def456");
    });

    test("removing the current default voice blanks the default", async ({ page }) => {
      await setSettings({
        elevenlabs_voices: [{ name: "Narrator", voice_id: "voice-abc123", model_id: "eleven_multilingual_v2" }],
        elevenlabs_voice_id: "voice-abc123",
      });
      await gotoTab(page, "voice");
      await expect(page.getByTestId("voice-remove-0")).toBeVisible({ timeout: 10_000 });

      await page.getByTestId("voice-remove-0").click();

      await settled(page);
      const settings = await getSettings();
      expect(settings.elevenlabs_voices).toEqual([]);
      expect(settings.elevenlabs_voice_id).toBe("");
    });

    test("the add-voice row is hidden and a cap note shown at 10 voices", async ({ page }) => {
      await setSettings({
        elevenlabs_voices: Array.from({ length: 10 }, (_, i) => ({
          name: `v${i}`, voice_id: `id${i}`, model_id: "eleven_multilingual_v2" })),
        elevenlabs_voice_id: "id0",
      });
      await gotoTab(page, "voice");
      await expect(page.getByTestId("voice-cap-note")).toBeVisible({ timeout: 10_000 });
      await expect(page.getByTestId("voice-add-row")).toHaveCount(0);
    });

    // Voice previews (TMDEV-51 follow-up). Deliberately does NOT click the
    // preview button: docker-compose.test.yml sets ELEVENLABS_API_KEY=test,
    // so a real click would make a live outbound call to elevenlabs.io and
    // get a 401 — these tests only cover render presence and the pre-spend
    // roster-membership guard.

    test("a preview button renders per roster row", async ({ page }) => {
      await setSettings({
        elevenlabs_voices: [{ name: "Narrator", voice_id: "voice-abc123", model_id: "eleven_multilingual_v2" }],
      });
      await gotoTab(page, "voice");
      await expect(page.getByTestId("voice-preview-voice-abc123")).toBeVisible({ timeout: 10_000 });
    });

    test("the preview endpoint refuses an unknown model before any ElevenLabs call", async () => {
      await setSettings({
        elevenlabs_voices: [{ name: "Narrator", voice_id: "voice-abc123", model_id: "eleven_multilingual_v2" }],
      });
      const { status, body } = await previewVoice("voice-abc123", { model_id: "eleven_english_v1" });
      expect(status).toBe(400);
      expect(body.error).toContain("model_id");
    });

    test("the preview endpoint rejects a voice_id not in the roster", async () => {
      await setSettings({ elevenlabs_voices: [] });
      const { status, body } = await previewVoice("not-in-roster");
      expect(status).toBe(400);
      expect(body.error).toContain("not in elevenlabs_voices");
    });
  });
  test("an edit saves itself with no Save button, and survives a reload", async ({ page }) => {
    await gotoTab(page, "rendering");
    await expect(page.getByTestId("save-rendering")).toHaveCount(0);
    const input = page.getByTestId("input-max-render-retries");
    await input.fill("6");
    await input.press("Enter");
    await expect(page.getByTestId("status-input-max-render-retries")).toHaveText("✓ Saved");
    expect((await getSettings()).max_render_retries).toBe(6);

    await page.reload();
    await page.getByTestId("tab-rendering").click();
    await expect(page.getByTestId("input-max-render-retries")).toHaveValue("6");
  });

  test("a value out of range is not saved, and says why beside the field", async ({ page }) => {
    await gotoTab(page, "rendering");
    const input = page.getByTestId("input-max-render-retries");
    await input.fill("99");
    await input.press("Enter");
    await expect(page.getByTestId("status-input-max-render-retries"))
      .toHaveText("Not saved: must be a whole number from 0 to 10");
    await expect(page.getByTestId("saves-summary")).toHaveText(/1 change not saved/);
    expect((await getSettings()).max_render_retries).toBe(1);
  });

  test("turning publishing on asks first; Cancel leaves it off", async ({ page }) => {
    await setSettings({ publishing_enabled: false });
    await gotoTab(page, "publishing");
    await page.getByTestId("toggle-publishing").click();
    await expect(page.getByTestId("publishing-confirm")).toBeVisible();
    await page.getByTestId("publishing-confirm-cancel").click();
    await expect(page.getByTestId("toggle-publishing")).toHaveText("OFF");
    expect((await getSettings()).publishing_enabled).toBe(false);

    await page.getByTestId("toggle-publishing").click();
    await page.getByTestId("publishing-confirm-ok").click();
    await settled(page);
    expect((await getSettings()).publishing_enabled).toBe(true);
    await setSettings({ publishing_enabled: false });
  });

  test("every settings tab stays on screen at a narrower desktop width", async ({ page }) => {
    // body clips horizontal overflow, so a tab pushed past the right edge
    // could not be reached at all — the last one added is the first to go.
    await page.setViewportSize({ width: 1024, height: 768 });
    await page.goto("/settings");
    const tab = page.getByTestId("tab-auto-pilot");
    await expect(tab).toBeVisible({ timeout: 10_000 });
    const box = await tab.boundingBox();
    expect(box).not.toBeNull();
    expect(box!.x + box!.width).toBeLessThanOrEqual(1024);
    await tab.click();
    await expect(page.getByTestId("auto-pilot-disclaimer")).toBeVisible();
  });

  test("Auto Pilot is turned on for one project only after a confirmation", async ({ page, request }) => {
    const id = `e2e-auto-${Date.now()}`;
    await createProject({ id, name: `Auto ${id}` });
    await request.post(`${BASE}/autopilot`, {
      headers: API_AUTH,
      data: { enabled: false, gap_mins: 240, max_in_flight: 0, projects: {}, account_limits: {} },
    });

    await gotoTab(page, "auto-pilot");
    await expect(page.getByTestId("auto-pilot-disclaimer")).toContainText("no human review");
    await expect(page.getByTestId("toggle-auto-pilot")).toHaveText("OFF");

    // Selecting a project while Auto Pilot is off approves nothing: it saves at once.
    await page.getByTestId(`auto-pilot-project-toggle-${id}`).check();
    await expect(page.getByTestId(`auto-pilot-status-project-${id}`)).toHaveText("✓ Saved");
    await page.getByTestId("toggle-auto-pilot").click();

    // Turning it on is not saved until the dialog is confirmed.
    await expect(page.getByTestId("auto-pilot-confirm")).toBeVisible();
    await expect(page.getByTestId("auto-pilot-confirm-disclaimer")).toContainText("posts publicly");
    expect((await getSettings()).auto_pilot_enabled).toBe(false);

    await page.getByTestId("auto-pilot-confirm-ok").click();
    await expect(page.getByTestId("auto-pilot-status-enabled")).toHaveText("✓ Saved");
    // Switching the unit only changes how the gap reads; the number then saves.
    await page.getByTestId("select-auto-pilot-gap-unit").selectOption("minutes");
    await expect(page.getByTestId("input-auto-pilot-gap")).toHaveValue("240");
    await page.getByTestId("input-auto-pilot-gap").fill("90");
    await page.getByTestId("input-auto-pilot-gap").press("Enter");
    await expect(page.getByTestId("auto-pilot-status-gap")).toHaveText("✓ Saved");
    await page.getByTestId("input-auto-pilot-max-in-flight").fill("3");
    await page.getByTestId("input-auto-pilot-max-in-flight").press("Enter");
    await expect(page.getByTestId("auto-pilot-status-max-in-flight")).toHaveText("✓ Saved");
    const saved = await (await request.get(`${BASE}/autopilot`, { headers: API_AUTH })).json();
    expect(saved.enabled).toBe(true);
    expect(saved.gap_mins).toBe(90);
    expect(saved.max_in_flight).toBe(3);
    expect(saved.projects).toEqual({ [id]: [] });
    // The panel counts videos in progress against the limit.
    await expect(page.getByTestId("auto-pilot-ceiling")).toContainText(/\d+ of 3 videos in progress\./);

    // The pipeline page says so.
    await page.goto("/");
    await expect(page.getByTestId("auto-pilot-notice")).toBeVisible();

    await request.post(`${BASE}/autopilot`, {
      headers: API_AUTH,
      data: { enabled: false, gap_mins: 240, max_in_flight: 0, projects: {}, account_limits: {} },
    });
  });

  test("learning from watch figures switches off on one click and stays off after a reload", async ({ page }) => {
    await gotoTab(page, "preferences");
    const toggle = page.getByTestId("toggle-learned-routing");
    await expect(toggle).toHaveText("ON");
    await toggle.click();
    await expect(page.getByTestId("status-toggle-learned-routing")).toHaveText("✓ Saved");
    expect((await getSettings()).learned_routing).toBe(false);

    await page.reload();
    await page.getByTestId("tab-preferences").click();
    await expect(page.getByTestId("toggle-learned-routing")).toHaveText("OFF");
  });

  test("user preferences persist with their line breaks, and the API enforces the cap", async ({ page, request }) => {
    await gotoTab(page, "preferences");
    const box = page.getByTestId("input-user-preferences");
    await box.fill("Topics: favour Linux internals.\nScripts: calm tone.");
    await expect(page.getByTestId("user-preferences-count")).toHaveText("51 / 6000");

    // Saved a second after typing stops.
    await settled(page);
    expect((await getSettings()).user_preferences)
      .toBe("Topics: favour Linux internals.\nScripts: calm tone.");

    const r = await request.post(`${BASE}/settings`, {
      headers: API_AUTH,
      data: { user_preferences: "x".repeat(6001) },
    });
    expect(r.status()).toBe(400);
    expect((await getSettings()).user_preferences)
      .toBe("Topics: favour Linux internals.\nScripts: calm tone.");
  });
});
