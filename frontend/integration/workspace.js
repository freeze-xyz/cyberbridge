import {articleList,connectionList,language,priorityList,submitFeature,tr} from "./shared.js";
import {receptionPage,submitReception} from "./receptionist.js";
import {knowledgePage,loadKnowledge,searchKnowledge} from "./knowledge.js";
import {reportPage,generateReport} from "./reports.js";

const stylesheet = document.createElement("link");
stylesheet.rel = "stylesheet";
stylesheet.href = "/integration/workspace.css";
document.head.append(stylesheet);

const additions = [
  ["assistant-receptionist",() => tr("Receptionist","Penyambut tetamu"),"assist"],
  ["knowledge",() => tr("Knowledge library","Pustaka pengetahuan"),"assets"],
  ["reports",() => tr("Security reports","Laporan keselamatan"),"actions"],
];
const handlers = {receptionist:submitReception,knowledge:searchKnowledge,report:generateReport};

// The archive sends the older synthetic scenario field. The selected value,
// approval, request ID and mode are otherwise passed through verbatim.
const originalRequest = window.request;
window.request = function(url,method,data) {
  if (url === "/api/ai/scenario" && method === "POST" && data && Object.hasOwn(data,"module") &&
      !Object.hasOwn(data,"scenario") && Object.hasOwn(state.specialistInfo?.scenarios || {},data.module)) {
    const {module,...fields} = data;
    return originalRequest(url,method,{...fields,scenario:module});
  }
  return originalRequest(url,method,data);
};

const originalRender = window.render;
window.render = function(...args) {
  originalRender(...args);
  mount();
};

let scenarioRefresh;

function mount() {
  if (!state.session?.authenticated || !state.workspace) return;
  const nav = app.querySelector(".sidebar-nav");
  const main = app.querySelector("#main-content");
  if (!nav || !main || nav.querySelector("[data-cb-link]")) return;
  const route = path();
  const section = route.startsWith("knowledge-") ? "knowledge" : route;
  const extension = additions.some(([key]) => key === section);
  if (extension) nav.querySelector('[aria-current="page"]')?.removeAttribute("aria-current");
  for (const [key,label,graphic] of additions) {
    const anchor = document.createElement("a");
    anchor.href = "#" + key;
    anchor.dataset.cbLink = key;
    anchor.innerHTML = icon(graphic);
    anchor.append(label());
    if (section === key) anchor.setAttribute("aria-current","page");
    nav.append(anchor);
  }
  if (extension) {
    main.classList.add("cb-workspace");
    main.lang = language();
    main.innerHTML = section === "assistant-receptionist" ? receptionPage() :
      section === "knowledge" ? knowledgePage(route) : reportPage();
    if (section === "knowledge") loadKnowledge(main);
    return;
  }
  const module = /^(secure|verify|recover)(?:-|$)/.exec(route)?.[1];
  const result = state.specialist?.[module];
  const existing = main.querySelector("[data-specialist-result]");
  if (result && existing) {
    const details = document.createElement("section");
    details.className = "cb-workspace stack";
    const priorities = priorityList(result.priorities);
    const connections = connectionList(result.connections,result.articles);
    details.innerHTML = `${priorities ? `<h3>${tr("Ranked next actions","Tindakan mengikut keutamaan")}</h3>${priorities}` : ""}
      ${connections ? `<h3>${tr("Connections across services","Perkaitan antara perkhidmatan")}</h3>${connections}` : ""}
      ${result.articles?.length ? `<h3>${tr("Related guides","Panduan berkaitan")}</h3>${articleList(result.articles)}` : ""}`;
    if (details.children.length) existing.append(details);
  }
  if (route !== "assistant") return;
  const select = main.querySelector("#specialist-scenario select[name=module]");
  const exposure = state.specialistInfo?.scenarios?.account_exposure;
  if (select && exposure && !select.querySelector('option[value="account_exposure"]')) {
    select.add(new Option(exposure,"account_exposure"));
  } else if (!state.specialistInfo && scenarioRefresh !== state.session) {
    const session = state.session;
    scenarioRefresh = session;
    request("/api/ai").then(info => {
      if (state.session !== session) return;
      state.specialistInfo = info;
      if (path() === "assistant" && !main.querySelector("form:focus-within")) window.render(document.activeElement === main);
    }).catch(() => {});
  }
}

// Handle only forms owned by the extension. Original listeners retain all
// existing forms, including the synthetic Bedrock consent flow.
app.addEventListener("submit",event => {
  const form = event.target;
  const action = form.dataset.cbForm;
  if (!Object.hasOwn(handlers,action)) return;
  event.preventDefault();
  event.stopImmediatePropagation();
  submitFeature(form,event.submitter,() => handlers[action](form));
},true);

app.addEventListener("change",event => {
  const field = event.target;
  if (!field.matches("[data-cb-language]") || !["en","ms"].includes(field.value)) return;
  // The language selector exists only in the extension. Preserve the active
  // draft across its re-render without writing user data to browser storage.
  const form = field.closest("form");
  const draft = form && Object.fromEntries(new FormData(form));
  state.assistant.locale = field.value;
  window.render();
  const next = app.querySelector("[data-cb-language]");
  if (next && draft) {
    for (const [name,value] of Object.entries(draft)) {
      const control = next.form.elements.namedItem(name);
      if (control) control.value = value;
    }
  }
  next?.focus();
});

app.addEventListener("click",event => {
  const button = event.target.closest("[data-cb-print]");
  if (button && !button.hidden && app.querySelector(".cb-workspace .report-sheet")) window.print();
});

mount();
