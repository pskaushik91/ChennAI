// The film itself: nine scenes on one clock. Every figure, tool name and screen shown comes from a
// real run of the app (assets/responses-*.json, assets/*.png) or from the repo's own contracts.
(() => {
  const { A, T, $, $$, EASE, scene, fadeUp, fadeIn, fadeOut, liftOut, pop, reveal, typewriter, draw } = V;
  const M = window.META;
  const el = (tag, cls, html = "") => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    e.innerHTML = html;
    return e;
  };
  const svg = (tag, attrs) => {
    const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    return e;
  };
  /** Pop a brand diamond (it carries its own 45° rotation, so the scale must keep it). */
  const popD = (t, start, o = {}) =>
    A(t, { opacity: [0, 1], transform: ["rotate(45deg) scale(0.2)", "rotate(45deg) scale(1)"] }, start, 0.6,
      { ease: EASE.back, ...o });
  const COLORS = { amber: "#ecad0a", blue: "#209dd7", purple: "#9a63c4" };

  // scene clock: [id, seconds]
  const LENGTHS = globalThis.SCENES;
  const S = {};
  let acc = 0;
  for (const [id, len] of LENGTHS) { S[id] = acc; scene(id, acc, acc + len); acc += len; }
  const END = acc;

  V.splitWords();

  // ── persistent chrome ───────────────────────────────────────────────────────────────────────
  T((t) => $("#gridfill").setAttribute("transform", `translate(${-((t * 3) % 48)} ${-((t * 2) % 48)})`));
  [["s1", "THE PROBLEM"], ["s3", "THE PRODUCT"], ["s4", "HOW IT WORKS"], ["s5", "WHAT IT COVERS"],
    ["s6", "GUARDRAILS"], ["s7", "HONEST LIMITS"], ["sc", "AGENT CANVAS"], ["s8", "BUILT TO FIT"]].forEach(([id, label], i) => {
    const c = el("div", "chap", `<b>0${i + 1}</b>${label}`);
    $("#chapters").appendChild(c);
    const len = LENGTHS.find((l) => l[0] === id)[1];
    fadeIn(c, S[id] + 0.3, 0.6);
    fadeOut(c, S[id] + len - 0.6, 0.4);
  });
  fadeIn("#foot .notice", 0.4, 0.8);
  fadeIn("#foot .mini", S.s3 + 0.4, 0.8);
  fadeOut("#foot .notice, #foot .mini", S.s9 - 0.5, 0.4);

  // ── 1 · the problem ─────────────────────────────────────────────────────────────────────────
  (() => {
    const t0 = S.s1;
    const SYS = [
      [130, 140, "amber", "MadRisk Credit", "Exposure & NSE", "nse_usd   144,000,000"],
      [760, 74, "blue", "Stress Analyzer", "Stress scenarios", "SCN-2008-REPLAY   +48.0%"],
      [1390, 140, "purple", "LimMon", "Limits & breaches", "PRD-FXD   HARD   BREACH"],
      [130, 590, "blue", "Marina", "Capital, RWA & VaR", "CET1 13.2%   RWA 285.4bn"],
      [760, 676, "purple", "JIRA / Confluence", "Tickets & releases", "CHEN-741   BLOCKED"],
      [1390, 590, "amber", "Atlas Lineage", "Definitions & lineage", "ATTR-NSE  ←  SLAM Feed"],
    ];
    const lines = $("#s1-lines");
    SYS.forEach(([x, y, c, name, title, frag]) => {
      const card = el("div", "sys", `<div class="n"><i class="d ${c}"></i>${name}</div><div class="t">${title}</div>
        <div class="f">${frag}</div><div class="x">✕ out of reach</div>`);
      card.style.left = x + "px"; card.style.top = y + "px";
      $("#s1-cards").appendChild(card);
      const d = `M960,450 L${x + 200},${y + 74}`;
      lines.appendChild(svg("path", { d, pathLength: 1 }));
      lines.appendChild(svg("path", { d, pathLength: 1, class: "r" }));
    });
    reveal(".s1-kicker", t0 + 0.3);
    const c = "translate(-50%, -50%)";
    A(".s1-pill", { opacity: [0, 1], transform: [`${c} scale(0.92)`, `${c} scale(1)`] }, t0 + 0.9, 0.7);
    typewriter(".s1-q", "Is Northwind within its limits?", t0 + 1.3, 19);
    fadeOut(".s1-kicker", t0 + 3.2, 0.4);
    A(".s1-pill", { transform: [`${c} scale(1)`, `${c} translateY(-20px) scale(0.6)`] }, t0 + 3.4, 0.9, { ease: EASE.inOut });
    draw("#s1-lines path:not(.r)", t0 + 3.7, 0.9, { stagger: 0.05 });
    pop(".sys", t0 + 3.9, 0.6, { stagger: 0.11, from: 0.85 });
    reveal(".s1-cap.c1", t0 + 5.0);
    // the turn: nothing a generic assistant can reach
    fadeOut(".s1-cap.c1", t0 + 7.3, 0.3);
    fadeOut("#s1-lines path:not(.r)", t0 + 7.3, 0.4);
    fadeIn("#s1-lines path.r", t0 + 7.4, 0.4);
    fadeOut(".sys .f", t0 + 7.3, 0.3);
    fadeIn(".sys .x", t0 + 7.5, 0.3, { stagger: 0.05 });
    A(".sys", { borderColor: ["#29313b", "rgba(229,72,77,0.5)"] }, t0 + 7.4, 0.4);
    reveal(".s1-cap.c2", t0 + 7.7);
    A(".s1-guess", { opacity: [0, 1], transform: ["translate(-50%, 18px)", "translate(-50%, 0)"] }, t0 + 8.6, 0.6, { ease: EASE.back });
    // collapse into the mark
    A(".sys", { opacity: [1, 0], transform: ["scale(1)", "scale(0.8)"] }, t0 + 10.2, 0.45, { ease: EASE.in, stagger: 0.03 });
    fadeOut("#s1-lines path.r", t0 + 10.15, 0.3);
    fadeOut(".s1-pill", t0 + 10.2, 0.4);
    fadeOut(".s1-guess", t0 + 10.2, 0.4);
    fadeOut(".s1-cap.c2", t0 + 10.25, 0.4);
  })();

  // ── 2 · title ───────────────────────────────────────────────────────────────────────────────
  (() => {
    const t0 = S.s2;
    popD("#s2 .mark .d", t0 + 0.1, { stagger: 0.1 });
    reveal("#s2 .word", t0 + 0.35, { dur: 0.9 });
    reveal(".s2-tag", t0 + 1.0);
    fadeUp(".s2-sub > *", t0 + 1.9, 0.6, { stagger: 0.1, y: 12 });
    liftOut("#s2 .logo, .s2-tag, .s2-sub", t0 + 4.45, 0.45, { stagger: 0.05 });
  })();

  // ── 3 · the product ─────────────────────────────────────────────────────────────────────────
  (() => {
    const t0 = S.s3;
    const K = 1440 / 1280;            // capture CSS px → on-stage px
    const OX = 241.5, OY = 107.5;     // stage position of the capture's top-left
    const view = $("#view");
    const imgs = {};
    const add = (key, src) => {
      const i = el("img");
      i.src = `../assets/${src}.png`;
      i.style.opacity = 0;
      view.appendChild(i);
      imgs[key] = i;
    };
    add("empty", "ui-empty");
    M.stream.notes.forEach((_, i) => add(`stream${i}`, `ui-stream-${i}`));
    add("final", "ui-final");
    add("end", "ui-end");
    add("prov", "ui-prov");
    add("cost", "ui-cost");
    const tb = M.typing.box;
    const typeImgs = [];
    for (let i = 1; i <= M.typing.n; i++) {
      const im = el("img", "type");
      im.src = `../assets/type/${String(i).padStart(3, "0")}.png`;
      Object.assign(im.style, { left: tb.x * K + "px", top: tb.y * K + "px", width: tb.width * K + "px", opacity: 0 });
      view.appendChild(im);
      typeImgs.push(im);
    }
    const ring = (r, pad = 7) => {
      const e = el("div", "ring");
      Object.assign(e.style, { left: (r.x - pad) * K + "px", top: (r.y - pad) * K + "px",
        width: (r.width + pad * 2) * K + "px", height: (r.height + pad * 2) * K + "px" });
      view.appendChild(e);
      return e;
    };

    const TYPE0 = 1.2, TYPE1 = 4.2, ENTER = 4.5, FINAL = ENTER + 4.8, ENDAT = 15.55, PROV = 18.6;
    const streamAt = [0, 0.25, 0.7, 2.0, 3.1, 4.0].map((d) => ENTER + d);
    T((t) => {
      const L = t - t0;
      let key = "empty";
      if (L >= ENDAT) key = "end";
      else if (L >= FINAL) key = "final";
      else if (L >= ENTER) key = `stream${streamAt.filter((s) => s <= L).length - 1}`;
      for (const k in imgs) if (k !== "prov" && k !== "cost") imgs[k].style.opacity = k === key ? 1 : 0;
      const n = L >= ENTER ? 0 : Math.max(0, Math.min(M.typing.n, Math.floor(((L - TYPE0) / (TYPE1 - TYPE0)) * M.typing.n)));
      typeImgs.forEach((im, i) => { im.style.opacity = i === n - 1 ? 1 : 0; });
    });
    fadeIn(imgs.prov, t0 + PROV + 0.25, 0.2);
    const COST = 21.5;
    fadeIn(imgs.cost, t0 + COST + 0.3, 0.3);

    // camera: bring a capture point to (960, ty) at scale s
    const at = (cx, cy, s, ty) => `translate(${960 - (OX + cx * K) * s}px, ${ty - (OY + cy * K) * s}px) scale(${s})`;
    const HOME = "translate(0px, 0px) scale(1)";
    const MACRO = at(756, 655, 1.5, 470);     // the composer, alone, centre stage
    // the cost figure and its hovered breakdown, framed together
    const cb = M["ui-cost"].cost, tip = M["ui-cost"].costTip || cb;
    const cx0 = Math.min(cb.x, tip.x), cy0 = Math.min(cb.y, tip.y);
    const cx1 = Math.max(cb.x + cb.width, tip.x + tip.width), cy1 = Math.max(cb.y + cb.height, tip.y + tip.height);
    const costZoom = Math.min(2.4, 1500 / ((cx1 - cx0) * K), 700 / ((cy1 - cy0) * K));
    const costView = at((cx0 + cx1) / 2, (cy0 + cy1) / 2, costZoom, 450);
    const moves = [
      [ENTER, at(756, 230, 1.5, 400), 1.0],
      [FINAL - 0.1, HOME, 0.9],
      [11.9, at(M["ui-final"].badge.x + 390, M["ui-final"].badge.y + 150, 1.7, 430), 1.0],
      [15.3, at(756, M["ui-end"].provenance.y - 12, 1.55, 470), 1.0],
      [PROV, at(756, 400, 1.28, 450), 0.9],
      [COST, costView, 1.0],
    ];
    let prev = MACRO;
    for (const [L, to, dur] of moves) {
      A("#cam", { transform: [prev, to] }, t0 + L, dur, { ease: EASE.inOut });
      prev = to;
    }
    // open on the real composer through a lens, then let the whole app in when the question is sent
    reveal(".s3-lead h2", t0 + 0.3);
    fadeUp(".s3-lead p", t0 + 0.9, 0.5, { y: 12 });
    A("#lens", { opacity: [0, 1], transform: ["translateY(24px)", "translateY(0)"] }, t0 + 0.5, 0.7);
    liftOut(".s3-lead", t0 + ENTER - 0.25, 0.35);
    A("#lens", { clipPath: ["inset(400px 96px 540px 96px round 14px)", "inset(0px 0px 0px 0px round 0px)"] }, t0 + ENTER, 0.9, { ease: EASE.inOut });
    fadeIn("#s3-band", t0 + ENTER + 0.2, 0.5);
    A("#s3 .browser", { opacity: [1, 0], transform: ["translateY(0) scale(1)", "translateY(-30px) scale(0.97)"] }, t0 + 25.2, 0.5, { ease: EASE.in });

    const r1 = ring(M["ui-final"].badge);
    pop(r1, t0 + 12.7, 0.5, { from: 1.25 });
    fadeOut(r1, t0 + 15.1, 0.3);
    const r2 = ring(M["ui-end"].provenance, 5);
    pop(r2, t0 + 16.2, 0.5, { from: 1.04 });
    fadeOut(r2, t0 + 18.4, 0.3);
    const r3 = ring(cb, 6);
    pop(r3, t0 + COST + 1.1, 0.5, { from: 1.2 });
    fadeOut(r3, t0 + 24.9, 0.3);

    const caps = $$("#s3-caps .cap");
    [[ENTER + 0.4, FINAL - 0.2], [FINAL + 0.2, 11.8], [12.1, 15.2], [15.5, 18.5], [18.8, 21.3], [21.8, 25.2]].forEach(([a, b], i) => {
      reveal(caps[i], t0 + a, { dur: 0.7, stagger: 0.035 });
      fadeOut(caps[i], t0 + b, 0.25);
    });
    fadeIn("#s3-caps small", t0 + ENTER + 1.1, 0.5);
    fadeOut("#s3-band", t0 + 25.3, 0.4);
  })();

  // ── 4 · how it works ────────────────────────────────────────────────────────────────────────
  (() => {
    const t0 = S.s4;
    const NW = 172, X0 = 700, GAP = (1140 - 6 * NW) / 5;
    const cx = (i) => X0 + i * (NW + GAP) + NW / 2;
    const nodes = $("#s4-nodes"), lines = $("#s4-lines");
    const node = (cls, x, y, w, h, html) => {
      const n = el("div", `node ${cls}`, html);
      Object.assign(n.style, { left: x + "px", top: y + "px", width: w + "px", height: h + "px" });
      nodes.appendChild(n);
      return n;
    };
    const line = (d) => {
      const base = svg("path", { d });
      lines.appendChild(base);
      return { d, base };
    };
    const light = (ln, color, start, dur = 0.6) => {
      const p = svg("path", { d: ln.d, pathLength: 1, class: `on ${color}` });
      lines.appendChild(p);
      draw(p, start, dur);
    };
    const pulse = (d, start, dur = 0.7, color = "") => {
      const p = el("div", `pulse ${color}`);
      p.style.offsetPath = `path("${d}")`;
      nodes.appendChild(p);
      A(p, [{ offsetDistance: "0%", opacity: 0 }, { opacity: 1, offset: 0.15 }, { opacity: 1, offset: 0.85 },
        { offsetDistance: "100%", opacity: 0 }], start, dur, { ease: EASE.inOut });
    };
    const lit = (n, color, start) => {
      const soft = { amber: "rgba(236,173,10,0.10)", blue: "rgba(32,157,215,0.12)", purple: "rgba(117,57,145,0.20)" }[color];
      A(n, { opacity: [0.42, 1], borderColor: ["#3a4048", COLORS[color]], backgroundColor: ["#14181d", soft],
        transform: ["scale(0.96)", "scale(1)"] }, start, 0.55, { ease: EASE.back });
    };

    const QY = 104, OY = 232, SY = 440, GY = 640, YY = 836;
    const q = node("q", 960, QY, 620, 64, `<span class="y">YOU</span><span class="l">Is Northwind within its limits?</span>`);
    const ans = node("ans", 890, QY, 760, 64, `<span class="badge warning">WARNING</span><span class="l">Utilization 88.9%</span>
      <span class="tag">lms · madrisk-credit · as of 2026-07-01 · COMPLETE</span>`);
    const orch = node("lg", 1090, OY, 360, 92, `<span class="l">Orchestrator</span><span class="s">routes · decomposes · synthesizes</span>`);
    const evalr = node("", 700, OY, 290, 92, `<span class="l">Grounding evaluator</span><span class="s">independent model</span>`);
    const atl = node("", 1550, OY, 290, 92, `<span class="l">Atlatica</span><span class="s">definitions · entities · lineage</span>`);
    const SPEC = ["NSE / Stress", "LimMon Limits", "Capital &amp; RWA", "GSST / HVAR", "JIRA", "Release Notes"];
    const SYSN = ["MadRisk Credit", "Stress Analyzer", "LimMon", "Marina", "JIRA / Confluence", "Atlas Lineage"];
    const spec = SPEC.map((s, i) => node("", cx(i) - NW / 2, SY, NW, 96, `<span class="l">${s}</span><span class="s">specialist</span>`));
    const gw = node("lg", X0, GY, 1140, 88, `<span class="l">Shared MCP gateway</span><span class="s">22 governed tools · schema-checked · stdio + HTTP</span>`);
    const sys = SYSN.map((s, i) => node("", cx(i) - NW / 2, YY, NW, 96, `<span class="l" style="font-size:19px">${s}</span><span class="s">source system</span>`));

    const lQ = line(`M1270,${QY + 64} L1270,${OY}`);
    const lOS = spec.map((_, i) => line(`M1270,${OY + 92} C1270,${OY + 160} ${cx(i)},${SY - 70} ${cx(i)},${SY}`));
    const lSG = spec.map((_, i) => line(`M${cx(i)},${SY + 96} L${cx(i)},${GY}`));
    const lGY = sys.map((_, i) => line(`M${cx(i)},${GY + 88} L${cx(i)},${YY}`));
    const lE = line(`M1090,${OY + 46} L990,${OY + 46}`);
    const lA = line(`M1450,${OY + 46} L1550,${OY + 46}`);
    const tool = (text, x, y) => {
      const w = el("div", "toolwrap", `<div class="tool">${text}</div>`);
      w.style.left = x + "px"; w.style.top = y + "px";
      nodes.appendChild(w);
      return w.firstChild;
    };
    const tool0 = tool("credit_risk.get_nse", cx(0), (SY + 96 + GY) / 2);
    const tool1 = tool("limits.get_status", cx(1) + 6, (SY + 96 + GY) / 2);
    const res = tool("“Northwind” → COR_017_NYC", 1695, OY + 132);
    res.style.color = "#b98fdc"; res.style.borderColor = "rgba(154,99,196,0.6)";
    const verdict = tool("Grounding checked", 845, OY + 132);
    Object.assign(verdict.style, { color: "#b98fdc", borderColor: "#9a63c4", borderRadius: "999px",
      background: "#0d1013", fontFamily: "inherit", fontWeight: 600, fontSize: "16px" });

    // the whole platform appears dimmed; the steps then light the path one question takes
    const all = [orch, evalr, atl, ...spec, gw, ...sys];
    A(all, { opacity: [0, 0.42], transform: ["translateY(14px)", "translateY(0)"] }, t0 + 0.2, 0.7, { stagger: 0.035 });
    fadeIn($$("path", lines).filter((p) => !p.classList.contains("on")), t0 + 0.5, 0.8);

    const steps = $$("#s4-steps .step");
    const stepAt = [0.6, 4.0, 7.8, 12.2, 16.0, 19.5, 22.6];
    steps.forEach((s, i) => {
      const a = t0 + stepAt[i];
      const b = t0 + stepAt[i + 1] - 0.35;
      if ($("b", s)) fadeIn($("b", s), a, 0.4);
      reveal($("h3", s), a + 0.05, { dur: 0.7, stagger: 0.05 });
      if ($("p", s)) fadeUp($("p", s), a + 0.6, 0.6, { y: 14 });
      fadeOut(s, b, 0.3);
    });

    // 01 — ask
    pop(q, t0 + 0.8, 0.6, { from: 0.9 });
    pulse(lQ.d, t0 + 2.6, 0.7, "blue");
    // 02 — route
    lit(orch, "blue", t0 + 3.2);
    light(lOS[0], "blue", t0 + 4.7, 0.8);
    light(lOS[1], "blue", t0 + 4.85, 0.8);
    lit(spec[0], "purple", t0 + 5.4);
    lit(spec[1], "purple", t0 + 5.55);
    // 03 — fetch through the gateway
    light(lSG[0], "amber", t0 + 8.0, 0.5);
    light(lSG[1], "amber", t0 + 8.1, 0.5);
    lit(gw, "amber", t0 + 8.4);
    pop(tool0, t0 + 8.7, 0.5);
    pop(tool1, t0 + 8.9, 0.5);
    light(lGY[0], "amber", t0 + 9.3, 0.5);
    light(lGY[2], "amber", t0 + 9.4, 0.5);
    lit(sys[0], "amber", t0 + 9.7);
    lit(sys[2], "amber", t0 + 9.8);
    const up = (i, j, start) => {
      pulse(`M${cx(j)},${YY} L${cx(j)},${GY + 88}`, start, 0.5);
      pulse(`M${cx(i)},${GY} L${cx(i)},${SY + 96}`, start + 0.45, 0.5);
      pulse(`M${cx(i)},${SY} C${cx(i)},${SY - 70} 1270,${OY + 160} 1270,${OY + 92}`, start + 0.9, 0.7);
    };
    up(0, 0, t0 + 10.3);
    up(1, 2, t0 + 10.45);
    // 04 — meaning
    light(lA, "purple", t0 + 12.4, 0.5);
    lit(atl, "purple", t0 + 12.7);
    pop(res, t0 + 13.4, 0.5);
    // 05 — check and answer
    light(lE, "purple", t0 + 16.2, 0.5);
    lit(evalr, "purple", t0 + 16.5);
    pop(verdict, t0 + 17.1, 0.5);
    pulse(`M1270,${OY} L1270,${QY + 64}`, t0 + 17.4, 0.6);
    fadeOut(q, t0 + 17.7, 0.3);
    pop(ans, t0 + 17.9, 0.6, { from: 0.9 });
    // finale — everything it can reach
    [2, 3, 4, 5].forEach((i, k) => {
      light(lOS[i], "blue", t0 + 19.6 + k * 0.08, 0.6);
      lit(spec[i], "purple", t0 + 20.0 + k * 0.08);
      light(lSG[i], "amber", t0 + 20.2 + k * 0.08, 0.4);
    });
    [1, 3, 4, 5].forEach((i, k) => {
      light(lGY[i], "amber", t0 + 20.5 + k * 0.08, 0.4);
      lit(sys[i], "amber", t0 + 20.8 + k * 0.08);
    });
    fadeOut("#s4-nodes, #s4-lines", t0 + 22.15, 0.4);
  })();

  // ── 5 · what it covers ──────────────────────────────────────────────────────────────────────
  (() => {
    const t0 = S.s5;
    const NAMES = ["NSE / Stress", "LimMon Limits", "Capital & RWA", "GSST / HVAR", "JIRA", "Release Notes"];
    const chips = NAMES.map((n) => { const c = el("span", "", n); $("#s5-chips").appendChild(c); return c; });
    const CARDS = [
      ["card-rank", "NSE / STRESS", "Rankings and tables,<br>with exact math", [0]],
      ["card-stress", "NSE / STRESS", "Stress scenarios,<br>against live exposure", [0]],
      ["card-trend", "NSE / STRESS", "Trends across<br>reporting dates", [0]],
      ["card-fx", "MULTI-CURRENCY", "Native currency, USD<br>and the FX rate used", [0]],
      ["card-breach", "LIMMON LIMITS", "Portfolio-wide<br>breach sweeps", [1]],
      ["card-rwa", "CAPITAL & RWA", "RWA movement,<br>driver by driver", [2]],
      ["card-stale", "GSST / HVAR", "Portfolio VaR, with<br>data-quality flags", [3]],
      ["card-release", "JIRA + RELEASE NOTES", "Blockers and<br>release status", [4, 5]],
      ["card-followup", "FOLLOW-UPS", "Context carries across<br>the conversation", [0, 1]],
    ];
    const WIN_H = 700, SCALE = 1490 / 1026, FIRST = 1.3, EACH = 2.0;
    reveal(".s5-title", t0 + 0.2);
    fadeUp(chips, t0 + 0.7, 0.5, { stagger: 0.07, y: 12 });
    const OFF = { borderColor: "#3a4048", color: "#99a3ae", backgroundColor: "#14181d" };
    const ON = { borderColor: "#ecad0a", color: "#eaeef3", backgroundColor: "rgba(236,173,10,0.13)" };
    CARDS.forEach(([asset, small, text, on], i) => {
      const a = t0 + FIRST + i * EACH, b = a + EACH;
      const h = M[asset].height * SCALE;
      const card = el("div", "card", `<img src="../assets/${asset}.png" alt="">`);
      card.style.height = Math.min(WIN_H, h) + "px";
      $("#s5-win").appendChild(card);
      const lab = el("div", "lab", `<small>${small}</small><span>${text}</span>`);
      $("#s5-labels").appendChild(lab);
      A(card, { opacity: [0, 1], transform: ["translateX(70px)", "translateX(0)"] }, a, 0.55);
      A(card, { opacity: [1, 0], transform: ["translateX(0)", "translateX(-60px)"] }, b - 0.3, 0.28, { ease: EASE.in });
      if (h > WIN_H) {
        A($("img", card), { transform: ["translateY(0)", `translateY(${-Math.min(h - WIN_H, 300)}px)`] }, a + 0.5, EACH - 0.85, { ease: EASE.inOut });
      }
      fadeUp(lab, a + 0.05, 0.5, { y: 14 });
      fadeOut(lab, b - 0.3, 0.25);
      on.forEach((c) => {
        A(chips[c], { borderColor: [OFF.borderColor, ON.borderColor], color: [OFF.color, ON.color], backgroundColor: [OFF.backgroundColor, ON.backgroundColor] }, a, 0.35);
        A(chips[c], { borderColor: [ON.borderColor, OFF.borderColor], color: [ON.color, OFF.color], backgroundColor: [ON.backgroundColor, OFF.backgroundColor] }, b - 0.2, 0.3);
      });
    });
    fadeOut(".s5-title, .s5-chips", t0 + FIRST + CARDS.length * EACH - 0.3, 0.3);
  })();

  // ── 6 · guardrails ──────────────────────────────────────────────────────────────────────────
  (() => {
    const t0 = S.s6;
    const CTL = [
      ["RUNTIME GUARD", "Tool-first", "Every live figure comes from a real system call.",
        `<div class="row" style="top:44px"><span>credit_risk.get_nse(COR_017_NYC)</span><span class="arrow">→</span><span class="ok">ok · schema valid</span></div>
         <div class="row" style="top:128px"><span class="big">88.9%</span><span class="dim">from MadRisk Credit, this turn</span><span class="strike" style="margin-left:auto">model memory</span></div>`],
      ["CONTRACTS", "Schema-validated", "Malformed responses are rejected before an agent sees them.",
        `<pre>{<br>  <span>"nse_usd": <b>144000000</b>,      <i class="ok" style="font-style:normal">✓ number</i></span><br>  <span>"limit_usd": <b>"n/a"</b>            <i class="bad" style="font-style:normal">✕ expected number</i></span><br>}</pre>
         <div class="row" style="top:186px"><span class="bad">MALFORMED_UPSTREAM</span><span class="dim">rejected, never passed through</span></div>`],
      ["TOOL SCOPE", "Narrow specialists", "Each agent sees only its own domain's tools.",
        `<div class="row" style="top:30px;gap:12px"><span class="cell">NSE / Stress</span><span class="cell on" style="border-color:#ecad0a">LimMon Limits</span><span class="cell">Capital &amp; RWA</span><span class="cell">GSST / HVAR</span><span class="cell">JIRA</span><span class="cell">Release Notes</span></div>
         <div class="row" style="top:112px"><span class="ok">limits.get_status</span><span class="ok">limits.get_breaches</span><span class="ok">limits.get_limit_audit</span></div>
         <div class="row" style="top:180px"><span class="strike">credit_risk.*</span><span class="strike">stress.*</span><span class="strike">work.*</span><span class="dim">out of scope</span></div>`],
      ["CALCULATE TOOL", "Exact math", "Aggregates run through a calculator, not the model.",
        `<div class="row" style="top:44px"><span class="dim">calculate(</span><span>144000000 / 162000000 * 100</span><span class="dim">)</span><span class="arrow">→</span><span class="ok">88.8889</span></div>
         <div class="row" style="top:128px"><span class="big">88.9%</span><span class="dim">computed over the returned rows, not recalled</span></div>`],
      ["THRESHOLDS IN CODE", "Code-computed severity", "WARNING and BREACH are computed from the numbers.",
        `<div class="lbl" style="left:36px;top:26px">Northwind · NSE utilization <b id="v-u1" style="color:#eaeef3;font-weight:500"></b> <span class="badge warning" id="v-b1" style="margin-left:12px;opacity:0">WARNING</span></div>
         <div class="track" style="top:66px"><div class="fill" id="v-f1" style="background:#ecad0a"></div><div class="mark" style="left:77.27%"><span>85%</span></div><div class="mark" style="left:90.91%"><span>100%</span></div></div>
         <div class="lbl" style="left:36px;top:132px">Danube Bank · FX derivatives sub-limit <b id="v-u2" style="color:#eaeef3;font-weight:500"></b> <span class="badge breach" id="v-b2" style="margin-left:12px;opacity:0">BREACH</span></div>
         <div class="track" style="top:172px"><div class="fill" id="v-f2" style="background:#e5484d"></div><div class="mark" style="left:77.27%"></div><div class="mark" style="left:90.91%"></div></div>`],
      ["SOURCE · TOOL · AS-OF", "Provenance on every claim", "Source, tool, as-of date and data quality travel with it.",
        `<div class="row" style="top:36px"><span style="font-family:'Hanken Grotesk';font-size:30px;font-weight:600">Utilization is 88.9% (WARNING).</span></div>
         <div class="row" style="top:112px;gap:12px"><span class="cell on">madrisk-credit</span><span class="cell on">credit_risk.get_nse</span><span class="cell on">as of 2026-07-01</span><span class="cell on">COMPLETE</span></div>
         <div class="row" style="top:186px"><span class="dim">source system · tool · as-of date · data quality</span></div>`],
      ["ADVISORY EVALUATOR", "Independent review", "A different model reviews each run, and cannot change it.",
        `<div class="row" style="top:44px;gap:22px"><span class="box">Answering model<small>writes the answer</small></span><span class="arrow">→</span><span class="box">Evaluator<small>a different model</small></span><span class="arrow">→</span><span class="badge verdict" style="font-size:20px;padding:8px 18px">Grounding checked</span></div>
         <div class="row" style="top:180px"><span class="dim">Advisory: it cannot change the answer or its badges.</span></div>`],
    ];
    const FIRST = 1.6, EACH = 3.0;
    reveal(".s6-title", t0 + 0.2, { stagger: 0.04 });
    const items = CTL.map(([, name], i) => {
      const li = el("li", "", `<span class="hl"></span><span class="num">0${i + 1}</span><span>${name}</span>
        <svg class="tick" viewBox="0 0 26 26"><path d="M4 14 L10.5 20 L22 7" pathLength="1"/></svg>`);
      $("#s6-list").appendChild(li);
      return li;
    });
    fadeUp(items, t0 + 0.9, 0.5, { stagger: 0.06, y: 12 });
    CTL.forEach(([chip, name, line, vig], i) => {
      const a = t0 + FIRST + i * EACH, b = a + EACH;
      const p = el("div", "ctl", `<span class="chip">${chip}</span><h3>${name}</h3><p>${line}</p><div class="vig">${vig}</div>`);
      $("#s6-spot").appendChild(p);
      A(p, { opacity: [0, 1], transform: ["translateY(26px)", "translateY(0)"] }, a, 0.55);
      A(p, { opacity: [1, 0], transform: ["translateY(0)", "translateY(-18px)"] }, b - 0.25, 0.25, { ease: EASE.in });
      const parts = $$(".vig .row > *, .vig pre span", p);
      fadeIn(parts, a + 0.65, 0.35, { stagger: Math.min(0.24, 1.3 / Math.max(1, parts.length)) });
      fadeIn($(".hl", items[i]), a, 0.3);
      A(items[i], { color: ["#99a3ae", "#eaeef3"] }, a, 0.3);
      fadeOut($(".hl", items[i]), b - 0.3, 0.3);
      draw($(".tick path", items[i]), b - 0.5, 0.4);
    });
    // 05: bars fill to the real figures, badges follow the thresholds
    const a5 = t0 + FIRST + 4 * EACH;
    const bar = (fill, val, badge, num, start) => {
      A(fill, { transform: ["scaleX(0)", `scaleX(${val / 110})`] }, start, 1.0, { ease: EASE.inOut });
      V.counter(num, 0, val, start, 1.0, (v) => v.toFixed(1) + "%");
      pop(badge, start + 0.95, 0.4);
    };
    bar("#v-f1", 88.9, "#v-b1", "#v-u1", a5 + 0.6);
    bar("#v-f2", 103.1, "#v-b2", "#v-u2", a5 + 1.2);

    // the audit, as the product shows it
    const AUD = FIRST + CTL.length * EACH;      // 22.6
    fadeOut(".s6-list", t0 + AUD - 0.1, 0.35);
    fadeOut(".s6-title", t0 + AUD - 0.1, 0.35);
    A("#s6-audit", { opacity: [0, 1], transform: ["translateY(30px)", "translateY(0)"] }, t0 + AUD + 0.2, 0.7);
    reveal(".auditside h3", t0 + AUD + 0.6);
    const li = $$(".auditside li");
    fadeUp(li[0], t0 + AUD + 1.2, 0.5, { y: 14 });
    fadeUp(li[1], t0 + AUD + 2.4, 0.5, { y: 14 });
    fadeUp(li[2], t0 + AUD + 3.7, 0.5, { y: 14 });
    A("#audit-img", { transform: ["translateY(0)", "translateY(-130px)"] }, t0 + AUD + 1.6, 1.4, { ease: EASE.inOut });
    A("#audit-img", { transform: ["translateY(-130px)", "translateY(-830px)"] }, t0 + AUD + 3.5, 1.9, { ease: EASE.inOut });
    A("#s6-audit", { opacity: [1, 0] }, t0 + 28.55, 0.4, { ease: EASE.in });
  })();

  // ── 7 · honest limits ───────────────────────────────────────────────────────────────────────
  (() => {
    const t0 = S.s7;
    const W = 1334, K = W / 1026;
    const place = (sel, top, height, fromCssY) => {
      const win = $(sel), img = $("img", win);
      Object.assign(win.style, { top: top + "px", height: height + "px" });
      img.style.width = W + "px";
      img.style.transform = `translate(${-10 * K}px, ${-fromCssY * K}px)`;
    };
    place(".s7-win.a", 150, 332, 98);                                           // the “Meridian” clarification
    place(".s7-win.b", 514, 440, M["card-stale"].height - 440 / K - 6);          // the STALE notice + provenance
    reveal(".s7-title", t0 + 0.2);
    const li = $$("#s7-list li");
    const rise = (e, s) => A(e, { opacity: [0, 1], transform: ["translateY(40px)", "translateY(0)"] }, s, 0.7);
    rise(".s7-win.a", t0 + 0.9);
    fadeUp(li[0], t0 + 1.2, 0.5, { y: 14 });
    rise(".s7-win.b", t0 + 3.2);
    fadeUp(li[1], t0 + 3.5, 0.5, { y: 14 });
    fadeUp(li[2], t0 + 5.0, 0.5, { y: 14 });
    fadeUp(li[3], t0 + 5.7, 0.5, { y: 14 });
    reveal(".s7-foot", t0 + 6.5);
    fadeOut(".s7-title, .s7-list, .s7-foot, .s7-win", t0 + 8.55, 0.4);
  })();

  // ── 7b · agent canvas ───────────────────────────────────────────────────────────────────────
  (() => {
    const t0 = S.sc;
    const K = 1440 / 1280, OX = 241.5, OY = 107.5;
    const view = $("#sc-view");
    const shots = ["ui-canvas", "ui-canvas-draft", "ui-canvas-guard", "ui-canvas-settings", "ui-canvas-history-top",
      "ui-canvas-history", "ui-edited"];
    const imgs = shots.map((src) => {
      const i = el("img");
      i.src = `../assets/${src}.png`;
      i.style.opacity = 0;
      view.appendChild(i);
      return i;
    });
    const at = (cx, cy, s, ty) => `translate(${960 - (OX + cx * K) * s}px, ${ty - (OY + cy * K) * s}px) scale(${s})`;
    /** Frame a capture rectangle in the area above the caption band. */
    const frame = (r, maxZoom = 2.2) => {
      const z = Math.min(maxZoom, 1600 / (r.width * K), 780 / (r.height * K));
      return at(r.x + r.width / 2, r.y + r.height / 2, z, 455);
    };
    const insp0 = M["ui-canvas-draft"].inspector;
    // the inspector with the selected agent's card beside it, so the frame is never half empty
    const insp = { x: insp0.x - 330, y: insp0.y, width: insp0.width + 330, height: insp0.height };
    const top = (r, h) => ({ x: r.x, y: r.y, width: r.width, height: h });
    const HOME = "translate(0px, 0px) scale(1)";
    const g = M["ui-canvas-guard"].guardrails || insp;
    const visibleGuard = { x: g.x - 330, y: Math.max(g.y, insp.y), width: g.width + 330, height: Math.min(g.height, insp.y + insp.height - Math.max(g.y, insp.y)) };
    const stamp = M["ui-edited"].stamp, edited = M["ui-edited"].assistant;
    // [start (s from scene start), image index, camera]
    const beats = [
      [0, 0, HOME],
      [3.7, 1, frame(top(insp, 330), 2.0)],
      [7.7, 2, frame(visibleGuard, 2.0)],
      [11.1, 3, frame(top(insp, 330), 2.0)],
      [14.5, 4, frame(top(insp, 330), 2.0)],
      [16.2, 5, frame({ x: insp.x, y: insp.y + insp.height - 340, width: insp.width, height: 340 }, 2.0)],
      [17.9, 6, frame({ x: edited.x, y: stamp.y - 150, width: edited.width, height: stamp.height + 220 }, 1.7)],
    ];
    T((t) => {
      const L = t - t0;
      let k = 0;
      beats.forEach(([s], i) => { if (L >= s + 0.35) k = i; });
      imgs.forEach((im, i) => { im.style.opacity = i === k ? 1 : 0; });
    });
    let prev = HOME;
    beats.slice(1).forEach(([s, , cam]) => {
      A("#sc-cam", { transform: [prev, cam] }, t0 + s, 0.9, { ease: EASE.inOut });
      prev = cam;
    });
    A("#sc-lens", { opacity: [0, 1], transform: ["translateY(40px) scale(0.97)", "translateY(0) scale(1)"] }, t0 + 0.1, 0.8);
    fadeIn("#sc-band", t0 + 0.3, 0.5);
    const caps = $$("#sc-caps .cap");
    [[0.5, 3.5], [4.0, 7.5], [8.0, 10.9], [11.4, 14.3], [14.8, 17.7], [18.2, 21.2]].forEach(([a, b], i) => {
      reveal(caps[i], t0 + a, { dur: 0.7, stagger: 0.035 });
      fadeOut(caps[i], t0 + b, 0.25);
    });
    A("#sc-lens", { opacity: [1, 0], transform: ["translateY(0)", "translateY(-30px)"] }, t0 + 21.2, 0.5, { ease: EASE.in });
    fadeOut("#sc-band", t0 + 21.3, 0.4);
  })();

  // ── 8 · built to fit ────────────────────────────────────────────────────────────────────────
  (() => {
    const t0 = S.s8;
    const light = $(".s8-shot.light img");
    const ls = 860 / 1047;
    Object.assign(light.style, { width: 1280 * ls + "px", left: -233 * ls + "px" });
    Object.assign($(".s8-shot.light").style, { height: 720 * ls + "px", top: 150 + (740 - 720 * ls) / 2 + "px" });
    $$(".s8-points .pt").forEach((p, i) => {
      reveal($("h3", p), t0 + 0.2 + i * 2.0);
      fadeUp($("p", p), t0 + 0.7 + i * 2.0, 0.5, { y: 12 });
    });
    A(".s8-shot.light", { opacity: [0, 1], transform: ["translateY(50px)", "translateY(0)"] }, t0 + 0.5, 0.8);
    fadeUp(".s8-chips span", t0 + 6.0, 0.45, { stagger: 0.14, y: 12 });
    fadeOut(".s8-points, .s8-chips, .s8-shot.light", t0 + 8.75, 0.4);
  })();

  // ── 9 · close ───────────────────────────────────────────────────────────────────────────────
  (() => {
    const t0 = S.s9;
    popD("#s9 .mark .d", t0 + 0.2, { stagger: 0.1 });
    reveal("#s9 .word", t0 + 0.45, { dur: 0.9 });
    reveal(".s9-tag", t0 + 1.2);
    fadeUp(".s9-steps > *", t0 + 2.0, 0.5, { stagger: 0.12, y: 12 });
    fadeIn(".s9-note", t0 + 2.9, 0.8);
    fadeOut("#s9 .logo, .s9-tag, .s9-steps, .s9-note", END - 0.5, 0.5);
  })();

  V.build();

  // ── boot: wait for fonts + every image, then expose readiness to the renderer ───────────────
  const render = new URLSearchParams(location.search).has("render");
  window.__missing = [];
  const decoded = [...document.images].map((im) => new Promise((done) => {
    const check = () => { if (!im.naturalWidth) window.__missing.push(im.getAttribute("src")); done(); };
    if (im.complete) check();
    else { im.onload = check; im.onerror = check; }
  }));
  Promise.all([document.fonts.ready, ...decoded])
    .then(() => Promise.all(["800 40px 'Hanken Grotesk'", "600 40px 'Hanken Grotesk'", "500 20px 'IBM Plex Mono'"].map((f) => document.fonts.load(f))))
    .then(() => {
      V.seek(Number(new URLSearchParams(location.search).get("t") || 0));
      window.__ready = true;
      if (!render) preview();
    });

  /** In-browser preview: scale the stage to the window and play in real time. Not used by the renderer. */
  function preview() {
    const stage = $("#stage"), player = $("#player"), scrub = $("#scrub"), clock = $("#clock"), pp = $("#pp");
    player.hidden = false;
    const fit = () => {
      const k = Math.min(innerWidth / 1920, (innerHeight - 36) / 1080);
      stage.style.transform = `scale(${k})`;
      stage.style.left = (innerWidth - 1920 * k) / 2 + "px";
    };
    addEventListener("resize", fit);
    fit();
    let t = window.__t || 0, playing = true, last = performance.now();
    const show = () => { V.seek(t); scrub.value = (t / END) * 1000; clock.textContent = `${t.toFixed(1)} / ${END.toFixed(1)}s`; };
    const loop = (now) => {
      if (playing) { t = Math.min(END, t + (now - last) / 1000); show(); if (t >= END) playing = false; }
      last = now;
      requestAnimationFrame(loop);
    };
    pp.onclick = () => { playing = !playing; if (playing && t >= END) t = 0; pp.textContent = playing ? "❚❚" : "▶"; };
    scrub.oninput = () => { t = (scrub.value / 1000) * END; show(); };
    addEventListener("keydown", (e) => {
      if (e.code === "Space") pp.onclick();
      if (e.code === "ArrowRight") { t = Math.min(END, t + 1); show(); }
      if (e.code === "ArrowLeft") { t = Math.max(0, t - 1); show(); }
    });
    requestAnimationFrame(loop);
  }
})();
