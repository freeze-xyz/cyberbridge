"use strict";

const app = document.querySelector("#app");
const state = {session: null, workspace: null, setup: null, secure: null, response: null, assistant: newAssistant(), step: 0, onboarding: {}, asset: null, menu: false,
  notice: "", failure: "", assessmentId: null, websiteId: null, captureId: null};
const drawings = {
  shield:'<path d="M12 22s7-3 7-10V5l-7-3-7 3v7c0 7 7 10 7 10Z"/><path d="m9 12 2 2 4-4"/>',
  grid:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  assets:'<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8m-4-4v4"/>',
  verify:'<circle cx="10" cy="10" r="6"/><path d="m14.5 14.5 5 5M8 10l1.5 1.5L12 9"/>',
  recover:'<path d="M3 12a9 9 0 1 1 2.3 6M3 5v7h7"/><path d="M12 8v5l3 2"/>',
  actions:'<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4V2h6v2M9 13l2 2 4-4"/>',
  activity:'<path d="M3 12h4l3-7 4 14 3-7h4"/>',
  settings:'<path d="M4 6h16M4 12h16M4 18h16"/><circle cx="8" cy="6" r="2"/><circle cx="15" cy="12" r="2"/><circle cx="11" cy="18" r="2"/>',
  assist:'<path d="M12 3l2.4 6.6L21 12l-6.6 2.4L12 21l-2.4-6.6L3 12l6.6-2.4L12 3Z"/>',
  moon:'<path d="M20.7 14a8.8 8.8 0 0 1-10.7-10.7A9 9 0 1 0 20.7 14Z"/>',
  sun:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2m-17-7 1.5 1.5m11 11L19 19m0-14-1.5 1.5m-11 11L5 19"/>',
  report:'<path d="M6 3h8l4 4v14H6zM14 3v5h4M9 12h6M9 16h6"/>',
  arrow:'<path d="M5 12h14m-6-6 6 6-6 6"/>',
  chevron:'<path d="m9 6 6 6-6 6"/>',
  menu:'<path d="M4 6h16M4 12h16M4 18h16"/>',
  plus:'<path d="M12 5v14M5 12h14"/>',
  check:'<path d="m5 12 4 4L19 6"/>',
  building:'<path d="M3 21h18M6 21V6l6-3 6 3v15M10 9h.01M14 9h.01M10 13h.01M14 13h.01M11 21v-4h2v4"/>',
  lock:'<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 1 1 8 0v3"/>',
};
const labels = {website:"Website", domain:"Domain", cloud_account:"Cloud account", email_service:"Email service",
  device:"Device", application:"Application", other:"Other", self_reported:"Self-reported", observed:"Observed",
  inferred:"Inferred", independently_verified:"Independently verified", open:"To do", in_progress:"In progress",
  done:"Done", yes:"Yes", no:"No", unsure:"Not sure", informational:"Informational", critical:"Critical",
  high:"High", medium:"Medium", low:"Low", contained:"Contained", closed:"Closed",
  not_applicable:"Not applicable", standard:"Standard", essential:"Essential", attention:"Review",
  unknown:"Unknown", verified_resolved:"Verified resolved", reopened:"Reopened",
  user_reported_resolved:"User-reported resolved", reassessment_required:"Reassessment required",
  retained:"Retained", deleted:"Deleted", expired:"Expired"};
const priorityAdvice = {critical:"Act immediately",high:"Address soon",medium:"Plan a fix",
  low:"Review when practical",informational:"For awareness"};
const priorityTag = level => `<span class="tag priority priority-${esc(level)}" title="${esc(priorityAdvice[level] || "")}">${esc(labels[level] || level)}</span>`;
const severityRank = {critical:0, high:1, medium:2, low:3, informational:4};
const groups = [
  ["Workspace", [["dashboard","Dashboard","grid"],["assets","Digital Assets","assets"],["actions","Action Center","actions"],
    ["history","Activity & incidents","activity"],["reports","Reports","report"]]],
  ["Services", [["secure","Secure","shield"],["verify","Verify","verify"],["recover","Recover","recover"],
    ["assistant","AI Assistant","assist"]]],
  ["Preferences", [["settings","Settings","settings"]]],
];
const services = [
  ["secure", "Secure", "Understand your current practices", "Review the accounts, software and customer information your team relies on. Get practical follow-up actions.", "shield"],
  ["verify", "Verify", "Check before you trust", "Review a message, compare invoice fields or inspect a link before you act.", "verify"],
  ["recover", "Recover", "Respond and get back on track", "Build a response plan, preserve evidence and follow up on reported incidents.", "recover"],
];

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, character => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[character]);
}
function icon(name) {
  return `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${drawings[name] || drawings.shield}</svg>`;
}
const tile = name => `<span class="tile-icon">${icon(name)}</span>`;
const brand = () => `<a class="brand" href="#home"><span class="brand-mark">${icon("shield")}</span>CyberBridge</a>`;
const tag = (label, green = false) => `<span class="tag${green ? " green" : ""}">${esc(label)}</span>`;
const link = (path, label, style = "") => `<a class="button ${style}" href="#${path}">${label}</a>`;
const empty = message => `<p class="empty">${esc(message)}</p>`;
const current = (actual, expected) => actual === expected ? ' aria-current="page"' : "";
const errorBox = () => `<p class="error" role="alert" data-error></p>`;
const formatDate = value => new Intl.DateTimeFormat("en-MY", {dateStyle:"medium", timeZone:"Asia/Kuala_Lumpur"}).format(new Date(value));
const path = () => location.hash.slice(1) || "home";
const requestId = () => [...crypto.getRandomValues(new Uint8Array(16))].map(value => value.toString(16).padStart(2, "0")).join("");

function theme(value) {
  document.documentElement.dataset.theme = value;
  try { localStorage.setItem("cb-theme", value); } catch { /* The theme still applies for this visit. */ }
}
try { theme(localStorage.getItem("cb-theme") === "dark" ? "dark" : "light"); } catch { theme("light"); }
function themeButton() {
  const dark = document.documentElement.dataset.theme === "dark";
  return `<button type="button" class="icon-button" data-event="theme" aria-label="Switch to ${dark ? "light" : "dark"} theme">${icon(dark ? "sun" : "moon")}</button>`;
}

const auth = cbAuthFactory.create({fetch:(...args) => fetch(...args), location, sessionStorage, crypto});
let production = false;
function endSession() {
  auth.clear();
  clearWorkspace({authenticated:false, development:false, production:true});
  navigate("sign-in");
}
function authorized(accept, data) {
  const options = {method:"GET", credentials:production ? "omit" : "same-origin", cache:"no-store", headers:{}};
  if (accept) options.headers.accept = accept;
  if (production) {
    const token = auth.token();
    if (!token) { endSession(); throw new Error("Your session has ended. Sign in again."); }
    options.headers.authorization = `Bearer ${token}`;
  }
  if (data !== undefined) options.headers["content-type"] = "application/json";
  return options;
}
async function send(url, options) {
  try { return await fetch(url, options); } catch { throw new Error(production ? "Connection lost. Check your connection and try again." : "Connection lost. Try again when the local server is running."); }
}
function expired(response, session, url) {
  if (response.status !== 401 || state.session !== session || !session?.authenticated) return;
  if (production) endSession();
  else if (session.development && url !== "/api/dev/sign-in") {
    clearWorkspace({...state.session, authenticated:false});
    navigate("sign-in");
  }
}
async function request(url, method = "GET", data) {
  const session = state.session;
  const options = {...authorized(null, data), method};
  if (data !== undefined) options.body = JSON.stringify(data);
  const response = await send(url, options);
  const result = await response.json().catch(() => ({}));
  expired(response, session, url);
  if (!response.ok) throw new Error(result.error || "This request could not be completed.");
  return result;
}
async function requestBlob(url) {
  const session = state.session;
  const response = await send(url, authorized("image/png"));
  expired(response, session, url);
  if (!response.ok) throw new Error("This file could not be loaded.");
  return response.blob();
}
async function showFixture(image, category) {
  const url = `/api/assistant/fixture/${category}`;
  if (!production) { image.src = url; return; }
  try {
    const next = URL.createObjectURL(await requestBlob(url));
    if (image.dataset.objectUrl) URL.revokeObjectURL(image.dataset.objectUrl);
    image.dataset.objectUrl = next;
    image.src = next;
  } catch { image.removeAttribute("src"); }
}
function showFixtures() {
  for (const image of document.querySelectorAll("img[data-assistant-fixture]")) {
    if (production && !image.getAttribute("src")) showFixture(image, image.dataset.category);
  }
}

function clearWorkspace(session) {
  Object.assign(state,{session,workspace:null,setup:null,secure:null,response:null,step:0,onboarding:{},asset:null,
    assistant:newAssistant(),specialist:{},specialistScenario:null,assessmentId:null,websiteId:null,captureId:null,menu:false,failure:"",notice:""});
}

async function loadWorkspace() {
  const session = state.session;
  const [workspace, setup, assistantConfig] = await Promise.all([request("/api/workspace"), request("/api/setup"), request("/api/assistant")]);
  const [secure, response] = workspace.workspace ? await Promise.all([request("/api/secure"), request("/api/verify")]) : [null,null];
  if (state.session !== session) return;
  state.workspace = workspace.workspace;
  state.setup = setup;
  state.secure = secure?.secure || null;
  state.response = response?.response || null;
  state.assistant.config = assistantConfig;
  state.specialistInfo = await request("/api/ai").catch(() => null);
}

function navigate(route) {
  state.menu = false;
  if (path() !== route) location.hash = route;
  else render(true);
}

function publicHeader(route) {
  return `<header class="public-header"><div class="wrap">${brand()}<nav class="public-nav" aria-label="Website">
    <a href="#home"${current(route,"home")}>Home</a><a href="#how"${current(route,"how")}>How it works</a>
    <a href="#services"${current(route,"services")}>Services</a></nav><div class="inline">${themeButton()}
    ${state.session?.authenticated ? link("dashboard","Workspace","compact") : link("sign-in","Sign in","secondary compact")}</div></div></header>`;
}

function serviceCards() {
  return `<div class="service-grid">${services.map(([route,label,title,description,graphic]) => `<article class="service-card service-${route}">
    ${tile(graphic)}<h3>${label}</h3><strong>${title}</strong><p>${description}</p></article>`).join("")}</div>`;
}

function landingVisual() {
  const examples = [
    ["shield","Account access","Review two-step sign-in","Secure"],
    ["verify","Changed invoice details","Check before paying","Verify"],
    ["recover","Lost business files","Follow a recovery checklist","Recover"],
  ];
  return `<aside class="hero-visual" aria-label="Example workspace">
    <div class="preview-top"><span class="preview-mark">${icon("shield")}</span><strong>Security overview</strong><span class="preview-label">Example</span></div>
    <div class="preview-content"><h2>What needs attention?</h2>
    ${examples.map(([graphic,title,description,label]) => `<div class="visual-row">${tile(graphic)}
      <div><strong>${title}</strong><small>${description}</small></div><span class="preview-service">${label}</span></div>`).join("")}</div>
  </aside>`;
}

function publicPage(route) {
  const start = state.session?.authenticated ? "dashboard" : "register";
  if (route === "home") return `<section class="hero"><div class="wrap"><div class="hero-copy">
    <span class="eyebrow"><span class="signal-dot"></span> For Malaysian small businesses</span>
    <h1>Protect your <em>business online.</em></h1>
    <p>Secure your business accounts, check suspicious requests and recover from incidents with practical guidance your team can follow.</p>
    <div class="inline">${link(start,`Open your workspace ${icon("arrow")}`)}${link("how","See how it works","ghost")}</div>
    </div>${landingVisual()}</div></section>
    <section class="public-section wrap"><div class="public-section-heading"><h2>Tools for everyday security decisions</h2>
    <p class="intro">Start with the problem your business is facing. Secure, Verify and Recover share one workspace.</p></div>${serviceCards()}</section>
    <section class="public-strip"><div class="wrap inline">${tile("lock")}<div><h2>See where results come from</h2>
    <p>CyberBridge shows whether a result came from your answers, an observation, an inference or an independent review.</p></div></div></section>`;

  if (route === "how") return `<section class="wrap public-section public-detail stack"><span class="eyebrow">How it works</span>
    <h1>A clear path from questions to actions</h1><p class="muted">CyberBridge starts with what your business uses and what your team already does.</p>
    <ol><li><strong>Set up your business.</strong> Add the platforms and digital assets your team relies on.</li>
    <li><strong>Answer questions about your business.</strong> Review sign-ins, backups, staff access and the systems you registered.</li>
    <li><strong>Work through your actions.</strong> Record what you’ve done and run the self-assessment again when your practices change.</li></ol>
    <p class="notice">The self-assessment uses your answers. Independent verification will require supporting evidence and a separate review.</p>
    <div>${link(start,"Open your workspace")}</div></section>`;
  if (route === "services") return `<section class="wrap public-section public-detail stack"><span class="eyebrow">Services</span>
    <h1>Secure, Verify and Recover</h1><p class="muted">Each service uses the same business and asset information, with results attributed to their source.</p>
    ${serviceCards()}<div>${link(start,"Open your workspace")}</div></section>`;
  return authPage(route);
}

function authPage(route) {
  const registering = route === "register";
  const live = state.session?.development;
  if (state.session?.authenticated) return `<section class="wrap auth"><div class="card stack"><h1>Your workspace</h1>
    <p>You are signed in.</p><div>${link("dashboard","Continue to workspace")}</div></div></section>`;
  return `<section class="wrap auth"><div class="card stack"><span class="eyebrow">${registering ? "Get started" : "Welcome back"}</span>
    <h1>${registering ? "Set up a business workspace" : "Sign in to CyberBridge"}</h1>
    ${production ? `<p class="notice">CyberBridge beta is invite-only. Use made-up business information only. Your administrator creates your account and sends a temporary password by email.</p>
    <p class="small muted">Reloading or closing this tab clears your session here. Sign in again to reopen your saved workspace.</p>
    <div><button class="button" data-event="cognito-sign-in">Sign in securely</button></div>`
    : live ? `<p class="notice">Local development mode. These are synthetic accounts for testing. Use made-up business information.</p>
    <div>${Object.entries(state.session.accounts).map(([id,name]) => `<button class="button secondary account-button" data-event="sign-in" data-value="${esc(id)}">
    <span>${esc(name)}</span><span class="small muted">Continue as demo user</span></button>`).join("")}</div>`
    : `<p class="notice">${state.session ? "Sign-in requires a configured and approved identity provider." : "Checking sign-in availability…"}</p>`}
    ${state.failure ? `<p class="error" role="alert">${esc(state.failure)}</p>` : ""}${errorBox()}<p class="small muted">${registering ? 'Already using a workspace? <a href="#sign-in">Sign in</a>' : 'New to CyberBridge? <a href="#register">Set up a workspace</a>'}</p></div></section>`;
}

function appShell(route, content) {
  const workspace = state.workspace;
  const notice = state.notice;
  const section = /^(secure|verify|recover|assistant)-/.exec(route)?.[1] || route;
  const pageLabel = groups.flatMap(([,entries]) => entries).find(([href]) => href === section)?.[1] || "Business setup";
  state.notice = "";
  return `<div class="app-shell"><aside class="sidebar${state.menu ? " open" : ""}" id="workspace-menu">${brand()}
    <div class="workspace-label">${tile("building")}<div><small>Business workspace</small><strong>${esc(workspace?.profile.display_name || "Set up your business")}</strong></div></div>
    <nav class="sidebar-nav" aria-label="Workspace">${groups.map(([heading, entries]) =>
    `${heading ? `<span class="nav-caption">${heading}</span>` : ""}${entries.map(([href,label,graphic]) =>
      `<a href="#${href}"${current(section,href)}>${icon(graphic)}${label}</a>`).join("")}`).join("")}</nav>
    <div class="sidebar-footer"><a href="#home">Website home ${icon("arrow")}</a></div></aside>
    <div class="main-shell"><header class="app-header"><div class="inline">
    <button class="icon-button menu-toggle" data-event="menu" aria-controls="workspace-menu" aria-expanded="${state.menu}" aria-label="Workspace navigation">${icon("menu")}</button>
    <span class="app-crumb"><span>Workspace</span>${icon("chevron")}<strong>${esc(pageLabel)}</strong></span></div>
    <div class="inline">${state.session?.development ? '<span class="tag local-label">Local demo</span>' : ""}${themeButton()}${state.session?.development || production ? '<button class="button compact secondary" data-event="sign-out">Sign out</button>' : ""}</div></header>
    <main class="content" id="main-content" tabindex="-1">${notice ? `<p class="success" role="status">${esc(notice)}</p>` : ""}
    ${errorBox()}${content}</main></div></div>`;
}

function intro(title, text, eyebrow = "") {
  return `<header class="page-intro">${eyebrow ? `<span class="eyebrow">${eyebrow}</span>` : ""}<h1>${esc(title)}</h1><p>${esc(text)}</p></header>`;
}
function serviceIntro(title, text, graphic) {
  return `<div class="service-intro service-${graphic}">${tile(graphic)}${intro(title,text)}</div>`;
}

function panel(title, body, linkTo = "", linkText = "") {
  return `<section class="card"><header><h2>${title}</h2>${linkTo ? `<a href="#${linkTo}">${linkText}</a>` : ""}</header>${body}</section>`;
}
function record(title, subtitle = "", badges = "") {
  return `<div class="record"><div><div class="record-title">${esc(title)}</div>${subtitle ? `<p>${esc(subtitle)}</p>` : ""}</div>
    ${badges ? `<div class="record-meta">${badges}</div>` : ""}</div>`;
}
function metric(title, count, detail, graphic) {
  return `<article class="card metric"><div class="spread"><h3>${title}</h3>${tile(graphic)}</div><p class="count">${count}</p>
    <p class="small muted">${detail}</p></article>`;
}

function orderedActions(data) {
  const priorities = new Map(data.findings.map(finding => [finding.record_id,severityRank[finding.severity]]));
  const order = new Map(state.secure?.action_order.map((id,index) => [id,index]) || []);
  const recovery = new Map((state.response?.incidents || []).flatMap(incident => incident.tasks.map((task,index) =>
    [task.id, {urgent:0,high:1,prompt:2}[incident.plan.urgency] * 6 + index * 2 + Number(incident.plan.priority !== "elevated")])));
  return [...data.actions].sort((first,second) => (Number(first.status === "done") - Number(second.status === "done")) ||
    (recovery.get(first.record_id) ?? 20) - (recovery.get(second.record_id) ?? 20) ||
    (order.get(first.record_id) ?? 100) - (order.get(second.record_id) ?? 100) ||
    (priorities.get(first.finding_id) ?? 5) - (priorities.get(second.finding_id) ?? 5));
}

function dashboard() {
  const data = state.workspace;
  const coverage = data.adaptive_coverage || data.coverage;
  const latest = data.assessments.at(-1);
  const findings = latest ? data.findings.filter(finding => latest.questionnaire_version === 2
    ? data.finding_statuses[finding.record_id] && data.finding_statuses[finding.record_id] !== "user_reported_resolved"
    : finding.source_ref === latest.assessment_id)
    .sort((first,second) => severityRank[first.severity] - severityRank[second.severity]) : [];
  const actions = orderedActions(data).filter(action => action.status !== "done");
  const urgent = state.response?.incidents.find(item => item.status !== "closed" && item.plan.urgency === "urgent");
  const next = urgent ? ["Review your urgent response plan", urgent.plan.next_action || urgent.title, `recover-case-${esc(urgent.id)}`, "Open Recover"] :
    !latest ? ["Start with the self-assessment", "Answer questions about your business and registered assets to identify practical follow-up actions.", "secure", "Start assessment"]
    : actions.length ? ["Review your recommended actions", "Prioritize open tasks and track what your team completes.", "actions", "Open Action Center"]
    : ["Reassess when your practices change", "Use a fresh set of answers to keep the workspace up to date.", "secure", "Reassess practices"];
  return `${intro(data.profile.display_name, `${data.profile.sector} · ${data.onboarding.size || "Business workspace"}`, "Security dashboard")}
    <section class="dash-hero"><div><span class="eyebrow">${icon(urgent ? "recover" : "actions")} Next action</span><h2>${next[0]}</h2><p>${esc(next[1])}</p>
    ${link(next[2],`${next[3]} ${icon("arrow")}`)}</div><div class="dash-art" aria-hidden="true">${icon(urgent ? "recover" : "shield")}</div></section>
    <div class="stack"><div class="cards" aria-label="Workspace summary">
    ${metric("Registered assets",data.assets.length,"In your asset registry","assets")}
    ${metric("Open actions",actions.length,"To do or in progress","actions")}
    ${metric("Assessment coverage",`${coverage.answered}/${coverage.total}`,
    coverage.unknown === undefined ? "Topics answered" : `${coverage.unknown} unknown · ${coverage.not_applicable} not applicable${coverage.pending ? ` · ${coverage.pending} awaiting answers` : ""}`,"shield")}</div>
    <nav class="dashboard-services" aria-label="Service shortcuts">${services.map(([route,label,title,,graphic]) =>
      `<a class="card service-${route}" href="#${route}">${tile(graphic)}<span><strong>${label}</strong><small>${title}</small></span>${icon("chevron")}</a>`).join("")}</nav>
    <div class="dash-grid">
    ${panel("Latest findings", findings.length ? findings.map(finding => record(finding.summary,
      labels[data.finding_statuses[finding.record_id]] || "From your latest questionnaire",
      priorityTag(finding.severity) + tag(labels[finding.provenance] || finding.provenance))).join("") :
      empty(latest ? "No open findings from the topics you reviewed." : "No assessment findings yet."),"secure-findings","View findings")}
    ${panel("Outstanding actions",actions.length ? actions.slice(0,4).map(action => record(action.title,"",tag(labels[action.status]))).join("") :
      empty("You have no outstanding actions."),"actions","View actions")}
    ${panel("Registered digital assets",data.assets.length ? data.assets.slice(0,4).map(asset => record(asset.label,
      [labels[asset.kind], asset.locator].filter(Boolean).join(" · "))).join("") : empty("No assets registered yet."),"assets","View assets")}
    ${panel("Recent activity",recentActivity(3),"history","View activity")}
    ${panel("Saved investigations",investigationHistory(3),"verify","Open Verify")}
    ${panel("Incident response",incidentHistory(3),"recover","Open Recover")}
    ${panel("Improvements", `<div class="group"><strong>Self-reported</strong>${data.improvements.self_reported.length ?
      data.improvements.self_reported.map(title => record(title,"Reported in your latest assessment")).join("") : empty("No changes reported between assessments yet.")}
      <strong>Independently verified</strong>${empty("No independently verified improvements recorded.")}</div>`)}
    ${panel("Security report",empty("Explore a sample report with fictional findings and their evidence sources."),"reports","Open preview")}
    </div></div>`;
}

function recentActivity(limit) {
  const data = state.workspace;
  return `${data.assessments.length ? data.assessments.slice(-limit).reverse().map(item => record("Secure self-assessment",
    formatDate(item.recorded_at), tag("Self-reported"))).join("") : empty("No assessments completed yet.")}
    ${data.incidents.length ? data.incidents.slice(-limit).reverse().map(item => record(item.title,"",tag(labels[item.status] || item.status))).join("") :
    empty("No incidents recorded.")}`;
}

function history() {
  const data = state.workspace;
  const titles = new Map(state.secure.questionnaire.questions.map(item => [item.key,item.title]));
  for (const issue of state.secure.issues) titles.set(issue.key,issue.title);
  const assessments = [...data.assessments].reverse().map(item => {
    const findings = data.findings.filter(finding => finding.source_ref === item.assessment_id);
    const rows = item.questionnaire_version === 2 ? Object.entries(item.answers).map(([key,answer]) =>
      record(titles.get(key) || key.replaceAll("_"," "),"Questionnaire response",tag(labels[answer]))).join("") :
      findings.map(finding => record(finding.summary,"",tag(labels[finding.provenance]))).join("");
    return `<details class="history-item"><summary>Secure self-assessment · ${formatDate(item.recorded_at)}</summary>
      ${rows || empty("Your answers did not identify a gap in these topics.")}</details>`;
  }).join("");
  return `${intro("Activity and incident history","Review your completed assessments and recorded incidents.")}
    <div class="stack">${panel("Assessment history",assessments || empty("No assessments completed yet."))}
    ${panel("Investigations",investigationHistory(40),"verify","Open Verify")}
    ${panel("Incidents",incidentHistory(30),"recover","Open Recover")}</div>`;
}

function select(name, options, value = "", label = name, required = true) {
  return `<label class="field">${label}<select name="${name}" aria-label="${esc(label)}"${required ? " required" : ""}>
    <option value="">Choose an option</option>${options.map(option => `<option value="${esc(option)}"${option === value ? " selected" : ""}>${esc(labels[option] || option)}</option>`).join("")}</select></label>`;
}
function checkboxes(name, values, stored = []) {
  return `<div class="check-grid">${values.map(value => `<label class="choice"><input type="checkbox" name="${name}"
    value="${esc(value)}"${stored.includes(value) ? " checked" : ""}>${esc(value)}</label>`).join("")}</div>`;
}
function onboarding() {
  const options = state.setup.onboarding;
  const draft = state.onboarding;
  const steps = ["Business", "Your systems", "Security practices"];
  const first = `<label class="field full">Business name<input required type="text" name="name" maxlength="120" value="${esc(draft.name)}" placeholder="e.g. Meranti Studio"></label>
    ${select("sector",options.sector,draft.sector,"Business type")}${select("size",options.size,draft.size,"Business size")}`;
  const systems = `<fieldset class="field full"><legend>Which digital platforms do you use?</legend>
    ${checkboxes("platforms",options.platforms,draft.platforms)}</fieldset>
    <label class="field full${draft.platforms?.includes("Website") ? "" : " hidden"}" data-website>Business website
    <input type="text" name="website" maxlength="261" value="${esc(draft.website)}" placeholder="example.my">
    <small>Optional. Enter the hostname without a page or sign-in details.</small></label>
    ${select("email",options.email,draft.email,"Business email platform")}${select("cloud",options.cloud,draft.cloud,"Cloud storage platform")}`;
  const practices = `${select("accounts",options.accounts,draft.accounts,"Employee accounts")}${select("backups",options.backups,draft.backups,"Backup practices")}
    <fieldset class="field full"><legend>What are you concerned about?</legend>${checkboxes("concerns",options.concerns,draft.concerns)}</fieldset>
    <fieldset class="field full extra-asset" aria-describedby="extra-asset-hint">
      <legend>Extra asset <span class="tag">Optional</span></legend>
      <p class="small muted" id="extra-asset-hint">Leave both fields blank to skip. To add an asset, enter its name and choose its type.</p>
      <div class="form-grid"><label class="field">Extra asset name (optional)<input type="text" maxlength="120" name="extra_label" value="${esc(draft.extraLabel)}" placeholder="e.g. Stockroom tablet" aria-describedby="extra-asset-hint"></label>
      ${select("extra_kind",state.setup.asset_kinds,draft.extraKind,"Extra asset type",false)}</div>
      <p class="small" role="status" data-extra-feedback></p>
      <div><button type="button" class="button secondary compact" data-event="clear-extra-asset">Clear extra asset</button></div>
    </fieldset>
    <p class="notice field full">Your website, email and storage choices can create your first asset records. You can add more devices or services after setup.</p>`;
  return `<div class="form-page">${intro("Set up your business", "Add a few details about what your team uses. Leave passwords, access keys and recovery codes out of the workspace.")}
    <form id="onboarding" class="card stack"><ol class="step-list" aria-label="Onboarding progress">${steps.map((step,index) =>
      `<li${index === state.step ? ' aria-current="step"' : ""}><span aria-hidden="true">${index < state.step ? icon("check") : index + 1}</span>${step}</li>`).join("")}</ol>
    <header class="form-step"><p class="small muted">Step ${state.step + 1} of ${steps.length}</p><h2>${["About your business","What your team uses","How your team works"][state.step]}</h2></header>
    <div class="form-grid">${[first,systems,practices][state.step]}</div>
    ${errorBox()}<div class="form-footer">${state.step ? '<button type="button" class="button secondary" data-event="previous">Back</button>' : ""}
    <button type="submit" class="button">${state.step === 2 ? "Create workspace" : "Continue"}</button></div></form></div>`;
}

function assets() {
  const all = state.workspace.assets;
  const selected = state.asset;
  const editor = selected ? `<form class="card stack asset-form" id="asset-form"><h2>${selected.record_id ? "Edit asset" : "Add an asset"}</h2>
    <div class="form-grid"><label class="field">Asset name<input type="text" required name="label" maxlength="120" value="${esc(selected.label)}" placeholder="e.g. Stockroom tablet"></label>
    ${select("kind",state.setup.asset_kinds,selected.kind,"Asset type")}
    ${select("importance",["standard","essential"],selected.importance || "standard","Importance to your business")}
    <label class="field full${["website","domain"].includes(selected.kind) ? "" : " hidden"}" data-asset-locator>Website hostname
      <input type="text" name="locator" maxlength="261" value="${esc(selected.locator)}" placeholder="example.my"><small>Optional. Use just the hostname.</small></label></div>
    ${errorBox()}<div class="form-footer"><button type="button" class="button secondary" data-event="cancel-asset">Cancel</button>
    <button type="submit" class="button">Save asset</button></div></form>` : "";
  const rows = all.map(asset => `<div class="record" data-asset="${esc(asset.record_id)}"><div><div class="record-title">${esc(asset.label)}</div>
    <p>${esc([labels[asset.kind],asset.locator,asset.importance === "essential" ? "Essential" : null].filter(Boolean).join(" · "))}</p></div><div class="inline record-actions">
    <button class="button secondary compact" data-event="edit-asset" data-value="${esc(asset.record_id)}" aria-label="Edit ${esc(asset.label)}">Edit</button>
    <button class="button danger compact" data-event="remove-asset" data-value="${esc(asset.record_id)}" aria-label="Remove ${esc(asset.label)}">Remove</button></div></div>`).join("");
  return `${serviceIntro("Digital Assets", "Keep a record of the devices, websites and online services your business relies on.","assets")}
    <div class="stack">${selected ? editor : `<div class="toolbar spread"><p><strong>${all.length}</strong> registered ${all.length === 1 ? "asset" : "assets"}</p><button class="button" data-event="new-asset">${icon("plus")}Add asset</button></div>`}
    ${panel("Asset registry",rows || empty("No assets registered yet. Add a website, device or online service to get started."))}</div>`;
}

function secureNavigation(route) {
  const tabs = [["secure","Assessment"],["secure-findings","Findings"],["secure-website","Website check"],
    ["secure-evidence","Screenshot evidence"],["secure-history","Improvement history"]];
  return `<nav class="secure-nav" aria-label="Secure workspace">${tabs.map(([url,title]) =>
    `<a href="#${url}"${current(route,url)}>${title}</a>`).join("")}</nav>`;
}

function secure() {
  if (!state.secure) return '<p class="notice">Loading your Secure workspace…</p>';
  const route = path().startsWith("secure-reassess-") ? "secure" : path();
  const pages = {secure:secureAssessment,"secure-findings":secureFindings,"secure-website":secureWebsite,
    "secure-evidence":secureEvidence,"secure-history":secureHistory};
  return `${serviceIntro("Secure","Check how your team protects its accounts, files and website. Get steps you can put into practice.","shield")}
    ${secureNavigation(route)}${specialistPanel("secure")}${Object.hasOwn(pages,route) ? pages[route]() : panel("Page unavailable",empty("Choose a Secure tab to continue."))}`;
}

function secureAssessment() {
  const {latest,questionnaire} = state.secure;
  const caseId = workflowRoute(path(),"secure-reassess","incident") || "";
  const options = Object.fromEntries(state.secure.incident_options.map(item => [item.id,item.title]));
  return `<div class="form-page stack"><p class="notice">Your answers are self-reported. A “Not sure” answer stays unknown. Website and cloud topics depend on your profile and registered assets.</p>
    <form id="assessment" class="card stack"><h2>Business security self-assessment</h2>
    ${latest ? `<p class="muted small">Last completed ${formatDate(latest.recorded_at)}. Answer again to record changes.</p>` : ""}
    ${Object.keys(options).length ? workflowOptions("incident_id",options,"Link to a Recover incident",caseId,"No incident linked") : ""}
    ${questionnaire.questions.map(question => `<fieldset class="question"><legend>${esc(question.title)}</legend><p>${esc(question.prompt)}</p>
    ${question.asset ? `<p class="question-asset">Relevant asset: ${esc(question.asset)}</p>` : ""}
    <div class="check-grid">${questionnaire.answers.map(answer => `<label class="choice"><input type="radio" required name="${esc(question.key)}" value="${answer}">${labels[answer]}</label>`).join("")}</div></fieldset>`).join("")}
    ${errorBox()}<div class="form-footer"><button class="button" type="submit">Save assessment</button></div></form></div>`;
}

function officialLinks(references) {
  const vendors = ["https://knowledge.workspace.google.com/admin/", "https://learn.microsoft.com/en-us/"];
  return references.filter(item => vendors.some(prefix => item.url.startsWith(prefix))).map(item =>
    `<a target="_blank" rel="noopener noreferrer" href="${esc(item.url)}">${esc(item.label)}</a>`).join(" · ");
}

function secureFindings() {
  const secure = state.secure;
  const items = [...secure.issues].sort((a,b) => severityRank[a.priority] - severityRank[b.priority]);
  return `<div class="stack"><p class="notice">Review the evidence and uncertainty before changing a setting. Marking a finding fixed records your report and does not independently verify it.</p>
    ${items.length ? items.map((item,index) => `<details class="card secure-finding"${index === 0 ? " open" : ""}>
    <summary><span>${esc(item.title)}</span><span class="inline">${priorityTag(item.priority)}${tag(labels[item.status] || item.status)}</span></summary>
    <div class="stack finding-content"><div class="two-col"><div><h3>What was reported</h3><p>${esc(item.observed)}</p></div>
    <div><h3>Why it matters</h3><p>${esc(item.why)}</p></div></div>
    <dl class="details-list"><dt>Affected asset</dt><dd>${esc(item.asset_label || "Business-wide")}</dd>
    <dt>Provenance</dt><dd>Self-reported</dd><dt>Latest response</dt><dd>${esc(labels[item.last_answer])}</dd>
    <dt>When to act</dt><dd><strong>${esc(priorityAdvice[item.priority] || "Review the reason below")}</strong> · ${esc(item.reason)}</dd><dt>Uncertainty</dt><dd>Reported by the business. Account settings have not been independently verified.</dd>
    <dt>Effort</dt><dd>${esc(item.remediation.effort)}</dd><dt>Cost</dt><dd>${esc(item.remediation.cost)}</dd>
    ${item.remediation.dependencies.length ? `<dt>Do first</dt><dd>${esc(item.remediation.dependencies.join(", "))}</dd>` : ""}</dl>
    <div><h3>What to do</h3><ol>${item.remediation.steps.map(step => `<li>${esc(step)}</li>`).join("")}</ol>
    ${item.remediation.references.length ? `<p class="small">${officialLinks(item.remediation.references)}</p>` : ""}</div>
    <div><h3>How to confirm the change</h3><p>${esc(item.remediation.confirm)}</p></div>${websiteGuidance(item.website_guidance)}
    <div><h3>Evidence</h3>${item.evidence_ids.length ? `<ul>${item.evidence_ids.map(id => {
      const capture = secure.captures.find(record => record.id === id);
      return `<li>${esc(capture?.label || "Screenshot")} · ${esc(labels[capture?.status] || "Unavailable")} · User-submitted</li>`;
    }).join("")}</ul>` : empty("No supporting screenshot has been submitted.")}
    <a href="#secure-evidence">Add updated evidence</a></div>
    <form data-finding-id="${esc(item.finding_id)}" class="inline"><label class="field">Finding status
    <select name="change" aria-label="Finding status" required><option value="">Choose an update</option><option value="work">Start work</option>
    <option value="report_resolved">Report fixed</option><option value="reassess">Request reassessment</option><option value="reopen">Reopen</option></select></label>
    <button class="button secondary" type="submit">Save finding status</button>${errorBox()}</form></div></details>`).join("") :
    panel("Findings",empty("No adaptive assessment findings yet. A reported gap will show up here with remediation steps."),"secure","Open assessment")}
    <div>${link("secure","Run reassessment","secondary")}</div></div>`;
}

function websiteAssessment(result) {
  if (!result) return "";
  const bands = {low:"Low",moderate:"Moderate",elevated:"Elevated",high:"High",unknown:"Unknown"};
  const delta = result.comparison;
  const list = (title, items) => items.length ? `<p class="small"><strong>${title}:</strong> ${items.map(esc).join(", ")}</p>` : "";
  const findings = result.findings.map(item => `<article class="secure-observation"><div><strong>${esc(item.check)}</strong>
    <p>${esc(item.observation)}</p><p>${esc(item.remediation)}</p>
    <p class="small muted">${item.owasp.map(entry => `${esc(entry.id)}:2025 ${esc(entry.title)}`).join(" · ")} · Observed</p></div>
    ${tag(`${labels[item.priority] || item.priority} priority`)}</article>`).join("");
  const reported = result.self_reported ? `<p class="${result.self_reported.differs ? "error" : "notice"}">Self-reported website protection:
    ${esc(labels[result.self_reported.answer] || result.self_reported.answer)}. ${esc(result.self_reported.note)}</p>` : "";
  return panel("Website risk assessment",`<p><strong>Observed exposure score: ${esc(result.score)}/100 (${esc(bands[result.band] || result.band)})</strong>
    · ${esc(result.coverage.assessed)} of ${esc(result.coverage.total)} checks assessed · Confidence: ${esc(result.confidence)}</p>
    ${delta ? `<p class="small">Compared with the previous ${esc(delta.previous_profile)} run: score change ${esc(delta.score_change > 0 ? `+${delta.score_change}` : delta.score_change)}</p>
    ${list("Resolved",delta.resolved)}${list("Still open",delta.persisting)}${list("New",delta.new)}` : ""}
    ${reported}${findings || empty("No observed gaps in the assessed checks.")}
    <p class="small muted">OWASP Top 10:2025 categories touched by these checks: ${result.owasp.assessed.map(esc).join(", ") || "none"}.
    Not assessed: ${result.owasp.not_assessed.map(esc).join(", ")}.</p><p class="notice">${esc(result.statement)}</p>`);
}
function secureWebsite() {
  const {fixture_available,website_checks} = state.secure;
  const reports = [...website_checks].reverse();
  const latest = reports[0];
  const prior = latest && reports.find(report => report.profile !== latest.profile);
  const rows = latest?.checks.map(check => {
    const preceding = prior?.checks.find(row => row.check === check.check);
    return `<article class="secure-observation"><div><strong>${esc(check.check)}</strong><p>${esc(check.observation)}</p>
      <p class="small muted">${esc(check.limitation)}</p>${preceding ? `<p class="small muted">${esc(prior.profile)} profile: ${esc(labels[preceding.state])}</p>` : ""}</div>
      ${tag(labels[check.state] || check.state,check.state === "observed")}</article>`;
  }).join("");
  return `<div class="stack"><p class="notice">Controlled demonstration only. These are actual HTTP and TLS observations from a local fixture. Stored business website addresses are never scanned.</p>
    ${fixture_available ? `<form id="website-check" class="card stack"><h2>Check the demonstration website</h2>
    <label class="field">Demonstration profile<select name="profile" aria-label="Demonstration profile"><option value="before">Before changes</option>
    <option value="after">After changes</option></select></label><label class="choice"><input type="checkbox" name="authorized" required>
    I authorize a read-only check of the built-in demonstration site.</label>${errorBox()}<div><button class="button" type="submit">Run website check</button></div></form>` :
    empty("The demonstration fixture runs on the local development server.")}
    ${websiteAssessment(state.secure.website_assessment)}
    ${panel("Website check results",latest ? `<p class="muted small">${esc(latest.profile === "before" ? "Before changes" : "After changes")} · ${formatDate(latest.recorded_at)} · Controlled demonstration</p>
    ${rows}<p class="notice">A missing header describes one response. It does not prove an exploitable vulnerability.</p>` : empty("Run the before profile, then the after profile to compare observations."))}
    ${reports.length ? panel("Demonstration history",reports.map(item => record(item.profile === "before" ? "Before changes" : "After changes",
    formatDate(item.recorded_at),tag("Fixture observation"))).join("")) : ""}</div>`;
}

function captureGuide(category) {
  const guide = state.secure.capture_guides[category];
  return guide ? `<p>${esc(guide.guidance)}</p>${guide.references.length ? `<p class="small">${officialLinks(guide.references)}</p>` : ""}` : "";
}

function secureEvidence() {
  const {capture_available,capture_guides,captures,issues} = state.secure;
  const entry = capture_available ? `<form id="capture" class="card stack"><h2>Submit a synthetic screenshot</h2>
    <label class="field">Capture category<select name="category" aria-label="Capture category" required><option value="">Choose a category</option>
    ${Object.entries(capture_guides).map(([id,guide]) => `<option value="${esc(id)}">${esc(guide.label)}</option>`).join("")}</select></label>
    <div class="guide-box" data-capture-guide></div><label class="field">Link to a finding (optional)<select name="finding_id" aria-label="Link to a finding (optional)">
    <option value="">No linked finding</option>${issues.map(item => `<option value="${esc(item.finding_id)}">${esc(item.title)}</option>`).join("")}</select></label>
    <label class="field">Screenshot file<input type="file" name="file" accept="image/png,image/jpeg" required><small>PNG or JPEG. Maximum 2 MiB and 4 megapixels.</small></label>
    <label class="choice"><input type="checkbox" name="redacted" required>I used synthetic data and removed sensitive details.</label>
    ${errorBox()}<div><button class="button" type="submit">Save screenshot</button></div></form>` : empty("Screenshot intake is available on the local development server.");
  const gallery = [...captures].reverse().map(item => `<article class="secure-observation"><div><strong>${esc(item.label)}</strong>
    <p>User-submitted · ${formatDate(item.recorded_at)}${item.status === "retained" ? ` · Expires ${formatDate(item.expires * 1000)}` : ""}</p>
    <p class="small muted">${item.finding_id ? "Linked to a finding" : "No linked finding"} · Pending human review</p></div>
    <div class="inline">${tag(labels[item.status])}${item.status === "retained" ?
    `<button class="button secondary compact" data-event="download-evidence" data-value="${esc(item.id)}">Download PNG</button>
    <a href="#assistant-capture-${esc(item.id)}">Open in Assistant</a>` : ""}
    ${item.status !== "deleted" && capture_available ? `<button class="button danger compact" data-event="delete-capture" data-value="${esc(item.id)}">Delete screenshot</button>` : ""}</div></article>`).join("");
  return `<div class="stack"><p class="notice">Use synthetic images only. Remove passwords, API keys, recovery codes, customer information and account identifiers. Screenshots are retained for seven days unless deleted sooner.</p>
    ${entry}${panel("Saved screenshots",gallery || empty("No screenshots submitted yet."))}
    ${panel("Screenshot training",`<p>Review a built-in exercise in the Assistant. Saved screenshots remain available for human review.</p>`,
    "assistant","Open Assistant")}</div>`;
}

function secureHistory() {
  const rows = [...state.secure.history].reverse().map(entry => record(entry.title,
    `${formatDate(entry.recorded_at)} · ${entry.source}${entry.answer ? ` · ${labels[entry.answer]}` : ""}`,
    tag(labels[entry.status] || entry.status))).join("");
  return `<div class="stack">${panel("Improvement history",rows || empty("Assessment and follow-up changes will appear here."))}
    <p class="notice">Only an authorized verification workflow can independently verify a business improvement. The website demonstration never changes this history.</p></div>`;
}

function actions() {
  const data = state.workspace;
  const taskById = new Map((state.response?.incidents || []).flatMap(item => item.tasks.map(task => [task.id,task])));
  const rows = orderedActions(data).map(action => {
    const finding = data.findings.find(item => item.record_id === action.finding_id);
    const task = taskById.get(action.record_id);
    return `<form class="record action-row" data-action-id="${esc(action.record_id)}"><div><div class="record-title">${esc(task?.title || action.title)}</div>
      ${task?.instructions ? `<p>${esc(task.instructions)}</p>` : ""}
      <p>${finding ? `${esc(labels[finding.severity])} priority · ${esc(labels[finding.provenance])}` : action.incident_id ?
      `<a href="#recover-case-${esc(action.incident_id)}">Open incident</a>` : "Business action"}${action.status === "done" ? " · Reported complete" : ""}</p>${errorBox()}</div>
      <div class="inline">${select("status",["open","in_progress","done"],action.status,"Status")}
      <button class="button secondary compact" type="submit">Save status</button></div></form>`;
  }).join("");
  const counts = Object.fromEntries(["open","in_progress","done"].map(status =>
    [status,data.actions.filter(action => action.status === status).length]));
  return `${serviceIntro("Action Center","See what to do next and record your team’s progress. Urgent actions and prerequisites come first.","actions")}
    <div class="stack"><div class="cards" aria-label="Action status summary">
    ${metric("To do",counts.open,"Ready to start","actions")}
    ${metric("In progress",counts.in_progress,"Under way","activity")}
    ${metric("Done",counts.done,"Reported complete","check")}</div>
    ${panel("Recommended actions",rows || empty("No actions recorded yet. Complete the Secure self-assessment to get recommendations from your answers."),"secure","Open assessment")}</div>`;
}

function settings() {
  const {profile, onboarding: details} = state.workspace;
  const display = [["Business name",profile.display_name],["Business type",profile.sector],["Business size",details.size],
    ["Business website",details.website],["Email platform",details.email],["Cloud storage",details.cloud],
    ["Employee accounts",details.accounts],["Backup practices",details.backups],
    ["Security concerns",details.concerns?.join(", ")]];
  return `${serviceIntro("Settings","Review your business details and choose how CyberBridge looks on this device.","settings")}
    <div class="two-col">${panel("Business profile",`<dl class="details-list">${display.map(([title,value]) =>
    `<dt>${title}</dt><dd>${esc(value || "Unspecified")}</dd>`).join("")}</dl>`)}
    ${panel("Appearance",`<fieldset class="theme-picker"><legend>Display theme</legend>${[["light","sun","Light"],["dark","moon","Dark"]].map(([value,graphic,label]) =>
      `<label class="choice">${icon(graphic)}<input type="radio" name="display-theme" value="${value}"${document.documentElement.dataset.theme === value ? " checked" : ""}>${label}</label>`).join("")}</fieldset>`)}</div>`;
}

// Presentation-only samples. These records never read from or write to the workspace.
const receptionExamples = {
  account:{label:"Help my staff protect their accounts",service:"Secure",route:"secure",graphic:"shield",
    reply:"Start with the security self-assessment. Check whether each staff member has their own account and uses a second sign-in step."},
  payment:{label:"A supplier asked us to pay a different account",service:"Verify",route:"verify-invoice",graphic:"verify",
    reply:"Pause the payment. Confirm the request using a supplier number your business already trusts, then compare the invoice fields in Verify."},
  lost:{label:"A staff member cannot access their business files",service:"Recover",route:"recover",graphic:"recover",
    reply:"Start by noting which accounts and files are affected. Use Recover to create a checklist if you suspect a security incident."},
};

function receptionistResult(key) {
  const example = Object.hasOwn(receptionExamples,key) ? receptionExamples[key] : receptionExamples.account;
  return `<div class="preview-answer stack">${tile(example.graphic)}<h3>Suggested service: ${example.service}</h3>
    <p>${example.reply}</p><div>${link(example.route,`Open ${example.service} ${icon("arrow")}`,"secondary")}</div></div>`;
}

function receptionistPreview() {
  return `${serviceIntro("Receptionist preview","See how the AI receptionist could guide your team to Secure, Verify or Recover.","assist")}
    <nav class="secure-nav" aria-label="Assistant navigation"><a href="#assistant">AI Assistant</a>
    <a href="#assistant-receptionist" aria-current="page">Receptionist preview</a></nav>
    <p class="notice preview-notice"><strong>Synthetic preview.</strong> Choose a fictional request. The replies are prewritten and no AI service is called.</p>
    <div class="two-col preview-columns">
      <section class="card stack"><h2>Try an example</h2>
      <label class="field" for="reception-example">Example request<select id="reception-example">
      ${Object.entries(receptionExamples).map(([key,example]) => `<option value="${key}">${example.label}</option>`).join("")}</select></label>
      <div id="reception-result" aria-live="polite">${receptionistResult("account")}</div></section>
      <section class="card stack"><h2>Open a service directly</h2>
      <p class="muted">You can open the tools from your workspace at any time.</p>
      ${services.map(([route,label,title,,graphic]) => `<a class="route-row" href="#${route}">${tile(graphic)}
      <span><strong>${label}</strong><small>${title}</small></span>${icon("chevron")}</a>`).join("")}
      <a href="#reports">Preview example report</a></section></div>`;
}

const exampleReport = {
  name:"Melati Paperworks (fictional)",
  findings:[
    {title:"Some staff share a sign-in",level:"high",source:"self_reported",evidence:"Example questionnaire answer from the owner.",
      action:"Give each staff member their own account and turn on two-step sign-in."},
    {title:"Invoice payment details changed",level:"medium",source:"observed",evidence:"Example comparison of two fictional invoices.",
      action:"Pause payment and confirm the change through a phone number you already trust."},
    {title:"Recent backups may be hard to restore",level:"medium",source:"inferred",evidence:"Example reasoning from an unanswered restore-test question.",
      action:"Test restoring a small file and record what happened."},
  ],
};

function reportPreview() {
  return `${serviceIntro("Security report preview","Preview how findings, evidence and next steps could appear in a report.","report")}
    <p class="notice preview-notice"><strong>Synthetic preview.</strong> Every record below is fictional. This preview uses no workspace data and creates no report files.</p>
    <article class="card stack report-sheet" aria-labelledby="example-report-title">
    <header class="report-heading"><div>${tag("Example report")}<h2 id="example-report-title">${exampleReport.name}</h2>
      <p>Security summary</p></div>${tile("report")}</header>
    <div class="report-rows">${exampleReport.findings.map(item => `<section class="report-item">
      <div class="spread"><h3>${item.title}</h3><div class="inline">${priorityTag(item.level)}${tag(labels[item.source])}</div></div>
      <p class="muted"><strong>Example evidence</strong> ${item.evidence}</p><p><strong>Next step</strong> ${item.action}</p>
      </section>`).join("")}</div>
    <p class="small muted">Independent verification requires a separate authorized review. This example contains no independently verified findings.</p></article>`;
}

function render(focus = false) {
  const route = path();
  const publicRoutes = ["home","how","services","sign-in","register"];
  if (publicRoutes.includes(route)) {
    app.innerHTML = `${publicHeader(route)}<main id="main-content" tabindex="-1">${publicPage(route)}</main>
      <footer class="public-footer"><div class="wrap">CyberBridge · Team Beyond 404</div></footer>`;
  } else if (!state.session?.authenticated) {
    app.innerHTML = `${publicHeader("sign-in")}<main id="main-content" tabindex="-1">${authPage("sign-in")}</main>`;
  } else if (state.failure || !state.setup) {
    app.innerHTML = appShell(route, `${intro("Business workspace",state.failure || "Loading your workspace…")}`);
  } else if (!state.workspace) {
    app.innerHTML = appShell("onboarding",onboarding());
  } else {
    const pages = {dashboard, assets, secure, actions, settings, history, reports:reportPreview};
    const page = route === "verify" || route.startsWith("verify-") ? verifyPage(route) :
      route === "recover" || route.startsWith("recover-") ? recoverPage(route) : route.startsWith("secure-") ? secure() :
      route === "assistant-receptionist" ? receptionistPreview() :
      route === "assistant" || route.startsWith("assistant-") ? assistantPage(route) :
      Object.hasOwn(pages,route) ? pages[route]() : dashboard();
    app.innerHTML = appShell(route,page);
  }
  const title = app.querySelector("main h1")?.textContent;
  document.title = title && route !== "home" ? `${title} | CyberBridge` : "CyberBridge";
  showFixtures();
  refreshExtraAsset(app.querySelector("#onboarding"));
  if (focus) document.querySelector("#main-content")?.focus({preventScroll:true});
}

function captureOnboarding(form) {
  const data = new FormData(form);
  const draft = state.onboarding;
  if (state.step === 0) Object.assign(draft,Object.fromEntries(data));
  if (state.step === 1) {
    draft.platforms = data.getAll("platforms");
    draft.website = draft.platforms.includes("Website") ? data.get("website") : "";
    draft.email = data.get("email");
    draft.cloud = data.get("cloud");
  }
  if (state.step === 2) {
    draft.accounts = data.get("accounts");
    draft.backups = data.get("backups");
    draft.concerns = data.getAll("concerns");
    draft.extraLabel = data.get("extra_label");
    draft.extraKind = data.get("extra_kind");
  }
}

function refreshExtraAsset(form) {
  const name = form?.elements.extra_label;
  if (!name) return;
  const kind = form.elements.extra_kind;
  const hasName = Boolean(name.value.trim());
  const hasKind = Boolean(kind.value);
  name.required = hasKind;
  kind.required = hasName;
  name.setCustomValidity(!hasName && (hasKind || name.value) ? "Enter an asset name or clear the extra asset fields." : "");
  form.querySelector("[data-extra-feedback]").textContent = hasName === hasKind
    ? "" : hasName ? "Choose an asset type, or clear the extra asset." : "Enter an asset name, or clear the extra asset.";
}

function setDisplayTheme(value) {
  theme(value);
  const dark = value === "dark";
  for (const toggle of document.querySelectorAll('[data-event="theme"]')) {
    toggle.setAttribute("aria-label", `Switch to ${dark ? "light" : "dark"} theme`);
    toggle.innerHTML = icon(dark ? "sun" : "moon");
  }
  const choice = app.querySelector(`[name="display-theme"][value="${value}"]`);
  if (choice) choice.checked = true;
}

function setWorkspaceMenu(open) {
  const menu = app.querySelector("#workspace-menu");
  const toggle = app.querySelector(".menu-toggle");
  if (!menu || !toggle) return;
  state.menu = open;
  menu.classList.toggle("open",open);
  toggle.setAttribute("aria-expanded",open);
  if (open) (menu.querySelector("nav [aria-current]") || menu.querySelector("nav a"))?.focus();
  else toggle.focus();
}

async function mutation(url, method, data, message) {
  const session = state.session;
  const response = await request(url,method,data);
  const refreshSecure = !state.secure || url.startsWith("/api/assets") || url.startsWith("/api/actions");
  const refreshResponse = !state.response || url.startsWith("/api/actions") || url === "/api/secure/assessments";
  const [secureUpdate,responseUpdate] = await Promise.all([
    response.secure || (refreshSecure ? request("/api/secure").then(result => result.secure) : state.secure),
    response.response || (refreshResponse ? request("/api/verify").then(result => result.response) : state.response),
  ]);
  if (state.session !== session) throw new Error("Workspace session changed");
  state.workspace = response.workspace;
  state.secure = secureUpdate;
  state.response = responseUpdate;
  state.notice = message;
  return response;
}

async function runIn(container, button, operation) {
  const error = container.querySelector("[data-error]");
  if (error) error.textContent = "";
  if (button) button.disabled = true;
  try { await operation(); }
  catch (problem) { if (error) error.textContent = problem.message; }
  finally { if (button) button.disabled = false; }
}

app.addEventListener("click", event => {
  const button = event.target.closest("[data-event]");
  if (!button) return;
  if (button.dataset.event === "assistant-reset") {
    const {locale,config,category} = state.assistant;
    state.assistant = {...newAssistant(),locale,config,category};
    render();
    document.querySelector("#assistant-ask textarea")?.focus();
    return;
  }
  const id = button.dataset.value;
  const action = button.dataset.event;
  if (action === "theme") {
    setDisplayTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
  } else if (action === "menu") {
    setWorkspaceMenu(!state.menu);
  } else if (action === "clear-extra-asset") {
    const form = button.closest("form");
    form.elements.extra_label.value = "";
    form.elements.extra_kind.value = "";
    refreshExtraAsset(form);
    form.querySelector("[data-extra-feedback]").textContent = "Extra asset cleared. You can continue without it.";
  } else if (action === "specialist-explain") {
    runIn(button.closest(".card"),button,async () => {
      state.specialist = {...state.specialist, [id]: await request("/api/ai/explain","POST",{module:id})};
      render();
    });
  } else if (action === "cognito-sign-in") {
    runIn(button.closest(".card"),button,() => auth.signIn());
  } else if (action === "download-evidence") {
    runIn(button.closest("main"),button,async () => {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(await requestBlob(`/api/secure/evidence/${id}`));
      link.download = "cyberbridge-evidence.png";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href),1000);
    });
  } else if (action === "sign-in") {
    runIn(button.closest(".card"),button,async () => {
      await request("/api/dev/sign-in","POST",{account:id});
      state.session = await request("/api/session");
      try { await loadWorkspace(); } catch (error) { state.failure = error.message; }
      navigate(state.workspace ? "dashboard" : "onboarding");
    });
  } else if (action === "sign-out" && production) {
    auth.signOut();
  } else if (action === "sign-out") {
    runIn(app,button,async () => {
      await request("/api/dev/sign-out","POST",{});
      clearWorkspace(await request("/api/session"));
      navigate("sign-in");
    });
  } else if (action === "previous") {
    captureOnboarding(button.closest("form"));
    state.step -= 1;
    render(true);
  } else if (action === "new-asset" || action === "edit-asset") {
    state.asset = action === "new-asset" ? {request_id:requestId()} : state.workspace.assets.find(asset => asset.record_id === id);
    render();
    document.querySelector('#asset-form input[name="label"]')?.focus();
  } else if (action === "cancel-asset") {
    state.asset = null;
    render(true);
  } else if (action === "remove-asset" && confirm("Remove this asset from your registry?")) {
    runIn(button.closest("main"),button,async () => {
      await mutation(`/api/assets/${id}`,"DELETE",{},"Asset removed.");
      render(true);
    });
  } else if (action === "delete-capture" && confirm("Delete the retained screenshot pixels? Its history marker will remain.")) {
    runIn(button.closest("main"),button,async () => {
      await mutation(`/api/secure/evidence/${id}`,"DELETE",{},"Screenshot deleted.");
      render(true);
    });
  } else if (action === "remove-investigation" && confirm("Remove the saved comparison and indicator details? Linked incident history will remain.")) {
    runIn(button.closest("main"),button,async () => {
      await mutation(`/api/verify/investigations/${id}`,"DELETE",{},"Saved investigation details removed.");
      navigate("verify");
    });
  }
});

app.addEventListener("change", event => {
  const field = event.target;
  if (field.name === "extra_kind") refreshExtraAsset(field.form);
  if (field.name === "display-theme" && ["light","dark"].includes(field.value)) setDisplayTheme(field.value);
  if (field.id === "reception-example") {
    app.querySelector("#reception-result").innerHTML = receptionistResult(field.value);
  }
  changeAssistant(field);
  if (field.form?.id === "incident-report" && ["category","symptoms","exposures"].includes(field.name)) {
    updateImmediateGuidance(field.form);
  }
  if (field.name === "platforms" && field.value === "Website") {
    field.form.querySelector("[data-website]").classList.toggle("hidden",!field.checked);
  }
  if (field.name === "kind") {
    const wrapper = field.form.querySelector("[data-asset-locator]");
    wrapper.classList.toggle("hidden",!["website","domain"].includes(field.value));
  }
  if (field.form?.id === "capture" && field.name === "category") {
    field.form.querySelector("[data-capture-guide]").innerHTML = captureGuide(field.value);
  }
});

app.addEventListener("input", event => {
  if (event.target.name === "extra_label") refreshExtraAsset(event.target.form);
});

app.addEventListener("keydown", event => {
  if (event.key === "Escape" && state.menu && matchMedia("(max-width:720px)").matches) setWorkspaceMenu(false);
});

async function screenshotBase64(file) {
  if (!(file instanceof File) || !file.size || file.size > 2 * 1024 * 1024) {
    throw new Error("Choose a PNG or JPEG of 2 MiB or less.");
  }
  const bytes = new Uint8Array(await file.arrayBuffer());
  const chunks = [];
  for (let start = 0; start < bytes.length; start += 8192) chunks.push(String.fromCharCode(...bytes.subarray(start,start + 8192)));
  return btoa(chunks.join(""));
}

app.addEventListener("submit", event => {
  event.preventDefault();
  const form = event.target;
  if (form.dataset.assistantBusy) return;
  const data = Object.fromEntries(new FormData(form));
  runIn(form,event.submitter,async () => {
    if (form.id === "specialist-scenario") {
      const body = {scenario:data.scenario, mode: data.approved === "on" ? "live_synthetic" : "rule_based"};
      if (body.mode === "live_synthetic") Object.assign(body,{request_id:requestId(), approved:true});
      state.specialistScenario = await request("/api/ai/scenario","POST",body);
      if (state.specialistScenario.allowance && state.specialistInfo) state.specialistInfo.allowance = state.specialistScenario.allowance;
      render();
      return;
    }
    if (form.id.startsWith("assistant-")) {
      await submitAssistant(form,data,event.submitter);
    } else if (form.id === "onboarding") {
      captureOnboarding(form);
      if (state.step < 2) {
        state.step += 1;
        render(true);
        return;
      }
      const {extraLabel,extraKind,...profile} = state.onboarding;
      const label = extraLabel.trim();
      const assets = label && extraKind ? [{label,kind:extraKind}] : [];
      await mutation("/api/onboarding","POST",{...profile,assets},"Business workspace created.");
      navigate("dashboard");
    } else if (form.id === "asset-form") {
      if (!["website","domain"].includes(data.kind)) delete data.locator;
      const existing = state.asset.record_id;
      if (!existing) data.request_id = state.asset.request_id;
      await mutation(existing ? `/api/assets/${existing}` : "/api/assets",existing ? "PUT" : "POST",data,"Asset saved.");
      state.asset = null;
      render(true);
    } else if (form.id === "assessment") {
      state.assessmentId ||= requestId();
      const {incident_id,...answers} = data;
      const payload = {request_id:state.assessmentId,answers};
      if (incident_id) payload.incident_id = incident_id;
      await mutation("/api/secure/assessments","POST",payload,"Assessment saved. Results are self-reported.");
      state.assessmentId = null;
      navigate(incident_id ? `recover-case-${incident_id}` : "dashboard");
    } else if (form.id === "verify-report") {
      form.dataset.requestId ||= requestId();
      const request_id = form.dataset.requestId;
      await mutation("/api/verify/investigations","POST",{...responsePayload(form),request_id},"Investigation saved for review.");
      navigate(`verify-case-verify-${request_id}`);
    } else if (form.id === "incident-report") {
      form.dataset.requestId ||= requestId();
      const request_id = form.dataset.requestId;
      const origin = form.dataset.investigationId;
      const endpoint = origin ? `/api/verify/investigations/${origin}/escalate` : "/api/recover/incidents";
      const result = await mutation(endpoint,"POST",{...responsePayload(form),request_id},"Reported incident and checklist saved.");
      const linked = origin && result.response.incidents.find(item => item.investigation_id === origin);
      navigate(`recover-case-${linked ? linked.id : `incident-${request_id}`}`);
    } else if (form.dataset.incidentStatus) {
      await mutation(`/api/recover/incidents/${form.dataset.incidentStatus}`,"PATCH",data,"Reported incident status saved.");
      render(true);
    } else if (form.id === "website-check") {
      state.websiteId ||= requestId();
      await mutation("/api/secure/website","POST",{request_id:state.websiteId,profile:data.profile,authorized:data.authorized === "on"},
        "Demonstration observations saved.");
      state.websiteId = null;
      render(true);
    } else if (form.id === "capture") {
      state.captureId ||= requestId();
      const image = await screenshotBase64(data.file);
      const payload = {request_id:state.captureId,category:data.category,image,redacted:data.redacted === "on"};
      if (data.finding_id) payload.finding_id = data.finding_id;
      await mutation("/api/secure/evidence","POST",payload,"Screenshot saved for human review.");
      state.captureId = null;
      render(true);
    } else if (form.dataset.findingId) {
      await mutation(`/api/secure/findings/${form.dataset.findingId}`,"PATCH",data,"Finding status saved.");
      render(true);
    } else if (form.dataset.actionId) {
      await mutation(`/api/actions/${form.dataset.actionId}`,"PATCH",data,"Action status saved.");
      render(true);
    }
  });
});

window.addEventListener("hashchange",() => {
  if (path() === "main-content") return;
  state.menu = false;
  if (path() !== "assets") state.asset = null;
  render(true);
  window.scrollTo(0,0);
});
document.querySelector(".skip").addEventListener("click",event => {
  event.preventDefault();
  document.querySelector("#main-content")?.focus();
});

render();
async function detectProduction() {
  try {
    const reply = await fetch("/config.json",{cache:"no-store",credentials:"omit"});
    if (reply.ok && (reply.headers.get("content-type") || "").includes("json")) return auth.configure(await reply.json());
  } catch { /* Without a valid production configuration the site uses the local development server. */ }
  return false;
}
(async () => {
  try {
    production = await detectProduction();
    if (production) {
      const outcome = await auth.complete();
      if (outcome === "failed") state.failure = "Sign-in did not complete. Try again.";
      state.session = auth.signedIn ? await request("/api/session") : {authenticated:false, development:false, production:true};
      if (outcome === "signed-in") navigate("dashboard");
    } else {
      state.session = await request("/api/session");
    }
    if (state.session.authenticated) await loadWorkspace();
  } catch (error) {
    state.failure = error.message;
    state.session ||= {authenticated:false, development:false, production};
  }
  render();
})();
