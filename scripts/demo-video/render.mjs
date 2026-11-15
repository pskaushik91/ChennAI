// Renders the demo video frame by frame from src/index.html, then encodes with ffmpeg.
//
//   node render.mjs --out <dir> [--from 0] [--to <end>] [--fps 30] [--workers 4]
//                   [--stills 1.5,12,40] [--mp4 <file>] [--jpeg]
//
// Every frame is `seek(t)` + screenshot, so a range, a single still or the whole film give the
// same pixels. Frames go to <dir>; nothing is written inside the repo unless --mp4 points there.
import { createRequire } from "node:module";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(path.resolve(here, "../../interfaces/analyst-ui/package.json"));
const { chromium } = require("playwright");

const arg = (name, dflt) => {
  const i = process.argv.indexOf(`--${name}`);
  return i < 0 ? dflt : process.argv[i + 1];
};
const has = (name) => process.argv.includes(`--${name}`);

const OUT = path.resolve(arg("out", "./frames"));
const FPS = Number(arg("fps", 30));
const WORKERS = Number(arg("workers", 4));
const STILLS = arg("stills", null);
const JPEG = has("jpeg");
const EXT = JPEG ? "jpg" : "png";
fs.mkdirSync(OUT, { recursive: true });

const url = pathToFileURL(path.join(here, "src/index.html")).href + "?render=1";
const browser = await chromium.launch();

async function open() {
  const ctx = await browser.newContext({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  page.on("pageerror", (e) => { console.error("PAGE ERROR:", e.message); process.exitCode = 1; });
  page.on("console", (m) => { if (m.type() === "error") console.error("console:", m.text()); });
  if (has("block-fonts")) await page.route(/fonts\.(googleapis|gstatic)\.com/, (r) => r.abort());   // tests the guard
  await page.goto(url);
  await page.waitForFunction(() => window.__ready === true, null, { timeout: 120000 });
  // `document.fonts.check()` is true for a family that was never declared, so it cannot be the
  // guard: require a FontFace of each family to have actually loaded.
  const fonts = await page.evaluate(() => {
    const loaded = new Set([...document.fonts].filter((f) => f.status === "loaded").map((f) => f.family.replace(/["']/g, "")));
    return { hanken: loaded.has("Hanken Grotesk"), plex: loaded.has("IBM Plex Mono"), missing: window.__missing || [] };
  });
  if (!fonts.hanken || !fonts.plex) throw new Error(`fonts not loaded: ${JSON.stringify(fonts)}`);
  if (fonts.missing.length) throw new Error(`assets failed to load: ${fonts.missing.join(", ")}`);
  return page;
}

async function frame(page, t, file) {
  await page.evaluate((tt) => window.V.seek(tt), t);
  await page.screenshot({ path: file, type: JPEG ? "jpeg" : "png", ...(JPEG ? { quality: 92 } : {}) });
}

const first = await open();
const duration = await first.evaluate(() => window.V.duration);

if (STILLS) {
  for (const s of STILLS.split(",").map(Number)) {
    await frame(first, s, path.join(OUT, `still_${s.toFixed(2).padStart(7, "0")}.${EXT}`));
  }
  await browser.close();
  console.log(`stills written to ${OUT}`);
  process.exit(0);
}

const from = Number(arg("from", 0));
const to = Number(arg("to", duration));
const n0 = Math.round(from * FPS);
const n1 = Math.round(to * FPS);
const pages = [first, ...(await Promise.all(Array.from({ length: WORKERS - 1 }, open)))];
const t0 = Date.now();
let done = 0;
await Promise.all(pages.map(async (page, w) => {
  for (let i = n0 + w; i < n1; i += WORKERS) {
    await frame(page, i / FPS, path.join(OUT, `f_${String(i - n0).padStart(5, "0")}.${EXT}`));
    if (++done % 300 === 0) console.log(`${done}/${n1 - n0} frames`);
  }
}));
await browser.close();
console.log(`${n1 - n0} frames in ${((Date.now() - t0) / 1000).toFixed(0)}s (duration ${duration}s)`);

const mp4 = arg("mp4", null);
if (mp4) {
  execFileSync("ffmpeg", ["-loglevel", "error", "-y", "-framerate", String(FPS), "-i",
    path.join(OUT, `f_%05d.${EXT}`), "-vf", "scale=out_color_matrix=bt709:out_range=tv,setparams=colorspace=bt709:color_primaries=bt709:color_trc=iec61966-2-1:range=tv",
    "-c:v", "libx264",
    "-preset", "slow", "-crf", arg("crf", "15"), "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709",
    "-color_trc", "iec61966-2-1", "-color_range", "tv", "-movflags", "+faststart", path.resolve(mp4)], { stdio: "inherit" });
  console.log(`encoded ${path.resolve(mp4)}`);
}
