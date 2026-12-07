import {articleId,articleList,language,languagePicker,officialReferences,serviceName,serviceNames,textList,tr,translations} from "./shared.js";

export function knowledgePage(route) {
  const id = articleId(/^knowledge-(.+)$/.exec(route)?.[1]);
  return id ? `${intro(tr("Knowledge article","Artikel pengetahuan"),tr("Practical steps and official references.","Langkah praktikal dan rujukan rasmi."))}
      <p><a href="#knowledge">${tr("Back to knowledge library","Kembali ke pustaka pengetahuan")}</a></p>
      <div class="stack" data-cb-article="${id}" aria-busy="true"><p role="status">${tr("Loading article…","Memuatkan artikel…")}</p></div>` :
    `${intro(tr("Knowledge library","Pustaka pengetahuan"),
      tr("Find practical guides for protecting accounts, checking requests and responding to incidents.",
        "Cari panduan praktikal untuk melindungi akaun, menyemak permintaan dan menangani insiden."))}
    <div class="stack"><section class="card stack"><h2>${tr("Search guides","Cari panduan")}</h2>
      <form class="stack" data-cb-form="knowledge">
        ${languagePicker()}<div class="form-grid">
        <label class="field">${tr("Search terms","Kata carian")}<input type="text" name="query" maxlength="200" autocomplete="off" required></label>
        <label class="field">${tr("Service","Perkhidmatan")}<select name="module" aria-label="${tr("Service","Perkhidmatan")}">
          <option value="">${tr("All services","Semua perkhidmatan")}</option>
          ${Object.entries(serviceNames).map(([key,label]) => `<option value="${key}">${label}</option>`).join("")}</select></label></div>
        ${errorBox()}<div><button class="button" type="submit">${tr("Search","Cari")}</button></div>
      </form><div data-cb-matches class="stack" aria-live="polite"></div></section>
      <section class="card stack"><h2>${tr("Browse all guides","Lihat semua panduan")}</h2>
        ${tr("",'<p class="small muted">Gunakan carian untuk ringkasan dalam Bahasa Malaysia. Senarai penuh dan langkah artikel dipaparkan dalam bahasa Inggeris.</p>')}
        <div data-cb-library aria-busy="true"><p role="status">${tr("Loading guides…","Memuatkan panduan…")}</p></div></section></div>`;
}

function articleView(article) {
  const translated = language() === "ms" ? translations.get(article.id) : null;
  const data = translated || article;
  const lang = translated ? "ms" : "en";
  return `<article class="card stack"><div>${tag(serviceName(article.module))}
    ${article.urgent ? tag(tr("Urgent guidance","Panduan segera")) : ""}</div>
    <h2 lang="${lang}">${esc(data.title)}</h2><p lang="${lang}">${esc(data.summary)}</p>
    <h3>${tr("Steps to take","Langkah yang perlu diambil")}</h3>${textList(article.steps,"ol")}
    ${article.references.length ? `<h3>${tr("Official references","Rujukan rasmi")}</h3>${officialReferences(article.references)}` : ""}
    ${serviceName(article.module) ? `<div>${link(article.module,tr("Open service","Buka perkhidmatan"),"secondary")}</div>` : ""}
    </article>`;
}

export async function loadKnowledge(main) {
  const output = main.querySelector("[data-cb-article],[data-cb-library]");
  if (!output) return;
  try {
    const id = output.dataset.cbArticle;
    const result = await request(id ? `/api/knowledge/${id}` : "/api/knowledge");
    if (output.isConnected) output.innerHTML = id ? articleView(result.article) : articleList(result.articles);
  } catch (error) {
    if (output.isConnected) output.innerHTML = `<p class="error" role="alert">${esc(error.message)}</p>`;
  } finally { output.removeAttribute("aria-busy"); }
}

export async function searchKnowledge(form) {
  const output = form.parentElement.querySelector("[data-cb-matches]");
  output.textContent = tr("Searching…","Mencari…");
  const key = form.elements.module.value;
  const locale = language();
  try {
    const result = await request("/api/knowledge/search","POST",{
      query:form.elements.query.value.trim(),locale,...(serviceName(key) ? {module:key} : {}),
    });
    if (!form.isConnected) return;
    output.innerHTML = result.articles.length ? articleList(result.articles,locale) :
      empty(tr("No matching guides. Try another term.","Tiada panduan sepadan. Cuba kata carian lain."));
  } catch (error) {
    output.textContent = "";
    throw error;
  }
}
