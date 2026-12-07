export const language = () => state.assistant.locale === "ms" ? "ms" : "en";
export const tr = (en, ms) => language() === "ms" ? ms : en;
export const date = value => new Intl.DateTimeFormat(language() === "ms" ? "ms-MY" : "en-MY",
  {dateStyle:"medium",timeZone:"Asia/Kuala_Lumpur"}).format(new Date(value));
export const articleId = id => /^[a-z0-9][a-z0-9-]{0,63}$/.test(id || "") ? id : "";
export const serviceNames = {secure:"Secure",verify:"Verify",recover:"Recover"};
export const serviceName = key => Object.hasOwn(serviceNames,key) ? serviceNames[key] : "";
export const localCode = key => Object.hasOwn(labels,key) ? labels[key] : String(key ?? "").replaceAll("_"," ");
export const priorityTag = key => tag(localCode(key));

export function workspaceTarget(value) {
  const routes = ["secure","secure-findings","secure-website","verify","recover","recover-new","services"];
  return typeof value === "string" && (routes.includes(value) ||
    /^(?:recover-case-incident|verify-case-verify)-[0-9a-f]{32}$/.test(value)) ? value : "";
}

export function languagePicker() {
  return `<label class="field cb-language">Language / Bahasa<select data-cb-language aria-label="Language / Bahasa">
    <option value="en"${language() === "en" ? " selected" : ""}>English</option>
    <option value="ms"${language() === "ms" ? " selected" : ""}>Bahasa Malaysia</option></select></label>`;
}

export function englishContent() {
  return language() === "ms" ? '<p class="small muted">Panduan pelayan yang belum diterjemahkan dipaparkan dalam bahasa Inggeris.</p>' : "";
}

export function sourceLabel(value) {
  const entries = {
    self_reported:tr("Self-reported","Dilaporkan sendiri"),
    observed:tr("Observed","Diperhatikan"),
    "observed from submitted fields":tr("Observed in submitted fields","Diperhatikan dalam medan yang dihantar"),
    user_reported:tr("Reported by your business","Dilaporkan oleh perniagaan anda"),
    controlled_demo:tr("Practice website, not your site","Laman latihan, bukan laman anda"),
    inferred:tr("Inferred","Disimpulkan"),
  };
  return Object.hasOwn(entries,value) ? entries[value] : value;
}

export function textList(items, element = "ul", lang = "en") {
  return items?.length ? `<${element} lang="${lang}">${items.map(text => `<li>${esc(text)}</li>`).join("")}</${element}>` : "";
}

const officialPrefixes = [
  "https://www.cybersecurity.my/", "https://www.malaysia.gov.my/", "https://www.pdp.gov.my/",
  "https://knowledge.workspace.google.com/admin/", "https://learn.microsoft.com/en-us/",
];

export function officialReferences(refs) {
  const official = refs.filter(item => typeof item.url === "string" && officialPrefixes.some(prefix => item.url.startsWith(prefix)));
  return official.length ? `<ul lang="en">${official.map(item =>
    `<li><a target="_blank" rel="noopener noreferrer" href="${esc(item.url)}">${esc(item.label)}</a></li>`).join("")}</ul>` : "";
}

export const translations = new Map();

export function articleList(items, locale = "en") {
  return `<ul class="cb-articles">${items.map(item => {
    const id = articleId(item.id);
    if (!id) return "";
    if (locale === "ms") translations.set(id,item);
    return `<li class="record"><div class="stack"><div class="inline">${tag(serviceName(item.module))}
      ${item.urgent ? tag(tr("Urgent guidance","Panduan segera")) : ""}</div>
      <a href="#knowledge-${id}" lang="${locale}" class="record-title">${esc(item.title)}</a>
      <p class="muted" lang="${locale}">${esc(item.summary)}</p></div></li>`;
  }).join("")}</ul>`;
}

function evidenceList(refs) {
  if (!refs?.length) return "";
  const kinds = {secure_issue:"Secure",investigation:"Verify",incident:"Recover"};
  return `<ul class="cb-sources" aria-label="${tr("Evidence sources","Sumber bukti")}">${refs.map(ref => {
    const target = ref.source_provenance === "controlled_demo" ? "secure-website" :
      ref.kind === "secure_issue" ? "secure-findings" :
      ref.kind === "incident" ? workspaceTarget(`recover-case-${ref.id}`) :
      ref.kind === "investigation" ? workspaceTarget(`verify-case-${ref.id}`) : "";
    const kind = Object.hasOwn(kinds,ref.kind) ? kinds[ref.kind] : "";
    const label = [kind,sourceLabel(ref.source_provenance)].filter(Boolean).join(" · ");
    return `<li>${target ? `<a href="#${target}">${esc(label)}</a>` : esc(label)}</li>`;
  }).join("")}</ul>`;
}

export function priorityList(items) {
  return items?.length ? `<ol class="cb-ranked">${items.map(item => {
    const target = workspaceTarget(item.target);
    return `<li><strong lang="en">${esc(item.title)}</strong><p lang="en">${esc(item.reason)}</p>
      ${evidenceList(item.evidence)}${target ? `<a href="#${target}">${tr("Open next step","Buka langkah seterusnya")}</a>` : ""}</li>`;
  }).join("")}</ol>` : "";
}

export function connectionList(items, articles = []) {
  const titles = new Map(articles.map(article => [article.id,article.title]));
  return items?.length ? `<div class="stack">${items.map(item => `<div class="cb-connection stack">
    <div class="inline">${priorityTag(item.priority)}${tag(tr("Rule-based connection","Perkaitan berasaskan peraturan"))}
      ${tag(item.uncertainty === "insufficient" ? tr("Insufficient evidence","Bukti tidak mencukupi") : tr("Limited evidence","Bukti terhad"))}</div>
    <p class="small muted">${esc(item.modules.map(serviceName).filter(Boolean).join(" · "))}</p>
    <p lang="en">${esc(item.statement)}</p><p><strong>${tr("Do first","Buat dahulu")}</strong> <span lang="en">${esc(item.first_step)}</span></p>
    ${evidenceList(item.evidence)}${item.articles?.length ? `<ul class="cb-sources" aria-label="${tr("Related guides","Panduan berkaitan")}">
      ${item.articles.map((id,index) => articleId(id) ? `<li><a href="#knowledge-${id}">
        ${esc(titles.get(id) || tr(`Related guide ${index+1}`,`Panduan berkaitan ${index+1}`))}</a></li>` : "").join("")}</ul>` : ""}
  </div>`).join("")}</div>` : "";
}

export async function submitFeature(form, button, operation) {
  if (form.dataset.cbBusy) return;
  form.dataset.cbBusy = "true";
  await runIn(form,button,operation);
  delete form.dataset.cbBusy;
}
