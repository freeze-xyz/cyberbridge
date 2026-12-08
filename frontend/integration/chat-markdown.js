// A deliberately small Markdown subset. Only fixed tags are emitted and every
// input token is escaped. Links, images, attributes and raw HTML stay text.
function inline(text) {
  let offset = 0;
  let result = "";
  for (const match of text.matchAll(/\*\*([^*\n]+)\*\*|`([^`\n]+)`/g)) {
    result += esc(text.slice(offset,match.index));
    result += match[1] ? `<strong>${esc(match[1])}</strong>` : `<code>${esc(match[2])}</code>`;
    offset = match.index + match[0].length;
  }
  return result + esc(text.slice(offset));
}

export function chatMarkdown(value) {
  const blocks = [];
  let paragraph = [];
  let list = [];
  let listTag = "";
  const flushParagraph = () => {
    if (paragraph.length) blocks.push(`<p>${paragraph.map(inline).join("<br>")}</p>`);
    paragraph = [];
  };
  const flushList = () => {
    if (listTag) blocks.push(`<${listTag}>${list.map(item => `<li>${inline(item)}</li>`).join("")}</${listTag}>`);
    listTag = "";
    list = [];
  };
  for (const raw of String(value ?? "").replaceAll("\r\n","\n").split("\n")) {
    const line = raw.trim();
    const heading = /^(#{1,6})\s+(.+)$/.exec(line);
    const item = /^(?:([-*+])|(\d{1,4})\.)\s+(.+)$/.exec(line);
    if (item) {
      flushParagraph();
      const tag = item[1] ? "ul" : "ol";
      if (listTag !== tag) flushList();
      listTag = tag;
      list.push(item[3]);
      continue;
    }
    flushList();
    if (!line || heading) flushParagraph();
    if (heading) {
      const tag = heading[1].length === 1 ? "h2" : "h3";
      blocks.push(`<${tag}>${inline(heading[2])}</${tag}>`);
    } else if (line) {
      paragraph.push(line);
    }
  }
  flushList();
  flushParagraph();
  return blocks.join("");
}
