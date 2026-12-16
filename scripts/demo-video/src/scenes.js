// The film's scene clock: [id, seconds], in order. Stated once — the timeline (browser) lays scenes
// out from it, and finish.mjs (Node) derives the soundtrack cues and the short cut from it.
globalThis.SCENES = [
  ["s1", 10.8],   // the problem
  ["s2", 5],      // title
  ["s3", 22],     // the product
  ["s4", 22.6],   // how it works
  ["s5", 19.7],   // what it covers
  ["s6", 29],     // guardrails
  ["s7", 9],      // honest limits
  ["s8", 9.2],    // built to fit
  ["s9", 8.9],    // close
];
