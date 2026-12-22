"use strict";
(() => {
const $ = id => document.getElementById(id);
const data = JSON.parse($("review-data").textContent);
const withText = (id, text) => { $(id).textContent = text; };
const show = (id, visible) => { $(id).hidden = !visible; };
const on = (id, handler) => { $(id).onclick = handler; };
const storageKey = "pdf2md-ocr:1:" + location.pathname + (data.seed ? ":" + data.seed : "");
const docSelect = $("document");
let filter = "pending", current, item, results = [], storageOK = true, zoom = 1;
let records = Object.create(null);
let issues = new Map();
let pages = [];
let blocks = new Map();

for (const [i, doc] of data.docs.entries()) {
  docSelect.add(new Option(doc.name, i));
  for (const p of doc.pages) {
    p.doc = i;
    pages.push(p);
    blocks.set(p.id, p);
    for (const notice of p.items) issues.set(notice.id, [p, notice]);
  }
}
docSelect.add(new Option("Todos los documentos (" + data.docs.length + ")", ""), 0);
docSelect.value = "";
for (const n of [3, 2, 1]) $("severity").add(new Option(data.severity[n], n));
const noIssues = new Option(data.severity[0], 0);
$("severity").add(noIssues);
withText("total", pages.length + " en " + data.docs.length + " PDF");

function banner(message) {
  show("banner", true);
  withText("banner", message);
}
function persist() {
  try {
    localStorage.setItem(storageKey, JSON.stringify(records));
    storageOK = true;
  } catch {
    storageOK = false;
    banner("El navegador no pudo guardar los cambios. Exporta tus decisiones antes de cerrar.");
  }
}
function valid(p, issue, entry) {
  if (p.missing || !entry || entry.revision !== issue.revision) return false;
  if (entry.action === "confirm") return true;
  if (entry.action !== "correct" || typeof entry.old !== "string" ||
      typeof entry.value !== "string" || !entry.value.trim() || entry.value === entry.old ||
      /⟦Imagen [0-9]+⟧|<!--\s*(?:Página|pdf-page:)|\r|\0/i.test(entry.value) ||
      (!entry.old && p.text.trim()) || !Number.isSafeInteger(entry.start) || entry.start < 0) return false;
  const start = Array.from(p.text).slice(0, entry.start).join("").length;
  const end = start + entry.old.length;
  if (entry.start > Array.from(p.text).length || p.text.slice(start, end) !== entry.old) return false;
  for (const m of p.text.matchAll(/⟦Imagen [0-9]+⟧/g)) {
    if (start < m.index + m[0].length && end > m.index) return false;
  }
  return true;
}
function decision(what) {
  return valid(issues.get(what.id)[0], what, records[what.id]) ? records[what.id] : null;
}
function overlap(p, issue, edit, source) {
  if (edit.action !== "correct") return false;
  return p.items.some(other => {
    const r = source[other.id];
    return other !== issue && valid(p, other, r) && r.action === "correct" &&
      (edit.start === r.start || (r.start < edit.start + Array.from(edit.old).length &&
       edit.start < r.start + Array.from(r.old).length));
  });
}
function restore(imported, local = false) {
  const merged = Object.assign(Object.create(null), records);
  let count = 0, stale = 0, outside = 0;
  for (const [key, original] of Object.entries(imported)) {
    if (!/^[a-f0-9]{64}\.[a-f0-9]{64}\.[0-9]+$/.test(key) ||
        !original || typeof original.revision !== "string" ||
        !["confirm","correct"].includes(original.action)) throw Error();
    const p = blocks.get(key.split(".")[0]);
    if (!p) {
      if (local) merged[key] = original;
      outside++;
      continue;
    }
    const target = issues.get(key);
    let entry = original;
    if (target && entry.action === "correct" && entry.old && entry.old === target[1].primary &&
        Number.isSafeInteger(entry.start) && entry.start >= 0 && entry.revision === target[1].revision) {
      const pos = p.text.indexOf(entry.old);
      if (pos >= 0 && pos === p.text.lastIndexOf(entry.old)) {
        entry = {...entry, start:Array.from(p.text.slice(0,pos)).length};
      }
    }
    if (!target || !valid(p, target[1], entry)) {
      if (!merged[key]) merged[key] = entry;
      stale++;
      continue;
    }
    if (overlap(p, target[1], entry, merged)) throw Error("Hay correcciones superpuestas.");
    merged[key] = entry;
    count++;
  }
  records = merged;
  return [count, stale, outside];
}
function markStale() {
  for (const p of pages) p.changed = false;
  for (const key of Object.keys(records)) {
    const page = blocks.get(key.split(".")[0]);
    if (page && (!issues.has(key) || !decision(issues.get(key)[1]))) page.changed = true;
  }
}
const initial = {...data.decisions};
for (const key of data.stale) initial[key] = {action:"confirm",revision:""};
try {
  const stored = localStorage.getItem(storageKey);
  restore(stored === null ? initial : JSON.parse(stored), true);
} catch {
  restore(initial, true);
  storageOK = false;
  banner("No se pudieron cargar las decisiones locales. Importa una copia o exporta antes de cerrar.");
}
markStale();
if (data.failures) banner("Hay documentos sin procesar. Consulta los detalles en RESUMEN.md.");

function status(p) {
  const pending = p.items.filter(x => !decision(x));
  if (p.changed || pending.some(x => x.severity)) return "pending";
  return pending.length ? "none" : "done";
}
function rank(p) {
  // Notices are sorted by descending severity. A stale decision requires
  // review even when all the current notices have already been resolved.
  const pending = p.items.find(x => !decision(x));
  return Math.max(pending?.severity ?? 0, p.changed ? 2 : 0);
}
function first(p) {
  if (filter === "pending") return p.items.find(x => !decision(x)) || p.items[0];
  const level = $("severity").value;
  const matches = p.items.filter(x => level === "" || x.severity === Number(level));
  return matches.find(x => !decision(x)) || matches[0] || p.items[0];
}
function badge(el, level, done) {
  el.className = "badge";
  el.dataset.level = done ? "done" : String(level);
  el.textContent = done ? "Revisada" : data.severity[level];
}
function countSaved() {
  let count = 0;
  for (const key of Object.keys(records)) if (issues.has(key) && decision(issues.get(key)[1])) count++;
  withText("saved", count);
  return count;
}
function refresh(prefer, keepItem = false) {
  const severity = $("severity"), pending = filter === "pending";
  severity.options[0].text = pending ? "Prioridad" : "Toda gravedad";
  severity.setAttribute("aria-label", pending ? "Prioridad pendiente" : "Gravedad");
  severity.title = pending ? "Aviso pendiente de mayor gravedad en cada página" : "Gravedad de cualquier aviso";
  noIssues.hidden = pending;
  if (pending && severity.value === "0") severity.value = "";
  const doc = docSelect.value, level = severity.value, number = $("page-number").value.trim();
  results = pages.filter(p => {
    if (doc !== "" && p.doc !== Number(doc)) return false;
    if (number && String(p.number) !== number) return false;
    if (filter !== "all" && status(p) !== filter) return false;
    if (level === "") return true;
    // Count pending pages once, using the same priority as the JSON and MCP.
    return pending ? rank(p) === Number(level) : p.items.some(x => x.severity === Number(level));
  });
  if (filter === "pending") {
    results.sort((a,b) => rank(b) - rank(a) ||
      Number(Boolean(first(b).primary && first(b).reference)) - Number(Boolean(first(a).primary && first(a).reference)));
  }
  for (const btn of document.querySelectorAll("[data-filter]")) {
    btn.setAttribute("aria-pressed", btn.dataset.filter === filter);
  }
  countSaved();
  withText("matches", results.length + (results.length === 1 ? " página" : " páginas") +
    (filter === "pending" ? " por revisar" : ""));
  const fragment = document.createDocumentFragment();
  for (const p of results) {
    const btn = document.createElement("button"), label = document.createElement("span");
    const title = document.createElement("b"), state = document.createElement("span");
    const desc = document.createElement("small"), doc = data.docs[p.doc];
    title.textContent = "Pág. " + p.number;
    badge(state, level === "" ? rank(p) : Number(level), status(p) === "done");
    label.className = "label";
    const count = p.items.filter(x => !decision(x)).length;
    label.textContent = p.changed ? "Revisar de nuevo" : first(p).title +
      (count > 1 ? " (+" + (count-1) + ")" : "");
    desc.textContent = doc.name.split("/").pop();
    btn.title = doc.name;
    btn.append(title, state, label, desc);
    btn.onclick = () => choose(p);
    fragment.append(btn);
  }
  $("queue").replaceChildren(fragment);
  const focus = keepItem ? prefer : results.includes(prefer) ? prefer : results[0];
  choose(focus, keepItem ? item : null, false);
}
function choose(page, notice = null, closeList = true) {
  const previous = current;
  current = page;
  show("workspace", !!page);
  show("empty", !page);
  $("download").disabled = !page || data.docs[page.doc].pages.some(p => p.missing);
  if (!page) return;
  if (closeList) $("sidebar").classList.remove("open");
  const index = results.indexOf(current);
  const doc = data.docs[current.doc];
  const active = $("queue").querySelector("[aria-current]");
  if (active) active.removeAttribute("aria-current");
  const btn = $("queue").children[index];
  if (btn) {
    btn.setAttribute("aria-current", "true");
    btn.scrollIntoView({block: "nearest"});
  }
  $("prev").disabled = index <= 0;
  $("next").disabled = index >= results.length - 1;
  $("pdf").href = doc.pdf + "#page=" + current.number;
  $("pdf").querySelector("span").textContent = doc.name.split("/").pop();
  $("pdf").title = "Abrir " + doc.name;
  $("download").title = $("download").disabled ? "Faltan páginas del documento" : "Descargar copia de " + doc.filename;
  withText("number", "Página " + current.number);
  if (previous !== current) {
    $("scan").src = current.image;
    $("scan").alt = doc.name + ", página " + current.number;
    $("panels").scrollTop = 0;
    zoom = 1;
  }
  showNotice(notice || first(current));
}
function showNotice(notice) {
  item = notice;
  const i = current.items.indexOf(item), len = current.items.length;
  $("inspector").scrollTop = 0;
  $("readings").open = !item.primary && !item.reference && (current.text.length + current.reference.length < 2200);
  show("switch", len > 1);
  withText("which", (i+1) + " de " + len);
  $("back").disabled = !i;
  $("forward").disabled = i + 1 === len;
  withText("trust", current.confidence === "Sin contraste" ? "Sin contraste" :
    current.confidence === "No aplica" ? "Confianza no aplicable" : "Confianza " + current.confidence.toLowerCase());
  $("trust").style.setProperty("--tone", ({"Baja":"#c23c2c","Alta":"#12835e","Media":"#bc7b10"})[current.confidence] || "#65768a");
  withText("explain", current.reason);
  withText("coverage", current.source + ". Datos de texto revisados " + current.observations +
    ". Celdas contrastadas " + current.cells + ". Tablas editables " + current.tables + ".");
  badge($("priority"), item.severity, false);
  withText("title", item.code === "resolution" ? "Número de resolución" : item.title);
  withText("why", item.reason);
  withText("where", item.context);
  show("changed", current.changed);
  withText("changed", "La evidencia anterior ya no coincide. Revisa esta página de nuevo.");
  show("values", item.primary || item.reference);
  for (const field of ["primary", "reference"]) {
    withText(field, item[field] || "Sin identificar");
    $(field).classList.toggle("absent", !item[field]);
  }
  withText("from", current.source);
  withText("other-name", current.source);
  $("other").value = current.reference;
  show("other-label", !!current.reference);
  $("original").value = current.text.trim() || "Sin texto";
  show("editor", false);
  const r = decision(item);
  show("actions", !r && !current.missing);
  show("done-actions", !!r);
  show("answer", !!r);
  $("confirm").title = "Confirmar el Markdown original para este aviso";
  if (r) {
    withText("decision", r.action === "correct" ? "Corrección guardada" : "Markdown confirmado");
    withText("result", r.action === "correct" ? r.value : "Se mantiene la lectura original.");
    $("continue").disabled = !pages.some(p => status(p) === "pending");
  }
  show("crop", !!item.box);
  show("mark", !!item.box);
  if (item.box) drawCrop();
  fit();
}
function drawCrop() {
  const [x, y, right, bottom] = item.box, [w,h] = current.size;
  const width = Math.min(w, Math.max(.32*w, (right-x)*1.5));
  const height = Math.min(h, Math.max(.27*width, (bottom-y)*2.25));
  const left = Math.max(0, Math.min(w-width, (right+x-width)/2));
  const top = Math.max(0, Math.min(h-height, (bottom+y-height)/2));
  $("detail").style.aspectRatio = width + "/" + height;
  $("cut").src = current.image;
  Object.assign($("cut").style, {
    width: 100*w/width+"%", left: -100*left/width+"%", top: -100*top/height+"%"
  });
  Object.assign($("mark").style, {
    width: 100*(right-x)/w+"%", height: 100*(bottom-y)/h+"%",
    top: 100*y/h+"%", left: 100*x/w+"%"
  });
}
function fit(x = .5,y = .5) {
  const view = $("viewport");
  if (!current || !view.clientWidth) return;
  const [w,h] = current.size;
  const base = Math.min(view.clientWidth-40, (view.clientHeight-90)*w/h);
  const width = Math.max(10, base*zoom);
  $("paper").style.width = width+"px";
  $("paper").style.aspectRatio = w+"/"+h;
  withText("scale", Math.round(100*zoom)+"%");
  $("minus").disabled = zoom <= 1;
  $("plus").disabled = zoom >= 6;
  view.scrollLeft = width*x - view.clientWidth/2 + 20;
  view.scrollTop = (width*h/w)*y - view.clientHeight/2 + 20;
}
function focus(delta) {
  zoom = Math.min(6,Math.max(1,zoom+delta));
  if (item.box) {
    const [a,b,c,d] = item.box;
    fit((a+c)/(2*current.size[0]),(b+d)/(2*current.size[1]));
  } else fit();
}
on("minus", () => focus(-.5));
on("plus", () => focus(.5));
on("fit-page", () => { zoom = 1; fit(); });
on("crop", () => { zoom = 1; focus(2); $("panels").scrollTop = 0; });
on("scan", event => {
  const bounds = $("scan").getBoundingClientRect();
  zoom = zoom >= 3 ? 1 : zoom + 1;
  fit((event.clientX-bounds.left)/bounds.width,(event.clientY-bounds.top)/bounds.height);
});
$("scan").onerror = () => banner("No se pudo abrir la imagen. Conserva la carpeta pages junto al informe.");
new ResizeObserver(() => fit()).observe($("viewport"));
on("back", () => showNotice(current.items[current.items.indexOf(item)-1]));
on("forward", () => showNotice(current.items[current.items.indexOf(item)+1]));
on("next", () => choose(results[results.indexOf(current)+1]));
on("prev", () => choose(results[results.indexOf(current)-1]));
on("evidence", () => {
  $("coverage").hidden = !$("coverage").hidden;
  $("evidence").setAttribute("aria-expanded", !$("coverage").hidden);
  withText("evidence", $("coverage").hidden ? "Ver cobertura" : "Ocultar");
});
on("show-list", () => $("sidebar").classList.add("open"));
on("hide-list", () => $("sidebar").classList.remove("open"));
document.addEventListener("keydown", event => {
  if (event.key === "Escape") $("sidebar").classList.remove("open");
});
function resetFilters(mode) {
  docSelect.value = $("severity").value = $("page-number").value = "";
  filter = mode;
  $("sidebar").classList.remove("open");
  refresh();
}
on("reset", () => resetFilters("all"));
for (const node of document.querySelectorAll("[data-filter]")) {
  node.onclick = () => { filter = node.dataset.filter; refresh(); };
}
docSelect.onchange = $("severity").onchange = $("page-number").oninput = () => refresh();

function commit(edit) {
  if (!valid(current,item,edit)) {
    withText("error","Selecciona un fragmento de texto y escribe un valor diferente. Conserva las imágenes y las marcas de página.");
    return;
  }
  if (overlap(current,item,edit,records)) {
    withText("error","Esta selección ya tiene una corrección. Reabre ese aviso o selecciona otro fragmento.");
    return;
  }
  if (current.changed) {
    for (const key of Object.keys(records)) {
      if (key.startsWith(current.id+".") && (!issues.has(key) || !decision(issues.get(key)[1]))) delete records[key];
    }
    current.changed = false;
  }
  records[item.id] = edit;
  persist();
  refresh(current,true);
}
on("confirm", () => commit({action:"confirm", revision:item.revision}));
on("undo", () => {
  delete records[item.id];
  persist();
  refresh(current,true);
});
on("continue", () => {
  const pending = current.items.find(q => !decision(q) && q.severity);
  if (pending) showNotice(pending);
  else if (filter === "pending" && results.length) choose(results[0]);
  else resetFilters("pending");
});
const selection = $("selection");
const query = $("query");
const chosen = () => selection.value.slice(selection.selectionStart, selection.selectionEnd);
function selectionLabel() {
  const selected = chosen();
  const short = selected.length > 90 ? selected.slice(0,89)+"…" : selected;
  withText("chosen", selected ? "Reemplazar «"+short+"»" : current.text.trim() ? "Selecciona el texto que vas a sustituir." : "Añadir texto a la página vacía.");
}
selection.onselect = selection.onmouseup = selection.onkeyup = selectionLabel;
function selectRange(pos, length) {
  // Use the same line wrapping as the editor to bring the selection into view.
  selection.value = current.text.slice(0,pos);
  const before = selection.scrollHeight;
  selection.value = current.text;
  selection.focus();
  selection.setSelectionRange(pos, pos + length);
  selection.scrollTop = before <= selection.clientHeight ? 0 : before - selection.clientHeight/3;
  selectionLabel();
}
on("find", () => {
  const term = query.value;
  const text = current.text;
  let pos = term ? text.indexOf(term, chosen() === term ? selection.selectionEnd : 0) : -1;
  if (term && pos < 0) pos = text.indexOf(term);
  selectRange(Math.max(0, pos), pos < 0 ? 0 : term.length);
  withText("find", pos >= 0 && text.indexOf(term) !== text.lastIndexOf(term) ? "Siguiente" : "Buscar");
  withText("error", pos < 0 ? "No se encontró el texto exacto en esta página." : "");
});
query.oninput = () => withText("find", "Buscar");
query.onkeydown = event => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    $("find").click();
  }
};
on("correct", () => {
  show("editor",true);
  show("actions",false);
  $("readings").open = false;
  $("value").value = "";
  show("use-ref",!!item.reference);
  withText("error","");
  const target = item.primary;
  const pos = target ? current.text.indexOf(target) : -1;
  const single = pos !== -1 && current.text.lastIndexOf(target) === pos;
  withText("find", "Buscar");
  query.value = pos === -1 ? "" : target;
  show("find-row", !!current.text.trim());
  show("tip", !!current.text.trim());
  selectRange(single ? pos : 0, single ? target.length : 0);
  if (single) $("value").value = target;
  else if (current.text.trim()) query.focus();
  else $("value").focus();
  $("editor").scrollIntoView({block:"nearest"});
});
on("cancel", () => showNotice(item));
on("use-ref", () => { $("value").value = item.reference; $("value").focus(); });
$("editor").onsubmit = event => {
  event.preventDefault();
  commit({action:"correct",revision:item.revision,start:Array.from(current.text.slice(0,selection.selectionStart)).length,
    old:chosen(),value:$("value").value});
};
function download(content, name, mime) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([content], {type:mime}));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}
on("download", () => {
  const doc = data.docs[current.doc];
  const parts = doc.pages.map((p, index) => {
    const edits = p.items.map(decision).filter(r => r && r.action === "correct").sort((a,b) => b.start-a.start);
    let text = p.text;
    if (edits.length) {
      const chars = Array.from(text);
      for (const r of edits) chars.splice(r.start,Array.from(r.old).length,r.value);
      text = chars.join("");
    }
    const header = p.header && text && !p.header.endsWith("\n") ? p.header+"\n" : p.header;
    const body = header + text.replace(/⟦Imagen ([1-9][0-9]*)⟧/g, (_,i) => p.images[Number(i)-1]);
    return index+1 < doc.pages.length && !body.endsWith("\n") ? body+"\n" : body;
  });
  download(doc.bom+parts.join("").replace(/\n/g,doc.newline), doc.filename.replace(/\.md$/i,".revisado.md"), "text/markdown;charset=utf-8");
});
function decisionSummary() {
  const n = countSaved();
  withText("summary", n === 1 ? "1 decisión vigente." : n+" decisiones vigentes.");
}
on("manage", () => {
  decisionSummary();
  withText("storage", storageOK ? "Las decisiones se guardan en este navegador para esta ruta del informe. Descarga el Markdown para obtener una copia revisada del documento activo." :
    "El almacenamiento local no está disponible. Exporta antes de cerrar.");
  withText("import-status","");
  $("decisions").showModal();
});
on("close", () => $("decisions").close());
// Time is local to this visit. Never infer work from stored or imported decisions.
let measured = 0, since = null, timer = null;
function milliseconds() {
  return measured + (since === null ? 0 : performance.now() - since);
}
function displayTime() {
  const seconds = Math.floor(milliseconds() / 1000);
  const two = x => String(x).padStart(2, "0");
  withText("elapsed", two(Math.floor(seconds / 60)) + ":" + two(seconds % 60));
}
function toggleTimer() {
  if (since !== null) {
    measured = milliseconds();
    since = null;
    clearInterval(timer);
    withText("timer-toggle","Reanudar");
  } else {
    since = performance.now();
    timer = setInterval(displayTime, 1000);
    withText("timer-toggle","Pausar");
    $("timer-reset").disabled = false;
  }
  displayTime();
}
on("timer-toggle", toggleTimer);
on("timer-reset", () => {
  if (since !== null) toggleTimer();
  measured = 0;
  withText("timer-toggle","Medir revisión");
  $("timer-reset").disabled = true;
  displayTime();
});
document.addEventListener("visibilitychange", () => {
  if (document.hidden && since !== null) toggleTimer();
});
on("export", () => {
  const validRecords = Object.fromEntries(Object.entries(records).filter(([key]) => issues.has(key) && decision(issues.get(key)[1])));
  const exported = {version:1,decisions:validRecords};
  if (since !== null || measured > 0) exported.review_seconds = Math.round(milliseconds() / 100) / 10;
  download(JSON.stringify(exported,null,2),"decisiones.json","application/json");
});
on("import", () => $("upload").click());
$("upload").onchange = async () => {
  const file = $("upload").files[0];
  if (!file) return;
  try {
    const incoming = JSON.parse(await file.text());
    if (incoming.version !== 1 || !incoming.decisions || typeof incoming.decisions !== "object" ||
        Array.isArray(incoming.decisions)) throw Error();
    const [count, stale, outside] = restore(incoming.decisions);
    markStale();
    persist();
    refresh();
    decisionSummary();
    withText("import-status","Compatibles " + count + " · Por revisar " + stale + " · Fuera de la selección " + outside);
  } catch {
    withText("import-status","No se pudo importar. Revisa el formato y las correcciones superpuestas.");
  }
  $("upload").value = "";
};
if (!pages.some(p => status(p) === "pending")) filter = "all";
refresh();
})();
