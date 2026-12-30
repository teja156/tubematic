/*
 * Isometric Infographic's painter: draws one board on the scene's Canvas 2D
 * context at a frame: the floating slab with its strata, the ground areas,
 * the scenery the engine fills in around the agent's props (trees on land,
 * blocks in a city, ripples on water), the props and the moving things in
 * depth order, the routes drawing ahead of their movers, and the clouds.
 * Text (title, readout, pins, legend) is DOM, drawn by IsometricInfographic.tsx.
 *
 * Canvas, not SVG, on purpose of cost: a board is a few hundred flat faces,
 * which as SVG paths cost about 1.7 times a plain DOM style on the CPU renderer.
 * Routes are dashes drawn segment by segment, never stroke-dasharray.
 */
import { BOARD, GEOMETRY, TIMING, W, type Board, type IsometricData, type PropItem } from "./contract";
import { OPEN_LIFT, dimOf, liftedAt, moverAt, viewAt, type Plan } from "./director";
import { AREA_COLORS, INK, PALETTE, WARM_WHITE, colorOf, drawSolid, footprint, mix, poly, project, propDef, tones, type Look, type PropDef, type Proj, type Solid, type V2 } from "./kit";
import { FEATHER, cloudAlpha, cloudSway, driftAt, dropAt, effectAt, featherAt, footAt, headAt, lengths, pointAt, projAt, ramp, startOf } from "./stage";

type Ctx = CanvasRenderingContext2D;

export function rng(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// ── scenery, worked out once per board ─────────────────────────────────────
type Scenery = { what: "tree" | "block"; x: number; y: number; s: number; h: number; c: string }[];
const SCENERY = new Map<Board, Scenery>();

const distToSeg = (px: number, py: number, a: number[], b: number[]) => {
  const dx = b[0] - a[0], dy = b[1] - a[1];
  const u = Math.max(0, Math.min(1, ((px - a[0]) * dx + (py - a[1]) * dy) / (dx * dx + dy * dy || 1)));
  return Math.hypot(px - a[0] - u * dx, py - a[1] - u * dy);
};

/** Trees on land and forest, blocks in a city: everywhere the agent's props and routes leave free. */
export function scenery(b: Board, index: number): Scenery {
  const hit = SCENERY.get(b);
  if (hit) return hit;
  const r = rng(11 + index * 101);
  const out: Scenery = [];
  const busy = (x: number, y: number, m: number) =>
    b.props.some((p) => Math.abs(p.at[0] - x) < 0.75 + m && Math.abs(p.at[1] - y) < 0.75 + m) ||
    (b.routes ?? []).some((rt) => rt.points.some((p, i) => i > 0 && distToSeg(x, y, rt.points[i - 1], p) < 0.45 + m));
  const CITY = ["#D9C6A5", "#C9B597", "#B9C2C4", "#E3D3B8", "#CDBBA0"];
  for (const a of b.areas) {
    const [x0, y0, x1, y1] = a.rect;
    const step = a.kind === "city" ? 0.78 : a.kind === "forest" ? 0.46 : a.kind === "land" ? 0.62 : 0;
    if (!step) continue;
    for (let gy = y0 + step / 2; gy < y1 - 0.15; gy += step) {
      for (let gx = x0 + step / 2; gx < x1 - 0.15; gx += step) {
        const x = gx + (r() - 0.5) * step * 0.25, y = gy + (r() - 0.5) * step * 0.25;
        const roll = r();
        if (busy(x, y, 0.05)) continue;
        if (a.kind === "city") {
          if (roll < 0.2) continue;
          if (roll < 0.33) out.push({ what: "tree", x, y, s: 0.17, h: 0.55, c: "#5E9A55" });
          else out.push({ what: "block", x, y, s: 0.26 + r() * 0.06, h: 0.28 + r() * r() * 1.1, c: CITY[Math.floor(r() * CITY.length)] });
        } else {
          if (roll < (a.kind === "land" ? 0.55 : 0.3)) continue;
          out.push({ what: "tree", x, y, s: 0.15 + r() * 0.06, h: 0.42 + r() * 0.35, c: r() < 0.3 ? "#5E9A55" : "#4E8A4B" });
        }
      }
    }
  }
  SCENERY.set(b, out);
  return out;
}

// ── the slab ───────────────────────────────────────────────────────────────
const EARTH = ["#9A6B47", "#7E5539", "#634330"];

function slab(ctx: Ctx, pr: Proj, b: Board) {
  const P = (x: number, y: number, z = 0): V2 => project(pr, x, y, z);
  const T = GEOMETRY.slab, N = BOARD;
  // the board floats: a soft shadow on the paper
  ctx.globalAlpha = 0.08;
  poly(ctx, [P(0.6, 0.6, -2.1), P(N + 0.4, 0.6, -2.1), P(N + 0.4, N + 0.4, -2.1), P(0.6, N + 0.4, -2.1)], INK);
  ctx.globalAlpha = 1;
  const layers = [[0, -0.14], [-0.14, -0.42], [-0.42, -0.72], [-0.72, -T]];
  layers.forEach(([za, zb], i) => {
    const c = i === 0 ? mix(AREA_COLORS.sand, INK, 0.05) : EARTH[i - 1];
    poly(ctx, [P(0, N, za), P(N, N, za), P(N, N, zb), P(0, N, zb)], c);
    poly(ctx, [P(N, 0, za), P(N, N, za), P(N, N, zb), P(N, 0, zb)], mix(c, INK, 0.22));
  });
  // ground: the default land, then each area on top
  poly(ctx, [P(0, 0), P(N, 0), P(N, N), P(0, N)], tones(AREA_COLORS.sand).top);
  for (const a of b.areas) {
    const [x0, y0, x1, y1] = a.rect;
    const z = a.kind === "water" ? -0.1 : 0.003;
    poly(ctx, [P(x0, y0, z), P(x1, y0, z), P(x1, y1, z), P(x0, y1, z)], tones(AREA_COLORS[a.kind] ?? AREA_COLORS.land).top);
    if (a.kind === "water") {
      poly(ctx, [P(x0, y0, 0), P(x1, y0, 0), P(x1, y0, -0.1), P(x0, y0, -0.1)], mix(AREA_COLORS.land, INK, 0.1));
    }
    if (a.kind === "road") {
      // lane dashes along the long side
      const long = x1 - x0 >= y1 - y0;
      ctx.fillStyle = WARM_WHITE;
      for (let s = (long ? x0 : y0) + 0.2; s < (long ? x1 : y1) - 0.3; s += 0.6) {
        const m = long ? (y0 + y1) / 2 : (x0 + x1) / 2;
        const q = long ? [P(s, m - 0.03, 0.01), P(s + 0.3, m - 0.03, 0.01), P(s + 0.3, m + 0.03, 0.01), P(s, m + 0.03, 0.01)]
          : [P(m - 0.03, s, 0.01), P(m + 0.03, s, 0.01), P(m + 0.03, s + 0.3, 0.01), P(m - 0.03, s + 0.3, 0.01)];
        poly(ctx, q, WARM_WHITE);
      }
    }
  }
}

function ripples(ctx: Ctx, pr: Proj, b: Board, frame: number) {
  const r = rng(5);
  ctx.strokeStyle = "#FFFFFF";
  ctx.lineWidth = 3 * (pr.k / GEOMETRY.k);
  ctx.lineCap = "round";
  ctx.globalAlpha = 0.55;
  for (const a of b.areas.filter((x) => x.kind === "water")) {
    const [x0, y0, x1, y1] = a.rect;
    const n = Math.round((x1 - x0) * (y1 - y0) * 0.8);
    for (let i = 0; i < n; i++) {
      const y = y0 + 0.2 + r() * (y1 - y0 - 0.4);
      const span = x1 - x0 - 0.6;
      const x = x0 + 0.2 + ((((r() * span + frame * 0.012) % span) + span) % span);
      if (b.props.some((pp) => Math.abs(pp.at[0] - x) < 0.8 && Math.abs(pp.at[1] - y) < 0.8)) continue;
      const p = project(pr, x, y, -0.1), q = project(pr, x + 0.35, y, -0.1);
      ctx.beginPath();
      ctx.moveTo(p[0], p[1]);
      ctx.lineTo(q[0], q[1]);
      ctx.stroke();
    }
  }
  ctx.globalAlpha = 1;
}

// ── routes ─────────────────────────────────────────────────────────────────
/** The dashed route, drawn ahead up to `progress` of its length: a warm-white casing, then coloured dashes. */
function route(ctx: Ctx, pr: Proj, pts: [number, number][], progress: number, color: string, alpha: number) {
  if (progress <= 0) return;
  const acc = lengths(pts);
  const len = acc[acc.length - 1] * progress;
  const s = pr.k / GEOMETRY.k;
  const at = (d: number) => {
    const p = pointAt(pts, acc, d);
    return project(pr, p[0], p[1], 0.02);
  };
  ctx.globalAlpha = alpha * 0.85;
  ctx.strokeStyle = WARM_WHITE;
  ctx.lineWidth = 11 * s;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.beginPath();
  for (let d = 0; d <= len; d += 0.1) {
    const p = at(d);
    if (d) ctx.lineTo(p[0], p[1]);
    else ctx.moveTo(p[0], p[1]);
  }
  const e = at(len);
  ctx.lineTo(e[0], e[1]);
  ctx.stroke();
  ctx.globalAlpha = alpha;
  ctx.strokeStyle = color;
  ctx.lineWidth = 5 * s;
  ctx.lineCap = "butt";
  const dash = 0.28, gap = 0.2;
  for (let d = 0; d < len; d += dash + gap) {
    const a = at(d), b = at(Math.min(len, d + dash));
    ctx.beginPath();
    ctx.moveTo(a[0], a[1]);
    ctx.lineTo(b[0], b[1]);
    ctx.stroke();
  }
  if (progress < 1) {
    ctx.fillStyle = INK;
    ctx.beginPath();
    ctx.arc(e[0], e[1], 7 * s, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.globalAlpha = 1;
}

// ── a whole board ──────────────────────────────────────────────────────────
type Drawable = { key: number; draw: () => void };

/** The part of the frame the board can ever cover: its canvas is this and no larger, since every pixel of it is sent on every frame. */
export const STAGE = { top: headAt(1), height: GEOMETRY.bandLow - headAt(1) } as const;

/** A board's still part, drawn once for as long as it does not change (see drawBoard). */
export interface BoardCache {
  canvas: HTMLCanvasElement;
  key: string;
}

export function makeBoardCache(): BoardCache {
  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = STAGE.height;
  return { canvas, key: "" };
}

interface PropState {
  p: PropItem;
  def: PropDef;
  z: number;
  sc: number;
  look: Look;
  lifted: number;
  cut: number;
  settled: boolean;
}

/** How far everything else steps back towards the paper while one prop is lifted. */
const STEP_BACK = 0.55;
/** How far the layers of an exploded stack separate, in tiles. */
const SPREAD = 0.35;

function propStates(data: IsometricData, b: Board, frame: number, up: Map<string, number>): PropState[] {
  const custom = data.customProps ?? [];
  const out: PropState[] = [];
  for (const p of b.props) {
    const def = propDef(p.what, custom);
    const st = dropAt(p, frame);
    if (!def || !st.visible) continue;
    const lifted = up.get(p.id) ?? 0;
    const cut = effectAt(b.cutaways, p.id, frame, TIMING.cut);
    const spread = effectAt(b.explodes, p.id, frame, TIMING.cut) * SPREAD;
    const fade = Math.round(dimOf(up, p.id) * 100) / 100 * STEP_BACK;
    const look: Look = { main: colorOf(p.color, def.main), accent: def.accent, fade, spread };
    const still = (v: number) => v === 0 || v === 1;
    const settled = st.lift === 0 && Math.abs(st.squash) < 0.004 && still(lifted) && still(cut) && still(spread / SPREAD);
    out.push({ p, def, z: st.lift + lifted * 0.3, sc: (p.scale ?? 1) * (1 + st.squash * 0.5), look, lifted, cut, settled });
  }
  return out;
}

function drawProp(ctx: Ctx, pr: Proj, data: IsometricData, b: Board, s: PropState, frame: number) {
  const { p, def, z, sc, look, lifted, cut } = s;
  const custom = data.customProps ?? [];
  if (lifted > 0.01) {
    // its shadow left on the ground while it hovers
    ctx.globalAlpha = 0.16 * lifted;
    poly(ctx, [project(pr, p.at[0] - 0.4, p.at[1] - 0.4), project(pr, p.at[0] + 0.4, p.at[1] - 0.4), project(pr, p.at[0] + 0.4, p.at[1] + 0.4), project(pr, p.at[0] - 0.4, p.at[1] + 0.4)], INK);
    ctx.globalAlpha = 1;
  }
  const inside = (b.cutaways ?? []).filter((c) => c.prop === p.id && c.at <= frame).pop()?.inside;
  if (inside && cut > 0.01) {
    drawOpened(ctx, pr, def, p.at, z, sc, look, cut, inside.slice(0, 3).map((w) => propDef(w, custom)).filter((d): d is PropDef => !!d));
    return;
  }
  for (const so of def.solids) drawSolid(ctx, pr, so, p.at[0], p.at[1], z, sc, look);
}

type Box = Extract<Solid, { s: "box" }>;

/**
 * A building's ground floor, opened by a cutaway: its walls stand on `body` from `z0` to `z1`; what is above
 * lifts off in one piece. A body that is a thin slab (a bank's steps) opens the room over it.
 */
export function groundFloor(def: PropDef): { body: Box; z0: number; z1: number } | null {
  const boxes = def.solids.filter((s): s is Box => s.s === "box");
  if (!boxes.length) return null;
  const body = boxes.reduce((a, s) => (s.w * s.d * s.h > a.w * a.d * a.h ? s : a));
  const foot = body.z ?? 0;
  if (body.h >= 0.3) return { body, z0: foot, z1: foot + Math.min(body.h, 0.7) };
  return { body, z0: foot + body.h, z1: Math.min(...def.solids.map((s) => s.z ?? 0).filter((z) => z > 0.5)) };
}

/**
 * A building cut away: its front walls sink to a low sill, the floors and the roof above rise in one piece, and
 * the things inside stand on its floor against its back walls. It keeps its shape and its colours throughout.
 */
function drawOpened(ctx: Ctx, pr: Proj, def: PropDef, at: V2, z: number, sc: number, look: Look, cut: number, inside: PropDef[]) {
  const g = groundFloor(def);
  const put = (so: Solid, dz = 0) => drawSolid(ctx, pr, so, at[0], at[1], z + dz * sc, sc, look);
  if (!g) return def.solids.forEach((so) => put(so));
  const { body, z0, z1 } = g;
  const slab = body.h < 0.3;
  const rise = OPEN_LIFT * cut;
  const above = def.solids.filter((so) => so !== body && (so.z ?? 0) >= z1 - 0.05);
  // what stands beside or in front of the walls from the ground (a chimney, a cooling tower, columns) stays as it
  // is; a window or a door goes with the wall it is on
  const beside = def.solids.filter((so) => so !== body && !above.includes(so) && (so.s === "cyl" || so.s === "cone"));
  const onWall = def.solids.filter((so) => so !== body && !above.includes(so) && !beside.includes(so));
  const behind = beside.filter((so) => so.x + so.y <= body.x + body.y);

  behind.forEach((so) => put(so));
  if (slab) put(body);
  const P = (x: number, y: number, h: number): V2 => project(pr, at[0] + x * sc, at[1] + y * sc, z + h * sc);
  const x0 = body.x - body.w / 2, x1 = body.x + body.w / 2, y0 = body.y - body.d / 2, y1 = body.y + body.d / 2;
  const paper = (c: string) => (look.fade > 0 ? mix(c, "#E6DDCC", look.fade) : c);
  const wall = paper(mix(look.main, WARM_WHITE, 0.35));
  poly(ctx, [P(x0, y0, z0), P(x1, y0, z0), P(x1, y0, z1), P(x0, y0, z1)], mix(wall, INK, 0.12));
  poly(ctx, [P(x0, y0, z0), P(x0, y1, z0), P(x0, y1, z1), P(x0, y0, z1)], mix(wall, INK, 0.24));
  poly(ctx, [P(x0, y0, z0), P(x1, y0, z0), P(x1, y1, z0), P(x0, y1, z0)], paper(mix(look.main, WARM_WHITE, 0.6)));

  // side by side across the opening, each as large as the room takes
  const step = (Math.min(body.w, body.d) + 0.1) / Math.max(2, inside.length + 1);
  inside.forEach((d, i) => {
    const o = (i - (inside.length - 1) / 2) * step;
    const size = Math.min(1.1, 0.62 / d.height, (inside.length > 1 ? 0.24 : 0.34) / Math.max(0.1, footprint(d.solids)));
    for (const so of d.solids) {
      drawSolid(ctx, pr, so, at[0] + (body.x + o + 0.04) * sc, at[1] + (body.y - o + 0.04) * sc, z + z0 * sc, size * sc, { main: d.main, accent: d.accent, fade: look.fade, spread: 0 });
    }
  });

  const front: Box = { ...body, z: z0, h: (z1 - z0) * (1 - 0.86 * cut), top: undefined };
  if (slab) beside.filter((so) => !behind.includes(so)).forEach((so) => put(so));
  else {
    const t = tones(paper(front.c === "main" ? look.main : front.c === "accent" ? look.accent : front.c));
    const h = z0 + front.h;
    poly(ctx, [P(x0, y1, z0), P(x1, y1, z0), P(x1, y1, h), P(x0, y1, h)], t.left);
    poly(ctx, [P(x1, y0, z0), P(x1, y1, z0), P(x1, y1, h), P(x1, y0, h)], t.right);
    if (cut < 0.3) onWall.forEach((so) => put(so));
    beside.filter((so) => !behind.includes(so)).forEach((so) => put(so));
  }
  // thin guides from the corners to the part that has risen
  ctx.globalAlpha = 0.5 * cut;
  ctx.strokeStyle = INK;
  ctx.lineWidth = Math.max(1.5, 1.2 * (pr.k / GEOMETRY.k));
  for (const [x, y] of [[x0, y1], [x1, y1], [x1, y0]]) {
    const a = P(x, y, z0), b = P(x, y, z1 + rise);
    ctx.beginPath();
    ctx.moveTo(a[0], a[1]);
    ctx.lineTo(b[0], b[1]);
    ctx.stroke();
  }
  ctx.globalAlpha = 1;
  const rest = (body.z ?? 0) + body.h - z1;
  if (!slab && rest > 0.02) put({ ...body, z: z1, h: rest }, rise);
  above.forEach((so) => put(so, rise));
}

/** The outline of a thing on screen, in tiles: its middle across, its top and its foot, and its depth. */
interface Block { key: number; u: number; half: number; top: number; foot: number }
const blockOf = (at: V2, half: number, height: number): Block => {
  const v = (at[0] + at[1]) / 2;
  return { key: at[0] + at[1], u: at[0] - at[1], half: 2 * half, top: v - height - half, foot: v + half };
};
const touch = (a: Block, b: Block) => Math.abs(a.u - b.u) < a.half + b.half && a.top < b.foot && b.top < a.foot;

function sceneryDrawables(ctx: Ctx, pr: Proj, b: Board, index: number, fade: number): (Drawable & { block: Block })[] {
  // a tree or a block the camera has left out of the frame is not drawn
  const inFrame = (s: Scenery[number]) => {
    const [x, y] = project(pr, s.x, s.y);
    return x > -pr.k && x < W + pr.k && y > GEOMETRY.bandTop - pr.k && y < GEOMETRY.bandLow + 2 * pr.k;
  };
  return scenery(b, index).filter(inFrame).map((s) => ({
    key: s.x + s.y,
    block: blockOf([s.x, s.y], s.s, s.h),
    draw: () => {
      const look: Look = { main: s.c, accent: s.c, fade, spread: 0 };
      if (s.what === "tree") drawSolid(ctx, pr, { s: "pyr", x: 0, y: 0, r: s.s, h: s.h, c: "main" }, s.x, s.y, 0, 1, look);
      else drawSolid(ctx, pr, { s: "box", x: 0, y: 0, w: s.s * 2, d: s.s * 2, h: s.h, c: "main" }, s.x, s.y, 0, 1, look);
    },
  }));
}

/**
 * Draws board `b` at `frame`. The still part of the board (the slab, the
 * ground, the routes, the scenery and every prop that is not dropping,
 * lifting, opening or separating) is drawn into `cache` only when it changes
 * (the camera glides, the rest steps back, a prop settles, a route draws on)
 * and placed with the board's drift; the ripples, the moving props, the
 * movers and the clouds are drawn over it every frame. A few hundred faces redrawn on every frame cost
 * about twice a plain DOM style on the CPU renderer.
 */
export function drawBoard(ctx: Ctx, data: IsometricData, plan: Plan, index: number, frame: number, cache?: BoardCache) {
  const b = plan.board;
  const view = viewAt(plan, frame);
  const still = projAt(view);
  const drift = driftAt(frame, view.zoom);
  const pr: Proj = { ...still, cx: still.cx + drift.x, cy: still.cy + drift.y };
  const up = liftedAt(plan, frame);
  const states = propStates(data, b, frame, up);
  const fade = Math.round(dimOf(up, null) * 100) / 100;
  const settled = states.filter((s) => s.settled);
  const lifted = 1 - fade * 0.6;
  const drawn = (b.routes ?? []).map((r) => ramp(frame, startOf(r.at, TIMING.draw), TIMING.draw));
  const key = [index, view.x.toFixed(4), view.y.toFixed(4), view.zoom.toFixed(4), fade, settled.map((s) => [s.p.id, s.look.fade.toFixed(3), s.lifted, s.cut, s.look.spread].join(":")).join(","), drawn.map((d) => d.toFixed(3)).join(",")].join("|");
  const paintStill = (c: Ctx, at: Proj) => {
    slab(c, at, b);
    // routes lie on the ground: under the props and the movers that travel them
    (b.routes ?? []).forEach((r, i) => route(c, at, r.points, drawn[i], colorOf(r.color, PALETTE.red), lifted));
    const items = [...sceneryDrawables(c, at, b, index, fade * STEP_BACK), ...settled.map((s) => ({ key: s.p.at[0] + s.p.at[1] + 0.01, draw: () => drawProp(c, at, data, b, s, frame) }))];
    items.sort((a, z) => a.key - z.key);
    for (const it of items) it.draw();
  };
  // a gliding camera changes the still part on every frame: it is then painted straight away, with no copy kept
  const ahead = viewAt(plan, frame + 1);
  if (cache && ahead.x === view.x && ahead.y === view.y && ahead.zoom === view.zoom) {
    if (cache.key !== key) {
      const cc = cache.canvas.getContext("2d")!;
      cc.setTransform(1, 0, 0, 1, 0, -STAGE.top);
      cc.clearRect(0, STAGE.top, W, STAGE.height);
      paintStill(cc, still);
      cache.key = key;
    }
    ctx.drawImage(cache.canvas, drift.x, STAGE.top + drift.y);
  } else {
    paintStill(ctx, pr);
  }
  ripples(ctx, pr, b, frame);

  const custom = data.customProps ?? [];
  // what a cloud must not cover: every prop on the board and every mover on its way
  const keepClear: { at: V2; r: number }[] = states.map((s) => ({
    at: project(pr, s.p.at[0], s.p.at[1], (s.def.height * (s.p.scale ?? 1)) / 2 + s.z),
    r: pr.k * (s.p.scale ?? 1) * Math.max(0.8, s.def.height / 2),
  }));
  const items: Drawable[] = states.filter((s) => !s.settled).map((s) => ({ key: s.p.at[0] + s.p.at[1] + 0.01, draw: () => drawProp(ctx, pr, data, b, s, frame) }));
  const moving: Block[] = [];
  (b.movers ?? []).forEach((m, i) => {
    const t = plan.travels[i];
    if (!t || frame < m.at || frame >= t.gone) return;
    const [x, y] = moverAt(t, frame);
    const def = propDef(m.what, custom);
    if (!def) return;
    const bob = Math.abs(Math.sin(frame * 0.45)) * 0.08 * (1 - ramp(frame, t.end, 10));
    // the followed thing is seen from the whole board too: a small one is drawn larger than its tile makes it
    const size = Math.max(0.7, Math.min(1.3, 0.17 / footprint(def.solids)));
    moving.push(blockOf([x, y], footprint(def.solids) * size, def.height * size + 0.15));
    keepClear.push({ at: project(pr, x, y, 0.3), r: pr.k * 0.5 });
    items.push({
      key: x + y + 0.02,
      draw: () => {
        for (const so of def.solids) drawSolid(ctx, pr, so, x, y, 0.06 + bob, size, { main: colorOf(m.color, def.main), accent: def.accent, fade: 0, spread: 0 });
      },
    });
  });
  // what is drawn now over the still part would cover what stands in front of it: that is drawn again, in order
  const over: Block[] = [
    ...states.filter((s) => !s.settled).map((s) => blockOf(s.p.at, footprint(s.def.solids) * s.sc, s.def.height * s.sc + s.z + OPEN_LIFT)),
    ...moving,
  ];
  if (over.length) {
    const still = [
      ...sceneryDrawables(ctx, pr, b, index, fade * STEP_BACK),
      ...settled.map((s) => ({ key: s.p.at[0] + s.p.at[1] + 0.01, block: blockOf(s.p.at, footprint(s.def.solids) * s.sc, s.def.height * s.sc + s.z + s.cut * OPEN_LIFT), draw: () => drawProp(ctx, pr, data, b, s, frame) })),
    ].sort((a, c) => a.key - c.key);
    for (const it of still) {
      if (!over.some((o) => o.key < it.key && touch(o, it.block))) continue;
      over.push(it.block);
      items.push(it);
    }
  }
  items.sort((a, c) => a.key - c.key);
  for (const it of items) it.draw();

  const clouds = 1 - featherAt(view.zoom);
  // clouds sway at the edge of the board, faster than its drift (parallax), and thin out before they cover a thing;
  // they hang over the whole board only, not over a place the camera has gone to
  for (const [x, y, s, phase] of [[900, 668, 0.85, 0], [150, 980, 0.75, 2.1]] as const) {
    const cx = x + drift.x * 1.3 + cloudSway(frame, phase), cy = y + drift.y * 1.3;
    const alpha = clouds * cloudAlpha([cx + 10 * s, cy - 4 * s], 80 * s, keepClear);
    if (alpha <= 0) continue;
    ctx.globalAlpha = alpha;
    ctx.fillStyle = "rgba(35,26,44,0.07)";
    ctx.beginPath();
    ctx.ellipse(cx + 4 * s, cy + 40 * s, 70 * s, 14 * s, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#FFFFFF";
    ctx.beginPath();
    ctx.ellipse(cx - 20 * s, cy, 42 * s, 22 * s, 0, 0, Math.PI * 2);
    ctx.ellipse(cx + 18 * s, cy - 8 * s, 40 * s, 28 * s, 0, 0, Math.PI * 2);
    ctx.ellipse(cx + 48 * s, cy + 2 * s, 28 * s, 16 * s, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.globalAlpha = 1;
  }
}

/**
 * Fades what is drawn on `ctx` out towards the top and the foot of the band: the board of a camera that has
 * moved in runs past the band, and ends in the paper there. Two strips are erased through a gradient; the
 * paper is another canvas underneath.
 */
export function featherBand(ctx: Ctx, zoom: number, legend: number) {
  const amount = featherAt(zoom);
  if (amount <= 0) return;
  const head = headAt(zoom), foot = footAt(zoom, legend);
  ctx.save();
  ctx.globalCompositeOperation = "destination-out";
  for (const [from, to] of [[head, head + FEATHER], [foot.y, foot.y - foot.feather]] as const) {
    const g = ctx.createLinearGradient(0, from, 0, to);
    g.addColorStop(0, `rgba(0,0,0,${amount})`);
    g.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = g;
    ctx.fillRect(0, Math.min(from, to), W, Math.abs(from - to));
  }
  ctx.restore();
}

/** Where a prop's pin is anchored on screen at a frame (its top), with the board's drift. */
export function pinAnchor(data: IsometricData, plan: Plan, p: PropItem, frame: number): V2 {
  const def = propDef(p.what, data.customProps ?? []);
  const view = viewAt(plan, frame);
  const pr = projAt(view);
  const drift = driftAt(frame, view.zoom);
  const st = dropAt(p, frame);
  const lifted = liftedAt(plan, frame).get(p.id) ?? 0;
  const opened = effectAt(plan.board.cutaways, p.id, frame, TIMING.cut) * OPEN_LIFT * (p.scale ?? 1);
  const [x, y] = project(pr, p.at[0], p.at[1], (def?.height ?? 1) * (p.scale ?? 1) + 0.15 + st.lift + lifted * 0.3 + opened);
  return [x + drift.x, y + drift.y];
}

/** The paper with its faint dot lattice, drawn once. */
export function paintPaper(c: HTMLCanvasElement) {
  const ctx = c.getContext("2d")!;
  ctx.fillStyle = "#F1E8D8";
  ctx.fillRect(0, 0, c.width, c.height);
  ctx.fillStyle = "rgba(35,26,44,0.13)";
  for (let y = 0; y < c.height; y += 25.4) {
    for (let x = 0; x < c.width; x += 44) {
      ctx.beginPath();
      ctx.arc(x + 2, y + 2, 2, 0, Math.PI * 2);
      ctx.arc(x + 24, y + 14.7, 2, 0, Math.PI * 2);
      ctx.fill();
    }
  }
}
