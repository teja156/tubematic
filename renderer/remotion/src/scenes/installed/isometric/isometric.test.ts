// Isometric Infographic's contract, stage and kit: the facts the MCP validator
// and the render rely on. The shared cases are the ones mcp/tests/test_isometric_infographic.py runs.
import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { AREA_KINDS, COLOR_NAMES, DECOR, GEOMETRY, LIMITS, PROP_NAMES, ROOMS, STACKS, TIMING, eventFrames, grouped, type Board, type IsometricData } from "./contract";
import { PROPS, drawSolid, footprint, project, tones } from "./kit";
import { dimOf, liftedAt, moverAt, planBoard, viewAt, viewOf, type Plan } from "./director";
import { groundFloor } from "./draw";
import { pinLayout, pinsAt } from "./pins";
import { FEATHER, WHOLE, cloudAlpha, cloudSway, driftAt, dropAt, effectAt, featherAt, footAt, headAt, projAt, ramp, readoutAt, startOf } from "./stage";
import { changeFrames, hiddenAt, namedProps, quietSpans, travelsOf } from "./story";

const ROOT = path.resolve(__dirname, "../../../../../..");
const CASES = JSON.parse(fs.readFileSync(path.join(ROOT, "mcp/tests/fixtures/isometric_infographic_contract.json"), "utf8"));
const PACK = JSON.parse(fs.readFileSync(path.join(ROOT, "tubematic_core/style_packs/isometric_infographic.json"), "utf8"));

describe("the shared contract", () => {
  it("has the constants and the cases the validator uses", () => {
    expect(CASES.constants).toEqual(JSON.parse(JSON.stringify({ LIMITS, TIMING, GEOMETRY })));
    const data = CASES.data as IsometricData;
    expect(data.boards.map((b) => eventFrames(b))).toEqual(CASES.event_frames);
    expect(quietSpans(data, CASES.total)).toEqual(CASES.quiet_spans);
    for (const c of CASES.readout_at) expect(readoutAt(data, c.frame)).toEqual({ value: c.value, red: c.red, shown: c.shown });
    for (const c of CASES.footprint) expect(footprint(c.solids)).toBe(c.half);
    const plan = planBoard(data, 0, CASES.total);
    for (const c of CASES.view_at) expect(viewAt(plan, c.frame)).toEqual({ x: c.x, y: c.y, zoom: c.zoom });
    for (const c of CASES.grouped) expect(grouped(c.n)).toBe(c.text);
  });

  it("agrees with the validator on what a viewer sees change", () => {
    const { data, named, hidden, changes, quiet_spans } = CASES.story;
    const b = data.boards[0] as Board;
    expect([...namedProps(data, b)].sort()).toEqual(named);
    for (const c of hidden) expect(hiddenAt(data, b, b.props.find((p) => p.id === c.id)!, 200), c.id).toBe(c.hidden);
    expect(changeFrames(data, b)).toEqual(changes);
    expect(quietSpans(data, CASES.total)).toEqual(quiet_spans);
    // a laptop behind a tower, a tree, a car nothing names, a camera move to the view already on, a lift given twice
    for (const f of [60, 70, 80, 160, 180, 220, 230]) expect(changes).not.toContain(f);
  });

  it("lists in the pack exactly what the kit draws", () => {
    expect(PACK.extra.props).toEqual(PROP_NAMES);
    expect(PACK.extra.colors).toEqual(COLOR_NAMES);
    expect(PACK.extra.areas).toEqual(AREA_KINDS);
    expect(PACK.extra.rooms).toEqual(ROOMS);
    expect(PACK.extra.stacks).toEqual(STACKS);
    expect(PACK.extra.decor).toEqual(DECOR);
    for (const p of PROP_NAMES) expect(PACK.extra.heights[p]).toBe(PROPS[p].height);
  });
});

describe("the kit and the stage", () => {
  it("projects true isometric and shades three tones from one colour", () => {
    const pr = { k: 60, cx: 540, cy: 650 };
    expect(project(pr, 0, 0)).toEqual([540, 650]);
    const [x, y] = project(pr, 1, 0);
    expect(y - 650).toBeCloseTo(30);
    expect(x - 540).toBeCloseTo(60 * Math.cos(Math.PI / 6));
    const t = tones("#CF5140");
    expect(t.left).toBe("#CF5140");
    expect(t.top).not.toBe(t.right);
  });

  it("shades a custom solid coloured with a palette name", () => {
    const fills: string[] = [];
    const ctx = new Proxy({}, {
      get: (_t, k) => (k === "fillStyle" ? "" : () => undefined),
      set: (_t, k, v) => { if (k === "fillStyle") fills.push(String(v)); return true; },
    }) as unknown as CanvasRenderingContext2D;
    const look = { main: "#CF5140", accent: "#3E4A5C", fade: 0, spread: 0 };
    drawSolid(ctx, { k: 60, cx: 540, cy: 650 }, { s: "box", x: 0, y: 0, w: 0.5, d: 0.5, h: 0.5, c: "gold" }, 1, 1, 0, 1, look);
    expect(fills.length).toBeGreaterThan(0);
    for (const f of fills) expect(f).toMatch(/^#[0-9a-f]{6}$/i);
  });

  it("keeps the whole board in view at zoom 1 and every prop's solids on its footprint", () => {
    expect(projAt(WHOLE)).toEqual({ k: GEOMETRY.k, cx: GEOMETRY.cx, cy: GEOMETRY.cy });
    for (const [name, p] of Object.entries(PROPS)) {
      expect(p.solids.length, name).toBeGreaterThan(0);
      for (const s of p.solids) expect(Math.abs(s.x) <= 0.8 && Math.abs(s.y) <= 0.8, name).toBe(true);
    }
    expect(PROP_NAMES.length).toBeGreaterThanOrEqual(40);
  });

  it("drops a prop in from above with a squash, and leaves one with no enter alone", () => {
    expect(dropAt({ id: "a", what: "house", at: [1, 1] }, 0)).toEqual({ lift: 0, squash: 0, visible: true });
    const p = { id: "a", what: "house", at: [1, 1] as [number, number], enter: 50 };
    expect(dropAt(p, 50 - TIMING.drop - 1).visible).toBe(false);
    expect(dropAt(p, 50 - TIMING.drop).lift).toBeGreaterThan(2);
    expect(dropAt(p, 50).lift).toBe(0);
    expect(dropAt(p, 51).squash).not.toBe(0);
  });
});

describe("the opening frame", () => {
  // Frame 0 is judged against the first sentence. What starts changing there has drawn nothing yet, so a
  // pin, a lift, a cutaway, an explode or a route given frame 0 is drawn finished on the first frame.
  it("shows what is given frame 0 finished, and builds everything later from nothing", () => {
    for (const frames of [TIMING.pin, TIMING.draw, TIMING.lift, TIMING.cut]) {
      expect(ramp(0, startOf(0, frames), frames)).toBe(1);
      expect(ramp(40, startOf(40, frames), frames)).toBe(0);
      expect(ramp(40 + frames, startOf(40, frames), frames)).toBe(1);
    }
    expect(effectAt([{ prop: "a", at: 0 }], "a", 0, TIMING.lift)).toBe(1);
    expect(effectAt([{ prop: "a", at: 30 }], "a", 30, TIMING.lift)).toBe(0);
    const data = { title: "T", boards: [{ start: 0, areas: [], props: [{ id: "a", what: "house", at: [5, 5] }], lifts: [{ prop: "a", at: 0 }] }] } as unknown as IsometricData;
    const lifted = liftedAt(planBoard(data, 0, 300), 0);
    expect(lifted.get("a")).toBe(1);
    expect(dimOf(lifted, "b")).toBe(1);
    expect(dimOf(lifted, "a")).toBe(0);
  });
});

/**
 * A payment's trip, as a finished video's config had it: pins, routes, movers, lifts, a cutaway, trees that drop on
 * words, and not one camera move.
 */
const PAYMENT: IsometricData = {
  title: "Tap to beep",
  readout: { label: "Seconds", unit: "s", cubes: { per: 1, color: "red" }, steps: [{ value: 0, at: 0 }, { value: 2, at: 1361, red: true }] },
  legend: { at: 1368, items: [{ color: "red", label: "Request" }] },
  boards: [{
    start: 0, areas: [{ kind: "land", rect: [0, 0, 10, 10] }],
    props: [
      { id: "shop", what: "shop", at: [0.6, 6.8] }, { id: "bank1", what: "bank", at: [3.6, 5.4] },
      { id: "net", what: "data_centre", at: [7.9, 2.5], enter: 490 }, { id: "bank2", what: "bank", at: [8.9, 6.1], enter: 638 },
      { id: "tree1", what: "tree", at: [9.2, 1], enter: 180 }, { id: "tree2", what: "tree", at: [1.2, 2.4], enter: 432 },
    ],
    routes: [
      { id: "leg1", points: [[1.4, 6.8], [3.6, 6.8], [3.6, 6]], color: "red", at: 96 },
      { id: "leg2", points: [[4.3, 5.4], [5.9, 5.4], [5.9, 3.4], [7.9, 3.4], [7.9, 6.1], [8.2, 6.1]], color: "red", at: 490 },
      { id: "leg3", points: [[8.2, 6.3], [8.05, 3.6], [6.05, 3.6], [6.05, 5.6], [4.4, 5.6], [4.4, 7.1], [1.4, 7.1]], color: "green", at: 1154 },
    ],
    movers: [{ route: "leg1", what: "cube", color: "red", at: 114 }, { route: "leg2", what: "cube", color: "red", at: 569 }, { route: "leg3", what: "cube", color: "green", at: 1174 }],
    pins: [
      { on: "shop", label: "Shop", at: 0, side: "right" }, { on: "bank1", label: "Bank", value: "1", at: 260, side: "right" },
      { on: "net", label: "Network", value: "2", at: 538, side: "right" }, { on: "bank2", label: "Your bank", value: "3", at: 796, side: "right" },
    ],
    lifts: [{ prop: "bank1", at: 331 }, { prop: "bank2", at: 905 }],
    cutaways: [{ prop: "bank2", at: 991, inside: ["server_rack", "coin"] }],
  }],
};
const TOTAL = 1411;
const propOf = (d: IsometricData, id: string) => d.boards[0].props.find((p) => p.id === id)!;
/** Where a prop's middle is on screen in a view, and how wide it is drawn. */
const onScreen = (plan: Plan, id: string, frame: number) => {
  const v = viewAt(plan, frame), pr = projAt(v);
  const p = plan.board.props.find((q) => q.id === id)!;
  const def = PROPS[p.what];
  const [x, y] = project(pr, p.at[0], p.at[1], def.height / 2);
  return { x, y, width: 4 * footprint(def.solids) * Math.cos(Math.PI / 6) * pr.k };
};
const inBand = (o: { x: number; y: number }) => o.x > 150 && o.x < 930 && o.y > GEOMETRY.bandTop + 60 && o.y < GEOMETRY.bandBottom;

describe("the camera on a config that never moves it", () => {
  const plan = planBoard(PAYMENT, 0, TOTAL);

  it("opens on the whole board and is on its way within the first two seconds", () => {
    expect(viewAt(plan, 0)).toEqual(WHOLE);
    expect(viewAt(plan, 60).zoom).toBeGreaterThan(1.5);
  });

  it("is at each thing as it happens, at a size a phone shows", () => {
    for (const [id, frame] of [["bank1", 278], ["bank1", 345], ["net", 505], ["net", 556], ["bank2", 925], ["bank2", 1010]] as const) {
      const o = onScreen(plan, id, frame);
      expect(inBand(o), `${id} at ${frame}: ${JSON.stringify(o)}`).toBe(true);
      expect(o.width, `${id} at ${frame}`).toBeGreaterThan(200);
    }
    // closer still for what is inside a building
    expect(viewAt(plan, 1010).zoom).toBeGreaterThan(viewAt(plan, 925).zoom + 0.2);
  });

  it("travels with a mover along its route, from its start to its end", () => {
    plan.travels.forEach((t, i) => {
      expect(t!.end - t!.at).toBeGreaterThanOrEqual(TIMING.move);
      for (let f = t!.at + 12; f <= t!.end - 20; f += 4) {
        const [x, y] = project(projAt(viewAt(plan, f)), ...moverAt(t!, f));
        expect(inBand({ x, y }), `mover ${i} at ${f}: ${x}, ${y}`).toBe(true);
      }
    });
  });

  it("draws back to the whole board for the ending", () => {
    expect(viewAt(plan, 1395)).toEqual(WHOLE);
  });

  it("never goes to a tree, and never stays on one picture for four seconds", () => {
    expect(plan.shots.map((s) => s.subject)).not.toContain("tree1");
    let from = 0;
    for (let f = 1; f < TOTAL; f++) {
      const a = viewAt(plan, from), b = viewAt(plan, f);
      const moved = Math.hypot(a.x - b.x, a.y - b.y) * GEOMETRY.k * b.zoom + Math.abs(Math.log(a.zoom / b.zoom)) * 500;
      if (moved > 40) from = f;
      expect(f - from, `still from ${from}`).toBeLessThan(LIMITS.maxStillSeconds * 30);
    }
  });

  it("glides: no jump between two frames, whatever interrupts it", () => {
    for (let f = 1; f < TOTAL; f++) {
      const a = viewAt(plan, f - 1), b = viewAt(plan, f);
      expect(Math.hypot(a.x - b.x, a.y - b.y) * GEOMETRY.k * a.zoom, `frame ${f}`).toBeLessThan(75);
      expect(Math.abs(Math.log(a.zoom / b.zoom)), `frame ${f}`).toBeLessThan(0.08);
    }
  });

  it("sets a lifted building down, and brings the rest back, once it has gone on", () => {
    expect(dimOf(liftedAt(plan, 360), null)).toBe(1);
    expect(dimOf(liftedAt(plan, 480), null)).toBe(0);
    expect(dimOf(liftedAt(plan, TOTAL - 1), null)).toBe(0);
  });

  it("moves one thing on: it leaves where it stopped when its next leg starts", () => {
    expect(plan.travels[0]!.gone).toBe(569);
    expect(plan.travels[2]!.gone).toBe(Infinity);
  });

  it("is one truck through a wide building, and there when its next leg starts early", () => {
    const b = { start: 0, areas: [], props: [{ id: "a", what: "house", at: [1, 5] }, { id: "w", what: "warehouse", at: [5, 5] }, { id: "z", what: "house", at: [9, 5] }],
      routes: [{ id: "in", points: [[1, 5], [5, 5]], color: "red", at: 60 }, { id: "out", points: [[5, 5], [9, 5]], color: "red", at: 80 }],
      movers: [{ route: "in", what: "truck", at: 70 }, { route: "out", what: "truck", at: 90 }] } as unknown as Board;
    const [first, second] = travelsOf({ title: "t", boards: [b] } as IsometricData, b, 400);
    expect(Math.hypot(second!.pts[0][0] - first!.pts[first!.pts.length - 1][0], 0)).toBeGreaterThan(1.5);   // opposite walls
    expect(first!.gone).toBe(90);
    expect(first!.end).toBe(90);
    b.movers![1].at = 75;
    expect(travelsOf({ title: "t", boards: [b] } as IsometricData, b, 400)[0]!.end).toBe(70 + TIMING.move / 2);
  });

  it("stops a mover at the walls of the place it goes to, not inside them", () => {
    const d = { title: "T", boards: [{ start: 0, areas: [], props: [{ id: "a", what: "house", at: [2, 2] }, { id: "b", what: "warehouse", at: [8, 5] }],
      routes: [{ id: "r", points: [[2, 2], [8, 2], [8, 5]], color: "red", at: 20 }], movers: [{ route: "r", what: "cube", at: 40 }, { route: "r", what: "cube", color: "gold", at: 200, back: true }] }] } as unknown as IsometricData;
    const [there, back] = planBoard(d, 0, 600).travels;
    expect(there!.to).toBe("b");
    expect(back!.to).toBe("a");
    expect(5 - moverAt(there!, there!.end)[1]).toBeGreaterThan(0.7);
    expect(moverAt(there!, there!.at)[0] - 2).toBeGreaterThan(0.4);
    expect(moverAt(back!, back!.end)[0] - 2).toBeGreaterThan(0.4);
  });
});

describe("the config's own camera moves", () => {
  const withCamera = (camera: object[]) => {
    const d = JSON.parse(JSON.stringify(PAYMENT)) as IsometricData;
    d.boards[0].camera = camera as never;
    return planBoard(d, 0, TOTAL);
  };

  it("are played at their frames, at the zoom they give", () => {
    const plan = withCamera([{ at: 260, focus: "shop", zoom: 2 }, { at: 700, zoom: 1 }]);
    expect(viewAt(plan, 260 + TIMING.glide)).toEqual(viewOf(PAYMENT, propOf(PAYMENT, "shop"), 2.8, 2));
    expect(viewAt(plan, 700 + TIMING.glide)).toEqual(WHOLE);
    // the director starts nothing of its own right after them or right before
    for (const s of plan.shots) if (!s.own) for (const at of [260, 700]) expect(s.at <= at - 30 || s.at >= at + 60, `shot at ${s.at}`).toBe(true);
  });

  it("take the size that fits when they give no zoom", () => {
    const plan = withCamera([{ at: 260, focus: "net" }]);
    expect(viewAt(plan, 260 + TIMING.glide).zoom).toBeGreaterThan(2);
  });

  it("do nothing, and cost nothing, when the camera is already there", () => {
    const plan = withCamera([{ at: 10, zoom: 1 }]);
    expect(plan.shots.some((s) => s.own)).toBe(false);
    expect(plan.shots).toEqual(planBoard(PAYMENT, 0, TOTAL).shots);
  });
});

describe("the pins as the camera moves", () => {
  const plan = planBoard(PAYMENT, 0, TOTAL);
  const slots = pinLayout(PAYMENT, plan.board);
  const at = (frame: number) => pinsAt(PAYMENT, plan, slots, frame);

  it("show the pin of the place the camera has gone to, whole", () => {
    for (const [i, frame] of [[0, 80], [1, 290], [2, 558], [3, 950], [3, 1030]]) expect(at(frame)[i]!.alpha, `pin ${i} at ${frame}`).toBe(1);
  });

  it("never show a label past the edge of the frame, on the readout or on another label", () => {
    const pins = plan.board.pins!;
    for (let f = 0; f < TOTAL; f += 3) {
      const shown = at(f).flatMap((s, i) => {
        if (!s || s.alpha < 0.5 || s.built < 0.8) return [];
        const w = Math.max(pins[i].label.length * 28, (pins[i].value?.length ?? 0) * 36);
        const x0 = s.right ? s.x + 14 : s.x - 14 - w, y0 = s.y - s.up + 4;
        return [{ i, x0, x1: x0 + w, y0, y1: y0 + 48 + (pins[i].value ? 70 : 0) }];
      });
      for (const r of shown) {
        expect(r.x0 >= 10 && r.x1 <= 1070 && r.y0 >= GEOMETRY.titleTop + 60 && r.y1 <= GEOMETRY.bandBottom, `pin ${r.i} at ${f}`).toBe(true);
        for (const q of shown) if (q.i < r.i) expect(q.x1 < r.x0 + 12 || r.x1 < q.x0 + 12 || q.y1 < r.y0 + 12 || r.y1 < q.y0 + 12, `pins ${q.i} and ${r.i} at ${f}`).toBe(true);
      }
    }
  });
});

describe("a building cut away", () => {
  it("has a ground floor to open in every prop that can be cut, and something left standing over it", () => {
    for (const room of ROOMS) {
      const g = groundFloor(PROPS[room])!;
      expect(g, room).not.toBeNull();
      expect(g.z1 - g.z0, room).toBeGreaterThan(0.3);
      expect(g.body.w, room).toBeGreaterThanOrEqual(0.7);
      const above = PROPS[room].solids.filter((s) => (s.z ?? 0) >= g.z1 - 0.05 || (s === g.body && s.h > g.z1 - g.z0));
      expect(above.length + PROPS[room].solids.filter((s) => s.s === "cyl").length, room).toBeGreaterThan(0);
    }
  });
});

describe("a camera that has moved in, and the clouds", () => {
  // The frame judge fails a board cut at a straight line and a cloud over a building or a label.
  it("fades the board out at its band only once the camera has moved in", () => {
    expect(featherAt(1)).toBe(0);
    expect(featherAt(1.05)).toBeCloseTo(0.5);
    expect(featherAt(1.1)).toBe(1);
    expect(featherAt(GEOMETRY.zoomMax)).toBe(1);
    // the fade is shorter than the gap between the band's top and the board's far corner at zoom 1
    expect(GEOMETRY.bandTop + FEATHER).toBeLessThan(GEOMETRY.cy + 20);
  });

  it("cuts nothing of the whole board: a tall building at its back and its shadow at the foot fit", () => {
    const pr = projAt(WHOLE);
    expect(project(pr, 1.2, 1.2, PROPS.tower_block.height)[1]).toBeGreaterThan(headAt(1));
    expect(project(pr, 10.4, 10.4, -2.1)[1]).toBeLessThan(footAt(1, 0).y);
  });

  it("lets the board run on behind the caption card once the camera is in, and makes way for the legend", () => {
    expect(footAt(2, 0).y).toBe(GEOMETRY.bandLow);
    expect(footAt(2, 1).y).toBeLessThan(GEOMETRY.legendTop);
    expect(headAt(2)).toBe(GEOMETRY.bandTop);
    // a drifting close view would show the canvas's own edge
    expect(driftAt(140, 2)).toEqual({ x: 0, y: 0 });
    expect(driftAt(140, 1).x).not.toBe(0);
  });

  it("keeps a cloud near its place however long the video is", () => {
    for (const frame of [0, 900, 3600, 9000]) for (const phase of [0, 2.1]) expect(Math.abs(cloudSway(frame, phase))).toBeLessThanOrEqual(46);
    // it moves slowly: under a third of a pixel a frame
    expect(Math.abs(cloudSway(1, 0) - cloudSway(0, 0))).toBeLessThan(0.3);
  });

  it("thins a cloud out as it nears a prop or a mover and hides it before it covers one", () => {
    const thing = { at: [500, 500] as [number, number], r: 50 };
    expect(cloudAlpha([900, 500], 70, [])).toBe(1);
    expect(cloudAlpha([900, 500], 70, [thing])).toBe(1);
    expect(cloudAlpha([500 + 70 + 50 + 30, 500], 70, [thing])).toBeCloseTo(0.5);
    expect(cloudAlpha([500 + 70 + 50, 500], 70, [thing])).toBe(0);
    expect(cloudAlpha([520, 510], 70, [thing])).toBe(0);
    // the nearest thing decides
    expect(cloudAlpha([900, 500], 70, [thing, { at: [900, 520], r: 30 }])).toBe(0);
  });
});

describe("the pin layout", () => {
  const pin = (on: string, label: string, extra: object = {}) => ({ on, label, at: 100, ...extra });
  const data = (props: [string, string, [number, number]][], pins: object[]) => ({
    title: "T", boards: [{ start: 0, areas: [], props: props.map(([id, what, at]) => ({ id, what, at })), pins }],
  }) as unknown as IsometricData;

  it("keeps a lone pin at its default place", () => {
    const d = data([["a", "house", [3, 3]]], [pin("a", "Home")]);
    expect(pinLayout(d, d.boards[0])).toEqual([{ right: true, lane: 0 }]);
  });

  it("never lets two stacked pins' labels overlap: one takes the other side or rises", () => {
    // two props one tile apart, so their anchors are about 60 px apart on screen
    const d = data([["hub", "warehouse", [4, 4]], ["depot", "house", [5, 4.4]]], [pin("hub", "Regional hub", { value: "3", unit: "h" }), pin("depot", "Local depot", { value: "4", unit: "h" })]);
    const slots = pinLayout(d, d.boards[0]);
    expect(slots[1].right !== slots[0].right || slots[1].lane > 0).toBe(true);
  });

  it("rises when the other side is fixed by `side`", () => {
    const d = data([["a", "warehouse", [4, 4]], ["b", "house", [4.4, 4.4]]], [pin("a", "North hub", { side: "right" }), pin("b", "South depot", { side: "right" })]);
    const [first, second] = pinLayout(d, d.boards[0]);
    expect(first).toEqual({ right: true, lane: 0 });
    expect(second).toEqual({ right: true, lane: expect.any(Number) });
    expect(second.lane).toBeGreaterThan(0);
  });

  it("is the same whatever frame it is asked at", () => {
    const d = data([["a", "warehouse", [4, 4]], ["b", "house", [4.5, 4.5]]], [pin("a", "Hub"), pin("b", "Depot")]);
    expect(pinLayout(d, d.boards[0])).toEqual(pinLayout(d, d.boards[0]));
  });

  it("never moves a label out of the frame: near the right edge one of two pins rises instead of flipping right", () => {
    const d = data([["a", "warehouse", [9, 1]], ["b", "house", [8.6, 1.4]]], [pin("a", "Far east hub", { value: "3", unit: "h" }), pin("b", "Far east depot", { value: "4", unit: "h" })]);
    const [first, second] = pinLayout(d, d.boards[0]);
    expect(first.right).toBe(false); // too far right for a label on its right
    expect(second.right).toBe(false);
    expect(first.lane + second.lane).toBeGreaterThan(0);
  });

  it("near the left edge a clash rises on the same side: a label never starts left of the safe margin", () => {
    const d = data([["a", "warehouse", [2, 7]], ["b", "house", [2.4, 7.4]]], [pin("a", "West hub"), pin("b", "West depot")]);
    const [first, second] = pinLayout(d, d.boards[0]);
    expect(first).toEqual({ right: true, lane: 0 });
    expect(second.right).toBe(true);
    expect(second.lane).toBeGreaterThan(0);
  });

  it("gives up a `side` that would run a label out of the frame", () => {
    const d = data([["a", "data_centre", [7.9, 2.5]]], [pin("a", "Network", { value: "2", side: "right" })]);
    expect(pinLayout(d, d.boards[0])).toEqual([{ right: false, lane: 0 }]);
  });

  it("leaves pins that are far apart where they are", () => {
    const d = data([["a", "house", [1, 1]], ["b", "house", [8, 8]]], [pin("a", "Start"), pin("b", "End")]);
    expect(pinLayout(d, d.boards[0]).every((s) => s.lane === 0)).toBe(true);
  });
});
