// Turns rendered frames into the deliverables: the full film and a short cut, each with and
// without the synthesized soundtrack.
//
//   node finish.mjs --frames <dir of f_%05d.png from render.mjs> [--out out] [--fps 30]
//
// The short cut is an edit of the same frames: ranges of the film joined by brief dissolves. Ranges
// are given relative to scene starts, so they survive a change to another scene's length.
import { execFileSync, spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { synth, writeWav } from "./soundtrack.mjs";
import "./src/scenes.js";

const here = path.dirname(fileURLToPath(import.meta.url));
const arg = (name, dflt) => {
  const i = process.argv.indexOf(`--${name}`);
  return i < 0 ? dflt : process.argv[i + 1];
};
const FRAMES = path.resolve(arg("frames", "./frames"));
const OUT = path.resolve(arg("out", path.join(here, "out")));
const FPS = Number(arg("fps", 30));
const DISSOLVE = 0.2;
const TARGET_LUFS = -18, MAX_PEAK_DB = -1.5;
fs.mkdirSync(OUT, { recursive: true });

// scene start times
const START = {};
let total = 0;
for (const [id, len] of globalThis.SCENES) { START[id] = total; total += len; }

// The short cut: [scene, from, to] in seconds from that scene's start.
const SHORT = [
  ["s1", 2.2, 10.35],    // the question, six systems, the guess
  ["s2", 0, 3.7],        // title
  ["s3", 1.0, 5.5],      // ask in plain English
  ["s3", 7.8, 18.5],     // progress, answer, WARNING badge, provenance
  ["s3", 21.4, 25.3],    // the running API cost
  ["s4", 4.0, 11.8],     // orchestrator routes; specialists fetch through the gateway
  ["s4", 19.5, 22.1],    // the whole platform
  ["s5", 1.3, 3.2],      // rankings
  ["s5", 9.3, 13.2],     // breaches, RWA
  ["s6", 0.2, 4.3],      // guardrails: tool-first
  ["s6", 13.6, 19.3],    // code-computed severity, provenance
  ["s6", 22.8, 27.9],    // the grounding audit
  ["s7", 0.2, 5.0],      // honest limits
  ["sc", 0.3, 7.4],      // agent canvas: the tree, changing a model
  ["sc", 7.7, 10.9],     // locked safety rules
  ["sc", 14.5, 17.7],    // history and revert
  ["s9", 0.2, 8.2],      // close
];
// how busy the music is in each scene
const MOOD = {
  s2: { pluck: "quarter", pulse: false }, s3: { pluck: "quarter", pulse: true },
  s4: { pluck: "eighth", pulse: true }, s5: { pluck: "eighth", pulse: true },
  s6: { pluck: "eighth", pulse: true }, s7: { pluck: "quarter", pulse: false },
  s8: { pluck: "eighth", pulse: true },
  sc: { pluck: "eighth", pulse: true },
};

const COLOUR = "scale=out_color_matrix=bt709:out_range=tv,setparams=colorspace=bt709:color_primaries=bt709:color_trc=iec61966-2-1:range=tv";
const ENCODE = ["-c:v", "libx264", "-preset", "slow", "-crf", arg("crf", "15"), "-pix_fmt", "yuv420p",
  "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "iec61966-2-1", "-color_range", "tv", "-movflags", "+faststart"];
const ffmpeg = (args) => execFileSync("ffmpeg", ["-loglevel", "error", "-y", ...args], { stdio: "inherit" });
const pattern = path.join(FRAMES, "f_%05d.png");

/** Cues for the music from a list of [sceneId, timeInCut] scene entries. */
function cues(entries, duration) {
  const at = Object.fromEntries(entries);
  return {
    duration,
    titleAt: at.s2,
    outroAt: at.s9,
    accents: entries.filter(([id]) => id !== "s1").map(([, t]) => t),
    sections: entries.filter(([id]) => MOOD[id]).map(([id, t]) => ({ from: t, ...MOOD[id] })),
  };
}

/** Integrated loudness and true peak of a WAV, via ffmpeg's EBU R128 meter. */
function measure(wav) {
  const r = spawnSync("ffmpeg", ["-hide_banner", "-nostats", "-i", wav, "-af", "ebur128=peak=true", "-f", "null", "-"], { encoding: "utf8" });
  const summary = r.stderr.slice(r.stderr.lastIndexOf("Summary:"));
  const num = (re) => Number(summary.match(re)[1]);
  return { lufs: num(/I:\s+(-?[\d.]+) LUFS/), peak: num(/Peak:\s+(-?[\d.]+) dBFS/), lra: num(/LRA:\s+(-?[\d.]+) LU/) };
}

/** Synthesize the bed for `cueSheet`, then mux it under `video` at the target loudness. */
function score(video, cueSheet, name) {
  const wav = path.join(OUT, `${name}.wav`);
  writeWav(wav, synth(cueSheet));
  const m = measure(wav);
  const gain = Math.min(TARGET_LUFS - m.lufs, MAX_PEAK_DB - m.peak);
  const dst = path.join(OUT, `${name}.mp4`);
  ffmpeg(["-i", video, "-i", wav, "-filter:a", `volume=${gain.toFixed(2)}dB`, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", dst]);
  console.log(`${name}.mp4  music ${(m.lufs + gain).toFixed(1)} LUFS, peak ${(m.peak + gain).toFixed(1)} dBFS, LRA ${m.lra} LU`);
  return dst;
}

// ── full film ───────────────────────────────────────────────────────────────────────────────
const fullSilent = path.join(OUT, "chennai-demo-silent.mp4");
ffmpeg(["-framerate", String(FPS), "-i", pattern, "-vf", COLOUR, ...ENCODE, fullSilent]);
score(fullSilent, cues(Object.entries(START), total), "chennai-demo");

// ── short cut ───────────────────────────────────────────────────────────────────────────────
const segs = SHORT.map(([id, from, to]) => {
  const a = Math.round((START[id] + from) * FPS), b = Math.round((START[id] + to) * FPS);
  return { id, a, len: (b - a) / FPS };
});
const inputs = segs.flatMap((s) => ["-framerate", String(FPS), "-start_number", String(s.a), "-t", s.len.toFixed(5), "-i", pattern]);
let graph = "", merged = segs[0].len, last = "0:v";
const entries = [[segs[0].id, 0]];
segs.slice(1).forEach((s, i) => {
  const offset = merged - DISSOLVE;
  if (s.id !== segs[i].id) entries.push([s.id, offset]);
  graph += `[${last}][${i + 1}:v]xfade=transition=fade:duration=${DISSOLVE}:offset=${offset.toFixed(5)}[x${i + 1}];`;
  last = `x${i + 1}`;
  merged += s.len - DISSOLVE;
});
graph += `[${last}]fade=t=out:st=${(merged - 0.5).toFixed(3)}:d=0.5,${COLOUR}[v]`;
const shortSilent = path.join(OUT, "chennai-demo-short-silent.mp4");
ffmpeg([...inputs, "-filter_complex", graph, "-map", "[v]", ...ENCODE, shortSilent]);
score(shortSilent, cues(entries, merged), "chennai-demo-short");
console.log(`full ${total.toFixed(1)}s, short ${merged.toFixed(1)}s → ${OUT}`);
