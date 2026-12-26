"""The dashboard: a single page served by the local server. No external fonts, CDNs or frameworks.

All text from the data is escaped before it reaches the page. Actions call the same token-checked
API as the server; nothing here submits without a Submit click.
"""

PAGE = r"""<!doctype html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>JobPipe command center</title>
<style>
:root{
  --bg:#080b12; --bg2:#0d1220; --surface:#111728; --surface2:#171f33; --line:rgba(148,163,184,.14);
  --text:#e7ecf6; --muted:#8c97ad; --faint:#5c6780;
  --accent:#6366f1; --accent2:#22d3ee; --accent-ink:#c7d2fe;
  --ok:#34d399; --warn:#fbbf24; --bad:#f87171; --info:#38bdf8; --idle:#64748b;
  --shadow:0 1px 2px rgba(0,0,0,.35), 0 12px 32px -12px rgba(0,0,0,.55);
  --grad:linear-gradient(135deg,#6366f1 0%,#22d3ee 100%);
  --glow:radial-gradient(900px 380px at 10% -10%,rgba(99,102,241,.22),transparent 60%),radial-gradient(700px 320px at 100% 0%,rgba(34,211,238,.14),transparent 60%);
  color-scheme:dark;
}
[data-theme="light"]{
  --bg:#f4f6fb; --bg2:#eef2f9; --surface:#ffffff; --surface2:#f6f8fc; --line:rgba(15,23,42,.1);
  --text:#0f172a; --muted:#56607a; --faint:#8a94ab; --accent:#4f46e5; --accent2:#0891b2; --accent-ink:#3730a3;
  --ok:#059669; --warn:#b45309; --bad:#dc2626; --info:#0369a1; --idle:#64748b;
  --shadow:0 1px 2px rgba(15,23,42,.06), 0 10px 28px -14px rgba(15,23,42,.18);
  --glow:radial-gradient(900px 380px at 10% -10%,rgba(99,102,241,.1),transparent 60%);
  color-scheme:light;
}
*{box-sizing:border-box}
html,body{margin:0;height:100%}
body{background:var(--bg);background-image:var(--glow);background-attachment:fixed;color:var(--text);
  font:14px/1.5 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
  -webkit-font-smoothing:antialiased}
button,input,select,textarea{font:inherit;color:inherit}
a{color:var(--accent-ink);text-decoration:none}
a:hover{text-decoration:underline}
:focus-visible{outline:2px solid var(--accent2);outline-offset:2px;border-radius:8px}
.num{font-variant-numeric:tabular-nums}
.mut{color:var(--muted)} .faint{color:var(--faint)} .small{font-size:12px}
.shell{display:grid;grid-template-columns:248px 1fr;min-height:100vh}
aside{position:sticky;top:0;height:100vh;padding:18px 14px;border-right:1px solid var(--line);
  background:color-mix(in srgb,var(--bg2) 88%,transparent);backdrop-filter:blur(10px);display:flex;flex-direction:column;gap:18px}
.brand{display:flex;align-items:center;gap:10px;padding:6px 8px}
.logo{width:30px;height:30px;border-radius:9px;background:var(--grad);display:grid;place-items:center;box-shadow:0 6px 18px -6px rgba(99,102,241,.7)}
.logo svg{width:16px;height:16px;stroke:#fff}
.brand b{font-size:15px;letter-spacing:-.01em} .brand small{display:block;color:var(--muted);font-size:11px}
nav{display:flex;flex-direction:column;gap:2px}
nav a{display:flex;align-items:center;gap:10px;padding:9px 10px;border-radius:11px;color:var(--muted);text-decoration:none;font-weight:500}
nav a svg{width:17px;height:17px;flex:none;stroke:currentColor;fill:none;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
nav a:hover{background:var(--surface2);color:var(--text);text-decoration:none}
nav a.on{background:color-mix(in srgb,var(--accent) 16%,transparent);color:var(--text)}
nav a.on svg{stroke:var(--accent2)}
.count{margin-left:auto;background:var(--surface2);border:1px solid var(--line);border-radius:999px;padding:0 7px;font-size:11px;color:var(--muted)}
.count.hot{background:color-mix(in srgb,var(--warn) 18%,transparent);color:var(--warn);border-color:transparent}
.side-foot{margin-top:auto;padding:10px;border-radius:14px;background:var(--surface);border:1px solid var(--line);font-size:12px;color:var(--muted)}
main{min-width:0}
header.top{position:sticky;top:0;z-index:20;display:flex;align-items:center;gap:12px;padding:12px 26px;
  background:color-mix(in srgb,var(--bg) 82%,transparent);backdrop-filter:blur(12px);border-bottom:1px solid var(--line)}
.search{flex:1;max-width:460px;position:relative}
.search input{width:100%;padding:9px 12px 9px 36px;border-radius:12px;border:1px solid var(--line);background:var(--surface);outline:none}
.search input:focus{border-color:var(--accent2)}
.search svg{position:absolute;left:11px;top:10px;width:16px;height:16px;stroke:var(--muted);fill:none;stroke-width:1.8}
.pill{display:inline-flex;align-items:center;gap:7px;padding:5px 11px;border-radius:999px;border:1px solid var(--line);background:var(--surface);font-size:12px;white-space:nowrap}
.dot{width:8px;height:8px;border-radius:50%;background:var(--idle);flex:none}
.dot.on{background:var(--ok);box-shadow:0 0 0 4px color-mix(in srgb,var(--ok) 18%,transparent)}
.dot.running{background:var(--accent2);box-shadow:0 0 0 4px color-mix(in srgb,var(--accent2) 20%,transparent);animation:pulse 1.4s infinite}
.dot.paused,.dot.blocked{background:var(--warn)} .dot.stopped{background:var(--bad)}
@keyframes pulse{50%{opacity:.35}}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:7px;padding:8px 13px;border-radius:12px;border:1px solid var(--line);
  background:var(--surface);cursor:pointer;font-weight:550;white-space:nowrap;transition:transform .12s,background .15s,border-color .15s}
.btn:hover:not(:disabled){border-color:color-mix(in srgb,var(--accent2) 60%,var(--line));transform:translateY(-1px)}
.btn:disabled{opacity:.45;cursor:not-allowed}
.btn.primary{background:var(--grad);border-color:transparent;color:#fff;box-shadow:0 8px 22px -10px rgba(99,102,241,.9)}
.btn.danger{background:color-mix(in srgb,var(--bad) 14%,transparent);border-color:color-mix(in srgb,var(--bad) 40%,transparent);color:var(--bad)}
.btn.ghost{background:transparent}
.btn.sm{padding:5px 9px;font-size:12px;border-radius:10px}
.btn svg{width:15px;height:15px;stroke:currentColor;fill:none;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}
.content{padding:26px;display:flex;flex-direction:column;gap:18px;max-width:1400px}
.page-head{display:flex;align-items:flex-end;gap:16px;flex-wrap:wrap}
.page-head h1{margin:0;font-size:22px;letter-spacing:-.02em}
.page-head p{margin:3px 0 0;color:var(--muted)}
.page-head .grow{flex:1}
.card{background:var(--surface);border:1px solid var(--line);border-radius:18px;box-shadow:var(--shadow);padding:18px;min-width:0}
.card h3{margin:0 0 4px;font-size:14px;letter-spacing:-.005em}
.card .sub{color:var(--muted);font-size:12px;margin-bottom:12px}
.grid{display:grid;gap:16px}
.kpis{grid-template-columns:repeat(6,minmax(0,1fr))}
@media (max-width:1300px){.kpis{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media (max-width:640px){.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}.kpi .value{font-size:24px}}
.two{grid-template-columns:minmax(0,1.6fr) minmax(0,1fr);align-items:start}
.three{grid-template-columns:repeat(3,minmax(0,1fr))}
@media (max-width:1100px){.two{grid-template-columns:1fr}.three{grid-template-columns:1fr 1fr}}
.kpi .label{color:var(--muted);font-size:12px;display:flex;justify-content:space-between;align-items:center}
.kpi .value{font-size:30px;font-weight:650;letter-spacing:-.02em;margin-top:6px}
.kpi .foot{display:flex;justify-content:space-between;align-items:center;margin-top:8px;color:var(--muted);font-size:12px}
.spark{width:100%;height:38px;margin-top:6px}
.hero{background:var(--grad);color:#fff;border:none;position:relative;overflow:hidden}
.hero:after{content:"";position:absolute;inset:auto -40px -60px auto;width:260px;height:260px;border-radius:50%;background:rgba(255,255,255,.12)}
.hero h2{margin:0;font-size:20px;letter-spacing:-.02em}
.hero p{margin:4px 0 0;opacity:.9}
.hero .row{display:flex;gap:10px;flex-wrap:wrap;margin-top:14px;position:relative;z-index:1}
.hero .btn{background:rgba(255,255,255,.16);color:#fff;border-color:rgba(255,255,255,.35)}
.hero .btn.primary{background:#fff;color:#1e1b4b;border:none}
.alert{border-radius:16px;padding:14px 16px;border:1px solid color-mix(in srgb,var(--accent2) 45%,transparent);
  background:linear-gradient(120deg,color-mix(in srgb,var(--accent) 22%,transparent),color-mix(in srgb,var(--accent2) 12%,transparent));
  display:flex;gap:12px;align-items:flex-start;animation:glowin .6s ease-out}
@keyframes glowin{from{box-shadow:0 0 0 0 rgba(34,211,238,.6)}to{box-shadow:0 0 0 12px rgba(34,211,238,0)}}
.alert.bad{border-color:color-mix(in srgb,var(--bad) 45%,transparent);background:color-mix(in srgb,var(--bad) 10%,transparent)}
.alert b{display:block}
.alert > div:first-child{flex:1;min-width:0}
.badge{display:inline-flex;align-items:center;gap:6px;padding:3px 9px;border-radius:999px;font-size:12px;font-weight:550;border:1px solid var(--line);background:var(--surface2);white-space:nowrap}
.badge.ok{color:var(--ok);background:color-mix(in srgb,var(--ok) 12%,transparent);border-color:transparent}
.badge.warn{color:var(--warn);background:color-mix(in srgb,var(--warn) 14%,transparent);border-color:transparent}
.badge.bad{color:var(--bad);background:color-mix(in srgb,var(--bad) 12%,transparent);border-color:transparent}
.badge.info{color:var(--info);background:color-mix(in srgb,var(--info) 13%,transparent);border-color:transparent}
.badge.run{color:var(--accent2);background:color-mix(in srgb,var(--accent2) 14%,transparent);border-color:transparent}
.badge.demo{color:#f0abfc;background:color-mix(in srgb,#d946ef 14%,transparent);border:1px dashed color-mix(in srgb,#d946ef 55%,transparent)}
.badge.idle{color:var(--muted)}
.bar{height:6px;border-radius:99px;background:var(--surface2);overflow:hidden;min-width:60px}
.bar i{display:block;height:100%;background:var(--grad);border-radius:99px}
.table-wrap{overflow:auto;border-radius:14px;border:1px solid var(--line)}
table{width:100%;border-collapse:separate;border-spacing:0}
th,td{padding:11px 12px;text-align:left;border-bottom:1px solid var(--line);vertical-align:middle}
th{font-size:12px;color:var(--muted);font-weight:550;background:var(--surface2);position:sticky;top:0}
tr:last-child td{border-bottom:none}
tbody tr{transition:background .12s}
tbody tr:hover{background:color-mix(in srgb,var(--accent) 6%,transparent);cursor:pointer}
.chips{display:flex;gap:6px;flex-wrap:wrap}
.chip{padding:6px 11px;border-radius:999px;border:1px solid var(--line);background:var(--surface);cursor:pointer;font-size:13px;color:var(--muted)}
.chip.on{color:var(--text);border-color:color-mix(in srgb,var(--accent2) 60%,transparent);background:color-mix(in srgb,var(--accent) 14%,transparent)}
.toolbar{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.input,select.input,textarea.input{padding:9px 11px;border-radius:12px;border:1px solid var(--line);background:var(--surface2);width:100%;outline:none}
.input:focus{border-color:var(--accent2)}
textarea.input{min-height:90px;resize:vertical}
.field{display:flex;flex-direction:column;gap:6px;min-width:0}
.field label{font-size:12px;color:var(--muted);font-weight:550}
.field .hint{font-size:12px;color:var(--faint)}
.form{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px}
.switch{position:relative;width:46px;height:26px;border-radius:999px;background:var(--surface2);border:1px solid var(--line);cursor:pointer;flex:none}
.switch:after{content:"";position:absolute;top:2px;left:2px;width:20px;height:20px;border-radius:50%;background:var(--muted);transition:transform .2s}
.switch[aria-checked="true"]{background:var(--grad);border-color:transparent}
.switch[aria-checked="true"]:after{transform:translateX(20px);background:#fff}
.switch:disabled{opacity:.5;cursor:not-allowed}
.rowline{display:flex;align-items:center;gap:12px;justify-content:space-between;padding:12px 0;border-bottom:1px solid var(--line)}
.rowline:last-child{border-bottom:none}
.empty{padding:34px;text-align:center;color:var(--muted);border:1px dashed var(--line);border-radius:16px}
.empty b{display:block;color:var(--text);margin-bottom:4px}
.stepper{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:6px;margin:10px 0 4px}
.stepper div{font-size:11px;color:var(--faint);text-align:center;padding-top:8px;border-top:3px solid var(--line);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.stepper div.done{color:var(--ok);border-color:var(--ok)}
.stepper div.now{color:var(--accent-ink);border-color:var(--accent2);font-weight:600}
.stepper div.bad{color:var(--bad);border-color:var(--bad)}
@media (max-width:900px){.stepper{grid-template-columns:repeat(3,1fr)}}
.app-card{display:flex;flex-direction:column;gap:12px}
.app-card .top{display:flex;gap:12px;align-items:flex-start}
.app-card .top .grow{flex:1;min-width:0}
.app-card h4{margin:0;font-size:15px;letter-spacing:-.01em}
.score{width:52px;height:52px;border-radius:16px;display:grid;place-items:center;font-weight:700;font-size:17px;flex:none;
  background:color-mix(in srgb,var(--accent) 16%,transparent);color:var(--accent-ink);border:1px solid color-mix(in srgb,var(--accent) 35%,transparent)}
.score.hi{background:color-mix(in srgb,var(--ok) 14%,transparent);color:var(--ok);border-color:color-mix(in srgb,var(--ok) 35%,transparent)}
.answers{display:grid;gap:6px;font-size:13px}
.answers div{display:grid;grid-template-columns:minmax(120px,.9fr) 1.4fr;gap:10px;padding:7px 10px;border-radius:10px;background:var(--surface2)}
.answers .need{outline:1px solid color-mix(in srgb,var(--warn) 55%,transparent)}
.kanban{display:grid;grid-template-columns:repeat(7,minmax(150px,1fr));gap:12px;overflow-x:auto;padding-bottom:6px}
.col{background:var(--surface2);border:1px solid var(--line);border-radius:16px;padding:10px;min-height:200px;display:flex;flex-direction:column;gap:10px}
.col h5{margin:4px 6px;font-size:12px;color:var(--muted);display:flex;justify-content:space-between}
.kcard{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:11px;cursor:pointer;transition:transform .12s,border-color .15s}
.kcard:hover{transform:translateY(-2px);border-color:color-mix(in srgb,var(--accent2) 50%,var(--line))}
.kcard b{display:block;font-size:13px}
.drawer-bg{position:fixed;inset:0;background:rgba(2,6,16,.5);backdrop-filter:blur(3px);z-index:50;display:none}
.drawer-bg.open{display:block}
.drawer{position:fixed;top:0;right:0;height:100vh;width:min(720px,100vw);background:var(--bg2);border-left:1px solid var(--line);
  z-index:51;transform:translateX(104%);transition:transform .25s ease;overflow:auto;padding:22px;box-shadow:-20px 0 50px -20px rgba(0,0,0,.6)}
.drawer.open{transform:none}
.drawer .x{position:absolute;right:16px;top:16px}
.drawer h2{margin:0 60px 4px 0;font-size:19px;letter-spacing:-.02em}
.drawer section{margin-top:18px}
.drawer h6{margin:0 0 8px;font-size:12px;color:var(--muted);text-transform:none;font-weight:600;letter-spacing:0}
pre.diff{background:var(--surface2);border:1px solid var(--line);border-radius:14px;padding:12px;overflow:auto;max-height:260px;font:12px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;white-space:pre}
.quote{border-left:3px solid var(--accent2);padding:8px 12px;background:var(--surface2);border-radius:0 12px 12px 0}
.inference{border:1px dashed var(--line);border-radius:12px;padding:10px 12px;margin-top:8px}
.timeline{display:grid;gap:8px;font-size:13px}
.timeline div{display:grid;grid-template-columns:150px 1fr;gap:10px;border-bottom:1px solid var(--line);padding-bottom:7px}
.timeline .t{color:var(--faint);font-size:12px}
dialog{border:1px solid var(--line);border-radius:18px;background:var(--surface);color:var(--text);padding:0;max-width:440px;width:calc(100vw - 32px);box-shadow:var(--shadow)}
dialog::backdrop{background:rgba(2,6,16,.55)}
dialog .body{padding:20px}
dialog h3{margin:0 0 6px}
dialog .actions{display:flex;gap:8px;justify-content:flex-end;padding:0 20px 20px}
#toasts{position:fixed;bottom:18px;right:18px;display:grid;gap:8px;z-index:90}
.toast{background:var(--surface);border:1px solid var(--line);box-shadow:var(--shadow);border-radius:14px;padding:11px 14px;min-width:260px;max-width:380px;animation:up .25s ease}
.toast.ok{border-left:3px solid var(--ok)} .toast.bad{border-left:3px solid var(--bad)} .toast.info{border-left:3px solid var(--accent2)}
@keyframes up{from{transform:translateY(8px);opacity:0}}
.skeleton{background:linear-gradient(90deg,var(--surface2),var(--surface),var(--surface2));background-size:200% 100%;animation:sh 1.2s infinite;border-radius:14px;height:90px}
@keyframes sh{to{background-position:-200% 0}}
.errbox{padding:14px;border-radius:14px;border:1px solid color-mix(in srgb,var(--bad) 40%,transparent);background:color-mix(in srgb,var(--bad) 8%,transparent);color:var(--bad)}
.dist{display:grid;grid-template-columns:repeat(6,1fr);gap:8px;align-items:end;height:150px}
.dist div{display:flex;flex-direction:column;justify-content:flex-end;align-items:center;gap:6px;height:100%;font-size:11px;color:var(--muted)}
.dist i{display:block;width:100%;border-radius:10px 10px 4px 4px;background:var(--grad);min-height:3px}
.funnel{display:grid;gap:8px}
.funnel .f{display:grid;grid-template-columns:110px 1fr 46px;gap:10px;align-items:center;font-size:13px}
.funnel .track{height:26px;border-radius:10px;background:var(--surface2);overflow:hidden}
.funnel .track i{display:block;height:100%;background:linear-gradient(90deg,var(--accent),var(--accent2));border-radius:10px;transition:width .5s}
.donut-wrap{display:flex;gap:16px;align-items:center}
.legend{display:grid;gap:6px;font-size:13px}
.legend span{display:inline-flex;align-items:center;gap:7px}
.legend i{width:9px;height:9px;border-radius:3px;display:inline-block}
.seg{display:flex;background:var(--surface2);border:1px solid var(--line);border-radius:12px;padding:3px}
.seg button{border:none;background:transparent;padding:6px 12px;border-radius:9px;cursor:pointer;color:var(--muted)}
.seg button.on{background:var(--surface);color:var(--text);box-shadow:var(--shadow)}
.mobile-nav{display:none}
@media (max-width:900px){
  .shell{grid-template-columns:1fr}
  aside{display:none}
  .content{padding:16px}
  header.top{padding:10px 14px;flex-wrap:wrap}
  .search{order:3;max-width:none;flex-basis:100%}
  .hide-m{display:none}
  .three{grid-template-columns:1fr}
  .mobile-nav{display:flex;flex-direction:row;position:fixed;bottom:0;left:0;right:0;z-index:40;background:var(--bg2);border-top:1px solid var(--line);overflow-x:auto;padding:6px 8px;gap:4px}
  .mobile-nav a{flex:none;padding:8px 10px;border-radius:11px;color:var(--muted);font-size:12px;text-decoration:none}
  .mobile-nav a.on{color:var(--text);background:var(--surface2)}
  .content{padding-bottom:90px}
  .timeline div{grid-template-columns:1fr}
  .drawer{width:100vw}
  table.resp thead{display:none}
  table.resp tr{display:block;border-bottom:1px solid var(--line);padding:8px 0}
  table.resp td{display:flex;justify-content:space-between;gap:10px;border:none;padding:5px 12px}
  table.resp td:before{content:attr(data-l);color:var(--muted);font-size:12px}
  .kanban{grid-template-columns:repeat(7,80vw)}
}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style>
</head>
<body>
<div class="shell">
  <aside>
    <div class="brand"><div class="logo"><svg viewBox="0 0 24 24"><path d="M4 7h16M4 12h10M4 17h7" stroke-width="2.2"/></svg></div>
      <div><b>JobPipe</b><small>Command center</small></div></div>
    <nav id="nav"></nav>
    <div class="side-foot" id="sidefoot">Loading status…</div>
  </aside>
  <main>
    <header class="top">
      <div class="search"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>
        <input id="gsearch" placeholder="Search jobs, companies, statuses…  ( / )" aria-label="Global search"></div>
      <span class="pill" id="pipeline-pill" aria-live="polite"><span class="dot"></span>Loading</span>
      <button class="btn primary" data-act="run-now" id="run-btn" title="Discover and prepare now">
        <svg viewBox="0 0 24 24"><path d="M8 5v14l11-7z"/></svg>Run now</button>
      <button class="btn ghost sm hide-m" data-act="toggle-theme" title="Toggle light and dark">Theme</button>
    </header>
    <div class="content" id="view"><div class="skeleton"></div></div>
  </main>
</div>
<nav class="mobile-nav" id="mnav"></nav>
<div class="drawer-bg" id="drawer-bg" data-act="close-drawer"></div>
<aside class="drawer" id="drawer" role="dialog" aria-modal="true" aria-label="Details">
  <button class="btn ghost sm x" data-act="close-drawer" aria-label="Close">Close</button>
  <div id="drawer-body"></div>
</aside>
<dialog id="confirm"><div class="body"><h3 id="c-title"></h3><p class="mut" id="c-text"></p></div>
  <div class="actions"><button class="btn ghost" id="c-no">Cancel</button><button class="btn primary" id="c-yes">Confirm</button></div></dialog>
<div id="toasts" aria-live="polite"></div>
<script>
(function(){
"use strict";
const TOKEN = __TOKEN__;
const NAV = [
  ["overview","Overview","M3 13h4l3-8 4 16 3-8h4"],
  ["ready","Ready to submit","M5 12l4 4 10-10"],
  ["exceptions","Exceptions","M12 9v4m0 4h.01M10.3 3.9L2.5 17.5A2 2 0 004.2 20h15.6a2 2 0 001.7-2.5L13.7 3.9a2 2 0 00-3.4 0z"],
  ["jobs","Jobs","M4 6h16M4 12h16M4 18h10"],
  ["applications","Applications","M4 5h4v14H4zM10 5h4v14h-4zM16 5h4v14h-4z"],
  ["activity","Activity","M4 6h16M4 12h10M4 18h13"],
  ["profile","Resume & Profile","M12 12a4 4 0 100-8 4 4 0 000 8zM4 21c1-4 4-6 8-6s7 2 8 6"],
  ["automation","Automation","M12 3v3m0 12v3M3 12h3m12 0h3M5.6 5.6l2.1 2.1m8.6 8.6l2.1 2.1M5.6 18.4l2.1-2.1m8.6-8.6l2.1-2.1"],
  ["settings","Settings","M12 9a3 3 0 100 6 3 3 0 000-6zM4 12h2m12 0h2"]
];
const STEPS = ["queued","opening","filling","uploading","submitting","done"];
const STEP_SHORT = {queued:"Queued",opening:"Open",filling:"Fill",uploading:"Upload",submitting:"Submit",done:"Done"};
const STEP_LABEL = {queued:"Queued",opening:"Opening application",filling:"Filling form",uploading:"Uploading resume",submitting:"Submitting",done:"Submitted / confirmed"};
const STATUS = {
  prepared:["Prepared","info"], submitting:["Submitting","run"], submitted:["Submitted","info"], confirmed:["Confirmed","ok"],
  needs_attention:["Needs attention","warn"], failed:["Failed","bad"], skipped:["Skipped","idle"],
  acknowledged:["Acknowledged","info"], replied:["Recruiter reply","run"], assessment:["Assessment","warn"],
  interview:["Interview","ok"], offer:["Offer","ok"], rejected:["Rejected","bad"], no_response:["No response","idle"]
};
const AUTO = {on:["Automation on","on"],off:["Automation off","idle"],paused:["Paused","paused"],running:["Running","running"],blocked:["Blocked","blocked"],stopped:["Emergency stop","stopped"]};
const ICON_RUN = "M8 5v14l11-7z";
let S = null, view = "overview", lastSig = "", loading = false, timer = null, openApp = null, theme = "dark", watchRun = null;
const $ = (sel, root) => (root || document).querySelector(sel);
const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
function esc(v){ return String(v === null || v === undefined ? "" : v).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c])); }
function fmt(n){ return Number(n || 0).toLocaleString(); }
function ago(iso){ if(!iso) return "—"; const d = new Date(iso.replace(" ","T")); if(isNaN(d)) return esc(iso); const s = (Date.now()-d.getTime())/1000; if(s<60) return "just now"; if(s<3600) return Math.floor(s/60)+" min ago"; if(s<86400) return Math.floor(s/3600)+" h ago"; return d.toLocaleDateString(); }
function when(iso){ if(!iso) return "—"; const d = new Date(String(iso).replace(" ","T")); return isNaN(d) ? esc(iso) : d.toLocaleString([], {month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"}); }
function badge(status){ const s = STATUS[status] || [status || "—","idle"]; return `<span class="badge ${s[1]}">${esc(s[0])}</span>`; }
function sponsorBadge(v){ const cls = v==="Confirmed"||v==="Likely" ? "ok" : v==="No" ? "bad" : "warn"; return `<span class="badge ${cls}">Sponsorship: ${esc(v||"Unknown")}</span>`; }
function scoreBox(n){ return `<div class="score ${n>=75?"hi":""} num" title="Match score out of 100">${esc(n)}</div>`; }
function demoTag(x){ return x && x.demo ? `<span class="badge demo">DEMO</span>` : ""; }
function api(path, body){
  return fetch("/api/"+path, {method:"POST", headers:{"content-type":"application/json","x-dashboard-token":TOKEN}, body:JSON.stringify(body||{})})
    .then(r => r.json().then(d => ({status:r.status, data:d})).catch(() => ({status:r.status, data:{error:"Unexpected response"}})))
    .catch(() => ({status:0, data:{error:"The dashboard server is not reachable."}}));
}
function toast(msg, kind){
  const el = document.createElement("div"); el.className = "toast " + (kind||"info"); el.textContent = msg;
  $("#toasts").appendChild(el); setTimeout(() => el.remove(), 4600);
}
function confirmBox(title, text, yes){
  return new Promise(resolve => {
    const dlg = $("#confirm"); $("#c-title").textContent = title; $("#c-text").textContent = text;
    $("#c-yes").textContent = yes || "Confirm";
    const done = v => { dlg.close(); resolve(v); };
    $("#c-yes").onclick = () => done(true); $("#c-no").onclick = () => done(false);
    dlg.showModal();
  });
}
async function load(force){
  if(loading && !force) return; loading = true;
  try{
    const r = await fetch("/api/state", {headers:{"x-dashboard-token":TOKEN}});
    if(r.status === 403){
      // The server was restarted and issued a new session token: reload this same tab once.
      let tried = false; try{ tried = sessionStorage.getItem("jp-reloaded") === "1"; sessionStorage.setItem("jp-reloaded", "1"); }catch(e){}
      if(!tried){ location.reload(); return; }
      $("#view").innerHTML = `<div class="errbox">The dashboard could not reconnect. Start JobPipe with start-live.bat, then reload this tab.</div>`; return;
    }
    try{ sessionStorage.removeItem("jp-reloaded"); }catch(e){}
    S = await r.json();
    if(watchRun !== null && !S.automation.running_pipeline && S.runs[0] && S.runs[0].id > watchRun){
      const run = S.runs[0], sm = run.summary || {};
      if(run.status === "ok" || run.status === "partial"){
        toast(`Run finished: ${sm.discovered||0} found, ${sm.prepared||0} ready to submit, ${sm.exceptions||0} need you, ${sm.unknown_sponsorship||0} unknown sponsorship, ${sm.rejected||0} rejected.${run.error ? " Some boards failed: see Automation." : ""}`, "ok");
      } else {
        toast(`Run ${run.status}: ${run.error || "see Automation for details"}`, "bad");
      }
      watchRun = null;
    }
    render();
  } catch(e){
    $("#view").innerHTML = `<div class="errbox"><b>Cannot reach the local server.</b><br>Check that “jobpipe serve” is still running, then reload.</div>`;
  } finally { loading = false; schedule(); }
}
function schedule(){
  clearTimeout(timer);
  const busy = S && (S.automation.state === "running" || S.automation.running_pipeline || S.automation.filler.status === "installing" || S.applications.some(a => a.status === "submitting"));
  timer = setTimeout(() => load(), busy ? 1500 : 6000);
}
function setTheme(t){ theme = t; document.documentElement.dataset.theme = t; try{ localStorage.setItem("jp-theme", t); }catch(e){} }
function go(v){ location.hash = v; }
function counts(){
  const a = S.applications;
  return {
    ready: a.filter(x => x.status==="prepared").length,
    exc: a.filter(x => x.status==="needs_attention" || x.status==="failed").length,
    apps: a.length,
    jobs: S.jobs.filter(j => j.bucket!=="duplicate").length
  };
}
function render(){
  if(!S) return;
  const c = counts();
  const navHtml = NAV.map(([id,label,path]) => {
    const extra = id==="ready" ? `<span class="count ${c.ready?"hot":""}">${c.ready}</span>` : id==="exceptions" ? `<span class="count ${c.exc?"hot":""}">${c.exc}</span>` : "";
    return `<a href="#${id}" class="${view===id?"on":""}" data-view="${id}" ${view===id?'aria-current="page"':""}><svg viewBox="0 0 24 24"><path d="${path}"/></svg>${esc(label)}${extra}</a>`;
  }).join("");
  $("#nav").innerHTML = navHtml;
  $("#mnav").innerHTML = NAV.map(([id,label]) => `<a href="#${id}" class="${view===id?"on":""}">${esc(label.split(" ")[0])}</a>`).join("");
  const a = S.automation;
  const [label, cls] = AUTO[a.state] || [a.state, "idle"];
  $("#pipeline-pill").innerHTML = `<span class="dot ${cls}"></span>${esc(label)}${a.busy_job ? " · submitting" : ""}`;
  $("#run-btn").disabled = a.state==="running" || a.emergency;
  $("#sidefoot").innerHTML = `<div><span class="dot ${cls}" style="display:inline-block;vertical-align:middle;margin-right:6px"></span><b style="color:var(--text)">${esc(label)}</b></div>
    <div style="margin-top:6px">${fmt(c.ready)} ready · ${fmt(c.exc)} need attention</div>
    <div>Daily cap ${esc(S.rules.daily_cap)} · min score ${esc(S.rules.min_score)}</div>`;
  const views = {overview:viewOverview, ready:viewReady, exceptions:viewExceptions, jobs:viewJobs, applications:viewApplications, activity:viewActivity, profile:viewProfile, automation:viewAutomation, settings:viewSettings};
  const sig = view + "|" + JSON.stringify([S.automation.state, S.automation.pending, S.automation.running_pipeline, S.automation.filler, S.rules, S.resume, S.has_base_resume, S.profile, S.answer_bank, S.learned, c, S.digest, S.runs[0] ? [S.runs[0].id, S.runs[0].status] : null, S.applications.map(x => [x.id, x.status, x.blocker, x.test, x.screenshot])]);
  const active = document.activeElement;
  const typing = active && ["INPUT","TEXTAREA","SELECT"].includes(active.tagName) && $("#view").contains(active);
  if(typing && sig.split("|")[0] === lastSig.split("|")[0]) { updateLive(); return; }
  if(sig === lastSig) { updateLive(); return; }
  lastSig = sig;
  $("#view").innerHTML = (views[view] || viewOverview)();
  updateLive();
  if(openApp) refreshDrawerProgress();
}
function updateLive(){
  $$("[data-live-step]").forEach(el => { const id = el.dataset.liveStep; const app = S.applications.find(x => x.id===id); if(app) el.innerHTML = stepper(app, el.dataset.full==="1"); });
  $$("[data-live-badge]").forEach(el => { const app = S.applications.find(x => x.id===el.dataset.liveBadge); if(app) el.innerHTML = badge(app.status); });
}
function isPending(app){ return S.automation.pending && S.automation.pending.includes(app.id); }
function stepper(app, full){
  const st = app.step || "queued";
  const failed = app.status==="needs_attention" || app.status==="failed";
  const idx = STEPS.indexOf(st);
  const done = app.status==="confirmed" || app.status==="submitted";
  return STEPS.map((s,i) => {
    let cls = "";
    if(done || (idx>i && idx!==-1)) cls = "done";
    if(s===st && !done) cls = failed ? "bad" : "now";
    if(s==="done" && done) cls = "done";
    return `<div class="${cls}" title="${esc(STEP_LABEL[s])}">${esc(full ? STEP_LABEL[s] : STEP_SHORT[s])}</div>`;
  }).join("") + (app.status==="submitting" ? `<span class="small" style="grid-column:1/-1;color:var(--accent-ink)">${esc(STEP_LABEL[st] || st || "Working")}…</span>` : "");
}

// ---------- Overview
function sparkline(vals, color){
  const max = Math.max(1, ...vals), w = 200, h = 38, step = vals.length>1 ? w/(vals.length-1) : w;
  const pts = vals.map((v,i) => [i*step, h - 4 - (v/max)*(h-8)]);
  const d = pts.map((p,i) => (i?"L":"M") + p[0].toFixed(1) + " " + p[1].toFixed(1)).join(" ");
  return `<svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true"><path d="${d} L${w} ${h} L0 ${h} Z" fill="${color}" opacity=".12"/><path d="${d}" fill="none" stroke="${color}" stroke-width="2"/></svg>`;
}
function runAlert(){
  const run = S.runs && S.runs[0];
  if(S.automation.running_pipeline) return `<div class="alert"><div><b>Run in progress</b><span>Reading company boards and each job's application form…</span></div></div>`;
  if(!run || (run.status !== "blocked" && run.status !== "partial" && run.status !== "stopped")) return "";
  return `<div class="alert bad"><div><b>Last run ${esc(run.status)} · ${when(run.started)}</b><span>${esc(run.error || "See run history.")}</span></div><button class="btn sm" data-act="go-automation">Fix in Automation</button></div>`;
}
function viewOverview(){
  const d = S.digest, a = S.automation, sr = S.series;
  const hl = S.highlights.slice(0,3).map(h => `<div class="alert" style="margin-bottom:8px">
      <div><b>${h.kind==="interview"?"Interview invitation":h.kind==="assessment"?"Assessment requested":h.kind==="offer"?"Offer":"Recruiter reply"}</b>
      <span class="mut">${esc(h.subject)}</span><div class="small mut">Matched to: ${esc(h.match||"none")} · ${esc(h.received)}</div></div>
      ${h.job_id ? `<button class="btn sm" data-act="open-app" data-id="${esc(h.job_id)}">Open</button>` : ""}</div>`).join("");
  const kpi = (label, value, foot, spark, color) => `<div class="card kpi"><div class="label">${esc(label)}</div>
      <div class="value num">${esc(value)}</div><div class="foot"><span>${foot}</span></div>${spark||""}</div>`;
  const max = Math.max(1, ...S.funnel.map(f => f.n));
  const funnel = S.funnel.map(f => `<div class="f"><span class="mut">${esc(f.label)}</span><div class="track"><i style="width:${(f.n/max*100).toFixed(1)}%"></i></div><span class="num" style="text-align:right">${fmt(f.n)}</span></div>`).join("");
  const dmax = Math.max(1, ...S.scores.map(s => s.n));
  const dist = S.scores.map(s => `<div><span class="num">${fmt(s.n)}</span><i style="height:${(s.n/dmax*100).toFixed(0)}%"></i><span>${esc(s.range)}</span></div>`).join("");
  const sp = sr.sponsorship || {};
  const spTotal = Object.values(sp).reduce((x,y)=>x+y,0) || 1;
  const spCol = {Confirmed:"#34d399",Likely:"#38bdf8",Unknown:"#fbbf24",No:"#f87171"};
  let off = 0; const circ = 2*Math.PI*36;
  const donut = Object.keys(spCol).map(k => { const v = sp[k]||0; const len = v/spTotal*circ; const el = `<circle r="36" cx="48" cy="48" fill="none" stroke="${spCol[k]}" stroke-width="14" stroke-dasharray="${len} ${circ}" stroke-dashoffset="${-off}"/>`; off += len; return el; }).join("");
  const legend = Object.keys(spCol).map(k => `<span><i style="background:${spCol[k]}"></i>${k} <b class="num">${fmt(sp[k]||0)}</b></span>`).join("");
  const ready = S.ready.slice(0,4).map(x => `<div class="rowline"><div style="min-width:0"><b>${esc(x.company)}</b> <span class="mut">${esc(x.title)}</span></div>${scoreBox(x.score)}</div>`).join("") || `<div class="empty"><b>Nothing waiting</b>New prepared applications appear here after a run.</div>`;
  const acts = S.activity.slice(0,7).map(x => `<div class="rowline"><div style="min-width:0"><span class="badge idle">${esc(x.kind)}</span> <span class="mut">${esc(x.company||"")}${x.title?" · "+esc(x.title):""}</span><div class="small faint">${esc((x.detail||"").slice(0,120))}</div></div><span class="small faint" style="white-space:nowrap">${ago(x.occurred)}</span></div>`).join("") || `<div class="empty">No activity yet.</div>`;
  const digest = `<div class="card"><h3>Daily digest · ${esc(d.date)}</h3><div class="sub">What the pipeline did today</div>
    ${[["Jobs found",d.found_today],["Prepared and waiting",d.prepared],["Submitted today (cap "+d.cap+")",d.submitted_today],["Filtered out (rules)",d.filtered_today],["Exceptions",d.exceptions],["Recruiter replies",d.replies],["Interviews",d.interviews],["Rejections",d.rejections],["Follow-ups due",d.follow_ups_due]].map(([k,v]) => `<div class="rowline"><span>${esc(k)}</span><b class="num">${fmt(v)}</b></div>`).join("")}
    </div>`;
  return `
  <div class="page-head"><div><h1>Overview</h1><p>${esc(d.date)} · the pipeline prepares, you approve each submit in this dashboard</p></div><div class="grow"></div>
    <button class="btn" data-act="go-ready">Review ${fmt(d.prepared)} ready</button></div>
  ${hl ? `<div class="grid" style="gap:0">${hl}</div>` : ""}
  ${runAlert()}
  <div class="card hero"><h2>${a.state==="on"?"Automation is on":a.state==="running"?"Running now":a.state==="paused"?"Automation is paused":a.state==="stopped"?"Emergency stop is on":a.state==="blocked"?"Automation is blocked":"Automation is off"}</h2>
    <p>${a.state==="off"?"Turn it on in Automation. Discovery and preparation then run daily at "+esc(a.run_time)+".":"Daily run at "+esc(a.run_time)+" · last run "+(a.last_run?ago(a.last_run.started):"never")+(S.demo_loaded?" · demo data is loaded":"")}</p>
    <div class="row"><button class="btn primary" data-act="run-now">Run now</button><button class="btn" data-act="go-automation">Automation settings</button>
    ${a.emergency?'<button class="btn" data-act="emergency-clear">Clear emergency stop</button>':'<button class="btn danger" data-act="emergency-on">Emergency stop</button>'}</div></div>
  <div class="grid kpis">
    ${kpi("Found today", fmt(d.found_today), `${fmt(S.counts.queue||0)} in queue · ${fmt(S.counts.check||0)} unknown sponsorship`, sparkline(sr.found,"#38bdf8"))}
    ${kpi("Ready to submit", fmt(d.prepared), "Click Submit in Ready to submit", "")}
    ${kpi("Submitted today", fmt(d.submitted_today)+" / "+d.cap, "Daily cap", sparkline(sr.submitted,"#34d399"))}
    ${kpi("Exceptions", fmt(d.exceptions), d.exceptions?"Need a decision":"Nothing blocked", "")}
    ${kpi("Interviews", fmt(d.interviews), "From matched emails", "")}
    ${kpi("Follow-ups due", fmt(d.follow_ups_due), "7 days after submit", "")}
  </div>
  <div class="grid two">
    <div class="card"><h3>Application funnel</h3><div class="sub">Everything the pipeline has seen, through to interviews</div><div class="funnel">${funnel}</div></div>
    ${digest}
  </div>
  <div class="grid three">
    <div class="card"><h3>Match score distribution</h3><div class="sub">Scores out of 100, all postings</div><div class="dist">${dist}</div></div>
    <div class="card"><h3>Sponsorship</h3><div class="sub">Confirmed or Likely are eligible; Unknown is never prepared</div>
      <div class="donut-wrap"><svg width="96" height="96" viewBox="0 0 96 96" aria-hidden="true"><g transform="rotate(-90 48 48)">${donut}</g><text x="48" y="53" text-anchor="middle" font-size="15" font-weight="700" fill="currentColor">${fmt(spTotal===1?0:spTotal)}</text></svg>
      <div class="legend">${legend}</div></div></div>
    <div class="card"><h3>Ready to submit, by score</h3><div class="sub">Top matches waiting for your click</div>${ready}</div>
  </div>
  <div class="card"><h3>Recent activity</h3><div class="sub">Full history is in Activity</div>${acts}</div>`;
}

// ---------- Ready to submit
function appCard(a, opts){
  const sub = a.status==="prepared" || a.status==="needs_attention" || a.status==="failed";
  const queued = isPending(a);
  const busy = a.status==="submitting" || queued;
  const paused = S.automation.paused || S.automation.emergency;
  const canSubmit = (a.status==="prepared" || a.status==="needs_attention" || a.status==="failed") && !paused && !queued;
  const blockedMsg = paused ? (S.automation.emergency?"Emergency stop is on.":"Automation is paused.") : "";
  const answers = (a.answers||[]).slice(0,8).map(x => `<div class="${x.needs_you?"need":""}"><span class="mut">${esc(x.question)}</span><span>${x.answer?esc(x.answer):'<span class="badge warn">Needs your answer</span>'}</span></div>`).join("");
  return `<div class="card app-card" data-app="${esc(a.id)}">
    <div class="top">
      ${opts.select ? `<input type="checkbox" data-sel="${esc(a.id)}" ${opts.checked?"checked":""} ${sub?"":"disabled"} aria-label="Select ${esc(a.company)}" style="margin-top:6px;width:18px;height:18px">` : ""}
      ${scoreBox(a.score)}
      <div class="grow"><h4>${esc(a.title)}</h4><div class="mut">${esc(a.company)} · ${esc(a.location||"")}</div>
        <div class="chips" style="margin-top:8px">${sponsorBadge(a.sponsorship)}${demoTag(a)} <span class="badge idle">Route: ${esc(a.route||"manual")}</span> <span class="badge idle">Resume: ${esc(a.resume_variant||"base")}</span><span data-live-badge="${esc(a.id)}">${queued ? '<span class="badge run">Queued</span>' : badge(a.status)}</span></div>
      </div>
    </div>
    ${a.status==="submitting"||a.step&&a.step!=="queued"&&a.status!=="prepared"||a.status==="needs_attention"||a.status==="failed"||a.status==="confirmed"||a.status==="submitted" ? `<div class="stepper" data-live-step="${esc(a.id)}">${stepper(a)}</div>` : ""}
    ${a.blocker ? `<div class="alert bad"><div><b>${a.status==="needs_attention"?"Needs your attention":"Failed"}</b><span>${esc(a.blocker)}</span></div>${a.url ? `<a class="btn sm" href="${esc(a.url)}" target="_blank" rel="noopener noreferrer">Open job page</a>` : ""}</div>` : ""}
    ${unknownForm(a)}
    ${a.confirmation ? `<div class="small mut">Confirmation: <span style="color:var(--text)">${esc(a.confirmation)}</span> · ${when(a.submitted_at)}</div>` : ""}
    ${opts.answers ? `<details><summary class="mut" style="cursor:pointer">Answers that will be submitted (${(a.answers||[]).length})</summary><div class="answers" style="margin-top:8px">${answers}</div></details>` : ""}
    ${opts.cover ? `<details><summary class="mut" style="cursor:pointer">Cover note</summary><pre class="diff" style="white-space:pre-wrap;max-height:200px">${esc(a.cover)}</pre></details>` : ""}
    <div class="toolbar">
      ${canSubmit && a.status!=="prepared" ? `<button class="btn primary sm" data-act="submit-one" data-id="${esc(a.id)}">Retry</button>` : ""}
      ${canSubmit && a.status==="prepared" ? `<button class="btn primary sm" data-act="submit-one" data-id="${esc(a.id)}">Submit</button>` : ""}
      ${busy ? `<button class="btn sm" disabled>${queued ? "Queued…" : "Submitting…"}</button>` : ""}
      ${sub ? `<button class="btn sm ghost" data-act="skip" data-id="${esc(a.id)}">Skip</button>` : ""}
      <button class="btn sm ghost" data-act="open-app" data-id="${esc(a.id)}">Details</button>
      ${a.route==="browser" && sub ? `<button class="btn sm ghost" data-act="test-fill" data-id="${esc(a.id)}" ${S.automation.filler.installed?"":"disabled title='Install the form filler in Automation first'"}>Test fill (no submit)</button>` : ""}
      ${blockedMsg && sub ? `<span class="small" style="color:var(--warn)">${esc(blockedMsg)}</span>` : ""}
    </div>
    ${a.test ? `<div class="small mut">Last test fill: ${esc(a.test.replace("|", " — "))}</div>` : ""}
    <div>
    </div></div>`;
}
function unknownForm(a){
  const qs = (a.answers||[]).filter(x => x.unknown);
  if(!qs.length || a.status!=="needs_attention") return "";
  return `<div class="card" style="padding:12px;background:var(--surface2)" data-qform="${esc(a.id)}">
    <div class="small mut" style="margin-bottom:8px">Answer once. These are remembered and used for every later application that asks the same question.</div>
    ${qs.map((q,i) => `<div class="field" style="margin-bottom:8px"><label for="q-${esc(a.id)}-${i}">${esc(q.question)}</label>
      ${(q.options||[]).length ? `<select class="input" id="q-${esc(a.id)}-${i}" data-q="${esc(q.question)}"><option value="">Choose…</option>${q.options.map(o => `<option>${esc(o)}</option>`).join("")}</select>`
        : `<textarea class="input" rows="2" id="q-${esc(a.id)}-${i}" data-q="${esc(q.question)}"></textarea>`}</div>`).join("")}
    <button class="btn primary sm" data-act="answer-qs" data-id="${esc(a.id)}">Save answers and recheck</button></div>`;
}
function viewReady(){
  const items = S.ready.concat(S.applications.filter(x => x.status==="submitting"));
  const sel = $$("[data-sel]:checked").length;
  const paused = S.automation.paused || S.automation.emergency;
  const flags = paused ? `<div class="alert bad"><div><b>${S.automation.emergency?"Emergency stop is on":"Automation is paused"}</b><span>Submissions are held until you clear it in Automation.</span></div></div>` : "";
  const list = items.map(a => appCard(a, {select:true, answers:true, cover:false})).join("") ||
    `<div class="empty"><b>Nothing ready to submit</b>The daily run prepares applications that pass your rules. Use Run now to check, or load demo data in Settings.</div>`;
  return `<div class="page-head"><div><h1>Ready to submit</h1><p>Each card is a fully prepared application. Your click is the approval. The backend completes the form on the company site.</p></div><div class="grow"></div>
    <div class="toolbar"><button class="btn" data-act="submit-selected" ${paused||!sel?"disabled":""}><span>Submit selected (<span class="num" id="sel-n">${sel}</span>)</span></button>
    <button class="btn primary" data-act="submit-all" ${paused||!S.ready.length?"disabled":""}>Submit all ready (${S.ready.length})</button></div></div>
    ${flags}
    <div class="small mut">Submissions are capped at ${S.rules.daily_cap} per day. Duplicate clicks are blocked while an application is submitting.</div>
    <div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(360px,1fr))">${list}</div>`;
}
function viewExceptions(){
  const list = S.exceptions.map(a => appCard(a, {answers:true, cover:true, select:false})).join("") ||
    `<div class="empty"><b>No exceptions</b>Blocked applications appear here with the exact blocker and a prepared packet.</div>`;
  return `<div class="page-head"><div><h1>Exceptions</h1><p>Only these need you. Other applications keep moving. Complete the step named in each card, then Retry.</p></div></div>
    <div class="card"><h3>What can block an application</h3><div class="sub">We never bypass these. We stop and tell you.</div>
    <div class="small mut">Login or CAPTCHA pages · an unknown required question · a missing resume · a platform without an automated route · a submit click that did not show confirmation (check the company site before retrying, so nothing is sent twice).</div></div>
    <div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(360px,1fr))">${list}</div>`;
}
function viewJobs(){
  const f = S.jobsFilter || "all";
  const q = (S.jobsQuery || "").toLowerCase();
  const filters = [["all","All"],["queue","Prepared candidates"],["check","Unknown sponsorship"],["below","Below threshold"],["rejected","Rejected by rules"],["duplicate","Duplicates"]];
  let rows = S.jobs.filter(j => (f==="all" || j.bucket===f) && (!q || (j.company+" "+j.title+" "+j.location).toLowerCase().includes(q)));
  const sortBy = S.jobsSort || "score";
  rows = rows.slice().sort((x,y) => sortBy==="score" ? y.score-x.score : sortBy==="posted" ? String(y.posted).localeCompare(String(x.posted)) : x.company.localeCompare(y.company));
  const body = rows.map(j => `<tr data-act="open-job" data-id="${esc(j.id)}" tabindex="0">
    <td data-l="Role"><b>${esc(j.title)}</b> ${demoTag(j)}<div class="small mut">${esc(j.company)} · ${esc(j.location)}</div></td>
    <td data-l="Score"><div style="display:flex;align-items:center;gap:8px"><span class="num" style="width:28px">${esc(j.score)}</span><div class="bar" style="width:110px"><i style="width:${j.score}%"></i></div></div></td>
    <td data-l="Sponsorship">${sponsorBadge(j.sponsorship)}</td>
    <td data-l="Bucket"><span class="badge idle">${esc({queue:"Prepared",check:"Check sponsorship",below:"Below threshold",rejected:"Rejected",duplicate:"Duplicate"}[j.bucket]||j.bucket)}</span></td>
    <td data-l="Why">${j.rejects.length ? `<span class="small" style="color:var(--bad)">${esc(j.rejects.slice(0,2).join("; "))}</span>` : `<span class="small mut">${esc(j.notes && j.notes.location || "")}</span>`}</td>
    <td data-l="Posted" class="small mut" style="white-space:nowrap">${esc(j.posted||"—")}</td></tr>`).join("");
  return `<div class="page-head"><div><h1>Jobs</h1><p>Everything discovered, with the score, sponsorship evidence and the reason anything was filtered out</p></div></div>
    <div class="card"><div class="toolbar" style="justify-content:space-between"><div class="chips">${filters.map(([k,l]) => `<button class="chip ${f===k?"on":""}" data-act="jobs-filter" data-v="${k}">${esc(l)} <span class="num">${k==="all"?S.jobs.length:(S.counts[k]||0)}</span></button>`).join("")}</div>
      <div class="toolbar"><select class="input" style="width:auto" data-jobs-sort aria-label="Sort"><option value="score" ${sortBy==="score"?"selected":""}>Sort: score</option><option value="posted" ${sortBy==="posted"?"selected":""}>Sort: newest</option><option value="company" ${sortBy==="company"?"selected":""}>Sort: company</option></select>
      <input class="input" style="width:200px" placeholder="Filter this list" data-jobs-q value="${esc(S.jobsQuery||"")}" aria-label="Filter jobs"></div></div></div>
    <div class="card" style="padding:0"><div class="table-wrap" style="border:none;border-radius:18px"><table class="resp"><thead><tr><th>Role</th><th>Score</th><th>Sponsorship</th><th>Bucket</th><th>Why</th><th>Posted</th></tr></thead>
    <tbody>${body || `<tr><td colspan="6"><div class="empty"><b>No postings here</b>Run the pipeline or import a posting by URL below.</div></td></tr>`}</tbody></table></div></div>
    <div class="card"><h3>Import a posting by link</h3><div class="sub">Paste the link and the job text. Pages behind a login are not fetched. The posting goes through the same rules.</div>
      <div class="form"><div class="field"><label for="imp-url">Link (https)</label><input class="input" id="imp-url" placeholder="https://…"></div>
      <div class="field"><label for="imp-title">Title</label><input class="input" id="imp-title"></div>
      <div class="field"><label for="imp-company">Company</label><input class="input" id="imp-company"></div>
      <div class="field"><label for="imp-loc">Location</label><input class="input" id="imp-loc" placeholder="Remote - US"></div>
      <div class="field" style="grid-column:1/-1"><label for="imp-desc">Job description</label><textarea class="input" id="imp-desc"></textarea></div></div>
      <div class="toolbar" style="margin-top:12px"><button class="btn primary" data-act="import-url">Import and assess</button></div></div>`;
}
function viewApplications(){
  const mode = S.appMode || "kanban";
  const today = S.digest.date;
  const cols = [
    ["In progress", a => a.status==="submitting"],
    ["Submitted", a => a.status==="submitted"],
    ["Confirmed", a => a.status==="confirmed" && !a.follow_up_due],
    ["Interview", a => ["interview","offer","assessment","replied"].includes(a.status)],
    ["Follow-up due", a => (a.status==="submitted"||a.status==="confirmed") && a.follow_up && a.follow_up<=today],
    ["Rejected", a => a.status==="rejected"],
    ["Needs attention", a => a.status==="needs_attention"||a.status==="failed"]
  ];
  const seg = `<div class="seg" role="group" aria-label="View"><button class="${mode==="kanban"?"on":""}" data-act="app-mode" data-v="kanban">Board</button><button class="${mode==="table"?"on":""}" data-act="app-mode" data-v="table">Table</button></div>`;
  if(mode==="table"){
    const rows = S.applications.map(a => `<tr data-act="open-app" data-id="${esc(a.id)}"><td data-l="Role"><b>${esc(a.title)}</b> ${demoTag(a)}<div class="small mut">${esc(a.company)}</div></td><td data-l="Status">${badge(a.status)}</td><td data-l="Submitted" class="small">${when(a.submitted_at)}</td><td data-l="Confirmation" class="small mut">${esc(a.confirmation||"—")}</td><td data-l="Follow-up" class="small">${esc(a.follow_up||"—")}</td><td data-l="Resume" class="small mut">${esc(a.resume_variant||"base")}</td></tr>`).join("");
    return `<div class="page-head"><div><h1>Applications</h1><p>Status, evidence and follow-ups for everything submitted or waiting</p></div><div class="grow"></div>${seg}</div>
      <div class="card" style="padding:0"><div class="table-wrap" style="border:none;border-radius:18px"><table class="resp"><thead><tr><th>Role</th><th>Status</th><th>Submitted</th><th>Confirmation</th><th>Follow-up</th><th>Resume</th></tr></thead><tbody>${rows || `<tr><td colspan="6"><div class="empty">No applications yet.</div></td></tr>`}</tbody></table></div></div>`;
  }
  const board = cols.map(([name, pred]) => {
    const items = S.applications.filter(pred);
    return `<div class="col"><h5><span>${esc(name)}</span><span class="num">${items.length}</span></h5>${items.map(a => `<div class="kcard" data-act="open-app" data-id="${esc(a.id)}" tabindex="0"><b>${esc(a.title)}</b><div class="small mut">${esc(a.company)}</div><div style="margin-top:8px">${badge(a.status)} ${demoTag(a)}</div>${a.follow_up?`<div class="small faint" style="margin-top:6px">Follow-up ${esc(a.follow_up)}</div>`:""}</div>`).join("") || `<div class="small faint" style="padding:6px">Empty</div>`}</div>`;
  }).join("");
  return `<div class="page-head"><div><h1>Applications</h1><p>Board by status, with confirmation evidence on each card</p></div><div class="grow"></div>${seg}</div>
    <div class="kanban">${board}</div>`;
}
function viewActivity(){
  const rows = S.activity.map(x => `<tr><td class="small mut" style="white-space:nowrap">${when(x.occurred)}</td><td><span class="badge idle">${esc(x.kind)}</span></td><td class="small">${esc(x.company||"")}${x.title?" · "+esc(x.title):""}</td><td class="small mut">${esc(x.actor)}</td><td class="small">${esc(x.detail||"")}</td></tr>`).join("");
  const msgs = S.messages.map(m => `<div class="rowline"><div style="min-width:0"><span class="badge ${m.classification==="rejection"?"bad":m.classification==="other"?"idle":"ok"}">${esc(m.classification)}</span> <b>${esc(m.subject||"(no subject)")}</b><div class="small mut">${esc(m.sender)} · ${esc(m.received)}</div>${m.reason_quote?`<div class="quote small" style="margin-top:6px"><b>Stated by employer:</b> ${esc(m.reason_quote)}</div>`:""}</div>
    <div style="text-align:right"><span class="badge ${m.match_confidence==="High"?"ok":m.match_confidence==="Medium"?"warn":"idle"}">Match: ${esc(m.match_confidence||"none")}</span>${m.job_id?`<div class="small"><a href="#" data-act="open-app" data-id="${esc(m.job_id)}">Open application</a></div>`:""}</div></div>`).join("") || `<div class="empty"><b>No messages imported</b>Paste an email source below. Messages are matched to a company and title, then classified.</div>`;
  return `<div class="page-head"><div><h1>Activity</h1><p>Audit log of every action, plus email matched to applications</p></div></div>
    <div class="grid two"><div class="card"><h3>Email and outcomes</h3><div class="sub">Matching uses company, sender domain and job title. Medium matches need a look.</div>${msgs}
      <div class="field" style="margin-top:12px"><label for="mail-text">Paste message source (.eml text), or an .mbox export</label><textarea class="input" id="mail-text" placeholder="From: …&#10;Subject: …&#10;&#10;body"></textarea></div>
      <div class="toolbar" style="margin-top:8px"><button class="btn primary" data-act="import-mail">Import message</button><input type="file" id="mail-file" accept=".eml,.mbox,text/plain" aria-label="Choose .eml or .mbox file"></div></div>
    <div class="card"><h3>Explain a rejection</h3><div class="sub">Open a rejected application to see the employer's stated reason, or labelled inferences if none was given.</div>
      ${S.applications.filter(a=>a.status==="rejected").map(a => `<div class="rowline"><div><b>${esc(a.company)}</b><div class="small mut">${esc(a.title)}</div></div><button class="btn sm" data-act="open-app" data-id="${esc(a.id)}">Explain</button></div>`).join("") || `<div class="small mut">No rejections recorded.</div>`}</div></div>
    <div class="card"><h3>Audit log</h3><div class="table-wrap" style="margin-top:8px"><table class="resp"><thead><tr><th>Time</th><th>Event</th><th>Application</th><th>By</th><th>Detail</th></tr></thead><tbody>${rows || `<tr><td colspan="5"><div class="empty">No events yet.</div></td></tr>`}</tbody></table></div></div>`;
}
function viewProfile(){
  const p = S.profile, bank = S.answer_bank, qs = S.answer_questions;
  const answerInputs = qs.map(q => {
    const v = bank[q.key] || "";
    const isAuth = q.key==="work_authorization";
    return `<div class="field" style="grid-column:1/-1"><label for="ans-${q.key}">${esc(q.question)} ${!v?'<span class="badge warn" style="margin-left:6px">Needs your answer</span>':""}</label>
      ${isAuth ? `<textarea class="input" id="ans-${q.key}" data-ans="${q.key}" rows="2">${esc(v)}</textarea><span class="hint">Used exactly as written.</span>` : `<input class="input" id="ans-${q.key}" data-ans="${q.key}" value="${esc(v)}">`}</div>`;
  }).join("");
  return `<div class="page-head"><div><h1>Resume & Profile</h1><p>Facts the pipeline may use. It never adds a skill, employer, date or metric that is not here.</p></div></div>
  <div class="grid two">
    <div class="card"><h3>Resume file</h3><div class="sub">PDF or DOCX, up to 5 MB. Stored locally, never committed.</div>
      <div id="drop" tabindex="0" role="button" aria-label="Upload resume" style="border:1.5px dashed color-mix(in srgb,var(--accent2) 55%,var(--line));border-radius:16px;padding:26px;text-align:center;cursor:pointer;background:var(--surface2)">
        <b>Drop your resume here</b><div class="small mut">or click to choose a file</div><input type="file" id="resume-file" accept=".pdf,.docx" hidden></div>
      <div class="small mut" style="margin-top:10px">Current file: <b style="color:var(--text)">${esc(S.resume.name || "none")}</b></div>
      <div class="field" style="margin-top:14px"><label for="base-resume">Base resume text</label><textarea class="input" id="base-resume" style="min-height:230px;font-family:ui-monospace,Menlo,monospace;font-size:12px">${esc(S.base_resume)}</textarea>
        <span class="hint">Optional. Without it, your uploaded file is sent as-is. With it, tailoring only reorders what is here: a line starting “Skills:” and lines starting “- ”.</span></div>
      <div class="toolbar" style="margin-top:10px"><button class="btn primary" data-act="save-resume-text">Save resume text</button></div></div>
    <div class="card"><h3>Profile</h3><div class="sub">Used for form fields and the cover note</div>
      <div class="form">
        <div class="field"><label for="p-name">Full name</label><input class="input" id="p-name" value="${esc(p.name)}"></div>
        <div class="field"><label for="p-email">Email</label><input class="input" id="p-email" value="${esc((p.contact||{}).email||"")}"></div>
        <div class="field"><label for="p-phone">Phone</label><input class="input" id="p-phone" value="${esc((p.contact||{}).phone||"")}"></div>
        <div class="field"><label for="p-head">Headline</label><input class="input" id="p-head" value="${esc(p.headline)}"></div>
        <div class="field" style="grid-column:1/-1"><label for="p-skills">Skills (comma separated)</label><input class="input" id="p-skills" value="${esc((p.skills||[]).join(", "))}"></div>
        <div class="field" style="grid-column:1/-1"><label for="p-locs">Locations you can work in</label><input class="input" id="p-locs" value="${esc((p.locations||[]).join(", "))}"></div>
      </div>
      <div class="toolbar" style="margin-top:12px"><button class="btn primary" data-act="save-profile">Save profile</button></div></div>
  </div>
  <div class="card"><h3>Answers you've given on application forms</h3><div class="sub">Used automatically whenever a form asks the same question. Remove one to be asked again.</div>
    ${(S.learned||[]).map(x => `<div class="rowline"><div style="min-width:0"><b>${esc(x.label)}</b><div class="small mut">${esc(x.answer)}</div></div><button class="btn sm ghost" data-act="forget-answer" data-label="${esc(x.label)}">Remove</button></div>`).join("") || `<div class="small mut">None yet. When an application asks something new, answer it on its Exceptions card.</div>`}</div>
  <div class="card"><h3>Answer bank</h3><div class="sub">Used for every application. Anything empty is flagged as needing your answer. Work authorization is fixed to the text you approved.</div>
    <div class="form">${answerInputs}</div><div class="toolbar" style="margin-top:12px"><button class="btn primary" data-act="save-answers">Save answers</button></div></div>`;
}
function viewAutomation(){
  const a = S.automation, r = S.rules;
  const boards = r.boards;
  const paused = a.paused, emerg = a.emergency;
  const runs = S.runs.map(x => `<tr><td class="small">${when(x.started)}</td><td><span class="badge ${x.status==="ok"?"ok":x.status==="blocked"||x.status==="stopped"?"bad":x.status==="partial"?"warn":"run"}">${esc(x.status)}</span></td><td class="small mut">${esc(x.trigger)}</td><td class="small">${fmt(x.summary.discovered||0)} found · ${fmt(x.summary.prepared||0)} prepared · ${fmt(x.summary.exceptions||0)} exceptions · ${fmt(x.summary.rejected||0)} rejected</td><td class="small" style="color:var(--bad)">${esc(x.error||"")}</td></tr>`).join("");
  const sw = (id, on, label, disabled) => `<div class="rowline"><div><b>${esc(label)}</b></div><button class="switch" role="switch" aria-checked="${on?"true":"false"}" data-act="${id}" aria-label="${esc(label)}" ${disabled?"disabled":""}></button></div>`;
  return `<div class="page-head"><div><h1>Automation</h1><p>Set the rules once. The daily run discovers and prepares; you approve each submit in Ready to submit.</p></div></div>
  <div class="grid two">
    <div class="card"><h3>Status</h3>
      <div class="rowline"><div><span class="dot ${AUTO[a.state][1]}" style="display:inline-block;margin-right:8px"></span><b>${esc(AUTO[a.state][0])}</b><div class="small mut">Daily run at ${esc(a.run_time)} · last run ${a.last_run?when(a.last_run.started):"never"}</div></div>
        <button class="switch" role="switch" aria-checked="${a.on?"true":"false"}" data-act="automation-toggle" aria-label="Automation on or off"></button></div>
      <div class="toolbar" style="margin-top:12px">
        <button class="btn primary" data-act="run-now" ${a.state==="running"||emerg?"disabled":""}>Run now</button>
        <button class="btn" data-act="pause-toggle">${paused?"Resume":"Pause"}</button>
        ${emerg ? `<button class="btn" data-act="emergency-clear">Clear emergency stop</button>` : `<button class="btn danger" data-act="emergency-on">Emergency stop</button>`}
      </div>
      <div class="small mut" style="margin-top:10px">Emergency stop halts discovery and every queued submission. Pause holds new work and keeps prepared applications in place.</div>
      ${runAlert()}
      <div class="rowline"><div><b>Form filler</b><div class="small mut">${a.filler.installed ? "Installed. Applications on Greenhouse and Lever can be submitted from this dashboard." : a.filler.status==="installing" ? "Installing… this takes a few minutes." : "Not installed. Without it, real applications land in Exceptions instead of being submitted."}</div>
        ${a.filler.status==="error" ? `<pre class="diff" style="max-height:120px;white-space:pre-wrap">${esc(a.filler.log)}</pre>` : ""}</div>
        ${a.filler.installed ? '<span class="badge ok">Ready</span>' : `<button class="btn primary sm" data-act="install-filler" ${a.filler.status==="installing"?"disabled":""}>${a.filler.status==="installing"?"Installing…":"Install form filler"}</button>`}</div>
      ${sw("browser-toggle", a.browser_route, "Browser route for Greenhouse and Lever", false)}
      <div class="small mut" style="margin-top:6px">Off: every real posting is prepared as an exception with its packet. On: the backend fills and submits Greenhouse and Lever forms after your click. LinkedIn, Indeed and other sites are never automated.</div>
    </div>
    <div class="card"><h3>Guardrails</h3><div class="sub">These are settings you can change at any time</div>
      <div class="form">
        <div class="field"><label for="r-min">Minimum match score (0–100)</label><input class="input" id="r-min" type="number" min="0" max="100" value="${esc(r.min_score)}"></div>
        <div class="field"><label for="r-cap">Daily cap (1–200)</label><input class="input" id="r-cap" type="number" min="1" max="200" value="${esc(r.daily_cap)}"></div>
        <div class="field"><label for="r-time">Daily run time</label><input class="input" id="r-time" type="time" value="${esc(r.run_time)}"></div>
        <div class="field"><span class="small mut">Sponsorship allowed</span><div class="chips"><label class="chip on"><input type="checkbox" data-spon="Confirmed" checked style="margin-right:6px">Confirmed</label><label class="chip ${r.sponsorship_allowed.includes("Likely")?"on":""}"><input type="checkbox" data-spon="Likely" ${r.sponsorship_allowed.includes("Likely")?"checked":""} style="margin-right:6px">Likely</label><label class="chip ${r.include_unknown_sponsorship?"on":""}"><input type="checkbox" id="r-unknown" ${r.include_unknown_sponsorship?"checked":""} style="margin-right:6px">Also prepare Unknown</label></div>
          <span class="hint">Most postings never mention sponsorship. Unknown ones are prepared only if you tick this.</span></div>
        <div class="field"><label for="r-spons">Employers with past H-1B filings (one per line)</label><textarea class="input" id="r-spons">${esc((r.known_sponsors||[]).join("\n"))}</textarea><span class="hint">A posting from these employers that says nothing about sponsorship counts as Likely, with that evidence shown.</span></div>
        <div class="field"><label for="r-roles">Target roles (one per line)</label><textarea class="input" id="r-roles">${esc((r.target_roles||[]).join("\n"))}</textarea></div>
        <div class="field"><label for="r-locs">Locations (one per line)</label><textarea class="input" id="r-locs">${esc((r.locations||[]).join("\n"))}</textarea></div>
        <div class="field"><label for="r-xco">Excluded companies (one per line)</label><textarea class="input" id="r-xco">${esc((r.excluded_companies||[]).join("\n"))}</textarea></div>
        <div class="field"><label for="r-xkw">Excluded keywords (one per line)</label><textarea class="input" id="r-xkw">${esc((r.excluded_keywords||[]).join("\n"))}</textarea></div>
      </div>
      <div class="toolbar" style="margin-top:12px"><button class="btn primary" data-act="save-rules">Save guardrails</button></div></div>
  </div>
  <div class="card"><h3>Company boards</h3><div class="sub">One company slug per line. Public job-board APIs only. A board that fails is reported and skipped.</div>
    <div class="form">${["greenhouse","lever","ashby","workable","smartrecruiters"].map(p => `<div class="field"><label for="b-${p}">${p}</label><textarea class="input" id="b-${p}" style="min-height:70px">${esc((boards[p]||[]).join("\n"))}</textarea></div>`).join("")}</div>
    <div class="toolbar" style="margin-top:12px"><button class="btn primary" data-act="save-rules">Save boards</button></div></div>
  <div class="card"><h3>Run history</h3><div class="sub">Every discovery and preparation pass</div><div class="table-wrap" style="margin-top:8px"><table class="resp"><thead><tr><th>Started</th><th>Status</th><th>Trigger</th><th>Summary</th><th>Error</th></tr></thead><tbody>${runs || `<tr><td colspan="5"><div class="empty">No runs yet.</div></td></tr>`}</tbody></table></div></div>`;
}
function viewSettings(){
  return `<div class="page-head"><div><h1>Settings</h1><p>Appearance, demo data and safety</p></div></div>
  <div class="grid two">
    <div class="card"><h3>Appearance</h3><div class="sub">Dark is the default</div>
      <div class="rowline"><span>Theme</span><div class="seg"><button class="${theme==="dark"?"on":""}" data-act="theme" data-v="dark">Dark</button><button class="${theme==="light"?"on":""}" data-act="theme" data-v="light">Light</button></div></div></div>
    <div class="card"><h3>Demo data</h3><div class="sub">Fictional companies and postings, badged DEMO. Demo submissions are simulated and send nothing.</div>
      <div class="toolbar"><button class="btn primary" data-act="demo-run">Load demo run</button><button class="btn danger" data-act="demo-clear">Clear demo data</button></div>
      <div class="small mut" style="margin-top:10px">Demo status: ${S.demo_loaded?"loaded":"not loaded"}.</div></div>
  </div>
  <div class="card"><h3>Server</h3><div class="sub">Stop JobPipe from here, for example before an update. Start it again with start-live.bat.</div>
    <button class="btn danger" data-act="shutdown">Stop server</button></div>
  <div class="card"><h3>Safety</h3>
    <div class="small mut">Submissions start only from a Submit click. Login pages, CAPTCHAs, unknown required questions and platforms without an automated route stop only that application. The server listens on 127.0.0.1 only and checks a per-run token on every request. Credentials are read from environment variables, never stored in the database.</div></div>`;
}

// ---------- Drawers
function openDrawer(html){ $("#drawer-body").innerHTML = html; $("#drawer").classList.add("open"); $("#drawer-bg").classList.add("open"); }
function closeDrawer(){ openApp = null; $("#drawer").classList.remove("open"); $("#drawer-bg").classList.remove("open"); }
function breakdownBars(b, labels){
  const max = {skills:30,title:25,seniority:15,location:10,sponsorship:10,recency:10};
  return Object.keys(max).map(k => `<div class="rowline" style="padding:8px 0"><span class="mut" style="width:120px">${esc(labels&&labels[k]||k)}</span><div class="bar" style="flex:1"><i style="width:${((b[k]||0)/max[k]*100).toFixed(0)}%"></i></div><span class="num" style="width:58px;text-align:right">${esc(b[k]||0)}/${max[k]}</span></div>`).join("");
}
function jobDrawer(j){
  const notes = j.notes || {};
  const reasons = j.rejects.length ? `<div class="alert bad"><div><b>Rejected by your rules</b>${j.rejects.map(r => `<span>• ${esc(r)}</span>`).join("<br>")}</div></div>` : "";
  return `<h2>${esc(j.title)}</h2><div class="mut">${esc(j.company)} · ${esc(j.location)} ${demoTag(j)}</div>
    <div class="chips" style="margin-top:10px">${sponsorBadge(j.sponsorship)} <span class="badge idle">Bucket: ${esc(j.bucket)}</span> <span class="badge idle">Posted ${esc(j.posted||"unknown")}</span></div>
    <section>${reasons}</section>
    <section><h6>Score ${esc(j.score)} / 100</h6>${Object.keys(j.breakdown||{}).length ? breakdownBars(j.breakdown, {skills:"Skills match",title:"Title fit",seniority:"Seniority",location:"Location",sponsorship:"Sponsorship",recency:"Recency"}) : `<div class="small mut">No score: the posting was rejected before scoring.</div>`}
      <div class="small mut" style="margin-top:6px">${Object.entries(notes).filter(([k])=>k!=="duplicate").map(([k,v]) => esc(k)+": "+esc(v)).join(" · ")}</div></section>
    <section><h6>Sponsorship evidence</h6><div class="quote small">${esc(j.sponsorship_evidence||"No evidence")}</div></section>
    <section><h6>Skills</h6><div class="small">Matched: ${esc(j.matched||"none")}<br>Posting asks for, not in profile: ${esc(j.missing||"none")}</div></section>
    <section><h6>Posting text</h6><pre class="diff" style="white-space:pre-wrap;max-height:300px">${esc(j.description||"")}</pre></section>
    ${j.url ? `<section class="small mut">Source: ${esc(j.url)}</section>` : ""}`;
}
function appDrawer(a){
  const answers = (a.answers||[]).map(x => `<div class="${x.needs_you?"need":""}"><span class="mut">${esc(x.question)}</span><span>${x.answer?esc(x.answer):'<span class="badge warn">Needs your answer</span>'}</span></div>`).join("");
  const events = (a.events||[]).map(e => `<div><span class="t">${when(e.occurred)} · ${esc(e.actor)}</span><span>${esc(e.kind)} — ${esc(e.detail||"")}</span></div>`).join("");
  const attempts = (a.attempt_log||[]).map(t => `<div class="rowline small"><span>Attempt ${esc(t.attempt)} · ${esc(t.state)}</span><span class="mut">${esc(t.reason||t.confirmation||"")}</span></div>`).join("") || `<div class="small mut">No submission attempts yet.</div>`;
  const sub = a.status==="prepared" || a.status==="needs_attention" || a.status==="failed";
  const paused = S.automation.paused || S.automation.emergency;
  let rejection = "";
  if(a.rejection){
    rejection = a.rejection.stated
      ? `<div class="quote"><b>Stated by employer</b><div style="margin-top:6px">“${esc(a.rejection.stated)}”</div></div>`
      : `<div class="alert" style="margin-bottom:8px"><div><b>The employer did not state a reason.</b><span>The items below are inferences from the posting and your application, not facts.</span></div></div>` +
        a.rejection.inferences.map(i => `<div class="inference"><b>Inference</b> · confidence <span class="badge ${i.confidence==="Medium"?"warn":"idle"}">${esc(i.confidence)}</span><div style="margin-top:6px">${esc(i.factor)}</div><div class="small mut" style="margin-top:4px">Basis: ${esc(i.basis)}</div></div>`).join("");
  }
  const outcomeBtns = (a.status==="submitted"||a.status==="confirmed") ? `<section><h6>Record an outcome (if it came in another channel)</h6><div class="toolbar">${["replied","interview","assessment","offer","rejected","no_response"].map(o => `<button class="btn sm" data-act="outcome" data-id="${esc(a.id)}" data-v="${o}">${esc(STATUS[o]?STATUS[o][0]:o)}</button>`).join("")}</div></section>` : "";
  return `<h2>${esc(a.title)}</h2><div class="mut">${esc(a.company)} · ${esc(a.location||"")} ${demoTag(a)}</div>
    <div class="chips" style="margin-top:10px">${badge(a.status)} ${sponsorBadge(a.sponsorship)} <span class="badge idle">Score ${esc(a.score)}</span> <span class="badge idle">Route ${esc(a.route||"manual")}</span></div>
    <section data-progress="${esc(a.id)}">${a.step || a.status!=="prepared" ? `<h6>Progress</h6><div class="stepper" data-live-step="${esc(a.id)}" data-full="1">${stepper(a, true)}</div>` : ""}
      ${a.blocker ? `<div class="alert bad" style="margin-top:8px"><div><b>${a.status==="failed"?"Failed":"Needs your attention"}</b><span>${esc(a.blocker)}</span></div></div>` : ""}
      ${a.final_url ? `<div class="small mut" style="margin-top:6px">Final page: ${esc(a.final_url)}</div>` : ""}</section>
    <section><h6>Actions</h6><div class="toolbar">
      ${sub && a.status!=="prepared" ? `<button class="btn primary" data-act="submit-one" data-id="${esc(a.id)}" ${paused?"disabled":""}>Retry</button>` : ""}
      ${a.status==="prepared" ? `<button class="btn primary" data-act="submit-one" data-id="${esc(a.id)}" ${paused?"disabled":""}>Submit</button>` : ""}
      ${sub ? `<button class="btn ghost" data-act="skip" data-id="${esc(a.id)}">Skip</button>` : ""}
      ${a.url ? `<a class="btn sm ghost" href="${esc(a.url)}" target="_blank" rel="noopener noreferrer">Open posting</a>` : ""}
      ${paused && sub ? `<span class="small" style="color:var(--warn)">${S.automation.emergency?"Emergency stop is on.":"Automation is paused."}</span>` : ""}</div></section>
    ${a.confirmation ? `<section><h6>Confirmation evidence</h6><div class="quote small"><b>${esc(a.confirmation)}</b><div class="mut" style="margin-top:4px">Submitted ${when(a.submitted_at)} · resume ${esc(a.resume_variant||"base")} · final page ${esc(a.final_url||"—")}</div></div>${a.screenshot ? `<img alt="Screenshot of the confirmation page" src="/files/${esc(a.screenshot.split("/").pop())}?t=${esc(TOKEN)}" style="width:100%;border-radius:12px;margin-top:8px;border:1px solid var(--line)">` : `<div class="small mut" style="margin-top:6px">No screenshot: this is a demo run.</div>`}</section>` : ""}
    ${rejection ? `<section><h6>Why it was rejected</h6>${rejection}</section>` : ""}
    <section><h6>Cover note (editable until submitted)</h6>${sub ? `<textarea class="input" id="cover-edit" rows="7">${esc(a.cover)}</textarea><div class="toolbar" style="margin-top:8px"><button class="btn sm" data-act="save-cover" data-id="${esc(a.id)}">Save note</button></div>` : `<pre class="diff" style="white-space:pre-wrap;max-height:180px">${esc(a.cover)}</pre>`}</section>
    <section><h6>Answers that will be submitted</h6><div class="answers">${answers || '<div class="small mut">No answers prepared.</div>'}</div></section>
    <section><h6>Resume: ${esc(a.resume_variant||"base")}</h6><div class="small mut" style="margin-bottom:6px">Differences from your base resume (only reordering, no added facts)</div><pre class="diff">${esc(a.diff||"No differences: the base resume was used as written.")}</pre></section>
    <section><h6>Match</h6><div class="small">Matched: ${esc(a.matched||"none")}<br>Not in your profile: ${esc(a.missing||"none")}</div>${breakdownBars(a.breakdown||{}, {skills:"Skills match",title:"Title fit",seniority:"Seniority",location:"Location",sponsorship:"Sponsorship",recency:"Recency"})}</section>
    <section><h6>Submission attempts</h6>${attempts}</section>
    ${outcomeBtns}
    <section><h6>Timeline</h6><div class="timeline">${events || '<div class="small mut">No events.</div>'}</div></section>
    ${(a.messages||[]).length ? `<section><h6>Email</h6>${a.messages.map(m => `<div class="rowline small"><span>${esc(m.classification)} · ${esc(m.subject)}</span><span class="badge idle">${esc(m.match_confidence)}</span></div>`).join("")}</section>` : ""}`;
}
function refreshDrawerProgress(){
  const app = S.applications.find(x => x.id===openApp); if(!app) return;
  const el = $(`[data-progress="${CSS.escape(openApp)}"] [data-live-step]`, $("#drawer-body"));
  if(el) el.innerHTML = stepper(app, true);
}
function openAppById(id){
  const a = S.applications.find(x => x.id===id);
  if(!a){ toast("That application is not in the list yet.", "bad"); return; }
  openApp = id; openDrawer(appDrawer(a));
}

// ---------- Actions
async function submitIds(ids, label){
  if(!ids.length){ toast("Nothing to submit.", "info"); return; }
  const r = await api("submit", {job_ids: ids});
  if(r.status !== 200){ toast(r.data.error || "Submit failed.", "bad"); return; }
  const ok = r.data.results.filter(x => x.accepted).length, refused = r.data.results.filter(x => !x.accepted);
  toast(`${label}: ${ok} queued${refused.length ? `, ${refused.length} held: ${refused[0].reason}` : ""}`, refused.length && !ok ? "bad" : "ok");
  load(true);
}
const ACT = {
  "run-now": async () => {
    const before = S.runs[0] ? S.runs[0].id : 0;
    const r = await api("run_now");
    if(r.data.error){ toast(r.data.error, "bad"); if(/boards/.test(r.data.error)) go("automation"); return; }
    watchRun = before; toast("Run started: reading the company boards and each job's form. This can take a few minutes.", "info"); load(true);
  },
  "answer-qs": async el => {
    const box = document.querySelector(`[data-qform="${CSS.escape(el.dataset.id)}"]`);
    const answers = {}; box.querySelectorAll("[data-q]").forEach(f => { if(f.value.trim()) answers[f.dataset.q] = f.value.trim(); });
    const r = await api("answer_questions", {answers});
    toast(r.data.error || `Saved ${r.data.saved} answer(s). Rechecking ${r.data.rechecking} blocked application(s)…`, r.data.error ? "bad" : "ok");
    lastSig = ""; load(true);
  },
  "forget-answer": async el => { await api("forget_answer", {label: el.dataset.label}); toast("Answer removed.", "info"); lastSig = ""; load(true); },
  "shutdown": async () => { const ok = await confirmBox("Stop the server?", "JobPipe stops until you double-click start-live.bat again.", "Stop server"); if(ok){ await api("shutdown"); toast("Server stopping.", "info"); } },
  "install-filler": async () => { const r = await api("install_filler"); toast(r.data.error || "Installing the form filler. This takes a few minutes.", r.data.error ? "bad" : "info"); load(true); },
  "test-fill": async el => { const r = await api("test_fill", {job_id: el.dataset.id}); toast(r.data.error || "Test fill started in a browser window. Nothing will be submitted.", r.data.error ? "bad" : "info"); load(true); },
  "toggle-theme": () => setTheme(theme === "dark" ? "light" : "dark"),
  "theme": el => setTheme(el.dataset.v),
  "go-ready": () => go("ready"),
  "go-automation": () => go("automation"),
  "close-drawer": () => closeDrawer(),
  "open-app": el => openAppById(el.dataset.id),
  "open-job": el => { const j = S.jobs.find(x => x.id===el.dataset.id); if(j) openDrawer(jobDrawer(j)); },
  "jobs-filter": el => { S.jobsFilter = el.dataset.v; render(); },
  "app-mode": el => { S.appMode = el.dataset.v; render(); },
  "submit-one": async el => { await submitIds([el.dataset.id], "Submit"); },
  "submit-selected": async () => { const ids = $$("[data-sel]:checked").map(x => x.dataset.sel); await submitIds(ids, "Submit selected"); },
  "submit-all": async () => {
    const ids = S.ready.map(x => x.id);
    const ok = await confirmBox("Submit all ready applications?", `This submits ${ids.length} prepared application${ids.length===1?"":"s"} on their company sites, one at a time. Daily cap is ${S.rules.daily_cap}. Blocked ones stop only themselves.`, "Submit all");
    if(ok) await submitIds(ids, "Submit all ready");
  },
  "skip": async el => { const r = await api("skip", {job_id: el.dataset.id}); toast(r.data.error || "Skipped.", r.data.error ? "bad" : "info"); closeDrawer(); load(true); },
  "save-cover": async el => { const r = await api("edit_cover", {job_id: el.dataset.id, cover: $("#cover-edit").value}); toast(r.data.error || "Note saved.", r.data.error?"bad":"ok"); load(true); },
  "outcome": async el => { const r = await api("outcome", {job_id: el.dataset.id, outcome: el.dataset.v}); toast(r.data.error || "Outcome recorded.", r.data.error?"bad":"ok"); load(true); },
  "import-url": async () => {
    const body = {url:$("#imp-url").value, title:$("#imp-title").value, company:$("#imp-company").value, location:$("#imp-loc").value, description:$("#imp-desc").value};
    const r = await api("import_url", body);
    toast(r.data.error || `Assessed: ${r.data.report.queued||r.data.report.prepared} prepared, ${r.data.report.rejected} rejected`, r.data.error?"bad":"ok"); load(true);
  },
  "import-mail": async () => {
    const f = $("#mail-file").files[0];
    let text = $("#mail-text").value;
    if(f){ const buf = await f.arrayBuffer(); const bytes = new Uint8Array(buf); text = Array.from(bytes, b => String.fromCharCode(b)).join(""); }
    const r = await api("import_mail", {text});
    toast(r.data.error || `Processed ${r.data.processed} message(s)`, r.data.error?"bad":"ok"); load(true);
  },
  "save-resume-text": async () => { const r = await api("base_resume", {text: $("#base-resume").value}); toast(r.data.error || "Resume text saved.", r.data.error?"bad":"ok"); },
  "save-profile": async () => {
    const profile = {name:$("#p-name").value, headline:$("#p-head").value, skills:$("#p-skills").value.split(",").map(s=>s.trim()).filter(Boolean),
      locations:$("#p-locs").value.split(",").map(s=>s.trim()).filter(Boolean), contact:{email:$("#p-email").value, phone:$("#p-phone").value}, projects:[]};
    const r = await api("profile", {profile}); toast(r.data.error || "Profile saved.", r.data.error?"bad":"ok"); load(true);
  },
  "save-answers": async () => {
    const bank = {}; $$("[data-ans]").forEach(el => bank[el.dataset.ans] = el.value);
    const r = await api("answers", {bank}); toast(r.data.error || "Answers saved.", r.data.error?"bad":"ok"); load(true);
  },
  "save-rules": async () => {
    const lines = id => $("#"+id).value.split("\n").map(s => s.trim()).filter(Boolean);
    const sponsorship = $$("[data-spon]:checked").map(x => x.dataset.spon);
    const rules = {min_score:Number($("#r-min").value), daily_cap:Number($("#r-cap").value), run_time:$("#r-time").value,
      sponsorship_allowed: sponsorship.length ? sponsorship : ["Confirmed"], target_roles:lines("r-roles"), locations:lines("r-locs"),
      excluded_companies:lines("r-xco"), excluded_keywords:lines("r-xkw"), known_sponsors:lines("r-spons"), include_unknown_sponsorship: $("#r-unknown").checked,
      boards:{greenhouse:lines("b-greenhouse"), lever:lines("b-lever"), ashby:lines("b-ashby"), workable:lines("b-workable"), smartrecruiters:lines("b-smartrecruiters")}};
    const r = await api("rules", {rules}); toast(r.data.error || "Guardrails saved.", r.data.error?"bad":"ok"); load(true);
  },
  "automation-toggle": async () => { const r = await api("automation", {on: !S.automation.on}); toast(r.data.error || (!S.automation.on ? "Automation on: daily run is scheduled." : "Automation off."), r.data.error?"bad":"info"); load(true); },
  "pause-toggle": async () => { const r = await api("pause", {paused: !S.automation.paused}); toast(S.automation.paused ? "Resumed." : "Paused. Prepared applications stay in place.", "info"); load(true); },
  "emergency-on": async () => { const ok = await confirmBox("Emergency stop?", "This halts discovery and every queued submission now. Prepared applications stay in place. You can clear the stop from Automation.", "Stop everything"); if(ok){ await api("emergency", {stop:true}); toast("Emergency stop is on.", "bad"); load(true);} },
  "emergency-clear": async () => { await api("emergency", {stop:false}); toast("Emergency stop cleared. Automation is still paused until you resume.", "info"); load(true); },
  "browser-toggle": async () => { const r = await api("browser_route", {on: !S.automation.browser_route}); toast(r.data.error || "Browser route updated.", r.data.error?"bad":"info"); load(true); },
  "demo-run": async () => { const r = await api("demo_run"); toast(r.data.error || "Demo run loaded (fictional postings).", r.data.error?"bad":"ok"); load(true); },
  "demo-clear": async () => { const ok = await confirmBox("Clear demo data?", "Removes every DEMO posting, application and message. Your real data is untouched.", "Clear demo"); if(ok){ const r = await api("demo_clear"); toast(`Removed ${r.data.removed} demo postings.`, "info"); load(true);} }
};
document.addEventListener("click", async e => {
  const el = e.target.closest("[data-act]");
  if(!el || el.disabled) return;
  if(el.tagName === "A" && el.getAttribute("href") === "#" ) e.preventDefault();
  const fn = ACT[el.dataset.act];
  if(fn){ e.preventDefault(); try{ await fn(el); }catch(err){ toast("Something went wrong: "+err.message, "bad"); } }
});
document.addEventListener("keydown", e => {
  if(e.key === "Escape" && openApp !== null) closeDrawer();
  if(e.key === "Escape") closeDrawer();
  if(e.key === "/" && !/INPUT|TEXTAREA/.test(document.activeElement.tagName)){ e.preventDefault(); $("#gsearch").focus(); }
  if((e.key === "Enter" || e.key === " ") && e.target.matches && e.target.matches("tr[data-act], .kcard[data-act]")){ e.preventDefault(); e.target.click(); }
});
document.addEventListener("change", e => {
  if(e.target.matches("[data-sel]")) { const n = $$("[data-sel]:checked").length; const sn = $("#sel-n"); if(sn) sn.textContent = n; const b = document.querySelector("[data-act=submit-selected]"); if(b) b.disabled = !n || S.automation.paused || S.automation.emergency; }
  if(e.target.matches("[data-jobs-sort]")) { S.jobsSort = e.target.value; render(); }
  if(e.target.matches("[data-jobs-q]")) { S.jobsQuery = e.target.value; render(); }
});
document.addEventListener("input", e => { if(e.target.id === "gsearch"){ const v = e.target.value.trim(); if(v){ S.jobsQuery = v; S.jobsFilter = "all"; go("jobs"); } } });
document.addEventListener("change", e => {
  if(e.target.id === "resume-file" && e.target.files[0]) uploadResume(e.target.files[0]);
});
document.addEventListener("click", e => { if(e.target.closest("#drop")) $("#resume-file") && $("#resume-file").click(); });
document.addEventListener("dragover", e => { if(e.target.closest && e.target.closest("#drop")) e.preventDefault(); });
document.addEventListener("drop", e => { const d = e.target.closest && e.target.closest("#drop"); if(d){ e.preventDefault(); const f = e.dataTransfer.files[0]; if(f) uploadResume(f); } });
async function uploadResume(file){
  if(file.size > 5*1024*1024){ toast("The resume must be 5 MB or smaller.", "bad"); return; }
  const bytes = new Uint8Array(await file.arrayBuffer());
  let bin = ""; for(let i=0;i<bytes.length;i++) bin += String.fromCharCode(bytes[i]);
  const r = await fetch("/api/resume", {method:"POST", headers:{"content-type":"application/json","x-dashboard-token":TOKEN}, body:JSON.stringify({filename:file.name, content_b64:btoa(bin)})});
  const d = await r.json();
  toast(r.status===200 ? "Resume saved: "+d.name : (d.error || "Upload failed."), r.status===200?"ok":"bad");
  load(true);
}
window.addEventListener("hashchange", () => { view = (location.hash.slice(1) || "overview"); if(!NAV.some(n => n[0]===view)) view = "overview"; lastSig = ""; closeDrawer(); load(true); });
try{ const t = localStorage.getItem("jp-theme"); if(t) setTheme(t); }catch(e){}
view = (location.hash.slice(1) || "overview");
load(true);
})();
</script>
</body>
</html>
"""
