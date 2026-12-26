"""The review desk: one page, no external assets, served from localhost.

Palette: paper, ink and rules. The only saturated colour is the submit gate, the one
irreversible action. Figures use tabular numerals so columns line up.
"""

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'">
<title>Job pipeline · review desk</title>
<style>
:root{
  --paper:#EEF1F4; --surface:#FFFFFF; --ink:#0F1E2E; --muted:#5B6B7D; --rule:#D3DAE3;
  --gate:#E0581B; --ok:#2F7D6B; --warn:#8A5A12; --bad:#A8362A; --info:#2C5282;
  --serif: "Iowan Old Style", "Palatino Linotype", Georgia, serif;
  --sans: ui-sans-serif, "Avenir Next", "Segoe UI", system-ui, sans-serif;
}
*{box-sizing:border-box}
html,body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.5 var(--sans)}
body{min-height:100vh}
:focus-visible{outline:2px solid var(--info);outline-offset:2px}
.wrap{max-width:1120px;margin:0 auto;padding:28px 24px 64px}
.mast{display:flex;justify-content:space-between;align-items:flex-end;gap:24px;
  padding-bottom:18px;border-bottom:2px solid var(--ink)}
.mast h1{font:600 34px/1 var(--serif);margin:0;letter-spacing:-.01em}
.mast p{margin:6px 0 0;color:var(--muted)}
.meter{text-align:right;font-variant-numeric:tabular-nums;color:var(--muted);font-size:14px}
.meter b{color:var(--ink);font-weight:600}
.ledger{display:grid;grid-template-columns:repeat(6,1fr);border-bottom:1px solid var(--rule)}
.ledger div{padding:18px 16px 16px;border-right:1px solid var(--rule)}
.ledger div:last-child{border-right:0}
.ledger b{display:block;font:600 40px/1 var(--serif);font-variant-numeric:tabular-nums}
.ledger span{color:var(--muted);font-size:13px}
.bars{display:grid;grid-template-columns:1.25fr 1fr;gap:0;border-bottom:1px solid var(--rule)}
.panel{padding:22px 24px}
.panel + .panel{border-left:1px solid var(--rule)}
.panel h2{font:600 19px/1.2 var(--serif);margin:0 0 4px}
.panel .note{margin:0 0 16px;color:var(--muted);font-size:14px}
svg text{font:13px var(--sans);fill:var(--ink)}
.drop{display:block;border:1.5px dashed #9AA8B8;padding:22px;text-align:center;cursor:pointer;
  background:var(--surface);transition:border-color .15s}
.drop:hover,.drop.over{border-color:var(--ink)}
.drop input{display:none}
.drop strong{display:block;font-weight:600}
.drop small{color:var(--muted)}
.fields{display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px 12px;margin-top:14px;align-items:end}
.fields label{font-size:13px;color:var(--muted);display:flex;flex-direction:column;gap:4px}
input[type=text],input[type=email],input[type=tel],textarea{
  font:inherit;color:var(--ink);background:var(--surface);border:1px solid #B7C2D0;
  border-radius:2px;padding:8px 10px;width:100%}
textarea{min-height:170px;resize:vertical;line-height:1.55}
.tabs{display:flex;gap:4px;margin:28px 0 0;border-bottom:1px solid var(--rule)}
.tab{font:inherit;color:var(--muted);background:none;border:0;padding:10px 14px;cursor:pointer;
  border-bottom:2px solid transparent;margin-bottom:-1px}
.tab[aria-selected=true]{color:var(--ink);border-bottom-color:var(--ink);font-weight:600}
.tab span{font-variant-numeric:tabular-nums;color:var(--muted);margin-left:4px}
.rows{background:var(--surface);border:1px solid var(--rule);border-top:0}
.row{display:grid;grid-template-columns:minmax(0,1fr) 150px 260px;gap:18px;padding:16px 20px;
  border-top:1px solid var(--rule);align-items:center}
.row:first-child{border-top:0}
.row h3{font:600 17px/1.3 var(--serif);margin:0}
.row .co{color:var(--muted);font-size:14px}
.gaps{font-size:13px;color:var(--warn);margin-top:4px}
.gaps.none{color:var(--muted)}
.score{display:flex;align-items:center;gap:10px;font-variant-numeric:tabular-nums}
.score .track{flex:1;height:6px;background:#E3E8EE;border-radius:1px;overflow:hidden}
.score .fill{height:100%;background:var(--ink)}
.status{font-size:13px;font-weight:600;display:inline-flex;align-items:center;gap:6px}
.status::before{content:"";width:8px;height:8px;border-radius:50%;background:currentColor}
.s-queued{color:var(--muted)} .s-approved{color:var(--warn)}
.s-applied,.s-acknowledged,.s-replied,.s-interview,.s-offer{color:var(--ok)}
.s-rejected,.s-submit_failed{color:var(--bad)} .s-skipped,.s-no_response{color:var(--muted)}
.actions{display:flex;flex-wrap:nowrap;gap:8px;justify-content:flex-end;align-items:center}
button{font:inherit;cursor:pointer;border-radius:2px;padding:7px 12px;border:1px solid #B7C2D0;
  background:var(--surface);color:var(--ink)}
button:hover:not(:disabled){border-color:var(--ink)}
button:disabled{opacity:.45;cursor:not-allowed}
button.primary{background:var(--ink);border-color:var(--ink);color:#fff}
button.gate{background:var(--gate);border-color:var(--gate);color:#fff;font-weight:600}
button.quiet{border-color:transparent;background:none;color:var(--muted);padding-left:4px}
.detail{grid-column:1/-1;display:none;padding:4px 0 2px}
.row.open + .detail{display:block}
.detail .cols{display:grid;grid-template-columns:1.4fr 1fr;gap:18px}
.detail h4{margin:0 0 6px;font:600 14px var(--sans);color:var(--muted)}
.history{list-style:none;margin:0;padding:0;font-size:13px;color:var(--muted)}
.history li{padding:6px 0;border-top:1px solid var(--rule)}
.history b{color:var(--ink);font-weight:600}
.empty{padding:28px 20px;color:var(--muted);background:var(--surface);border:1px solid var(--rule);border-top:0}
.alert{margin:14px 0 0;padding:10px 14px;border-left:3px solid var(--bad);background:var(--surface);color:var(--bad);display:none}
.alert.show{display:block}
dialog{border:0;padding:0;width:min(640px,92vw);background:var(--surface);color:var(--ink);box-shadow:0 0 0 1px var(--rule)}
dialog::backdrop{background:rgba(15,30,46,.45)}
.gate-head{padding:20px 24px 0}
.gate-head h2{font:600 22px/1.2 var(--serif);margin:0 0 6px}
.gate-head p{margin:0;color:var(--muted)}
.gate-body{padding:16px 24px}
.gate-body pre{white-space:pre-wrap;background:var(--paper);padding:12px 14px;margin:0;
  max-height:260px;overflow:auto;font:14px/1.55 var(--sans)}
.gate-foot{display:flex;justify-content:space-between;align-items:center;gap:12px;
  padding:16px 24px;border-top:1px solid var(--rule)}
.gate-foot label{display:flex;gap:8px;align-items:center;font-size:14px}
.toasts{position:fixed;right:20px;bottom:20px;display:flex;flex-direction:column;gap:8px;z-index:9}
.toast{background:var(--ink);color:#fff;padding:10px 14px;border-radius:2px;min-width:240px;max-width:380px}
.toast.bad{background:var(--bad)}
@media (max-width:900px){
  .ledger{grid-template-columns:repeat(3,1fr)}
  .ledger div:nth-child(3){border-right:0}
  .bars{grid-template-columns:1fr}
  .panel + .panel{border-left:0;border-top:1px solid var(--rule)}
  .row{grid-template-columns:1fr}
  .actions{justify-content:flex-start}
  .detail .cols{grid-template-columns:1fr}
}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
</style>
</head>
<body>
<div class="wrap">
  <header class="mast">
    <div>
      <h1>Job pipeline</h1>
      <p>Read each draft. Approve it. Submit it yourself, or with one confirmed click.</p>
    </div>
    <div class="meter" id="meter"></div>
  </header>

  <section class="ledger" aria-label="Totals" id="ledger"></section>

  <div class="bars">
    <section class="panel" aria-labelledby="funnel-h">
      <h2 id="funnel-h">Where applications stand</h2>
      <p class="note">Each bar counts every application that reached that stage or a later one.</p>
      <svg id="funnel" viewBox="0 0 560 230" role="img" aria-label="Application funnel"></svg>
    </section>
    <section class="panel" aria-labelledby="resume-h">
      <h2 id="resume-h">Resume and contact</h2>
      <p class="note" id="resume-note">Upload a PDF or Word file. It is stored on this computer only.</p>
      <label class="drop" id="drop">
        <input type="file" id="file" accept=".pdf,.docx">
        <strong>Drop your resume here, or click to choose</strong>
        <small>PDF or DOCX, up to 5 MB</small>
      </label>
      <form id="contact" class="fields" autocomplete="on">
        <label>Full name<input type="text" name="name" autocomplete="name"></label>
        <label>Email<input type="email" name="email" autocomplete="email"></label>
        <label>Phone<input type="tel" name="phone" autocomplete="tel"></label>
        <div style="grid-column:1/-1;display:flex;justify-content:flex-end;margin-top:4px"><button type="submit" class="primary">Save details</button></div>
      </form>
    </section>
  </div>

  <nav class="tabs" role="tablist" id="tabs"></nav>
  <div class="alert" id="alert" role="alert"></div>
  <section class="rows" id="rows" role="tabpanel"></section>
</div>

<dialog id="gate" aria-labelledby="gate-title">
  <div class="gate-head">
    <h2 id="gate-title">Submit this application?</h2>
    <p id="gate-sub"></p>
  </div>
  <div class="gate-body"><pre id="gate-draft"></pre></div>
  <div class="gate-foot">
    <label><input type="checkbox" id="gate-check"> I have read this draft and it is correct</label>
    <div class="actions">
      <button type="button" id="gate-cancel">Cancel</button>
      <button type="button" class="gate" id="gate-go" disabled>Submit now</button>
    </div>
  </div>
</dialog>
<div class="toasts" id="toasts" aria-live="polite"></div>

<script>
const TOKEN = __TOKEN__;
const STAGES = [
  ["applied", "Applied", ["applied","acknowledged","replied","interview","offer","rejected","no_response"]],
  ["acknowledged", "Acknowledged", ["acknowledged","replied","interview","offer"]],
  ["replied", "Replied", ["replied","interview","offer"]],
  ["interview", "Interview", ["interview","offer"]],
  ["offer", "Offer", ["offer"]],
];
const TABS = [
  ["review", "Review", ["queued"]],
  ["ready", "Ready to submit", ["approved"]],
  ["submitted", "Submitted", ["applied","acknowledged","replied","interview","offer","rejected","no_response"]],
  ["other", "Failed or skipped", ["submit_failed","skipped"]],
];
const COLORS = {queued:"#8FA0B3", approved:"#8A5A12", applied:"#2F7D6B", acknowledged:"#3E8F7F",
  replied:"#2C5282", interview:"#1F6F4A", offer:"#0E5B3A", rejected:"#A8362A",
  submit_failed:"#7A2219", skipped:"#B9C3CF", no_response:"#B9C3CF"};
let state = {data: null, tab: "review", open: new Set(), current: null};

const $ = (id) => document.getElementById(id);
function h(tag, props = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null && v !== false) node.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined) node.append(kid);
  return node;
}
function svg(tag, attrs = {}) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  return node;
}
function toast(message, bad = false) {
  const t = h("div", {class: "toast" + (bad ? " bad" : ""), text: message});
  $("toasts").append(t);
  setTimeout(() => t.remove(), 4200);
}
function showAlert(message) {
  const a = $("alert");
  a.textContent = message;
  a.classList.toggle("show", !!message);
}
async function api(path, body, method) {
  const res = await fetch(path, {
    method: method || (body ? "POST" : "GET"),
    headers: {"content-type": "application/json", "x-dashboard-token": TOKEN},
    body: body ? JSON.stringify(body) : undefined,
  });
  let data = {};
  try { data = await res.json(); } catch (_) {}
  return {ok: res.ok, status: res.status, data};
}
async function refresh() {
  const r = await api("/api/applications");
  if (!r.ok) { showAlert("Could not load applications: " + (r.data.error || r.status)); return; }
  state.data = r.data;
  renderAll();
}
function apps() { return state.data ? state.data.applications : []; }
function countIn(statuses) { return apps().filter((a) => statuses.includes(a.status)).length; }

function renderMeter() {
  const d = state.data;
  $("meter").replaceChildren(
    h("div", {}, "Submitter ", h("b", {text: d.submitter})),
    h("div", {}, "Automated today ", h("b", {text: d.auto_today + " of " + d.auto_limit})),
  );
}
function renderLedger() {
  const cells = [
    ["Waiting for review", countIn(["queued"])],
    ["Approved", countIn(["approved"])],
    ["Submitted", countIn(["applied","acknowledged","replied","interview","offer"])],
    ["Replies", countIn(["acknowledged","replied","interview","offer"])],
    ["Interviews", countIn(["interview","offer"])],
    ["Needs attention", countIn(["submit_failed","rejected"])],
  ];
  $("ledger").replaceChildren(...cells.map(([label, n]) => h("div", {}, h("b", {text: String(n)}), h("span", {text: label}))));
}
function renderFunnel() {
  const svgNode = $("funnel");
  svgNode.replaceChildren();
  const base = Math.max(1, countIn(STAGES[0][2]));
  const rowH = 44, left = 130, width = 400;
  STAGES.forEach(([key, label, members], i) => {
    const n = countIn(members);
    const y = i * rowH + 8;
    const w = Math.max(2, (n / base) * width);
    svgNode.append(svg("text", {x: 0, y: y + 22}));
    const t = svgNode.lastChild;
    t.textContent = label;
    const bar = svg("rect", {x: left, y, width: w, height: 26, fill: i === 0 ? "#8FA0B3" : "#0F1E2E", rx: 0});
    svgNode.append(bar);
    const num = svg("text", {x: left + width + 12, y: y + 18});
    num.textContent = String(n);
    num.style.fontWeight = "600";
    svgNode.append(num);
  });
  svgNode.setAttribute("viewBox", "0 0 560 " + (STAGES.length * 44 + 16));
}
function renderDonut(parent) {
  const counts = {};
  for (const a of apps()) counts[a.status] = (counts[a.status] || 0) + 1;
  const total = apps().length || 1;
  const r = 56, c = 2 * Math.PI * r;
  const ring = svg("svg", {viewBox: "0 0 160 160", width: 160, height: 160, role: "img", "aria-label": "Status breakdown"});
  let offset = 0;
  ring.append(svg("circle", {cx: 80, cy: 80, r, fill: "none", stroke: "#E3E8EE", "stroke-width": 18}));
  for (const [status, n] of Object.entries(counts)) {
    const len = (n / total) * c;
    const seg = svg("circle", {cx: 80, cy: 80, r, fill: "none", stroke: COLORS[status] || "#999",
      "stroke-width": 18, "stroke-dasharray": `${len} ${c - len}`, "stroke-dashoffset": -offset,
      transform: "rotate(-90 80 80)"});
    ring.append(seg);
    offset += len;
  }
  const legend = h("ul", {class: "history", style: "flex:1"},
    Object.entries(counts).map(([s, n]) => h("li", {style: "display:flex;gap:8px;align-items:center"},
      h("span", {style: `width:10px;height:10px;background:${COLORS[s] || "#999"};display:inline-block`}),
      h("span", {text: s.replace("_", " ")}), h("b", {style: "margin-left:auto", text: String(n)}))));
  parent.replaceChildren(ring, legend);
}
function renderTabs() {
  $("tabs").replaceChildren(...TABS.map(([key, label, members]) => {
    const b = h("button", {class: "tab", role: "tab", "aria-selected": state.tab === key ? "true" : "false",
      onclick: () => { state.tab = key; renderTabs(); renderRows(); }}, label,
      h("span", {text: String(countIn(members))}));
    return b;
  }));
}
function rowFor(app) {
  const open = state.open.has(app.id);
  const score = Math.min(30, app.score || 0);
  const gaps = app.missing ? app.missing.split(", ").filter(Boolean) : [];
  const info = h("div", {},
    h("h3", {text: app.title}),
    h("div", {class: "co", text: app.company + " · " + app.location}),
    h("div", {class: "gaps" + (gaps.length ? "" : " none"),
      text: gaps.length ? "Skills to prepare for: " + gaps.join(", ") : "No skill gaps found"}));
  const scoreCell = h("div", {class: "score", title: "Match score " + app.score},
    h("div", {class: "track"}, h("div", {class: "fill", style: `width:${(score / 30) * 100}%`})),
    h("span", {text: String(app.score)}));
  const statusCell = h("div", {class: "status s-" + app.status, text: app.status.replace("_", " ")});
  const actions = h("div", {class: "actions"}, actionButtons(app, open));
  const rowEl = h("div", {class: "row" + (open ? " open" : "")}, info, h("div", {}, scoreCell, h("div", {style: "margin-top:8px"}, statusCell)), actions);
  return [rowEl, detailFor(app)];
}
function actionButtons(app, open) {
  const buttons = [h("button", {class: "quiet", "aria-expanded": open ? "true" : "false",
    onclick: () => { open ? state.open.delete(app.id) : state.open.add(app.id); renderRows(); }}, open ? "Hide" : "Details")];
  if (app.status === "queued") {
    buttons.push(h("button", {class: "primary", onclick: () => act("approve", {job_id: app.id})}, "Approve"));
    buttons.push(h("button", {onclick: () => act("skip", {job_id: app.id})}, "Skip"));
  }
  if (app.status === "approved") {
    buttons.push(h("button", {onclick: () => openGate(app)}, app.submitter === "playwright" ? "Review and submit" : "Submit by hand…"));
    buttons.push(h("button", {class: "quiet", onclick: () => act("skip", {job_id: app.id})}, "Skip"));
  }
  return buttons;
}
function detailFor(app) {
  const area = h("textarea", {"aria-label": "Draft note"});
  area.value = app.draft || "";
  area.readOnly = app.status === "applied" || app.status === "skipped";
  const history = h("ul", {class: "history"}, (app.events || []).slice().reverse().map((ev) =>
    h("li", {}, h("b", {text: ev.kind}), " · ", ev.occurred.slice(0, 16).replace("T", " "), h("br"), ev.detail)));
  const save = h("button", {onclick: () => act("draft", {job_id: app.id, draft: area.value}), disabled: area.readOnly}, "Save draft");
  const detail = h("div", {class: "detail"},
    h("div", {class: "cols"},
      h("div", {}, h("h4", {text: "Draft note"}), area, h("div", {style: "margin-top:8px"}, save),
        h("p", {class: "history", style: "margin-top:8px"}, "Saving an approved draft sends it back for approval.")),
      h("div", {}, h("h4", {text: "History"}), history || h("p", {text: "No events yet."}),
        h("p", {}, h("a", {href: app.url, target: "_blank", rel: "noopener noreferrer"}, "Open posting")))));
  return detail;
}
function renderRows() {
  const tab = TABS.find((t) => t[0] === state.tab) || TABS[0];
  const list = apps().filter((a) => tab[2].includes(a.status));
  const box = $("rows");
  box.replaceChildren();
  if (!list.length) {
    box.append(h("div", {class: "empty", text: emptyText(state.tab)}));
    return;
  }
  for (const app of list) for (const node of rowFor(app)) box.append(node);
}
function emptyText(tab) {
  return {
    review: "Nothing waiting. The daily run adds new drafts here.",
    ready: "Nothing approved yet. Approve a draft in Review to see it here.",
    submitted: "No submissions yet.",
    other: "No failed or skipped applications.",
  }[tab];
}
function renderAll() {
  renderMeter(); renderLedger(); renderFunnel(); renderTabs(); renderRows();
  renderDonut(state.donutBox || (state.donutBox = h("div", {style: "display:flex;gap:18px;align-items:center;margin-top:18px"})));
  if (!state.donutMounted) {
    const funnelPanel = $("funnel").parentElement;
    funnelPanel.append(state.donutBox);
    state.donutMounted = true;
  }
  renderResume();
}
function renderResume() {
  const d = state.data;
  $("resume-note").textContent = d.resume && d.resume.name
    ? "On file: " + d.resume.name + ". Upload another file to replace it."
    : "Upload a PDF or Word file. It is stored on this computer only.";
  const form = $("contact");
  for (const field of ["name", "email", "phone"]) {
    const input = form.elements[field];
    if (document.activeElement !== input) input.value = (d.contact && d.contact[field]) || "";
  }
}
async function act(action, body) {
  showAlert("");
  const r = await api("/api/" + action, body);
  if (!r.ok) { showAlert(r.data.error || "That did not work (" + r.status + ")."); await refresh(); return; }
  toast(messageFor(action, r.data));
  await refresh();
}
function messageFor(action, data) {
  return {approve: "Approved. It is ready to submit.", skip: "Skipped.", draft: "Draft saved.",
    manual: "Recorded as submitted.", submit: data.message || "Submitted."}[action] || "Saved.";
}
function openGate(app) {
  state.current = app;
  $("gate-title").textContent = app.submitter === "playwright" ? "Submit this application?" : "Record a manual submission?";
  $("gate-sub").textContent = app.title + " at " + app.company + ". The text below is exactly what will be sent.";
  $("gate-draft").textContent = app.draft || "";
  $("gate-check").checked = false;
  $("gate-go").disabled = true;
  $("gate-go").textContent = app.submitter === "playwright" ? "Submit now" : "I submitted it";
  $("gate-go").className = app.submitter === "playwright" ? "gate" : "primary";
  $("gate").showModal();
  $("gate-cancel").focus();
}
$("gate-check").addEventListener("change", (e) => { $("gate-go").disabled = !e.target.checked; });
$("gate-cancel").addEventListener("click", () => $("gate").close());
$("gate-go").addEventListener("click", async () => {
  const app = state.current;
  $("gate").close();
  if (!app) return;
  if (app.submitter === "playwright") await act("submit", {job_id: app.id, draft_sha256: app.draft_sha256});
  else await act("manual", {job_id: app.id});
});

async function uploadFile(file) {
  if (!file) return;
  const lower = file.name.toLowerCase();
  if (!(lower.endsWith(".pdf") || lower.endsWith(".docx"))) { toast("Choose a PDF or DOCX file.", true); return; }
  if (file.size > 5 * 1024 * 1024) { toast("That file is larger than 5 MB.", true); return; }
  const buffer = await file.arrayBuffer();
  let binary = "";
  const bytes = new Uint8Array(buffer);
  for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  const r = await api("/api/resume", {filename: file.name, content_b64: btoa(binary)});
  if (!r.ok) { toast(r.data.error || "Upload failed.", true); return; }
  toast("Resume saved.");
  await refresh();
}
const drop = $("drop");
["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
drop.addEventListener("drop", (e) => uploadFile(e.dataTransfer.files[0]));
$("file").addEventListener("change", (e) => uploadFile(e.target.files[0]));
$("contact").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target.elements;
  const r = await api("/api/contact", {name: f.name.value, email: f.email.value, phone: f.phone.value});
  toast(r.ok ? "Details saved." : (r.data.error || "Could not save."), !r.ok);
  await refresh();
});
refresh();
</script>
</body>
</html>
"""
