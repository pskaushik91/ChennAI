// Turns raw captures (capture.mjs output, 3x device pixels) into the 2x assets the film uses.
//   node prep-assets.mjs <heroCaptureDir> <galleryCaptureDir>
// hero = the conversation shown in the product walkthrough; gallery = the other answers.
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const [hero, gallery] = process.argv.slice(2).map((p) => path.resolve(p));
const out = path.join(path.dirname(fileURLToPath(import.meta.url)), "assets");
fs.mkdirSync(path.join(out, "type"), { recursive: true });
const rects = (dir, name) => JSON.parse(fs.readFileSync(path.join(dir, `${name}.json`), "utf8"));
const meta = {};

/** Crop `r` (CSS px of the 1280-wide capture) out of a 3x PNG and store it at 2x. */
function cut(src, dst, r) {
  const vf = (r ? `crop=${Math.round(r.width * 3)}:${Math.round(r.height * 3)}:${Math.round(r.x * 3)}:${Math.round(r.y * 3)},` : "")
    + "scale=iw*2/3:-1:flags=lanczos";
  execFileSync("ffmpeg", ["-loglevel", "error", "-y", "-i", src, "-vf", vf, path.join(out, dst)]);
}

// full-viewport screens
for (const [name, dir, file] of [
  ["ui-empty", hero, "empty"], ["ui-typed", hero, "q1-typed"], ["ui-final", hero, "q1-final"],
  ["ui-prov", hero, "q1-prov"], ["ui-fu-typed", hero, "q1b-typed"], ["ui-fu-final", hero, "q1b-final"],
  ["ui-cost", hero, "q1-cost"], ["ui-end", hero, "q1-end"], ["ui-light", gallery, "light"],
  ["ui-canvas", gallery, "canvas"], ["ui-canvas-draft", gallery, "canvas-draft"],
  ["ui-canvas-guard", gallery, "canvas-guardrails"], ["ui-canvas-settings", gallery, "canvas-settings"],
  ["ui-canvas-history-top", gallery, "canvas-history"], ["ui-canvas-history", gallery, "canvas-revision"], ["ui-edited", gallery, "q11-final"],
]) {
  cut(path.join(dir, `${file}.png`), `${name}.png`);
  meta[name] = rects(dir, file);
}
const stream = JSON.parse(fs.readFileSync(path.join(hero, "q1-stream.json"), "utf8"));
stream.notes.forEach((n, i) => cut(path.join(hero, `${n.n}.png`), `ui-stream-${i}.png`));
meta.stream = stream;

// typing: one composer clip per keystroke
const typing = JSON.parse(fs.readFileSync(path.join(hero, "q1-type.json"), "utf8"));
for (let i = 1; i <= typing.n; i++) {
  const f = String(i).padStart(3, "0");
  cut(path.join(hero, `q1-type-${f}.png`), `type/${f}.png`);
}
meta.typing = typing;

// the grounding-audit modal, whole
const audit = rects(hero, "q1-audit-tall").auditModal;
cut(path.join(hero, "q1-audit-tall.png"), "audit.png", audit);
meta.audit = { width: audit.width, height: audit.height };

// answer cards: question + answer, cropped out of the tall capture
for (const [name, dir, id] of [
  ["card-followup", hero, "q1b"], ["card-rank", gallery, "q2"], ["card-breach", gallery, "q3"],
  ["card-rwa", gallery, "q4"], ["card-release", gallery, "q5"], ["card-ambig", gallery, "q6"],
  ["card-stale", gallery, "q7"], ["card-stress", gallery, "q8"],
  ["card-trend", gallery, "q9"], ["card-fx", gallery, "q10"],
]) {
  const r = rects(dir, `${id}-tall`);
  const y = r.user.y - 12;
  const box = { x: 243, y, width: 1026, height: r.assistant.y + r.assistant.height + 12 - y };
  cut(path.join(dir, `${id}-tall.png`), `${name}.png`, box);
  meta[name] = { width: box.width, height: box.height };
}

fs.writeFileSync(path.join(out, "meta.js"), `window.META = ${JSON.stringify(meta, null, 1)};\n`);
console.log("assets written to", out);
