/* jd-resume-rag dashboard — vanilla JS, no build step.
   Views: Run (pipeline + results), Monitoring (charts), Evals (tables). */

"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
const CSSVAR = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

let D = null;          // /api/data blob
let SAMPLES = [];
let LAST_RESULT = null;
let RUNNING = false;

const STEPS = [
  ["jd_parse", "parse JD"],
  ["query_rewrite", "rewrite queries"],
  ["retrieve", "retrieve"],
  ["match_score", "match score"],
  ["gap_analysis", "gap analysis"],
  ["resume_generate", "generate resume"],
  ["ats_check", "ATS check"],
];

/* ---------- boot + router ---------- */

async function refresh() {
  D = await (await fetch("/api/data")).json();
}

async function boot() {
  [, SAMPLES] = await Promise.all([refresh(), (async () => {
    SAMPLES = await (await fetch("/api/sample_jds")).json();
    return SAMPLES;
  })()]);
  window.addEventListener("hashchange", render);
  render();
}

function render() {
  const hash = location.hash.replace("#", "") || "run";
  document.querySelectorAll(".tab").forEach((t) =>
    t.classList.toggle("active", t.getAttribute("href") === "#" + hash));
  const view = { run: viewRun, monitoring: viewMonitoring, evals: viewEvals }[hash] || viewRun;
  const root = $("#view");
  root.innerHTML = "";
  view(root);
}

function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "text") node.textContent = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v);
  }
  for (const c of children) node.append(c);
  return node;
}

/* ---------- Run view ---------- */

function viewRun(root) {
  const warn = D.has_api_key ? "" :
    `No API key detected — set ${D.provider === "openai" ? "OPENAI" : "ANTHROPIC"}_API_KEY in .env and restart.`;

  const input = el("div", { class: "card" });
  input.append(el("h2", { text: "Job description" }));
  const ta = el("textarea", { id: "jd", placeholder: "Paste a job description…" });
  const sampleRow = el("div", { class: "samples" },
    SAMPLES.map((s) => el("button", { text: s.name, onclick: () => { ta.value = s.text; } })));
  const strategy = el("select", {}, ["hybrid_rerank", "hybrid", "dense", "keyword"]
    .map((s) => el("option", { value: s, text: "retrieval: " + s })));
  const promptSel = el("select", {}, ["select", "rewrite"]
    .map((v) => el("option", { value: v, text: "resume mode: " + v })));
  const runBtn = el("button", { class: "primary", text: "Run pipeline", onclick: () => runPipeline() });
  input.append(sampleRow, ta,
    el("div", { class: "controls" }, [strategy, promptSel, runBtn,
      el("span", { class: "note", text: warn })]));

  const pipeCard = el("div", { class: "card" });
  pipeCard.append(el("h2", { text: "Pipeline" }));
  const pipe = el("div", { class: "pipe", id: "pipe" });
  STEPS.forEach(([id, label], i) => {
    if (i) pipe.append(el("span", { class: "arrow", text: "→" }));
    pipe.append(el("div", { class: "node", id: "node-" + id, text: label },
      [el("span", { class: "t", id: "meta-" + id })]));
  });
  pipeCard.append(pipe, el("div", { class: "pipe-meta", id: "pipe-meta" }));

  root.append(input, pipeCard, el("div", { id: "results" }));
  if (LAST_RESULT) renderResults(LAST_RESULT);

  window._controls = { ta, strategy, promptSel, runBtn };
}

async function runPipeline() {
  const { ta, strategy, promptSel, runBtn } = window._controls;
  if (RUNNING || !ta.value.trim()) return;
  RUNNING = true;
  runBtn.disabled = true;
  $("#results").innerHTML = "";
  document.querySelectorAll(".node").forEach((n) => { n.className = "node"; });
  document.querySelectorAll(".node .t").forEach((n) => { n.textContent = ""; });
  setStatus("running…");

  let tokens = 0;
  const resp = await fetch("/api/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ jd: ta.value, strategy: strategy.value, resume_prompt: promptSel.value || "select" }),
  });
  const reader = resp.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let idx;
    while ((idx = buf.indexOf("\n\n")) >= 0) {
      const block = buf.slice(0, idx);
      buf = buf.slice(idx + 2);
      const kind = (block.match(/^event: (.+)$/m) || [])[1];
      const data = JSON.parse((block.match(/^data: (.+)$/m) || [, "{}"])[1]);
      handleEvent(kind, data, () => { tokens += data.in + data.out; return tokens; });
    }
  }
  RUNNING = false;
  runBtn.disabled = false;
}

function handleEvent(kind, data, addTokens) {
  if (kind === "step") {
    const node = $("#node-" + data.step);
    if (!node) return;
    if (data.status === "start") node.classList.add("active");
    else {
      node.classList.remove("active");
      node.classList.add("done");
      const extra = data.step === "retrieve" ? `${data.kept} chunks`
        : data.step === "match_score" ? `score ${data.overall}`
        : data.step === "ats_check" ? `${Math.round(data.coverage * 100)}% kw`
        : `${data.seconds}s`;
      $("#meta-" + data.step).textContent = extra;
    }
  } else if (kind === "llm") {
    $("#pipe-meta").textContent = `LLM: ${data.model} — ${addTokens()} tokens total`;
  } else if (kind === "result") {
    LAST_RESULT = data;
    setStatus("done — run " + data.run_id);
    renderResults(data);
    refresh();
  } else if (kind === "error") {
    setStatus(data.error, true);
    document.querySelectorAll(".node.active").forEach((n) => {
      n.classList.remove("active"); n.classList.add("error");
    });
  }
}

function setStatus(msg, isErr = false) {
  const s = $("#status");
  s.textContent = msg;
  s.className = "status" + (isErr ? " err" : "");
}

function renderResults(r) {
  const root = $("#results");
  root.innerHTML = "";

  const score = el("div", { class: "card" });
  score.append(el("h2", { text: "Match report" }));
  const color = r.match.overall_score >= 70 ? CSSVAR("--good")
    : r.match.overall_score >= 45 ? CSSVAR("--warning") : CSSVAR("--critical");
  score.append(el("div", { class: "score-row" }, [
    el("div", { class: "hero", text: r.match.overall_score, style: `color:${color}` }),
    el("div", { class: "verdict" }, [
      el("div", { text: r.match.verdict || "" }),
      el("div", { class: "note", text: `strategy ${r.strategy} · prompt ${r.resume_prompt} · ${r.usage.input_tokens + r.usage.output_tokens} tokens` }),
    ]),
  ]));
  const tbl = el("table", { class: "reqs" });
  tbl.append(el("tr", {}, [el("th", { text: "requirement" }), el("th", { text: "status" }), el("th", { text: "note" })]));
  for (const req of r.match.requirements || []) {
    tbl.append(el("tr", {}, [
      el("td", { text: req.requirement }),
      el("td", {}, [el("span", { class: "badge " + req.status, text: req.status })]),
      el("td", { class: "note", text: req.note || "" }),
    ]));
  }
  score.append(el("div", { style: "margin-top:12px" }, [tbl]));
  if ((r.match.strengths || []).length)
    score.append(el("p", { class: "note", style: "margin-top:10px", text: "Strengths: " + r.match.strengths.join(" · ") }));
  if ((r.match.gaps || []).length)
    score.append(el("p", { class: "note", text: "Gaps: " + r.match.gaps.join(" · ") }));

  const grid = el("div", { class: "grid2" });
  const evCard = el("div", { class: "card" });
  evCard.append(el("h2", { text: `Evidence (${r.evidence.length} chunks)` }));
  const evList = el("div", { class: "evidence" });
  for (const c of r.evidence) {
    evList.append(el("div", { class: "chunk" }, [
      el("span", { class: "score", text: c.score }),
      el("div", { class: "meta", text: `${c.company || c.type} · ${c.type} · ${c.id}` }),
      el("div", { text: c.text.length > 260 ? c.text.slice(0, 260) + "…" : c.text }),
    ]));
  }
  evCard.append(evList);

  const resumeCard = el("div", { class: "card" });
  resumeCard.append(el("h2", { text: "ATS resume" }));
  const atsPct = Math.round(r.ats.coverage * 100);
  resumeCard.append(
    el("div", { class: "atsbar" }, [el("div", { style: `width:${atsPct}%` })]),
    el("div", { class: "kwlist" }, [
      el("span", {}, [el("b", { text: atsPct + "% " }), "of JD keywords present. "]),
      el("span", { text: r.ats.missing.length ? "Missing: " + r.ats.missing.join(", ") : "" }),
    ]),
    el("div", { class: "resume", style: "margin-top:10px" }),
  );
  $(".resume", resumeCard).innerHTML = mdToHtml(r.resume_md);
  resumeCard.append(el("div", { class: "resume-actions" }, [
    el("button", { text: "Copy markdown", onclick: () => navigator.clipboard.writeText(r.resume_md) }),
    el("button", {
      text: "Download .md", onclick: () => {
        const a = document.createElement("a");
        a.href = URL.createObjectURL(new Blob([r.resume_md], { type: "text/markdown" }));
        a.download = "resume.md";
        a.click();
      },
    }),
    feedbackWidget(r.run_id),
  ]));
  if (r.saved_path)
    resumeCard.append(el("p", { class: "note", style: "margin-top:6px", text: "Saved to " + r.saved_path }));

  grid.append(resumeCard, evCard);
  root.append(score, grid);
}

function feedbackWidget(runId) {
  const wrap = el("span", { class: "fb" });
  const note = el("span", { class: "note", text: "rate this run:" });
  const up = el("button", { text: "👍" });
  const down = el("button", { text: "👎" });
  const send = async (thumbs, btn, cls) => {
    await fetch("/api/feedback", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ run_id: runId, thumbs }),
    });
    up.className = ""; down.className = "";
    btn.className = cls;
    refresh();
  };
  up.addEventListener("click", () => send(1, up, "sel-up"));
  down.addEventListener("click", () => send(-1, down, "sel-down"));
  wrap.append(note, up, down);
  return wrap;
}

/* tiny markdown renderer (headings, bold, italics, bullets) */
function mdToHtml(md) {
  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const inline = (s) => esc(s)
    .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
    .replace(/\*(.+?)\*/g, "<i>$1</i>");
  const lines = md.split("\n");
  let html = "", inList = false;
  for (const line of lines) {
    const li = line.match(/^\s*[-*] (.*)/);
    if (li) {
      if (!inList) { html += "<ul>"; inList = true; }
      html += "<li>" + inline(li[1]) + "</li>";
      continue;
    }
    if (inList) { html += "</ul>"; inList = false; }
    const h = line.match(/^(#{1,3}) (.*)/);
    if (h) html += `<h${h[1].length}>` + inline(h[2]) + `</h${h[1].length}>`;
    else if (line.trim() === "" || line.trim() === "---") html += "";
    else html += "<p>" + inline(line) + "</p>";
  }
  if (inList) html += "</ul>";
  return html;
}

/* ---------- Monitoring view ---------- */

function viewMonitoring(root) {
  const runs = D.runs, fb = D.feedback;
  if (!runs.length) {
    root.append(el("div", { class: "card" }, [el("div", { class: "empty", text: "No runs yet — run the pipeline first." })]));
    return;
  }
  const s1 = CSSVAR("--s1"), s2 = CSSVAR("--s2");

  const day = (ts) => new Date(ts * 1000).toISOString().slice(5, 10);
  const byDay = {};
  runs.forEach((r) => { byDay[day(r.ts)] = (byDay[day(r.ts)] || 0) + 1; });

  const bins = Array(10).fill(0);
  runs.forEach((r) => { if (r.overall_score != null) bins[Math.min(9, Math.floor(r.overall_score / 10))]++; });

  const stages = {};
  runs.forEach((r) => Object.entries(r.timings).forEach(([k, v]) => {
    (stages[k] = stages[k] || []).push(v);
  }));
  const stageAvg = STEPS.map(([id]) => [id, stages[id] ? stages[id].reduce((a, b) => a + b, 0) / stages[id].length : 0]);

  const grid = el("div", { class: "grid2" });
  grid.append(
    chartCard("Runs per day", barChart(Object.keys(byDay), Object.values(byDay), s1, "runs")),
    chartCard("Match score distribution", barChart(bins.map((_, i) => i * 10 + "s"), bins, s1, "runs")),
    chartCard("Avg seconds per stage", barChart(stageAvg.map(([k]) => k.replace("_", " ")), stageAvg.map(([, v]) => +v.toFixed(1)), s1, "s")),
    chartCard("Tokens per run (in + out)",
      stackedBars(runs.map((r) => r.run_id.slice(0, 4)),
        [runs.map((r) => r.input_tokens), runs.map((r) => r.output_tokens)], [s1, s2], ["input", "output"]),
      legend([["input", s1], ["output", s2]])),
    chartCard("User feedback", barChart(["👍 up", "👎 down"],
      [fb.filter((f) => f.thumbs > 0).length, fb.filter((f) => f.thumbs < 0).length],
      null, "votes", [CSSVAR("--good"), CSSVAR("--critical")])),
    chartCard("ATS keyword coverage per run", lineChart(runs.map((r, i) => i + 1), runs.map((r) => Math.round((r.ats_coverage || 0) * 100)), s1, "%")),
  );

  const totals = el("div", { class: "card" });
  totals.append(el("h2", { text: "Totals" }));
  const tokens = runs.reduce((a, r) => a + r.input_tokens + r.output_tokens, 0);
  totals.append(el("p", {
    class: "note",
    text: `${runs.length} runs · ${tokens.toLocaleString()} tokens · KB ${D.kb.chunks} chunks (${Object.entries(D.kb.by_type).map(([k, v]) => `${v} ${k}`).join(", ")}) · provider ${D.provider}`,
  }));
  root.append(totals, grid);
}

function chartCard(title, svg, extra) {
  const card = el("div", { class: "card" });
  card.append(el("h2", { text: title }), svg);
  if (extra) card.append(extra);
  return card;
}

function legend(items) {
  return el("div", { class: "legend" }, items.map(([label, color]) =>
    el("span", {}, [el("span", { class: "sw", style: `background:${color}` }), label])));
}

/* SVG helpers */
const NS = "http://www.w3.org/2000/svg";
function svgRoot(w, h) {
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
  svg.setAttribute("width", "100%");
  return svg;
}
function sEl(tag, attrs) {
  const node = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "text") node.textContent = v; else node.setAttribute(k, v);
  }
  return node;
}
function hover(node, label) {
  const tip = $("#tooltip");
  node.addEventListener("mousemove", (e) => {
    tip.hidden = false;
    tip.textContent = label;
    tip.style.left = e.clientX + 12 + "px";
    tip.style.top = e.clientY - 10 + "px";
  });
  node.addEventListener("mouseleave", () => { tip.hidden = true; });
}

const CH = { w: 460, h: 190, padL: 34, padB: 26, padT: 12, padR: 8 };

function frame(svg, maxVal) {
  const { w, h, padL, padB, padT, padR } = CH;
  const plotH = h - padB - padT;
  for (let i = 0; i <= 2; i++) {
    const y = padT + (plotH * i) / 2;
    svg.append(sEl("line", { x1: padL, x2: w - padR, y1: y, y2: y, stroke: CSSVAR("--grid"), "stroke-width": 1 }));
    svg.append(sEl("text", {
      x: padL - 5, y: y + 4, "text-anchor": "end", "font-size": 10,
      fill: CSSVAR("--muted"), text: Math.round(maxVal * (1 - i / 2)),
    }));
  }
  svg.append(sEl("line", { x1: padL, x2: w - padR, y1: h - padB, y2: h - padB, stroke: CSSVAR("--baseline"), "stroke-width": 1 }));
}

function xLabels(svg, labels, band) {
  const { h, padL, padB } = CH;
  const step = Math.ceil(labels.length / 12);
  labels.forEach((lab, i) => {
    if (i % step) return;
    svg.append(sEl("text", {
      x: padL + band * i + band / 2, y: h - padB + 14, "text-anchor": "middle",
      "font-size": 9, fill: CSSVAR("--muted"), text: String(lab).slice(0, 9),
    }));
  });
}

function barChart(labels, values, color, unit, perBarColors) {
  const { w, h, padL, padB, padT, padR } = CH;
  const svg = svgRoot(w, h);
  const maxVal = Math.max(...values, 1);
  frame(svg, maxVal);
  const band = (w - padL - padR) / labels.length;
  const barW = Math.max(4, Math.min(band - 2, 40));
  values.forEach((v, i) => {
    const bh = ((h - padB - padT) * v) / maxVal;
    const bar = sEl("rect", {
      x: padL + band * i + (band - barW) / 2, y: h - padB - bh,
      width: barW, height: Math.max(bh, v ? 2 : 0), rx: 2,
      fill: perBarColors ? perBarColors[i] : color,
    });
    hover(bar, `${labels[i]}: ${v} ${unit}`);
    svg.append(bar);
  });
  xLabels(svg, labels, band);
  return svg;
}

function stackedBars(labels, seriesValues, colors, names) {
  const { w, h, padL, padB, padT, padR } = CH;
  const svg = svgRoot(w, h);
  const totals = labels.map((_, i) => seriesValues.reduce((a, s) => a + s[i], 0));
  const maxVal = Math.max(...totals, 1);
  frame(svg, maxVal);
  const band = (w - padL - padR) / labels.length;
  const barW = Math.max(4, Math.min(band - 2, 40));
  labels.forEach((lab, i) => {
    let yCur = h - padB;
    seriesValues.forEach((s, si) => {
      const bh = ((h - padB - padT) * s[i]) / maxVal;
      yCur -= bh;
      const seg = sEl("rect", {
        x: padL + band * i + (band - barW) / 2, y: yCur + (si ? 2 : 0),
        width: barW, height: Math.max(bh - (si ? 2 : 0), 0), rx: 2, fill: colors[si],
      });
      hover(seg, `${lab} ${names[si]}: ${s[i].toLocaleString()} tokens`);
      svg.append(seg);
    });
  });
  xLabels(svg, labels, band);
  return svg;
}

function lineChart(labels, values, color, unit) {
  const { w, h, padL, padB, padT, padR } = CH;
  const svg = svgRoot(w, h);
  const maxVal = Math.max(...values, 1);
  frame(svg, maxVal);
  const band = (w - padL - padR) / Math.max(labels.length - 1, 1);
  const pts = values.map((v, i) => [
    padL + band * i, h - padB - ((h - padB - padT) * v) / maxVal,
  ]);
  svg.append(sEl("polyline", {
    points: pts.map((p) => p.join(",")).join(" "),
    fill: "none", stroke: color, "stroke-width": 2, "stroke-linejoin": "round",
  }));
  pts.forEach(([x, y], i) => {
    const dot = sEl("circle", { cx: x, cy: y, r: 4, fill: color, stroke: CSSVAR("--surface"), "stroke-width": 2 });
    hover(dot, `run ${labels[i]}: ${values[i]}${unit}`);
    svg.append(dot);
  });
  return svg;
}

/* ---------- Evals view ---------- */

function viewEvals(root) {
  const re = D.retrieval_eval, le = D.llm_eval;

  const c1 = el("div", { class: "card" });
  c1.append(el("h2", { text: "Retrieval evaluation (hit-rate + MRR @5)" }));
  if (re) {
    const tbl = el("table", { class: "reqs" });
    tbl.append(el("tr", {}, ["strategy", "hit@5", "mrr@5", "queries", "ms/query"].map((t) => el("th", { text: t }))));
    for (const r of re.results) {
      const row = el("tr", {}, [
        el("td", { text: r.strategy + (r.strategy === re.best ? "  ★ best" : "") }),
        el("td", { text: r.hit_rate }), el("td", { text: r.mrr }),
        el("td", { text: r.queries }), el("td", { text: r.avg_latency_ms }),
      ]);
      tbl.append(row);
    }
    c1.append(tbl);
  } else {
    c1.append(el("div", { class: "empty", text: "Not run yet — make eval-retrieval (needs ground truth: python -m evals.ground_truth)" }));
  }

  const c2 = el("div", { class: "card" });
  c2.append(el("h2", { text: "LLM evaluation (resume prompt A/B, judge-scored 1-5)" }));
  if (le) {
    const tbl = el("table", { class: "reqs" });
    tbl.append(el("tr", {}, ["jd", "variant", "grounding", "relevance", "ats", "clarity", "kw coverage"].map((t) => el("th", { text: t }))));
    for (const r of le.rows) {
      tbl.append(el("tr", {}, [r.jd, r.variant + (r.variant === le.best ? " ★" : ""), r.grounding, r.relevance, r.ats, r.clarity, Math.round(r.ats_coverage * 100) + "%"]
        .map((t) => el("td", { text: t }))));
    }
    c2.append(tbl);
    c2.append(el("p", { class: "note", style: "margin-top:8px", text: "Summary: " + Object.entries(le.summary).map(([v, s]) => `${v}: judge ${s.avg_judge}/5, ATS ${Math.round(s.avg_ats_coverage * 100)}%`).join(" · ") + ` — best: ${le.best}` }));
  } else {
    c2.append(el("div", { class: "empty", text: "Not run yet — make eval-llm (needs an API key)" }));
  }

  root.append(c1, c2);
}

boot();
