// A STRIP of a staged video: every nth frame of the composition, small, for the stillness check (mcp/stillness.py).
//   node strip.mjs <outdir> <every> <scale> <budget seconds>
// BEAT_PROPS holds the Composition's props. Writes <outdir>/00000.png, 00001.png, ... and prints {"drawn": n}.
import * as path from "node:path";
import { renderStrip } from "./stills";

const [outDir, ...rest] = process.argv.slice(2);
const [every, scale, budget] = rest.map(Number);
if (!outDir || !Number.isInteger(every) || every < 1 || !(scale > 0) || !(budget > 0) || !process.env.BEAT_PROPS) {
  console.error("usage: BEAT_PROPS=<json> strip <outdir> <every> <scale> <budget seconds>");
  process.exit(1);
}
const ROOT = path.resolve(process.env.REMOTION_ROOT ?? process.cwd());
renderStrip(ROOT, { composition: "Composition", props: JSON.parse(process.env.BEAT_PROPS), every, outDir, scale, budgetMs: budget * 1000 })
  .then((drawn) => { console.log(JSON.stringify({ drawn })); })
  .catch((e) => { console.error(String((e as Error).message ?? e)); process.exit(1); });
