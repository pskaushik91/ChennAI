// Deterministic, seekable timeline for the ChennAI demo video.
//
// Everything on screen is a pure function of one clock: `seek(t)`. Animations are Web Animations
// that are created paused and positioned by `currentTime`; anything WAAPI cannot express (typed
// text, counters, image sequences) registers a tick callback. No timers, no rAF-driven state — so
// the renderer can ask for any frame in any order and get the same pixels.
(() => {
  const FPS = 30;
  const specs = [];
  const anims = [];
  const ticks = [];
  const scenes = [];
  let duration = 0;

  const EASE = {
    out: "cubic-bezier(0.16, 1, 0.3, 1)",
    soft: "cubic-bezier(0.25, 0.8, 0.25, 1)",
    inOut: "cubic-bezier(0.65, 0, 0.35, 1)",
    in: "cubic-bezier(0.6, 0, 0.9, 0.3)",
    back: "cubic-bezier(0.34, 1.4, 0.64, 1)",
    linear: "linear",
  };

  const $$ = (t, root = document) =>
    typeof t === "string" ? [...root.querySelectorAll(t)] : t instanceof Element ? [t] : [...t];
  const $ = (s, root = document) => root.querySelector(s);

  /** Queue an animation: `kf` is a WAAPI keyframe object/array, times are in seconds. */
  function A(target, kf, start, dur, o = {}) {
    $$(target).forEach((el, i) => {
      specs.push({ el, kf, start: start + (o.stagger || 0) * i, dur, ease: o.ease || EASE.out });
    });
  }

  /** Register a per-frame callback `fn(t)`. */
  const T = (fn) => ticks.push(fn);

  /** Declare a scene: its root is only displayed inside [start, end). */
  function scene(id, start, end) {
    scenes.push({ el: document.getElementById(id), start, end });
    duration = Math.max(duration, end);
  }

  // ── common moves ────────────────────────────────────────────────────────────────────────────
  const fadeUp = (t, start, dur = 0.7, o = {}) =>
    A(t, { opacity: [0, 1], transform: [`translateY(${o.y ?? 28}px)`, "translateY(0)"] }, start, dur, o);
  const fadeIn = (t, start, dur = 0.5, o = {}) => A(t, { opacity: [0, 1] }, start, dur, o);
  const fadeOut = (t, start, dur = 0.4, o = {}) =>
    A(t, { opacity: [1, 0] }, start, dur, { ease: EASE.inOut, ...o });
  const liftOut = (t, start, dur = 0.45, o = {}) =>
    A(t, { opacity: [1, 0], transform: ["translateY(0)", `translateY(${o.y ?? -24}px)`] }, start, dur,
      { ease: EASE.in, ...o });
  const pop = (t, start, dur = 0.55, o = {}) =>
    A(t, { opacity: [0, 1], transform: [`scale(${o.from ?? 0.7})`, "scale(1)"] }, start, dur,
      { ease: EASE.back, ...o });

  /** Wrap every word of [data-split] elements in a mask so lines can rise into place. */
  function splitWords(root = document) {
    $$("[data-split]", root).forEach((el) => {
      const walk = (node) => {
        [...node.childNodes].forEach((n) => {
          if (n.nodeType === 3) {
            const frag = document.createDocumentFragment();
            n.textContent.split(/(\s+)/).forEach((part) => {
              if (!part) return;
              if (/^\s+$/.test(part)) return frag.appendChild(document.createTextNode(" "));
              const w = document.createElement("span");
              w.className = "w";
              const i = document.createElement("i");
              i.textContent = part;
              w.appendChild(i);
              frag.appendChild(w);
            });
            n.replaceWith(frag);
          } else if (n.nodeType === 1 && n.tagName !== "BR") walk(n);
        });
      };
      walk(el);
    });
  }
  /** Rise the words of a split element into view. */
  const reveal = (t, start, o = {}) =>
    $$(t).forEach((el) =>
      A($$(".w > i", el), { transform: ["translateY(108%)", "translateY(0)"] }, start, o.dur ?? 0.8,
        { stagger: o.stagger ?? 0.045, ease: EASE.out }));

  /** Type `text` into `el` between start and start + text.length / cps. */
  function typewriter(el, text, start, cps = 26) {
    el = typeof el === "string" ? $(el) : el;
    T((t) => {
      const n = Math.max(0, Math.min(text.length, Math.floor((t - start) * cps)));
      if (el._n !== n) { el.textContent = text.slice(0, n); el._n = n; }
    });
    return start + text.length / cps;
  }

  /** Count a number from `from` to `to`, formatted by `fmt`. */
  function counter(el, from, to, start, dur, fmt = (v) => v.toFixed(0)) {
    el = typeof el === "string" ? $(el) : el;
    const ease = (x) => 1 - Math.pow(1 - x, 3);
    T((t) => {
      const p = Math.max(0, Math.min(1, (t - start) / dur));
      el.textContent = fmt(from + (to - from) * ease(p));
    });
  }

  /** Draw an SVG path/line on (needs pathLength="1" on the element). */
  const draw = (t, start, dur = 0.8, o = {}) =>
    A(t, { strokeDashoffset: [1, 0] }, start, dur, { ease: EASE.inOut, ...o });

  // ── build / seek ────────────────────────────────────────────────────────────────────────────
  function build() {
    // Created in chronological order: a later animation on the same property takes over with
    // fill:forwards, so before its start the earlier one still shows through.
    const seen = new WeakMap();
    specs.sort((a, b) => a.start - b.start);
    for (const s of specs) {
      const keys = Object.keys(Array.isArray(s.kf) ? Object.assign({}, ...s.kf) : s.kf)
        .filter((k) => !["offset", "easing", "composite"].includes(k));
      const had = seen.get(s.el) || new Set();
      const again = keys.some((k) => had.has(k));
      keys.forEach((k) => had.add(k));
      seen.set(s.el, had);
      const a = s.el.animate(s.kf, {
        delay: s.start * 1000,
        duration: Math.max(s.dur, 0.001) * 1000,
        fill: again ? "forwards" : "both",
        easing: s.ease,
      });
      a.pause();
      anims.push(a);
    }
  }

  function seek(t) {
    const ms = t * 1000;
    for (const a of anims) a.currentTime = ms;
    for (const s of scenes) s.el.style.display = t >= s.start && t < s.end ? "block" : "none";
    for (const f of ticks) f(t);
    window.__t = t;
  }

  window.V = { A, T, $, $$, EASE, FPS, scene, fadeUp, fadeIn, fadeOut, liftOut, pop, splitWords, reveal,
    typewriter, counter, draw, build, seek, get duration() { return duration; } };
})();
