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
/* Two surface levels: the enclosure (controls, labels) and the well (evidence from the scan). */
:root{
  color-scheme:light;
  --enclosure:light-dark(#E3E7E7,#272D30); --raised:light-dark(#F1F4F4,#333A3E); --well:light-dark(#FCFDFD,#14181A);
  --edge:light-dark(#B4BDBF,#454E52); --grid:light-dark(#E2E7E7,#262D30);
  --text:light-dark(#171C1E,#EEF2F2); --muted:light-dark(#4D585C,#ABB5B8);
  --error:light-dark(#B5123F,#F0506E); --warning:light-dark(#946A00,#DDA520); --verify:light-dark(#5F3FB0,#B39BF2); --info:light-dark(#5B676B,#97A3A7);
  --errorink:light-dark(#A50F38,#FF8196); --warningink:light-dark(#795600,#E6B23A); --verifyink:light-dark(#5F3FB0,#B9A3F5); --infoink:light-dark(#4D585C,#ABB5B8);
  --ok:light-dark(#0B6CB0,#3FA3E6); --okink:light-dark(#095C97,#62B8F2);
  --hit:light-dark(#FBEFC9,#3A3013); --mark:light-dark(#F0CB5B,#8A6912);
  --din:Bahnschrift,"DIN Alternate","Roboto Condensed","Segoe UI",system-ui,sans-serif;
  --sans:"Segoe UI Variable Text","Segoe UI",system-ui,-apple-system,"Helvetica Neue",Arial,sans-serif;
  --mono:"Cascadia Mono","SF Mono",Consolas,Menlo,monospace;
}
:root:has(#th-dark:checked){color-scheme:dark}
:root:has(#th-auto:checked){color-scheme:light dark}
*{box-sizing:border-box}
html{background:var(--enclosure);color:var(--text);font:15px/1.5 var(--sans);font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased;scroll-padding-top:16px}
body{margin:0}
button{font:inherit;color:inherit}
h1,h2,h3,p,ul,dl,dd{margin:0;padding:0}
ul{list-style:none}
h1,h2{font-family:var(--din);font-weight:600}
h2{font-size:20px;line-height:1.2}
code,.mono{font:13px/1.5 var(--mono)}
:focus-visible{outline:2px solid var(--verify);outline-offset:2px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.wrap{max-width:1320px;margin:0 auto;padding:0 32px}
.well{background:var(--well);border:1px solid var(--edge);border-radius:4px}
.link{background:none;border:0;padding:2px 0;color:var(--verifyink);text-decoration:underline;text-underline-offset:3px;cursor:pointer}
.sub{color:var(--muted)}

/* severity: colour is always paired with a shape and a word */
.s-error{--c:var(--error);--ink:var(--errorink)}.s-warning{--c:var(--warning);--ink:var(--warningink)}
.s-verify{--c:var(--verify);--ink:var(--verifyink)}.s-info{--c:var(--info);--ink:var(--infoink)}
.ico{display:inline-block;width:12px;height:12px;flex:none;border:2px solid var(--c)}
.s-error>.ico{background:var(--c)}
.s-warning>.ico{transform:rotate(45deg) scale(.88)}
.s-verify>.ico{border-radius:50%}
.s-info>.ico{height:0;border-width:0 0 2px}

/* header: what was scanned, and the score on its scale */
.bar{display:flex;align-items:center;gap:8px 16px;flex-wrap:wrap;padding:14px 0;color:var(--muted)}
.bar strong{font:600 17px/1.2 var(--din);color:var(--text)}
.seg{display:flex;margin-left:auto;border:1px solid var(--edge);border-radius:4px}
.seg label{padding:5px 12px;cursor:pointer}
.seg label+label{border-left:1px solid var(--edge)}
.seg label:has(:checked){background:var(--raised);color:var(--text);font-weight:600}
.seg label:has(:focus-visible){outline:2px solid var(--verify);outline-offset:2px}
.top{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:16px 48px;align-items:end;padding:20px 0 24px}
h1{font-size:49px;line-height:1.05;letter-spacing:-.01em;overflow-wrap:anywhere}
.verdict{font-size:17px;max-width:64ch;margin-top:10px}
.score{font:600 112px/.8 var(--din);letter-spacing:-.02em;white-space:nowrap}
.score small{font-size:25px;letter-spacing:0;color:var(--muted);margin-left:8px}
.scale{grid-column:1/-1;position:relative;padding-top:16px}
.ruler{display:grid;grid-template-columns:40fr 30fr 20fr 10fr;height:20px;border:1px solid var(--edge);background:var(--well)}
.ruler i{border-left:1px solid var(--edge);background:repeating-linear-gradient(90deg,transparent 0 calc(100%/var(--n) - 1px),var(--edge) calc(100%/var(--n) - 1px) calc(100%/var(--n))) 0 100%/100% 7px no-repeat}
.ruler i:first-child{border-left:0}
.ruler i.on{background-color:var(--z)}
.needle{position:absolute;top:2px;width:3px;height:40px;margin-left:-1.5px;background:var(--text)}
.needle::before{content:"";position:absolute;left:-5px;top:0;border:6.5px solid transparent;border-top:9px solid var(--text);border-bottom:0}
.zones{display:grid;grid-template-columns:40fr 30fr 20fr 10fr;margin-top:8px;color:var(--muted);font-size:13.5px}
.zones span{padding-left:2px;white-space:nowrap}
.zones span:last-child{justify-self:end}
.zones .on{color:var(--text);font-weight:600}
.facts{display:flex;flex-wrap:wrap;gap:8px 32px;padding:14px 0;border-top:1px solid var(--edge)}
.facts div{display:flex;gap:8px;min-width:0}
.facts dt{color:var(--muted)}
.facts dd{font-weight:600;overflow-wrap:anywhere;min-width:0}

/* triage: the counts are the filters */
.triage{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px}
.sev{display:grid;grid-template-columns:auto 1fr;gap:0 16px;align-items:center;text-align:left;padding:12px 16px;cursor:pointer;
  background:none;border:1px solid var(--edge);border-radius:4px;transition:background-color 120ms ease}
.sev .n{font:600 49px/1 var(--din);min-width:56px;grid-row:span 2}
.sev .k{display:flex;align-items:center;gap:9px;font-weight:600;align-self:end}
.sev .h{font-size:13.5px;color:var(--muted);align-self:start}
.sev .on{margin-left:auto;font-weight:400;font-size:13.5px;color:var(--muted)}
.sev .on::before{content:"Hidden"}
.sev[aria-pressed=true] .on::before{content:"Shown"}
.sev[aria-pressed=true]{background:var(--well);border-color:var(--muted)}
.sev[aria-pressed=true]:not(.zero) .n{color:var(--ink)}
.sev[aria-pressed=false] :is(.n,.k){color:var(--muted);font-weight:500}
@media (hover:hover){.sev[aria-pressed=false]:hover,.frow:hover{background:var(--raised)}.seg label:hover{background:var(--raised)}}

/* files left, findings right */
.main{display:grid;grid-template-columns:340px minmax(0,1fr);gap:32px;padding:24px 0 48px}
aside{position:sticky;top:16px;align-self:start;max-height:calc(100vh - 32px);overflow:auto;padding:3px 13px;margin:-3px -13px}
.search{width:100%;font:inherit;color:inherit;height:42px;padding:0 12px;border:1px solid var(--edge);border-radius:4px;background:var(--well)}
.search::placeholder{color:var(--muted);opacity:1}
aside h2{margin:20px 0 4px}
aside .sub{font-size:13.5px;margin-bottom:10px}
.frow{display:grid;grid-template-columns:minmax(0,1fr) 28px;gap:5px 8px;width:calc(100% + 20px);margin:0 -10px;padding:8px 10px;text-align:left;background:none;border:1px solid transparent;border-radius:4px;cursor:pointer}
.frow[aria-pressed=true]{background:var(--well);border-color:var(--edge)}
.fp{display:flex;min-width:0;font:13px/1.4 var(--mono);white-space:nowrap}
.fp .d{color:var(--muted);overflow:hidden;text-overflow:ellipsis;flex:0 1 auto}
.fp .f{flex:0 0 auto;max-width:100%;overflow:hidden;text-overflow:ellipsis}
.frow .n{text-align:right;font-weight:600}
.meter{grid-column:1/-1;display:flex;gap:2px;height:6px}
.meter i{background:var(--c)}
.more{margin:6px 0}

.status{display:flex;flex-wrap:wrap;gap:4px 16px;align-items:baseline;min-height:42px;padding-top:9px}
.status h2{margin-right:auto}
details.rule{margin-bottom:12px}
summary{list-style:none;cursor:pointer;display:grid;grid-template-columns:12px minmax(0,1fr) auto 12px;gap:14px;align-items:center;padding:14px 18px}
summary::-webkit-details-marker{display:none}
summary .t{font-weight:600;font-size:17px;margin-right:10px}
summary code{color:var(--muted)}
summary .hits{color:var(--muted);white-space:nowrap}
summary .chev{width:8px;height:8px;border:solid var(--muted);border-width:0 2px 2px 0;transform:rotate(-45deg);transition:transform 150ms cubic-bezier(.23,1,.32,1)}
details[open] .chev{transform:rotate(45deg)}
details[open] summary{border-bottom:1px solid var(--grid)}
.fix{display:grid;grid-template-columns:116px minmax(0,1fr);gap:8px 16px;padding:16px 18px;border-bottom:1px solid var(--grid)}
.fix dt{color:var(--muted)}
.fix dd{max-width:76ch;overflow-wrap:anywhere}
.fix .lead{font-weight:600}
.api{display:flex;flex-wrap:wrap;gap:4px 16px}
.ai{white-space:pre-wrap}
.hit{padding:14px 18px 16px}
.hit+.hit{border-top:1px solid var(--grid)}
.loc{display:flex;gap:4px 14px;align-items:center;flex-wrap:wrap}
.loc .sv{display:inline-flex;align-items:center;gap:8px;font-weight:600;color:var(--ink)}
.loc code{overflow-wrap:anywhere;min-width:0}
.note{margin-top:6px;color:var(--muted);max-width:86ch;overflow-wrap:anywhere}
.code{margin-top:10px;font:13px/1.65 var(--mono);border:1px solid var(--edge);border-radius:4px;padding:6px 0;overflow:hidden}
.code div{display:grid;grid-template-columns:6ch minmax(0,1fr);gap:2ch;padding-right:14px;tab-size:4}
.code div>span:first-child{color:var(--muted);text-align:right;user-select:none}
.code div>span:last-child{white-space:pre-wrap;overflow-wrap:anywhere}
.code .on{background:var(--hit);box-shadow:inset 4px 0 0 var(--c)}
.code .on>span:first-child{color:var(--text);font-weight:600}
mark{background:var(--mark);color:inherit;border-radius:2px}
.empty{padding:32px;display:grid;gap:8px;justify-items:start}
.empty b{font:600 25px/1.2 var(--din)}

.gen{border-top:1px solid var(--edge);padding:24px 0 32px}
.gen ul{margin-top:12px;padding:8px 18px}
.gen li{padding:6px 0;overflow-wrap:anywhere}
.gen li+li{border-top:1px solid var(--grid)}
footer{color:var(--muted);font-size:13.5px;padding-bottom:32px;overflow-wrap:anywhere}

@media (min-width:1680px){body{zoom:1.2}aside{max-height:calc(100vh/1.2 - 32px)}}
@media (max-width:960px){
  .wrap{padding:0 20px}
  .main{grid-template-columns:minmax(0,1fr);gap:24px}
  aside{position:static;max-height:none;overflow:visible}
  .triage{grid-template-columns:repeat(2,minmax(0,1fr))}
  aside{padding:0;margin:0}.frow{width:100%;margin:0;padding:8px 0}.frow[aria-pressed=true]{padding:8px 10px}
}
@media (max-width:560px){
  .wrap{padding:0 14px}
  .top{grid-template-columns:minmax(0,1fr);padding-top:8px}
  h1{font-size:39px}.score{font-size:88px;margin-top:8px}
  .sev{grid-template-columns:minmax(0,1fr);padding:12px}.sev .n{font-size:39px}.sev .h{display:none}.sev .k{flex-wrap:wrap}
  .fix{grid-template-columns:minmax(0,1fr);gap:2px}.fix dd{margin-bottom:8px}
  .code div{grid-template-columns:4ch minmax(0,1fr);gap:1ch}
  summary{grid-template-columns:12px minmax(0,1fr) 12px;gap:4px 12px;padding:14px}summary .hits{grid-area:2/2}summary .chev{grid-area:1/3}
  .hit,.fix{padding-left:14px;padding-right:14px}
}
@page{margin:14mm}
@media print{
  :root,:root:has(#th-dark:checked),:root:has(#th-auto:checked){color-scheme:light;--enclosure:#fff}
  html{font-size:12px}.wrap{max-width:none;padding:0}
  .seg,.sev .on,.search,aside .sub,.link,.chev{display:none!important}
  .main{display:block}aside{position:static;max-height:none;overflow:visible;margin-bottom:20px}
  .sev,.ruler,.meter i,.code .on,mark,.needle,.ico{print-color-adjust:exact;-webkit-print-color-adjust:exact}
  .code,.loc,.sev,.frow{break-inside:avoid}.loc{break-after:avoid}
}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
</style>
</head>
<body>
<header class="wrap">
  <div class="bar"><strong>QNX Port Doctor</strong><span>QNX 8.0 port survey</span>
    <div class="seg" role="radiogroup" aria-label="Theme">
      <label><input class="sr" type="radio" name="th" id="th-light" checked>Light</label>
      <label><input class="sr" type="radio" name="th" id="th-dark">Dark</label>
      <label><input class="sr" type="radio" name="th" id="th-auto">Auto</label>
    </div>
  </div>
  <div class="top">
    <div><h1 id="proj"></h1><p class="verdict" id="verdict"></p></div>
    <div class="score" id="score"></div>
    <div class="scale" id="scale"></div>
  </div>
  <dl class="facts" id="facts"></dl>
</header>

<main class="wrap">
  <div class="triage" id="sevs" role="group" aria-label="Show findings by severity"></div>
  <div class="main">
    <aside aria-label="Search and files">
      <label for="q" class="sr">Search findings</label>
      <input id="q" class="search" type="search" placeholder="Search code, files, rules">
      <h2>Where the port work is</h2>
      <p class="sub">Files ranked by what needs attention. Select one to show only its findings.</p>
      <div id="files"></div>
    </aside>
    <section aria-label="Findings">
      <div class="status" aria-live="polite"><h2 id="countline"></h2><span class="sub" id="fnote"></span><button class="link" id="clr" hidden>Clear filters</button></div>
      <div id="rules"></div>
    </section>
  </div>
  <section class="gen" id="gen" hidden aria-labelledby="gen-h">
    <h2 id="gen-h">Generated port scaffolding</h2>
    <p class="sub">Written next to the project, ready to commit with the port.</p>
    <ul id="genlist" class="well"></ul>
  </section>
</main>
<footer class="wrap" id="foot"></footer>

<script>
const D = __DATA__;
const SEV = ["error","warning","verify","info"];
const SEVNAME = {error:"Breaks the build",warning:"Needs a change",verify:"Check in your SDP",info:"Worth a look"};
const SEVHELP = {error:"Will not compile or link on QNX",warning:"An option, build file or call to adjust",verify:"Depends on your SDP version",info:"Guarded, or for information"};
const state = {sev:new Set(["error","warning","verify"]), q:"", file:null, showAllFiles:false, open:{}};
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const plural = (n, w) => `${n.toLocaleString()} ${w}${n === 1 ? "" : "s"}`;
/* escape text and mark every case-insensitive occurrence of a term */
function marked(text, term){
  if (!term) return esc(text);
  const low = text.toLowerCase(), t = term.toLowerCase(); let out = "", i = 0, j;
  while ((j = low.indexOf(t, i)) >= 0){ out += esc(text.slice(i, j)) + "<mark>" + esc(text.slice(j, j + t.length)) + "</mark>"; i = j + t.length; }
  return out + esc(text.slice(i));
}

function header(){
  const m = D.meta, c = m.counts;
  $("#proj").textContent = m.project;
  const blocking = c.error + c.warning, zone = m.effort.split(":")[0];
  $("#verdict").textContent = blocking === 0
    ? `Nothing blocking. Estimated effort is ${zone}: ${m.effort.split(": ")[1] || ""}.`
    : `${blocking} finding${blocking>1?"s":""} to fix before this builds cleanly on QNX 8.0${c.verify ? `, ${c.verify} to check against your SDP` : ""}. Estimated effort is ${zone}: ${m.effort.split(": ")[1] || ""}.`;
  $("#score").innerHTML = `${m.score}<small>/ 100 portability</small>`;
  const Z = [["large",4,"--error"],["moderate",3,"--warning"],["small",2,"--ok"],["trivial",1,"--ok"]];
  $("#scale").innerHTML = `<div class="ruler" aria-hidden="true">${Z.map(([n,k,col]) => `<i class="${n===zone?"on":""}" style="--n:${k};--z:color-mix(in oklab,var(${col}) 45%,var(--well))"></i>`).join("")}</div>
    <div class="needle" style="left:${m.score}%" aria-hidden="true"></div>
    <div class="zones" aria-label="Porting effort: ${zone}" role="img">${Z.map(([n],i) => `<span class="${n===zone?"on":""}">${i ? n : "large effort"}</span>`).join("")}</div>`;
  const sdp = m.sdpUsed ? ["SDP headers", "Verified against " + m.sdp]
    : ["SDP headers", m.sdp.startsWith("unavailable") ? "Not checked, " + m.sdp : "Not checked. Rerun with --sdp" + (c.verify ? " to settle the findings marked “check in your SDP”" : "")];
  $("#facts").innerHTML = [["Files", m.files.toLocaleString()], ["Lines", m.lines.toLocaleString()], ["Build system", m.build], sdp]
    .map(([k,v]) => `<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join("");
  document.title = `${m.project}: QNX 8.0 port survey`;
  $("#foot").textContent = `Generated by qnx-port-doctor ${m.version} from ${m.root}`;
  if (m.generated.length){
    $("#gen").hidden = false;
    $("#genlist").innerHTML = m.generated.map(g => `<li><code>${esc(g)}</code></li>`).join("");
  }
}

function sevButtons(){
  const c = D.meta.counts;
  $("#sevs").innerHTML = SEV.map(s =>
    `<button class="sev s-${s}${c[s] ? "" : " zero"}" data-s="${s}" aria-pressed="${state.sev.has(s)}"><span class="n">${c[s]}</span>
       <span class="k s-${s}"><i class="ico"></i>${SEVNAME[s]}<span class="on" aria-hidden="true"></span></span><span class="h">${SEVHELP[s]}</span></button>`).join("");
  document.querySelectorAll(".sev").forEach(b => b.onclick = () => toggleSev(b.dataset.s));
}
function toggleSev(s){
  state.sev.has(s) ? state.sev.delete(s) : state.sev.add(s);
  $(`.sev[data-s=${s}]`).setAttribute("aria-pressed", state.sev.has(s)); render();
}

function files(){
  const per = {};
  for (const f of D.findings){
    if (f.s === "info") continue;
    (per[f.p] ||= {error:0,warning:0,verify:0,total:0}); per[f.p][f.s]++; per[f.p].total++;
  }
  const rows = Object.entries(per).sort((a,b) => (b[1].error*6+b[1].warning*2+b[1].verify) - (a[1].error*6+a[1].warning*2+a[1].verify));
  if (!rows.length){ $("#files").innerHTML = `<p>Nothing blocking in any file.${D.findings.length ? " Only informational findings remain." : ""}</p>`; return; }
  const max = Math.max(...rows.map(r => r[1].total));
  const shown = state.showAllFiles ? rows : rows.slice(0, 8);
  $("#files").innerHTML = shown.map(([p,c]) => {
    const seg = ["error","warning","verify"].map(s => c[s] ? `<i class="s-${s}" style="width:${c[s]/max*100}%"></i>` : "").join("");
    const cut = p.lastIndexOf("/") + 1, what = ["error","warning","verify"].filter(s => c[s]).map(s => `${c[s]} ${s}`).join(", ");
    return `<button class="frow" data-p="${esc(p)}" aria-pressed="${state.file===p}" title="${esc(p)}: ${what}">
      <span class="fp"><span class="d">${esc(p.slice(0, cut))}</span><span class="f">${esc(p.slice(cut))}</span></span><span class="n">${c.total}</span><span class="meter" aria-hidden="true">${seg}</span></button>`;
  }).join("") + (rows.length > 8 ? `<button class="link more" id="morefiles">${state.showAllFiles ? "Show fewer files" : `Show all ${rows.length} files`}</button>` : "");
  document.querySelectorAll(".frow").forEach(b => b.onclick = () => {
    state.file = state.file === b.dataset.p ? null : b.dataset.p;
    document.querySelectorAll(".frow").forEach(x => x.setAttribute("aria-pressed", x.dataset.p === state.file)); render();
  });
  const mf = $("#morefiles"); if (mf) mf.onclick = () => { state.showAllFiles = !state.showAllFiles; files(); $("#morefiles").focus(); };
}

function codeBlock(f){
  if (!f.x || !f.x.length) return "";
  return `<div class="code">` + f.x.map((line, i) => {
    const n = f.xs + i, on = n === f.l;
    return `<div class="${on?"on":""}"><span>${n}</span><span>${marked(line, state.q || (on ? f.m : ""))}</span></div>`;
  }).join("") + `</div>`;
}

/* "See rule 'x'" is a dead end on its own: add that rule's fix when it is in this report */
function fixText(r){
  const ref = /^See rule '([^']+)'\.?$/.exec(r.fix), t = ref && D.rules[ref[1]];
  return t ? `${esc(t.fix)} <span class="sub">(from rule <code>${esc(ref[1])}</code>)</span>` : esc(r.fix);
}

function render(){
  const q = state.q.toLowerCase();
  const keep = f => state.sev.has(f.s) && (!state.file || f.p === state.file) &&
    (!q || (f.p+" "+f.m+" "+f.r+" "+(f.x||[]).join(" ")+" "+D.rules[f.r].title).toLowerCase().includes(q));
  const byRule = {};
  for (const f of D.findings) if (keep(f)) (byRule[f.r] ||= []).push(f);
  const ids = D.order.filter(id => byRule[id]);
  const total = ids.reduce((a,id) => a + byRule[id].length, 0);
  $("#countline").textContent = total ? `${plural(total, "finding")} across ${plural(ids.length, "rule")}` : "No findings to show";
  $("#fnote").innerHTML = state.file || q ? `${state.file ? `in <code>${esc(state.file)}</code>` : "in all files"}${q ? ` matching “${esc(state.q)}”` : ""}` : "";
  $("#clr").hidden = !(state.file || q);
  if (!ids.length){
    const off = SEV.filter(s => !state.sev.has(s) && D.meta.counts[s]);
    $("#rules").innerHTML = !D.findings.length
      ? `<div class="well empty"><b>No findings</b><p>No rule matched in ${plural(D.meta.files, "file")}. Next: build it with a QNX 8.0 toolchain. <code>--generate</code> writes one for you.</p></div>`
      : `<div class="well empty"><b>No findings match these filters</b><p>Turn on more severities above, or clear the search.</p>${off.map(s => `<button class="link" data-on="${s}">Show ${D.meta.counts[s]} marked “${SEVNAME[s].toLowerCase()}”</button>`).join("")}</div>`;
    document.querySelectorAll("[data-on]").forEach(b => b.onclick = () => toggleSev(b.dataset.on));
    return;
  }
  $("#rules").innerHTML = ids.map((id, k) => {
    const r = D.rules[id], fs = byRule[id];
    const worst = SEV.find(s => fs.some(f => f.s === s));
    const api = r.api && r.api.length ? `<dt>QNX APIs</dt><dd class="api">${r.api.map(a => `<code>${esc(a)}</code>`).join("")}</dd>` : "";
    const shim = r.shim ? `<dt>Shim</dt><dd>A starting-point shim is in <code>qnx/qnx_compat.h</code>.</dd>` : "";
    const ai = r.ai ? `<dt>AI explanation (unverified)</dt><dd class="ai">${esc(r.ai)}</dd>` : "";
    const hits = fs.slice(0, 40).map(f => `<div class="hit s-${f.s}">
        <div class="loc"><span class="sv s-${f.s}"><i class="ico"></i>${f.s}</span><code>${marked(f.p, state.q)}:${f.l}</code></div>
        ${f.n.map(n => `<p class="note">${esc(n)}</p>`).join("")}
        ${codeBlock(f)}</div>`).join("") + (fs.length > 40 ? `<div class="hit sub">${fs.length-40} more in report.json</div>` : "");
    return `<details class="rule well" data-id="${esc(id)}" ${state.open[id] ?? k < 3 ? "open" : ""}>
      <summary class="s-${worst}"><i class="ico"></i>
        <span><span class="t">${esc(r.title)}</span><code>${esc(id)}</code></span>
        <span class="hits">${plural(fs.length, "hit")}</span><span class="chev" aria-hidden="true"></span></summary>
      <dl class="fix"><dt>Fix on QNX</dt><dd>${fixText(r)}</dd>${api}${shim}${ai}</dl>${hits}</details>`;
  }).join("");
  document.querySelectorAll("details.rule>summary").forEach(s => s.onclick = () => { state.open[s.parentNode.dataset.id] = !s.parentNode.open; });
}

$("#clr").onclick = () => { state.file = null; state.q = ""; $("#q").value = ""; files(); render(); $("#q").focus(); };
$("#q").addEventListener("input", e => { state.q = e.target.value; render(); });
addEventListener("beforeprint", () => document.querySelectorAll("details.rule").forEach(d => d.open = true));
header(); sevButtons(); files(); render();
</script>
</body>
</html>
"""
