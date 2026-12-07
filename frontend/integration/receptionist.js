import {articleList,englishContent,language,languagePicker,serviceName,textList,tr,workspaceTarget} from "./shared.js";

export function receptionPage() {
  return `${intro(tr("Receptionist","Penyambut tetamu"),
    tr("Describe what happened to find the right security service.","Terangkan apa yang berlaku untuk mencari perkhidmatan yang sesuai."))}
    <section class="card stack">
      <h2>${tr("How can we help?","Bagaimanakah kami boleh membantu?")}</h2>
      <p class="notice">${tr("Leave out passwords, recovery codes and customer details. CyberBridge uses rules to route your request without storing it or sending it to a model.",
        "Jangan masukkan kata laluan, kod pemulihan atau maklumat pelanggan. CyberBridge menggunakan peraturan tanpa menyimpan atau menghantar permintaan anda kepada model.")}</p>
      <form class="stack" data-cb-form="receptionist">
        ${languagePicker()}
        <label class="field">${tr("What happened?","Apakah yang berlaku?")}
          <textarea name="message" rows="4" required maxlength="600" autocomplete="off"></textarea></label>
        ${errorBox()}
        <div><button type="submit" class="button">${tr("Get guidance","Dapatkan panduan")}</button></div>
      </form>
      <div data-cb-reception aria-live="polite" class="stack"></div>
    </section>`;
}

const translatedTargets = {
  secure:"Mulakan semakan keselamatan","secure-findings":"Semak penemuan terbuka",
  verify:"Semak mesej","recover-new":"Laporkan insiden",services:"Pilih perkhidmatan",
};

export async function submitReception(form) {
  const output = form.parentElement.querySelector("[data-cb-reception]");
  output.textContent = tr("Finding the next step…","Mencari langkah seterusnya…");
  const locale = language();
  try {
    const result = await request("/api/receptionist","POST",{message:form.elements.message.value.trim(),locale});
    if (!form.isConnected) return;
    form.reset();
    const target = workspaceTarget(result.next?.page);
    const label = locale === "ms" ? translatedTargets[target] || "Teruskan insiden terbuka" : result.next?.label;
    output.innerHTML = `
      ${result.urgent ? `<div class="error cb-urgent" tabindex="-1">
        <h3>${tr("Act now","Bertindak sekarang")}</h3>${textList(result.emergency,"ol")}${englishContent()}</div>` : ""}
      ${result.route ? `<h3>${tr("Suggested service","Perkhidmatan dicadangkan")}: ${esc(serviceName(result.route))}</h3>` : ""}
      <p>${esc(result.reply)}</p>
      ${target && label ? `<div>${link(target,esc(label),"secondary")}</div>` : ""}
      <p class="small muted">${esc(tr(
        `${result.workspace.open_cases} open cases · ${result.workspace.open_findings} open findings · ${result.workspace.active_reviews} active reviews`,
        `${result.workspace.open_cases} kes terbuka · ${result.workspace.open_findings} penemuan terbuka · ${result.workspace.active_reviews} semakan aktif`))}</p>
      ${result.articles.length ? `<h3>${tr("Related guides","Panduan berkaitan")}</h3>${articleList(result.articles,locale)}` : ""}`;
    output.querySelector(".cb-urgent")?.focus();
  } catch (error) {
    output.textContent = "";
    throw error;
  }
}
