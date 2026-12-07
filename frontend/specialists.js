"use strict";
/* Secure, Verify and Recover specialist explanations. Workspace explanations are rule-based on the server.
   Only code-owned synthetic scenarios can use the live model, and only after deployment approval and consent. */
const specialistTitles = {secure:"Secure specialist", verify:"Verify specialist", recover:"Recover specialist"};
const sectionTitles = {evidence_interpretation:"What the evidence shows", business_impact:"Business impact",
  contextual_risk:"How the risks connect", recommendations:"Recommended next steps"};
const officialPrefixes = [
  "https://www.cybersecurity.my/", "https://www.malaysia.gov.my/", "https://www.pdp.gov.my/",
  "https://knowledge.workspace.google.com/admin/", "https://learn.microsoft.com/en-us/",
];
const articleTranslations = new Map();
const articleId = id => /^[a-z0-9][a-z0-9-]{0,63}$/.test(id || "") ? id : "";
const serviceNames = {secure:"Secure",verify:"Verify",recover:"Recover"};
const serviceName = key => Object.hasOwn(serviceNames,key) ? serviceNames[key] : "";

function workspaceTarget(value) {
  const allowed = ["secure","secure-findings","secure-website","verify","recover","recover-new","services"];
  return allowed.includes(value) || /^(?:recover-case-incident|verify-case-verify)-[0-9a-f]{32}$/.test(value) ? value : "";
}

function textList(items, element = "ul", lang = "en") {
  return items?.length ? `<${element} lang="${lang}">${items.map(text => `<li>${esc(text)}</li>`).join("")}</${element}>` : "";
}

function officialReferences(refs) {
  const verified = refs.filter(item => officialPrefixes.some(prefix => item.url.startsWith(prefix)));
  return verified.length ? `<ul lang="en">${verified.map(item =>
    `<li><a target="_blank" rel="noopener noreferrer" href="${esc(item.url)}">${esc(item.label)}</a></li>`).join("")}</ul>` : "";
}

function articleList(articles, language = "en") {
  return `<ul class="article-list">${articles.map(item => {
    const id = articleId(item.id);
    if (!id) return "";
    if (language === "ms") articleTranslations.set(id,item);
    return `<li class="article-list-item"><div class="inline">${tag(serviceName(item.module))}
      ${item.urgent ? tag(tr("Urgent guidance","Panduan segera")) : ""}</div>
      <a href="#knowledge-${id}" lang="${language}">${esc(item.title)}</a><p class="muted" lang="${language}">${esc(item.summary)}</p></li>`;
  }).join("")}</ul>`;
}

function sourceLabel(provenance) {
  const values = {
    self_reported:tr("Self-reported","Dilaporkan sendiri"),
    observed:tr("Observed","Diperhatikan"),
    "observed from submitted fields":tr("Observed in submitted fields","Diperhatikan dalam medan yang dihantar"),
    user_reported:tr("Reported by your business","Dilaporkan oleh perniagaan anda"),
    controlled_demo:tr("Practice website, not your site","Laman latihan, bukan laman anda"),
    inferred:tr("Inferred","Disimpulkan"),
  };
  return Object.hasOwn(values,provenance) ? values[provenance] : provenance;
}

function evidenceTarget(ref) {
  if (ref.source_provenance === "controlled_demo") return "secure-website";
  if (ref.kind === "secure_issue") return "secure-findings";
  if (ref.kind === "incident") return workspaceTarget(`recover-case-${ref.id}`);
  if (ref.kind === "investigation") return workspaceTarget(`verify-case-${ref.id}`);
  return "";
}

function evidenceList(refs) {
  if (!refs?.length) return "";
  const kinds = {
    secure_issue:tr("Secure finding","Penemuan Secure"),
    investigation:tr("Verify review","Semakan Verify"),
    incident:tr("Recover incident","Insiden Recover"),
  };
  return `<ul class="evidence-list" aria-label="${tr("Evidence sources","Sumber bukti")}">${refs.map(ref => {
    const target = evidenceTarget(ref);
    const label = `${Object.hasOwn(kinds,ref.kind) ? kinds[ref.kind] + " · " : ""}${sourceLabel(ref.source_provenance)}`;
    return `<li>${target ? `<a href="#${target}">${esc(label)}</a>` : esc(label)}</li>`;
  }).join("")}</ul>`;
}

function priorityList(items) {
  if (!items?.length) return empty(tr("No ranked actions from your saved records yet.","Belum ada tindakan berkeutamaan daripada rekod anda."));
  return `<ol class="ranked-list">${items.map(item => {
    const target = workspaceTarget(item.target);
    return `<li><strong lang="en">${esc(item.title)}</strong><p lang="en">${esc(item.reason)}</p>
      ${evidenceList(item.evidence)}${target ? `<a class="small" href="#${target}">${tr("Open next step","Buka langkah seterusnya")}</a>` : ""}</li>`;
  }).join("")}</ol>`;
}

function connectionList(items, articles = []) {
  if (!items?.length) return empty(tr("No connections across services from your saved records yet.",
    "Belum ada perkaitan antara perkhidmatan daripada rekod anda."));
  const titles = new Map(articles.map(article => [article.id,article.title]));
  return `<div class="stack">${items.map(item => `<div class="connection-item stack">
    <div class="inline">${priorityTag(item.priority)}${tag(tr("Rule-based connection","Perkaitan berasaskan peraturan"))}
      ${tag(item.uncertainty === "insufficient" ? tr("Insufficient evidence","Bukti tidak mencukupi") : tr("Limited evidence","Bukti terhad"))}</div>
    <p class="small muted">${esc(item.modules.map(serviceName).filter(Boolean).join(" · "))}</p>
    <p lang="en">${esc(item.statement)}</p><p><strong>${tr("Do first","Buat dahulu")}</strong> <span lang="en">${esc(item.first_step)}</span></p>
    ${evidenceList(item.evidence)}${item.articles?.length ? `<ul class="evidence-list" aria-label="${tr("Related guides","Panduan berkaitan")}">
      ${item.articles.map((id,index) => articleId(id) ? `<li><a href="#knowledge-${id}">
        ${esc(titles.get(id) || tr(`Related guide ${index+1}`,`Panduan berkaitan ${index+1}`))}</a></li>` : "").join("")}</ul>` : ""}
  </div>`).join("")}</div>`;
}

function specialistSections(result) {
  return Object.entries(sectionTitles).map(([key,title]) => {
    const items = result.sections[key] || [];
    return items.length ? `<div><h3>${localLabel(title)}</h3><ul>${items.map(item => `<li>${esc(item.statement)}
      <span class="small muted"> · ${item.evidence.map(ref => esc(sourceLabel(ref.source_provenance))).join(", ")}
      · ${esc(localLabel(item.uncertainty === "insufficient" ? "Insufficient evidence" : "Limited evidence"))}</span></li>`).join("")}</ul></div>` : "";
  }).join("");
}
function specialistResult(result) {
  if (!result) return "";
  const origin = result.status === "rule_based" ? "Rule-based guidance" : "Model-generated reasoning (synthetic scenario)";
  return `<div class="stack" data-specialist-result tabindex="-1"><p class="small">${tag(localLabel(origin), result.status === "rule_based")} ${tag(tr("Requires human review","Perlu semakan manusia"))}</p>
    ${result.emergency?.length ? `<div class="error" role="alert"><strong>Act now:</strong><ul>${result.emergency.map(text => `<li>${esc(text)}</li>`).join("")}</ul></div>` : ""}
    ${specialistSections(result) || empty("There are no supported records for this specialist yet.")}
    ${result.priorities ? `<section class="stack"><h3>${tr("Ranked next actions","Tindakan mengikut keutamaan")}</h3>${priorityList(result.priorities)}</section>` : ""}
    ${result.connections ? `<section class="stack"><h3>${tr("Connections across services","Perkaitan antara perkhidmatan")}</h3>${connectionList(result.connections,result.articles)}</section>` : ""}
    ${result.articles?.length ? `<section class="stack"><h3>${tr("Related guides","Panduan berkaitan")}</h3>${articleList(result.articles)}</section>` : ""}
    ${result.policy ? `<p class="small muted">${esc(result.policy)}</p>` : ""}</div>`;
}
function specialistPanel(module) {
  const result = state.specialist?.[module];
  return panel(localLabel(specialistTitles[module]),`<p class="small">${tr("Uses rules to explain your saved records. An independent review is needed to verify a finding.",
      "Menggunakan peraturan untuk menerangkan rekod anda. Semakan bebas diperlukan untuk mengesahkan penemuan.")}</p>
    <div>${errorBox()}<button type="button" class="button secondary compact" data-event="specialist-explain" data-value="${esc(module)}">${tr("Explain my records","Terangkan rekod saya")}</button></div>
    ${specialistResult(result)}`);
}
function allowanceText(allowance) {
  if (!allowance) return "";
  return `<p class="small muted">Pilot allowance: ${esc(allowance.attempts_remaining)} of ${esc(allowance.attempts_limit)} live attempts remaining
    for this deployment · estimated reservations USD ${esc((allowance.reserved_micro_usd / 1e6).toFixed(4))} of USD ${esc((allowance.budget_micro_usd / 1e6).toFixed(2))}.
    This is an application limit, not an AWS billing cap.</p>`;
}
function usageText(result) {
  const usage = result?.usage;
  if (!usage) return "";
  return `<p class="small">Amazon Bedrock · ${esc(result.inference_profile)} · called from ${esc(result.calling_region)} ·
    ${esc(usage.input_tokens)} input and ${esc(usage.output_tokens)} output tokens · estimated USD ${esc((usage.estimated_micro_usd / 1e6).toFixed(6))}
    · ${esc(usage.latency_ms)} ms</p>`;
}
function scenarioPanel() {
  const info = state.specialistInfo;
  if (!info) return "";
  const live = info.live_synthetic;
  const result = state.specialistScenario;
  const diff = result?.difference;
  const keys = Object.keys(info.scenarios);
  return panel("Synthetic specialist demonstration",`<form id="specialist-scenario" class="stack">
    <p class="notice">These are built-in fictional scenarios. No workspace information is used, and results are not real business outcomes.</p>
    <label class="field">Scenario<select name="scenario" aria-label="Scenario">${keys.map(key =>
      `<option value="${esc(key)}">${esc(info.scenarios[key])}</option>`).join("")}</select></label>
    ${live ? `<label class="choice"><input type="checkbox" name="approved">I approve sending this fictional scenario to Amazon Bedrock for one metered attempt.</label>`
      : `<p class="small muted">Live model reasoning is not enabled for this deployment. The rule-based baseline is shown.</p>`}
    ${allowanceText(info.allowance)}
    ${errorBox()}<div><button class="button" type="submit">Run scenario</button></div></form>
    ${result ? `<p><strong>${esc(result.scenario)}</strong></p>${result.steps.length ? `<ol>${result.steps.map(step => `<li>${esc(step)}</li>`).join("")}</ol>` : ""}
      <div class="two-col"><div><h3>Rule-based baseline</h3>${specialistResult(result.baseline)}</div>
      <div><h3>Bedrock reasoning</h3>${result.ai ? `${usageText(result.ai)}${specialistResult(result.ai)}
        ${result.ai.status === "rule_based" ? `<p class="small muted">The live attempt did not produce usable output (${esc(result.ai.reason)}). Rule-based guidance is shown.</p>` : ""}` : empty("Not requested.")}</div></div>
      ${diff ? `<p class="small">Added by the model: ${esc(diff.new_statements)} new statements, ${esc(diff.cross_evidence_statements)} linking several records,
        new sections: ${esc(diff.sections_added.map(key => sectionTitles[key]).join(", ") || "none")}.</p>` : ""}` : ""}`);
}function websiteGuidance(guidance) {
  if (!guidance) return "";
  return `<div class="guide-box"><h3>Website check guidance</h3><p class="small">${esc(guidance.label)}</p>
    <ul>${guidance.steps.map(step => `<li><strong>${esc(step.check)}</strong> (${step.owasp.map(esc).join(", ")}): ${esc(step.remediation)}</li>`).join("")}</ul></div>`;
}
