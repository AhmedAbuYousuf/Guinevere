/* Guinevere — Home: one text bar.
   Stage 1 of the assistant: plain built-in rules, no ChatGPT needed.
     - a link                      -> stays on Home: "Fetching the video…", then the Downloader's usual pop-up opens
                                      over Home (playlists get the picker); audio words pick "Audio only"; after
                                      Download, a live progress card in the conversation
     - "save/keep … page" + a link -> offers the Save page pop-up
     - "open/show/go to …", "my …" -> opens that module
     - a module named alone        -> offers to open it
     - anything else               -> what Home can do, with shortcuts */
"use strict";

const HM = (() => {
  const MODS = [
    [/(download|queue|downloader)/, "downloader", "Downloader"], [/(project|board|task)/, "projects", "Projects"],
    [/(split)/, "splitter", "Splitter"], [/(share|localsend|send)/, "share", "Share"],
    [/(extract|ocr|scan|read text)/, "extractor", "Extractor"], [/(paper|research|article)/, "papers", "Papers"],
    [/(faceclaim|face claim|actor|actress)/, "faceclaims", "Faceclaims"], [/(setting|preference)/, "settings", "Settings"],
  ];
  const CHIPS = [
    ["Download a video", () => { navigate("downloader"); const u = $("#url"); if (u) u.focus(); }],
    ["Save a web page", () => { if (window.PG && PG.openEmpty) PG.openEmpty(); else navigate("downloader"); }],
    ["Show my downloads", () => navigate("downloader")],
    ["Open Projects", () => navigate("projects")],
  ];
  const H = { msgs: [], wired: false };

  function greeting() {
    const h = new Date().getHours();
    const name = (S.initData && S.initData.user_name) || "";
    return (h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening") + (name ? ", " + name : "");
  }

  /* what Guinevere answers; each reply is a list of messages, and some carry an action */
  function reply(text) {
    const low = text.toLowerCase();
    const url = (text.match(/https?:\/\/\S+/i) || [])[0];
    if (url && /(save|keep).*(page|article)|web ?page/.test(low)) {
      return [{ kind: "text", text: "That’s a web page, so I’ll keep its text and pictures. Check the options, then press Save page." },
              { kind: "open", btn: "Open Save page", go: () => window.PG && PG.open(url, true) }];
    }
    if (url) {
      const audio = /(audio|mp3|song|music|podcast)/.test(low), list = /[?&]list=|\/playlist/i.test(url);
      const msg = { kind: "fetch", text: list ? "Fetching the playlist…" : "Fetching the video…" };
      return [msg, { kind: "run", go: () => fetchLink(url, audio, msg) }];
    }
    const open = /^(show|open|go to|take me to|switch to)\b/.test(low) || /\bmy\b/.test(low);
    const mod = MODS.find((m) => m[0].test(low));
    if (mod && open) {
      const extra = mod[1] === "downloader" && /(list|queue|downloads)/.test(low) ? " Your queue is there, newest first." : "";
      return [{ kind: "text", text: `Opening ${mod[2]}.${extra}` }, { kind: "run", go: () => navigate(mod[1]) }];
    }
    if (mod) {
      return [{ kind: "text", text: `I can open ${mod[2]} for you. Doing things in it from here is coming next.` },
              { kind: "open", btn: "Open " + mod[2], go: () => navigate(mod[1]) }];
    }
    return [{ kind: "help", text: "I didn’t get that. For now I can download from a link, save a web page, and open any module. Try one of these:" }];
  }

  /* Look the link up while staying on Home, then open the Downloader's own pop-up over Home */
  async function fetchLink(url, audio, msg) {
    const res = await call("look_up", url);
    if (!res || !res.ok) {
      const err = (res && res.error) || "Couldn't look up that link.";
      if (window.PG && PG.isPageError(err)) {
        Object.assign(msg, { kind: "open", text: "That link has no video, but I can keep the page itself: its text and pictures.", btn: "Save this page", go: () => PG.open(url) });
        render(); PG.open(url); return;
      }
      Object.assign(msg, { kind: "error", text: err });
      render(); return;
    }
    const i = res.info;
    msg.kind = "text";
    msg.text = i.is_playlist
      ? `Found it: ${i.title}, ${i.count} videos. Untick any you don’t want.`
      : `Found it: ${i.title}. Choose what to save.`;
    render();
    if (S.page !== "home") return;  // they moved on while it was fetching
    S.info = i; S.url = url;
    S.clip = { from: "", to: "" };
    S.selected = new Set((i.entries || []).map((e) => e.index));
    if (audio) S.mode = "Audio only";
    openLookup();
  }

  /* the pop-up's Download was pressed while on Home */
  function started(jobId, info, picked) {
    const n = info && info.is_playlist ? picked : 0;
    H.msgs.push({ kind: "text", text: n ? `Downloading ${n} video${n === 1 ? "" : "s"}, one after another. They’re in the Downloader’s queue, and the corner card shows them on other pages.`
                                        : "Downloading. It’s in the Downloader’s queue, and the corner card shows it on other pages." });
    H.msgs.push({ kind: "job", id: jobId, title: (info && info.title) || "Download" });
    render();
  }
  function onJobs(jobs) {
    H.jobs = jobs;
    if (S.page === "home" && H.msgs.some((m) => m.kind === "job")) patchJobs();
  }
  function jobState(id) {
    const j = (H.jobs || []).find((x) => x.id === id);
    if (!j) return { pct: "", frac: 0, meta: "Starting", live: true };
    const live = ["queued", "running", "processing", "transcribing"].includes(j.state);
    const pct = j.is_playlist ? `${j.done_count} of ${j.items.length}` : j.state === "done" ? "Done" : j.state === "failed" ? "Failed"
      : j.state === "cancelled" ? "Stopped" : j.state === "paused" ? "Paused" : j.fraction == null ? "" : Math.round(j.fraction * 100) + "%";
    const frac = j.state === "done" ? 1 : j.is_playlist ? (j.items.length ? j.done_count / j.items.length : 0) : j.fraction;
    return { pct, frac, meta: [j.label, j.state === "queued" ? "Waiting its turn" : j.detail].filter(Boolean).join(" · "), live, state: j.state };
  }
  function patchJobs() {
    $$("[data-hm-job]").forEach((el) => {
      const st = jobState(Number(el.dataset.hmJob));
      $(".hm-pct", el).textContent = st.pct;
      $(".hm-meta", el).textContent = st.meta;
      const bar = $(".gv-track", el);
      bar.classList.toggle("busy", st.frac == null && st.live);
      bar.firstElementChild.style.setProperty("--p", Number(st.frac || 0).toFixed(3));
      $("[data-hm-stop]", el).hidden = !st.live && st.state !== "paused";
    });
  }

  function send(raw) {
    const text = String(raw || "").trim();
    if (!text) return;
    const answer = reply(text);
    H.msgs.push({ kind: "me", text });
    answer.forEach((m) => { if (m.kind !== "run") H.msgs.push(m); });
    $$("[data-hm-in]").forEach((i) => { i.value = ""; });
    render();
    const run = answer.find((m) => m.kind === "run");
    if (run) run.go();
    else { const i = $("#hmDockbar [data-hm-in]"); if (i) i.focus(); }
  }

  const chipsHTML = () => CHIPS.map((c, i) => `<button class="gv-chip" data-hm-chip="${i}">${esc(c[0])}</button>`).join("");

  function render() {
    $("#hmHi").textContent = greeting();
    const thread = H.msgs.length > 0;
    $("#hmHero").hidden = thread;
    $("#hmThread").hidden = !thread;
    $("#hmDockbar").hidden = !thread;
    if (!thread) return;
    $("#hmMsgs").innerHTML = H.msgs.map((m, i) => {
      if (m.kind === "me") return `<div class="hm-row me"><div class="hm-me">${esc(m.text)}</div></div>`;
      let body = m.text ? `<p class="hm-text">${esc(m.text)}</p>` : "";
      if (m.kind === "fetch") body = `<div class="hm-fetch" role="status"><span class="gv-spin" aria-hidden="true"></span><span>${esc(m.text)}</span></div>`;
      if (m.kind === "error") body = `<p class="hm-text" style="color:#FF8DA8">${esc(m.text)}</p>`;
      if (m.kind === "open") body += `<div><button class="btn" data-hm-go="${i}">${esc(m.btn)}</button></div>`;
      if (m.kind === "job") body = `<div class="hm-card" data-hm-job="${m.id}">
          <div class="hm-card-top"><b class="gv-ell">${esc(m.title)}</b><span class="gv-meta hm-pct"></span></div>
          <span class="gv-track"><i style="--p:0"></i></span><span class="gv-meta hm-meta"></span>
          <div class="hm-card-acts"><button class="btn small" data-hm-open>Open Downloader</button><button class="btn small red" data-hm-stop="${m.id}">Stop</button></div></div>`;
      if (m.kind === "help") body += `<div class="gv-chips">${chipsHTML()}</div>`;
      return `<div class="hm-row"><span class="hm-av" aria-hidden="true"><img src="guinevere-icon.png" alt=""></span><div class="hm-g">${body}</div></div>`;
    }).join("");
    patchJobs();
  }

  function wire() {
    if (H.wired) return;
    H.wired = true;
    $("#hmChips").innerHTML = chipsHTML();
    $$("[data-hm-form]").forEach((f) => f.addEventListener("submit", (e) => {
      e.preventDefault();
      send($("[data-hm-in]", f).value);
    }));
    $("#page-home").addEventListener("click", (e) => {
      const c = e.target.closest("[data-hm-chip]");
      if (c) { CHIPS[Number(c.dataset.hmChip)][1](); return; }
      const g = e.target.closest("[data-hm-go]");
      if (g) { const m = H.msgs[Number(g.dataset.hmGo)]; if (m && m.go) m.go(); return; }
      if (e.target.closest("[data-hm-open]")) { navigate("downloader"); return; }
      const st = e.target.closest("[data-hm-stop]");
      if (st) { call("cancel", Number(st.dataset.hmStop)).then(() => poll()); return; }
      if (e.target.closest("#hmReset")) { H.msgs = []; render(); const i = $("#hmHero [data-hm-in]"); if (i) i.focus(); }
    });
  }

  function show() {
    wire();
    render();
    const i = H.msgs.length ? $("#hmDockbar [data-hm-in]") : $("#hmHero [data-hm-in]");
    if (i) setTimeout(() => i.focus(), 30);
  }

  return { show, send, reply, render, started, onJobs };
})();
window.HM = HM;
// app.js may have opened Home before this file loaded
if (typeof S !== "undefined" && S.page === "home") HM.show();
