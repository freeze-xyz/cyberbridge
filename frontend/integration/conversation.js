import {articleList,englishContent,language,languagePicker,priorityList,sourceLabel,textList,tr,workspaceTarget} from "./shared.js";
import {reportDocument} from "./reports.js";
import {artifactFrom,chatStatus,chatTurn,confirmCard,isCurrent,restoreConversation,saveIncident,saveReview,sessionChat,syncCards} from "./chat-api.js";

let currentChat;
const sources = refs => refs?.length ? `<ul class="cb-sources">${refs.map(ref =>
  `<li>${esc(ref.alias)} · ${esc(sourceLabel(ref.provenance))} · ${esc(String(ref.kind).replaceAll("_"," "))}</li>`).join("")}</ul>` : "";
const button = (action,label,extra = "") =>
  `<button type="button" class="button secondary compact" data-chat-action="${action}" ${extra}>${esc(label)}</button>`;
const submit = (label,disabled) => `<button class="button compact" type="submit"${disabled ? " disabled" : ""}>${esc(label)}</button>`;
const section = (title,body,attrs = "") => `<section class="card stack cb-chat-card" ${attrs}><h2>${esc(title)}</h2>${body}</section>`;
const serviceName = {secure:"Secure",verify:"Verify",recover:"Recover"};
const reviewFrom = chat => state.response.investigations.find(item => item.id === chat.reviewId);
const incidentFrom = chat => state.response.incidents.find(item => item.id === chat.incidentId);

function allowance(chat) {
  if (chat.mode === "connected") {
    const ai = chat.status.ai;
    const usage = ai.allowance;
    const reason = reasonText(ai.reason);
    const budget = usage && typeof usage.budget_micro_usd === "number" && typeof usage.reserved_micro_usd === "number" ?
      `USD ${(Math.max(0,usage.budget_micro_usd - usage.reserved_micro_usd) / 1e6).toFixed(4)}` : null;
    const figures = usage ? [
      [usage.attempts_remaining,tr("shared AI calls left","panggilan AI bersama berbaki")],
      [usage.workspace_remaining,tr("for this workspace","untuk ruang kerja ini")],
      [budget,tr("estimated budget left","anggaran bajet berbaki")]
    ].filter(([value]) => value !== null && value !== undefined).map(([value,label]) => `${esc(value)} ${esc(label)}`) : [];
    return `<strong>${ai.available ? tr("AI available with consent","AI tersedia dengan persetujuan") :
      `${tr("Rule-based guidance","Panduan berasaskan peraturan")} · ${esc(reason)}`}</strong>
      ${figures.length ? `<span>${figures.join(" · ")}</span>` : ""}`;
  }
  const info = state.specialistInfo;
  const usage = info?.allowance;
  return `<strong>${tr("Rule-based workspace guidance","Panduan ruang kerja berasaskan peraturan")}</strong>
    <span>${chat.mode === "legacy" ? tr("Conversation AI is unavailable on this release.","AI perbualan tiada pada keluaran ini.") :
      chat.statusError ? esc(chat.statusError) : tr("Checking conversation AI availability…","Menyemak ketersediaan AI perbualan…")}</span>
    <a href="#assistant">${tr("Open the synthetic Bedrock demo","Buka demo sintetik Bedrock")}</a>
    ${info?.live_synthetic && usage ? `<span>${tr("Synthetic demo","Demo sintetik")} · ${usage.stopped ?
      tr("stopped","dihentikan") : `${esc(usage.attempts_remaining)} ${tr("shared attempts left","percubaan bersama berbaki")}
      ${typeof usage.workspace_remaining === "number" ? ` · ${esc(usage.workspace_remaining)} ${tr("for this workspace","untuk ruang kerja ini")}` : ""}`}</span>` : ""}`;
}

function reasonText(reason) {
  const reasons = {
    conversation_ai_disabled:tr("conversation AI is off in this release","AI perbualan dimatikan dalam keluaran ini"),
    pilot_disabled:tr("live AI is off","AI langsung dimatikan"),
    configuration_issue:tr("AI configuration unavailable","konfigurasi AI tidak tersedia"),
    limit_reached:tr("AI allowance used up","peruntukan AI telah habis"),
    consent_required:tr("AI not used because consent was not given","AI tidak digunakan kerana tiada persetujuan"),
    invalid_output:tr("the AI reply did not pass safety checks","balasan AI tidak lulus semakan keselamatan"),
    ai_incomplete:tr("the AI reply was incomplete","balasan AI tidak lengkap"),
  };
  if (Object.hasOwn(reasons,reason)) return reasons[reason];
  return typeof reason === "string" && reason.startsWith("provider_") ?
    tr("the AI service did not respond; it was not retried","perkhidmatan AI tidak bertindak balas; tiada cubaan semula") :
    tr("temporarily unavailable","tidak tersedia buat sementara waktu");
}

const toolLabels = {
  get_business_context:["Business records read","Rekod perniagaan dibaca"], check_message:["Verify · message review","Verify · semakan mesej"],
  check_url:["Verify · link structure","Verify · struktur pautan"], compare_invoice:["Verify · invoice comparison","Verify · perbandingan invois"],
  triage_incident:["Recover · triage","Recover · triaj"], search_guides:["Guides","Panduan"],
  propose_incident:["Proposed incident plan","Cadangan pelan insiden"], propose_action_update:["Proposed progress update","Cadangan kemas kini kemajuan"],
  propose_reassessment:["Proposed Secure reassessment","Cadangan penilaian semula Secure"],
};
const toolLabel = name => Object.hasOwn(toolLabels,name) ? tr(...toolLabels[name]) : name;
const provenanceLabels = {workspace_records:["From your records","Daripada rekod anda"],proposal:["Needs your confirmation","Perlu pengesahan anda"],
  reference:["CyberBridge guide","Panduan CyberBridge"]};
const provenanceLabel = value => Object.hasOwn(provenanceLabels,value) ? tr(...provenanceLabels[value]) : sourceLabel(value);
const answerLabels = {yes:["Yes","Ya"],no:["No","Tidak"],unsure:["Unsure","Tidak pasti"],not_applicable:["Not applicable","Tidak berkaitan"]};

function emergency(steps,locale = "en") {
  return steps?.length ? section(tr("What to do now","Tindakan segera"),textList(steps,"ol",locale),
    'data-chat-emergency role="alert"') : "";
}

function reply(turn,index) {
  const {question,triage,guidance,answer,locale} = turn;
  const urgent = answer?.emergency?.urgent ? answer.emergency.steps : triage?.urgent ? triage.emergency : [];
  const paymentRule = state.response.options.immediate.find(rule => rule.id === "payment_change");
  const protectiveSteps = triage?.topics?.includes("invoice_bank") && paymentRule ? [paymentRule.text] : [];
  const firstSteps = [...new Set([...urgent,...protectiveSteps])];
  const result = answer ? `<div class="inline">${tag(answer.mode === "ai" ?
      tr("AI-generated response","Respons dijana AI") : tr("Rule-based response","Respons berasaskan peraturan"),true)}
    ${tag(tr("Review required","Semakan diperlukan"))}</div>
    ${answer.reason ? `<p class="small muted">${esc(reasonText(answer.reason))}</p>` : ""}
    ${answer.blocks.map(block => block.type === "text" ?
      `<p class="cb-chat-reply">${esc(block.text)}</p>${sources(block.evidence)}` :
      section(`${toolLabel(block.tool)} · ${block.status === "ok" ? tr("Completed","Selesai") : tr("Could not complete","Tidak dapat diselesaikan")}`,
        `<p>${esc(block.summary)}</p><p class="small muted">${esc(provenanceLabel(block.provenance))}</p>${toolDetails(block.data)}`)).join("")}
    ${answer.follow_up ? section(tr("One more detail","Satu lagi butiran"),`<p>${esc(answer.follow_up.question)}</p><div class="inline">
      ${answer.follow_up.options.map((option,i) => button("follow-up",option,`data-turn="${index}" data-option="${i}"`)).join("")}</div>`) : ""}
    ${answer.redactions && Object.keys(answer.redactions).length ? `<p class="small muted">${tr("Redacted by the service","Disunting oleh perkhidmatan")} ·
      ${Object.entries(answer.redactions).map(([kind,count]) => `${esc(kind.replaceAll("_"," "))} × ${esc(count)}`).join(", ")}</p>` : ""}
    ${answer.usage ? `<p class="small muted">${tr("Estimated usage","Anggaran penggunaan")} · ${esc(answer.usage.model_calls)} ${tr("model calls","panggilan model")}
      · ${esc(answer.usage.input_tokens)} / ${esc(answer.usage.output_tokens)} ${tr("input/output tokens","token input/output")}
      · USD ${Number(answer.usage.estimated_usd).toFixed(6)}</p>` : ""}` :
    `<div class="inline">${tag(tr("Rule-based guidance","Panduan berasaskan peraturan"),true)}
      ${serviceName[triage.route] ? tag(serviceName[triage.route]) : ""}</div>
      <p>${esc(triage.reply)}</p>
      ${triage.topics?.includes("invoice_bank") ? `<p>${tr("Do you have two invoices or a suspicious message to check?",
        "Adakah anda mempunyai dua invois atau mesej mencurigakan untuk disemak?")}</p>
        <div class="inline">${button("review-invoice",tr("Compare invoices","Bandingkan invois"))}
        ${button("review-message",tr("Review a message","Semak mesej"))}</div>` : ""}
      ${triage.route === "secure" ? `<div>${button("prevention",tr("Show priorities for my workspace","Tunjukkan keutamaan ruang kerja saya"))}</div>` : ""}
      ${guidance ? `${(guidance.messages || []).slice(0,1).map(text => `<p>${esc(text)}</p>`).join("")}
      ${textList(guidance.steps?.slice(0,3),"ol",locale)}
      ${guidance.uncertainty ? `<p class="small muted">${esc(guidance.uncertainty)}</p>` : ""}` : ""}
      ${triage.articles?.length ? `<details><summary>${tr("Related guides","Panduan berkaitan")}</summary>${articleList(triage.articles,locale)}</details>` : ""}`;
  return `<article class="assistant-turn stack conversation-exchange" lang="${locale}">
    <p class="assistant-question"><strong>${tr("You","Anda")}</strong> · ${esc(question)}</p>
    ${emergency(firstSteps,answer ? locale : "en")}
    ${urgent.length && triage ? `<p class="small muted">${tr("Follow the urgent steps that match what your business reports.",
      "Ikuti langkah segera yang sepadan dengan laporan perniagaan anda.")}</p>` : ""}${result}</article>`;
}

function toolDetails(data) {
  if (!data || typeof data !== "object") return "";
  const rows = Array.isArray(data.comparison) ? data.comparison.filter(row =>
    row && typeof row.label === "string" && typeof row.state === "string") : [];
  const refs = Array.isArray(data.evidence) ? data.evidence.filter(ref => ref && typeof ref.alias === "string") : [];
  const limits = Array.isArray(data.limitations) ? data.limitations.filter(value => typeof value === "string") : [];
  const target = workspaceTarget(data.record_route);
  const indicators = Array.isArray(data.indicators) ? data.indicators.filter(item => item && typeof item.title === "string") : [];
  const steps = Array.isArray(data.steps) ? data.steps.filter(step => step && typeof step.title === "string") : [];
  const articles = Array.isArray(data.articles) ? data.articles : [];
  return `${indicators.length ? `<p><strong>${tr("Observed indicators","Petunjuk diperhatikan")}</strong></p>
      ${textList(indicators.map(item => item.title))}` : ""}
    ${typeof data.title === "string" && steps.length ? `<p><strong>${esc(data.title)}</strong>${data.urgency ? ` · ${esc(data.urgency)}` : ""}</p>
      <ol>${steps.map(step => `<li><strong>${esc(step.title)}</strong> · ${esc(step.text)}</li>`).join("")}</ol>` : ""}
    ${articles.length ? articleList(articles) : ""}
    ${rows.length ? `<ul>${rows.map(row => `<li>${esc(row.label)} · ${esc(row.state)}</li>`).join("")}</ul>` : ""}
    ${sources(refs)}${textList(limits)}${target ? link(target,tr("Open source record","Buka rekod sumber"),"secondary compact") : ""}`;
}

function artifactFields(chat) {
  const field = (name,label,max,required = false) => `<label class="field">${esc(label)}<input name="${name}"
    maxlength="${max}" autocomplete="off" value="${esc(chat.fields[name])}" ${required ? "required" : ""}></label>`;
  const side = (prefix,label) => `<fieldset class="workflow-fields"><legend>${label}</legend>
    ${field(`${prefix}_bank`,tr("Bank name","Nama bank"),70)}
    ${field(`${prefix}_amount`,tr("Amount (MYR)","Amaun (MYR)"),16)}
    ${field(`${prefix}_reference`,tr("Invoice reference","Rujukan invois"),64)}</fieldset>`;
  const kinds = {invoice:tr("Compare invoice fields","Bandingkan medan invois"),
    message:tr("Review a message","Semak mesej"),url:tr("Check link structure","Semak struktur pautan")};
  let fields = "";
  if (chat.artifact === "invoice") fields = `<div class="two-col">${side("previous",tr("Previous invoice","Invois terdahulu"))}
    ${side("incoming",tr("New invoice","Invois baharu"))}</div>
    <label class="choice"><input type="checkbox" name="reference_confirmed" ${chat.fields.reference_confirmed ? "checked" : ""}>
    ${tr("We independently checked the previous invoice.","Kami telah menyemak invois terdahulu secara bebas.")}</label>`;
  if (chat.artifact === "message") fields = `<div class="form-grid">${field("sender",tr("Sender address","Alamat pengirim"),254)}
    ${field("subject",tr("Subject","Subjek"),240)}${field("trusted_domain",tr("Known domain (optional)","Domain dipercayai (pilihan)"),253)}</div>
    <label class="field">${tr("Redacted message excerpt","Petikan mesej yang disunting")}<textarea name="body" maxlength="6000" rows="3"
    autocomplete="off" required>${esc(chat.fields.body)}</textarea></label>`;
  if (chat.artifact === "url") fields = `${field("url",tr("Redacted address","Alamat yang disunting"),2048,true)}
    ${field("trusted_domain",tr("Known domain (optional)","Domain dipercayai (pilihan)"),253)}`;
  return `<label class="field cb-chat-select">${tr("Add information to check","Tambah maklumat untuk disemak")}
    <select data-chat-artifact><option value="">${tr("Text prompt only","Soalan teks sahaja")}</option>
    ${Object.entries(kinds).map(([key,label]) => `<option value="${key}"${key === chat.artifact ? " selected" : ""}>${label}</option>`).join("")}
    </select></label>${fields ? `<div class="stack cb-chat-artifact">${fields}
    <p class="small muted">${chat.mode === "connected" ?
      tr("Verify checks the submitted fields offline. Links are never opened. Results appear in this conversation and the pasted content is not stored or sent to AI.",
        "Verify menyemak medan dihantar secara luar talian. Pautan tidak dibuka. Keputusan dipaparkan dalam perbualan ini dan kandungan yang ditampal tidak disimpan atau dihantar kepada AI.") :
      tr("Verify checks the submitted fields offline. Links are never opened. A review can be saved in this workspace.",
        "Verify menyemak medan dihantar secara luar talian. Pautan tidak dibuka. Semakan boleh disimpan dalam ruang kerja.")}</p></div>` : ""}`;
}

function reviewCard(review,chat) {
  const report = review.report;
  const summary = Array.isArray(report.comparison) ? report.comparison.filter(row => row.state === "changed").map(row => row.label) : [];
  return section(tr("Verify · review completed","Verify · semakan selesai"),`<div class="inline">
    ${tag(tr("Observed in submitted fields","Diperhatikan dalam medan yang dihantar"),true)} ${tag(formatDate(review.recorded_at))}</div>
    ${summary.length ? `<p><strong>${tr("Changed fields","Medan berubah")}</strong> · ${esc(summary.join(", "))}</p>` : ""}
    ${textList(report.indicators?.map(item => item.title))}
    ${report.actions?.length ? `<strong>${tr("Next useful action","Tindakan seterusnya")}</strong>${textList(report.actions,"ol")}
      ${button("copy",tr("Copy first instruction","Salin arahan pertama"))}` : ""}
    <details><summary>${tr("Evidence and limitations","Bukti dan batasan")}</summary>${englishContent()}${textList(report.limitations)}
      <a href="#verify-case-${esc(review.id)}">${tr("Open saved Verify evidence","Buka bukti Verify yang disimpan")}</a></details>
    ${chat.incidentId ? "" : `<div>${button("incident",tr("Report confirmed exposure","Laporkan pendedahan yang disahkan"))}</div>`}`,
    "data-chat-review");
}

function confirmIncidentForm(chat) {
  const options = state.response.options;
  const eligible = Object.entries(options.exposures).filter(([key]) => !["none","unknown"].includes(key));
  return section(tr("Confirm what your business is reporting","Sahkan laporan perniagaan anda"),`
    <form class="stack" data-chat-form="incident"><fieldset class="stack"><legend>${tr("What was exposed?","Apakah yang terdedah?")}</legend>
    ${eligible.map(([key,label]) => `<label class="choice"><input type="checkbox" name="exposures" value="${key}"
      ${chat.exposures.includes(key) ? "checked" : ""}>${esc(label)}</label>`).join("")}</fieldset>
    ${workflowOptions("symptom",options.symptoms,tr("Related activity (optional)","Aktiviti berkaitan (pilihan)"),chat.symptom,"None selected")}
    <div data-chat-confirm-guidance>${immediateGuidance("guided",chat.exposures,chat.symptom ? [chat.symptom] : [])}</div>
    <div class="inline">${submit(tr("Confirm and create incident","Sahkan dan cipta insiden"),!chat.exposures.length || chat.busy)}
    ${button("cancel-incident",tr("Cancel","Batal"),chat.busy ? "disabled" : "")}</div></form>`,"data-chat-confirm");
}

function incidentCard(incident,chat) {
  const done = incident.tasks.filter(task => task.status === "done").length;
  const plan = incident.plan;
  return section(tr("Recover · incident and action plan","Recover · insiden dan pelan tindakan"),`
    <div class="inline">${tag(tr("Reported by your business","Dilaporkan oleh perniagaan anda"))}
      ${tag(`${done} / ${incident.tasks.length} ${tr("reported complete","dilaporkan selesai")}`,true)}</div>
    <p><strong>${esc(incident.title)}</strong> · ${esc(plan.reason)}</p>
    ${incident.tasks.map((task,index) => `<div class="record cb-chat-task"><div><strong>${esc(task.title)}</strong>
    <p>${esc(task.instructions)}</p></div>${task.status === "done" ?
      tag(tr("Reported complete","Dilaporkan selesai")) : button("complete",
      chat.confirmTask === task.id ? tr("Confirm reported completion","Sahkan laporan selesai") : tr("Report complete","Laporkan selesai"),
      `data-index="${index}" ${chat.busy ? "disabled" : ""}`)}
      ${chat.confirmTask === task.id ? button("cancel-complete",tr("Cancel","Batal"),chat.busy ? "disabled" : "") : ""}</div>`).join("")}
    ${plan.improve ? `<p><strong>${tr("Prevent a repeat","Cegah kejadian berulang")}</strong> · ${esc(plan.improve)}</p>` : ""}
    ${plan.reporting?.length ? workflowLinks(plan.reporting) : ""}
    <div class="inline">${link(`recover-case-${incident.id}`,tr("Open incident evidence","Buka bukti insiden"),"secondary compact")}
      ${link(`secure-reassess-${incident.id}`,tr("Reassess in Secure","Semak semula dalam Secure"),"secondary compact")}
      ${button("report",tr("Preview security report","Pratonton laporan keselamatan"),chat.busy ? "disabled" : "")}</div>
    ${incident.assessment_ids?.length ? `<p class="small">${incident.assessment_ids.length} ${tr("linked reassessment(s)","penilaian semula berkaitan")}</p>` : ""}`,
    "data-chat-incident");
}

function serverCards(chat) {
  const supported = ["create_incident","record_assessment","update_action","open_report"];
  return chat.cards.map((card,index) => {
    if (!supported.includes(card.type) || card.requires_confirmation !== true || typeof card.card_id !== "string" ||
        chat.dismissed.has(card.card_id)) return "";
    const expires = Number(card.expires_at);
    const expireAt = expires > 0 && expires < 1e12 ? expires * 1000 : expires;
    const expired = expireAt > 0 && expireAt <= Date.now();
    const exposures = Array.isArray(card.prefill?.exposures) ? card.prefill.exposures.filter(value =>
      Object.hasOwn(state.response.options.exposures,value)).map(value => state.response.options.exposures[value]) : [];
    // Secure reassessment: every question is answered by the business before saving. Prefilled answers can be changed.
    const questions = card.type === "record_assessment" && Array.isArray(card.prefill?.questions) ? card.prefill.questions : [];
    const answers = questions.length ? `<fieldset class="stack" data-card-answers="${esc(card.card_id)}">
      <legend>${tr("Your current answers (self-reported)","Jawapan semasa anda (dilaporkan sendiri)")}</legend>
      ${questions.map(item => `<label class="field">${esc(item.title)}<select name="${esc(item.key)}" required>
        <option value="">${tr("Choose an answer","Pilih jawapan")}</option>
        ${Object.entries(answerLabels).map(([value,label]) => `<option value="${value}"${card.prefill.answers?.[item.key] === value ? " selected" : ""}>${tr(...label)}</option>`).join("")}
        </select></label>`).join("")}</fieldset>` : "";
    // The server remains authoritative for descriptions, edits, expiry and evidence.
    return section(tr("Proposed action","Tindakan dicadangkan"),`<strong>${esc(card.title)}</strong><p>${esc(card.description)}</p>
      ${exposures.length ? `<p><strong>${tr("Reported exposure","Pendedahan dilaporkan")}</strong> · ${esc(exposures.join(", "))}</p>` : ""}
      ${answers}
      ${expired ? `<p class="notice">${tr("This action has expired. Ask for a fresh next step.","Tindakan tamat tempoh. Minta langkah baharu.")}</p>` :
        `<div class="inline">${button("confirm-card",card.confirm_label || tr("Confirm action","Sahkan tindakan"),
          `data-index="${index}" ${chat.busy ? "disabled" : ""}`)}
          ${button("dismiss-card",tr("Cancel","Batal"),`data-index="${index}"`)}</div>`}`,"data-chat-server-card");
  }).join("");
}

function reportPreview(chat,review,incident) {
  if (!chat.report) return "";
  const records = [
    review && {target:`verify-case-${review.id}`,label:tr("Verify review","Semakan Verify")},
    incident && {target:`recover-case-${incident.id}`,label:tr("Recover incident","Insiden Recover")},
  ].filter(Boolean);
  return `<div class="stack" data-chat-report><div class="card stack cb-print-controls">
    <div class="inline">${button("print",tr("Print / Save as PDF","Cetak / Simpan sebagai PDF"))}
      ${button("close-report",tr("Close preview","Tutup pratonton"))}</div>
    </div>${reportDocument(chat.report,records)}</div>`;
}

function template(chat) {
  const review = reviewFrom(chat);
  const incident = incidentFrom(chat);
  const latest = [...state.response.incidents].reverse()[0];
  const allowAI = chat.mode === "connected" && chat.status.ai.available;
  const limit = chat.mode === "connected" ? Math.min(chat.status.limits.message_chars || 1200,1200) : 600;
  const guest = state.session.guest === true;
  return `<div class="stack cb-conversation">
  <div class="page-intro cb-chat-intro"><span class="eyebrow">Secure. Verify. Recover.</span>
    <h1>${tr("Business security conversation","Perbualan keselamatan perniagaan")}</h1>
    <p>${tr("Describe what happened. CyberBridge will help you check it, choose a next action and record progress.",
      "Terangkan apa yang berlaku. CyberBridge membantu menyemak, memilih tindakan dan merekod kemajuan.")}</p></div>
  <div class="cb-chat-bar"><div class="cb-chat-availability" aria-live="polite">${allowance(chat)}</div>${languagePicker()}</div>
  ${guest ? `<p class="small muted">${tr("Guest demo · Use fictional details. Saved records are available in this tab until the guest session expires.",
    "Demo tetamu · Gunakan butiran rekaan. Rekod disimpan dalam tab ini sehingga sesi tamat.")}</p>
    ${state.session.renewed ? `<p class="notice" role="status">${tr("The previous guest session expired. This is a fresh workspace.",
      "Sesi tetamu terdahulu tamat tempoh. Ini ruang kerja baharu.")}</p>` : ""}` : ""}
  <div class="inline">${button("new",tr("New conversation","Perbualan baharu"),chat.busy ? "disabled" : "")}
    ${!incident && latest ? button("resume",tr("Resume latest saved incident","Sambung insiden tersimpan terakhir")) : ""}
    ${button("report",tr("Preview security report","Pratonton laporan keselamatan"),chat.busy ? "disabled" : "")}</div>
  <div class="stack cb-chat-transcript" role="log" aria-label="${tr("Conversation","Perbualan")}">
    ${chat.turns.length ? chat.turns.map(reply).join("") : ""}
  </div>
  ${chat.busy ? `<p class="notice" role="status">${esc(chat.busy)}</p>` : ""}
  ${chat.error ? `<p class="error" role="alert" tabindex="-1" data-chat-error>${esc(chat.error)}</p>` : ""}
  ${chat.notice ? `<p class="success" role="status">${esc(chat.notice)}</p>` : ""}
  ${review ? reviewCard(review,chat) : ""}
  ${chat.showIncident ? confirmIncidentForm(chat) : ""}
  ${incident ? incidentCard(incident,chat) : ""}
  ${chat.prevention ? section(tr("Secure · prevention priorities","Secure · keutamaan pencegahan"),
    priorityList(chat.prevention.priorities) || empty(tr("No matching saved findings yet.","Tiada penemuan sepadan yang disimpan."))) : ""}
  ${serverCards(chat)}
  ${reportPreview(chat,review,incident)}
  <form class="card stack cb-chat-composer" data-chat-form="message">
    <label class="field">${tr("What happened?","Apa yang berlaku?")}<textarea name="question" required maxlength="${limit}" rows="3" ${chat.busy ? "readonly" : ""}
      autocomplete="off" placeholder="${tr("Describe a message, payment concern, or security issue…","Terangkan mesej, masalah bayaran atau isu keselamatan…")}">${esc(chat.draft)}</textarea></label>
    <p class="small muted">${tr("Keep passwords, access codes, full account numbers and customer details out of the conversation.",
      "Jangan masukkan kata laluan, kod akses, nombor akaun penuh atau butiran pelanggan.")}</p>
    ${artifactFields(chat)}
    ${allowAI ? `<label class="choice"><input type="checkbox" name="consent"${chat.consent ? " checked" : ""}>
      ${tr("I consent to AI for this turn and used fictional details only. My redacted message, coded business context and tool results are sent to Amazon Bedrock (Claude Haiku 4.5) through global inference, which may process them outside Malaysia. Redaction is automatic and can miss details. Pasted messages, links and invoices are not sent.",
        "Saya bersetuju menggunakan AI untuk giliran ini dan hanya menggunakan butiran rekaan. Mesej yang disunting, konteks perniagaan berkod dan hasil alat dihantar ke Amazon Bedrock (Claude Haiku 4.5) melalui inferens global yang mungkin memprosesnya di luar Malaysia. Penyuntingan adalah automatik dan mungkin terlepas butiran. Mesej, pautan dan invois yang ditampal tidak dihantar.")}</label>` : ""}
    <div class="inline">${submit(chat.artifact ? tr("Send and run Verify","Hantar dan jalankan Verify") : tr("Send message","Hantar mesej"),chat.busy)}
      ${!chat.incidentId && !chat.showIncident && chat.turns.length ? button("incident",tr("Report exposure","Laporkan pendedahan")) : ""}</div>
  </form></div>`;
}

export function mountConversation(main) {
  if (!currentChat || !isCurrent(currentChat)) currentChat = sessionChat();
  const chat = currentChat;
  main.classList.add("cb-workspace","cb-chat-main");
  main.lang = language();
  main.innerHTML = template(chat);
  if (!chat.mode && !chat.checking) {
    chat.checking = true;
    chatStatus(chat).then(() => chat.mode === "connected" ? restoreConversation(chat) : null)
      .catch(error => { chat.statusError = error.message; })
      .finally(() => { chat.checking = false; paint(chat); });
  }
}

function paint(chat,focus = "") {
  if (currentChat !== chat || !isCurrent(chat) || path() !== "conversation") return;
  const main = app.querySelector(".cb-chat-main");
  if (!main) return;
  const old = document.activeElement;
  const wasTyping = old?.name === "question" && main.contains(old);
  const selection = wasTyping ? [old.selectionStart,old.selectionEnd] : null;
  main.innerHTML = template(chat);
  const target = focus ? main.querySelector(focus) : wasTyping ? main.querySelector('[name="question"]') : null;
  target?.focus({preventScroll:!focus});
  if (!focus && selection) target?.setSelectionRange(...selection);
}

async function perform(chat,label,callback,focus = "") {
  if (chat.busy) return;
  chat.busy = label;
  chat.error = "";
  chat.notice = "";
  paint(chat);
  try { await callback(); }
  catch (error) {
    if (error.status === 404 && chat.mode === "connected") {
      chat.error = tr("The conversation or action is unavailable or expired. Start a new conversation to continue.",
        "Perbualan atau tindakan tiada atau tamat tempoh. Mulakan perbualan baharu.");
    } else chat.error = error.message;
  } finally {
    chat.busy = "";
    paint(chat,chat.error ? "[data-chat-error]" : focus);
  }
}

function transaction(chat,key) {
  if (chat.operation?.key !== key) chat.operation = {key,id:requestId()};
  return chat.operation.id;
}

async function sendTurn(chat) {
  const question = chat.draft.trim();
  if (!question) throw new Error(tr("Describe the problem first.","Terangkan masalah dahulu."));
  const locale = language();
  const artifact = artifactFrom(chat.artifact,chat.fields);
  if (artifact?.kind === "invoice" && !["bank","amount","reference"].some(key => artifact.previous[key] && artifact.incoming[key])) {
    throw new Error(tr("Enter at least one matching pair of fields to compare.","Masukkan sekurang-kurangnya satu pasangan medan untuk dibandingkan."));
  }
  // The conversation API serves every turn. Without consent or available AI it answers with labelled rules,
  // still running the security tools and proposing actions. Consent applies to this turn only.
  // A message sent before the availability check finished waits for it, so it is never routed to the older flow by mistake.
  if (!chat.mode) await chatStatus(chat).catch(() => {});
  if (!isCurrent(chat)) return;
  const connected = chat.mode === "connected";
  const consent = connected && chat.status.ai.available && chat.consent;
  const id = transaction(chat,JSON.stringify([question,artifact,locale,consent]));
  if (connected) {
    chat.consent = false;
    const answer = await chatTurn(chat,question,artifact ? [artifact] : [],locale,id,consent);
    if (!isCurrent(chat)) return;
    if (!answer || !["ai","rule_based"].includes(answer.mode) || !Array.isArray(answer.blocks) ||
        answer.verification_status !== null || answer.requires_review !== true) {
      throw new Error(tr("The service returned an unsupported response.","Perkhidmatan mengembalikan respons yang tidak disokong."));
    }
    if (!chat.turns.some(item => item.answer?.turn_id === answer.turn_id)) chat.turns.push({question:answer.user_text || question,answer,locale});
    syncCards(chat,answer.action_cards);
    chatStatus(chat).catch(() => {}).finally(() => paint(chat));
  } else {
    if (question.length > 600) throw new Error(tr("Rule-based guidance accepts up to 600 characters.","Panduan berasaskan peraturan menerima sehingga 600 aksara."));
    const triage = await request("/api/receptionist","POST",{message:question,locale});
    if (!isCurrent(chat)) return;
    const entry = {question,triage,locale,requestId:id};
    const previous = chat.turns.at(-1);
    if (previous?.requestId === id) chat.turns.pop();
    chat.turns.push(entry);
    paint(chat);
    const hint = chat.turns.at(-2)?.guidance?.route;
    const previousRoute = Object.hasOwn(serviceName,hint) ? hint : "auto";
    const focus = Object.hasOwn(serviceName,triage.route) ? triage.route : "auto";
    entry.guidance = await request("/api/assistant","POST",{mode:"offline",locale,question,focus,previous:previousRoute}).catch(() => null);
    if (artifact && isCurrent(chat)) {
      const review = await saveReview(artifact,id);
      chat.reviewId = review.id;
      chat.incidentId = review.incident_id || null;
      chat.report = null;
      chat.showIncident = false;
    }
  }
  chat.draft = "";
  chat.artifact = "";
  chat.fields = {};
  chat.operation = null;
}

function showReport(chat) {
  return request("/api/reports/summary","POST",{locale:language()}).then(result => { chat.report = result; });
}

function freshConversation(chat) {
  const newChat = sessionChat();
  newChat.mode = chat.mode;
  newChat.status = chat.status;
  newChat.statusError = chat.statusError;
  currentChat = newChat;
  paint(newChat,'[name="question"]');
}

app.addEventListener("input",event => {
  if (path() !== "conversation" || !currentChat) return;
  const field = event.target;
  if (!field.closest("[data-chat-form=message]") || !field.name) return;
  if (field.name === "question") currentChat.draft = field.value;
  else if (field.name === "consent") currentChat.consent = field.checked;
  else currentChat.fields[field.name] = field.type === "checkbox" ? field.checked : field.value;
});

app.addEventListener("change",event => {
  const chat = currentChat;
  if (path() !== "conversation" || !chat) return;
  const field = event.target;
  if (field.matches("[data-chat-artifact]")) {
    chat.artifact = field.value;
    paint(chat,"[data-chat-artifact]");
  } else if (field.closest("[data-chat-form=incident]")) {
    const values = new FormData(field.form);
    chat.exposures = values.getAll("exposures");
    chat.symptom = values.get("symptom") || "";
    field.form.querySelector('[type="submit"]').disabled = !chat.exposures.length || !!chat.busy;
    field.form.querySelector("[data-chat-confirm-guidance]").innerHTML =
      immediateGuidance("guided",chat.exposures,chat.symptom ? [chat.symptom] : []);
  }
});

app.addEventListener("submit",event => {
  const form = event.target;
  const kind = form.dataset.chatForm;
  const chat = currentChat;
  if (!kind || !chat) return;
  event.preventDefault();
  event.stopImmediatePropagation();
  if (kind === "message") {
    perform(chat,tr("Checking your request…","Menyemak permintaan anda…"),() => sendTurn(chat),
      chat.artifact ? "[data-chat-review] a" : '[name="question"]');
  } else if (kind === "incident" && chat.exposures.length) {
    perform(chat,tr("Saving the reported incident…","Menyimpan laporan insiden…"),async () => {
      const id = transaction(chat,JSON.stringify(["incident",chat.reviewId,chat.exposures,chat.symptom]));
      const incident = await saveIncident(chat,id);
      chat.incidentId = incident.id;
      chat.showIncident = false;
      chat.exposures = [];
      chat.symptom = "";
      chat.operation = null;
      chat.report = null;
    },"[data-chat-incident] a");
  }
},true);

app.addEventListener("click",event => {
  const control = event.target.closest("[data-chat-action]");
  const chat = currentChat;
  if (!control || !chat || path() !== "conversation" || chat.busy) return;
  const action = control.dataset.chatAction;
  if (action === "new") return freshConversation(chat);
  if (action === "print") return window.print();
  if (action === "report") return perform(chat,tr("Preparing report…","Menyediakan laporan…"),() => showReport(chat),"[data-chat-action=print]");
  if (action === "prevention") return perform(chat,tr("Reviewing Secure priorities…","Menyemak keutamaan Secure…"),async () => {
    chat.prevention = await request("/api/ai/explain","POST",{module:"secure"});
  },'[data-chat-action="prevention"]');
  if (action === "close-report") chat.report = null;
  if (action === "incident") chat.showIncident = true;
  if (action === "cancel-incident") {
    chat.showIncident = false;
    chat.exposures = [];
    chat.symptom = "";
  }
  if (action === "resume") {
    const item = state.response.incidents.at(-1);
    chat.incidentId = item?.id;
    chat.reviewId = item?.investigation_id;
  }
  if (action === "copy") {
    const first = reviewFrom(chat)?.report.actions?.[0];
    if (first) perform(chat,tr("Copying…","Menyalin…"),async () => {
      await navigator.clipboard.writeText(first);
      chat.notice = tr("Instruction copied.","Arahan disalin.");
    });
    return;
  }
  if (action === "follow-up") {
    const value = chat.turns[Number(control.dataset.turn)]?.answer?.follow_up?.options[Number(control.dataset.option)];
    if (typeof value === "string") chat.draft = value;
  }
  if (action === "review-invoice" || action === "review-message") {
    chat.artifact = action.slice(7);
    return paint(chat,"[data-chat-artifact]");
  }
  if (action === "cancel-complete") chat.confirmTask = null;
  if (action === "complete") {
    const task = incidentFrom(chat)?.tasks[Number(control.dataset.index)];
    if (!task || task.status === "done") return;
    if (chat.confirmTask === task.id) return perform(chat,tr("Saving reported progress…","Menyimpan kemajuan…"),async () => {
      await mutation(`/api/actions/${task.id}`,"PATCH",{status:"done"},"");
      chat.confirmTask = null;
      chat.report = null;
      chat.notice = tr("Completion reported by your business.","Penyelesaian dilaporkan oleh perniagaan anda.");
    });
    chat.confirmTask = task.id;
  }
  if (action === "dismiss-card" || action === "confirm-card") {
    const card = chat.cards[Number(control.dataset.index)];
    if (!card || chat.dismissed.has(card.card_id)) return;
    if (action === "dismiss-card") chat.dismissed.add(card.card_id);
    let edits;
    if (action === "confirm-card" && card.type === "record_assessment") {
      const fields = app.querySelector(`[data-card-answers="${CSS.escape(card.card_id)}"]`);
      const chosen = Object.fromEntries([...(fields?.querySelectorAll("select") || [])].filter(item => item.value).map(item => [item.name,item.value]));
      const missing = (card.prefill.questions || []).filter(item => !chosen[item.key]);
      if (missing.length) {
        chat.error = tr("Answer every Secure question before saving.","Jawab setiap soalan Secure sebelum menyimpan.");
        return paint(chat,"[data-chat-error]");
      }
      edits = {answers:chosen};
    }
    if (action === "confirm-card") return perform(chat,tr("Confirming action…","Mengesahkan tindakan…"),async () => {
      const existing = new Set(state.response.incidents.map(item => item.id));
      const result = await confirmCard(chat,card,transaction(chat,JSON.stringify([card.card_id,edits || null])),edits);
      if (!["done","already_done"].includes(result.result)) throw new Error(tr("Action confirmation was incomplete.","Pengesahan tindakan tidak lengkap."));
      if (card.type === "create_incident") {
        const added = state.response.incidents.filter(item => !existing.has(item.id));
        if (added.length === 1) {
          chat.incidentId = added[0].id;
          chat.reviewId = added[0].investigation_id;
        }
      }
      if (card.type === "create_incident" && result.card?.result_ref) chat.incidentId = result.card.result_ref;
      chat.dismissed.add(card.card_id);
      const next = (result.next_cards || []).filter(item => !chat.cards.some(other => other.card_id === item.card_id));
      syncCards(chat,[...chat.cards.filter(item => item.card_id !== card.card_id),...next]);
      chat.operation = null;
      if (card.type === "open_report") await showReport(chat);
      else chat.report = null;
      chat.notice = tr("Action confirmed.","Tindakan disahkan.");
    });
  }
  paint(chat,action === "incident" ? "[data-chat-confirm] input" : action === "follow-up" ? '[name="question"]' : "");
});
