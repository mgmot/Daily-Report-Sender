const BLOCK = /^(DIV|P|LI|UL|OL|H[1-6]|BLOCKQUOTE|PRE|TR|TABLE|TBODY|SECTION|ARTICLE|HEADER|FOOTER)$/;
const esc = s => s.replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const MARKS = [["*", "b"], ["_", "i"], ["~", "s"]];

function styleText(s) {
  return MARKS.reduce((t, [m, tag]) => {
    const q = "\\" + m;
    const re = new RegExp(`(^|[^\\w${q}])${q}(?=\\S)([^${q}\\n]*?\\S)${q}(?![\\w${q}])`, "g");
    return t.replace(re, `$1<${tag}>$2</${tag}>`);
  }, esc(s));
}

function inline(line) {
  return line.split(/(`[^`\n]+`|<https?:\/\/[^\s|>]+(?:\|[^>\n]+)?>)/).map((part, i) => {
    if (i % 2 === 0) return styleText(part);
    if (part[0] === "`") return `<code>${esc(part.slice(1, -1))}</code>`;
    const [url, label] = part.slice(1, -1).split(/\|(.*)/s);
    return `<a href="${esc(url)}">${label ? styleText(label) : esc(url)}</a>`;
  }).join("");
}

const lineClass = l => /^\s+[–-] /.test(l) ? ' class="sub"' : /^[-•] /.test(l) ? ' class="item"' : "";

function render(markup) {
  const chunks = markup.replace(/\n$/, "").split(/(```[\s\S]*?```)/);
  return chunks.map((chunk, i) => {
    if (i % 2) return `<pre>${esc(chunk.slice(3, -3))}</pre>`;
    if (i > 0) chunk = chunk.replace(/^\n/, "");
    if (i < chunks.length - 1) chunk = chunk.replace(/\n$/, "");
    if (!chunk && chunks.length > 1) return "";
    return chunk.split("\n").map(l => `<div${lineClass(l)}>${inline(l) || "<br>"}</div>`).join("");
  }).join("");
}

function wrapLines(text, mark) {
  return text.split("\n").map(l => {
    const t = l.trim();
    if (!t || (t.startsWith(mark) && t.endsWith(mark) && t.length > 1)) return l;
    return l.replace(/^(\s*)(.*?)(\s*)$/, `$1${mark}$2${mark}$3`);
  }).join("\n");
}

function inlineText(n) {
  if (n.nodeName === "CODE") return n.textContent ? "`" + n.textContent + "`" : "";
  const text = toMarkup(n);
  if (n.nodeName === "A") {
    const href = n.getAttribute("href") || "";
    if (!/^https?:\/\//.test(href)) return text;
    return !text || text === href ? `<${href}>` : `<${href}|${text}>`;
  }
  const st = n.style || {}, weight = st.fontWeight;
  const bold = weight ? weight === "bold" || +weight >= 600 : /^(B|STRONG)$/.test(n.nodeName);
  const italic = st.fontStyle ? st.fontStyle === "italic" : /^(I|EM)$/.test(n.nodeName);
  const strike = /line-through/.test(`${st.textDecoration} ${st.textDecorationLine}`) || /^(S|DEL|STRIKE)$/.test(n.nodeName);
  let out = strike ? wrapLines(text, "~") : text;
  if (italic) out = wrapLines(out, "_");
  return bold ? wrapLines(out, "*") : out;
}

function blockText(n) {
  if (n.nodeName === "PRE") return "```" + n.textContent + "```";
  if (n.nodeName === "LI") return "- " + toMarkup(n);
  return /^H[1-6]$/.test(n.nodeName) ? wrapLines(toMarkup(n), "*") : inlineText(n);
}

function toMarkup(el) {
  let out = "", pending = false;
  const add = s => { if (pending) { out += "\n"; pending = false; } out += s; };
  const nodes = [...el.childNodes];
  nodes.forEach((n, i) => {
    if (n.nodeName === "BR") return i === nodes.length - 1 && BLOCK.test(el.nodeName) ? null : add("\n");
    if (n.nodeType === 3) return add(n.nodeValue.replace(/ /g, " "));
    if (n.nodeType !== 1 || /^(STYLE|SCRIPT|META|TITLE|LINK)$/.test(n.nodeName)) return;
    if (!BLOCK.test(n.nodeName)) return add(inlineText(n));
    if (out && !out.endsWith("\n") && !pending) out += "\n";
    add(blockText(n));
    pending = true;
  });
  return out;
}

function htmlToMarkup(html) {
  const box = document.createElement("div");
  box.innerHTML = html;
  const walk = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
  const texts = [];
  while (walk.nextNode()) texts.push(walk.currentNode);
  texts.forEach(t => {
    if (t.parentElement.closest("pre")) return;
    if (/^\s*$/.test(t.nodeValue) && /\n/.test(t.nodeValue)) t.remove();
    else t.nodeValue = t.nodeValue.replace(/\s+/g, " ");
  });
  return toMarkup(box).replace(/\n{3,}/g, "\n\n").trim();
}
