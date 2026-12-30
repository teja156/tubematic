// Where the stills server may write. Its port takes requests from anything on the Compose network with no
// credential, and in production its public directory is the read-write /jobs volume, so a request may only write
// a PNG under <public>/<video>/cartoon/, where the Cartoon 3D tools keep their stills (TMDEV-208), or under
// <public>/<video>/preview/, where the preview_frames tool keeps the frames it draws (TMDEV-241).
import fs from "node:fs";
import path from "node:path";

/** the first part of `rel` below `publicDir` that is a symlink (dangling or not), or null: a planted link could
 *  carry a write out of the public directory, so none is followed (the rule mcp/cartoon.py::_below keeps too) */
const linkIn = (publicDir, rel) => {
  let at = path.resolve(publicDir);
  for (const part of rel.split(path.sep)) {
    at = path.join(at, part);
    let st;
    try {
      st = fs.lstatSync(at);
    } catch {
      return null;           // not created yet, so nothing below it exists either
    }
    if (st.isSymbolicLink()) return at;
  }
  return null;
};

const WRITABLE_FOLDERS = ["cartoon", "preview"];

/** why `p` may not be written (null when it may); `dir` checks a directory that PNGs will be written into */
export const outPathError = (publicDir, p, { dir = false } = {}) => {
  if (typeof p !== "string" || !p) return "no output path was given";
  const rel = path.relative(path.resolve(publicDir), path.resolve(p));
  const parts = rel.split(path.sep);
  const inFolder = !path.isAbsolute(rel) && parts[0] !== ".." && parts[0] !== "" && WRITABLE_FOLDERS.includes(parts[1]);
  if (!inFolder || parts.length < (dir ? 2 : 3)) {
    return `${p} is not under ${path.join(publicDir, "<video>", "cartoon")} or ${path.join(publicDir, "<video>", "preview")}`;
  }
  if (!dir && !p.endsWith(".png")) return `${p} is not a .png file`;
  const link = linkIn(publicDir, rel);
  return link ? `${p} goes through the symlink ${link}` : null;
};

const isFrame = (f) => Number.isInteger(f) && f >= 0;

const inRange = (v, lo, hi) => typeof v === "number" && v >= lo && v <= hi;

/** what is wrong with a /strip request (null when nothing is). Its pictures are new files in outDir, 00000.png on. */
export const stripError = (publicDir, b) => {
  if (!Number.isInteger(b.every) || b.every < 1) return "every must be a positive integer";
  if (!inRange(b.scale, 0.05, 1)) return "scale must be from 0.05 to 1";
  if (!inRange(b.budgetMs, 1000, 900_000)) return "budgetMs must be from 1000 to 900000";
  if (b.alone !== undefined && !(Array.isArray(b.alone) && b.alone.length <= 24 && b.alone.every(isFrame))) {
    return "alone must list at most 24 non-negative whole frame numbers";
  }
  return outPathError(publicDir, b.outDir, { dir: true });
};

/** the frames a /still or /stills request draws and the file each goes to, checked; {error} when any is refused.
 *  The server writes exactly these targets, so what is checked is what is written. */
export const planRequest = (publicDir, route, b) => {
  if (route === "/still") {
    const frame = b.frame ?? 0;
    if (!isFrame(frame)) return { error: "frame must be a non-negative integer" };
    const error = outPathError(publicDir, b.out);
    return error ? { error } : { targets: [{ frame, out: b.out }] };
  }
  if (!Array.isArray(b.frames) || !b.frames.length || !b.frames.every(isFrame)) {
    return { error: "frames must be a non-empty list of non-negative integers" };
  }
  const dirError = outPathError(publicDir, b.outDir, { dir: true });
  if (dirError) return { error: dirError };
  const prefix = b.prefix ?? "f";
  if (typeof prefix !== "string") return { error: "prefix must be a string" };
  const targets = b.frames.map((frame) => ({ frame, out: path.join(b.outDir, `${prefix}${String(frame).padStart(4, "0")}.png`) }));
  const error = targets.map((t) => outPathError(publicDir, t.out)).find((e) => e);
  return error ? { error } : { targets };
};
