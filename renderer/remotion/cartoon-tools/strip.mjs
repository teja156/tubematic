// Draws a strip (every nth frame of a composition, small) for the stillness check, and a single frame as the video plays
// it. One code path for the stills server and for the command line on a machine without a server
// (src/cartoon3d/gate/stills.ts). The Remotion functions are passed in, because the command line's bundle and the server
// load the package from different places.
import fs from "node:fs";
import path from "node:path";

export const stripFile = (outDir, index) => path.join(outDir, `${String(index).padStart(5, "0")}.png`);
/** where the pictures drawn alone go: <outDir>/alone/, under the number of the strip picture each one repeats */
export const ALONE_DIR = "alone";

/** draws the strip into `outDir` and answers how many pictures it has. One page walks through the video, so a frame costs
 *  a seek and a screenshot. A picture is written only as a new file, never over or through one that is there.
 *
 *  `alone` lists frames of the strip to draw a second time, each on a page of its own that has drawn nothing before, into
 *  <outDir>/alone/. A scene must draw a frame from its number alone, so the two pictures of a frame are the same; where
 *  they differ, the scene carries something over from the frames before, and the finished video (played like the strip)
 *  will not show what a still (drawn alone) showed. They are drawn in what is left of the budget, and the ones it does
 *  not reach are left out: the strip itself never fails for them. */
export const drawStrip = async ({ renderFrames, renderStill, selectComposition, makeCancelSignal }, bench, { composition: id, props, every, outDir, scale, budgetMs, alone = [] }) => {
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
  const again = renderStill ? alone.filter((f) => f % every === 0 && f < composition.durationInFrames) : [];
  if (again.length) fs.mkdirSync(path.join(outDir, ALONE_DIR));
  for (const frame of again) {
    if (Date.now() >= until) break;
    const { buffer } = await renderStill({ ...bench, composition, inputProps: props, frame, scale, imageFormat: "png", output: null });
    fs.writeFileSync(stripFile(path.join(outDir, ALONE_DIR), frame / every), buffer, { flag: "wx" });
  }
  return drawn;
};

/** One frame as the finished video shows it: drawn after the frame before it, on the same page. A still drawn alone is
 *  the first thing its page draws, and a scene that loses something when it is drawn a second time (a mesh built anew
 *  whose places were set once) looks right in it and wrong in the video. Answers the PNG. */
export const drawPlayed = async ({ renderFrames }, bench, { composition, props, frame, scale, onBrowserLog }) => {
  let picture = null;
  await renderFrames({
    ...bench, composition, inputProps: props, frameRange: [Math.max(0, frame - 1), frame], scale, imageFormat: "png", muted: true,
    concurrency: 1, outputDir: null, onStart: () => {}, onFrameUpdate: () => {}, ...(onBrowserLog ? { onBrowserLog } : {}),
    onFrameBuffer: (buffer, f) => { if (f === frame) picture = buffer; },
  });
  if (!picture) throw new Error(`frame ${frame} was not drawn`);
  return picture;
};
