import {articleList,connectionList,date,englishContent,language,languagePicker,localCode,officialReferences,priorityList,priorityTag,sourceLabel,textList,tr,workspaceTarget} from "./shared.js";

export function reportPage() {
  return `${intro(tr("Security report","Laporan keselamatan"),
    tr("Generate a snapshot of your current findings, actions and incidents.","Jana ringkasan penemuan, tindakan dan insiden semasa."))}
    <section class="card stack cb-print-controls"><form data-cb-form="report" class="stack">${languagePicker()}
    ${errorBox()}<div class="inline"><button class="button" type="submit">${tr("Generate report","Jana laporan")}</button>
      <button class="button secondary" type="button" data-cb-print hidden>${tr("Print / Save as PDF","Cetak / Simpan sebagai PDF")}</button></div></form>
    <p class="small muted">${tr("Use your browser’s print dialog to save a PDF.","Gunakan dialog cetak pelayar untuk menyimpan PDF.")}</p></section>
    <div data-cb-report class="stack" aria-live="polite"></div>`;
}

function reportCounts(summary) {
  const coverage = summary.coverage;
  const rows = [
    [tr("Registered assets","Aset berdaftar"),summary.assets],
    [tr("Assessment coverage","Liputan penilaian"),`${coverage.answered}/${coverage.total}`],
    [tr("Open findings","Penemuan terbuka"),Object.entries(summary.open_findings).map(([key,value]) => `${localCode(key)}: ${value}`).join(" · ") || "0"],
    [tr("Actions","Tindakan"),Object.entries(summary.actions).map(([key,value]) => `${localCode(key)}: ${value}`).join(" · ") || "0"],
    [tr("Active Verify reviews","Semakan Verify aktif"),summary.active_reviews],
    [tr("Incidents","Insiden"),Object.entries(summary.incidents).map(([key,value]) =>
      `${key === "open" ? tr("Open","Terbuka") : localCode(key)}: ${value}`).join(" · ")],
  ];
  return `<dl class="report-counts">${rows.map(([key,value]) => `<div><dt>${key}</dt><dd>${esc(value)}</dd></div>`).join("")}</dl>`;
}

function reportSection(title, rows, emptyMessage = tr("No records in this section.","Tiada rekod dalam bahagian ini.")) {
  return `<section class="report-section stack"><h3>${title}</h3>${rows || empty(emptyMessage)}</section>`;
}

function reportWebsite(website) {
  if (!website) return "";
  const practice = website.target === "controlled_demonstration";
  return reportSection(practice ? tr("Practice website assessment","Penilaian laman web latihan") : tr("Website assessment","Penilaian laman web"),
    `<p class="notice" lang="en">${esc(website.label)}</p><p lang="en">${esc(website.statement)}</p>
    <p>${tr("Score","Skor")}: ${esc(website.score)} · ${tr("Risk band","Tahap risiko")}: ${esc(localCode(website.band))}
    · ${tr("Confidence","Keyakinan")}: ${esc(localCode(website.confidence))}</p>
    ${website.findings.map(item => `<div class="report-item"><h4 lang="en">${esc(item.check)}</h4>
      <div>${priorityTag(item.priority)} ${esc(item.owasp.join(", "))}</div><p lang="en">${esc(item.remediation)}</p></div>`).join("")}
    ${website.comparison ? `<p>${tr("Change since last check","Perubahan sejak semakan terdahulu")}:
      ${esc(website.comparison.score_change)} · ${esc(website.comparison.resolved.length)} ${tr("resolved","diselesaikan")} ·
      ${esc(website.comparison.persisting.length)} ${tr("still present","masih ada")} · ${esc(website.comparison.new.length)} ${tr("new","baharu")}</p>` : ""}`);
}

export function reportDocument(data, relatedRecords = []) {
  const evidence = relatedRecords.flatMap(item => {
    const target = workspaceTarget(item.target);
    return target ? [`<li><a href="#${target}">${esc(item.label)}</a></li>`] : [];
  });
  const {report,summary,priorities,connections,secure,improvements,website,verify,recover,articles} = data;
  const overview = data.executive_summary;
  return `<article class="card stack report-sheet" aria-labelledby="report-title">
    <header class="report-heading"><div><h2 id="report-title">${esc(report.business)}</h2><p>${esc(report.sector)} · ${date(report.generated_at)}</p>
      <p class="small">${tr("Security report","Laporan keselamatan")} · v${esc(report.version)}</p></div>${tile("actions")}</header>
    <div class="report-body stack"><p class="notice" lang="en">${esc(report.disclaimer)}</p>${englishContent()}
    ${evidence.length ? reportSection(tr("Conversation evidence links","Pautan bukti perbualan"),`<ul>${evidence.join("")}</ul>`) : ""}
    ${overview ? `<section class="report-section report-executive stack"><h3>${tr("Executive summary","Ringkasan eksekutif")}</h3>
      <p lang="en"><strong>${esc(overview.headline)}</strong></p>${textList(overview.points,"ul","en")}
      ${overview.first_action ? `<p><strong>${tr("Start with","Mulakan dengan")}:</strong> <span lang="en">${esc(overview.first_action)}</span></p>` : ""}
      <p class="small muted" lang="en">${esc(overview.basis)}</p></section>` : ""}
    ${reportSection(tr("Workspace summary","Ringkasan ruang kerja"),reportCounts(summary))}
    ${reportSection(tr("Ranked next actions","Tindakan mengikut keutamaan"),priorityList(priorities))}
    ${reportSection(tr("Connections across services","Perkaitan antara perkhidmatan"),connectionList(connections,articles))}
    ${reportSection(tr("Secure findings","Penemuan Secure"),secure.map(item => `<div class="report-item">
      <h4 lang="en">${esc(item.title)}</h4><div class="inline">${priorityTag(item.priority)}${tag(localCode(item.status))}${tag(sourceLabel(item.provenance))}</div>
      ${item.asset ? `<p>${tr("Asset","Aset")}: ${esc(item.asset)}</p>` : ""}
      ${textList(item.steps,"ol","en")}<p lang="en">${esc(item.confirm)}</p></div>`).join(""))}
    ${reportSection(tr("Self-reported improvements","Penambahbaikan dilaporkan sendiri"),textList(improvements.self_reported,"ul","en"))}
    ${reportWebsite(website)}
    ${reportSection(tr("Verify reviews","Semakan Verify"),verify.map(item => `<div class="report-item"><h4>${esc(item.label)}</h4>
      <p>${date(item.recorded_at)} · ${esc(sourceLabel(item.provenance))}</p>${textList(item.indicators,"ul","en")}</div>`).join(""))}
    ${reportSection(tr("Recover incidents","Insiden Recover"),recover.map(item => `<div class="report-item"><h4>${esc(item.title)}</h4>
      <div class="inline">${tag(item.status === "open" ? tr("Open","Terbuka") : localCode(item.status))}${tag(localCode(item.urgency))}${tag(sourceLabel("user_reported"))}</div>
      <p lang="en">${esc(item.next_action)}</p><p>${tr("Steps completed","Langkah selesai")}: ${esc(item.progress.done)}/${esc(item.progress.total)}</p>
      ${officialReferences(item.reporting)}</div>`).join(""))}
    ${reportSection(tr("Related guides","Panduan berkaitan"),articles.length ? articleList(articles,report.locale) : "")}
    </div></article>`;
}


export async function generateReport(form) {
  const output = app.querySelector("[data-cb-report]");
  const print = form.querySelector("[data-cb-print]");
  print.hidden = true;
  output.textContent = tr("Generating report…","Menjana laporan…");
  try {
    const result = await request("/api/reports/summary","POST",{locale:language()});
    if (!form.isConnected) return;
    output.innerHTML = reportDocument(result);
    print.hidden = false;
  } catch (error) {
    output.textContent = "";
    throw error;
  }
}
