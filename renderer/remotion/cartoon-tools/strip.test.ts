import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
// @ts-expect-error a plain .mjs module shared by the stills server and the command line
import { drawPlayed, drawStrip } from "./strip.mjs";

const root = fs.mkdtempSync(path.join(os.tmpdir(), "strip-"));
afterEach(() => fs.rmSync(root, { recursive: true, force: true }));

type Asked = { everyNthFrame?: number; frameRange?: [number, number]; scale: number; outputDir: null; concurrency: number;
  onFrameBuffer: (b: Buffer, f: number) => void };

/** Remotion's functions, drawing `total` frames; `never` is a render that only its cancel signal ends */
const remotion = (total: number, { never = false } = {}) => {
  const asked: Asked[] = [];
  let cancelled: () => void = () => {};
  return {
    asked,
    makeCancelSignal: () => ({ cancelSignal: () => {}, cancel: () => cancelled() }),
    selectComposition: async () => ({ id: "Composition", durationInFrames: total }),
    stills: [] as number[],
    renderStill: async function (this: { stills: number[] }, o: { frame: number; output: null }) {
      this.stills.push(o.frame);
      return { buffer: Buffer.from(`alone${o.frame}`) };
    },
    renderFrames: async (o: Asked) => {
      asked.push(o);
      const [from, to] = o.frameRange ?? [0, total - 1];
      for (let f = from; f <= to; f += o.everyNthFrame ?? 1) o.onFrameBuffer(Buffer.from(`f${f}`), f);
      if (never) await new Promise((_, reject) => { cancelled = () => reject(new Error("cancelled")); });
    },
  };
};
const job = (outDir: string, budgetMs = 60_000) => ({ composition: "Composition", props: {}, every: 10, outDir, scale: 0.2, budgetMs });

describe("drawStrip", () => {
  it("writes every nth frame as numbered pictures in time order and says how many", async () => {
    const r = remotion(35);
    const dir = path.join(root, "a");
    expect(await drawStrip(r, {}, job(dir))).toBe(4);
    expect(fs.readdirSync(dir).sort()).toEqual(["00000.png", "00001.png", "00002.png", "00003.png"]);
    expect(fs.readFileSync(path.join(dir, "00003.png"), "utf8")).toBe("f30");
    expect(r.asked[0].outputDir).toBeNull();
  });

  it("never writes through a link planted under a picture's name", async () => {
    const dir = path.join(root, "b");
    fs.mkdirSync(dir, { recursive: true });
    const target = path.join(root, "timeline.json");
    fs.writeFileSync(target, "kept");
    fs.symlinkSync(target, path.join(dir, "00001.png"));
    await expect(drawStrip(remotion(35), {}, job(dir))).rejects.toThrow(/EEXIST/);
    expect(fs.readFileSync(target, "utf8")).toBe("kept");
  });

  it("draws the frames named in `alone` a second time, each by itself, under the number of the strip's picture", async () => {
    const r = remotion(65);
    const dir = path.join(root, "d");
    // 20 and 60 are pictures of the strip; 25 is not one, and 70 is past the end of the video
    expect(await drawStrip({ ...r, renderStill: r.renderStill.bind(r) }, {}, { ...job(dir), alone: [20, 25, 60, 70] })).toBe(7);
    expect(r.stills).toEqual([20, 60]);
    expect(fs.readdirSync(path.join(dir, "alone")).sort()).toEqual(["00002.png", "00006.png"]);
    expect(fs.readFileSync(path.join(dir, "alone", "00006.png"), "utf8")).toBe("alone60");
    expect(fs.readFileSync(path.join(dir, "00006.png"), "utf8")).toBe("f60");
  });

  it("makes no folder when nothing is drawn alone, and none for a caller that cannot draw stills", async () => {
    const r = remotion(35);
    await drawStrip({ ...r, renderStill: r.renderStill.bind(r) }, {}, job(path.join(root, "e")));
    await drawStrip({ renderFrames: r.renderFrames, selectComposition: r.selectComposition, makeCancelSignal: r.makeCancelSignal }, {},
      { ...job(path.join(root, "f")), alone: [10] });
    expect(fs.existsSync(path.join(root, "e", "alone"))).toBe(false);
    expect(fs.existsSync(path.join(root, "f", "alone"))).toBe(false);
  });

  it("leaves out the frames its budget does not reach, and the strip still stands", async () => {
    const r = remotion(35);
    const slow = async (o: { frame: number }) => { await new Promise((done) => setTimeout(done, 60)); return { buffer: Buffer.from(`alone${o.frame}`) }; };
    const dir = path.join(root, "g");
    expect(await drawStrip({ ...r, renderStill: slow }, {}, { ...job(dir, 50), alone: [10, 20, 30] })).toBe(4);
    expect(fs.readdirSync(path.join(dir, "alone"))).toEqual(["00001.png"]);
  });

  it("gives up when its budget is spent", async () => {
    await expect(drawStrip(remotion(35, { never: true }), {}, job(path.join(root, "c"), 30))).rejects.toThrow(/not drawn within/);
  });
});

describe("drawPlayed", () => {
  it("draws the frame after the frame before it, on one page, and answers the frame asked for", async () => {
    const r = remotion(100);
    const png = await drawPlayed(r, { serveUrl: "x" }, { composition: { id: "Composition" }, props: { a: 1 }, frame: 41, scale: 0.5 });
    expect(png.toString()).toBe("f41");
    expect(r.asked[0]).toMatchObject({ frameRange: [40, 41], concurrency: 1, outputDir: null, scale: 0.5, inputProps: { a: 1 }, serveUrl: "x" });
  });

  it("draws the first frame of the video alone, since nothing comes before it", async () => {
    const r = remotion(100);
    expect((await drawPlayed(r, {}, { composition: {}, props: {}, frame: 0, scale: 0.5 })).toString()).toBe("f0");
    expect(r.asked[0].frameRange).toEqual([0, 0]);
  });
});
