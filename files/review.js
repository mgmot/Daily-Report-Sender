const editor = document.getElementById("editor");
const status = document.getElementById("status");
const count = document.getElementById("count");
const linkForm = document.getElementById("linkform");
const linkInput = linkForm.querySelector("input");
let markup = DRAFT, savedRange = null, timer, LIMIT = 4096;

document.execCommand("defaultParagraphSeparator", false, "div");

function show(text) {
  markup = text;
  editor.innerHTML = render(text);
  updateCount();
}

function updateCount() {
  const n = markup.trimEnd().length;
  count.textContent = `${n.toLocaleString()} / ${LIMIT.toLocaleString()}`;
  count.classList.toggle("over", n > LIMIT);
  count.title = n > LIMIT ? "Google Chat rejects messages over 4,096 characters" : "";
}

function changed() {
  markup = toMarkup(editor);
  updateCount();
  clearTimeout(timer);
  status.textContent = "Editing…";
  timer = setTimeout(() => post("/save", markup).then(() => status.textContent = "Saved. Your edits go out at 5:00 PM."), 600);
}

const isLine = (l, pr) => l.startsWith(`- ${pr.summary} (`);
const lineHours = pr => ((markup.split("\n").find(l => isLine(l, pr)) || "").match(/ · ([\d.]+)h$/) || [])[1] || "";

function setHours(pr, h) {
  show(markup.split("\n").map(l => {
    if (!isLine(l, pr)) return l;
    const base = l.replace(/ · [\d.]+h$/, "");
    return Number(h) > 0 ? `${base} · ${h}h` : base;
  }).join("\n"));
  changed();
}

const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const STATES = { "done": "Done", "in review": "In review", "in progress": "In progress" };

function renderTasks(prs) {
  const list = document.getElementById("tasks");
  list.replaceChildren(...prs.map(pr => {
    const title = pr.url ? el("a", { href: pr.url, target: "_blank", rel: "noopener", textContent: pr.title })
      : el("span", { textContent: pr.title });
    const hours = el("input", { type: "number", min: 0, step: 0.5, inputMode: "decimal", value: lineHours(pr) });
    hours.setAttribute("aria-label", `Hours on ${pr.title}`);
    hours.oninput = () => setHours(pr, hours.value);
    const time = pr.when ? el("span", { className: "claude", textContent: pr.when }) : el("span");
    const li = el("li", { className: "task" },
      el("div", { className: "task-head" }, el("span", { className: "dot" }),
        el("span", { textContent: STATES[pr.status] || pr.status }), el("span", { className: "project", textContent: pr.project })),
      title, el("div", { className: "task-foot" }, time, el("label", { className: "hours" }, hours, "h")));
    li.dataset.status = pr.status;
    return li;
  }));
  if (!prs.length) list.replaceChildren(el("li", { className: "empty", textContent: "No pull requests in today's window. Write what you did in the report." }));
}

async function post(path, body = "") {
  const res = await fetch(path, { method: "POST", headers: { "X-Report": "1" }, body });
  return res.json();
}

function finish(msg) {
  status.textContent = `${msg}. You can close this tab.`;
  document.querySelectorAll("button, input").forEach(b => b.disabled = true);
  editor.contentEditable = "false";
}

async function act(path, busy) {
  const buttons = document.querySelectorAll(".actions button");
  status.textContent = busy;
  buttons.forEach(b => b.disabled = true);
  try {
    const r = await post(path, path === "/send" ? markup : "");
    if (r.done) return finish(r.msg);
    if (path === "/regen") { show(r.text); renderTasks(r.prs); }
    status.textContent = r.msg;
    buttons.forEach(b => b.disabled = false);
  } catch {
    finish("The review window has closed; the 5:00 PM job will send your saved draft");
  }
}

function insertCode() {
  const code = getSelection().anchorNode?.parentElement?.closest("#editor code");
  if (code) code.replaceWith(code.textContent);
  else document.execCommand("insertHTML", false, `<code>${esc(getSelection().toString() || "code")}</code>`);
  changed();
}

function openLink() {
  const sel = getSelection();
  savedRange = sel.rangeCount && editor.contains(sel.anchorNode) ? sel.getRangeAt(0) : null;
  linkForm.hidden = false;
  linkInput.focus();
}

linkForm.onsubmit = e => {
  e.preventDefault();
  const url = linkInput.value.trim();
  linkForm.hidden = true;
  linkInput.value = "";
  editor.focus();
  if (savedRange) getSelection().removeAllRanges(), getSelection().addRange(savedRange);
  if (getSelection().isCollapsed) document.execCommand("insertHTML", false, `<a href="${esc(url)}">${esc(url)}</a>`);
  else document.execCommand("createLink", false, url);
  changed();
};
linkInput.onkeydown = e => { if (e.key === "Escape") { linkForm.hidden = true; editor.focus(); } };

const COMMANDS = { bold: () => document.execCommand("bold"), italic: () => document.execCommand("italic"),
  strike: () => document.execCommand("strikeThrough"), code: insertCode, link: openLink };
document.querySelectorAll("[data-cmd]").forEach(b => {
  b.onmousedown = e => e.preventDefault();
  b.onclick = () => { editor.focus(); COMMANDS[b.dataset.cmd](); if (b.dataset.cmd !== "link") changed(); };
});

editor.addEventListener("input", changed);
editor.addEventListener("keydown", e => {
  if (!(e.metaKey || e.ctrlKey)) return;
  const key = e.key.toLowerCase();
  const cmd = key === "k" ? "link" : key === "e" ? "code" : key === "x" && e.shiftKey ? "strike" : null;
  if (cmd) { e.preventDefault(); COMMANDS[cmd](); if (cmd === "strike") changed(); }
});
editor.addEventListener("paste", e => {
  e.preventDefault();
  const html = e.clipboardData.getData("text/html");
  const text = html ? htmlToMarkup(html) : e.clipboardData.getData("text/plain");
  document.execCommand("insertHTML", false, text.split("\n").map(inline).join("<br>"));
});
document.addEventListener("selectionchange", () => {
  if (!editor.contains(getSelection().anchorNode)) return;
  ["bold", "italic", "strikeThrough"].forEach((c, i) =>
    document.querySelectorAll("[data-cmd]")[i].setAttribute("aria-pressed", document.queryCommandState(c)));
  document.querySelector("[data-cmd=code]").setAttribute("aria-pressed", !!getSelection().anchorNode?.parentElement?.closest("#editor code"));
});

[["send", "Sending…"], ["regen", "Rewriting the report…"], ["skip", "Skipping…"]]
  .forEach(([id, busy]) => document.getElementById(id).onclick = () => act(`/${id}`, busy));

function tick() {
  const now = new Date(), end = new Date().setHours(17, 0, 0, 0), left = end - now;
  const mins = Math.ceil(left / 60000);
  document.getElementById("left").textContent = left > 0 ? (mins > 59 ? `${Math.floor(mins / 60)}h ${mins % 60}m` : `${mins} min`) : "Due now";
  document.getElementById("left-note").textContent = left > 0 ? "until it sends at 5:00 PM" : "sends at the next check, every 10 min";
  document.getElementById("drain").style.transform = `scaleX(${Math.min(1, Math.max(0, left / 1200000))})`;
}

document.getElementById("day").textContent = `Report for ${new Date().toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric" })}`;
show(DRAFT);
renderTasks(PRS);
tick();
setInterval(tick, 1000);
