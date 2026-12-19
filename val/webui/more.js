/* Guinevere: Save page, Papers, Faceclaims, ChatGPT (sign-in, Settings section, and its buttons in
   each module). Uses $, $$, esc, call, toast, S, navigate, schedulePoll and the Splitter state from app.js. */
"use strict";

const SPARK = '<svg aria-hidden="true" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8zM19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/></svg>';
const MI = {
  dl: '<svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4v11m0 0l-4.5-4.5M12 15l4.5-4.5M5 20h14"/></svg>',
  tick: '<svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>',
  star: '<svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z"/></svg>',
  globe: '<svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 21a9 9 0 1 0 0-18a9 9 0 0 0 0 18zM3.5 9h17M3.5 15h17M12 3c2.5 2.6 3.7 5.6 3.7 9s-1.2 6.4-3.7 9c-2.5-2.6-3.7-5.6-3.7-9S9.5 5.6 12 3z"/></svg>',
  folder: '<svg aria-hidden="true" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7.5A1.5 1.5 0 0 1 4.5 6h4.2l2 2h8.8A1.5 1.5 0 0 1 21 9.5v8a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5z"/></svg>',
  x: '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>',
};
const seg = (el, opts, cur, labels) => {
  el.innerHTML = opts.map((o) => `<button role="radio" aria-checked="${o === cur}" data-v="${esc(o)}">${esc((labels && labels[o]) || o)}</button>`).join("");
};
const chips = (el, opts, cur, multi) => {
  el.innerHTML = opts.map((o) => {
    const on = multi ? cur.includes(o) : cur === o;
    return `<button class="gv-chip" ${multi ? `aria-pressed="${on}"` : `role="radio" aria-checked="${on}"`} data-v="${esc(o)}">${esc(o)}</button>`;
  }).join("");
};

function stepsHTML(steps) {
  return (steps || []).map(([n, d, st, f]) => `<div class="gv-step" data-state="${esc(st)}"><span class="gv-step-ic" aria-hidden="true"></span>
    <span class="gv-step-b"><span class="gv-step-t">${esc(n)}</span>${d ? `<span class="gv-meta">${esc(d)}</span>` : ""}${st === "now" ? `<span class="gv-track ${f == null ? "busy" : ""}"><i style="--p:${Number(f || 0).toFixed(3)}"></i></span>` : ""}</span>
    <span class="gv-meta" style="font-variant-numeric:tabular-nums">${st === "now" && f != null ? Math.round(f * 100) + "%" : ""}</span></div>`).join("");
}

/* ================================================================== the corner card: what runs on other pages */
const DOCK = (() => {
  const PAGE = { dl: "downloader", pg: "downloader", sp: "splitter", ex: "extractor", pp: "papers", fc: "faceclaims", kb: "projects", tl: "settings" };
  const NAME = { downloader: "Downloader", splitter: "Splitter", extractor: "Extractor", papers: "Papers", faceclaims: "Faceclaims", projects: "Projects", settings: "Settings" };
  const ICONS = {
    downloader: "M12 4v11m0 0l-4.5-4.5M12 15l4.5-4.5M5 20h14", splitter: "M4 6h7v12H4zM13 6h7v12h-7z",
    extractor: "M4 8V5.5A1.5 1.5 0 0 1 5.5 4H8M16 4h2.5A1.5 1.5 0 0 1 20 5.5V8M20 16v2.5a1.5 1.5 0 0 1-1.5 1.5H16M8 20H5.5A1.5 1.5 0 0 1 4 18.5V16M8 9h8M8 12h8M8 15h5",
    papers: "M3 5h6a3 3 0 0 1 3 3v12a2 2 0 0 0-2-2H3zM21 5h-6a3 3 0 0 0-3 3v12a2 2 0 0 1 2-2h7z",
    faceclaims: "M11 12a4 4 0 1 0 0-8a4 4 0 0 0 0 8zM3.5 21a7.5 7.5 0 0 1 13.5-4.5M19 13v6M16 16h6",
    projects: "M3.5 4.5h5v15h-5zM10 4.5h5v9h-5zM16.5 4.5h4v12h-4z", settings: "M14.5 6.5a4 4 0 0 0-5.3 5.3L4 17l3 3 5.2-5.2a4 4 0 0 0 5.3-5.3l-2.4 2.4-2.6-.4-.4-2.6z",
  };
  const ACT = {
    pause: "M9 5.5v13M15 5.5v13", resume: "M8 5.5v13l10-6.5z",
    folder: "M3.5 7.5a2 2 0 0 1 2-2h4l2 2h7a2 2 0 0 1 2 2v7.5a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z",
  };
  const FOLDER = { dl: 1, pg: 1, sp: 1, pp: 1 };            // kinds whose results land in a folder
  const LIVE_DL = ["running", "downloading", "processing", "transcribing", "starting", "converting", "merging"];
  const D = { live: new Map(), done: [], open: true, prev: null, sig: "", stopping: new Set(), opened: new Set() };

  function collect(res) {
    const out = new Map();
    const add = (kind, rid, mod, title, detail, frac, extra) => out.set(kind + rid, { id: kind + rid, kind, rid, page: PAGE[mod], title, detail: detail || "",
      frac: frac == null ? null : Math.max(0, Math.min(1, frac)), ...(extra || {}) });
    (res.jobs || []).forEach((j) => {
      const paused = j.state === "paused";
      if (j.state === "queued" || paused || LIVE_DL.includes(j.state) || (typeof LIVE !== "undefined" && LIVE.includes(j.state)))
        add("dl", j.id, "dl", j.title + (j.label ? " · " + j.label : ""), paused ? "Paused" : j.state === "queued" ? "Waiting its turn" : j.detail || j.state_text,
          j.state === "queued" ? 0 : j.fraction, { paused, canPause: true });
    });
    (res.splits || []).forEach((j) => { if (j.state === "queued" || j.state === "running") add("sp", j.id, "sp", j.title + (j.label ? " · " + j.label : ""), j.detail || j.state_text, j.fraction); });
    (res.pages || []).forEach((j) => { if (j.state === "Saving") add("pg", j.id, "pg", (j.title || j.url) + " · web page", j.detail, j.frac); });
    (res.papers_dl || []).forEach((j) => { if (j.state === "Downloading") add("pp", j.id, "pp", `${j.topic} · ${j.count} PDF${j.count === 1 ? "" : "s"}`, `${j.done + j.failed.length} of ${j.count}${j.current ? " · " + j.current : ""}`, j.frac); });
    (res.extractor || []).forEach((j) => { if (["queued", "preparing", "reading"].includes(j.state)) add("ex", j.id, "ex", j.name, j.message || "Reading", j.progress); });
    const g = res.gpt || {};
    Object.entries(g.busy || {}).forEach(([k, label]) => {
      const st = (g.steps || {})[k] || [], cur = st.find((x) => x[2] === "now");
      add("gpt", k, k, label, cur ? cur[0] + (cur[1] ? " · " + cur[1] : "") : "Waiting for ChatGPT", cur ? cur[3] : null);
    });
    Object.entries(res.activity || {}).forEach(([k, a]) => { if (a && a.text) add("tl", k, "tl", "Tools: " + k, a.text, a.frac); });
    return out;
  }
  function outcome(it, res) {
    const find = (list) => (list || []).find((j) => String(j.id) === String(it.rid));
    const list = { dl: res.jobs, sp: res.splits, pg: res.pages, pp: res.papers_dl, ex: res.extractor }[it.kind];
    if (!list) return "done";
    const j = find(list);
    return j ? String(j.state).toLowerCase() : "done";
  }
  function onPoll(res) {
    const now = collect(res);
    if (D.prev) {
      for (const [id, it] of D.prev) {
        if (now.has(id)) continue;
        const o = outcome(it, res), stopped = D.stopping.has(id);
        D.stopping.delete(id);
        if (o === "cancelled" && !stopped) continue;           // cancelled on its own page: nothing to report
        const failed = o === "failed";
        D.done = D.done.filter((d) => d.id !== id);
        D.done.unshift({ ...it, done: true, failed, stopped, paused: false, frac: 1,
          detail: stopped ? "Stopped" : failed ? "Failed · open to see why" : "Done" });
        if (!stopped && it.page !== S.page && S.settings.finish_sound !== false) call("play_ding");
      }
    }
    D.prev = now; D.live = now;
    D.done = D.done.slice(0, 8);
    render();
  }
  function popupOpen() {
    return [...document.querySelectorAll(".overlay")].some((o) => !o.hidden && getComputedStyle(o).display !== "none");
  }
  function actsFor(it) {
    const b = [];
    const btn = (act, label, aria, icon, cls) => `<button class="gv-dock-act ${cls || ""}" data-dock-act="${act}" data-dock-id="${esc(it.id)}" aria-label="${esc(aria)}" title="${esc(label)}">${icon}<span class="gv-dock-lbl">${esc(label)}</span></button>`;
    const svg = (d) => `<svg aria-hidden="true" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="${d}"/></svg>`;
    if (!it.done && it.canPause) b.push(it.paused ? btn("resume", "Resume", "Resume " + it.title, svg(ACT.resume)) : btn("pause", "Pause", "Pause " + it.title, svg(ACT.pause)));
    if (!it.done) b.push(btn("stop", "Stop", "Stop " + it.title, '<svg aria-hidden="true" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="6" y="6" width="12" height="12" rx="2"/></svg>', "stop"));
    if (FOLDER[it.kind] && !it.stopped && !it.failed) b.push(btn("folder", D.opened.has(it.id) ? "Opened" : "Open folder", "Open the folder for " + it.title, svg(ACT.folder)));
    return b.length ? `<div class="gv-dock-acts">${b.join("")}</div>` : "";
  }
  function render() {
    const box = $("#dock");
    if (!box) return;
    const here = (it) => it.page === S.page;
    const live = [...D.live.values()].filter((it) => !here(it));
    const done = D.done.filter((it) => !here(it));
    const all = live.concat(done);
    box.classList.toggle("home", S.page === "home");   // narrower on Home, buttons become icons
    const hide = !all.length || popupOpen();
    if (box.hidden !== hide) box.hidden = hide;
    if (hide) { D.sig = ""; return; }
    const sig = JSON.stringify([all, D.open, [...D.opened]]);
    if (sig === D.sig) return;
    D.sig = sig;
    const paused = live.filter((it) => it.paused).length, running = live.length - paused;
    $("#dockTitle").textContent = [running ? `${running} running` : "", paused ? `${paused} paused` : "", done.length ? `${done.length} done` : ""].filter(Boolean).join(" · ");
    $("#dockSpin").hidden = !running;
    $("#dockHead").setAttribute("aria-expanded", String(D.open));
    $("#dockList").hidden = !D.open;
    $("#dockList").innerHTML = all.map((it) => {
      const pct = it.stopped ? "Stopped" : it.done ? (it.failed ? "Failed" : "Done") : it.paused ? "Paused" : it.frac == null ? "" : Math.round(it.frac * 100) + "%";
      return `<div class="gv-dock-row ${it.done ? (it.failed || it.stopped ? "failed" : "done") : ""}" role="listitem">
        <button class="gv-dock-go" data-dock-go="${esc(it.id)}" title="Open ${esc(NAME[it.page] || "")}">
          <span class="gv-dock-ic" aria-hidden="true"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${ICONS[it.page] || ICONS.downloader}"/></svg></span>
          <span class="gv-dock-txt"><span class="gv-dock-top"><b class="gv-ell">${esc(it.title)}</b><span class="gv-meta" style="font-variant-numeric:tabular-nums">${pct}</span></span>
          ${it.done ? "" : `<span class="gv-track ${it.frac == null && !it.paused ? "busy" : ""}"><i style="--p:${Number(it.frac || 0).toFixed(3)}"></i></span>`}
          <span class="gv-meta gv-ell">${esc(NAME[it.page] || "")} · ${esc(it.detail)}</span></span>
        </button>${it.done ? `<button class="gv-dock-x" data-dock-x="${esc(it.id)}" aria-label="Dismiss">${MI.x}</button>` : ""}${actsFor(it)}</div>`;
    }).join("");
  }
  async function act(kind, it) {
    const k = it.kind, id = it.rid;
    if (kind === "pause") await call("pause", Number(id));
    else if (kind === "resume") await call("resume", Number(id));
    else if (kind === "stop") {
      D.stopping.add(it.id);
      if (k === "dl") await call("cancel", Number(id));
      else if (k === "sp") await call("cancel_split", Number(id));
      else if (k === "pg") await call("page_cancel", Number(id));
      else if (k === "pp") await call("papers_cancel", Number(id));
      else if (k === "ex") await call("ex_cancel", String(id));
      else if (k === "gpt") await call("gpt_stop", String(id));
      else if (k === "tl") await call("cancel_update");
    } else if (kind === "folder") {
      if (k === "pg") call("page_show", Number(id));
      else if (k === "pp") call("papers_show", Number(id));
      else if (k === "dl" && it.done) call("show_file", Number(id));
      else call("show_folder", k);
      D.opened.add(it.id); D.sig = ""; render();
      return;
    }
    if (typeof poll === "function") poll();
  }
  function wire() {
    $("#dockHead").addEventListener("click", () => { D.open = !D.open; D.sig = ""; render(); });
    $("#dockList").addEventListener("click", (e) => {
      const a = e.target.closest("[data-dock-act]");
      if (a) {
        const it = D.live.get(a.dataset.dockId) || D.done.find((d) => d.id === a.dataset.dockId);
        if (it) act(a.dataset.dockAct, it);
        return;
      }
      const x = e.target.closest("[data-dock-x]");
      if (x) { D.done = D.done.filter((d) => d.id !== x.dataset.dockX); D.sig = ""; render(); return; }
      const g = e.target.closest("[data-dock-go]");
      if (!g) return;
      const it = D.live.get(g.dataset.dockGo) || D.done.find((d) => d.id === g.dataset.dockGo);
      D.done = D.done.filter((d) => d.id !== g.dataset.dockGo);
      if (it) navigate(it.page);
    });
    // hide while a pop-up is open, show again when it closes
    const mo = new MutationObserver(() => render());
    document.querySelectorAll(".overlay").forEach((o) => mo.observe(o, { attributes: true, attributeFilter: ["hidden", "class", "style"] }));
  }
  return { onPoll, render, wire };
})();

/* ================================================================== hub + ChatGPT */
const MORE = (() => {
  const M = { gpt: null, transcripts: {}, summaries: {}, sumBusy: new Set(), gptSig: "", signing: false };
  const allowed = (k) => !!(M.gpt && M.gpt.allowed && M.gpt.allowed[k]);

  function applyAi(root) {
    $$("[data-ai]", root || document).forEach((el) => { el.hidden = !allowed(el.dataset.ai); });
  }
  function onPoll(res) {
    if (res.gpt) {
      const sig = JSON.stringify(res.gpt);
      if (sig !== M.gptSig) {
        M.gptSig = sig; M.gpt = res.gpt;
        applyAi();
        if (S.page === "settings") { renderAi(); if (typeof renderSections === "function") renderSections(); }
        if (S.page === "faceclaims") FC.renderGate();
        if (S.page === "splitter") spBusy();
      }
    }
    const tr = JSON.stringify(res.transcripts || {}), su = JSON.stringify(res.summaries || {});
    if (tr !== M.tr || su !== M.su) {
      M.tr = tr; M.su = su; M.transcripts = res.transcripts || {}; M.summaries = res.summaries || {};
      if (S.jobsData && S.page === "downloader") renderQueue(S.jobsData);
    }
    PG.renderJobs(res.pages || []);
    PP.renderDl(res.papers_dl || []);
    FC.renderSteps(); spSteps();
    DOCK.onPoll(res);
  }
  function show(page) {
    applyAi();
    DOCK.render();
    if (page === "settings") { const d = $("#dingSwitch"); if (d) d.setAttribute("aria-checked", String(S.settings.finish_sound !== false)); }
    if (page === "papers") PP.show();
    if (page === "faceclaims") FC.show();
    if (page === "settings") renderAi();
  }

  /* ---- Downloader: summary and chapters on finished videos with a transcript or subtitles */
  const canSummarise = (id) => allowed("dl") && !!M.transcripts[String(id)];
  const summaryKey = (id) => JSON.stringify([allowed("dl"), !!M.transcripts[String(id)], M.summaries[String(id)] || "", M.sumBusy.has(id)]);
  function summaryButton(id) {
    if (M.summaries[String(id)]) return `<button class="btn" data-sumopen="${id}">Open summary</button>`;
    return `<button class="gv-ai" data-sum="${id}" ${M.sumBusy.has(id) ? "disabled" : ""} title="Uses ChatGPT: reads the transcript and writes a summary and chapter list next to the video">${SPARK}${M.sumBusy.has(id) ? "Summarising…" : "Summary and chapters"}</button>`;
  }
  async function summarise(id) {
    M.sumBusy.add(id); renderQueue(S.jobsData);
    const r = await call("gpt_summary", id);
    M.sumBusy.delete(id);
    if (!r.ok) toast(r.error || "ChatGPT couldn't summarise this.", 6000);
    else { M.summaries[String(id)] = r.path; toast("Summary saved next to the video"); }
    renderQueue(S.jobsData);
  }

  /* ---- Settings › ChatGPT */
  function aiSummary() {
    const g = M.gpt;
    if (!g) return "";
    if (!g.signed_in) return "Not connected";
    if (!g.plan_usage) return "Signed in · plan not shared";
    return `Connected${g.plan ? " · " + g.plan : ""}`;
  }
  function renderAi() {
    const g = M.gpt, acc = $("#aiAccount");
    if (!g || !acc) return;
    const signing = g.signing_in || M.signing;
    if (signing) {
      acc.innerHTML = `<span class="vs-chip"><span class="spin"></span>Waiting for your browser…</span><button class="vb" id="aiCancel">Cancel</button>`;
      $("#aiDesc").textContent = "Finish signing in in the browser window that opened, then come back here.";
    } else if (g.signed_in) {
      acc.innerHTML = `<span class="vs-chip"><span class="gv-dot ${g.plan_usage ? "ok" : "warn"}" aria-hidden="true"></span>${esc(g.plan_usage ? (g.plan ? g.plan + " plan" : "Plan shared") : "Plan not shared")}</span>`
        + (g.plan_usage ? "" : `<button class="vb main" data-gpt-in>Allow plan use</button>`) + `<button class="vb danger" id="aiOut">Disconnect</button>`;
      $("#aiDesc").textContent = `Connected${g.email ? " as " + g.email : ""}. The sign-in is kept on this PC.` + (g.plan_usage ? "" : " Guinevere wasn't allowed to use your plan, so its ChatGPT buttons stay hidden.");
    } else {
      acc.innerHTML = `<button class="vb main" data-gpt-in>Sign in with ChatGPT</button>`;
      $("#aiDesc").textContent = g.note || "Not connected. Uses your ChatGPT Plus or Pro plan, no API key needed.";
    }
    $("#aiFeatures").innerHTML = (g.features || []).map((f) => `<div class="vs-row"><div class="vs-rl"><div class="vs-rt">${esc(f.name)}</div><div class="vs-rd">${esc(f.desc)}</div></div>
      <div class="vs-rc"><button class="switch" role="switch" aria-checked="${f.on}" data-feat="${f.key}" aria-label="Let ${esc(f.name)} use ChatGPT"></button></div></div>`).join("");
  }
  async function signIn() {
    if (M.signing) return;
    M.signing = true; renderAi(); FC.renderGate(); schedulePoll(300);
    const r = await call("gpt_sign_in");
    M.signing = false;
    if (r.status) { M.gpt = r.status; M.gptSig = ""; }
    if (!r.ok) toast(r.error || "Couldn't sign in", 6000);
    else if (r.note) toast(r.note, 7000);
    else toast("Signed in with ChatGPT");
    applyAi(); renderAi(); FC.renderGate();
    if (typeof renderSections === "function" && S.page === "settings") renderSections();
    schedulePoll(0);
  }

  /* ---- Splitter: suggested cut points */
  function spBusy() {
    const lbl = $("#spGptLbl");
    if (!lbl) return;
    const busy = M.gpt && M.gpt.busy && M.gpt.busy.sp;
    lbl.textContent = busy ? busy + "…" : "Suggest cut points";
    $("#spGpt").disabled = !!busy;
  }
  function spSteps() {
    const box = $("#spProgress");
    if (!box || box.hidden) return;
    const st = M.gpt && M.gpt.steps && M.gpt.steps.sp;
    if (st && st.length) $("#spSteps").innerHTML = stepsHTML(st);
  }
  async function suggestCuts() {
    if (!SP.info) return;
    $("#spGpt").disabled = true; $("#spGptLbl").textContent = "Suggest cut points";
    $("#spProgress").hidden = false;
    $("#spSteps").innerHTML = stepsHTML([["Looking for a transcript", "", "now", null], ["Finding where the topic changes", "ChatGPT reads the transcript", "wait", null]]);
    schedulePoll(300);
    const r = await call("gpt_cut_points", SP.info.path, SP.info.duration);
    $("#spGpt").disabled = false;
    $("#spProgress").hidden = true;
    if (r.stopped) return;
    if (!r.ok) return toast(r.error || "ChatGPT couldn't suggest cut points.", 6000);
    if (!r.points.length) return toast("ChatGPT didn't find clear topic changes in this video.", 5000);
    SP.cuts = r.points.map((p) => p.time).sort((a, b) => a - b);
    SP.skip = new Set();
    renderSplit();
    $("#spGptNote").textContent = "Cut where: " + r.points.map((p) => `${fmtDur(p.time)} ${p.title}`).join(" · ");
    toast(`Added ${r.points.length} cut point${r.points.length === 1 ? "" : "s"}`);
  }

  function wire() {
    document.addEventListener("click", async (e) => {
      const t = e.target;
      const s = t.closest("[data-sum]"); if (s) { summarise(Number(s.dataset.sum)); return; }
      const so = t.closest("[data-sumopen]");
      if (so) { const r = await call("open_file", M.summaries[so.dataset.sumopen]); if (!r.ok) toast(r.error); return; }
      if (t.closest("[data-gpt-in]")) { signIn(); return; }
      if (t.closest("#aiCancel")) { call("gpt_cancel_sign_in"); return; }
      if (t.closest("#aiOut")) {
        const r = await call("gpt_sign_out");
        if (r.status) { M.gpt = r.status; M.gptSig = ""; }
        toast(r.confirmed ? "Disconnected from ChatGPT" : "Disconnected here. ChatGPT couldn't confirm it, so remove Guinevere in ChatGPT › Settings too.", 6000);
        applyAi(); renderAi(); if (typeof renderSections === "function") renderSections(); return;
      }
      if (t.closest("#aiUsage")) { call("gpt_open_usage"); return; }
      const f = t.closest("[data-feat]");
      if (f) {
        const on = f.getAttribute("aria-checked") !== "true";
        f.setAttribute("aria-checked", String(on));
        const r = await call("gpt_set_feature", f.dataset.feat, on);
        if (r.status) { M.gpt = r.status; M.gptSig = JSON.stringify(r.status); }
        applyAi(); return;
      }
      if (t.closest("#spGpt")) { suggestCuts(); return; }
      const stp = t.closest("[data-gpt-stop]");
      if (stp) { stp.disabled = true; stp.textContent = "Stopping…"; await call("gpt_stop", stp.dataset.gptStop); stp.disabled = false; stp.textContent = "Stop"; return; }
      if (t.closest("#dingPlay")) { const r = await call("test_ding"); if (!r.ok) toast("The sound plays in the Windows app.", 3000); return; }
      const ds = t.closest("#dingSwitch");
      if (ds) { const on = ds.getAttribute("aria-checked") !== "true"; ds.setAttribute("aria-checked", String(on)); S.settings.finish_sound = on; call("set_setting", "finish_sound", on); return; }
      if (t.closest("#exSavePage")) { PG.openEmpty(); return; }
      if (t.closest("#lkSavePage")) { const u = S.url || $("#url").value.trim(); closeLookup(); if (u) PG.open(u, true); return; }
    });
  }
  function init(data) {
    if (M.inited) return;
    M.inited = true;
    M.gpt = data.gpt || null;
    wire(); PG.wire(); PP.wire(); FC.wire(data); DOCK.wire();
    applyAi();
  }
  return { init, onPoll, show, applyAi, canSummarise, summaryKey, summaryButton, aiSummary, renderAi, signIn, allowed, SPARK, get gpt() { return M.gpt; } };
})();

/* ================================================================== Save page */
const PG = (() => {
  const MINS = ["Under 100 px", "Under 300 px", "Keep all"];
  const G = { url: "", info: null, text: true, pics: true, sum: false, min: "Under 100 px", mark: true, full: false };
  const ov = () => $("#pageOverlay");

  function isPageError(msg) {
    return /unsupported url|can't download from this link|no video|not a video|unable to extract|no media|there's no video|is not a valid url/i.test(msg);
  }
  function openEmpty() {
    navigate("downloader");
    const u = $("#url");
    u.focus();
    toast("Paste the web page's link here and press Fetch", 4000);
  }
  async function open(url, chosen) {
    G.url = url; G.info = null;
    const ui = S.settings.page_ui || {};
    Object.assign(G, { text: ui.text !== false, pics: ui.pics !== false, sum: !!ui.sum, min: MINS.includes(ui.min) ? ui.min : "Under 100 px", mark: ui.mark !== false, full: !!ui.full });
    $("#pgWhy").textContent = chosen ? "Keep the page itself: its text and its pictures." : "This link has no video, so Guinevere can keep the page itself: its text and its pictures.";
    $("#pgSite").textContent = new URL(url).hostname.replace(/^www\./, "");
    $("#pgTitle").textContent = "Reading the page…";
    $("#pgStats").textContent = "";
    $("#pgLetter").textContent = ($("#pgSite").textContent[0] || "W").toUpperCase();
    $("#pgFolder").value = "";
    showError($("#pgError"), "");
    ov().hidden = false;
    render();
    const r = await call("page_preview", url, false);
    if (G.url !== url || ov().hidden) return;
    if (!r.ok) { $("#pgTitle").textContent = "Couldn't read this page"; showError($("#pgError"), r.error); render(); return; }
    G.info = r;
    const p = r.page;
    $("#pgSite").textContent = p.site;
    $("#pgTitle").textContent = p.title;
    $("#pgLetter").textContent = (r.first_letter || "W");
    $("#pgStats").textContent = [`About ${p.words.toLocaleString()} words`, `${p.pictures} picture${p.pictures === 1 ? "" : "s"}`,
      r.small ? `${r.small} icon${r.small === 1 ? "" : "s"} and tiny image${r.small === 1 ? "" : "s"} left out` : ""].filter(Boolean).join(" · ")
      + (p.words < 60 ? ". Little text here: try Let the page load fully first." : "");
    $("#pgFolder").value = r.folder;
    $("#pgFoldHint").textContent = `Site name, then the page. Saved in ${r.parent}. If the folder already exists, a number is added.`;
    render();
  }
  function close() { ov().hidden = true; G.url = ""; }
  function render() {
    $("#pgText").setAttribute("aria-pressed", String(G.text));
    $("#pgPics").setAttribute("aria-pressed", String(G.pics));
    $("#pgSum").setAttribute("aria-pressed", String(G.sum && G.text));
    $("#pgSum").disabled = !G.text;
    seg($("#pgMin"), MINS, G.min);
    $("#pgMin").closest(".gv-row").hidden = !G.pics;
    $("#pgMark").setAttribute("aria-checked", String(G.mark));
    $("#pgMark").closest(".gv-row").hidden = !(G.pics && G.text);
    $("#pgFull").setAttribute("aria-checked", String(G.full));
    const name = $("#pgFolder").value || "…";
    const n = G.info ? G.info.page.pictures - (G.min === "Keep all" ? 0 : G.info.small) : 0;
    $("#pgTree").innerHTML = `<div class="pg-root">${MI.folder}${esc(name)}</div>`
      + (G.text ? `<div class="pg-leaf">${esc(G.info ? G.info.docx : "page.docx")}</div>` : "")
      + (G.pics ? `<div class="pg-leaf">pictures\\ <span class="gv-meta">${G.info ? `up to ${Math.max(0, n)} files, picture 01…` : "…"}</span></div>` : "");
    $("#pgSave").disabled = !(G.text || G.pics) || !G.info;
    MORE.applyAi(ov());
  }
  function remember() {
    S.settings.page_ui = { text: G.text, pics: G.pics, sum: G.sum, min: G.min, mark: G.mark, full: G.full };
    call("set_setting", "page_ui", S.settings.page_ui);
  }
  async function save() {
    const req = { url: G.url, title: G.info && G.info.page.title, text: G.text, pictures: G.pics, summary: G.sum && G.text && MORE.allowed("pg"),
      min_size: G.min, mark: G.mark, full: G.full, folder: $("#pgFolder").value };
    $("#pgSave").disabled = true;
    const r = await call("page_save", req);
    if (!r.ok) { showError($("#pgError"), r.error); $("#pgSave").disabled = false; return; }
    remember();
    close();
    $("#url").value = "";
    toast("Saving the page…");
    schedulePoll(0);
  }
  function renderJobs(pages) {
    const box = $("#pageJobs");
    if (!box || $("#page-downloader").hidden) return;
    renderList(box, pages.map((j) => ({
      key: "p" + j.id,
      shape: JSON.stringify([j.state, j.title, !!j.folder]),
      sig: JSON.stringify([j.detail, j.frac]),
      html: () => {
        const chip = { Done: "e", Failed: "c", Cancelled: "" }[j.state] ?? "w";
        const acts = [];
        if (j.state === "Saving") acts.push(`<button class="btn red icon" data-pgcancel="${j.id}" aria-label="Stop saving">${MI.x}</button>`);
        if (j.folder) acts.push(`<button class="btn green" data-pgshow="${j.id}">Show folder</button>`);
        return `<div class="job ${j.state === "Saving" ? "running" : j.state === "Failed" ? "failed" : "done"}"><div class="job-row">
          <div class="thumb pg-thumb" aria-hidden="true">${MI.globe}</div>
          <div class="job-main"><div class="job-title"><b title="${esc(j.url)}">${esc(j.title || j.url)} · web page</b><span class="chip ${chip}">${esc(j.state)}</span></div>
          ${j.state === "Saving" ? '<div class="bar" data-f="bar"><i></i></div>' : ""}<div class="job-meta" data-f="meta"></div></div>${acts.join("")}</div></div>`;
      },
      patch: (el) => {
        const folder = j.folder ? " · " + j.folder.split(/[\\/]/).slice(-3).join("\\") : "";
        $('[data-f="meta"]', el).textContent = (j.detail || "") + (j.state === "Done" ? folder : "");
        const bar = $('[data-f="bar"]', el);
        if (bar) { bar.classList.toggle("busy", j.frac == null); bar.firstElementChild.style.setProperty("--p", (j.frac || 0).toFixed(3)); }
      },
    })), "");
  }
  function wire() {
    const o = ov();
    o.addEventListener("mousedown", (e) => { if (e.target === o) close(); });
    o.addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b) return;
      if (b.id === "pgText") G.text = !G.text;
      else if (b.id === "pgPics") G.pics = !G.pics;
      else if (b.id === "pgSum") G.sum = !G.sum;
      else if (b.id === "pgMark") G.mark = !G.mark;
      else if (b.id === "pgFull") G.full = !G.full;
      else if (b.dataset.v && b.closest("#pgMin")) G.min = b.dataset.v;
      else if (b.id === "pgSave") { save(); return; }
      else return;
      render();
    });
    $("#pgFolder").addEventListener("input", render);
    document.addEventListener("click", async (e) => {
      const c = e.target.closest("[data-pgcancel]"); if (c) { call("page_cancel", Number(c.dataset.pgcancel)); return; }
      const s = e.target.closest("[data-pgshow]"); if (s) call("page_show", Number(s.dataset.pgshow));
    });
    $("#clearBtn").addEventListener("click", () => call("page_clear"));
  }
  return { isPageError, open, openEmpty, close, renderJobs, wire };
})();

/* ================================================================== Papers */
const PP = (() => {
  const YEARS = ["Any year", "Since 2015", "Since 2020"], SORTS = ["Most relevant", "Most cited", "Newest"];
  const P = { q: "", years: "Any year", sort: "Most relevant", free: false, page: 1, list: [], count: 0, more: false,
              sel: new Map(), abs: new Set(), explain: {}, explaining: new Set(), words: [], busy: false, inited: false };

  function show() {
    if (!P.inited) {
      const ui = S.settings.papers_ui || {};
      P.years = YEARS.includes(ui.years) ? ui.years : "Any year";
      P.sort = SORTS.includes(ui.sort) ? ui.sort : "Most relevant";
      P.free = !!ui.free;
      P.inited = true;
    }
    seg($("#ppYears"), YEARS, P.years);
    seg($("#ppSort"), SORTS, P.sort);
    $("#ppFree").setAttribute("aria-checked", String(P.free));
    if (!P.list.length) setTimeout(() => $("#ppQuery").focus(), 50);
    renderBar();
  }
  function remember() {
    S.settings.papers_ui = { years: P.years, sort: P.sort, free: P.free };
    call("set_setting", "papers_ui", S.settings.papers_ui);
  }
  async function search(more) {
    const q = $("#ppQuery").value.trim();
    if (!q) { $("#ppQuery").focus(); return; }
    if (!more) { P.page = 1; P.q = q; P.abs.clear(); P.words = []; } else P.page += 1;
    showError($("#ppError"), "");
    const btn = more ? $("#ppMore") : $("#ppSearchBtn");
    btn.disabled = true;
    const label = btn.textContent;
    btn.innerHTML = '<span class="spin"></span>' + (more ? "Loading" : "Searching");
    const r = await call("papers_search", P.q, P.years, P.sort, P.free, P.page);
    btn.disabled = false; btn.textContent = label;
    if (!r.ok) { showError($("#ppError"), r.error); return; }
    P.list = more ? P.list.concat(r.papers) : r.papers;
    P.count = r.count; P.more = r.more;
    $("#ppResults").hidden = false;
    render();
    $("#ppWordChips").hidden = !P.words.length;
  }
  function render() {
    const free = P.list.filter((p) => p.free).length;
    $("#pp-res").textContent = P.count === 0 ? "No papers found" :
      `About ${P.count.toLocaleString()} paper${P.count === 1 ? "" : "s"} · ${free} of these ${P.list.length} have a free copy`;
    $("#ppList").innerHTML = P.list.map((p) => {
      const sel = P.sel.has(p.id), open = P.abs.has(p.id), ex = P.explain[p.id];
      const meta = [p.by, p.venue, p.year].filter(Boolean).map(esc).join(" · ");
      return `<div class="gv-row top pp-row" data-id="${esc(p.id)}">
        <button class="gv-check" role="checkbox" aria-checked="${sel}" aria-disabled="${!p.free}" aria-label="Select ${esc(p.title)}" data-pp-sel ${p.free ? "" : 'title="No free copy to download"'}>${MI.tick}</button>
        <div class="pp-main">
          <button class="pp-title" data-pp-open title="Open the paper's page in your browser">${esc(p.title)}</button>
          <div class="gv-meta">${meta}</div>
          <div class="gv-inline">
            <span class="gv-badge ${p.free ? "free" : ""}">${p.free ? "Free PDF · " + esc(p.free_label) : "No free copy"}</span>
            <span class="gv-meta">Cited by ${Number(p.cites).toLocaleString()}</span>
            ${p.abstract ? `<button class="gv-link" data-pp-abs aria-expanded="${open}">${open ? "Hide abstract" : "Abstract"}</button>` : `<span class="gv-meta">No abstract</span>`}
            <button class="gv-link" data-ai="pp" data-pp-explain ${P.explaining.has(p.id) ? "disabled" : ""} title="Uses ChatGPT: explains the abstract in plain words">${SPARK}${P.explaining.has(p.id) ? "Explaining…" : "Explain simply"}</button>
          </div>
          ${open ? `<p class="pp-abs">${esc(p.abstract)}</p>` : ""}
          ${ex ? `<div class="pp-explain"><span class="gv-lbl">${SPARK} In plain words</span><p>${esc(ex)}</p></div>` : ""}
        </div>
        ${p.free ? `<button class="btn small" data-pp-one>${MI.dl}PDF</button>` : `<button class="btn small" data-pp-cite title="Copies the citation, to ask your library or the author">Copy citation</button>`}
      </div>`;
    }).join("") || `<div class="empty">Nothing matched. Try fewer or different words${P.free ? ", or switch off Free copies only" : ""}.</div>`;
    $("#ppMore").hidden = !P.more;
    $("#ppWordChips").innerHTML = P.words.map((w) => `<button class="gv-chip" data-pp-word="${esc(w)}">${esc(w)}</button>`).join("");
    MORE.applyAi($("#ppResults"));
    renderBar();
  }
  function renderBar() {
    const n = P.sel.size;
    $("#ppBar").hidden = !n;
    $("#ppSelText").textContent = `${n} paper${n === 1 ? "" : "s"} selected`;
    $("#ppSelWhere").textContent = `· saved to downloads\\Papers\\${P.q || "…"}`;
    $("#ppDownload").innerHTML = `${MI.dl}Download ${n} PDF${n === 1 ? "" : "s"}`;
  }
  async function download(list) {
    const r = await call("papers_download", list, P.q || "Papers");
    if (!r.ok) return toast(r.error || "Couldn't start the download", 5000);
    toast(`Downloading ${list.length} PDF${list.length === 1 ? "" : "s"}…`);
    schedulePoll(0);
  }
  function renderDl(jobs) {
    $("#ppDownloads").hidden = !jobs.length;
    if (!jobs.length || $("#page-papers").hidden) return;
    $("#ppDlList").innerHTML = jobs.map((j) => {
      const live = j.state === "Downloading";
      const fails = j.failed.map((f) => `<div class="pp-fail"><span>${esc(f[0])}: ${esc(f[1])}</span>${f[2] ? `<button class="linkbtn" data-pp-link="${esc(f[2])}">Open in browser</button>` : ""}</div>`).join("");
      return `<div class="job ${live ? "running" : j.done ? "done" : "failed"}"><div class="job-row">
        <div class="job-main"><div class="job-title"><b>${esc(j.topic)} · ${j.count} paper${j.count === 1 ? "" : "s"}</b><span class="chip ${live ? "w" : j.failed.length && !j.done ? "c" : "e"}">${esc(j.state)}</span></div>
        ${live ? `<div class="bar"><i style="--p:${j.frac.toFixed(3)}"></i></div>` : ""}
        <div class="job-meta">${live ? `${j.done + j.failed.length} of ${j.count}${j.current ? " · " + esc(j.current) : ""}` : `${j.done} saved${j.failed.length ? `, ${j.failed.length} couldn't be downloaded` : ""}`}</div></div>
        ${live ? `<button class="btn red icon" data-pp-cancel="${j.id}" aria-label="Stop">${MI.x}</button>` : `<button class="btn green" data-pp-show="${j.id}">Show folder</button>`}
        </div>${fails ? `<div class="pp-fails">${fails}</div>` : ""}</div>`;
    }).join("");
  }
  function wire() {
    $("#ppForm").addEventListener("submit", (e) => { e.preventDefault(); search(false); });
    $("#ppMore").addEventListener("click", () => search(true));
    $("#ppYears").addEventListener("click", (e) => { const b = e.target.closest("[data-v]"); if (!b) return; P.years = b.dataset.v; show(); remember(); if (P.q) search(false); });
    $("#ppSort").addEventListener("click", (e) => { const b = e.target.closest("[data-v]"); if (!b) return; P.sort = b.dataset.v; show(); remember(); if (P.q) search(false); });
    $("#ppFree").addEventListener("click", () => { P.free = !P.free; show(); remember(); if (P.q) search(false); });
    $("#ppClearSel").addEventListener("click", () => { P.sel.clear(); render(); });
    $("#ppDownload").addEventListener("click", () => { download([...P.sel.values()]); P.sel.clear(); render(); });
    $("#ppClearDl").addEventListener("click", () => { call("papers_clear"); schedulePoll(0); });
    $("#ppWords").addEventListener("click", async () => {
      const b = $("#ppWords");
      if (!P.q) return;
      b.disabled = true;
      const r = await call("gpt_search_words", P.q);
      b.disabled = false;
      if (!r.ok) return toast(r.error || "ChatGPT couldn't suggest searches.", 5000);
      P.words = r.words;
      $("#ppWordChips").hidden = !P.words.length;
      render();
    });
    $("#page-papers").addEventListener("click", async (e) => {
      const t = e.target;
      const w = t.closest("[data-pp-word]"); if (w) { $("#ppQuery").value = w.dataset.ppWord; search(false); return; }
      const lk = t.closest("[data-pp-link]"); if (lk) { call("open_link", lk.dataset.ppLink); return; }
      const cn = t.closest("[data-pp-cancel]"); if (cn) { call("papers_cancel", Number(cn.dataset.ppCancel)); return; }
      const sh = t.closest("[data-pp-show]"); if (sh) { call("papers_show", Number(sh.dataset.ppShow)); return; }
      const row = t.closest(".pp-row"); if (!row) return;
      const p = P.list.find((x) => x.id === row.dataset.id); if (!p) return;
      if (t.closest("[data-pp-sel]")) { if (!p.free) return; P.sel.has(p.id) ? P.sel.delete(p.id) : P.sel.set(p.id, p); render(); }
      else if (t.closest("[data-pp-abs]")) { P.abs.has(p.id) ? P.abs.delete(p.id) : P.abs.add(p.id); render(); }
      else if (t.closest("[data-pp-open]")) call("open_link", p.link || p.oa_url);
      else if (t.closest("[data-pp-one]")) download([p]);
      else if (t.closest("[data-pp-cite]")) {
        const r = await call("copy_text", p.citation);
        if (!r.ok) { try { await navigator.clipboard.writeText(p.citation); } catch (_) { /* ignore */ } }
        toast("Citation copied");
      } else if (t.closest("[data-pp-explain]")) {
        P.explaining.add(p.id); render();
        const r = await call("gpt_explain", p.title, p.abstract);
        P.explaining.delete(p.id);
        if (!r.ok) toast(r.error || "ChatGPT couldn't explain it.", 5000); else P.explain[p.id] = r.text;
        render();
      }
    });
  }
  return { show, renderDl, wire };
})();

/* ================================================================== Faceclaims */
const FC = (() => {
  const GENDERS = ["Any", "Woman", "Man", "Non-binary"], AGES = ["Any", "18–25", "26–35", "36–45", "46 and over"];
  const HAIR = ["Black", "Brown", "Blonde", "Red", "Grey", "Dyed or unusual"], EYES = ["Brown", "Hazel", "Green", "Blue", "Grey"];
  const F = { gender: "Any", age: "Any", hair: [], eyes: [], count: "10", people: [], saved: [], busy: false, inited: false, crit: "" };
  const AGE_LABEL = { Any: "Any adult" };

  function show() {
    if (!F.inited) {
      const ui = S.settings.fc_ui || {};
      Object.assign(F, { gender: GENDERS.includes(ui.gender) ? ui.gender : "Any", age: AGES.includes(ui.age) ? ui.age : "Any",
        hair: (ui.hair || []).filter((h) => HAIR.includes(h)), eyes: (ui.eyes || []).filter((h) => EYES.includes(h)), count: ui.count === "20" ? "20" : "10" });
      $("#fcHeritage").value = ui.heritage || ""; $("#fcExtra").value = ui.extra || "";
      F.inited = true;
    }
    renderForm(); renderGate(); renderSaved();
  }
  function renderForm() {
    chips($("#fcGender"), GENDERS, F.gender);
    $("#fcAge").innerHTML = AGES.map((a) => `<button class="gv-chip" role="radio" aria-checked="${F.age === a}" data-v="${esc(a)}">${esc(AGE_LABEL[a] || a)}</button>`).join("");
    chips($("#fcHair"), HAIR, F.hair, true);
    chips($("#fcEyes"), EYES, F.eyes, true);
    seg($("#fcCount"), ["10", "20"], F.count);
    $("#fcFind").innerHTML = F.busy ? '<span class="spin"></span>Finding faceclaims…' : `${SPARK}Find faceclaims`;
    $("#fcFind").disabled = F.busy || !MORE.allowed("fc");
  }
  function renderGate() {
    if (!$("#fcSignIn")) return;
    const g = MORE.gpt || {};
    const ok = MORE.allowed("fc");
    $("#fcSignIn").hidden = ok;
    $("#fcConn").hidden = !ok;
    if (!ok) {
      const signing = g.signing_in;
      if (g.signed_in && g.plan_usage) {
        $("#fcSignTitle").textContent = "Faceclaims is switched off";
        $("#fcSignText").textContent = "Turn it on in Settings › ChatGPT › What may use it.";
        $("#fcSignBtn").textContent = "Open Settings";
      } else {
        $("#fcSignTitle").textContent = "Faceclaims uses your ChatGPT plan";
        $("#fcSignText").textContent = signing ? "Finish signing in in the browser window that opened." : "Sign in once. Guinevere only sends the look you describe here, and stops when your limit is reached.";
        $("#fcSignBtn").textContent = signing ? "Waiting for your browser…" : g.signed_in ? "Allow plan use" : "Sign in with ChatGPT";
      }
      $("#fcSignBtn").disabled = !!signing;
    }
    renderForm();
  }
  function crit() {
    return { gender: F.gender, age: F.age, hair: F.hair, eyes: F.eyes, heritage: $("#fcHeritage").value.trim(), extra: $("#fcExtra").value.trim(), count: F.count };
  }
  function remember() {
    const c = crit();
    S.settings.fc_ui = c;
    call("set_setting", "fc_ui", c);
  }
  function renderSteps() {
    const box = $("#fcProgress");
    if (!box || box.hidden) return;
    const st = MORE.gpt && MORE.gpt.steps && MORE.gpt.steps.fc;
    if (st && st.length) $("#fcSteps").innerHTML = stepsHTML(st);
  }
  async function find() {
    if (F.busy) return;
    F.busy = true; renderForm(); showError($("#fcError"), ""); remember();
    $("#fcProgress").hidden = false; $("#fcResults").hidden = true;
    $("#fcSteps").innerHTML = stepsHTML([["Asking ChatGPT for names", "", "now", null], ["Checking each name on Wikidata", "Real person, actor, alive, 18 or older", "wait", null]]);
    schedulePoll(300);
    const c = crit();
    const r = await call("fc_find", c);
    F.busy = false; renderForm();
    $("#fcProgress").hidden = true;
    if (r.stopped) { if (F.people.length) $("#fcResults").hidden = false; return; }
    if (!r.ok) { showError($("#fcError"), r.error || "Couldn't find faceclaims."); return; }
    F.people = r.people;
    F.crit = [c.gender !== "Any" ? c.gender : "", c.age !== "Any" ? c.age : "adults", c.hair.length ? c.hair.join(" or ").toLowerCase() + " hair" : "",
      c.eyes.length ? c.eyes.join(" or ").toLowerCase() + " eyes" : "", c.heritage, c.extra].filter(Boolean).join(" · ");
    renderResults();
  }
  function card(p, savedList) {
    const saved = savedList.some((s) => s.wikidata === p.wikidata);
    const initials = p.name.split(/\s+/).map((w) => w[0]).slice(0, 2).join("");
    const traits = (p.traits || []).map((t) => `<span class="gv-badge ${t.sure ? "free" : ""}">${t.sure ? "✓" : "~"} ${esc(t.trait)}</span>`).join("");
    return `<article class="gv-person" data-qid="${esc(p.wikidata)}" aria-label="${esc(p.name)}">
      <div class="gv-photo">${p.photo ? `<img src="${esc(p.photo)}" alt="Photo of ${esc(p.name)}" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">` : ""}<span class="gv-initials" aria-hidden="true">${esc(initials)}</span>
        <button class="gv-star" aria-pressed="${saved}" aria-label="${saved ? "Remove " + esc(p.name) + " from saved" : "Save " + esc(p.name)}" data-fc-save>${MI.star}</button></div>
      <div class="gv-pname gv-ell" title="${esc(p.name)}">${esc(p.name)}</div>
      <div class="gv-meta">${p.age} · ${p.known_for ? "known for " + esc(p.known_for) : esc(p.description || "")}</div>
      <div class="gv-chips sm">${traits}</div>
      <button class="gv-link" data-fc-photos>See photos</button>
    </article>`;
  }
  function renderResults() {
    $("#fcResults").hidden = false;
    $("#fc-res").textContent = F.people.length ? `${F.people.length} match${F.people.length === 1 ? "" : "es"}` : "No matches";
    $("#fcSummary").textContent = F.crit;
    const cp = $("#fcCopy");
    cp.hidden = !F.people.length; cp.dataset.done = "false"; cp.lastElementChild.textContent = "Copy names"; cp.setAttribute("aria-label", "Copy all names as a list");
    $("#fcGrid").innerHTML = F.people.map((p) => card(p, F.saved)).join("")
      || `<div class="empty">ChatGPT's suggestions couldn't be confirmed as adult actors. Try a wider age range or fewer details.</div>`;
  }
  function renderSaved() {
    $("#fcSavedSec").hidden = !F.saved.length;
    $("#fcSaved").innerHTML = F.saved.map((p) => card(p, F.saved)).join("");
  }
  function wire(data) {
    F.saved = data.fc_saved || [];
    const pick = (el, key, multi) => el.addEventListener("click", (e) => {
      const b = e.target.closest("[data-v]"); if (!b) return;
      const v = b.dataset.v;
      if (multi) F[key] = F[key].includes(v) ? F[key].filter((x) => x !== v) : F[key].concat([v]);
      else F[key] = v;
      renderForm();
    });
    pick($("#fcGender"), "gender"); pick($("#fcAge"), "age"); pick($("#fcHair"), "hair", true); pick($("#fcEyes"), "eyes", true); pick($("#fcCount"), "count");
    $("#fcFind").addEventListener("click", find);
    $("#fcCopy").addEventListener("click", async () => {
      const r = await call("copy_text", F.people.map((p) => p.name).join("\n"));
      if (r && r.ok === false) { toast("Couldn't copy the names"); return; }
      const cp = $("#fcCopy");
      cp.dataset.done = "true"; cp.lastElementChild.textContent = "Copied"; cp.setAttribute("aria-label", "All names copied");
    });
    $("#fcSignBtn").addEventListener("click", () => {
      const g = MORE.gpt || {};
      if (g.signed_in && g.plan_usage) { S.settings.settings_section = "ai"; navigate("settings"); }
      else MORE.signIn();
    });
    $("#page-faceclaims").addEventListener("click", async (e) => {
      const art = e.target.closest(".gv-person"); if (!art) return;
      const qid = art.dataset.qid;
      const p = F.people.find((x) => x.wikidata === qid) || F.saved.find((x) => x.wikidata === qid);
      if (!p) return;
      if (e.target.closest("[data-fc-save]")) { F.saved = await call("fc_toggle_save", p); renderSaved(); if (F.people.length) renderResults(); }
      else if (e.target.closest("[data-fc-photos]")) call("open_link", p.search);
    });
  }
  return { show, renderGate, wire, renderSteps };
})();

window.MORE = MORE; window.PG = PG; window.PP = PP; window.FC = FC; window.DOCK = DOCK;
if (S.initData) { MORE.init(S.initData); MORE.show(S.page); }
