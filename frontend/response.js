"use strict";

const reviewTabs = [["verify","Email or message"],["verify-invoice","Invoice comparison"],["verify-url","URL structure"]];
const caseStatus = {open:"Open", contained:"Containment reported", closed:"Closure reported"};
const priorityLabels = {urgent:"Urgent", high:"High", prompt:"Prompt review"};
const comparisonLabels = {missing:"Missing", matches:"Matches", changed:"Changed"};
const evidenceStates = {open:"Current unresolved report", reported_resolved:"Later reported resolved",
  historical:"Historical record", needs_reassessment:"Needs reassessment", observed_review:"Observed in submitted fields",
  active_incident:"Related active report"};
const messageAssessment = {review:"Review these signals through a trusted channel.",
  insufficient:"There is too little information to assess this message.",
  no_supported_indicators:"The offline review found no supported warning signs. Verify important requests independently."};
const myr = new Intl.NumberFormat("en-MY",{style:"currency",currency:"MYR"});

function workflowRoute(route, prefix, idType) {
  const valid = new RegExp(`^${prefix}-(${idType}-[0-9a-f]{32})$`);
  return valid.exec(route)?.[1] || null;
}

function workflowOptions(name, values, title, initial = "", emptyText = "Choose an option") {
  return `<label class="field">${esc(title)}<select name="${name}" aria-label="${esc(title)}">
    ${emptyText ? `<option value="">${esc(emptyText)}</option>` : ""}${Object.entries(values).map(([value,label]) =>
      `<option value="${esc(value)}"${value === initial ? " selected" : ""}>${esc(label)}</option>`).join("")}</select></label>`;
}

function workflowChoices(name, values, selected = []) {
  return `<div class="check-grid">${Object.entries(values).map(([value,label]) => `<label class="choice">
    <input type="checkbox" name="${name}" value="${esc(value)}"${selected.includes(value) ? " checked" : ""}>${esc(label)}</label>`).join("")}</div>`;
}

function assetChoices(selected = []) {
  return `<fieldset class="field full"><legend>Affected digital assets</legend>${state.workspace.assets.length
    ? workflowChoices("asset_ids",Object.fromEntries(state.workspace.assets.map(asset => [asset.record_id,asset.label])),selected)
    : empty("You can add assets in Digital Assets or continue with a business-wide report.")}</fieldset>`;
}

function workflowLinks(links) {
  const allowed = ["https://www.cybersecurity.my/", "https://www.malaysia.gov.my/", "https://www.pdp.gov.my/"];
  return `<ul>${links.filter(item => allowed.some(prefix => item.url.startsWith(prefix))).map(item =>
    `<li><a rel="noopener noreferrer" target="_blank" href="${esc(item.url)}">${esc(item.label)}</a></li>`).join("")}</ul>`;
}

function reviewForm(kind) {
  const input = (name,label,limit,optional = true) => `<label class="field">${label}<input type="text" name="${name}"
    maxlength="${limit}" autocomplete="off"${optional ? "" : " required"}></label>`;
  let fields;
  if (kind === "message") {
    fields = `<div class="form-grid">${input("sender","Sender address",254)}${input("identity","Claimed sender name or domain",120)}
      ${input("subject","Subject",240)}${input("trusted_domain","Separately known domain (optional)",253)}
      <label class="field full">Message content<textarea name="message" maxlength="6000" rows="6" autocomplete="off"></textarea></label>
      ${input("reference","Trusted reference note (optional)",300)}</div>`;
  } else if (kind === "invoice") {
    const invoice = (side, title) => `<fieldset class="workflow-fields"><legend>${title}</legend>
      ${input(`${side}_supplier`,`${title} supplier`,90)}${input(`${side}_reference`,`${title} reference`,64)}
      <label class="field">${title} amount (MYR)<input type="text" inputmode="decimal" autocomplete="off" name="${side}_amount" maxlength="16"></label>
      ${input(`${side}_bank`,`${title} bank name`,70)}<label class="field">${title} bank account<input type="text" inputmode="numeric"
      autocomplete="off" name="${side}_account" maxlength="36"><small>The saved result shows only the last four digits.</small></label>
      <label class="field">${title} payment instructions<textarea name="${side}_instructions" maxlength="700" rows="2" autocomplete="off"></textarea></label></fieldset>`;
    fields = `<p class="muted small">Enter the structured fields you can confirm. Missing fields stay visible in the comparison. File extraction is currently unavailable.</p>
      <div class="two-col">${invoice("previous","Previous invoice")}${invoice("incoming","New invoice")}</div>
      <label class="choice"><input type="checkbox" name="reference_confirmed">Our business independently checked the previous invoice through a trusted channel.</label>`;
  } else {
    fields = `<div class="form-grid">${input("url","Suspicious URL",2048,false)}${input("trusted_domain","Separately known domain (optional)",253)}</div>`;
  }
  return `<form id="verify-report" class="card stack" data-verify-kind="${kind}"><h2>${kind === "message" ? "Review a message" : kind === "invoice" ? "Compare invoices" : "Review a URL structure"}</h2>
    ${fields}${assetChoices()}${errorBox()}<div><button class="button" type="submit">${kind === "invoice" ? "Compare and save" : "Review and save"}</button></div></form>`;
}

function invoiceValue(row, value) {
  if (value === null || value === "") return "Not supplied";
  return row.field === "amount" ? myr.format(value / 100) : esc(value);
}

function investigationDetail(item) {
  const report = item.report;
  const assets = item.asset_ids.map(id => state.workspace.assets.find(asset => asset.record_id === id)?.label).filter(Boolean);
  const comparison = item.kind === "invoice" ? `<div class="compare-wrap" tabindex="0" role="region" aria-label="Invoice evidence comparison">
    <table><thead><tr><th scope="col">Field</th><th scope="col">Previous invoice</th><th scope="col">New invoice</th><th scope="col">Observation</th></tr></thead>
    <tbody>${report.comparison.map(row => `<tr><th scope="row">${esc(row.label)}</th><td>${invoiceValue(row,row.previous)}</td>
    <td>${invoiceValue(row,row.incoming)}</td><td>${tag(comparisonLabels[row.state] || row.state)}</td></tr>`).join("")}</tbody></table></div>
    <p class="small muted">${report.reference_attested ? "Your business reported that it independently checked the previous invoice." : "Independent confirmation of the previous invoice was not reported."}</p>
    ${report.amount_at_review_sen === null ? "" : `<p class="notice">Submitted amount for review ${myr.format(report.amount_at_review_sen / 100)}. This is not a confirmed loss.</p>`}` :
    `<dl class="details-list">${Object.entries(report.comparison).map(([key,value]) => `<dt>${esc(key)}</dt><dd>${esc(value ?? "Not supplied")}</dd>`).join("")}</dl>`;
  return `<div class="stack"><article class="card stack"><div class="spread"><div><h2>${esc(item.label)}</h2><p class="muted small">${formatDate(item.recorded_at)} · ${esc(item.provenance)}</p></div>${tag("Saved review")}</div>
    <p><strong>Affected assets</strong> ${esc(assets.join(", ") || "Business-wide")}</p>${comparison}
    ${report.assessment ? `<p class="notice">${esc(messageAssessment[report.assessment])}</p>` : ""}</article>
    ${panel("Detected warning signs",report.indicators.length ? report.indicators.map(signal => record(signal.title,signal.evidence)).join("") :
    empty("The review did not return a supported warning sign. Independently confirm important requests."))}
    ${panel("Next protective steps",`<ol>${report.actions.map(action => `<li>${esc(action)}</li>`).join("")}</ol>`)}
    ${item.workspace_follow_up ? panel("For your business",`<p>${esc(item.workspace_follow_up.reason)}</p>
      <p class="small"><a href="#secure-findings">Self-reported Secure finding</a> · ${formatDate(item.workspace_follow_up.recorded_at)}</p>`) : ""}
    ${panel("Evidence and uncertainty",`<ul>${report.limitations.map(limit => `<li>${esc(limit)}</li>`).join("")}</ul>`)}
    <section class="card stack"><h2>Investigation follow-up</h2><p>Open a Recover case only if your business reports exposure or loss of access.</p>
    <div class="inline">${item.incident_id ? link(`recover-case-${esc(item.incident_id)}`,"Open linked incident") :
      link(`recover-escalate-${esc(item.id)}`,"Report exposure in Recover")}
      ${link(`assistant-case-${esc(item.id)}`,"Explain in Assistant","secondary")}
      <button type="button" class="button secondary" data-event="remove-investigation" data-value="${esc(item.id)}">Remove saved report</button></div></section></div>`;
}

function investigationHistory(limit) {
  const cases = [...state.response.investigations].reverse().slice(0,limit);
  return cases.length ? cases.map(item => `<div class="record"><div><a class="record-title" href="#verify-case-${esc(item.id)}">${esc(item.label)}</a>
    <p>${formatDate(item.recorded_at)} · ${item.report.indicators.length} review items</p></div>${item.incident_id ? tag("Linked to Recover",true) : ""}</div>`).join("") :
    empty("No saved investigations yet.");
}

function verifyPage(route) {
  const caseId = workflowRoute(route,"verify-case","verify");
  const item = state.response.investigations.find(report => report.id === caseId);
  const kind = route === "verify-invoice" ? "invoice" : route === "verify-url" ? "url" : "message";
  return `${serviceIntro("Verify","Look for warning signs in messages, invoices and links before you reply, click or pay.","verify")}${specialistPanel("verify")}
    <nav class="secure-nav" aria-label="Verify workspace">${reviewTabs.map(([target,title]) =>
    `<a href="#${target}"${current(route,target)}>${title}</a>`).join("")}</nav>
    <div class="stack"><p class="notice">Use fictional inputs in this workspace. Keep credentials, recovery codes and customer data out of forms. Links are reviewed offline, and matching invoice fields do not prove authenticity.</p>
    ${caseId ? item ? investigationDetail(item) : panel("Investigation",empty("The saved report is unavailable or has expired.")) : reviewForm(kind)}
    ${panel("Investigation history",investigationHistory(40))}</div>`;
}

function incidentHistory(limit) {
  const incidents = [...state.response.incidents].reverse().slice(0,limit);
  return incidents.length ? incidents.map(item => `<div class="record"><div><a class="record-title" href="#recover-case-${esc(item.id)}">${esc(item.title)}</a>
    <p>${formatDate(item.recorded_at)} · ${esc(caseStatus[item.status])}</p></div>${tag(priorityLabels[item.plan.urgency])}</div>`).join("") :
    empty("No reported incidents yet.");
}

function immediateGuidance(category, exposures = [], symptoms = []) {
  const advice = (state.response.options.immediate || []).filter(rule => rule.categories.includes(category) ||
    rule.exposures.some(value => exposures.includes(value)) || rule.symptoms.some(value => symptoms.includes(value)));
  return advice.length ? `<strong>What to do now</strong><ul>${advice.map(item => `<li>${esc(item.text)}</li>`).join("")}</ul>` : "";
}

function updateImmediateGuidance(form) {
  const input = new FormData(form);
  const target = form.querySelector("[data-recover-immediate]");
  const html = immediateGuidance(input.get("category"),input.getAll("exposures"),input.getAll("symptoms"));
  target.hidden = !html;
  target.innerHTML = html;
}

function incidentForm(origin) {
  const options = state.response.options;
  const chosen = origin ? origin.kind === "invoice" ? "payment" : "account" : "guided";
  const related = state.workspace.findings.slice(-16).reverse();
  const guidance = immediateGuidance(chosen);
  return `<form id="incident-report" class="card stack"${origin ? ` data-investigation-id="${esc(origin.id)}"` : ""}>
    <h2>${origin ? "Report exposure from Verify" : "Report a business incident"}</h2>
    ${origin ? `<p class="notice">From ${esc(origin.label)}. An investigation alone does not establish an incident. Select the exposure your business is reporting.</p>` : ""}
    <div class="form-grid">${workflowOptions("category",{guided:"Choose from the reported symptoms",...options.categories},"Incident type",chosen,"")}
    <label class="field">Approximate date and time (Malaysia)<input name="occurred" type="datetime-local"></label>
    <label class="field full">Incident description<textarea name="description" rows="3" maxlength="1600"${origin ? "" : " required"}></textarea>
    <small>Use a short fictional description. The saved case uses the structured answers below.</small></label></div>
    <fieldset class="field"><legend>Reported exposure</legend>${workflowChoices("exposures",options.exposures)}</fieldset>
    <fieldset class="field"><legend>Activity or symptoms</legend>${workflowChoices("symptoms",options.symptoms)}</fieldset>
    <aside class="notice" data-recover-immediate aria-live="polite"${guidance ? "" : " hidden"}>${guidance}</aside>
    <fieldset class="field"><legend>Recovery resources available</legend>${workflowChoices("resources",options.resources)}</fieldset>
    ${assetChoices(origin?.asset_ids)}<fieldset class="field"><legend>Related Secure and Verify findings</legend>
    ${related.length ? workflowChoices("finding_ids",Object.fromEntries(related.map(item => [item.record_id,item.summary]))) : empty("No findings recorded yet.")}</fieldset>
    ${origin ? '<label class="choice"><input type="checkbox" name="confirmed_exposure" required>My business is reporting an exposure or loss of access.</label>' : ""}
    ${errorBox()}<div><button class="button" type="submit">Create incident plan</button></div></form>`;
}

function incidentDetail(item) {
  const names = state.response.options;
  const tasksDone = item.tasks.filter(task => task.status === "done").length;
  const statusChoice = workflowOptions("status",caseStatus,"Reported incident status",item.status,"");
  const plan = item.plan;
  const contextual = (plan.context || []).map(source => `<p><a href="#${esc(source.ref)}">${esc(source.reason)}</a>
    · ${esc(evidenceStates[source.state])} · ${esc(labels[source.provenance])} · ${formatDate(source.recorded_at)}</p>`).join("");
  return `<div class="stack"><section class="dash-hero"><div><span class="eyebrow">${esc(priorityLabels[item.plan.urgency])} response</span>
    <h2>${esc(item.title)}</h2><p>${esc(item.plan.reason)}</p></div>${link(`secure-reassess-${esc(item.id)}`,"Reassess in Secure")}</section>
    ${panel("Immediate guidance",`<p>${esc(plan.uncertainty || "")}</p><ul>${(plan.immediate || []).map(text => `<li>${esc(text)}</li>`).join("")}</ul>`)}
    <div class="dash-grid">${panel("Incident report",`<dl class="details-list">
    <dt>Source</dt><dd>Self-reported${item.investigation_id ? " · Escalated from Verify" : ""}</dd>
    <dt>Reported status</dt><dd>${esc(caseStatus[item.status])}</dd><dt>Approximate time</dt><dd>${esc(item.occurred?.replace("T"," ") || "Unknown")}${item.occurred ? " MYT" : ""}</dd>
    <dt>Affected assets</dt><dd>${esc(item.assets.join(", ") || "Business-wide or unknown")}</dd>
    <dt>Exposures</dt><dd>${esc(item.exposures.map(key => names.exposures[key]).join(", "))}</dd>
    <dt>Symptoms</dt><dd>${esc(item.symptoms.map(key => names.symptoms[key]).join(", ") || "None selected")}</dd>
    <dt>Resources</dt><dd>${esc(item.resources.map(key => names.resources[key]).join(", ") || "Unknown")}</dd></dl>
    <form class="inline workflow-status" data-incident-status="${esc(item.id)}">${statusChoice}
    <button class="button secondary" type="submit">Save reported status</button>${errorBox()}</form>`)}
    ${panel("Related business context",`${contextual}${item.related_findings.length ? item.related_findings.map(finding => record(finding.summary,
      [labels[finding.provenance] || finding.provenance,evidenceStates[finding.state],
        finding.updated_at || finding.recorded_at ? formatDate(finding.updated_at || finding.recorded_at) : ""].filter(Boolean).join(" · "))).join("") :
      empty("No matching findings were linked.")}
    ${item.investigation_id ? item.investigation_available
      ? `<p><a href="#verify-case-${esc(item.investigation_id)}">View source investigation</a></p>` :
      '<p class="small muted">The source investigation was removed or expired. The incident history is retained.</p>' : ""}
    <p><a href="#assistant-case-${esc(item.id)}">Explain in Assistant</a></p>
    <p class="small muted">${item.assessment_ids.length ? `${item.assessment_ids.length} linked Secure reassessment${item.assessment_ids.length === 1 ? "" : "s"}` : "No linked Secure reassessments yet."}</p>
    ${item.history.length > 1 ? `<ul class="workflow-timeline">${[...item.history].reverse().map(change => `<li>${esc(caseStatus[change.status])} · ${formatDate(change.recorded_at)}</li>`).join("")}</ul>` : ""}`)}</div>
    ${panel("Recovery checklist",`<p class="muted">${tasksDone} of ${item.tasks.length} steps reported complete.</p>
    ${item.tasks.map((task,index) => `<form class="record action-row" data-action-id="${esc(task.id)}"><div><div class="record-title">${esc(item.plan.steps[index]?.phase || "Response step")}</div>
    <p><strong>${esc(task.title)}</strong></p>${task.instructions ? `<p>${esc(task.instructions)}</p>` : ""}
    ${task.status === "done" ? '<p>Reported complete by the business</p>' : ""}${errorBox()}</div>
    <div class="inline">${select("status",["open","in_progress","done"],task.status,"Status")}<button type="submit" class="button secondary compact">Save status</button></div></form>`).join("")}`,
    "actions","Open Action Center")}
    <div class="two-col">${panel("Reporting and escalation",`<p>${esc(item.plan.help)}</p>${workflowLinks(item.plan.reporting)}`)}
    ${panel("After recovery",`<p>${esc(item.plan.improve)}</p><p class="small muted">Secure will link the next assessment you explicitly associate with this incident.</p>`)}</div></div>`;
}

function recoverPage(route) {
  const caseId = workflowRoute(route,"recover-case","incident");
  const selected = state.response.incidents.find(item => item.id === caseId);
  const sourceId = workflowRoute(route,"recover-escalate","verify");
  const origin = state.response.investigations.find(item => item.id === sourceId);
  const content = caseId ? selected ? incidentDetail(selected) : panel("Incident",empty("This incident is unavailable.")) :
    sourceId ? origin ? incidentForm(origin) : panel("Investigation",empty("An active investigation is needed to report related exposure.")) :
    route === "recover-new" ? incidentForm(null) : `<section class="card toolbar spread"><div><h2>Has something happened?</h2><p class="muted">Start a checklist for the issue your business is facing.</p></div>${link("recover-new","Report an incident")}</section>`;
  return `${serviceIntro("Recover","Get immediate steps to limit harm, keep a record of what happened and track your recovery checklist.","recover")}${specialistPanel("recover")}
    <div class="stack"><p class="notice">CyberBridge provides a checklist. Use trusted providers for account restoration, incident response and financial recovery.</p>
    ${content}${panel("Incident history",incidentHistory(30))}</div>`;
}

function responsePayload(form) {
  const fields = new FormData(form);
  if (form.id === "verify-report") {
    const kind = form.dataset.verifyKind;
    let submitted;
    if (kind === "invoice") {
      const side = prefix => Object.fromEntries(["supplier","reference","amount","bank","account","instructions"].map(key =>
        [key,fields.get(`${prefix}_${key}`)]));
      submitted = {previous:side("previous"),incoming:side("incoming"),reference_confirmed:fields.has("reference_confirmed")};
    } else {
      const names = kind === "url" ? ["url","trusted_domain"] : ["sender","identity","subject","message","trusted_domain","reference"];
      submitted = Object.fromEntries(names.map(name => [name,fields.get(name)]));
    }
    return {kind,asset_ids:fields.getAll("asset_ids"),inputs:submitted};
  }
  const incident = Object.fromEntries(["category","description","occurred"].map(key => [key,fields.get(key)]));
  for (const key of ["asset_ids","finding_ids","exposures","symptoms","resources"]) incident[key] = fields.getAll(key);
  if (form.dataset.investigationId) incident.confirmed_exposure = fields.has("confirmed_exposure");
  return incident;
}
