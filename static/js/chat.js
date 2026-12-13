// BidSage AI chat client
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const REDUCE = matchMedia("(prefers-reduced-motion: reduce)").matches;
const SID = (() => { try { let s = localStorage.getItem("bidsage-sid"); if (!s) { s = Math.random().toString(36).slice(2) + Date.now().toString(36); localStorage.setItem("bidsage-sid", s); } return s; } catch { return "anon-" + Math.random().toString(36).slice(2); } })();
const DOMAIN = { gndec: "GNDEC & VTU", bidsure: "BidSure & tenders", ai: "AI concepts", smalltalk: "Small talk", tool: "Tool" };
let HISTORY = [];
let speak = false;

// tiny safe markdown: escape first, then bold / italic / links / lists / paragraphs
function md(src) {
  const lines = esc(src).split("\n");
  let html = "", list = null;
  const inline = t => t.replace(/\*\*\*(.+?)\*\*\*/g, "<strong><em>$1</em></strong>").replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*(?!\s)(.+?)\*/g, "$1<em>$2</em>").replace(/(^|\s)_(.+?)_(?=\s|$|[.,])/g, "$1<em>$2</em>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
  const close = () => { if (list) { html += `</${list}>`; list = null; } };
  for (const l of lines) {
    let m;
    if ((m = l.match(/^\s*[-•]\s+(.*)/))) { if (list !== "ul") { close(); html += "<ul>"; list = "ul"; } html += `<li>${inline(m[1])}</li>`; }
    else if ((m = l.match(/^\s*\d+\.\s+(.*)/))) { if (list !== "ol") { close(); html += "<ol>"; list = "ol"; } html += `<li>${inline(m[1])}</li>`; }
    else if (!l.trim()) { close(); }
    else { close(); html += `<p>${inline(l)}</p>`; }
  }
  close();
  return html;
}

function scrollEnd() { const log = $("#log"); log.scrollTo({ top: log.scrollHeight, behavior: REDUCE ? "auto" : "smooth" }); }

const icon = (id, cls = "") => `<svg class="i ${cls}"><use href="#i-${id}"/></svg>`;
const MARK = `<span class="mark" aria-hidden="true">${icon("sage")}</span>`;
function welcome() {
  const hour = new Date().getHours();
  const hi = hour < 5 ? "Hello" : hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  $("#inner").innerHTML = `<div class="welcome">
    <div class="hero-mark" aria-hidden="true">${icon("sage")}</div>
    <h1>${hi}! I'm BidSage AI <span class="wave" aria-hidden="true">👋</span></h1>
    <p>Your AI guide to <b>GNDEC Bidar</b>, <b>VTU rules</b> and the <b>BidSure</b> project. Type a question, use Hinglish, or tap the mic and speak.</p>
    <button class="made" data-team><span class="stack"><span class="av lead">SF</span><span class="av a2">SA</span><span class="av a3">SR</span><span class="av a4">VR</span></span><span>Made by <b>Team Fahad</b> · CSE, GNDEC Bidar</span></button>
    <div class="starters">${[["college", "t-g", "Which branches are offered?", "Courses at GNDEC"], ["calc", "t-k", "I got 22 in internals, how much do I need?", "VTU marks calculator"],
      ["doc", "t-b", "What is BidSure?", "The team's tender project"], ["search", "t-k", "Check GSTIN 29AARFB2209Q1ZU", "Live GSTIN validator"],
      ["home", "t-g", "Is there a hostel for girls?", "Campus life"], ["chip", "t-v", "How do you work?", "See the AI inside"]]
      .map(([i, c, q, sub]) => `<button class="starter" data-q="${esc(q)}"><span class="tile ${c}">${icon(i)}</span><b>${esc(q)}</b><span>${sub}</span></button>`).join("")}</div></div>`;
  $$(".starter").forEach(b => b.onclick = () => send(b.dataset.q));
  $$("[data-team]").forEach(b => b.onclick = openTeam);
}

function addUser(text) {
  $(".welcome")?.remove();
  $("#inner").insertAdjacentHTML("beforeend", `<div class="msg user"><div class="bubble">${esc(text)}</div></div>`);
  scrollEnd();
}
function typing(on) {
  $("#typing")?.remove();
  
  if (on) { $("#inner").insertAdjacentHTML("beforeend", `<div class="msg bot" id="typing">${MARK}<div class="bubble typing" aria-label="BidSage AI is typing"><i></i><i></i><i></i></div></div>`); scrollEnd(); }
}

function addBot(r) {
  const d = r.domain || "none";
  const conf = Math.round((r.confidence || 0) * 100);
  const id = "m" + r.id;
  const el = document.createElement("div");
  el.innerHTML = `<div class="msg bot">${MARK}<div class="bubble">
      ${md(r.reply)}
      <div class="meta">
        <span class="tag ${r.engine === "gemini" ? "gemini" : d}">${r.engine === "gemini" ? "Gemini" : esc(DOMAIN[r.domain] || "Not sure")}</span>
        ${r.domain && !["smalltalk","tool"].includes(r.domain) ? `<span>${conf}% match</span>` : ""}
        <span>${r.ms} ms</span>
        ${r.source ? `<span title="Source">· ${esc(r.source)}</span>` : ""}
        <span class="sp"></span>
        <button class="why" data-t="${id}">${icon("steps")}How I answered</button>
        <button class="fb" data-v="1" data-id="${r.id}" aria-label="Helpful" title="Helpful">${icon("up")}</button><button class="fb" data-v="-1" data-id="${r.id}" aria-label="Not helpful" title="Not helpful">${icon("down")}</button>
      </div>
      <div class="trace" id="${id}">${traceHtml(r)}</div>
    </div></div>
    ${r.suggestions?.length ? `<div class="chips">${r.suggestions.map(s => `<button class="chip">${esc(s)}</button>`).join("")}</div>` : ""}`;
  $("#inner").append(...el.children);
  const last = $("#inner").lastElementChild;
  $$(".chip", last.parentElement.lastElementChild.classList.contains("chips") ? last : document.createElement("div")).forEach(c => c.onclick = () => send(c.textContent));
  $$(".why").forEach(b => b.onclick = () => $("#" + b.dataset.t).classList.toggle("on"));
  $$(".fb").forEach(b => b.onclick = async () => {
    $$(`.fb[data-id="${b.dataset.id}"]`).forEach(x => x.classList.remove("on")); b.classList.add("on");
    fetch("/api/feedback", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: +b.dataset.id, value: +b.dataset.v }) });
  });
  scrollEnd();
  glass(r);
  if (speak && "speechSynthesis" in window) {
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(r.reply.replace(/[*_#>`]|\[([^\]]+)\]\([^)]+\)/g, "$1").replace(/https?:\/\/\S+/g, "").slice(0, 600));
    u.lang = "en-IN"; u.rate = 1.02; speechSynthesis.speak(u);
  }
}

function traceHtml(r) {
  return `<div class="steps">${r.trace.map((s, i) => `<div class="step on"><span class="n">${i + 1}</span><span><b>${esc(s.step)}</b><span>${esc(s.detail)}</span></span></div>`).join("")}</div>`;
}

const COLORS = { gndec: "var(--saffron)", bidsure: "var(--teal)", ai: "var(--violet)", smalltalk: "var(--slate)" };
async function glass(r) {
  const g = $("#glass");
  if (!g || getComputedStyle($(".glass")).display === "none") return;
  g.innerHTML = `<div class="steps">${r.trace.map((s, i) => `<div class="step"><span class="n">${i + 1}</span><span><b>${esc(s.step)}</b><span>${esc(s.detail)}</span></span></div>`).join("")}</div>
    ${r.matches?.length ? `<h3>Closest knowledge entries</h3><div class="bars">${r.matches.map(m => `<div class="bar"><div class="t"><span>${esc(m.title)}</span></div><div class="tr"><i style="width:0;background:${COLORS[m.domain] || "var(--slate)"}" data-w="${Math.min(100, m.score * 100)}"></i></div><span class="v">${m.score.toFixed(2)}</span></div>`).join("")}</div>
      <div class="thr" style="margin-top:8px"><span>Answer ≥ 0.26</span><span>Confident ≥ 0.42</span><span>Below: fallback${r.engine === "gemini" ? " / Gemini" : ""}</span></div>` : `<p class="empty" style="margin-top:12px">Answered by a built-in tool: no matching needed.</p>`}
    <div class="kpi2" style="margin-top:14px"><div><span>Intent</span><b style="font-size:15px">${esc(r.intent)}</b></div><div><span>Time</span><b>${r.ms} ms</b></div></div>`;
  const steps = $$(".step", g);
  for (const s of steps) { s.classList.add("on"); await new Promise(res => setTimeout(res, REDUCE ? 0 : 140)); }
  $$(".bar i", g).forEach(i => i.style.width = i.dataset.w + "%");
}

async function send(text) {
  text = (text || "").trim();
  if (!text) return;
  $("#msg").value = ""; grow();
  addUser(text); HISTORY.push({ role: "user", text }); save();
  typing(true);
  const t0 = performance.now();
  try {
    const r = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message: text, session_id: SID }) }).then(x => x.json());
    await new Promise(res => setTimeout(res, Math.max(0, 450 - (performance.now() - t0)))); // a short pause reads as "thinking"
    typing(false);
    if (r.reply) { addBot(r); HISTORY.push({ role: "bot", r }); save(); }
    else throw new Error(r.detail || "error");
  } catch (e) {
    typing(false);
    addBot({ id: 0, reply: "I couldn't reach the server. Check your connection and try again. If the site was asleep, it can take up to a minute to wake up.", domain: null, confidence: 0, ms: 0, trace: [{ step: "Network", detail: String(e) }], matches: [], suggestions: [text] });
  }
}
function save() { try { sessionStorage.setItem("bidsage-chat", JSON.stringify(HISTORY.slice(-40))); } catch {} }
function restore() {
  try { HISTORY = JSON.parse(sessionStorage.getItem("bidsage-chat") || "[]"); } catch { HISTORY = []; }
  if (!HISTORY.length) return welcome();
  $("#inner").innerHTML = "";
  for (const h of HISTORY) h.role === "user" ? addUser(h.text) : addBot(h.r);
}

// composer
const ta = $("#msg");
function grow() { ta.style.height = "auto"; ta.style.height = Math.min(ta.scrollHeight, 140) + "px"; }
ta.addEventListener("input", grow);
ta.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(ta.value); } });
$("#form").onsubmit = e => { e.preventDefault(); send(ta.value); };
$$("[data-q]").forEach(b => b.onclick = () => send(b.dataset.q));
$("#clear").onclick = () => { HISTORY = []; save(); welcome(); $("#glass").innerHTML = `<div class="empty">Send a message to watch the engine work.</div>`; ta.focus(); };
$("#speak").onclick = () => { speak = !speak; $("#speak").classList.toggle("on", speak); $("#speak").setAttribute("aria-pressed", speak); if (!speak && "speechSynthesis" in window) speechSynthesis.cancel(); };

// voice input (Chrome / Edge / Android)
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
if (!SR) $("#mic").style.display = "none";
else {
  let rec = null;
  $("#mic").onclick = () => {
    if (rec) { rec.stop(); return; }
    rec = new SR(); rec.lang = "en-IN"; rec.interimResults = true;
    $("#mic").classList.add("rec"); ta.placeholder = "Listening…";
    rec.onresult = e => { ta.value = [...e.results].map(x => x[0].transcript).join(""); grow(); if (e.results[e.results.length - 1].isFinal) send(ta.value); };
    rec.onend = () => { $("#mic").classList.remove("rec"); ta.placeholder = "Ask about GNDEC, VTU, BidSure… or just say hi"; rec = null; };
    rec.start();
  };
}

fetch("/api/info").then(r => r.json()).then(i => {
  $("#engine").textContent = i.engine === "built-in" ? "built-in NLP engine" : "Gemini + built-in engine";
  $("#kb").innerHTML = `<div><span>Knowledge topics</span><b>${i.entries}</b></div><div><span>Example questions</span><b>${i.examples}</b></div>`;
});
const dlg = $("#team");
function openTeam() { if (dlg.showModal) dlg.showModal(); else dlg.setAttribute("open", ""); }
$("#teamBtn").onclick = openTeam; $("#teamLink").onclick = openTeam;
$("#teamClose").onclick = () => dlg.close();
dlg.addEventListener("click", e => { if (e.target === dlg) dlg.close(); });
restore();
ta.focus();
try { const q = sessionStorage.getItem("bidsage-ask"); if (q) { sessionStorage.removeItem("bidsage-ask"); send(q); } } catch {}
