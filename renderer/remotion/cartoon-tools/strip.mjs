// Draws a strip (every nth frame of a composition, small) for the stillness check. One code path for the stills server's
// /strip and for the command line on a machine without a server (src/cartoon3d/gate/stills.ts). The Remotion functions
// are passed in, because the command line's bundle and the server load the package from different places.
import fs from "node:fs";
import path from "node:path";

export const stripFile = (outDir, index) => path.join(outDir, `${String(index).padStart(5, "0")}.png`);

/** draws the strip into `outDir` and answers how many pictures it has. One page walks through the video, so a frame costs
 *  a seek and a screenshot. A picture is written only as a new file, never over or through one that is there. */
export const drawStrip = async ({ renderFrames, selectComposition, makeCancelSignal }, bench, { composition: id, props, every, outDir, scale, budgetMs }) => {
  const until = Date.now() + budgetMs;
  const composition = await selectComposition({ ...bench, inputProps: props, id });
  fs.mkdirSync(outDir, { recursive: true });
  const { cancelSignal, cancel } = makeCancelSignal();
  const timer = setTimeout(cancel, Math.max(1, until - Date.now()));
  let drawn = 0;
  try {
    await renderFrames({
      ...bench, composition, inputProps: props, everyNthFrame: every, scale, imageFormat: "png", muted: true, concurrency: 1,
      outputDir: null, cancelSignal, onStart: () => {}, onFrameUpdate: () => {},
      onFrameBuffer: (buffer, frame) => {
        fs.writeFileSync(stripFile(outDir, Math.floor(frame / every)), buffer, { flag: "wx" });
        drawn += 1;
      },
    });
  } catch (e) {
    if (Date.now() >= until) throw new Error(`the strip was not drawn within ${Math.round(budgetMs / 1000)} s (${drawn} pictures were)`);
    throw e;
  } finally {
    clearTimeout(timer);
  }
  return drawn;
};
