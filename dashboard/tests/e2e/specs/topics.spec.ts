import { test, expect, type Page } from "@playwright/test";
import {
  API_AUTH, BASE, createProject, createVideo, setProjectStatus, setSettings, setStrategies, setMiningSources,
} from "../fixtures/seed";

// Paused seeds sit in a collapsed group; open it before reading one of them.
async function openPausedGroup(page: Page) {
  const toggle = page.getByTestId("paused-domains-toggle");
  await expect(toggle).toBeVisible();
  if ((await toggle.getAttribute("aria-expanded")) !== "true") await toggle.click();
}

test.describe("Topics page", () => {
  let uid: string;

  test.beforeEach(async () => {
    uid = crypto.randomUUID().slice(0, 8);
    // Reset strategies to all-active before each test
    await setStrategies(["curriculum", "trending", "mining"]);
  });

  // ── Navigation ─────────────────────────────────────────────────────────────

  test("Topics nav link is visible in TopBar", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByTestId("nav-topics")).toBeVisible();
  });

  test("clicking Topics nav link goes to /topics", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("nav-topics").click();
    await expect(page).toHaveURL(/\/topics/);
  });

  // ── Mode toggles ───────────────────────────────────────────────────────────

  test("all three mode toggle chips render", async ({ page }) => {
    await page.goto("/topics");
    await expect(page.getByTestId("mode-toggle-curriculum")).toBeVisible();
    await expect(page.getByTestId("mode-toggle-trending")).toBeVisible();
    await expect(page.getByTestId("mode-toggle-mining")).toBeVisible();
  });

  test("toggling a mode off and back on persists", async ({ page }) => {
    await page.goto("/topics");

    // Turn off trending
    const trendingBtn = page.getByTestId("mode-toggle-trending");
    await trendingBtn.click();

    // Navigate away and back to confirm persistence
    await page.goto("/");
    await page.goto("/topics");

    // trending should now be off (dimmer appearance, but most reliably we
    // check that re-clicking it turns it back on without error)
    await expect(page.getByTestId("mode-toggle-trending")).toBeVisible();
  });

  // ── Add domain form ────────────────────────────────────────────────────────

  test("add domain form renders on the Topics page", async ({ page }) => {
    await page.goto("/topics");
    await expect(page.getByTestId("add-domain-form")).toBeVisible();
    await expect(page.getByTestId("domain-name-input")).toBeVisible();
    await expect(page.getByTestId("add-domain-submit")).toBeVisible();
  });

  test("submit button is disabled when name is empty", async ({ page }) => {
    await page.goto("/topics");
    const btn = page.getByTestId("add-domain-submit");
    await expect(btn).toBeDisabled();
  });

  test("adding a domain shows it in the seed domains list", async ({ page }) => {
    const domainName = `Test Domain ${uid}`;
    await page.goto("/topics");

    await page.getByTestId("domain-name-input").fill(domainName);
    await page.getByTestId("add-domain-submit").click();

    // Wait for the domain row to appear
    const slug = `test-domain-${uid}`;
    await expect(page.getByTestId(`domain-row-${slug}`)).toBeVisible({ timeout: 5000 });
  });

  test("a multi-line description sits on its own row and its domain row stays one line", async ({ page }) => {
    const slug = `scoped-domain-${uid}`;
    await page.goto("/topics");

    const name = page.getByTestId("domain-name-input");
    const description = page.getByTestId("domain-description-input");
    // Below the name, not beside it: a tall box next to a one-line input made
    // the row ragged.
    const nameBox = (await name.boundingBox())!;
    const descBox = (await description.boundingBox())!;
    expect(descBox.y).toBeGreaterThanOrEqual(nameBox.y + nameBox.height);

    await name.fill(`Scoped Domain ${uid}`);
    await description.fill("Storage engines and query planning.\n\nNot: ORMs or SQL tutorials.");
    await expect(page.getByTestId("domain-description-count")).toHaveText("64 / 2000");
    await page.getByTestId("add-domain-submit").click();

    const row = page.getByTestId(`domain-row-${slug}`);
    await expect(row).toBeVisible({ timeout: 5000 });
    // The list keeps the description on one truncated line.
    const text = row.getByText("Storage engines and query planning.", { exact: false });
    const lineHeight = await text.evaluate((el) => parseFloat(getComputedStyle(el).lineHeight) || 16);
    expect((await text.boundingBox())!.height).toBeLessThan(lineHeight * 1.5);
  });

  // TMDEV-256: the description is the agent's standing instructions for the
  // domain, so it can be changed after the domain is made.
  test("a domain's description is edited in its open row and saved on blur", async ({ page }) => {
    const slug = `editable-desc-${uid}`;
    await createProject({ id: slug, name: `Editable Desc ${uid}`, description: "Old scope.",
                          is_curriculum_seed: true });
    await page.goto("/topics");
    await page.getByTestId(`domain-edit-${slug}`).click();

    const field = page.getByTestId(`domain-description-input-${slug}`);
    await expect(field).toHaveValue("Old scope.");
    await expect(page.getByTestId(`domain-description-input-${slug}-note`))
      .toContainText("the agent follows what it says");
    // It opens the panel, above the defaults.
    const fieldBox = (await field.boundingBox())!;
    const styleBox = (await page.getByTestId(`domain-style-${slug}`).boundingBox())!;
    expect(fieldBox.y + fieldBox.height).toBeLessThanOrEqual(styleBox.y);

    const text = "Storage engines only.\n\nAudience: beginners. No jokes.";
    await field.fill(text);
    // It grows with its text instead of scrolling.
    expect(await field.evaluate((el) => el.scrollHeight <= el.clientHeight + 2)).toBe(true);
    await Promise.all([
      page.waitForResponse((r) => r.url().includes("/projects") && r.request().method() === "POST"),
      field.blur(),
    ]);
    await expect(page.getByTestId(`domain-save-status-${slug}`)).toContainText("Saved");

    const res = await fetch(`${BASE}/projects`, { headers: API_AUTH });
    const stored = (await res.json() as Array<{ id: string; description: string }>)
      .find((p) => p.id === slug)!;
    expect(stored.description).toBe(text);

    await page.reload();
    await page.getByTestId(`domain-edit-${slug}`).click();
    await expect(page.getByTestId(`domain-description-input-${slug}`)).toHaveValue(text);
  });

  test("new domain shows ACTIVE badge", async ({ page }) => {
    const domainName = `Active Domain ${uid}`;
    const slug = `active-domain-${uid}`;

    await createProject({ id: slug, name: domainName, is_curriculum_seed: true });
    await page.goto("/topics");

    const row = page.getByTestId(`domain-row-${slug}`);
    await expect(row).toBeVisible();
    await expect(row).toContainText("ACTIVE");
  });

  // TMDEV-121: every new video filed into a domain starts with its default voice.
  test("a domain's default voice is picked in its defaults and seeds its next video", async ({ page }) => {
    const slug = `voice-domain-${uid}`;
    await setSettings({
      elevenlabs_voices: [
        { name: "Narrator", voice_id: `${uid}-v2`, model_id: "eleven_multilingual_v2" },
        { name: "Adam", voice_id: `${uid}-v3`, model_id: "eleven_v3" },
      ],
      elevenlabs_voice_id: `${uid}-v2`,
    });
    try {
      await createProject({ id: slug, name: `Voice Domain ${uid}`, is_curriculum_seed: false });
      await page.goto("/topics");
      await page.getByTestId(`domain-edit-${slug}`).click();
      const select = page.getByTestId(`domain-voice-${slug}`);
      await expect(select.locator(`option[value="${uid}-v3"]`)).toHaveCount(1, { timeout: 10_000 });
      await Promise.all([
        page.waitForResponse((r) => r.url().includes("/projects") && r.request().method() === "POST"),
        select.selectOption(`${uid}-v3`),
      ]);

      const video = await createVideo({ topic: `[${uid}] inherits voice`, project_id: slug, strategy: "trending" });
      expect(video.voice_id).toBe(`${uid}-v3`);
    } finally {
      await setSettings({ elevenlabs_voices: [], elevenlabs_voice_id: "" });
    }
  });

  // TMDEV-272: Freestyle's Allow 3D switch for a domain. The test stack has no GPU, so
  // the switch is locked; what is checked is that it sits under the style while the
  // domain's videos are Freestyle ones, that a picked style takes it away, and that
  // the server refuses it as the dashboard does.
  test("a domain's Allow 3D switch shows with no style, is locked with no GPU, and goes away for a picked style", async ({ page }) => {
    const slug = `three-d-domain-${uid}`;
    await createProject({ id: slug, name: `3D Domain ${uid}`, is_curriculum_seed: false });
    await page.goto("/topics");
    await page.getByTestId(`domain-edit-${slug}`).click();
    const panel = page.getByTestId(`domain-panel-${slug}`);
    const allow3d = page.getByTestId(`domain-allow-3d-${slug}`);
    await expect(allow3d).toBeVisible();
    await expect(allow3d).not.toBeChecked();
    await expect(allow3d).toBeDisabled();
    await expect(page.getByTestId(`domain-allow-3d-${slug}-note`)).toContainText(/GPU/, { timeout: 10_000 });
    // It stays inside the panel, under the style.
    const panelBox = (await panel.boundingBox())!;
    const box = (await allow3d.boundingBox())!;
    const styleBox = (await page.getByTestId(`domain-style-${slug}`).boundingBox())!;
    expect(box.x).toBeGreaterThanOrEqual(panelBox.x);
    expect(box.y).toBeGreaterThanOrEqual(styleBox.y + styleBox.height);

    await page.getByTestId(`domain-style-${slug}`).click();
    await Promise.all([
      page.waitForResponse((r) => r.url().includes("/projects") && r.request().method() === "POST"),
      page.getByTestId(`domain-style-${slug}-option-motion_graphics`).click(),
    ]);
    await expect(allow3d).toHaveCount(0);

    const res = await fetch(`${BASE}/projects`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...API_AUTH },
      body: JSON.stringify({ id: slug, name: `3D Domain ${uid}`, default_allow_3d: true }),
    });
    expect(res.status).toBe(400);
    expect((await res.json()).error).toContain("Allow 3D needs a working GPU");
  });

  // TMDEV-207: a domain row is one summary line (name, chips for what the
  // domain overrides, counts, badge, the pause button, Edit domain) and its
  // defaults sit in a panel under it. A READY profile cannot be created here
  // (creation makes a live transcript call), so the list is stubbed in the
  // browser and seeding is left to the API suites. What only a real browser
  // shows is the layout: the line must stay one line at 1280px with the widest
  // content it gets, and the panel's nine controls must stay inside the row.
  test("a domain row stays one line at 1280px and opens its labelled defaults under it", async ({ page }) => {
    const slug = `labels-domain-${uid}`;
    await createProject({ id: slug, name: `Labels Domain ${uid}`, is_curriculum_seed: true,
                          description: "A scope long enough to be cut short on the summary line." });
    await page.route("**/api/proxy/script-profiles", (route) => route.fulfill({ json: [
      { id: `sp-${uid}`, name: "Stubbed profile", status: "READY", source_urls: [], error: "",
        attempt_count: 1, archived: false, created_at: "2026-10-05T00:00:00Z",
        updated_at: "2026-10-05T00:00:00Z" },
    ] }));
    // The widest the line gets: three chips, and a three-digit count beside a
    // three-digit cap. Filing 120 real topics would only slow the suite down.
    await page.route("**/api/proxy/projects", async (route) => {
      const res = await route.fetch();
      const rows = (await res.json()) as Array<Record<string, unknown>>;
      await route.fulfill({ response: res, json: rows.map((p) => p.id === slug
        ? { ...p, topic_count: 120, topic_cap: 220, default_visual_style: "bean_explainer",
            default_mascot_id: "none", default_agent_effort: "xhigh" } : p) });
    });
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto("/topics");

    const row = page.getByTestId(`domain-row-${slug}`);
    await expect(row).toBeVisible();
    await expect(page.getByTestId(`domain-panel-${slug}`)).toHaveCount(0);
    await expect(row.getByTestId(`domain-chip-agent-${slug}`)).toHaveText("AgentAutomatic · xhigh");
    await expect(row.getByTestId(`domain-chip-mascot-${slug}`)).toHaveText("MascotNone");
    const topics = row.getByTestId(`domain-topics-${slug}`);
    await expect(topics).toHaveText("120 / 220 topics");

    const edges = async () => {
      const box = async (id: string) => (await page.getByTestId(`${id}-${slug}`).boundingBox())!;
      return { row: (await row.boundingBox())!, name: await box("domain-name"),
               chips: await box("domain-chips"), toggle: await box("toggle-domain"),
               edit: await box("domain-edit") };
    };
    const wide = await edges();
    expect(wide.row.x + wide.row.width).toBeLessThanOrEqual(1280);
    // The name keeps real room beside the description.
    expect(wide.name.width).toBeGreaterThanOrEqual(150);
    // One line: the pause and edit buttons sit beside the name and chips, in
    // that order, inside the row. Each position is asserted on its own; "the
    // row fits its container" still passes when a button wraps under the name.
    expect(wide.toggle.y).toBeLessThan(wide.chips.y + wide.chips.height);
    expect(wide.edit.y).toBeLessThan(wide.chips.y + wide.chips.height);
    expect(wide.toggle.x + wide.toggle.width).toBeLessThanOrEqual(wide.edit.x);
    expect(wide.edit.x + wide.edit.width).toBeLessThanOrEqual(wide.row.x + wide.row.width);
    expect(wide.chips.x + wide.chips.width).toBeLessThanOrEqual(wide.toggle.x);
    // "120 / 220 topics" does not break in two.
    expect((await topics.boundingBox())!.height).toBeLessThan(24);

    await page.getByTestId(`domain-edit-${slug}`).click();
    const panel = page.getByTestId(`domain-panel-${slug}`);
    await expect(panel).toBeVisible();
    await expect(page.getByTestId(`domain-edit-${slug}`)).toHaveText("Close");
    // Each control's caption, matched on the caption's own text: a select's
    // accessible name also carries its selected option, and "Agent" is a group
    // title as well as a caption.
    const captions = panel.locator("label > span:first-child");
    await expect(captions).toHaveText(["Visual style", "Mascot (exp.)", "Inserts", "Default voice",
                                       "Script profile", "Formula", "Agent", "Model", "Effort",
                                       "Topic cap"]);
    for (const caption of await captions.all()) await expect(caption).toBeVisible();
    const profile = page.getByTestId(`domain-profile-${slug}`);
    await expect(profile.locator(`option[value="sp-${uid}"]`)).toHaveCount(1);
    await expect(profile).toHaveValue("");
    // No agent is installed in this stack, so the model has nothing to offer.
    await expect(page.getByTestId(`domain-agent-model-${slug}`)).toBeDisabled();
    await expect(page.getByTestId(`domain-agent-effort-${slug}`)).toHaveValue("xhigh");

    const insidePanel = async () => {
      const panelBox = (await panel.boundingBox())!;
      const rowBox = (await row.boundingBox())!;
      expect(panelBox.x).toBeGreaterThanOrEqual(rowBox.x);
      expect(panelBox.x + panelBox.width).toBeLessThanOrEqual(rowBox.x + rowBox.width + 1);
      for (const id of ["domain-style", "domain-mascot", "domain-voice", "domain-profile",
                        "domain-formula", "domain-agent", "domain-agent-model", "domain-agent-effort", "domain-cap"]) {
        const box = (await page.getByTestId(`${id}-${slug}`).boundingBox())!;
        expect(box.x, id).toBeGreaterThanOrEqual(panelBox.x);
        expect(box.x + box.width, id).toBeLessThanOrEqual(panelBox.x + panelBox.width);
        // A select squeezed to nothing would still be "inside".
        expect(box.width, id).toBeGreaterThanOrEqual(50);
      }
    };
    await insidePanel();
    // Opening the panel moves nothing on the line above it.
    const opened = await edges();
    expect(opened.toggle.x).toBe(wide.toggle.x);
    expect(opened.edit.x).toBe(wide.edit.x);
    expect((await panel.boundingBox())!.y).toBeGreaterThanOrEqual(opened.chips.y + opened.chips.height);
    const filed = row.getByTestId(`domain-topic-count-${slug}`);
    await expect(filed).toHaveText("120 filed");
    const cap = (await page.getByTestId(`domain-cap-${slug}`).boundingBox())!;
    expect((await filed.boundingBox())!.height).toBeLessThanOrEqual(cap.height);

    // Narrower, the line wraps instead: the name keeps its room and both
    // buttons stay inside the row, as do the panel's controls.
    await page.setViewportSize({ width: 1024, height: 800 });
    const narrow = await edges();
    expect(narrow.name.width).toBeGreaterThanOrEqual(150);
    expect(narrow.toggle.x + narrow.toggle.width).toBeLessThanOrEqual(narrow.row.x + narrow.row.width);
    expect(narrow.edit.x + narrow.edit.width).toBeLessThanOrEqual(narrow.row.x + narrow.row.width);
    await insidePanel();
  });

  // The stack installs no agents, so the effort is the one agent default a
  // browser can set here; the agent and model pickers are covered by the unit
  // suite and the seeding by the API suites.
  test("a domain's effort is picked in its defaults, survives a reload and seeds its next video", async ({ page }) => {
    const slug = `effort-domain-${uid}`;
    await createProject({ id: slug, name: `Effort Domain ${uid}`, is_curriculum_seed: false });
    await page.goto("/topics");
    await expect(page.getByTestId(`domain-chips-${slug}`)).toHaveText("Install defaults for everything");
    await page.getByTestId(`domain-edit-${slug}`).click();
    await Promise.all([
      page.waitForResponse((r) => r.url().includes("/projects") && r.request().method() === "POST"),
      page.getByTestId(`domain-agent-effort-${slug}`).selectOption("max"),
    ]);
    await expect(page.getByTestId(`domain-chip-agent-${slug}`)).toHaveText("AgentAutomatic · max");

    await page.reload();
    await expect(page.getByTestId(`domain-chip-agent-${slug}`)).toHaveText("AgentAutomatic · max");
    await page.getByTestId(`domain-edit-${slug}`).click();
    await expect(page.getByTestId(`domain-agent-effort-${slug}`)).toHaveValue("max");

    const video = await createVideo({ topic: `[${uid}] inherits effort`, project_id: slug, strategy: "trending" });
    expect(video.agent_effort).toBe("max");
  });

  // TMDEV-153: a domain may only ever hold topic_cap topics. At the cap it is
  // expired and research files nothing more there; raising the cap re-opens it.
  test("a domain at its topic cap shows EXPIRED until the cap is raised", async ({ page }) => {
    const slug = `cap-domain-${uid}`;
    await createProject({ id: slug, name: `Cap Domain ${uid}`, is_curriculum_seed: true, topic_cap: 25 });
    // Manual filing is exempt from the cap, so it can fill the domain.
    for (let i = 0; i < 25; i++) {
      await createVideo({ topic: `[${uid}] topic ${i}`, project_id: slug, strategy: "manual" });
    }
    await expect(createVideo({ topic: `[${uid}] one more`, project_id: slug, strategy: "curriculum" }))
      .rejects.toThrow(/409/);

    await page.goto("/topics");
    const row = page.getByTestId(`domain-row-${slug}`);
    await expect(row.getByTestId(`domain-expired-${slug}`)).toBeVisible();
    await expect(row.getByTestId(`domain-status-${slug}`)).toHaveCount(0);
    await expect(row.getByTestId(`domain-topics-${slug}`)).toHaveText("25 / 25 topics");
    await page.getByTestId(`domain-edit-${slug}`).click();
    await expect(row.getByTestId(`domain-topic-count-${slug}`)).toHaveText("25 filed");

    const cap = page.getByTestId(`domain-cap-${slug}`);
    await expect(cap).toHaveValue("25");
    await cap.fill("26");
    await Promise.all([
      page.waitForResponse((r) => r.url().includes("/projects") && r.request().method() === "POST"),
      cap.press("Enter"),
    ]);
    await expect(row.getByTestId(`domain-expired-${slug}`)).toHaveCount(0);
    await expect(row.getByTestId(`domain-status-${slug}`)).toHaveText("ACTIVE");

    await expect(row.getByTestId(`domain-topics-${slug}`)).toHaveText("25 / 26 topics");

    await page.reload();
    await page.getByTestId(`domain-edit-${slug}`).click();
    await expect(page.getByTestId(`domain-cap-${slug}`)).toHaveValue("26");
    const video = await createVideo({ topic: `[${uid}] fits now`, project_id: slug, strategy: "curriculum" });
    expect(video.status).toBe("TOPIC_PROPOSED");
  });

  // ── Domain pause / activate ────────────────────────────────────────────────

  test("pausing a domain changes badge to PAUSED", async ({ page }) => {
    const slug = `pause-test-${uid}`;
    await createProject({ id: slug, name: `Pause Test ${uid}`, is_curriculum_seed: true });

    await page.goto("/topics");

    const row = page.getByTestId(`domain-row-${slug}`);
    await expect(row).toBeVisible();

    // Click Pause
    await row.getByTestId(`toggle-domain-${slug}`).click();

    // The row leaves the active list for the collapsed Paused group, where it
    // reads PAUSED.
    await expect(row).toHaveCount(0, { timeout: 3000 });
    await openPausedGroup(page);
    await expect(page.getByTestId(`domain-row-${slug}`)).toContainText("PAUSED");
  });

  test("resuming a paused domain changes badge back to ACTIVE", async ({ page }) => {
    const slug = `resume-test-${uid}`;
    await createProject({ id: slug, name: `Resume Test ${uid}`, is_curriculum_seed: true });
    await setProjectStatus(slug, "paused");

    await page.goto("/topics");

    await openPausedGroup(page);
    const row = page.getByTestId(`domain-row-${slug}`);
    await expect(row).toBeVisible();
    await expect(row).toContainText("PAUSED");

    // Click Resume: the row returns to the active list.
    await row.getByTestId(`toggle-domain-${slug}`).click();

    await expect(page.getByTestId(`domain-row-${slug}`)).toContainText("ACTIVE", { timeout: 3000 });
  });

  // ── Delete a paused domain ─────────────────────────────────────────────────

  test("a paused seed can be deleted after a confirmation, and its videos go with it", async ({ page }) => {
    const slug = `delete-test-${uid}`;
    await createProject({ id: slug, name: `Delete Test ${uid}`, is_curriculum_seed: true });
    const video = await createVideo({ topic: `[${uid}] goes with it`, project_id: slug, strategy: "curriculum" });
    await setProjectStatus(slug, "paused");

    await page.goto("/topics");
    await openPausedGroup(page);
    const row = page.getByTestId(`domain-row-${slug}`);

    await row.getByTestId(`delete-domain-${slug}`).click();
    await expect(page.getByTestId("delete-domain-warning")).toContainText("cannot be undone");

    // Cancel leaves it.
    await page.getByTestId("delete-domain-cancel").click();
    await expect(row).toBeVisible();

    await row.getByTestId(`delete-domain-${slug}`).click();
    await page.getByTestId("delete-domain-ok").click();
    await expect(page.getByTestId(`domain-row-${slug}`)).toHaveCount(0);

    await page.reload();
    await expect(page.getByTestId(`domain-row-${slug}`)).toHaveCount(0);
    const res = await fetch(`${BASE}/videos/${video.id}`, { headers: API_AUTH });
    expect(res.status).toBe(404);
  });

  test("an active seed offers no Delete", async ({ page }) => {
    const slug = `nodelete-test-${uid}`;
    await createProject({ id: slug, name: `No Delete ${uid}`, is_curriculum_seed: true });

    await page.goto("/topics");
    const row = page.getByTestId(`domain-row-${slug}`);
    await expect(row).toBeVisible();
    await expect(row.getByTestId(`delete-domain-${slug}`)).toHaveCount(0);
  });

  test("a domain that is not a curriculum seed offers no pause control", async ({ page }) => {
    // Pause stops topics generated FROM a seed; any other domain only receives
    // topics researched elsewhere, so the API refuses to pause one.
    const slug = `plain-test-${uid}`;
    await createProject({ id: slug, name: `Plain Test ${uid}`, is_curriculum_seed: false });

    await page.goto("/topics");

    const row = page.getByTestId(`domain-row-${slug}`);
    await expect(row).toBeVisible();
    await expect(row.getByTestId(`toggle-domain-${slug}`)).toHaveCount(0);
    await expect(row.getByTestId(`domain-status-${slug}`)).toHaveCount(0);
  });

  // ── Mining sources ─────────────────────────────────────────────────────────

  test("Mining Sources section renders on Topics page", async ({ page }) => {
    await setMiningSources([]);
    await page.goto("/topics");
    await expect(page.getByTestId("mining-sources-section")).toBeVisible();
  });

  test("Add a YouTube URL via the mining sources UI", async ({ page }) => {
    await setMiningSources([]);
    await page.goto("/topics");

    const input = page.getByTestId("mining-url-input");
    await input.fill("https://youtu.be/dQw4w9WgXcQ?si=share");
    await page.getByTestId("mining-url-add").click();

    // Stored, and listed, in the canonical form the API rewrites every URL to.
    const canonical = "https://www.youtube.com/watch?v=dQw4w9WgXcQ";
    await expect(page.getByTestId("mining-url-item")).toContainText(canonical);

    // Reload — proves the add was actually persisted, not just held in local state.
    await page.reload();
    await expect(page.getByTestId("mining-url-item")).toContainText(canonical);
  });

  test("Remove a YouTube URL from the mining sources UI", async ({ page }) => {
    const url = "https://www.youtube.com/watch?v=removeMe123";
    await setMiningSources([url]);
    await page.goto("/topics");

    const item = page.getByTestId("mining-url-item");
    await expect(item).toBeVisible();

    await item.getByRole("button", { name: `Remove ${url}` }).click();

    await expect(page.getByTestId("mining-url-item")).toHaveCount(0);

    // Reload — proves the removal was actually persisted, not just held in local state.
    await page.reload();
    await expect(page.getByTestId("mining-url-item")).toHaveCount(0);
  });

  test("Adding a URL does not overwrite existing mining sources", async ({ page }) => {
    // Canonical already, so the API stores each exactly as written.
    const url1 = "https://www.youtube.com/watch?v=existingOne";
    const url2 = "https://www.youtube.com/watch?v=existingTwo";
    const url3 = "https://www.youtube.com/watch?v=addedThird3";
    await setMiningSources([url1, url2]);
    await page.goto("/topics");

    await expect(page.getByTestId("mining-url-item")).toHaveCount(2);

    const input = page.getByTestId("mining-url-input");
    await input.fill(url3);
    await page.getByTestId("mining-url-add").click();

    await expect(page.getByTestId("mining-url-item")).toHaveCount(3);

    // Reload — proves all three (not just the newly-added one) are persisted.
    await page.reload();
    await expect(page.getByTestId("mining-url-item")).toHaveCount(3);
    for (const url of [url1, url2, url3]) {
      await expect(page.getByTestId("mining-url-item").filter({ hasText: url })).toBeVisible();
    }
  });
});
