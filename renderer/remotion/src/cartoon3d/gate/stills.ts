// ONE way to render the gates' stills, shared by the part gate and the beat gate: the stills server when one is up
// (cartoon-tools/stills-server.mjs, ~3 s a still), else the Remotion Node API with the project bundled ONCE and ONE browser
// for every still of the run. Before this each still was its own `npx remotion still` (a Chrome boot and a bundle
// each, ~25 s), which is what made a gate run slow and what a container without the CLI on PATH could not do.
//
// Env: GATE_GL, the flags the spike's scripts pass to `remotion still` (default "--gl=swangle", the no-GPU renderer;
// the host GPU recipe is "--gl=angle-egl --chrome-mode=chrome-for-testing --enable-multiprocess-on-linux");
// CARTOON_BROWSER, a Chromium executable to use instead of Remotion's downloaded one (the container's
// /usr/bin/chromium); STILLS_SERVER, the server's URL; CARTOON_PUBLIC_DIR, the directory a local render serves as
// /public/ (the shared jobs volume in the MCP container; default the project's public/).
import { bundle } from "@remotion/bundler";
import { makeCancelSignal, openBrowser, renderFrames, renderStill, selectComposition } from "@remotion/renderer";
import { spawnSync } from "node:child_process";
import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";
// @ts-expect-error a plain .mjs module beside the stills server, bundled into the command lines by esbuild
import { syncMergedPublic } from "../../../cartoon-tools/merged-public.mjs";
// @ts-expect-error a plain .mjs module shared with the stills server
import { drawPlayed, drawStrip } from "../../../cartoon-tools/strip.mjs";
// @ts-expect-error a plain .mjs module shared with the Node scripts
import { overrideFromEnv } from "../../../webpack-override.mjs";

// The external style a still's video is drawn in (TMDEV-252), "" for a built-in style: the server and
// the bundle here compile that one package only.
const externalStyle = () => process.env.TUBEMATIC_EXTERNAL_STYLE || "";
// The video the stills are of: the bundle compiles its generated scenes only.
const renderVideo = () => process.env.TUBEMATIC_RENDER_VIDEO || "";

export interface StillJob {
  composition: string;
  props: unknown;
  frame: number;
  out: string;
}

const flagsOf = () => {
  const flags = (process.env.GATE_GL ?? "--gl=swangle").split(/\s+/).filter(Boolean);
  const val = (k: string) => flags.find((f) => f.startsWith(`${k}=`))?.slice(k.length + 1);
  return {
    gl: (val("--gl") ?? "swangle") as "swangle" | "angle" | "angle-egl" | "egl" | "swiftshader" | "vulkan",
    chromeMode: (val("--chrome-mode") ?? "headless-shell") as "headless-shell" | "chrome-for-testing",
    multi: flags.includes("--enable-multiprocess-on-linux"),
    browserExecutable: process.env.CARTOON_BROWSER ?? null,
  };
};

/** the stills server (STILLS_SERVER, in production the render worker's, on the GPU), when it answers; false when
 *  there is none, and the stills render here on whatever GATE_GL names (software GL by default) */
const viaServer = (jobs: StillJob[], scale: number, played: boolean): boolean => {
  const server = process.env.STILLS_SERVER;
  if (!server) return false;
  const curl = (route: string, body?: string) =>
    spawnSync("curl", ["-s", "--max-time", "600", ...(body ? ["-X", "POST", "-H", "content-type: application/json", "-d", body] : []), `${server}${route}`], { encoding: "utf8" });
  const h = curl("/health");
  if (h.status !== 0 || !/"ok":true/.test(h.stdout)) return false;
  // no rebundle: the server serves its public directory live (a symlink), so a video's job files are seen
  // as they are written, and the project source does not change while an install runs
  for (const j of jobs) {
    fs.mkdirSync(path.dirname(j.out), { recursive: true });
    const r = curl("/still", JSON.stringify({ composition: j.composition, props: j.props, frame: j.frame, out: j.out, scale, played,
      externalStyle: externalStyle(), renderVideo: renderVideo() }));
    // a server that could not bundle or open its browser cannot draw: render every still here instead
    if (/"startFailed":true/.test(r.stdout)) return false;
    // no answer at all, and no server any more (it died mid-request, say while bundling): the same
    if (r.status !== 0 || !r.stdout) {
      const again = curl("/health");
      if (again.status !== 0 || !/"ok":true/.test(again.stdout)) return false;
    }
    if (r.status !== 0 || !/"ok":true/.test(r.stdout) || !fs.existsSync(j.out)) throw new Error(`stills server failed for ${j.out}: ${(r.stdout || r.stderr).slice(0, 300)}`);
  }
  return true;
};

interface Bench {
  serveUrl: string;
  puppeteerInstance: Awaited<ReturnType<typeof openBrowser>>;
  chromiumOptions: { gl: ReturnType<typeof flagsOf>["gl"]; enableMultiProcessOnLinux: boolean };
  chromeMode: "headless-shell" | "chrome-for-testing";
  browserExecutable: string | null;
  logLevel: "error";
  timeoutInMilliseconds: number;
}

/** bundles the project once and opens one browser on this machine for `work`, and cleans both up after it */
const onThisMachine = async (root: string, work: (bench: Bench) => Promise<void>): Promise<void> => {
  const { gl, chromeMode, multi, browserExecutable } = flagsOf();
  const chromiumOptions = { gl, enableMultiProcessOnLinux: multi };
  const outDir = fs.mkdtempSync(path.join(os.tmpdir(), "cartoon-stills-bundle-"));
  let mergedDir: string | null = null;
  let browser: Awaited<ReturnType<typeof openBrowser>> | null = null;
  try {
    // remotion.config.ts does not apply to the Node API: the Tailwind override and the public dir are passed here
    // CARTOON_PUBLIC_DIR: the directory served as /public/ (the MCP container passes the shared jobs
    // volume, so a video's files are /public/<vid>/... with nothing staged); default the project's own
    // The jobs volume alone has no fonts or watermark, so it is served merged with the project's public/ (as the
    // stills server does, cartoon-tools/merged-public.mjs).
    let publicDir = path.join(root, "public");
    if (process.env.CARTOON_PUBLIC_DIR) {
      mergedDir = fs.mkdtempSync(path.join(os.tmpdir(), "cartoon-stills-public-"));
      publicDir = mergedDir;
      syncMergedPublic(publicDir, process.env.CARTOON_PUBLIC_DIR, path.join(root, "public"));
    }
    const serveUrl = await bundle({
      entryPoint: path.join(root, "src/index.ts"), outDir, publicDir,
      webpackOverride: overrideFromEnv(), symlinkPublicDir: true, onProgress: () => {},
    });
    browser = await openBrowser("chrome", { chromiumOptions, chromeMode, browserExecutable, logLevel: "error" });
    // 120 s, not Remotion's 30 s: on software GL (the MCP container has no GPU) the composition's
    // first frame, with the post stack and the fonts and audio it waits for, has exceeded 30 s.
    await work({ serveUrl, puppeteerInstance: browser, chromiumOptions, chromeMode, browserExecutable, logLevel: "error", timeoutInMilliseconds: 120_000 });
  } finally {
    try { await browser?.close({ silent: true }); } catch { /* already gone */ }
    fs.rmSync(outDir, { recursive: true, force: true });
    if (mergedDir) fs.rmSync(mergedDir, { recursive: true, force: true });
  }
};

/** renders every job; throws on the first failure. `played` draws each frame after the frame before it, on the same
 *  page, as the finished video shows it (cartoon-tools/strip.mjs::drawPlayed); a stills server older than that draws
 *  the frame alone. */
export const renderStills = async (root: string, jobs: StillJob[], scale = 0.5, played = false): Promise<void> => {
  if (!jobs.length) return;
  if (viaServer(jobs, scale, played)) return;
  await onThisMachine(root, async (bench) => {
    // one selectComposition per distinct (composition, props)
    const groups = new Map<string, StillJob[]>();
    for (const j of jobs) {
      const k = `${j.composition}\n${JSON.stringify(j.props)}`;
      if (!groups.has(k)) groups.set(k, []);
      groups.get(k)!.push(j);
    }
    for (const g of groups.values()) {
      const common = { ...bench, inputProps: g[0].props as Record<string, unknown> };
      const composition = await selectComposition({ ...common, id: g[0].composition });
      for (const j of g) {
        fs.mkdirSync(path.dirname(j.out), { recursive: true });
        if (played) fs.writeFileSync(j.out, await drawPlayed({ renderFrames }, bench, { composition, props: common.inputProps, frame: j.frame, scale }));
        else await renderStill({ ...common, composition, output: j.out, frame: j.frame, scale, imageFormat: "png" });
        if (!fs.existsSync(j.out)) throw new Error(`no still written for ${j.out}`);
      }
    }
  });
};

/** A strip: every `every`-th frame of a composition, small, in one pass of one page. It is far cheaper than as many
 *  stills, each of which loads the page again. The stillness check (mcp/stillness.py) measures the pictures. */
export interface StripJob {
  composition: string;
  props: Record<string, unknown>;
  every: number;
  /** pictures go to <outDir>/00000.png, 00001.png, ... in time order; the folder is new and empty */
  outDir: string;
  scale: number;
  /** milliseconds after which the drawing is given up */
  budgetMs: number;
  /** frames of the strip to draw once more, each on a page that has drawn nothing before, into <outDir>/alone/ */
  alone?: number[];
}

/** the strip from the stills server: how many pictures it drew, or null when there is no server, it cannot draw or it is
 *  older than /strip, and the strip is drawn here */
const stripViaServer = (job: StripJob): number | null => {
  const server = process.env.STILLS_SERVER;
  if (!server) return null;
  const r = spawnSync("curl", ["-s", "--max-time", String(Math.ceil(job.budgetMs / 1000) + 60), "-X", "POST", "-H", "content-type: application/json",
    "-d", JSON.stringify({ ...job, externalStyle: externalStyle(), renderVideo: renderVideo() }), `${server}/strip`], { encoding: "utf8" });
  // no server there, one that could not start, or one from before /strip
  if (r.status === 7 || r.status === 6 || /"startFailed":true|"unknown route"/.test(r.stdout)) return null;
  const drawn = /"ok":true/.test(r.stdout) ? Number(JSON.parse(r.stdout).drawn) : 0;
  if (!drawn) throw new Error(`stills server failed for the strip: ${(r.stdout || r.stderr || `curl exit ${r.status}`).slice(0, 300)}`);
  return drawn;
};

/** draws the strip and answers how many pictures it has; throws when it cannot, or not within its budget */
export const renderStrip = async (root: string, job: StripJob): Promise<number> => {
  const served = stripViaServer(job);
  if (served !== null) return served;
  let drawn = 0;
  await onThisMachine(root, async (bench) => {
    drawn = await drawStrip({ renderFrames, renderStill, selectComposition, makeCancelSignal }, bench, job);
  });
  return drawn;
};
