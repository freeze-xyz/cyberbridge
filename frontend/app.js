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
const severityRank = {critical:0, high:1, medium:2, low:3, informational:4};
const workspaceLinks = [
  ["assets","Digital Assets","assets"],["actions","Action Center","actions"],["knowledge","Knowledge library","assets"],
  ["secure","Secure assessment","shield"],["verify","Manual Verify checks","verify"],["recover","Incident records","recover"],
  ["assistant","Assistant & training","assist"],["assistant-receptionist","Receptionist","assist"],
];
const mainLinks = [
  ["conversation-secure","Secure","shield"],["conversation-verify","Verify","verify"],["conversation-recover","Recover","recover"],
  ["history","History","activity"],["reports","Reports","actions"],["dashboard","My business","building"],["settings","Settings","settings"],
];
const conversationRoutes = ["conversation","conversation-secure","conversation-verify","conversation-recover"];
const services = [
  ["secure", "Secure", "Understand your current practices", "Review the accounts, software and customer information your team relies on. Get practical follow-up actions.", "Assessment available", "shield"],
  ["verify", "Verify", "Check before you trust", "Review a message, compare invoice fields or inspect a link before you act.", "Offline reviews available", "verify"],
  ["recover", "Recover", "Respond and get back on track", "Build a response plan, preserve evidence and follow up on reported incidents.", "Guided playbooks available", "recover"],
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
try { theme(localStorage.getItem("cb-theme") === "light" ? "light" : "dark"); } catch { theme("dark"); }
function themeButton() {
  const dark = document.documentElement.dataset.theme === "dark";
  return `<button type="button" class="icon-button" data-event="theme" aria-label="Switch to ${dark ? "light" : "dark"} theme">${icon(dark ? "sun" : "moon")}</button>`;
}

const auth = cbAuthFactory.create({fetch:(...args) => fetch(...args), location, sessionStorage, crypto});
let production = false;
// Guest access: an isolated fictional workspace for this browser tab, without sign-in. The guest token is
// kept for this tab only (sessionStorage) so a reload keeps the same workspace. Cognito tokens stay in memory.
const guestKey = "cb-guest";
let guestMemory = null;
function guestToken() {
  try { return sessionStorage.getItem(guestKey) || guestMemory; } catch { return guestMemory; }
}
function clearGuest() {
  guestMemory = null;
  try { sessionStorage.removeItem(guestKey); } catch { /* Nothing stored. */ }
}
async function startGuest() {
  const reply = await fetch("/api/guest/session",{method:"POST",credentials:"omit",cache:"no-store",
    headers:{"content-type":"application/json"},body:"{}"});
  const result = await reply.json().catch(() => ({}));
  if (!reply.ok || typeof result.token !== "string") throw new Error(result.error || "Guest access is unavailable. Try again shortly.");
  guestMemory = result.token;
  try { sessionStorage.setItem(guestKey,result.token); } catch { /* Memory only for this page. */ }
}
function endSession() {
  auth.clear();
  if (guestToken()) {
    clearGuest();
    clearWorkspace({authenticated:false,development:false,production:true,guestEnded:true});
    navigate("sign-in");
    return;
  }
  clearWorkspace({authenticated:false, development:false, production:true});
  navigate("sign-in");
}
function authorized(accept, data) {
  const options = {method:"GET", credentials:production ? "omit" : "same-origin", cache:"no-store", headers:{}};
  if (accept) options.headers.accept = accept;
  if (production) {
    const token = auth.token();
    const guest = token ? null : guestToken();
    if (!token && !guest) { endSession(); throw new Error("Your session has ended. Sign in again."); }
    if (token) options.headers.authorization = `Bearer ${token}`;
    else options.headers["x-cyberbridge-guest"] = guest;
  }
  if (data !== undefined) options.headers["content-type"] = "application/json";
  return options;
}
async function send(url, options) {
  if (options.headers?.["x-cyberbridge-guest"] && url.startsWith("/api/")) url = `/api/guest/${url.slice(5)}`;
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
  if (!response.ok) throw Object.assign(new Error(result.error || "This request could not be completed."),
    {status:response.status,code:result.code,field:result.field});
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
    ${state.session?.authenticated ? link("conversation","Workspace","compact") : link("sign-in","Sign in","secondary compact")}</div></div></header>`;
}

function serviceCards() {
  return `<div class="service-grid">${services.map(([, label, title, description, status, graphic]) => `<article class="service-card">
    ${tile(graphic)}<div class="inline"><h3>${label}</h3>${tag(status, label === "Secure")}</div><strong>${title}</strong>
    <p>${description}</p></article>`).join("")}</div>`;
}

// Authored example; no API request and no saved user turns.
function editorialConversation(locale = "en") {
  const ms = locale === "ms";
  const prompt = "Help me figure out how to grow my business and make smarter decisions.";
  const answer = ms
    ? "Mari kita mulakan dengan asas. Bahagian manakah perniagaan anda yang paling bergantung pada alat digital — pembayaran, rekod pelanggan atau laman web? Kita boleh memetakan sistem tersebut, mengenal pasti risiko dan menyusun pelan tindakan yang praktikal."
    : "Let's start with the foundations. Which part of your business depends most on digital tools — payments, customer records, or your website? We can map those systems, identify the risks that could interrupt growth, and turn them into a practical action plan.";
  const first = ms ? answer.split(" Kita boleh ")[0] : answer.split(" We can ")[0];
  const second = ms ? "Kita boleh " + answer.split(" Kita boleh ")[1] : "We can " + answer.split(" We can ")[1];
  return `<section class="pc-stage" aria-label="${ms?"Contoh perbualan CyberBridge":"CyberBridge example conversation"}" data-chat-state="closed" data-thinking-label="${ms?"Menyediakan contoh":"Preparing example response"}">
  <div class="pc-closed-copy">
    <span class="pc-eyebrow">CYBERBRIDGE / AI</span>
    <div class="pc-title">${ms?"Pembantu AI":"AI Assistant"}</div>
    <p class="pc-note">${ms?"Contoh ilustrasi — bukan respons langsung.":"Illustrative conversation — not a live response."}</p>
  </div>
  <button class="pc-launch-action" data-chat-launch type="button" aria-expanded="false">
    <span class="pc-open-label">${ms?"Buka perbualan":"Open conversation"}</span><span class="pc-launch-icon" aria-hidden="true">${icon("shield")}<span class="pc-tiny">••</span></span>
  </button>
  <button class="pc-replay-closed" type="button" data-chat-replay>↻ ${ms?"Ulang":"Replay"}</button>
  <section class="pc-window" data-chat-window aria-hidden="true" inert aria-label="${ms?"Contoh perbualan":"Example conversation"}">
    <header class="pc-header"><div class="pc-header-main"><span class="pc-avatar" aria-hidden="true">${icon("shield")}</span><div><div class="pc-header-title">CyberBridge / AI</div><p class="pc-note">${ms?"Contoh ilustrasi — bukan respons langsung.":"Illustrative conversation — not a live response."}</p></div></div>
      <div class="pc-header-actions"><button class="pc-action" type="button" data-chat-replay aria-label="${ms?"Ulang contoh":"Replay example"}" title="Replay">↻</button><button class="pc-action" type="button" data-chat-close aria-label="${ms?"Tutup perbualan":"Close conversation"}" title="Close">×</button></div>
    </header>
    <div class="pc-log" data-chat-log role="log" aria-live="polite" aria-label="${ms?"Perbualan contoh":"Example messages"}"></div>
    <footer class="pc-footer"><span class="pc-composer">${ms?"Contoh panduan keselamatan":"Example conversation · business security"}</span><button class="pc-action pc-replay-action" data-chat-replay type="button" aria-label="${ms?"Ulang contoh":"Replay example"}" title="Replay">↻ ${ms?"Ulang":"Replay"}</button></footer>
  </section>
  <div data-chat-source hidden><p data-chat-message="user">${esc(prompt)}</p><p data-chat-message="assistant">${esc(first)}</p><p data-chat-message="assistant">${esc(second)}</p></div>
</section>`;
}

function publicPage(route) {
  const start = state.session?.authenticated ? "conversation" : "register";
  if (route === "home") return `<section class="hero"><div class="wrap"><div class="hero-copy">
    <span class="eyebrow">For Malaysian small businesses</span><h1>Cybersecurity you can <em>act on.</em></h1>
    <p>Understand the risks around your business accounts, files and website. Get practical next steps in a workspace your team can use without a security specialist.</p>
    <div class="inline">${link(start,"Open your workspace")}${link("how","See how it works","ghost")}</div>
    </div><div class="hero-conversation">${editorialConversation()}</div></div><div class="wrap hero-index" aria-hidden="true"><span>CB / 01</span><span>SECURE &nbsp; · &nbsp; VERIFY &nbsp; · &nbsp; RECOVER</span><span>MY</span></div></section>
    <section class="wrap capability-section"><aside class="hero-visual" aria-label="Workspace capabilities"><div class="visual-header"><strong>Business security workspace</strong><span class="tag">CyberBridge</span></div>
    ${[["assets","Your digital assets","Keep track of the systems your business relies on"],
      ["shield","Security self-assessment","See where your reported practices need attention"],
      ["actions","Recommended actions","Follow up on practical steps and track progress"]].map(([graphic,title,description]) =>
      `<div class="visual-row">${tile(graphic)}<div><strong>${title}</strong><small>${description}</small></div></div>`).join("")}
    </aside></section><section class="public-section wrap"><h2>Protect the business you already run</h2>
    <p class="intro">Use a single business profile and asset list across Secure, Verify and Recover.</p>${serviceCards()}</section>`;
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
    <p>You are signed in.</p><div>${link("conversation","Continue to workspace")}</div></div></section>`;
  return `<section class="wrap auth"><div class="card stack"><span class="eyebrow">${registering ? "Get started" : "Welcome back"}</span>
    <h1>${registering ? "Set up a business workspace" : "Sign in to CyberBridge"}</h1>
    ${production ? `<p class="notice">CyberBridge beta is invite-only. Use made-up business information only. Your administrator creates your account and sends a temporary password by email.</p>
    <p class="small muted">Reloading or closing this tab clears your session here. Sign in again to reopen your saved workspace.</p>
    ${state.session?.guestEnded ? `<p class="notice" role="status">Your guest session ended. A new guest demo starts with an empty workspace.</p>
    <div><button class="button secondary" data-event="restart-guest">Start a new guest demo</button></div>` : ""}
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
  state.notice = "";
  const active = route === "assistant-receptionist" ? route :
    /^(secure|verify|recover|assistant|knowledge)-/.exec(route)?.[1] || route;
  const navLink = ([href,label,graphic]) => `<a href="#${href}"${current(active,href)}>${icon(graphic)}${label}</a>`;
  return `<div class="app-shell"><aside class="sidebar${state.menu ? " open" : ""}" id="workspace-menu">${brand()}
    <div class="workspace-label">${tile("building")}<strong>${esc(workspace?.profile.display_name || "Set up your business")}</strong></div>
    <nav class="sidebar-nav" aria-label="Workspace">
    <button type="button" class="cb-new-chat" data-chat-action="new">${icon("plus")} New conversation</button>
    ${mainLinks.map(navLink).join("")}
    <details class="cb-workspace-links"${workspaceLinks.some(([href]) => href === active) ? " open" : ""}>
      <summary>Manual tools</summary>${workspaceLinks.map(navLink).join("")}
    </details></nav>
    <div class="sidebar-footer"><a href="#home" class="button secondary compact">Website home</a></div></aside>
    <div class="main-shell"><header class="app-header"><div class="inline">
    <button class="icon-button menu-toggle" data-event="menu" aria-controls="workspace-menu" aria-expanded="${state.menu}" aria-label="Workspace navigation">${icon("menu")}</button>
    ${tag(state.session?.development ? "Local workspace" : "Business workspace", true)}</div>
    <div class="inline">${themeButton()}${state.session?.development || production ? '<button class="button compact secondary" data-event="sign-out">Sign out</button>' : ""}</div></header>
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
    <section class="dash-hero"><div><span class="eyebrow">Next action</span><h2>${next[0]}</h2><p>${esc(next[1])}</p></div>${link(next[2],next[3])}</section>
    <div class="stack"><div class="cards" aria-label="Workspace summary">
    ${metric("Registered assets",data.assets.length,"In your asset registry","assets")}
    ${metric("Open actions",actions.length,"To do or in progress","actions")}
    ${metric("Assessment coverage",`${coverage.answered}/${coverage.total}`,
    coverage.unknown === undefined ? "Topics answered" : `${coverage.unknown} unknown · ${coverage.not_applicable} not applicable${coverage.pending ? ` · ${coverage.pending} awaiting answers` : ""}`,"shield")}</div>
    <div class="dash-grid">
    ${panel("Latest findings", findings.length ? findings.map(finding => record(finding.summary,
      labels[data.finding_statuses[finding.record_id]] || "From your latest questionnaire",
      tag(labels[finding.severity] || finding.severity) + tag(labels[finding.provenance] || finding.provenance))).join("") :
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
    ${panel("Services",services.map(([route,label,, , status, graphic]) => `<div class="record"><a class="inline" href="#${route}">${icon(graphic)}${label}</a>${tag(status,true)}</div>`).join(""))}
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
    <div class="stack">${panel("Recent conversation",`<p>Open your latest available conversation in this workspace.</p>`,
      "conversation","Resume conversation")}
    ${panel("Assessment history",assessments || empty("No assessments completed yet."))}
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
    ${select("importance",["standard","essential"],selected.importance || "standard","Importance to your business")}
    <label class="field full${["website","domain"].includes(selected.kind) ? "" : " hidden"}" data-asset-locator>Website hostname
      <input type="text" name="locator" maxlength="261" value="${esc(selected.locator)}" placeholder="example.my"><small>Optional. Use just the hostname.</small></label></div>
    ${errorBox()}<div class="form-footer"><button type="button" class="button secondary" data-event="cancel-asset">Cancel</button>
    <button type="submit" class="button">Save asset</button></div></form>` : "";
  const rows = all.map(asset => `<div class="record" data-asset="${esc(asset.record_id)}"><div><div class="record-title">${esc(asset.label)}</div>
    <p>${esc([labels[asset.kind],asset.locator,asset.importance === "essential" ? "Essential" : null].filter(Boolean).join(" · "))}</p></div><div class="inline record-actions">
    <button class="button secondary compact" data-event="edit-asset" data-value="${esc(asset.record_id)}" aria-label="Edit ${esc(asset.label)}">Edit</button>
    <button class="button danger compact" data-event="remove-asset" data-value="${esc(asset.record_id)}" aria-label="Remove ${esc(asset.label)}">Remove</button></div></div>`).join("");
  return `${intro("Digital Assets", "Keep a record of the devices, websites and online services your business relies on.")}
    <div class="stack">${selected ? editor : `<div><button class="button" data-event="new-asset">${icon("plus")}Add asset</button></div>`}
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
  return `${intro("Secure", "Review business practices, act on findings and record what changes.")}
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
    <summary><span>${esc(item.title)}</span><span class="inline">${tag(labels[item.priority])}${tag(labels[item.status] || item.status)}</span></summary>
    <div class="stack finding-content"><div class="two-col"><div><h3>What was reported</h3><p>${esc(item.observed)}</p></div>
    <div><h3>Why it matters</h3><p>${esc(item.why)}</p></div></div>
    <dl class="details-list"><dt>Affected asset</dt><dd>${esc(item.asset_label || "Business-wide")}</dd>
    <dt>Provenance</dt><dd>Self-reported</dd><dt>Latest response</dt><dd>${esc(labels[item.last_answer])}</dd>
    <dt>Priority rationale</dt><dd>${esc(item.reason)}</dd><dt>Uncertainty</dt><dd>Reported by the business. Account settings have not been independently verified.</dd>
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
  return `<div class="stack"><p class="notice">${fixture_available ?
    "The local fixture shows controlled HTTP and TLS observations. Registered business websites are never scanned." :
    esc(state.secure.website_check?.message || "Website checks are not available in this release. CyberBridge does not scan business websites.")}</p>
    ${fixture_available ? `<form id="website-check" class="card stack"><h2>Check the demonstration website</h2>
    <label class="field">Demonstration profile<select name="profile" aria-label="Demonstration profile"><option value="before">Before changes</option>
    <option value="after">After changes</option></select></label><label class="choice"><input type="checkbox" name="authorized" required>
    I authorize a read-only check of the built-in demonstration site.</label>${errorBox()}<div><button class="button" type="submit">Run website check</button></div></form>` : ""}
    ${websiteAssessment(state.secure.website_assessment)}
    ${fixture_available || latest ? panel("Website check results",latest ? `<p class="muted small">${esc(latest.profile === "before" ? "Before changes" : "After changes")} · ${formatDate(latest.recorded_at)} · Controlled demonstration</p>
    ${rows}<p class="notice">A missing header describes one response. It does not prove an exploitable vulnerability.</p>` : empty("Run the before profile, then the after profile to compare observations.")) : ""}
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
    ${errorBox()}<div><button class="button" type="submit">Save screenshot</button></div></form>` : empty("Screenshot uploads are unavailable in this workspace.");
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
  return `${intro("Action Center", "Work through prerequisites and urgent actions, then record what your business has completed.")}
    ${panel("Recommended actions",rows || empty("No actions recorded yet. Complete the Secure self-assessment to get recommendations from your answers."),"secure","Open assessment")}`;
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

// Local illustrative chat only. No network, no real AI request.
// A single cancellable timeline drives launcher, open, messages and collapse.
function mountPremiumChat(root) {
  const one = s => root.querySelector(s);
  const launcher=one("[data-chat-launch]"), panel=one("[data-chat-window]"),
    close=one("[data-chat-close]"), log=one("[data-chat-log]"), template=one("[data-chat-source]");
  if(!launcher || !panel || !close || !log || !template) return ()=>{};
  const media=window.matchMedia?.("(prefers-reduced-motion: reduce)");
  const reduced=()=>media?.matches===true;
  const css=window.getComputedStyle?.(root);
  const ms=(name,fallback)=>{
    const raw=css?.getPropertyValue(name).trim()||"";
    const value=parseFloat(raw);
    return Number.isFinite(value)?Math.max(0,(raw.endsWith("ms")?value:value*1000)):fallback;
  };
  const clock={intro:ms("--pc-intro",780),open:ms("--pc-open",710),close:ms("--pc-close",420),
    user:ms("--pc-user",350),typeMin:ms("--pc-type-min",700),typeMax:ms("--pc-type-max",1000),
    delayMin:ms("--pc-delay-min",600),delayMax:ms("--pc-delay-max",1400)};
  const messages=[...template.querySelectorAll("[data-chat-message]")].map(el=>({side:el.dataset.chatMessage,text:el.textContent}));
  let epoch=0, timer=0, frame=0, destroyed=false, opened=false;
  const listeners=[];
  const listen=(node,event,fn)=>{node?.addEventListener(event,fn);listeners.push(()=>node?.removeEventListener(event,fn));};
  const stop=()=>{epoch++;window.clearTimeout(timer);window.cancelAnimationFrame?.(frame);timer=frame=0;};
  const after=(fn,delay,run=epoch)=>{
    timer=window.setTimeout(()=>{if(!destroyed && run===epoch)fn();},reduced()?0:delay);
  };
  const rand=(a,b)=>Math.round(a+Math.random()*(b-a));
  function scroll(smooth=true) {
    if(frame) return;
    frame=window.requestAnimationFrame(()=>{
      frame=0;
      if(destroyed || !opened) return;
      if(typeof log.scrollTo==="function") log.scrollTo({top:log.scrollHeight,behavior:smooth&&!reduced()?"smooth":"auto"});
      else log.scrollTop=log.scrollHeight;
    });
  }
  function setOpen(value) {
    opened=value;
    root.dataset.chatState=value?"open":"closed";
    launcher.setAttribute("aria-expanded",String(value));
    launcher.disabled=value;
    panel.setAttribute("aria-hidden",String(!value));
    panel.inert=!value;
  }
  function bubble(item,typing=false) {
    const row=document.createElement("div");
    row.className="pc-row pc-"+item.side;
    const b=document.createElement("div");
    b.className="pc-bubble";
    if(typing) {
      b.classList.add("pc-typing");
      b.setAttribute("aria-label",root.dataset.thinkingLabel||"Preparing example response");
      for(let i=0;i<3;i++){const dot=document.createElement("i");dot.setAttribute("aria-hidden","true");b.append(dot);}
    } else b.textContent=item.text;
    row.append(b);
    return {row,b};
  }
  // FLIP: measure only at message boundaries; transforms move old rows, never
  // continuously read/write layout during animation. Reserve each text's size.
  function insert(item,typing=false) {
    const existing=[...log.children];
    const oldY=(!reduced()&&existing.length)?existing.map(el=>el.getBoundingClientRect().top):[];
    const entry=bubble(item,typing);
    log.append(entry.row);
    const newY=oldY.length?existing.map(el=>el.getBoundingClientRect().top):[];
    if(oldY.length) existing.forEach((el,i)=>{
      const delta=oldY[i]-newY[i];
      if(Math.abs(delta)>1 && typeof el.animate==="function")
        el.animate([{transform:"translateY("+delta+"px)"},{transform:"translateY(0)"}],{duration:clock.user,easing:"cubic-bezier(.22,1,.36,1)"});
    });
    scroll();
    return entry;
  }
  function reveal(entry,text,done) {
    if(reduced()){entry.b.textContent=text;done();return;}
    entry.b.textContent="";
    // The size of the final message is reserved: no growing bubble per word.
    const reserve=document.createElement("span"), typed=document.createElement("span");
    reserve.className="pc-reserve";reserve.setAttribute("aria-hidden","true");reserve.textContent=text;
    typed.className="pc-typed";typed.setAttribute("aria-hidden","true");
    const full=document.createElement("span");full.className="pc-sr";full.textContent=text;
    entry.b.append(reserve,typed,full);
    const words=text.match(/\S+\s*/g)||[];
    let i=0;
    const next=()=>{
      if(i>=words.length){entry.b.textContent=text;done();return;}
      typed.textContent+=words[i++];
      after(next,24+(i%5)*6);
    };
    next();
  }
  function runMessages(index=0) {
    if(index>=messages.length){root.dataset.chatComplete="true";return;}
    const item=messages[index];
    const next=()=>after(()=>runMessages(index+1),rand(clock.delayMin,clock.delayMax));
    if(reduced()){insert(item);next();return;}
    if(item.side==="assistant"){
      const entry=insert(item,true);
      after(()=>{
        const from=entry.b.getBoundingClientRect();
        entry.b.classList.remove("pc-typing");
        entry.b.removeAttribute("aria-label");
        entry.row.dataset.morph="true";
        reveal(entry,item.text,next);
        const to=entry.b.getBoundingClientRect();
        if(to.width && to.height && typeof entry.b.animate==="function") {
          entry.b.animate([{transform:"scale("+from.width/to.width+","+from.height/to.height+")",opacity:.65,transformOrigin:"bottom left"},
            {transform:"scale(1)",opacity:1,transformOrigin:"bottom left"}],
            {duration:clock.user,easing:"cubic-bezier(.22,1,.36,1)"});
        }
        scroll();
      },rand(clock.typeMin,clock.typeMax));
    } else {
      const entry=insert(item);
      reveal(entry,item.text,next);
    }
  }
  function open(focus=true) {
    stop();log.replaceChildren();delete root.dataset.chatComplete;
    setOpen(true);root.dataset.chatIntro="done";
    if(focus) close.focus({preventScroll:true});
    if(reduced()){for(const item of messages)insert(item);root.dataset.chatComplete="true";return;}
    after(()=>runMessages(),clock.open);
  }
  function collapse(focus=true) {
    stop();setOpen(false);delete root.dataset.chatComplete;
    if(focus) launcher.focus({preventScroll:true});
    after(()=>{log.replaceChildren();root.dataset.chatIntro="done";},clock.close);
  }
  function replay() {
    stop();setOpen(false);log.replaceChildren();delete root.dataset.chatComplete;
    root.dataset.chatIntro="reset";
    // Separate frames permit CSS intro to restart without forced reflow.
    if(reduced()){open(true);return;}
    frame=window.requestAnimationFrame(()=>{frame=window.requestAnimationFrame(()=>{
      frame=0;if(destroyed)return;
      root.dataset.chatIntro="run";after(()=>open(true),clock.intro);
    });});
  }
  const onPreference=()=>{
    if(reduced()){
      stop();
      if(opened){log.replaceChildren();for(const item of messages)insert(item);root.dataset.chatComplete="true";}
      else root.dataset.chatIntro="done";
    }
  };
  listen(launcher,"click",()=>open(true));listen(close,"click",()=>collapse(true));
  for(const button of root.querySelectorAll("[data-chat-replay]"))listen(button,"click",replay);
  listen(root,"keydown",event=>{if(event.key==="Escape"&&opened){event.preventDefault();collapse(true);}});
  media?.addEventListener?.("change",onPreference);
  setOpen(false);root.dataset.chatIntro=reduced()?"done":"run";
  return ()=>{destroyed=true;stop();media?.removeEventListener?.("change",onPreference);listeners.forEach(fn=>fn());};
}

let premiumChatCleanup = () => {};
function refreshPremiumChat() {
  premiumChatCleanup();
  const disposers=[...document.querySelectorAll(".pc-stage")].map(mountPremiumChat);
  premiumChatCleanup=()=>disposers.forEach(dispose=>dispose());
}

// Motion is local-only and decorative. Real assistant messages and evidence
// are not generated, altered or delayed by the motion layer.
const editorialMotion = (() => {
  let cleanup = () => {}, sequence = 0, previous = null;
  const preference = window.matchMedia?.("(prefers-reduced-motion: no-preference)");
  const canMove = () => preference?.matches === true;
  preference?.addEventListener?.("change", () => { if (!canMove()) { sequence++; cleanup(); } });
  function atmosphere(hero) {
    if (!hero || typeof window.requestAnimationFrame !== "function") return null;
    const canvas = document.createElement("canvas");
    canvas.className = "cb-atmosphere";
    canvas.setAttribute("aria-hidden", "true");
    const ctx = canvas.getContext?.("2d");
    if (!ctx) return null;
    hero.append(canvas);
    let frame = 0, started = null, finished = false, w = 0, h = 0;
    const points = Array.from({length:28}, (_, i) => ({
      x: .08 + ((i * 47 + 19) % 89) / 105,
      y: .08 + ((i * 31 + 13) % 85) / 100,
      phase: i * 1.71
    }));
    const links = [];
    points.forEach((a, i) => points.slice(i+1).forEach((b,j) => {
      const d = Math.hypot((a.x-b.x)*1.25,a.y-b.y);
      if (d > .09 && d < .29) links.push([i,i+j+1]);
    }));
    function measure() {
      const rect=hero.getBoundingClientRect();
      const width=Math.max(1,Math.round(rect.width)), height=Math.max(1,Math.round(rect.height));
      if(w===width && h===height) return;
      w=width;h=height;
      const ratio=Math.min(window.devicePixelRatio || 1,1.5,1800/w);
      canvas.width=Math.max(1,Math.round(w*ratio));
      canvas.height=Math.max(1,Math.round(h*ratio));
      ctx.setTransform(canvas.width/w,0,0,canvas.height/h,0,0);
    }
    measure();
    const resize=typeof window.ResizeObserver==="function"?new window.ResizeObserver(measure):null;
    if(resize) resize.observe(hero); else window.addEventListener?.("resize",measure);
    function end() {
      if (finished) return;
      finished = true;
      window.cancelAnimationFrame(frame);
      resize?.disconnect();
      if(!resize) window.removeEventListener?.("resize",measure);
      canvas.remove();
    }
    function draw(now) {
      if (finished) return;
      if (!canMove() || !hero.isConnected || document.hidden) { end(); return; }
      started ??= now;
      const ms = now-started;
      if (ms >= 4650) { end(); return; }
      ctx.clearRect(0,0,w,h);
      const t = ms/1000;
      const fade = Math.min(1,ms/420,(4650-ms)/1050);
      const glowX=w*(.63+.15*Math.sin(t*.85)), glowY=h*.54;
      const glow=ctx.createRadialGradient(glowX,glowY,0,glowX,glowY,Math.min(w,h)*.8);
      glow.addColorStop(0,"rgba(177,196,226,"+(.14*fade)+")");
      glow.addColorStop(1,"rgba(177,196,226,0)");
      ctx.fillStyle=glow; ctx.fillRect(0,0,w,h);
      const nodes = points.map(p => ({
        x:w*p.x + Math.sin(t*.6+p.phase)*8,
        y:h*p.y + Math.cos(t*.65+p.phase)*7
      }));
      ctx.lineWidth = 1;
      for (let i=0;i<links.length;i++) {
        const [a,b] = links[i].map(n => nodes[n]);
        const reveal = Math.max(0,Math.min(1,(ms-i*12)/520));
        if (!reveal) continue;
        const x=a.x+(b.x-a.x)*reveal, y=a.y+(b.y-a.y)*reveal;
        ctx.strokeStyle = "rgba(177,196,226,"+(.22*fade)+")";
        ctx.beginPath(); ctx.moveTo(a.x,a.y); ctx.lineTo(x,y); ctx.stroke();
        if (i%4===0 && reveal===1) {
          const phase=(t*.53+i*.17)%1;
          const px=a.x+(b.x-a.x)*phase, py=a.y+(b.y-a.y)*phase;
          ctx.fillStyle="rgba(213,186,229,"+(.93*fade*Math.sin(Math.PI*phase))+")";
          ctx.beginPath(); ctx.arc(px,py,2,0,Math.PI*2); ctx.fill();
        }
      }
      nodes.forEach((p,i) => {
        const pulse=.4+.6*(.5+.5*Math.sin(t*2+points[i].phase));
        ctx.fillStyle="rgba(177,196,226,"+(.66*fade*pulse)+")";
        ctx.beginPath(); ctx.arc(p.x,p.y,1.8+pulse,0,Math.PI*2); ctx.fill();
      });
      // Decorative orbit and satellites run around the sides of the hero.
      // They have no relationship to real security scans or records.
      const cx=w*.77, cy=h*.51, size=Math.min(w,h)*.64;
      if (w>680) {
        for (let i=0;i<2;i++) {
          const rx=Math.min(w*.25,size*(1.1+i*.24)), ry=size*(.72+i*.22);
          const tilt=-.15+i*.26;
          ctx.strokeStyle="rgba(177,196,226,"+(.16*fade)+")";
          ctx.beginPath(); ctx.ellipse(cx,cy,rx,ry,tilt,0,Math.PI*2); ctx.stroke();
          for (let j=0;j<3;j++) {
            const angle=(t*(i?-1.05:1.25)+j*Math.PI*2/3+i)*1.1;
            const px=rx*Math.cos(angle), py=ry*Math.sin(angle);
            const x=cx+px*Math.cos(tilt)-py*Math.sin(tilt),y=cy+px*Math.sin(tilt)+py*Math.cos(tilt);
            ctx.fillStyle="rgba(213,186,229,"+(.9*fade)+")";
            ctx.beginPath();ctx.arc(x,y,3,0,Math.PI*2);ctx.fill();
            ctx.fillStyle="rgba(177,196,226,"+(.16*fade)+")";
            ctx.beginPath();ctx.arc(x,y,8,0,Math.PI*2);ctx.fill();
          }
        }
      }
      for (let i=0;i<3;i++) {
        const phase=(t*.32+i/3)%1;
        ctx.strokeStyle="rgba(213,186,229,"+(.12*(1-phase)*fade)+")";
        ctx.beginPath(); ctx.arc(cx,cy,phase*size+8,0,Math.PI*2); ctx.stroke();
      }
      frame=window.requestAnimationFrame(draw);
    }
    frame=window.requestAnimationFrame(draw);
    return end;
  }

  function refresh(route) {
    sequence++;
    cleanup();
    const main = document.querySelector("#main-content");
    if (!main || !canMove()) return;
    const generation=sequence, disposers=[];
    const currentScreen={route, ready:!!state.session, workspace:!!state.workspace,
      step:!state.workspace?state.step:null,lastTurn:state.assistant?.turns?.at(-1)};
    const changed=!previous || previous.route!==route || previous.ready!==currentScreen.ready
      || previous.workspace!==currentScreen.workspace;
    const stepChanged=previous && previous.step!==currentScreen.step;
    const newTurn=currentScreen.lastTurn && previous?.lastTurn!==currentScreen.lastTurn;
    previous=currentScreen;
    function stamp(target, order=0) {
      target.dataset.editorialReveal="visible";
      target.dataset.motionOrder=String(Math.min(order,4));
    }
    const observer=typeof window.IntersectionObserver==="function" ? new window.IntersectionObserver((entries, source)=>{
      if (generation!==sequence) return;
      let index=0;
      for(const entry of entries) if(entry.isIntersecting && entry.target.isConnected) {
        stamp(entry.target,index++); source.unobserve(entry.target);
      }
    },{threshold:.04}) : null;
    if (observer) disposers.push(()=>observer.disconnect());
    if(changed || route==="home") {
      main.dataset.editorialScene="enter";
      let index=0;
      for(const target of main.querySelectorAll(".capability-section,.public-section > h2,.public-section > .intro,.page-intro,.public-detail > h1,.service-card,.dash-hero,.card")) {
        if(target.parentElement?.closest(".card")) continue;
        const rect=target.getBoundingClientRect();
        if(rect.top<window.innerHeight && rect.bottom>0) stamp(target,index++%5);
        else if(observer) observer.observe(target);
        else stamp(target,index++%5);
      }
      const brand=document.querySelector(".brand-mark");
      if(brand) brand.dataset.motionBrand="true";
      if(route==="home") {
        const stop=atmosphere(main.querySelector(".hero"));
        if(stop) disposers.push(stop);
      }
    } else if(stepChanged) main.dataset.editorialStep="true";
    if(newTurn || changed) {
      const turn=main.querySelector?.("[role=log] .conversation-exchange:last-child");
      if(turn) turn.dataset.motionResponse="true";
    }
    cleanup=()=>{for(const dispose of disposers)dispose();};
  }
  return {refresh};
})();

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
    const page = route === "verify" || route.startsWith("verify-") ? verifyPage(route) :
      route === "recover" || route.startsWith("recover-") ? recoverPage(route) : route.startsWith("secure-") ? secure() :
      route === "assistant" || route.startsWith("assistant-") ? assistantPage(route) :
      conversationRoutes.includes(route) ? "" : Object.hasOwn(pages,route) ? pages[route]() : dashboard();
    app.innerHTML = appShell(route,page);
  }
  try { refreshPremiumChat(); } catch { /* Optional example widget. */ }
  try { editorialMotion.refresh(route); } catch { /* Optional presentational motion. */ }
  showFixtures();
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
  const session = state.session;
  const response = await request(url,method,data);
  const chatAction = url.startsWith("/api/chat/");
  const refreshSecure = chatAction || !state.secure || url.startsWith("/api/assets") || url.startsWith("/api/actions");
  const refreshResponse = chatAction || !state.response || url.startsWith("/api/actions") || url === "/api/secure/assessments";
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
  } else if (action === "specialist-explain") {
    runIn(button.closest(".card"),button,async () => {
      state.specialist = {...state.specialist, [id]: await request("/api/ai/explain","POST",{module:id})};
      render();
    });
  } else if (action === "restart-guest" && production && state.session?.guestEnded) {
    runIn(button.closest(".card"),button,async () => {
      await startGuest();
      state.session = await request("/api/session");
      await loadWorkspace();
      navigate("conversation");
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
      navigate(state.workspace ? "conversation" : "onboarding");
    });
  } else if (action === "sign-out" && production) {
    if (guestToken()) { clearGuest(); location.reload(); }  // Ends this guest workspace; a fresh one starts.
    else auth.signOut();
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
      const body = {module:data.module, mode: data.approved === "on" ? "live_synthetic" : "rule_based"};
      if (body.mode === "live_synthetic") Object.assign(body,{request_id:requestId(), approved:true});
      state.specialistScenario = await request("/api/ai/scenario","POST",body);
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
      await mutation("/api/onboarding","POST",state.onboarding,"Business workspace created.");
      navigate("conversation");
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
      if (!auth.signedIn && location.hash !== "#sign-in") {
        // No sign-in needed: reuse this tab's guest workspace or start a new one.
        if (!guestToken()) await startGuest();
        try { state.session = await request("/api/session"); }
        catch (error) {
          if (error.status !== 401) throw error;
          clearGuest();
          await startGuest();
          state.session = {...await request("/api/session"),renewed:true};
        }
      } else {
        state.session = auth.signedIn ? await request("/api/session") : {authenticated:false, development:false, production:true};
      }
      if (outcome === "signed-in") navigate("conversation");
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
