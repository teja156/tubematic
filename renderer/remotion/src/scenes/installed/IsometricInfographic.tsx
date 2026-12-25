/*
 * IsometricInfographic: the whole of an Isometric Infographic video, as one scene.
 *
 * One floating isometric board on cream paper (a town, a port, a campus) built
 * from flat three-tone blocks: one followed thing travels a route that draws
 * ahead of it, buildings drop in with a squash, a stage lifts while the rest
 * steps back, a wall cuts away to show what is inside, a stack explodes, label
 * pins name what matters with a big number, a readout counts with a row of
 * Isotype cubes, and the video can end on the whole board with its legend.
 * The engine fills free land with trees and free city with blocks, so a few
 * props make a full board. The camera goes to each thing as it happens and back
 * out by itself (./isometric/director.ts), around the config's own moves. Captions are the shared Subtitles layer's `card`.
 *
 * The agent never writes this file's kind of code: it writes `props.isometric`
 * (boards, props on tile coordinates, routes, movers, pins and camera moves
 * timed to the narration), which the MCP server validates against
 * ./isometric/contract.ts before the video can render.
 *
 * Kept cheap on the CPU renderer (software GL): the board is one Canvas 2D
 * layer of flat faces in depth order; the paper is a canvas drawn once; text
 * is DOM; no SVG paths, filters or stroke-dasharray.
 */
import React, { useLayoutEffect, useMemo, useRef } from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { GEOMETRY, H, TIMING, W, grouped, type IsometricData, type Pin } from "./isometric/contract";
import { planBoard, viewAt } from "./isometric/director";
import { STAGE, drawBoard, featherBand, makeBoardCache, paintPaper } from "./isometric/draw";
import { pinLayout, pinsAt, type PinState } from "./isometric/pins";
import { JOST, useIsometricFonts } from "./isometric/fonts";
import { INK, PALETTE, WARM_WHITE, colorOf, miniCube } from "./isometric/kit";
import { boardIndexAt, cubesAt, easeInOut, easeOutBack, footAt, headAt, ramp, readoutAt } from "./isometric/stage";

const G = GEOMETRY;
/** The paper behind a pin's text, so it reads over trees and blocks: WARM_WHITE, a little of the board through it. */
const LABEL_PAPER = `${WARM_WHITE}D9`;

const PinView: React.FC<{ pin: Pin; state: PinState }> = ({ pin, state }) => {
  const { x: ax, y: ay, up, rule, right, built: p, alpha } = state;
  if (alpha <= 0.01) return null;
  const dot = easeOutBack(Math.min(1, p / 0.18));
  const lead = easeInOut((p - 0.12) / 0.33);
  const ru = easeInOut((p - 0.4) / 0.25);
  const tx = easeInOut((p - 0.6) / 0.4);
  // drawn in a box of its own around the prop's top (x, y): a layer the size of the frame for each pin costs CPU
  const x = rule + 12, y = up + 12;
  return (
    <div style={{ position: "absolute", left: ax - rule - 12, top: ay - up - 12, width: 2 * rule + 24, height: up + 24, opacity: alpha }}>
      <svg width={2 * rule + 24} height={up + 24} style={{ position: "absolute", left: 0, top: 0 }}>
        <line x1={x} y1={y} x2={x} y2={y - up * lead} stroke={INK} strokeWidth={2.5} />
        {ru > 0 ? <line x1={x} y1={12} x2={x + (right ? 1 : -1) * rule * ru} y2={12} stroke={INK} strokeWidth={2.5} /> : null}
        <circle cx={x} cy={y} r={9 * dot} fill="#FFF8EC" stroke={INK} strokeWidth={3} />
        <circle cx={x} cy={y} r={3.2 * dot} fill={INK} />
      </svg>
      <div style={{
        position: "absolute", ...(right ? { left: x + 6 } : { right: rule + 18 }), top: 17, color: INK, fontFamily: JOST,
        padding: "0 8px", background: LABEL_PAPER, opacity: tx, transform: `translateY(${((1 - tx) * 10).toFixed(1)}px)`, whiteSpace: "nowrap",
      }}>
        <div style={{ fontWeight: 600, fontSize: 40, letterSpacing: 3, lineHeight: "48px" }}>{pin.label.toUpperCase()}</div>
        {pin.value ? (
          <div style={{ fontWeight: 400, fontSize: 64, lineHeight: "78px" }}>
            {pin.value}
            {pin.unit ? <span style={{ fontSize: 40, marginLeft: 8 }}>{pin.unit}</span> : null}
          </div>
        ) : null}
      </div>
    </div>
  );
};

const Cubes: React.FC<{ n: number; color: string }> = ({ n, color }) => {
  const ref = useRef<HTMLCanvasElement>(null);
  useLayoutEffect(() => {
    const ctx = ref.current?.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, 560, 80);
    for (let i = 0; i < n; i++) miniCube(ctx, 24 + i * 42, 44, 24, color);
  });
  return <canvas ref={ref} width={560} height={80} style={{ position: "absolute", left: 60, top: 532 }} />;
};

export interface IsometricInfographicProps {
  isometric: IsometricData;
}

export default function IsometricInfographic({ isometric }: IsometricInfographicProps) {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  useIsometricFonts("IsometricInfographic");
  const data: IsometricData = isometric ?? { title: "", boards: [] };
  const paper = useRef<HTMLCanvasElement>(null);
  const world = useRef<HTMLCanvasElement>(null);
  const cache = useMemo(makeBoardCache, []);
  const bi = boardIndexAt(data, frame);
  const board = data.boards[bi];
  const plan = useMemo(() => (board ? planBoard(data, bi, durationInFrames) : null), [isometric, bi, durationInFrames]); // eslint-disable-line react-hooks/exhaustive-deps
  const layout = useMemo(() => (board ? pinLayout(data, board) : []), [isometric, board]); // eslint-disable-line react-hooks/exhaustive-deps

  const legendP = data.legend && frame >= data.legend.at ? easeOutBack(ramp(frame, data.legend.at, TIMING.legend)) : 0;

  useLayoutEffect(() => {
    if (paper.current) paintPaper(paper.current);
  }, []);
  useLayoutEffect(() => {
    const ctx = world.current?.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(1, 0, 0, 1, 0, -STAGE.top);
    ctx.clearRect(0, STAGE.top, W, STAGE.height);
    if (!plan) return;
    // the board stays in its band, under the title and the readout; one the camera has moved in on runs on
    // behind the caption card, and ends in the paper, never at a straight cut
    const { zoom } = viewAt(plan, frame);
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, headAt(zoom), W, footAt(zoom, legendP).y - headAt(zoom));
    ctx.clip();
    drawBoard(ctx, data, plan, bi, frame, cache);
    featherBand(ctx, zoom, legendP);
    ctx.restore();
  });

  const ro = readoutAt(data, frame);
  const cubes = cubesAt(data, frame);
  const pins = plan ? pinsAt(data, plan, layout, frame) : [];
  return (
    <AbsoluteFill style={{ width: W, height: H, overflow: "hidden", color: INK, fontFamily: JOST }}>
      <canvas ref={paper} width={W} height={H} style={{ position: "absolute", left: 0, top: 0 }} />
      <canvas ref={world} width={W} height={STAGE.height} style={{ position: "absolute", left: 0, top: STAGE.top }} />
      {pins.map((state, i) => (state ? <PinView key={i} pin={board.pins![i]} state={state} /> : null))}
      <div style={{ position: "absolute", left: G.safeLeft, top: G.titleTop, fontWeight: 600, fontSize: 60, letterSpacing: 5, lineHeight: 1, whiteSpace: "nowrap" }}>
        {data.title.toUpperCase()}
      </div>
      {data.readout && ro.shown ? (
        <>
          <div style={{ position: "absolute", left: 72, top: G.readoutTop, fontWeight: 500, fontSize: 40, letterSpacing: 4 }}>{data.readout.label.toUpperCase()}</div>
          <div style={{ position: "absolute", left: 66, top: G.readoutTop + 42, fontWeight: 400, fontSize: 150, lineHeight: 1, fontVariantNumeric: "tabular-nums", color: ro.red ? PALETTE.red : INK }}>
            {grouped(ro.value)}
            <span style={{ fontSize: 75, marginLeft: 12 }}>{data.readout.unit}</span>
          </div>
          {cubes > 0 ? <Cubes n={cubes} color={colorOf(data.readout.cubes!.color, PALETTE.red)} /> : null}
        </>
      ) : null}
      {data.legend && legendP > 0 ? (
        <div style={{ position: "absolute", left: G.safeLeft, top: G.legendTop, display: "flex", gap: 40, opacity: Math.min(1, legendP * 1.5), transform: `translateY(${((1 - legendP) * 20).toFixed(1)}px)` }}>
          {data.legend.items.map((it, i) => (
            <div key={i} style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <div style={{ width: 30, height: 30, background: colorOf(it.color, PALETTE.red), transform: "rotate(45deg) scale(0.8)" }} />
              <span style={{ fontSize: 40, fontWeight: 600, letterSpacing: 3 }}>{it.label.toUpperCase()}</span>
            </div>
          ))}
        </div>
      ) : null}
    </AbsoluteFill>
  );
}
