import {articleList,englishContent,language,languagePicker,priorityList,sourceLabel,textList,tr,workspaceTarget} from "./shared.js";
import {reportDocument} from "./reports.js";
import {chatMarkdown} from "./chat-markdown.js";
import {artifactFrom,chatStatus,chatTurn,confirmCard,isCurrent,restoreConversation,saveIncident,saveReview,sessionChat,syncCards,withoutNextAction} from "./chat-api.js";

// One conversation per mode. Secure, Verify and Recover are focused modes of the same assistant and share business records.
const chats = {};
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
const focusMode = () => path().split("-")[1] || "general";
const modeLabel = mode => serviceName[mode] || "";
const starters = {
  general: [
    ["Help me figure out where to start.","Bantu saya menentukan langkah pertama."],
    ["Help me protect my business.","Bantu saya melindungi perniagaan saya."],
    ["I received something suspicious.","Saya menerima sesuatu yang mencurigakan."],
    ["Something happened and I need help.","Sesuatu telah berlaku dan saya perlukan bantuan."],
  ],
  secure: [
    ["Check my business security.","Semak keselamatan perniagaan saya."],
    ["Help me improve my website security.","Bantu saya meningkatkan keselamatan laman web saya."],
    ["Help me protect my business accounts.","Bantu saya melindungi akaun perniagaan saya."],
  ],
  verify: [
    ["Check a suspicious message.","Semak mesej yang mencurigakan."],
    ["Check a suspicious link.","Semak pautan yang mencurigakan."],
    ["Compare supplier payment details.","Bandingkan butiran bayaran pembekal."],
  ],
  recover: [
    ["Someone stole my password.","Seseorang mencuri kata laluan saya."],
    ["I think I paid a scammer.","Saya rasa saya telah membayar penipu."],
    ["I cannot access my business files.","Saya tidak dapat mengakses fail perniagaan saya."],
  ],
};
const introductions = {
  general: [["How can we help protect your business?","Bagaimana kami boleh membantu melindungi perniagaan anda?"],["Tell us what is worrying you, in your own words. No security knowledge needed.","Ceritakan kebimbangan anda dengan kata-kata sendiri. Tiada pengetahuan keselamatan diperlukan."]],
  secure: [["Let's protect your business.","Mari lindungi perniagaan anda."],["Prevent problems before they happen: your accounts, website, backups and day-to-day work.","Cegah masalah sebelum berlaku: akaun, laman web, sandaran dan kerja harian anda."]],
  verify: [["What would you like to investigate?","Apakah yang ingin anda siasat?"],["Check a message, link or supplier payment details before you act. Add them with Add evidence.","Semak mesej, pautan atau butiran bayaran pembekal sebelum bertindak. Tambah melalui Tambah bukti."]],
  recover: [["Let's get your business back on track.","Mari pulihkan perniagaan anda."],["Tell us what already happened. You get the urgent steps first, then a recovery plan.","Ceritakan apa yang telah berlaku. Anda akan mendapat langkah segera dahulu, kemudian pelan pemulihan."]],
};
const evidenceKinds = {message:["Message","Mesej"],url:["Link","Pautan"],invoice:["Invoice fields","Medan invois"]};

function startersList(mode) {
  return `<div class="cb-chat-starters">${starters[mode].map(([en,ms],index) =>
    button("starter",tr(en,ms),`data-index="${index}"`)).join("")}</div>`;
}

function welcome(mode) {
  const [heading,description] = introductions[mode];
  const graphic = {general:"assist",secure:"shield",verify:"verify",recover:"recover"}[mode];
  return `<section class="cb-chat-welcome">${tile(graphic)}<h2>${tr(...heading)}</h2><p>${tr(...description)}</p>
    ${startersList(mode)}</section>`;
}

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
    const available = ai.available ? tr("AI available with consent","AI tersedia dengan persetujuan") :
      `${tr("Rule-based guidance","Panduan berasaskan peraturan")} · ${reason}`;
    return figures.length ? `<details class="cb-ai-details" data-chat-detail="usage"><summary>${esc(available)}</summary>
      <p>${figures.join(" · ")}</p></details>` : `<span>${esc(available)}</span>`;
  }
  const info = state.specialistInfo;
  const usage = info?.allowance;
  return `<span>${chat.mode === "legacy" ? tr("Rule-based guidance · AI unavailable","Panduan berasaskan peraturan · AI tidak tersedia") :
      chat.statusError ? esc(chat.statusError) : tr("Checking AI availability…","Menyemak ketersediaan AI…")}</span>
    ${info?.live_synthetic && usage ? `<details class="cb-ai-details" data-chat-detail="usage">
      <summary>${tr("Training allowance","Peruntukan latihan")}</summary><p>${usage.stopped ?
      tr("stopped","dihentikan") : `${esc(usage.attempts_remaining)} ${tr("shared attempts left","percubaan bersama berbaki")}
      ${typeof usage.workspace_remaining === "number" ? ` · ${esc(usage.workspace_remaining)} ${tr("for this workspace","untuk ruang kerja ini")}` : ""}`}</p></details>` : ""}`;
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
    ledger_busy:tr("many people are using AI right now, so CyberBridge rules answered; try again in a moment",
      "ramai sedang menggunakan AI, jadi peraturan CyberBridge menjawab; cuba lagi sebentar lagi"),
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

function reply(turn,index,chat) {
  const {question,triage,guidance,answer} = turn;
  const locale = turn.locale === "ms" ? "ms" : "en";
  const urgent = answer?.emergency?.urgent ? answer.emergency.steps : triage?.urgent ? triage.emergency : [];
  const paymentRule = state.response.options.immediate.find(rule => rule.id === "payment_change");
  const protectiveSteps = triage?.topics?.includes("invoice_bank") && paymentRule ? [paymentRule.text] : [];
  const firstSteps = [...new Set([...urgent,...protectiveSteps])];
  const suggested = index === chat.turns.length - 1 && chat.cards.some(card => !chat.dismissed.has(card.card_id));
  const nextAction = suggested ? `<div>${button("next-action",tr("Review next action","Semak tindakan seterusnya"))}</div>` : "";
  const result = answer ? `<div class="inline">${tag(answer.mode === "ai" ?
      tr("AI-generated response","Respons dijana AI") : tr("Rule-based response","Respons berasaskan peraturan"),true)}
    ${tag(tr("Review required","Semakan diperlukan"))}</div>
    ${answer.reason ? `<p class="small muted">${esc(reasonText(answer.reason))}</p>` : ""}
    <div class="cb-chat-tools">${answer.blocks.map((block,blockIndex) => {
      if (block.type === "text") {
        // The next step is shown once, highlighted, and not repeated as the first line of the reply.
        const step = blockIndex === 0 && typeof answer.next_action === "string" && answer.next_action.trim() ?
          `<div class="cb-chat-next" data-chat-next><strong>${tr("Next step","Langkah seterusnya")}</strong>${chatMarkdown(answer.next_action)}</div>` : "";
        const body = blockIndex === 0 ? withoutNextAction(block.text,answer.next_action) : block.text;
        return `${step}${body ? `<div class="cb-chat-reply">${chatMarkdown(body)}</div>` : ""}${sources(block.evidence)}${blockIndex === 0 ? nextAction : ""}`;
      }
      const key = `tool-${index}-${blockIndex}`;
      return `<details class="cb-chat-tool" data-chat-detail="${key}"${chat.detailState?.has(key) ? " open" : ""}>
        <summary>${esc(toolLabel(block.tool))} · ${block.status === "ok" ? tr("Completed","Selesai") : tr("Could not complete","Tidak dapat diselesaikan")}</summary>
        <div class="cb-chat-tool-detail"><p>${esc(block.summary)}</p><p class="small muted">${esc(provenanceLabel(block.provenance))}</p>
        ${toolDetails(block.data)}</div></details>`;
    }).join("")}</div>
    ${answer.follow_up && (answer.follow_up.question || answer.follow_up.options?.length) ? `<div class="cb-chat-followup" data-chat-followup>
      ${answer.follow_up.question ? `<p><strong>${esc(answer.follow_up.question)}</strong></p>` : ""}
      ${answer.follow_up.options?.length ? `<div class="inline">${answer.follow_up.options.map((option,i) =>
        button("follow-up",option,`data-turn="${index}" data-option="${i}"`)).join("")}</div>` : ""}</div>` : ""}
    ${answer.redactions && Object.keys(answer.redactions).length ? `<p class="small muted">${tr("Redacted by the service","Disunting oleh perkhidmatan")} ·
      ${Object.entries(answer.redactions).map(([kind,count]) => `${esc(kind.replaceAll("_"," "))} × ${esc(count)}`).join(", ")}</p>` : ""}
    ${answer.usage ? `<details class="cb-ai-details" data-chat-detail="usage-${index}"><summary>${tr("Technical details","Butiran teknikal")}</summary>
      <p>${tr("Estimated usage","Anggaran penggunaan")} · ${esc(answer.usage.model_calls)} ${tr("model calls","panggilan model")}
      · ${esc(answer.usage.input_tokens)} / ${esc(answer.usage.output_tokens)} ${tr("input/output tokens","token input/output")}
      · USD ${Number(answer.usage.estimated_usd).toFixed(6)}</p></details>` : ""}` :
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
  const websiteRequest = /\b(?:website|web site|site|laman web)\b/i.test(question) && /\b(?:scan|inspect|check|test|audit|imbas|semak|uji)\b/i.test(question);
  const uploadRequest = /\b(?:screenshot|screen shot|tangkapan skrin|muat naik)\b/i.test(question);
  return `<article class="assistant-turn stack conversation-exchange cb-chat-turn" lang="${locale}">
    <p class="cb-chat-user"><strong>${tr("You","Anda")}</strong>${esc(question)}</p>
    ${emergency(firstSteps,answer ? locale : "en")}
    ${(websiteRequest || uploadRequest) ? `<p class="notice">${uploadRequest ?
      tr("This chat accepts message text, links and invoice fields. Screenshot and file uploads are unavailable.",
        "Perbualan menerima teks mesej, pautan dan medan invois. Muat naik tangkapan skrin dan fail tidak tersedia.") :
      tr("CyberBridge can guide a website security review and check the structure of a pasted link offline. It does not visit or scan your business website.",
        "CyberBridge boleh membimbing semakan keselamatan laman web dan menyemak struktur pautan secara luar talian. Laman web perniagaan anda tidak dilawati atau diimbas.")}</p>` : ""}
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
  const field = (name,label,max,required = false) => `<label class="field">${esc(label)}<input type="text" name="${name}"
    maxlength="${max}" autocomplete="off" value="${esc(chat.fields[name])}" ${name.endsWith("_amount") ? 'inputmode="decimal"' : ""}
    ${required ? "required" : ""}></label>`;
  const side = (prefix,label) => `<fieldset class="workflow-fields"><legend>${label}</legend>
    ${field(`${prefix}_bank`,tr("Bank name","Nama bank"),70)}
    ${field(`${prefix}_amount`,tr("Amount (MYR)","Amaun (MYR)"),16)}
    ${field(`${prefix}_reference`,tr("Invoice reference","Rujukan invois"),64)}</fieldset>`;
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
  return `<details data-chat-panel="evidence"${chat.panel === "evidence" ? " open" : ""}>
    <summary>${chat.artifact ? tr(...evidenceKinds[chat.artifact]) : tr("Add evidence","Tambah bukti")}</summary>
    <div class="stack cb-chat-artifact">
    <label class="field">${tr("What would you like to add?","Apakah yang ingin anda tambah?")}
    <select data-chat-artifact><option value="">${tr("No evidence","Tiada bukti")}</option>
    ${Object.entries(evidenceKinds).map(([key,label]) => `<option value="${key}"${key === chat.artifact ? " selected" : ""}>${tr(...label)}</option>`).join("")}
    </select></label>${fields}
    <p class="small muted">${chat.mode === "connected" ?
      tr("Verify checks the submitted fields offline. Links are never opened. Results appear in this conversation and the pasted content is not stored or sent to AI.",
        "Verify menyemak medan dihantar secara luar talian. Pautan tidak dibuka. Keputusan dipaparkan dalam perbualan ini dan kandungan yang ditampal tidak disimpan atau dihantar kepada AI.") :
      tr("Verify checks the submitted fields offline. Links are never opened. A review can be saved in this workspace.",
        "Verify menyemak medan dihantar secara luar talian. Pautan tidak dibuka. Semakan boleh disimpan dalam ruang kerja.")}</p>
    <div>${button("use-evidence",chat.artifact ? tr("Use this evidence","Gunakan bukti ini") : tr("Close","Tutup"))}</div></div></details>`;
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
  const next = incident.tasks.findIndex(task => task.status !== "done");
  const item = (task,index) => `<div class="record cb-chat-task"><div><strong>${esc(task.title)}</strong>
    <p>${esc(task.instructions)}</p></div>${task.status === "done" ?
      tag(tr("Reported complete","Dilaporkan selesai")) : button("complete",
      chat.confirmTask === task.id ? tr("Confirm reported completion","Sahkan laporan selesai") : tr("Report complete","Laporkan selesai"),
      `data-index="${index}" ${chat.busy ? "disabled" : ""}`)}
      ${chat.confirmTask === task.id ? button("cancel-complete",tr("Cancel","Batal"),chat.busy ? "disabled" : "") : ""}</div>`;
  const others = incident.tasks.map((task,index) => index === next ? "" : item(task,index)).join("");
  return section(tr("Recover · incident and action plan","Recover · insiden dan pelan tindakan"),`
    <div class="inline">${tag(tr("Reported by your business","Dilaporkan oleh perniagaan anda"))}
      ${tag(`${done} / ${incident.tasks.length} ${tr("reported complete","dilaporkan selesai")}`,true)}</div>
    ${incident.tasks.length ? `<progress max="${incident.tasks.length}" value="${done}"
      aria-label="${tr("Reported recovery progress","Kemajuan pemulihan yang dilaporkan")}"></progress>` : ""}
    <p><strong>${esc(incident.title)}</strong> · ${esc(plan.reason)}</p>
    ${next >= 0 ? `<strong>${tr("Do this next","Lakukan ini seterusnya")}</strong>${item(incident.tasks[next],next)}` : ""}
    ${others ? `<details data-chat-detail="checklist"><summary>${tr("Full recovery checklist","Senarai semak pemulihan penuh")}</summary>
      ${others}</details>` : ""}
    ${plan.improve ? `<p><strong>${tr("Prevent a repeat","Cegah kejadian berulang")}</strong> · ${esc(plan.improve)}</p>` : ""}
    ${plan.reporting?.length ? workflowLinks(plan.reporting) : ""}
    <div class="inline">${link(`recover-case-${incident.id}`,tr("Open incident evidence","Buka bukti insiden"),"secondary compact")}
      ${link(`secure-reassess-${incident.id}`,tr("Reassess in Secure","Semak semula dalam Secure"),"secondary compact")}
      ${button("report",tr("Preview security report","Pratonton laporan keselamatan"),chat.busy ? "disabled" : "")}</div>
    ${incident.assessment_ids?.length ? `<p class="small">${incident.assessment_ids.length} ${tr("linked reassessment(s)","penilaian semula berkaitan")}</p>` : ""}`,
    'data-chat-incident tabindex="-1"');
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
    const answers = questions.length ? `<details data-chat-detail="assessment-${esc(card.card_id)}">
      <summary>${tr("Review reassessment answers","Semak jawapan penilaian semula")}</summary>
      <fieldset class="stack" data-card-answers="${esc(card.card_id)}">
      <legend>${tr("Your current answers (self-reported)","Jawapan semasa anda (dilaporkan sendiri)")}</legend>
      ${questions.map(item => `<label class="field">${esc(item.title)}<select name="${esc(item.key)}" required>
        <option value="">${tr("Choose an answer","Pilih jawapan")}</option>
        ${Object.entries(answerLabels).map(([value,label]) => `<option value="${value}"${(chat.assessmentChoices?.get(card.card_id)?.[item.key] ??
          card.prefill.answers?.[item.key]) === value ? " selected" : ""}>${tr(...label)}</option>`).join("")}
        </select></label>`).join("")}</fieldset></details>` : "";
    // The server remains authoritative for descriptions, edits, expiry and evidence.
    return section(card.title,`<p class="small muted">${tr("Your confirmation is required","Pengesahan anda diperlukan")}</p><p>${esc(card.description)}</p>
      ${exposures.length ? `<p><strong>${tr("Reported exposure","Pendedahan dilaporkan")}</strong> · ${esc(exposures.join(", "))}</p>` : ""}
      ${answers}
      ${expired ? `<p class="notice">${tr("This action has expired. Ask for a fresh next step.","Tindakan tamat tempoh. Minta langkah baharu.")}</p>` :
        `<div class="inline">${button("confirm-card",card.confirm_label || tr("Confirm action","Sahkan tindakan"),
          `data-index="${index}" ${chat.busy ? "disabled" : ""}`)}
          ${button("dismiss-card",tr("Cancel","Batal"),`data-index="${index}"`)}</div>`}`,'data-chat-server-card tabindex="-1"');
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

function aiConsent(chat) {
  return `<details data-chat-panel="consent"${chat.panel === "consent" ? " open" : ""}>
    <summary>${chat.consent ? tr("AI on for this turn","AI aktif untuk giliran ini") : tr("Use AI","Gunakan AI")}</summary>
    <div class="stack cb-chat-consent-body">
    <p>${tr("This demo uses fictional details only. Amazon Bedrock (Claude Haiku 4.5) receives your redacted message, coded business context and tool results. Global inference may process them outside Malaysia. Automatic redaction can miss details. Pasted messages, links and invoices stay outside the model.",
      "Demo ini hanya menggunakan butiran rekaan. Amazon Bedrock (Claude Haiku 4.5) menerima mesej yang disunting, konteks perniagaan berkod dan hasil alat. Inferens global mungkin memprosesnya di luar Malaysia. Penyuntingan automatik mungkin terlepas butiran. Mesej, pautan dan invois yang ditampal tidak dihantar kepada model.")}</p>
    <label class="choice"><input type="checkbox" name="consent"${chat.consent ? " checked" : ""}>
    ${tr("I used fictional details and consent to AI for this turn.","Saya menggunakan butiran rekaan dan bersetuju menggunakan AI untuk giliran ini.")}</label>
    <div>${button("use-consent",tr("Done","Selesai"))}</div></div></details>`;
}

function template(chat) {
  const review = reviewFrom(chat);
  const incident = incidentFrom(chat);
  const latest = state.response.incidents.at(-1);
  const mode = focusMode();
  const allowAI = chat.mode === "connected" && chat.status.ai.available;
  const limit = chat.mode === "connected" ? Math.min(chat.status.limits.message_chars || 1200,1200) : 600;
  const title = serviceName[mode] || tr("Business security conversation","Perbualan keselamatan perniagaan");
  return `<div class="cb-conversation">
  <header class="cb-chat-header"><div class="inline"><h1>${title}</h1>
    ${mode === "general" ? "" : `<a href="#conversation">${tr("All topics","Semua topik")}</a>`}</div>
    ${mode === "general" ? "" : `<p class="small muted cb-chat-mode-note" data-chat-focus="${mode}">${tr(
      `Focused on ${modeLabel(mode)}. Uses the same business records as the other modes.`,
      `Fokus ${modeLabel(mode)}. Menggunakan rekod perniagaan yang sama dengan mod lain.`)}</p>`}
    <div class="cb-chat-settings"><div class="small cb-chat-status" aria-live="polite">${allowance(chat)}</div>${languagePicker()}</div></header>
  <div class="cb-chat-scroll" aria-label="${tr("Conversation timeline","Garis masa perbualan")}"><div class="stack cb-chat-column">
  ${state.session.renewed ? `<p class="notice" role="status">${tr("The previous guest session expired. This is a fresh workspace.",
    "Sesi tetamu terdahulu tamat tempoh. Ini ruang kerja baharu.")}</p>` : ""}
  ${chat.turns.length ? mode === "general" ? "" : `<details data-chat-detail="suggestions"><summary>${tr("Starter prompts","Cadangan soalan")}</summary>
    ${startersList(mode)}</details>` : welcome(mode)}
  ${!chat.turns.length && !incident && latest ? `<div class="cb-chat-resume">${button("resume",tr("Resume latest saved incident","Sambung insiden tersimpan terakhir"))}</div>` : ""}
  <div class="cb-chat-transcript" role="log" aria-label="${tr("Conversation","Perbualan")}">${chat.turns.map((turn,index) => reply(turn,index,chat)).join("")}</div>
  ${chat.busy ? `<p class="notice" role="status">${esc(chat.busy)}</p>` : ""}
  ${chat.error ? `<p class="error" role="alert" tabindex="-1" data-chat-error>${esc(chat.error)}</p>` : ""}
  ${chat.limitReached ? `<div>${button("confirm-new",tr("Continue in a new conversation","Teruskan dalam perbualan baharu"))}</div>` : ""}
  ${chat.confirmNew ? section(tr("Start a new conversation?","Mulakan perbualan baharu?"),`<p>${modeLabel(mode) ?
      tr(`Your current ${modeLabel(mode)} conversation will be replaced when you send your first new message.`,
        `Perbualan ${modeLabel(mode)} semasa akan diganti apabila anda menghantar mesej baharu pertama.`) :
      tr("Your current general conversation will be replaced when you send your first new message.",
        "Perbualan umum semasa akan diganti apabila anda menghantar mesej baharu pertama.")}
    ${tr("Your business records, incidents, findings and reports stay. Other modes keep their own conversations.",
      "Rekod, insiden, penemuan dan laporan perniagaan anda kekal. Mod lain mengekalkan perbualan masing-masing.")}</p>
    <div class="inline">${button("confirm-new",tr("Start new conversation","Mulakan perbualan baharu"))}
    ${button("keep-conversation",tr("Keep this conversation","Teruskan perbualan ini"))}</div>`,'data-chat-confirm-new') : ""}
  ${chat.notice ? `<p class="success" role="status" tabindex="-1" data-chat-notice>${esc(chat.notice)}</p>` : ""}
  ${review ? reviewCard(review,chat) : ""}
  ${chat.showIncident ? confirmIncidentForm(chat) : ""}
  ${serverCards(chat)}
  ${incident ? incidentCard(incident,chat) : ""}
  ${chat.prevention ? section(tr("Secure · prevention priorities","Secure · keutamaan pencegahan"),
    priorityList(chat.prevention.priorities) || empty(tr("No matching saved findings yet.","Tiada penemuan sepadan yang disimpan."))) : ""}
  ${chat.mode === "legacy" && !chat.incidentId && !chat.showIncident && chat.turns.length ?
    `<div>${button("incident",tr("Report exposure","Laporkan pendedahan"))}</div>` : ""}
  ${reportPreview(chat,review,incident)}
  </div></div>
  <footer class="cb-chat-dock"><form class="cb-chat-composer" data-chat-form="message" novalidate>
    <div class="cb-editor-box"><textarea name="question" required maxlength="${limit}" rows="2" ${chat.busy ? "readonly" : ""}
      aria-label="${tr("What happened?","Apa yang berlaku?")}" aria-describedby="cb-chat-privacy" autocomplete="off"
      placeholder="${tr("Ask about a security concern…","Tanya tentang isu keselamatan…")}">${esc(chat.draft)}</textarea>
      <div class="cb-chat-toolbar">${artifactFields(chat)}${allowAI ? aiConsent(chat) : ""}
        ${submit(tr("Send message","Hantar mesej"),chat.busy || !chat.draft.trim())}</div>
    </div><div class="cb-chat-caption">
      <p id="cb-chat-privacy">${tr("Use fictional details only. Keep passwords and personal data out.","Gunakan butiran rekaan sahaja. Jangan masukkan kata laluan atau data peribadi.")}</p>
      <p class="cb-chat-key-hint">${tr("Enter to send · Shift+Enter for a new line","Enter untuk hantar · Shift+Enter untuk baris baharu")}</p>
    </div>
  </form></footer></div>`;
}

function chatFor(mode) {
  let chat = chats[mode];
  if (!chat || !isCurrent(chat)) {
    chat = sessionChat(mode === "general" ? null : mode);
    const known = Object.values(chats).find(item => item && isCurrent(item) && item.mode);
    if (known) Object.assign(chat,{mode:known.mode,status:known.status});
    chats[mode] = chat;
  }
  return chat;
}

export function mountConversation(main) {
  const chat = currentChat = chatFor(focusMode());
  main.classList.add("cb-workspace","cb-chat-main");
  main.lang = language();
  layout(main,chat);
  if (!chat.mode && !chat.checking) {
    chat.checking = true;
    chat.restored = true;
    chatStatus(chat).then(() => chat.mode === "connected" ? restoreConversation(chat) : null)
      .catch(error => { chat.statusError = error.message; })
      .finally(() => { chat.checking = false; paint(chat); });
  } else if (chat.mode === "connected" && !chat.restored) {
    chat.restored = true;
    restoreConversation(chat).catch(() => {}).finally(() => paint(chat));
  }
}

function layout(main,chat) {
  main.innerHTML = template(chat);
  for (const detail of main.querySelectorAll("[data-chat-detail]")) {
    detail.open = chat.detailState?.has(detail.dataset.chatDetail) || false;
  }
  const scroll = main.querySelector(".cb-chat-scroll");
  scroll.scrollTop = chat.scrollTop || 0;
}

function scrollToNode(node,block = "nearest") {
  node?.scrollIntoView({block,inline:"nearest"});
}

function paint(chat,focus = "",reveal = "") {
  if (currentChat !== chat || !isCurrent(chat) || !conversationRoutes.includes(path())) return;
  const main = app.querySelector(".cb-chat-main");
  if (!main) return;
  const old = document.activeElement;
  const wasEditing = old?.name && old.closest("[data-chat-form=message]");
  const selection = wasEditing && typeof old.selectionStart === "number" ? [old.selectionStart,old.selectionEnd] : null;
  chat.scrollTop = main.querySelector(".cb-chat-scroll").scrollTop;
  layout(main,chat);
  const target = focus ? main.querySelector(focus) : wasEditing ? main.querySelector(`[name="${CSS.escape(old.name)}"]`) : null;
  target?.focus({preventScroll:true});
  if (!focus && selection) target?.setSelectionRange(...selection);
  if (focus && target?.closest(".cb-chat-scroll")) scrollToNode(target);
  if (reveal) scrollToNode(main.querySelector(reveal),"start");
}

async function perform(chat,label,callback,focus = "") {
  if (chat.busy) return;
  chat.busy = label;
  chat.error = "";
  chat.notice = "";
  paint(chat,"",'.cb-chat-column > [role="status"].notice');
  try { await callback(); }
  catch (error) {
    if (error.status === 409 && /turn limit/i.test(error.message || "")) {
      chat.limitReached = true;
      chat.error = tr("This conversation is full. Continue in a new conversation; your business records carry over.",
        "Perbualan ini sudah penuh. Teruskan dalam perbualan baharu; rekod perniagaan anda kekal.");
    } else if (error.status === 404 && chat.mode === "connected") {
      chat.error = tr("The conversation or action is unavailable or expired. Start a new conversation to continue.",
        "Perbualan atau tindakan tiada atau tamat tempoh. Mulakan perbualan baharu.");
    } else chat.error = error.message;
  } finally {
    chat.busy = "";
    paint(chat,chat.error ? "[data-chat-error]" : focus,focus === '[name="question"]' && !chat.error ? ".cb-chat-turn:last-child" : "");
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
    chat.panel = "evidence";
    throw new Error(tr("Enter at least one matching pair of fields to compare.","Masukkan sekurang-kurangnya satu pasangan medan untuk dibandingkan."));
  }
  if ((artifact?.kind === "message" && !artifact.body) || (artifact?.kind === "url" && !artifact.url)) {
    chat.panel = "evidence";
    throw new Error(tr("Add the message excerpt or link you want to check.","Tambah petikan mesej atau pautan untuk disemak."));
  }
  // The conversation API serves every turn. Without consent or available AI it answers with labelled rules,
  // still running the security tools and proposing actions. Consent applies to this turn only.
  // A message sent before the availability check finished waits for it, so it is never routed to the older flow by mistake.
  if (!chat.mode) await chatStatus(chat).catch(() => {});
  if (!isCurrent(chat)) return;
  const connected = chat.mode === "connected";
  const consent = connected && chat.status.ai.available && chat.consent;
  const id = transaction(chat,JSON.stringify([question,artifact,locale,consent]));
  chat.panel = null;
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
    const focus = Object.hasOwn(serviceName,triage.route) ? triage.route : serviceName[focusMode()] ? focusMode() : "auto";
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
  // A new conversation in the same mode. The previous one for this mode is replaced only when the first new message is
  // sent; other modes keep their conversations, and business records are never touched.
  const mode = conversationRoutes.includes(path()) ? focusMode() : "general";
  const newChat = sessionChat(mode === "general" ? null : mode);
  Object.assign(newChat,{mode:chat.mode,status:chat.status,statusError:chat.statusError,restored:true,
    notice:chat.turns?.length ? tr("New conversation started. Your business records, incidents and reports are still available.",
      "Perbualan baharu dimulakan. Rekod, insiden dan laporan perniagaan anda masih tersedia.") : ""});
  chats[mode] = currentChat = newChat;
  if (!conversationRoutes.includes(path())) navigate("conversation");
  else {
    state.menu = false;
    document.querySelector(".sidebar")?.classList.remove("open");
    app.querySelector(".menu-toggle")?.setAttribute("aria-expanded","false");
    paint(newChat,'[name="question"]');
  }
}

app.addEventListener("input",event => {
  if (!conversationRoutes.includes(path()) || !currentChat) return;
  const field = event.target;
  if (!field.closest("[data-chat-form=message]") || !field.name) return;
  if (field.name === "question") {
    currentChat.draft = field.value;
    field.form.querySelector('[type="submit"]').disabled = !field.value.trim() || !!currentChat.busy;
  }
  else if (field.name === "consent") currentChat.consent = field.checked;
  else currentChat.fields[field.name] = field.type === "checkbox" ? field.checked : field.value;
});

app.addEventListener("keydown",event => {
  const field = event.target;
  if (event.key === "Escape") {
    const open = field.closest('[data-chat-form="message"]')?.querySelector("[data-chat-panel][open]");
    if (open) {
      event.preventDefault();
      open.open = false;
      open.querySelector("summary")?.focus();
    }
    return;
  }
  if (!field.matches('[data-chat-form="message"] [name="question"]') ||
      event.key !== "Enter" || event.shiftKey || event.isComposing || event.keyCode === 229) return;
  event.preventDefault();
  if (!event.repeat && field.value.trim() && !currentChat?.busy) field.form.requestSubmit();
});

app.addEventListener("scroll",event => {
  if (currentChat && event.target.matches?.(".cb-chat-scroll")) currentChat.scrollTop = event.target.scrollTop;
},true);

app.addEventListener("toggle",event => {
  const detail = event.target;
  const chat = currentChat;
  if (!chat || !detail.isConnected) return;
  if (detail.dataset.chatDetail) {
    chat.detailState ||= new Set();
    if (detail.open) chat.detailState.add(detail.dataset.chatDetail);
    else chat.detailState.delete(detail.dataset.chatDetail);
  } else if (detail.dataset.chatPanel) {
    const key = detail.dataset.chatPanel;
    if (detail.open) {
      chat.panel = key;
      detail.parentElement.querySelectorAll("[data-chat-panel][open]").forEach(other => {
        if (other !== detail) other.open = false;
      });
    } else if (chat.panel === key) {
      chat.panel = null;
    }
  }
},true);

app.addEventListener("change",event => {
  const chat = currentChat;
  if (!conversationRoutes.includes(path()) || !chat) return;
  const field = event.target;
  if (field.matches("[data-chat-artifact]")) {
    chat.artifact = Object.hasOwn(evidenceKinds,field.value) ? field.value : "";
    chat.panel = "evidence";
    paint(chat,"[data-chat-artifact]");
  } else if (field.closest("[data-card-answers]")) {
    const key = field.closest("[data-card-answers]").dataset.cardAnswers;
    chat.assessmentChoices ||= new Map();
    chat.assessmentChoices.set(key,{...chat.assessmentChoices.get(key),[field.name]:field.value});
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
    const checking = chat.artifact ? tr("Checking your evidence…","Menyemak bukti anda…") : tr("Working on your request…","Memproses permintaan anda…");
    perform(chat,checking,() => sendTurn(chat),'[name="question"]');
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
  if (!control) return;
  const action = control.dataset.chatAction;
  if (action === "new" && state.workspace && !chat?.busy) {
    const active = chat && isCurrent(chat) ? chat : sessionChat();
    // Ask before replacing a conversation that has messages; an empty one is simply reused.
    if (active.turns?.length && conversationRoutes.includes(path())) {
      active.confirmNew = true;
      return paint(active,"[data-chat-confirm-new] button");
    }
    return freshConversation(active);
  }
  if (action === "confirm-new" && chat && !chat.busy) return freshConversation(chat);
  if (action === "keep-conversation" && chat) {
    chat.confirmNew = false;
    return paint(chat,'[name="question"]');
  }
  if (!chat || !conversationRoutes.includes(path()) || chat.busy) return;
  if (action === "starter") {
    const prompt = starters[focusMode()][Number(control.dataset.index)];
    if (!prompt) return;
    chat.draft = tr(...prompt);
    chat.panel = null;
    return paint(chat,'[name="question"]');
  }
  if (action === "use-evidence" || action === "use-consent") {
    chat.panel = null;
    return paint(chat,'[name="question"]');
  }
  if (action === "next-action") {
    const card = app.querySelector("[data-chat-server-card]");
    card?.focus({preventScroll:true});
    return scrollToNode(card,"start");
  }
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
    chat.panel = "evidence";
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
    },"[data-chat-incident]");
    chat.confirmTask = task.id;
  }
  if (action === "dismiss-card" || action === "confirm-card") {
    const card = chat.cards[Number(control.dataset.index)];
    if (!card || chat.dismissed.has(card.card_id)) return;
    if (action === "dismiss-card") chat.dismissed.add(card.card_id);
    let edits;
    if (action === "confirm-card" && card.type === "record_assessment") {
      const fields = app.querySelector(`[data-card-answers="${CSS.escape(card.card_id)}"]`);
      if (fields && !fields.closest("details").open) {
        fields.closest("details").open = true;
        fields.querySelector("select")?.focus();
        return;
      }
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
    },card.type === "create_incident" ? "[data-chat-incident]" : card.type === "open_report" ?
      "[data-chat-action=print]" : "[data-chat-notice]");
  }
  paint(chat,action === "incident" ? "[data-chat-confirm] input" :
    ["follow-up","dismiss-card"].includes(action) ? '[name="question"]' : "");
});
