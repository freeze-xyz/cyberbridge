"use strict";

const assistantText = {
  en: {
    title:"AI Assistant", intro:"Ask about your business security, understand a result or practice with a training example.",
    offline:"Offline workspace guidance", live:"Bedrock training enabled", disabled:"Live Bedrock is off",
    privacy:"Workspace guidance uses your saved records on this server. The optional Bedrock exercises use built-in fictional examples.",
    ask:"Ask about your business", question:"Your question", placeholder:"How can I protect our business email?",
    caseQuestion:"What does this saved report mean, and what should I do next?",
    auto:"Choose for me", specialist:"Service", asset:"Focus on an asset", all:"Use relevant workspace records", send:"Ask assistant",
    reset:"Clear conversation", starter:"Try asking what to do after a suspicious invoice or how to protect staff accounts.",
    evidence:"Workspace context and evidence", steps:"Suggested next steps", open:"Open", billed:"Estimated inference cost",
    pilot:"Bedrock training exercises", terms:"I approve sending this built-in fictional example through global inference, which may process it outside Malaysia.",
    run:"Run with Bedrock", screenshot:"Screenshot review", screenshotNote:"Practice reading a visible setting in a built-in screenshot.",
    selected:"A retained workspace screenshot is selected. You can open its evidence record for human review.",
    category:"Training screenshot", sample:"Read training sample", saved:"Check saved evidence", result:"Screenshot result",
    localSample:"Known training sample", unknown:"Unknown", inferred:"AI interpretation", self_reported:"Self-reported",
    observed:"Observed", independently_verified:"Independently verified", guidance:"Offline guidance", loading:"Working…",
  },
  ms: {
    title:"Pembantu AI", intro:"Tanya tentang keselamatan perniagaan, fahami keputusan atau berlatih dengan contoh.",
    offline:"Panduan ruang kerja luar talian", live:"Latihan Bedrock tersedia", disabled:"Bedrock langsung dimatikan",
    privacy:"Panduan menggunakan rekod yang disimpan pada pelayan ini. Latihan Bedrock menggunakan contoh rekaan terbina dalam.",
    ask:"Tanya tentang perniagaan anda", question:"Soalan anda", placeholder:"Bagaimanakah saya boleh melindungi e-mel perniagaan?",
    caseQuestion:"Apakah maksud laporan ini dan apakah langkah seterusnya?",
    auto:"Pilih untuk saya", specialist:"Perkhidmatan", asset:"Tumpukan pada aset", all:"Guna rekod ruang kerja berkaitan", send:"Tanya pembantu",
    reset:"Kosongkan perbualan", starter:"Cuba tanya cara menyemak invois mencurigakan atau melindungi akaun kakitangan.",
    evidence:"Konteks dan bukti", steps:"Langkah yang dicadangkan", open:"Buka", billed:"Anggaran kos inferens",
    pilot:"Latihan Bedrock", terms:"Saya bersetuju menghantar contoh rekaan ini melalui inferens global yang boleh diproses di luar Malaysia.",
    run:"Jalankan dengan Bedrock", screenshot:"Semakan tangkapan skrin", screenshotNote:"Berlatih membaca tetapan dalam tangkapan skrin latihan.",
    selected:"Tangkapan skrin ruang kerja dipilih. Buka rekod bukti untuk semakan manusia.",
    category:"Tangkapan skrin latihan", sample:"Baca sampel latihan", saved:"Semak bukti tersimpan", result:"Keputusan tangkapan skrin",
    localSample:"Sampel latihan", unknown:"Tidak diketahui", inferred:"Tafsiran AI", self_reported:"Dilaporkan sendiri",
    observed:"Diperhatikan", independently_verified:"Disahkan secara bebas", guidance:"Panduan luar talian", loading:"Sedang diproses…",
  },
};
const assistantRoutes = {secure:"Secure",verify:"Verify",recover:"Recover"};
const assistantCategories = {
  mfa:["Second sign-in step","Pengesahan dua langkah"],
  google_account:["Google account security","Keselamatan akaun Google"],
  microsoft_account:["Microsoft account security","Keselamatan akaun Microsoft"],
  cloud_sharing:["Cloud sharing","Perkongsian awan"],
  employee_access:["Employee access","Akses pekerja"],
  website_admin:["Website administration","Pentadbiran laman web"],
  backups:["Backups","Sandaran"],
};

function newAssistant() {
  return {locale:"en",turns:[],last:"auto",category:"mfa",screenshot:null,captureResult:null,config:null,pending:false,expanded:false};
}

function assistantUsage(usage,t) {
  return usage ? `<p class="small muted">${t.billed} · USD ${(usage.estimated_micro_usd / 1000000).toFixed(6)}
    · ${usage.input_tokens} in / ${usage.output_tokens} out</p>` : "";
}

function assistantReply({question,reply,locale}, arrived = false) {
  const t = assistantText[locale];
  const source = reply.mode === "live_synthetic" ? "Bedrock · Claude" : t.offline;
  const facts = reply.facts.map(fact => `<li>${tag(t[fact.provenance])}
    ${fact.link ? `<a href="#${esc(fact.link)}">${esc(fact.text)}</a>` : esc(fact.text)}</li>`).join("");
  return `<article class="assistant-turn stack${arrived ? " assistant-arrived" : ""}" lang="${locale}">
    ${question ? `<div class="assistant-question"><strong>${t.question}</strong><p>${esc(question)}</p></div>` : ""}
    <div class="assistant-bubble stack">
    <div class="assistant-answer-source inline">${tile("assist")}${tag(source,true)}${reply.route ? tag(assistantRoutes[reply.route]) : ""}</div>
    ${reply.messages.map(message => `<p>${esc(message)}</p>`).join("")}
    ${facts ? `<div><h3>${t.evidence}</h3><ul class="assistant-list">${facts}</ul></div>` : ""}
    ${reply.steps.length ? `<div><h3>${t.steps} ${tag(t[reply.step_provenance])}</h3>
    <ol class="assistant-list">${reply.steps.map(step => `<li>${esc(step)}</li>`).join("")}</ol></div>` : ""}
    ${reply.uncertainty ? `<p class="small muted">${esc(reply.uncertainty)}</p>` : ""}${assistantUsage(reply.usage,t)}
    ${reply.link ? `<p><a href="#${esc(reply.link)}">${t.open} ${assistantRoutes[reply.route]}</a> · <a href="#actions">Action Center</a></p>` : ""}
    </div>
  </article>`;
}

function assistantResult(result,t) {
  if (!result) return "";
  const source = result.provenance === "synthetic_fixture" ? t.localSample : t[result.provenance];
  return `<div class="assistant-turn stack" data-assistant-result><h3>${t.result}</h3>
    <div class="inline">${tag(source,true)}<strong>${esc(result.setting)} · ${esc(result.value === "UNKNOWN" ? t.unknown : result.value)}</strong></div>
    <p>${esc(result.explanation)}</p>${assistantUsage(result.usage,t)}
    ${result.link ? `<a href="#${esc(result.link)}">${t.open} Secure</a>` : ""}</div>`;
}

function assistantLayoutLabel(expanded) {
  return expanded ? tr("Fit conversation","Muatkan perbualan") : tr("Expand conversation","Besarkan perbualan");
}

function toggleAssistantLayout(button) {
  const expanded = !state.assistant.expanded;
  state.assistant.expanded = expanded;
  button.closest(".assistant-page").classList.toggle("assistant-expanded",expanded);
  button.setAttribute("aria-expanded",expanded);
  button.innerHTML = `${icon(expanded ? "contract" : "expand")}<span>${assistantLayoutLabel(expanded)}</span>`;
}

function assistantPage(route, arrived = false) {
  const {locale,category,screenshot,captureResult,config,expanded} = state.assistant;
  const t = assistantText[locale];
  const live = config?.live_synthetic === true;
  const capture = /^assistant-capture-(image-[0-9a-f]{32})$/.exec(route)?.[1];
  const caseId = /^assistant-case-((?:verify|incident)-[0-9a-f]{32})$/.exec(route)?.[1];
  const turns = state.assistant.turns.filter(turn => turn.caseId === caseId);
  const approval = `<label class="choice"><input type="checkbox" name="approved" required>${t.terms}</label>`;
  const specialties = Object.entries(assistantRoutes).map(([key,label]) => `<option value="${key}">${label}</option>`).join("");
  const assetOptions = state.workspace.assets.map(asset => `<option value="${esc(asset.record_id)}">${esc(asset.label)}</option>`).join("");
  const categories = Object.entries(assistantCategories).map(([key,label]) =>
    `<option value="${key}"${key === category ? " selected" : ""}>${label[locale === "ms" ? 1 : 0]}</option>`).join("");
  const image = `<img data-assistant-fixture data-category="${category}"${production ? "" : ` src="/api/assistant/fixture/${category}"`} width="400" height="132" alt="${t.category}">`;
  return `<div class="assistant-page stack${expanded ? " assistant-expanded" : ""}" lang="${locale}">${serviceIntro(t.title,t.intro,"assist")}
    ${assistantNavigation("assistant")}
    <div class="assistant-bar inline"><div class="inline">${tag(t.offline,true)}${tag(live ? t.live : t.disabled,live)}</div>
    <label class="inline">Language / Bahasa<select name="assistant-locale"><option value="en"${locale === "en" ? " selected" : ""}>English</option>
      <option value="ms"${locale === "ms" ? " selected" : ""}>Bahasa Malaysia</option></select></label></div>
    <p class="notice">${t.privacy}</p>
    <div class="assistant-columns">
      <section class="card assistant-conversation" id="assistant-conversation" aria-labelledby="assistant-conversation-title">
      <header class="assistant-conversation-header">
        <div class="inline">${tile("assist")}<h2 id="assistant-conversation-title">${t.ask}</h2></div>
        <button type="button" class="button secondary compact assistant-layout-button" data-event="assistant-layout"
          aria-expanded="${expanded}" aria-controls="assistant-conversation">
          ${icon(expanded ? "contract" : "expand")}<span>${assistantLayoutLabel(expanded)}</span></button>
      </header>
      <div role="log" aria-live="polite" aria-label="${tr("Workspace conversation","Perbualan ruang kerja")}" class="assistant-log stack">
      ${turns.length ? turns.map((turn,index) => assistantReply(turn,arrived && index === turns.length - 1)).join("") : empty(t.starter)}</div>
      <form id="assistant-ask" class="stack"${caseId ? ` data-case="${caseId}"` : ""}>
        <label class="field">${t.question}<textarea name="question" maxlength="1200" rows="3" autocomplete="off" placeholder="${t.placeholder}" required>${caseId && !turns.length ? t.caseQuestion : ""}</textarea></label>
        ${caseId ? "" : `<div class="two-col"><label class="field">${t.specialist}<select name="focus"><option value="auto">${t.auto}</option>${specialties}</select></label>
        <label class="field">${t.asset}<select name="asset_id"><option value="">${t.all}</option>${assetOptions}</select></label></div>`}
        ${errorBox()}<p class="small muted assistant-progress" role="status" data-assistant-pending></p>
        <div class="inline"><button class="button" type="submit">${t.send}${icon("arrow")}</button>
        ${turns.length ? `<button class="button secondary compact" type="button" data-event="assistant-reset">${t.reset}</button>` : ""}</div>
      </form></section>
      <div class="stack"><section class="card stack"><h2>${t.screenshot}</h2>
        ${capture ? `<p>${t.selected}</p><form id="assistant-capture" data-capture="${capture}">
          ${errorBox()}<button class="button secondary" type="submit">${t.saved}</button></form>
          <div aria-live="polite">${assistantResult(captureResult?.evidence_id === capture ? captureResult : null,t)}</div>` : ""}
        <p>${t.screenshotNote}</p>
        <form id="assistant-image" class="stack"><label class="field">${t.category}<select name="category">${categories}</select></label>
          ${image}${errorBox()}<p class="small muted" role="status" data-assistant-pending></p>
          <div><button class="button secondary" type="submit" value="sample" formnovalidate>${t.sample}</button></div>
          ${live ? `${approval}<div><button class="button" type="submit" value="live">${t.run}</button></div>` : ""}</form>
        <div aria-live="polite" data-assistant-sample>${assistantResult(screenshot,t)}</div></section>
        ${live ? `<form id="assistant-pilot" class="card stack"><h2>${t.pilot}</h2>
          <label class="field">${t.specialist}<select name="route">${specialties}</select></label>
          ${approval}${errorBox()}<p class="small muted" role="status" data-assistant-pending></p>
          <div><button class="button" type="submit">${t.run}</button></div></form>` : ""}
      </div>
    </div>
    ${scenarioPanel()}
  </div>`;
}

async function submitAssistant(form,data,button) {
  const assistant = state.assistant;
  if (assistant.pending) return;
  const start = path();
  const locale = assistant.locale;
  const ask = form.id === "assistant-ask";
  const textRequest = ask || form.id === "assistant-pilot";
  const sample = form.id === "assistant-image" && button?.value !== "live";
  const saved = form.id === "assistant-capture";
  const live = !ask && !saved && !sample;
  let body;
  if (ask) {
    body = {mode:"offline",locale,question:data.question,focus:data.focus || "auto",previous:assistant.last};
    if (form.dataset.case) body.case_id = form.dataset.case;
    if (data.asset_id) body.asset_id = data.asset_id;
  } else if (saved) {
    body = {mode:"offline",locale,capture_id:form.dataset.capture};
  } else if (sample) {
    body = {mode:"synthetic_fixture",locale,category:data.category};
  } else {
    body = {mode:"live_synthetic",locale,approved:data.approved === "on"};
    body[textRequest ? "route" : "category"] = textRequest ? data.route : data.category;
    form.dataset.requestId ||= requestId();
    body.request_id = form.dataset.requestId;
  }
  const pending = form.querySelector("[data-assistant-pending]");
  assistant.pending = true;
  form.dataset.assistantBusy = "true";
  if (pending) pending.textContent = assistantText[locale].loading;
  try {
    const result = await request(textRequest ? "/api/assistant" : "/api/assistant/screenshot","POST",body);
    if (state.assistant !== assistant) return;
    if (textRequest) {
      if (ask && result.route) assistant.last = result.route;
      assistant.turns = [...assistant.turns,{question:ask ? data.question.trim() : "",reply:result,locale,
        caseId:form.dataset.case}].slice(-8);
    } else if (saved) {
      assistant.captureResult = result;
    } else if (state.assistant.category === data.category) {
      assistant.screenshot = result;
    }
    if (path() === start) {
      render(false,textRequest);
      document.querySelector(textRequest ? "#assistant-ask textarea" : "#assistant-image select")?.focus({preventScroll:true});
    }
  } catch (error) {
    if (live) {
      form.elements.approved.checked = false;
      error.message += locale === "ms" ? " Pilih latihan lain atau muat semula untuk percubaan baharu." :
        " Choose another exercise or reload for a new attempt.";
    }
    throw error;
  } finally {
    assistant.pending = false;
    delete form.dataset.assistantBusy;
    if (pending) pending.textContent = "";
  }
}

function changeAssistant(field) {
  if (field.form?.id === "assistant-image" && field.name === "category") {
    state.assistant.category = field.value;
    state.assistant.screenshot = null;
    showFixture(field.form.querySelector("[data-assistant-fixture]"),field.value);
    document.querySelector("[data-assistant-sample] [data-assistant-result]")?.remove();
  }
  if (field.name === "category" || field.name === "route") {
    if (field.form?.dataset.requestId) delete field.form.dataset.requestId;
  }
}
