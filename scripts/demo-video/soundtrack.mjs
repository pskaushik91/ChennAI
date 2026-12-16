// A synthesized ambient bed for the film: soft pad chords, a plucked arpeggio, a low pulse and a
// bell on each scene change. Everything is generated here from sine partials — no samples, no
// third-party audio — and every note is diatonic to D major, so it stays consonant by construction.
//
//   synth(cues) → { rate, left, right }      writeWav(path, audio)
//
// `cues` (seconds): { duration, titleAt, outroAt, accents: [t…], sections: [{ from, pluck, pulse }] }
//   titleAt   the bright progression starts here (before it: a darker two-chord intro)
//   outroAt   resolves to the home chord; arpeggio and pulse stop
//   sections  pluck is "none" | "quarter" | "eighth"; pulse is a boolean; each holds until the next
import fs from "node:fs";

const RATE = 48000;
const BAR = 2.7;                 // seconds; 4 beats ≈ 89 bpm
const BEAT = BAR / 4;
const TAU = Math.PI * 2;
const hz = (midi) => 440 * 2 ** ((midi - 69) / 12);

// voicings (MIDI): [bass, …pad notes]
const CHORDS = {
  Bm9: [35, 47, 54, 57, 61, 66],
  Gmaj7: [31, 43, 55, 59, 62, 66],
  Dadd9: [38, 50, 57, 62, 64, 66],
  A6: [37, 49, 57, 61, 64, 66],
  Bm7: [35, 47, 54, 57, 62, 66],
};
const INTRO = ["Bm9", "Gmaj7"];
const LOOP = ["Dadd9", "A6", "Bm7", "Gmaj7"];
const ARP = [1, 3, 2, 4, 3, 5, 4, 2];   // indices into a chord's pad notes, one bar of eighths

class Bus {
  constructor(n) { this.l = new Float32Array(n); this.r = new Float32Array(n); }
  add(i, v, pan = 0) {          // equal-power pan, -1 … 1
    if (i < 0 || i >= this.l.length) return;
    const a = (pan + 1) * Math.PI / 4;
    this.l[i] += v * Math.cos(a);
    this.r[i] += v * Math.sin(a);
  }
}

/** The chord sounding at each moment: an even two-chord intro, the loop, then the home chord. */
function chordPlan(cues) {
  const plan = INTRO.map((name, i) => ({ name, start: (cues.titleAt / 2) * i, end: (cues.titleAt / 2) * (i + 1) }));
  for (let t = cues.titleAt, i = 0; t < cues.outroAt; t += BAR * 2, i++) {
    plan.push({ name: LOOP[i % LOOP.length], start: t, end: Math.min(t + BAR * 2, cues.outroAt) });
  }
  plan.push({ name: "Dadd9", start: cues.outroAt, end: cues.duration });
  return plan;
}

/** Slow-attack pad: three slightly detuned sines per note, spread across the stereo field. */
function renderPad(bus, sub, plan) {
  const ATTACK = 1.5, RELEASE = 2.4;
  for (const { name, start, end } of plan) {
    const [bass, ...notes] = CHORDS[name];
    const i0 = Math.floor(start * RATE), i1 = Math.min(bus.l.length, Math.floor((end + RELEASE) * RATE));
    for (let i = i0; i < i1; i++) {
      const t = i / RATE, local = t - start;
      const env = Math.min(1, local / ATTACK) * (t > end ? Math.max(0, 1 - (t - end) / RELEASE) : 1);
      const trem = 1 + 0.08 * Math.sin(TAU * 0.13 * t);
      let l = 0, r = 0;
      for (const m of notes) {
        const f = hz(m);
        const c = Math.sin(TAU * f * t);
        l += c + Math.sin(TAU * f * 0.998 * t) + 0.18 * Math.sin(TAU * 2 * f * t);
        r += c + Math.sin(TAU * f * 1.002 * t + 1.3) + 0.18 * Math.sin(TAU * 2 * f * t + 0.7);
      }
      const g = (env * env * trem) / notes.length;
      bus.l[i] += l * g;
      bus.r[i] += r * g;
      const s = Math.sin(TAU * hz(bass) * t) * Math.min(1, local / 0.4) * (t > end ? Math.max(0, 1 - (t - end) / 0.6) : 1);
      sub.l[i] += s;
      sub.r[i] += s;
    }
  }
}

/** One plucked note: a sine with a brief brighter attack and an exponential tail. */
function pluck(bus, at, freq, vel, pan) {
  const i0 = Math.floor(at * RATE), n = Math.floor(1.4 * RATE);
  for (let k = 0; k < n; k++) {
    const t = k / RATE;
    const env = (1 - Math.exp(-t / 0.004)) * Math.exp(-t / 0.28);
    const v = Math.sin(TAU * freq * t) + 0.3 * Math.sin(TAU * 2 * freq * t) * Math.exp(-t / 0.07);
    bus.add(i0 + k, v * env * vel, pan);
  }
}

/** A soft bell: a few partials with their own decay times. */
function bell(bus, at, freq, vel) {
  const partials = [[1, 1, 1.9], [2, 0.45, 1.2], [3.01, 0.22, 0.8], [4.2, 0.1, 0.5]];
  const i0 = Math.floor(at * RATE), n = Math.floor(5 * RATE);
  for (let k = 0; k < n; k++) {
    const t = k / RATE;
    let v = 0;
    for (const [mult, amp, tau] of partials) v += amp * Math.sin(TAU * freq * mult * t) * Math.exp(-t / tau);
    bus.add(i0 + k, v * vel * (1 - Math.exp(-t / 0.006)), 0);
  }
}

/** A low, round thump: a sine whose pitch drops quickly. */
function thump(bus, at, vel) {
  const i0 = Math.floor(at * RATE), n = Math.floor(0.6 * RATE);
  let phase = 0;
  for (let k = 0; k < n; k++) {
    const t = k / RATE;
    phase += (TAU * (46 + 34 * Math.exp(-t / 0.03))) / RATE;
    bus.add(i0 + k, Math.sin(phase) * (1 - Math.exp(-t / 0.003)) * Math.exp(-t / 0.13) * vel, 0);
  }
}

/** Ping-pong echo with a darkened feedback path. */
function echo(bus, seconds, feedback, wet) {
  const d = Math.floor(seconds * RATE), n = bus.l.length;
  const wl = new Float32Array(n), wr = new Float32Array(n);
  let lpL = 0, lpR = 0;
  for (let i = d; i < n; i++) {
    lpL += 0.35 * (bus.r[i - d] + feedback * wr[i - d] - lpL);
    lpR += 0.35 * (bus.l[i - d] + feedback * wl[i - d] - lpR);
    wl[i] = lpL;
    wr[i] = lpR;
  }
  for (let i = 0; i < n; i++) { bus.l[i] += wet * wl[i]; bus.r[i] += wet * wr[i]; }
}

function sectionAt(cues, t) {
  let cur = { pluck: "none", pulse: false };
  for (const s of cues.sections) if (s.from <= t) cur = s;
  return cur;
}

/** Arpeggio and pulse on the beat grid that starts at the title. */
function renderRhythm(plucks, pulse, plan, cues) {
  const chordAt = (t) => plan.find((c) => t >= c.start && t < c.end) || plan[plan.length - 1];
  for (let step = 0, t = cues.titleAt; t < cues.outroAt - 0.05; step++, t = cues.titleAt + step * (BEAT / 2)) {
    const sec = sectionAt(cues, t);
    const onBeat = step % 2 === 0;
    if (sec.pluck === "eighth" || (sec.pluck === "quarter" && onBeat)) {
      const notes = CHORDS[chordAt(t).name].slice(1);
      const m = notes[ARP[step % ARP.length] % notes.length] + 12;
      pluck(plucks, t, hz(m), onBeat ? 1 : 0.62, step % 2 ? 0.45 : -0.45);
    }
    if (sec.pulse && onBeat) thump(pulse, t, step % 8 === 0 ? 1 : 0.6);
  }
}

export function synth(cues) {
  const n = Math.ceil(cues.duration * RATE);
  const pad = new Bus(n), sub = new Bus(n), plucks = new Bus(n), pulse = new Bus(n), bells = new Bus(n);
  const plan = chordPlan(cues);
  renderPad(pad, sub, plan);
  renderRhythm(plucks, pulse, plan, cues);
  for (const t of cues.accents) bell(bells, t, hz(t >= cues.outroAt ? 74 : 81), 1);
  echo(plucks, BEAT * 1.5, 0.38, 0.34);
  echo(bells, BEAT * 1.5, 0.3, 0.3);

  const left = new Float32Array(n), right = new Float32Array(n);
  const FADE_IN = 0.8, FADE_OUT = Math.min(3, cues.duration - cues.outroAt);
  let peak = 0;
  for (let i = 0; i < n; i++) {
    const t = i / RATE;
    const fade = Math.min(1, t / FADE_IN) * Math.min(1, (cues.duration - t) / FADE_OUT);
    const l = 0.22 * pad.l[i] + 0.04 * sub.l[i] + 0.24 * plucks.l[i] + 0.11 * pulse.l[i] + 0.07 * bells.l[i];
    const r = 0.22 * pad.r[i] + 0.04 * sub.r[i] + 0.24 * plucks.r[i] + 0.11 * pulse.r[i] + 0.07 * bells.r[i];
    left[i] = Math.tanh(l) * fade;
    right[i] = Math.tanh(r) * fade;
    peak = Math.max(peak, Math.abs(left[i]), Math.abs(right[i]));
  }
  const norm = 0.7 / peak;       // leaves headroom; finish.mjs sets the final loudness
  for (let i = 0; i < n; i++) { left[i] *= norm; right[i] *= norm; }
  return { rate: RATE, left, right };
}

export function writeWav(file, { rate, left, right }) {
  const n = left.length, buf = Buffer.alloc(44 + n * 4);
  buf.write("RIFF", 0); buf.writeUInt32LE(36 + n * 4, 4); buf.write("WAVEfmt ", 8);
  buf.writeUInt32LE(16, 16); buf.writeUInt16LE(1, 20); buf.writeUInt16LE(2, 22);
  buf.writeUInt32LE(rate, 24); buf.writeUInt32LE(rate * 4, 28); buf.writeUInt16LE(4, 32); buf.writeUInt16LE(16, 34);
  buf.write("data", 36); buf.writeUInt32LE(n * 4, 40);
  for (let i = 0; i < n; i++) {
    buf.writeInt16LE(Math.round(Math.max(-1, Math.min(1, left[i])) * 32767), 44 + i * 4);
    buf.writeInt16LE(Math.round(Math.max(-1, Math.min(1, right[i])) * 32767), 46 + i * 4);
  }
  fs.writeFileSync(file, buf);
}
