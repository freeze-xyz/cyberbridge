"use strict";

const app = document.querySelector("#app");
const state = {session: null, workspace: null, setup: null, step: 0, onboarding: {}, asset: null, menu: false,
  notice: "", failure: "", assessmentId: null};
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
  high:"High", medium:"Medium", low:"Low", contained:"Contained", closed:"Closed"};
const severityRank = {critical:0, high:1, medium:2, low:3, informational:4};
const groups = [
  ["Workspace", [["dashboard","Dashboard","grid"],["assets","Digital Assets","assets"],["actions","Action Center","actions"],
    ["history","Activity & incidents","activity"]]],
  ["Services", [["secure","Secure","shield"],["verify","Verify","verify"],["recover","Recover","recover"],
    ["assistant","AI Assistant","assist"]]],
  ["", [["settings","Settings","settings"]]],
];
const services = [
  ["secure", "Secure", "Understand your current practices", "Answer five questions about the accounts, files and customer information your team relies on.", "Self-assessment available", "shield"],
  ["verify", "Verify", "Check before you trust", "Email, invoice and screenshot review will help you decide what to trust before you act.", "In development", "verify"],
  ["recover", "Recover", "Respond and get back on track", "Guided incident response and evidence-based reassessment will help your team plan what to do after an incident.", "In development", "recover"],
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

async function request(url, method = "GET", data) {
  const options = {method, credentials:"same-origin", cache:"no-store"};
  if (data !== undefined) {
    options.headers = {"content-type":"application/json"};
    options.body = JSON.stringify(data);
  }
  let response;
  try { response = await fetch(url, options); } catch { throw new Error("Connection lost. Try again when the local server is running."); }
  const result = await response.json().catch(() => ({}));
  if (response.status === 401 && state.session?.development && state.session.authenticated && url !== "/api/dev/sign-in") {
    clearWorkspace({...state.session, authenticated:false});
    navigate("sign-in");
  }
  if (!response.ok) throw new Error(result.error || "This request could not be completed.");
  return result;
}

function clearWorkspace(session) {
  Object.assign(state,{session,workspace:null,setup:null,step:0,onboarding:{},asset:null,
    assessmentId:null,menu:false,failure:"",notice:""});
}

async function loadWorkspace() {
  const [workspace, setup] = await Promise.all([request("/api/workspace"), request("/api/setup")]);
  state.workspace = workspace.workspace;
  state.setup = setup;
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
  return `<div class="service-grid">${services.map(([, label, title, description, status, graphic]) => `<article class="service-card">
    ${tile(graphic)}<div class="inline"><h3>${label}</h3>${tag(status, label === "Secure")}</div><strong>${title}</strong>
    <p>${description}</p></article>`).join("")}</div>`;
}

function publicPage(route) {
  const start = state.session?.authenticated ? "dashboard" : "register";
  if (route === "home") return `<section class="hero"><div class="wrap"><div class="hero-copy">
    <span class="eyebrow">For Malaysian small businesses</span><h1>Cybersecurity you can <em>act on.</em></h1>
    <p>Understand the risks around your business accounts, files and website. Get practical next steps in a workspace your team can use without a security specialist.</p>
    <div class="inline">${link(start,"Open your workspace")}${link("how","See how it works","ghost")}</div>
    </div><aside class="hero-visual" aria-label="Workspace capabilities"><div class="visual-header"><strong>Business security workspace</strong><span class="tag">CyberBridge</span></div>
    ${[["assets","Your digital assets","Keep track of the systems your business relies on"],
      ["shield","Security self-assessment","See where your reported practices need attention"],
      ["actions","Recommended actions","Follow up on practical steps and track progress"]].map(([graphic,title,description]) =>
      `<div class="visual-row">${tile(graphic)}<div><strong>${title}</strong><small>${description}</small></div></div>`).join("")}
    </aside></div></section><section class="public-section wrap"><h2>Protect the business you already run</h2>
    <p class="intro">Use a single business profile and asset list across Secure, Verify and Recover.</p>${serviceCards()}</section>`;
  if (route === "how") return `<section class="wrap public-section public-detail stack"><span class="eyebrow">How it works</span>
    <h1>A clear path from questions to actions</h1><p class="muted">CyberBridge starts with what your business uses and what your team already does.</p>
    <ol><li><strong>Set up your business.</strong> Add the platforms and digital assets your team relies on.</li>
    <li><strong>Answer five questions.</strong> Review sign-ins, backups, staff access and customer information.</li>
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
    ${live ? `<p class="notice">Local development mode. These are synthetic accounts for testing. Use made-up business information.</p>
    <div>${Object.entries(state.session.accounts).map(([id,name]) => `<button class="button secondary account-button" data-event="sign-in" data-value="${esc(id)}">
    <span>${esc(name)}</span><span class="small muted">Continue as demo user</span></button>`).join("")}</div>`
    : `<p class="notice">${state.session ? "Sign-in requires a configured and approved identity provider." : "Checking sign-in availability…"}</p>`}
    ${errorBox()}<p class="small muted">${registering ? 'Already using a workspace? <a href="#sign-in">Sign in</a>' : 'New to CyberBridge? <a href="#register">Set up a workspace</a>'}</p></div></section>`;
}

function appShell(route, content) {
  const workspace = state.workspace;
  const notice = state.notice;
  state.notice = "";
  return `<div class="app-shell"><aside class="sidebar${state.menu ? " open" : ""}" id="workspace-menu">${brand()}
    <div class="workspace-label">${tile("building")}<strong>${esc(workspace?.profile.display_name || "Set up your business")}</strong></div>
    <nav class="sidebar-nav" aria-label="Workspace">${groups.map(([heading, entries]) =>
    `${heading ? `<span class="nav-caption">${heading}</span>` : ""}${entries.map(([href,label,graphic]) =>
      `<a href="#${href}"${current(route,href)}>${icon(graphic)}${label}</a>`).join("")}`).join("")}</nav>
    <div class="sidebar-footer"><a href="#home" class="button secondary compact">Website home</a></div></aside>
    <div class="main-shell"><header class="app-header"><div class="inline">
    <button class="icon-button menu-toggle" data-event="menu" aria-controls="workspace-menu" aria-expanded="${state.menu}" aria-label="Workspace navigation">${icon("menu")}</button>
    ${tag(state.session?.development ? "Local development" : "Business workspace", true)}</div>
    <div class="inline">${themeButton()}${state.session?.development ? '<button class="button compact secondary" data-event="sign-out">Sign out</button>' : ""}</div></header>
    <main class="content" id="main-content" tabindex="-1">${notice ? `<p class="success" role="status">${esc(notice)}</p>` : ""}
    ${errorBox()}${content}</main></div></div>`;
}

function intro(title, text, eyebrow = "") {
  return `<header class="page-intro">${eyebrow ? `<span class="eyebrow">${eyebrow}</span>` : ""}<h1>${esc(title)}</h1><p>${esc(text)}</p></header>`;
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
  return [...data.actions].sort((first,second) => (Number(first.status === "done") - Number(second.status === "done")) ||
    (priorities.get(first.finding_id) ?? 5) - (priorities.get(second.finding_id) ?? 5));
}

function dashboard() {
  const data = state.workspace;
  const latest = data.assessments.at(-1);
  const findings = latest ? data.findings.filter(finding => finding.source_ref === latest.assessment_id)
    .sort((first,second) => severityRank[first.severity] - severityRank[second.severity]) : [];
  const actions = orderedActions(data).filter(action => action.status !== "done");
  const next = !latest ? ["Start with the self-assessment", "Answer five questions to identify practical follow-up actions.", "secure", "Start assessment"]
    : actions.length ? ["Review your recommended actions", "Prioritize open tasks and track what your team completes.", "actions", "Open Action Center"]
    : ["Reassess when your practices change", "Use a fresh set of answers to keep the workspace up to date.", "secure", "Reassess practices"];
  return `${intro(data.profile.display_name, `${data.profile.sector} · ${data.onboarding.size || "Business workspace"}`, "Security dashboard")}
    <section class="dash-hero"><div><span class="eyebrow">Next action</span><h2>${next[0]}</h2><p>${next[1]}</p></div>${link(next[2],next[3])}</section>
    <div class="stack"><div class="cards" aria-label="Workspace summary">
    ${metric("Registered assets",data.assets.length,"In your asset registry","assets")}
    ${metric("Open actions",actions.length,"To do or in progress","actions")}
    ${metric("Assessment coverage",`${data.coverage.answered}/${data.coverage.total}`,"Topics answered","shield")}</div>
    <div class="dash-grid">
    ${panel("Latest findings", findings.length ? findings.map(finding => record(finding.summary,"From your latest questionnaire",
      tag(labels[finding.severity] || finding.severity) + tag(labels[finding.provenance] || finding.provenance))).join("") :
      empty(latest ? "Your latest answers did not identify a gap in these five topics." : "No assessment findings yet."),"secure","Open Secure")}
    ${panel("Outstanding actions",actions.length ? actions.slice(0,4).map(action => record(action.title,"",tag(labels[action.status]))).join("") :
      empty("You have no outstanding actions."),"actions","View actions")}
    ${panel("Registered digital assets",data.assets.length ? data.assets.slice(0,4).map(asset => record(asset.label,
      [labels[asset.kind], asset.locator].filter(Boolean).join(" · "))).join("") : empty("No assets registered yet."),"assets","View assets")}
    ${panel("Recent activity",recentActivity(3),"history","View activity")}
    ${panel("Improvements", `<div class="group"><strong>Self-reported</strong>${data.improvements.self_reported.length ?
      data.improvements.self_reported.map(title => record(title,"Reported in your latest assessment")).join("") : empty("No changes reported between assessments yet.")}
      <strong>Independently verified</strong>${empty("No independently verified improvements recorded.")}</div>`)}
    ${panel("Services",services.map(([route,label,, , status, graphic]) => `<div class="record"><a class="inline" href="#${route}">${icon(graphic)}${label}</a>${tag(status,label === "Secure")}</div>`).join(""))}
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
  const assessments = [...data.assessments].reverse().map(item => {
    const findings = data.findings.filter(finding => finding.source_ref === item.assessment_id);
    return `<details class="history-item"><summary>Secure self-assessment · ${formatDate(item.recorded_at)}</summary>
      ${findings.length ? findings.map(finding => record(finding.summary,"",tag(labels[finding.provenance]))).join("") :
        empty("Your answers did not identify a gap in these topics.")}</details>`;
  }).join("");
  return `${intro("Activity and incident history","Review your completed assessments and recorded incidents.")}
    <div class="stack">${panel("Assessment history",assessments || empty("No assessments completed yet."))}
    ${panel("Incidents",data.incidents.length ? data.incidents.map(item => record(item.title,"",tag(labels[item.status] || item.status))).join("") :
      empty("No incidents recorded."))}</div>`;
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
    <label class="field">Extra asset name (optional)<input type="text" maxlength="120" name="extra_label" value="${esc(draft.assets?.[0]?.label)}" placeholder="e.g. Stockroom tablet"></label>
    ${select("extra_kind",state.setup.asset_kinds,draft.assets?.[0]?.kind,"Extra asset type",false)}
    <p class="notice field full">Your website, email and storage choices can create your first asset records. You can add more devices or services after setup.</p>`;
  return `<div class="form-page">${intro("Set up your business", "Add a few details about what your team uses. Leave passwords, access keys and recovery codes out of the workspace.")}
    <form id="onboarding" class="card stack"><ol class="step-list" aria-label="Onboarding progress">${steps.map((step,index) =>
      `<li${index === state.step ? ' aria-current="step"' : ""}>${step}</li>`).join("")}</ol><div class="form-grid">${[first,systems,practices][state.step]}</div>
    ${errorBox()}<div class="form-footer">${state.step ? '<button type="button" class="button secondary" data-event="previous">Back</button>' : ""}
    <button type="submit" class="button">${state.step === 2 ? "Create workspace" : "Continue"}</button></div></form></div>`;
}

function assets() {
  const all = state.workspace.assets;
  const selected = state.asset;
  const editor = selected ? `<form class="card stack asset-form" id="asset-form"><h2>${selected.record_id ? "Edit asset" : "Add an asset"}</h2>
    <div class="form-grid"><label class="field">Asset name<input type="text" required name="label" maxlength="120" value="${esc(selected.label)}" placeholder="e.g. Stockroom tablet"></label>
    ${select("kind",state.setup.asset_kinds,selected.kind,"Asset type")}
    <label class="field full${["website","domain"].includes(selected.kind) ? "" : " hidden"}" data-asset-locator>Website hostname
      <input type="text" name="locator" maxlength="261" value="${esc(selected.locator)}" placeholder="example.my"><small>Optional. Use just the hostname.</small></label></div>
    ${errorBox()}<div class="form-footer"><button type="button" class="button secondary" data-event="cancel-asset">Cancel</button>
    <button type="submit" class="button">Save asset</button></div></form>` : "";
  const rows = all.map(asset => `<div class="record" data-asset="${esc(asset.record_id)}"><div><div class="record-title">${esc(asset.label)}</div>
    <p>${esc([labels[asset.kind],asset.locator].filter(Boolean).join(" · "))}</p></div><div class="inline record-actions">
    <button class="button secondary compact" data-event="edit-asset" data-value="${esc(asset.record_id)}" aria-label="Edit ${esc(asset.label)}">Edit</button>
    <button class="button danger compact" data-event="remove-asset" data-value="${esc(asset.record_id)}" aria-label="Remove ${esc(asset.label)}">Remove</button></div></div>`).join("");
  return `${intro("Digital Assets", "Keep a record of the devices, websites and online services your business relies on.")}
    <div class="stack">${selected ? editor : `<div><button class="button" data-event="new-asset">${icon("plus")}Add asset</button></div>`}
    ${panel("Asset registry",rows || empty("No assets registered yet. Add a website, device or online service to get started."))}</div>`;
}

function secure() {
  const latest = state.workspace.assessments.at(-1);
  const questions = state.setup.questionnaire;
  return `${intro("Secure", "Review five day-to-day security practices and get suggested next steps.")}
    <div class="form-page stack"><p class="notice">Results reflect your answers and are labelled self-reported. Website scanning is in development.</p>
    <form id="assessment" class="card stack"><h2>Business security self-assessment</h2>
    ${latest ? `<p class="muted small">Last completed ${formatDate(latest.recorded_at)}. Answer again to record any changes.</p>` : ""}
    ${questions.questions.map(question => `<fieldset class="question"><legend>${esc(question.title)}</legend><p>${esc(question.prompt)}</p>
    <div class="check-grid">${questions.answers.map(answer => `<label class="choice"><input type="radio" required name="${esc(question.key)}" value="${answer}">${labels[answer]}</label>`).join("")}</div></fieldset>`).join("")}
    ${errorBox()}<div class="form-footer"><button class="button" type="submit">Save assessment</button></div></form>
    ${panel("Website security assessment",empty("In development. Website hosts are stored for your records. No scans are run."))}</div>`;
}

function actions() {
  const data = state.workspace;
  const rows = orderedActions(data).map(action => {
    const finding = data.findings.find(item => item.record_id === action.finding_id);
    return `<form class="record action-row" data-action-id="${esc(action.record_id)}"><div><div class="record-title">${esc(action.title)}</div>
      <p>${finding ? `${esc(labels[finding.severity])} priority · ${esc(labels[finding.provenance])}` : "Business action"}</p>${errorBox()}</div>
      <div class="inline">${select("status",["open","in_progress","done"],action.status,"Status")}
      <button class="button secondary compact" type="submit">Save status</button></div></form>`;
  }).join("");
  return `${intro("Action Center", "Track recommended actions and record what your business has completed.")}
    ${panel("Recommended actions",rows || empty("No actions recorded yet. Complete the Secure self-assessment to get recommendations from your answers."),"secure","Open assessment")}`;
}

const upcoming = {
  verify:["Verify","Prepare to review suspicious messages, invoices and screenshots.",[
    ["Email and invoice verification","Review sender details, payment changes and the information needed for an independent check.","verify"],
    ["Screenshot review","Read guidance about suspicious prompts and gather evidence once quarantine is available.","assets"],
  ]],
  recover:["Recover","Plan how to respond to incidents and check what changed after recovery.",[
    ["Incident response","Follow a guided plan for triage, escalation and recovery steps.","recover"],
    ["Evidence-based reassessment","Revisit actions and record independently verified changes when the workflow is available.","actions"],
  ]],
  assistant:["AI Assistant","A future place to ask questions about your business security practices.",[
    ["Guided assistance","Live AI requests are disabled. Your business details stay in the current workspace.","assist"],
  ]],
};
function futurePage(route) {
  const [title, description, items] = upcoming[route];
  return `${intro(title,description)}<p class="notice">These features are in development. Evidence uploads are disabled.</p>
    <div class="two-col public-section">${items.map(([name,copy,graphic]) => `<article class="card body-card">${tile(graphic)}
    <h2>${name}</h2><p class="muted">${copy}</p><div>${tag("In development")}</div></article>`).join("")}</div>`;
}

function settings() {
  const {profile, onboarding: details} = state.workspace;
  const display = [["Business name",profile.display_name],["Business type",profile.sector],["Business size",details.size],
    ["Business website",details.website],["Email platform",details.email],["Cloud storage",details.cloud],
    ["Employee accounts",details.accounts],["Backup practices",details.backups],
    ["Security concerns",details.concerns?.join(", ")]];
  return `${intro("Settings","Review your business profile and choose a display theme.")}
    <div class="two-col">${panel("Business profile",`<dl class="details-list">${display.map(([title,value]) =>
    `<dt>${title}</dt><dd>${esc(value || "Unspecified")}</dd>`).join("")}</dl>`)}
    ${panel("Appearance",`<div class="inline"><p>Switch between light and dark mode.</p>${themeButton()}</div>`)}</div>`;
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
    const pages = {dashboard, assets, secure, actions, settings, history};
    const page = Object.hasOwn(pages,route) ? pages[route]() : Object.hasOwn(upcoming,route) ? futurePage(route) : dashboard();
    app.innerHTML = appShell(route,page);
  }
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
    draft.assets = data.get("extra_label") || data.get("extra_kind") ? [
      {label:data.get("extra_label"),kind:data.get("extra_kind")}
    ] : [];
  }
}

async function mutation(url, method, data, message) {
  const response = await request(url,method,data);
  state.workspace = response.workspace;
  state.notice = message;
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
  const id = button.dataset.value;
  const action = button.dataset.event;
  if (action === "theme") {
    theme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
    for (const toggle of document.querySelectorAll('[data-event="theme"]')) {
      const dark = document.documentElement.dataset.theme === "dark";
      toggle.setAttribute("aria-label", `Switch to ${dark ? "light" : "dark"} theme`);
      toggle.innerHTML = icon(dark ? "sun" : "moon");
    }
  } else if (action === "menu") {
    state.menu = !state.menu;
    document.querySelector(".sidebar").classList.toggle("open",state.menu);
    button.setAttribute("aria-expanded",state.menu);
  } else if (action === "sign-in") {
    runIn(button.closest(".card"),button,async () => {
      await request("/api/dev/sign-in","POST",{account:id});
      state.session = await request("/api/session");
      try { await loadWorkspace(); } catch (error) { state.failure = error.message; }
      navigate(state.workspace ? "dashboard" : "onboarding");
    });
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
  }
});

app.addEventListener("change", event => {
  const field = event.target;
  if (field.name === "platforms" && field.value === "Website") {
    field.form.querySelector("[data-website]").classList.toggle("hidden",!field.checked);
  }
  if (field.name === "kind") {
    const wrapper = field.form.querySelector("[data-asset-locator]");
    wrapper.classList.toggle("hidden",!["website","domain"].includes(field.value));
  }
});

app.addEventListener("submit", event => {
  event.preventDefault();
  const form = event.target;
  const data = Object.fromEntries(new FormData(form));
  runIn(form,event.submitter,async () => {
    if (form.id === "onboarding") {
      captureOnboarding(form);
      if (state.step < 2) {
        state.step += 1;
        render(true);
        return;
      }
      await mutation("/api/onboarding","POST",state.onboarding,"Business workspace created.");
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
      await mutation("/api/assessments","POST",{request_id:state.assessmentId,answers:data},"Assessment saved. Results are self-reported.");
      state.assessmentId = null;
      navigate("dashboard");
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
(async () => {
  try {
    state.session = await request("/api/session");
    if (state.session.authenticated) await loadWorkspace();
  } catch (error) {
    state.failure = error.message;
    state.session ||= {authenticated:false, development:false};
  }
  render();
})();
