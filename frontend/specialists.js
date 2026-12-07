"use strict";
/* Secure, Verify and Recover specialist explanations. Workspace explanations are rule-based on the server.
   Only code-owned synthetic scenarios can use the live model, and only after deployment approval and consent. */
const specialistTitles = {secure:"Secure specialist", verify:"Verify specialist", recover:"Recover specialist"};
const sectionTitles = {evidence_interpretation:"What the evidence shows", business_impact:"Business impact",
  contextual_risk:"How the risks connect", recommendations:"Recommended next steps"};
const sourceLabels = {self_reported:"Self-reported", observed:"Observed", user_reported:"Reported by your business",
  controlled_demo:"Practice website, not your site"};
function specialistSections(result) {
  return Object.entries(sectionTitles).map(([key,title]) => {
    const items = result.sections[key] || [];
    return items.length ? `<div><h3>${title}</h3><ul>${items.map(item => `<li>${esc(item.statement)}
      <span class="small muted"> · ${item.evidence.map(ref => esc(sourceLabels[ref.source_provenance] || ref.source_provenance)).join(", ")}
      · ${esc(item.uncertainty === "insufficient" ? "Insufficient evidence" : "Limited evidence")}</span></li>`).join("")}</ul></div>` : "";
  }).join("");
}
function specialistResult(result) {
  if (!result) return "";
  const origin = result.status === "rule_based" ? "Rule-based guidance" : "Model-generated reasoning (synthetic scenario)";
  return `<div class="stack" data-specialist-result><p class="small">${tag(origin, result.status === "rule_based")} ${tag("Requires human review")}</p>
    ${result.emergency?.length ? `<div class="error" role="alert"><strong>Act now:</strong><ul>${result.emergency.map(text => `<li>${esc(text)}</li>`).join("")}</ul></div>` : ""}
    ${specialistSections(result) || empty("There are no supported records for this specialist yet.")}
    ${result.policy ? `<p class="small muted">${esc(result.policy)}</p>` : ""}</div>`;
}
function specialistPanel(module) {
  const result = state.specialist?.[module];
  return panel(specialistTitles[module],`<p class="small">Explains your saved ${esc(module)} records with code-owned rules. Nothing marks a finding verified.</p>
    <div>${errorBox()}<button type="button" class="button secondary compact" data-event="specialist-explain" data-value="${esc(module)}">Explain my records</button></div>
    ${specialistResult(result)}`);
}
function scenarioPanel() {
  const info = state.specialistInfo;
  if (!info) return "";
  const live = info.live_synthetic;
  const result = state.specialistScenario;
  const diff = result?.difference;
  return panel("Synthetic specialist demonstration",`<form id="specialist-scenario" class="stack">
    <p class="notice">These are built-in fictional scenarios. No workspace information is used.</p>
    <label class="field">Scenario<select name="module" aria-label="Scenario">${info.modules.map(key =>
      `<option value="${esc(key)}">${esc(info.scenarios[key])}</option>`).join("")}</select></label>
    ${live ? `<label class="choice"><input type="checkbox" name="approved">I approve sending this fictional scenario to the approved model for one metered attempt.</label>`
      : `<p class="small muted">Live model reasoning is not enabled for this deployment. The rule-based baseline is shown.</p>`}
    ${errorBox()}<div><button class="button" type="submit">Run scenario</button></div></form>
    ${result ? `<p class="small muted">${esc(result.scenario)}</p><div class="two-col"><div><h3>Rule-based baseline</h3>${specialistResult(result.baseline)}</div>
      <div><h3>Model reasoning</h3>${result.ai ? specialistResult(result.ai) : empty("Not requested.")}</div></div>
      ${diff ? `<p class="small">Added by the model: ${esc(diff.new_statements)} new statements, ${esc(diff.cross_evidence_statements)} linking several records,
        new sections: ${esc(diff.sections_added.map(key => sectionTitles[key]).join(", ") || "none")}.</p>` : ""}` : ""}`);
}
function websiteGuidance(guidance) {
  if (!guidance) return "";
  return `<div class="guide-box"><h3>Website check guidance</h3><p class="small">${esc(guidance.label)}</p>
    <ul>${guidance.steps.map(step => `<li><strong>${esc(step.check)}</strong> (${step.owasp.map(esc).join(", ")}): ${esc(step.remediation)}</li>`).join("")}</ul></div>`;
}
