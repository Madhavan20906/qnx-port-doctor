"""Self-contained interactive HTML report (no network, no external assets).

Open report.html in any browser: filter by severity, search, click a file in
"Where the port work is" to focus it, expand a rule to see each hit in context
with the QNX fix.
"""
import json
import os
from typing import Dict, List, Optional

from . import __version__
from .report import SEV_ORDER, counts, effort, group, score
from .scanner import ScanResult


def _data(res: ScanResult, sdp_note: str, generated: List[str], ai: Optional[Dict[str, str]]):
    rules = {}
    for rid, fs in group(res.findings).items():
        r = fs[0].rule
        rules[rid] = {"title": r.title, "fix": r.fix, "api": r.qnx_api, "shim": r.shim,
                      "ai": (ai or {}).get(rid)}
    return {
        "meta": {
            "project": os.path.basename(res.root.rstrip("/\\")) or res.root,
            "root": res.root, "files": res.files_scanned, "lines": res.lines_scanned,
            "build": res.build_system, "sdp": sdp_note, "sdpUsed": not sdp_note.startswith(("not used", "unavailable")),
            "score": score(res.findings), "effort": effort(score(res.findings)),
            "counts": counts(res.findings), "version": __version__,
            "generated": [os.path.relpath(p, res.root).replace(os.sep, "/") for p in generated],
        },
        "order": list(group(res.findings).keys()),
        "rules": rules,
        "findings": [{"r": f.rule.id, "s": f.severity, "p": f.path, "l": f.line, "m": f.match,
                      "n": f.notes, "g": f.guarded, "x": f.context, "xs": f.ctx_start}
                     for f in res.findings],
    }


def to_html(res: ScanResult, sdp_note: str, generated: List[str], ai: Optional[Dict[str, str]] = None) -> str:
    data = json.dumps(_data(res, sdp_note, generated, ai)).replace("</", "<\\/")
    return TEMPLATE.replace("__DATA__", data).replace("__VERSION__", __version__)


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>QNX 8.0 port survey</title>
<style>
:root{
  --canvas:#EEF1F4; --paper:#FFFFFF; --ink:#172230; --muted:#5E6C7B; --rule:#D6DDE4; --wash:#F6F8FA;
  --error:#B42318; --warning:#A15C07; --verify:#1F5FA0; --info:#7A8693; --ok:#0F7663;
  --sans:"Segoe UI Variable Text","Segoe UI",system-ui,-apple-system,"Helvetica Neue",Arial,sans-serif;
  --display:"Segoe UI Variable Display","Segoe UI",system-ui,-apple-system,"Helvetica Neue",Arial,sans-serif;
  --mono:"Cascadia Code","JetBrains Mono",Consolas,"SFMono-Regular",Menlo,monospace;
}
*{box-sizing:border-box}
html{background:var(--canvas);color:var(--ink);font:15px/1.5 var(--sans);-webkit-font-smoothing:antialiased}
body{margin:0}
a{color:var(--verify)}
:focus-visible{outline:2px solid var(--verify);outline-offset:2px;border-radius:3px}
.wrap{max-width:1240px;margin:0 auto;padding:0 28px}

/* ---------- header ---------- */
header.top{background:var(--paper);border-bottom:1px solid var(--rule)}
header.top .wrap{display:grid;grid-template-columns:1fr minmax(320px,420px);gap:40px;align-items:end;padding-top:34px;padding-bottom:28px}
.kicker{color:var(--muted);font-size:14px;margin:0 0 6px}
h1{font:650 44px/1.05 var(--display);letter-spacing:-.02em;margin:0;word-break:break-word}
.verdict{margin:14px 0 0;font-size:17px;max-width:62ch}
.facts{display:flex;flex-wrap:wrap;gap:6px 22px;margin:14px 0 0;padding:0;list-style:none;color:var(--muted);font-size:14px}
.facts b{color:var(--ink);font-weight:600}
.sdp-yes b{color:var(--ok)}

/* effort scale */
.scale{font-size:13px;color:var(--muted)}
.scale .score{font:650 40px/1 var(--display);color:var(--ink);letter-spacing:-.02em}
.scale .score small{font:500 15px var(--sans);color:var(--muted);margin-left:4px}
.track{position:relative;height:10px;margin:14px 0 8px;border-radius:5px;
  background:linear-gradient(90deg,#E8B4AE 0 40%,#EBCFA6 40% 70%,#C9DAEC 70% 90%,#B7DCD2 90% 100%)}
.pin{position:absolute;top:-6px;width:4px;height:22px;background:var(--ink);border-radius:2px;transform:translateX(-2px)}
.zones{display:grid;grid-template-columns:40% 30% 20% 10%}
.zones span:last-child{text-align:right}

/* ---------- hot spots ---------- */
section.hot{padding:30px 0 8px}
h2{font:620 20px/1.25 var(--display);margin:0 0 4px;letter-spacing:-.01em}
.sub{color:var(--muted);margin:0 0 16px;font-size:14px}
.files{display:grid;gap:6px}
.frow{display:grid;grid-template-columns:minmax(180px,340px) 1fr 44px;gap:14px;align-items:center;
  background:none;border:0;padding:4px 6px;margin:0 -6px;text-align:left;font:inherit;color:inherit;cursor:pointer;border-radius:6px}
.frow:hover,.frow[aria-pressed=true]{background:var(--paper)}
.frow .fp{font:13px var(--mono);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;direction:rtl;text-align:left}
.bar{display:flex;height:12px;border-radius:3px;overflow:hidden;background:var(--rule)}
.bar i{display:block;height:100%}
.frow .n{font-size:13px;color:var(--muted);text-align:right;font-variant-numeric:tabular-nums}
.more{margin-top:8px;font-size:14px;background:none;border:0;color:var(--verify);cursor:pointer;padding:4px 0}

/* ---------- layout ---------- */
.main{display:grid;grid-template-columns:230px minmax(0,1fr);gap:34px;padding:26px 0 60px}
.main>main{min-width:0}
aside{position:sticky;top:16px;align-self:start}
.search{width:100%;font:inherit;padding:9px 11px;border:1px solid var(--rule);border-radius:8px;background:var(--paper)}
.group{margin:20px 0 0}
.group h3{font:600 14px var(--sans);margin:0 0 8px;color:var(--muted)}
.sev{display:flex;align-items:center;gap:10px;width:100%;padding:7px 10px;margin:0 0 4px;border:1px solid transparent;
  border-radius:8px;background:none;font:inherit;color:var(--ink);cursor:pointer;text-align:left}
.sev:hover{background:var(--paper)}
.sev[aria-pressed=true]{background:var(--paper);border-color:var(--rule)}
.sev[aria-pressed=false]{color:var(--muted)}
.sev[aria-pressed=false] .dot{opacity:.35}
.sev .c{margin-left:auto;font-variant-numeric:tabular-nums;color:var(--muted)}
.dot{width:10px;height:10px;border-radius:50%;flex:none}
.d-error{background:var(--error)}.d-warning{background:var(--warning)}.d-verify{background:var(--verify)}.d-info{background:var(--info)}
.filter-note{font-size:13px;color:var(--muted);margin-top:14px}
.filter-note button{font:inherit;background:none;border:0;color:var(--verify);cursor:pointer;padding:0}

/* ---------- findings ---------- */
.count-line{color:var(--muted);font-size:14px;margin:0 0 12px}
details.rule{background:var(--paper);border:1px solid var(--rule);border-radius:10px;margin:0 0 10px;overflow:hidden}
details.rule[open]{border-color:#C3CCD5}
summary{list-style:none;cursor:pointer;display:grid;grid-template-columns:auto 1fr auto;gap:12px;align-items:center;padding:14px 16px}
summary::-webkit-details-marker{display:none}
summary .t{font-weight:600}
summary .id{font:13px var(--mono);color:var(--muted);margin-left:8px;font-weight:400}
summary .hits{font-size:13px;color:var(--muted);white-space:nowrap}
summary .chev{transition:transform .15s ease;color:var(--muted)}
details[open] summary .chev{transform:rotate(90deg)}
.fix{padding:0 16px 14px 38px;max-width:86ch}
.fix p{margin:0 0 8px}
.api{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0 0;padding:0;list-style:none}
.api li{font:13px var(--mono);background:var(--wash);border:1px solid var(--rule);border-radius:5px;padding:1px 7px}
.ai{margin:10px 0 0;padding:10px 12px;border-left:3px solid var(--verify);background:var(--wash);font-size:14px;white-space:pre-wrap}
.ai em{display:block;font-style:normal;color:var(--muted);font-size:13px;margin-bottom:4px}
.hit{border-top:1px solid var(--rule);padding:12px 16px 14px 38px}
.hit .loc{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap;font-size:14px}
.hit .loc code{font:13px var(--mono)}
.tag{font-size:12px;padding:1px 8px;border-radius:999px;color:#fff}
.t-error{background:var(--error)}.t-warning{background:var(--warning)}.t-verify{background:var(--verify)}.t-info{background:var(--info)}
.note{margin:6px 0 0;font-size:14px;color:var(--muted)}
pre.code{margin:8px 0 0;font:12.5px/1.6 var(--mono);background:var(--wash);border:1px solid var(--rule);border-radius:6px;padding:6px 0;overflow-x:auto}
pre.code span{display:block;padding:0 12px;white-space:pre}
pre.code .ln{display:inline-block;width:5ch;color:#9AA6B2;text-align:right;margin-right:14px;user-select:none}
pre.code .on{background:#FFF1D6}
.empty{background:var(--paper);border:1px dashed var(--rule);border-radius:10px;padding:28px;color:var(--muted)}

/* ---------- generated ---------- */
section.gen{border-top:1px solid var(--rule);padding:26px 0 50px}
.gen ul{margin:0;padding:0;list-style:none;display:grid;gap:6px}
.gen li code{font:13px var(--mono)}
footer{color:var(--muted);font-size:13px;padding:0 0 40px}

@media (max-width:900px){
  header.top .wrap{grid-template-columns:1fr}
  .main{grid-template-columns:1fr}
  aside{position:static}
  .frow{grid-template-columns:1fr 70px 36px}
  h1{font-size:34px}
}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
</style>
</head>
<body>
<header class="top"><div class="wrap">
  <div>
    <p class="kicker">QNX 8.0 port survey</p>
    <h1 id="proj"></h1>
    <p class="verdict" id="verdict"></p>
    <ul class="facts" id="facts"></ul>
  </div>
  <div class="scale" aria-label="Portability score">
    <div class="score" id="score"></div>
    <div class="track"><div class="pin" id="pin"></div></div>
    <div class="zones"><span>large</span><span>moderate</span><span>small</span><span>trivial</span></div>
  </div>
</div></header>

<div class="wrap">
  <section class="hot" aria-labelledby="hot-h">
    <h2 id="hot-h">Where the port work is</h2>
    <p class="sub">Files ranked by what needs attention. Select a file to show only its findings.</p>
    <div class="files" id="files"></div>
  </section>

  <div class="main">
    <aside aria-label="Filters">
      <label for="q" class="sr" style="position:absolute;left:-9999px">Search findings</label>
      <input id="q" class="search" type="search" placeholder="Search code, files, rules">
      <div class="group"><h3>Severity</h3><div id="sevs"></div></div>
      <div class="filter-note" id="fnote" hidden></div>
    </aside>
    <main>
      <p class="count-line" id="countline"></p>
      <div id="rules"></div>
    </main>
  </div>

  <section class="gen" id="gen" hidden aria-labelledby="gen-h">
    <h2 id="gen-h">Generated port scaffolding</h2>
    <p class="sub">Written next to the project, ready to commit with the port.</p>
    <ul id="genlist"></ul>
  </section>
  <footer id="foot"></footer>
</div>

<script>
const D = __DATA__;
const SEV = ["error","warning","verify","info"];
const SEVNAME = {error:"Breaks the build",warning:"Needs a change",verify:"Check in your SDP",info:"Worth a look"};
const state = {sev:new Set(["error","warning","verify"]), q:"", file:null, showAllFiles:false};
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));

function header(){
  const m = D.meta, c = m.counts;
  $("#proj").textContent = m.project;
  const blocking = c.error + c.warning;
  $("#verdict").textContent = blocking === 0
    ? `Nothing blocking. Estimated effort is ${m.effort.split(":")[0]}: ${m.effort.split(": ")[1] || ""}.`
    : `${blocking} finding${blocking>1?"s":""} to fix before this builds cleanly on QNX 8.0${c.verify ? `, ${c.verify} to check against your SDP` : ""}. Estimated effort is ${m.effort.split(":")[0]}: ${m.effort.split(": ")[1] || ""}.`;
  const facts = [
    [m.files.toLocaleString(), "files"], [m.lines.toLocaleString(), "lines"], [m.build, "build system"]];
  $("#facts").innerHTML = facts.map(([v,k]) => `<li><b>${esc(v)}</b> ${k}</li>`).join("") +
    `<li class="${m.sdpUsed?"sdp-yes":""}">${m.sdpUsed?"<b>Verified</b> against your QNX SDP headers":"SDP not checked: rerun with <b>--sdp</b>"}</li>`;
  $("#score").innerHTML = `${m.score}<small>/ 100 portability</small>`;
  $("#pin").style.left = m.score + "%";
  document.title = `${m.project}: QNX 8.0 port survey`;
  $("#foot").textContent = `qnx-port-doctor ${m.version} · ${m.root}`;
  if (m.generated.length){
    $("#gen").hidden = false;
    $("#genlist").innerHTML = m.generated.map(g => `<li><code>${esc(g)}</code></li>`).join("");
  }
}

function sevButtons(){
  const c = D.meta.counts;
  $("#sevs").innerHTML = SEV.map(s =>
    `<button class="sev" data-s="${s}" aria-pressed="${state.sev.has(s)}">
       <span class="dot d-${s}"></span>${SEVNAME[s]}<span class="c">${c[s]}</span></button>`).join("");
  document.querySelectorAll(".sev").forEach(b => b.onclick = () => {
    const s = b.dataset.s; state.sev.has(s) ? state.sev.delete(s) : state.sev.add(s);
    b.setAttribute("aria-pressed", state.sev.has(s)); render();
  });
}

function files(){
  const per = {};
  for (const f of D.findings){
    if (f.s === "info") continue;
    (per[f.p] ||= {error:0,warning:0,verify:0,total:0}); per[f.p][f.s]++; per[f.p].total++;
  }
  const rows = Object.entries(per).sort((a,b) => (b[1].error*6+b[1].warning*2+b[1].verify) - (a[1].error*6+a[1].warning*2+a[1].verify));
  if (!rows.length){ $("#files").innerHTML = `<p class="empty">Nothing blocking in any file. Only informational findings remain.</p>`; return; }
  const max = Math.max(...rows.map(r => r[1].total));
  const shown = state.showAllFiles ? rows : rows.slice(0, 8);
  $("#files").innerHTML = shown.map(([p,c]) => {
    const seg = ["error","warning","verify"].map(s => c[s] ? `<i style="width:${c[s]/max*100}%;background:var(--${s})"></i>` : "").join("");
    return `<button class="frow" data-p="${esc(p)}" aria-pressed="${state.file===p}" title="${esc(p)}">
      <span class="fp">${esc(p)}</span><span class="bar">${seg}</span><span class="n">${c.total}</span></button>`;
  }).join("") + (rows.length > 8 ? `<button class="more" id="morefiles">${state.showAllFiles ? "Show fewer files" : `Show all ${rows.length} files`}</button>` : "");
  document.querySelectorAll(".frow").forEach(b => b.onclick = () => {
    state.file = state.file === b.dataset.p ? null : b.dataset.p; files(); render();
  });
  const mf = $("#morefiles"); if (mf) mf.onclick = () => { state.showAllFiles = !state.showAllFiles; files(); };
}

function codeBlock(f){
  if (!f.x || !f.x.length) return "";
  return `<pre class="code">` + f.x.map((line, i) => {
    const n = f.xs + i;
    return `<span class="${n===f.l?"on":""}"><span class="ln">${n}</span>${esc(line)}</span>`;
  }).join("") + `</pre>`;
}

function render(){
  const q = state.q.toLowerCase();
  const keep = f => state.sev.has(f.s) && (!state.file || f.p === state.file) &&
    (!q || (f.p+" "+f.m+" "+f.r+" "+(f.x||[]).join(" ")+" "+D.rules[f.r].title).toLowerCase().includes(q));
  const byRule = {};
  for (const f of D.findings) if (keep(f)) (byRule[f.r] ||= []).push(f);
  const ids = D.order.filter(id => byRule[id]);
  const total = ids.reduce((a,id) => a + byRule[id].length, 0);
  $("#countline").textContent = total ? `${total} finding${total>1?"s":""} across ${ids.length} rule${ids.length>1?"s":""}` : "";
  const fn = $("#fnote");
  if (state.file || q){ fn.hidden = false;
    fn.innerHTML = `Showing ${state.file ? `<code>${esc(state.file)}</code>` : "all files"}${q ? ` matching “${esc(state.q)}”` : ""}. <button id="clr">Clear filters</button>`;
    $("#clr").onclick = () => { state.file = null; state.q = ""; $("#q").value = ""; files(); render(); };
  } else fn.hidden = true;
  if (!ids.length){
    $("#rules").innerHTML = `<div class="empty">No findings match these filters. Turn on more severities on the left, or clear the search.</div>`;
    return;
  }
  $("#rules").innerHTML = ids.map((id, k) => {
    const r = D.rules[id], fs = byRule[id];
    const worst = SEV.find(s => fs.some(f => f.s === s));
    const api = r.api && r.api.length ? `<ul class="api" aria-label="QNX APIs">${r.api.map(a => `<li>${esc(a)}</li>`).join("")}</ul>` : "";
    const shim = r.shim ? `<p>A starting-point shim is in <code>qnx/qnx_compat.h</code>.</p>` : "";
    const ai = r.ai ? `<div class="ai"><em>AI explanation (unverified)</em>${esc(r.ai)}</div>` : "";
    const hits = fs.slice(0, 40).map(f => `<div class="hit">
        <div class="loc"><span class="tag t-${f.s}">${f.s}</span><code>${esc(f.p)}:${f.l}</code></div>
        ${f.n.map(n => `<p class="note">${esc(n)}</p>`).join("")}
        ${codeBlock(f)}</div>`).join("") + (fs.length > 40 ? `<div class="hit note">${fs.length-40} more in report.json</div>` : "");
    return `<details class="rule" ${k < 3 ? "open" : ""}>
      <summary><span class="dot d-${worst}"></span>
        <span><span class="t">${esc(r.title)}</span><span class="id">${esc(id)}</span></span>
        <span class="hits">${fs.length} hit${fs.length>1?"s":""} <span class="chev" aria-hidden="true">›</span></span></summary>
      <div class="fix"><p>${esc(r.fix)}</p>${api}${shim}${ai}</div>${hits}</details>`;
  }).join("");
}

$("#q").addEventListener("input", e => { state.q = e.target.value; render(); });
header(); sevButtons(); files(); render();
</script>
</body>
</html>
"""
