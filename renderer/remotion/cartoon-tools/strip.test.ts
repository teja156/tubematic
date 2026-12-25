import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
// @ts-expect-error a plain .mjs module shared by the stills server and the command line
import { drawStrip } from "./strip.mjs";

const root = fs.mkdtempSync(path.join(os.tmpdir(), "strip-"));
afterEach(() => fs.rmSync(root, { recursive: true, force: true }));

type Asked = { everyNthFrame: number; scale: number; outputDir: null; onFrameBuffer: (b: Buffer, f: number) => void };

/** Remotion's functions, drawing `total` frames; `never` is a render that only its cancel signal ends */
const remotion = (total: number, { never = false } = {}) => {
  const asked: Asked[] = [];
  let cancelled: () => void = () => {};
  return {
    asked,
    makeCancelSignal: () => ({ cancelSignal: () => {}, cancel: () => cancelled() }),
    selectComposition: async () => ({ id: "Composition", durationInFrames: total }),
    renderFrames: async (o: Asked) => {
      asked.push(o);
      for (let f = 0; f < total; f += o.everyNthFrame) o.onFrameBuffer(Buffer.from(`f${f}`), f);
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

  it("gives up when its budget is spent", async () => {
    await expect(drawStrip(remotion(35, { never: true }), {}, job(path.join(root, "c"), 30))).rejects.toThrow(/not drawn within/);
  });
});
