#!/usr/bin/env node
//
// Isometric Infographic: rewrite the two files the Python side reads from the
// renderer's own code, so they cannot drift by hand:
//
//   tubematic_core/style_packs/isometric_infographic.json   its `extra` block
//       (the prop library, the colours, the area kinds, which props open or
//       separate, the solids)
//   mcp/tests/fixtures/isometric_infographic_contract.json  the constants and
//       the cases contract.ts, stage.ts, story.ts and director.ts work out
//
//   node isometric-tools/sync-contract.mjs          (from renderer/remotion)

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const REMOTION = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const REPO = path.resolve(REMOTION, "../..");
const ISO = "./src/scenes/installed/isometric";
const require = createRequire(import.meta.url);
const esbuild = require("esbuild");

const entry = `
import { AREA_KINDS, COLOR_NAMES, DECOR, GEOMETRY, LIMITS, MOVERS, PROP_NAMES, ROOMS, SOLIDS, STACKS, TIMING, eventFrames, grouped } from "${ISO}/contract";
import { planBoard, viewAt } from "${ISO}/director";
import { readoutAt } from "${ISO}/stage";
import { changeFrames, hiddenAt, namedProps, quietSpans } from "${ISO}/story";
import { PROPS, footprint } from "${ISO}/kit";

const extra = {
  props: [...PROP_NAMES], colors: [...COLOR_NAMES], areas: [...AREA_KINDS], rooms: [...ROOMS], stacks: [...STACKS],
  movers: [...MOVERS], solids: [...SOLIDS],
  decor: [...DECOR],
  footprints: Object.fromEntries(Object.entries(PROPS).map(([k, d]) => [k, footprint(d.solids)])),
  heights: Object.fromEntries(Object.entries(PROPS).map(([k, d]) => [k, d.height])),
};
const data = {
  title: "TRIP",
  readout: { label: "HOURS", unit: "h", steps: [{ value: 0, at: 10 }, { value: 24, at: 100 }, { value: 36, at: 400, red: true }] },
  legend: { at: 420, items: [{ color: "red", label: "PARCEL" }] },
  boards: [
    { start: 0, areas: [], props: [{ id: "a", what: "house", at: [2, 2] }, { id: "b", what: "factory", at: [7, 7], enter: 50 }],
      routes: [{ id: "r", points: [[2, 2], [7, 7]], color: "red", at: 60 }], movers: [{ route: "r", what: "truck", at: 70 }],
      pins: [{ on: "b", label: "DEPOT", at: 80 }], camera: [{ at: 120, focus: "b", zoom: 1.6 }, { at: 200 }],
      lifts: [{ prop: "b", at: 220 }] },
    { start: 300, areas: [], props: [{ id: "h", what: "house", at: [5, 5] }], camera: [{ at: 360, focus: "h", zoom: 2 }] },
  ],
};
const total = 500;
// What counts as a change a viewer sees: a tree, a prop nothing names, one landing behind a tower, a camera move
// to the view the config already asked for, a readout step that changes nothing and a lift given twice do not.
const story = {
  title: "TRIP",
  readout: { label: "HOURS", unit: "h", steps: [{ value: 0, at: 10 }, { value: 0, at: 310 }, { value: 0, at: 320, red: true }] },
  boards: [{
    start: 0, areas: [],
    props: [{ id: "tower", what: "office", at: [2.6, 3.4] }, { id: "laptop", what: "laptop", at: [1, 2.2], enter: 60 },
      { id: "oak", what: "tree", at: [6, 9], enter: 70 }, { id: "extra", what: "car", at: [9, 9], enter: 80 },
      { id: "depot", what: "factory", at: [7, 7], enter: 90 }, { id: "end", what: "house", at: [9, 4], enter: 100 },
      { id: "kiosk", what: "kiosk", at: [5, 8.6], scale: 1.2, enter: 110 }],
    routes: [{ id: "r", points: [[7, 6], [8, 4]], color: "red", at: 120 }], movers: [{ route: "r", what: "truck", at: 130 }],
    pins: [{ on: "tower", label: "TOWER", at: 0 }, { on: "laptop", label: "LAPTOP", at: 150 }],
    camera: [{ at: 160, zoom: 1 }, { at: 170, focus: "depot", zoom: 1.5 }, { at: 180, focus: "depot", zoom: 1.6 }, { at: 190, focus: "depot" }, { at: 200, zoom: 1 }],
    lifts: [{ prop: "tower", at: 210 }, { prop: "tower", at: 220 }, { prop: "laptop", at: 230 }, { prop: "kiosk", at: 240 }],
  }],
  customProps: [{ id: "kiosk", main: "teal", height: 0.9, solids: [{ s: "box", x: 0, y: 0, w: 0.5, d: 0.5, h: 0.6, c: "main" }] }],
};
const fixture = {
  _about: "Shared by renderer/remotion/src/scenes/installed/isometric/isometric.test.ts and mcp/tests/test_isometric_infographic.py: the constants both sides use, and cases worked out by the renderer's own contract.ts, stage.ts, story.ts and director.ts. Written by renderer/remotion/isometric-tools/sync-contract.mjs; never edit it by hand.",
  constants: { LIMITS, TIMING, GEOMETRY },
  data, total,
  event_frames: data.boards.map((b) => eventFrames(b)),
  quiet_spans: quietSpans(data, total),
  story: {
    data: story,
    named: [...namedProps(story, story.boards[0])].sort(),
    hidden: story.boards[0].props.map((p) => ({ id: p.id, hidden: hiddenAt(story, story.boards[0], p, 200) })),
    changes: changeFrames(story, story.boards[0]),
    quiet_spans: quietSpans(story, total),
  },
  readout_at: [0, 10, 100, 109, 118, 400, 418].map((f) => ({ frame: f, ...readoutAt(data, f) })),
  view_at: [0, 120, 132, 144, 200, 230].map((f) => ({ frame: f, ...viewAt(planBoard(data, 0, total), f) })),
  grouped: [0, 36, 1234, 999999].map((n) => ({ n, text: grouped(n) })),
  footprint: [
    [{ s: "box", x: 0.2, y: -0.1, w: 0.6, d: 0.4, h: 1 }],
    [{ s: "cyl", x: -0.3, y: 0.3, r: 0.25, h: 1 }, { s: "gable", x: 0, y: 0, w: 0.5, d: 0.9, h: 0.3 }],
  ].map((solids) => ({ solids, half: footprint(solids) })),
};
globalThis.__out = { extra, fixture };
`;

const built = await esbuild.build({
  stdin: { contents: entry, resolveDir: REMOTION, loader: "ts" },
  bundle: true, platform: "node", format: "cjs", jsx: "automatic", write: false, logLevel: "error",
});
new Function("require", "module", "exports", built.outputFiles[0].text)(require, { exports: {} }, {});
const { extra, fixture } = globalThis.__out;

const packPath = path.join(REPO, "tubematic_core/style_packs/isometric_infographic.json");
const pack = JSON.parse(fs.readFileSync(packPath, "utf8"));
pack.extra = JSON.parse(JSON.stringify(extra));
fs.writeFileSync(packPath, JSON.stringify(pack, null, 2) + "\n");
const fixturePath = path.join(REPO, "mcp/tests/fixtures/isometric_infographic_contract.json");
fs.writeFileSync(fixturePath, JSON.stringify(fixture, null, 2) + "\n");
process.stdout.write(`wrote ${path.relative(REPO, packPath)} (${extra.props.length} props) and ${path.relative(REPO, fixturePath)}\n`);
