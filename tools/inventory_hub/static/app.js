"use strict";

/* ------------------------------------------------------------------ helpers */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n, d = 2) => (n === null || n === undefined || n === "" || Number.isNaN(Number(n)))
  ? "–" : Number(n).toLocaleString("en-IN", { maximumFractionDigits: d });
const signed = n => `<span class="${n < 0 ? "neg" : "pos"}">${n > 0 ? "+" : n < 0 ? "−" : ""}${fmt(Math.abs(n))}</span>`;

const PLATFORMS = [["amazon", "Amazon"], ["flipkart", "Flipkart"], ["meesho", "Meesho"]];
const PLATFORM_NAME = Object.fromEntries(PLATFORMS);
const TABS = [["dashboard", "Dashboard"], ["inventory", "Inventory"], ["products", "Products"],
  ["sync", "Sales sync"], ["ledger", "Ledger"], ["reorder", "Reorder list"], ["settings", "Settings"]];
const STATUS = { ok: "OK", low: "LOW", out: "OUT OF STOCK", negative: "BELOW ZERO", new: "No stock yet" };
const KIND_TEXT = {
  opening: "Opening stock", receipt: "Stock added", sale: "Sale", sale_adjust: "Sale changed", reduce: "Used",
  writeoff: "Damaged / lost", sample: "Sample / gift", count: "Count", correction: "Correction", reversal: "Reversal",
};

const S = {
  tab: "dashboard", items: [], products: [], productId: null, notes: [],
  inv: { search: "", kind: "all", alarms: false, archived: false, highlight: null },
  prod: { search: "", archived: false },
  pv: { platform: "meesho", units: 10, orders: 10, ordersTouched: false },
  sync: { text: null, saved: false, fileName: "", preview: null, posted: null },
  led: { item: "", kind: "", offset: 0 },
};
const view = () => $("#view");

async function api(method, path, body) {
  const res = await fetch("/api" + path, {
    method,
    headers: body !== undefined ? { "Content-Type": "application/json" } : {},
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  let data = null;
  try { data = await res.json(); } catch (_) { /* empty body */ }
  if (!res.ok) {
    const detail = data && typeof data.detail === "string" ? data.detail : `Request failed (${res.status})`;
    const err = new Error(detail);
    err.data = data || {};
    throw err;
  }
  return data;
}

function toast(msg, kind = "ok") {
  const el = document.createElement("div");
  el.className = "toast" + (kind === "err" ? " err" : "");
  el.textContent = msg;
  $("#toasts").appendChild(el);
  setTimeout(() => el.remove(), kind === "err" ? 7000 : 3500);
}

function ago(ts) {
  if (!ts) return "never";
  const days = Math.floor((Date.now() - new Date(ts).getTime()) / 86400000);
  return days <= 0 ? "today" : days === 1 ? "yesterday" : `${days} days ago`;
}

function copyText(text) {
  if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text);
  const ta = document.createElement("textarea");
  ta.value = text;
  document.body.appendChild(ta);
  ta.select();
  document.execCommand("copy");
  ta.remove();
  return Promise.resolve();
}

/* ------------------------------------------------------------------ modal and forms */
function openModal({ title, body, foot = "", wide = false }) {
  const overlay = document.createElement("div");
  overlay.className = "overlay";
  overlay.innerHTML = `<div class="modal${wide ? " wide" : ""}" role="dialog" aria-modal="true">
    <header><h3>${esc(title)}</h3><button class="ghost small" data-close>✕</button></header>${body}${foot}</div>`;
  const close = () => { overlay.remove(); document.removeEventListener("keydown", onKey); };
  const onKey = e => { if (e.key === "Escape") close(); };
  document.addEventListener("keydown", onKey);
  overlay.addEventListener("click", e => { if (e.target.closest("[data-close]")) close(); });
  $("#modal-root").appendChild(overlay);
  const first = $("input:not([type=hidden]), select, textarea", overlay);
  if (first) first.focus();
  return { el: overlay, close };
}

const closeAllModals = () => document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));

function fieldHtml(f) {
  const id = "f_" + f.name;
  const help = f.help ? `<div class="help">${esc(f.help)}</div>` : "";
  let input;
  if (f.type === "select") {
    input = `<select id="${id}" name="${f.name}">${f.options.map(([v, l]) =>
      `<option value="${esc(v)}"${String(v) === String(f.value ?? "") ? " selected" : ""}>${esc(l)}</option>`).join("")}</select>`;
  } else if (f.type === "textarea") {
    input = `<textarea id="${id}" name="${f.name}" rows="2">${esc(f.value ?? "")}</textarea>`;
  } else if (f.type === "checkbox") {
    return `<div class="field" data-field="${f.name}"><label class="check"><input type="checkbox" id="${id}" name="${f.name}"${f.value ? " checked" : ""}> ${esc(f.label)}</label>${help}</div>`;
  } else {
    input = `<input id="${id}" name="${f.name}" type="${f.type || "text"}" value="${esc(f.value ?? "")}"` +
      `${f.step ? ` step="${f.step}"` : ""}${f.min !== undefined ? ` min="${f.min}"` : ""}` +
      `${f.placeholder ? ` placeholder="${esc(f.placeholder)}"` : ""}${f.required ? " required" : ""} autocomplete="off">`;
  }
  return `<div class="field" data-field="${f.name}"><label for="${id}">${esc(f.label)}</label>${input}${help}</div>`;
}

function readValues(form, fields) {
  const out = {};
  for (const f of fields) {
    const el = form.elements[f.name];
    if (el) out[f.name] = f.type === "checkbox" ? el.checked : el.value;
  }
  return out;
}

/* fields: [{name,label,type,value,options,help,step,min,placeholder,required,when(values)}]; pairs share a row via `pair: true` on the first. */
function openForm({ title, intro = "", fields, submit = "Save", onSubmit, leftButton = "", wide = false }) {
  let html = "";
  for (let i = 0; i < fields.length; i++) {
    if (fields[i].pair && fields[i + 1]) {
      html += `<div class="field-row">${fieldHtml(fields[i])}${fieldHtml(fields[i + 1])}</div>`;
      i++;
    } else {
      html += fieldHtml(fields[i]);
    }
  }
  const m = openModal({
    title, wide,
    body: `<form id="mform" novalidate><div class="body">${intro ? `<p class="muted small">${intro}</p>` : ""}${html}
      <div class="form-error hidden" id="merr"></div></div>
      <div class="foot">${leftButton ? `<span class="left">${leftButton}</span>` : ""}
        <button type="button" data-close>Cancel</button><button type="submit" class="primary">${esc(submit)}</button></div></form>`,
  });
  const form = $("#mform", m.el);
  const refresh = () => {
    const vals = readValues(form, fields);
    for (const f of fields) if (f.when) $(`[data-field="${f.name}"]`, form).classList.toggle("hidden", !f.when(vals));
  };
  form.addEventListener("input", refresh);
  form.addEventListener("change", refresh);
  refresh();
  form.addEventListener("submit", async e => {
    e.preventDefault();
    const btn = $("button[type=submit]", form);
    const err = $("#merr", form);
    btn.disabled = true;
    err.classList.add("hidden");
    try {
      await onSubmit(readValues(form, fields), m);
      m.close();
    } catch (ex) {
      err.textContent = ex.message;
      err.classList.remove("hidden");
      btn.disabled = false;
    }
  });
  return { ...m, form };
}

/* ------------------------------------------------------------------ small renderers */
const statusPill = it => `<span class="pill ${it.status}">${STATUS[it.status]}</span>`;

function levelBar(it) {
  if (it.percent === null) return `<span class="muted small">–</span>`;
  const mark = it.baseline > 0 ? Math.min(100, it.alarm_at / it.baseline * 100) : null;
  return `<div class="bar" title="${fmt(it.percent)}% of the stock after your last restock (${fmt(it.baseline)})">` +
    `<div class="fill ${it.status}" style="width:${it.percent}%"></div>` +
    (mark !== null ? `<span class="mark" style="left:${mark}%"></span>` : "") + `</div>`;
}

const alarmText = it => it.threshold_type === "percent"
  ? `${fmt(it.threshold_value)}% of ${fmt(it.baseline)} = ${fmt(it.alarm_at)}`
  : `${fmt(it.alarm_at)} (fixed)`;

function kindPill(it) {
  return `<span class="pill kind" title="${it.kind === "auto" ? "Deducted automatically from sales" : "You update the count yourself"}">${it.kind === "auto" ? "Auto" : "Manual"}</span>`;
}

/* ------------------------------------------------------------------ notifications */
async function refreshNotes() {
  try { S.notes = await api("GET", "/notifications"); } catch (_) { return; }
  const n = S.notes.length;
  const badge = $("#bell-count");
  badge.textContent = n;
  badge.classList.toggle("hidden", n === 0);
  $("#bell").classList.toggle("alert", S.notes.some(x => x.severity === "high"));
  if (!$("#notes").classList.contains("hidden")) drawNotes();
}

function drawNotes() {
  const box = $("#notes");
  box.innerHTML = `<h3>Notifications (${S.notes.length})</h3>` + (S.notes.length
    ? S.notes.map(n => `<div class="note ${n.severity}" data-note="${n.id}"><span class="dot"></span><div><div class="t">${esc(n.title)}</div><div class="d">${esc(n.detail)}</div></div></div>`).join("")
    : `<div class="empty-note">All clear. Nothing needs your attention.</div>`);
}

async function openNote(n) {
  $("#notes").classList.add("hidden");
  if (n.tab === "inventory") {
    S.inv.highlight = n.ref;
    S.inv.search = ""; S.inv.kind = "all"; S.inv.alarms = false;
    return go("inventory");
  }
  if (n.tab === "products") {
    if (typeof n.ref === "number") { S.productId = n.ref; return go("products"); }
    if (n.type === "product_not_set_up") return go("products").then(() => productForm(n.ref));
    if (n.type === "no_needs" || n.type === "product_archived") {
      const p = (await api("GET", "/products?archived=1")).find(x => x.name.toLowerCase() === String(n.ref).toLowerCase());
      if (p) { S.productId = p.id; S.prod.archived = p.archived === 1; }
      return go("products");
    }
    return toast(n.detail);
  }
  return go(n.tab);
}

/* ------------------------------------------------------------------ router */
const VIEWS = {};

function renderTabs() {
  $("#tabs").innerHTML = TABS.map(([id, label]) =>
    `<button data-tab="${id}" class="${id === S.tab ? "active" : ""}">${label}</button>`).join("");
}

async function go(tab) {
  S.tab = tab;
  if (location.hash !== "#" + tab) history.replaceState(null, "", "#" + tab);
  renderTabs();
  await render();
}

async function render() {
  view().innerHTML = `<div class="loading">Loading…</div>`;
  try {
    await VIEWS[S.tab]();
  } catch (e) {
    view().innerHTML = `<div class="alert-box bad">${esc(e.message)}</div>`;
  }
}

async function afterChange() {
  await refreshNotes();
  await render();
}

/* ------------------------------------------------------------------ dashboard */
VIEWS.dashboard = async function () {
  const d = await api("GET", "/dashboard");
  S.items = d.items;
  const manualStale = d.items.filter(i => i.stale_days_ago).length;
  const alarms = d.alarms;
  const last = d.last_sync;
  view().innerHTML = `
    <div class="cards">
      <div class="card ${alarms.length ? "bad" : "good"}"><div class="k">Needs restock</div><div class="v">${alarms.length}</div></div>
      <div class="card"><div class="k">Inventory items</div><div class="v">${d.items.length}</div></div>
      <div class="card"><div class="k">Products</div><div class="v">${d.products.length}</div></div>
      <div class="card ${manualStale ? "warn" : ""}"><div class="k">Manual counts overdue</div><div class="v">${manualStale}</div></div>
      <div class="card"><div class="k">Last sales sync</div><div class="v" style="font-size:16px">${last ? esc(ago(last.at)) : "never"}</div>
        <div class="muted small">${last && last.days.length ? esc(last.days[0] === last.days[1] ? last.days[0] : last.days.join(" to ")) : ""}${last && last.source ? " · " + esc(last.source) : ""}</div></div>
    </div>
    ${d.items.length === 0 ? `<div class="panel"><h2>Welcome</h2>
      <p class="muted">Start by adding your inventory items (Inventory tab), then add your products and what each one needs (Products tab).</p>
      <div class="row"><button class="primary" data-act="go" data-tab="inventory">Add inventory</button><button data-act="go" data-tab="products">Add a product</button></div></div>` : ""}
    <div class="panel">
      <div class="row space"><h2>Restock alarms</h2><button data-act="go" data-tab="reorder">Reorder list</button></div>
      ${alarms.length ? `<div class="table-wrap"><table><thead><tr><th>Item</th><th class="num">On hand</th><th>Alarm at</th><th>Level</th><th>Status</th><th></th></tr></thead><tbody>
        ${alarms.map(i => `<tr><td><b>${esc(i.name)}</b> ${kindPill(i)}<div class="muted small">${esc(i.supplier)}</div></td>
          <td class="num">${fmt(i.on_hand)} ${esc(i.unit)}</td><td class="small">${esc(alarmText(i))}</td><td>${levelBar(i)}</td>
          <td>${statusPill(i)}</td><td class="num"><button class="small primary" data-act="add-stock" data-id="${i.id}">Add stock</button></td></tr>`).join("")}
        </tbody></table></div>`
      : `<div class="alert-box good">${d.items.length ? "Every inventory item is above its alarm level." : "No inventory yet."}</div>`}
    </div>
    <div class="panel">
      <h2>What you can still make</h2>
      ${d.products.length ? `<div class="pgrid">${d.products.map(p => productCard(p)).join("")}</div>` : `<p class="muted">No products yet.</p>`}
    </div>`;
};

function capacityChips(p) {
  const entries = Object.entries(p.capacity);
  if (!entries.length) return `<span class="muted small">No stock-based needs</span>`;
  const same = entries.every(([, v]) => v.can_make === entries[0][1].can_make && v.limited_by === entries[0][1].limited_by);
  if (same) return `<span class="chip"><b>${fmt(entries[0][1].can_make, 0)}</b> units · limited by ${esc(entries[0][1].limited_by)}</span>`;
  return entries.map(([plat, v]) =>
    `<span class="chip">${esc(PLATFORM_NAME[plat] || plat)} <b>${fmt(v.can_make, 0)}</b> · ${esc(v.limited_by)}</span>`).join("");
}

function productCard(p) {
  return `<div class="pcard" data-act="open-product" data-id="${p.id}"><div class="name">${esc(p.name)}</div>
    <div class="chips">${p.needs.length ? capacityChips(p) : `<span class="pill low">No needs configured</span>`}</div></div>`;
}

/* ------------------------------------------------------------------ inventory */
VIEWS.inventory = async function () {
  S.items = await api("GET", "/items?archived=" + (S.inv.archived ? "1" : "0"));
  const s = S.inv;
  view().innerHTML = `
    <div class="row space mb">
      <h2 style="margin:0">Inventory</h2>
      <div class="row">
        <button data-act="weekly-check">Weekly check (manual items)</button>
        <button class="primary" data-act="new-item">+ Add inventory item</button>
      </div>
    </div>
    <div class="panel">
      <div class="row mb">
        <input id="inv-search" class="inline-input" placeholder="Search items…" value="${esc(s.search)}" style="max-width:260px">
        <select id="inv-kind" class="inline-input"><option value="all">All kinds</option>
          <option value="auto"${s.kind === "auto" ? " selected" : ""}>Auto (from sales)</option>
          <option value="manual"${s.kind === "manual" ? " selected" : ""}>Manual (I update)</option></select>
        <label class="row small muted" style="gap:6px"><input type="checkbox" id="inv-alarms"${s.alarms ? " checked" : ""}> Alarms only</label>
        <label class="row small muted" style="gap:6px"><input type="checkbox" id="inv-archived"${s.archived ? " checked" : ""}> Show archived</label>
      </div>
      <div class="table-wrap"><table><thead><tr><th>Item</th><th class="num">On hand</th><th>Alarm at</th><th>Level</th><th>Status</th><th>Last update</th><th></th></tr></thead>
      <tbody id="inv-body"></tbody></table></div>
    </div>`;
  drawInventoryRows();
};

function drawInventoryRows() {
  const s = S.inv;
  const q = s.search.trim().toLowerCase();
  const rows = S.items.filter(i =>
    (!q || i.name.toLowerCase().includes(q) || i.supplier.toLowerCase().includes(q)) &&
    (s.kind === "all" || i.kind === s.kind) &&
    (!s.alarms || ["low", "out", "negative"].includes(i.status)));
  $("#inv-body").innerHTML = rows.length ? rows.map(i => `
    <tr data-item="${i.id}" class="${i.archived ? "archived" : ""}">
      <td><b>${esc(i.name)}</b> ${kindPill(i)}${i.archived ? ' <span class="pill">Archived</span>' : ""}
        <div class="muted small">${esc(i.supplier)}</div></td>
      <td class="num"><b>${fmt(i.on_hand)}</b> ${esc(i.unit)}</td>
      <td class="small">${i.status === "new" ? "–" : esc(alarmText(i))}</td>
      <td>${levelBar(i)}${i.days_cover !== null ? `<div class="muted small">≈ ${fmt(i.days_cover, 0)} days of cover</div>` : ""}</td>
      <td>${statusPill(i)}</td>
      <td class="small">${esc(ago(i.last_update))}${i.stale_days_ago ? `<div class="neg">count overdue</div>` : ""}</td>
      <td class="num" style="white-space:nowrap">${i.archived
        ? `<button class="small" data-act="restore-item" data-id="${i.id}">Restore</button>`
        : `<button class="small primary" data-act="add-stock" data-id="${i.id}">Add stock</button>
           <button class="small" data-act="count" data-id="${i.id}">Count</button>
           <button class="small" data-act="reduce" data-id="${i.id}">Reduce</button>
           <button class="small ghost" data-act="edit-item" data-id="${i.id}">Edit</button>`}</td>
    </tr>`).join("")
    : `<tr><td colspan="7" class="muted" style="padding:24px;text-align:center">${S.items.length ? "No items match." : "No inventory items yet. Click “Add inventory item”."}</td></tr>`;
  if (s.highlight !== null && s.highlight !== undefined) {
    const tr = $(`tr[data-item="${s.highlight}"]`);
    s.highlight = null;
    if (tr) { tr.scrollIntoView({ block: "center" }); tr.classList.add("flash"); }
  }
}

function itemById(id) { return S.items.find(i => i.id === Number(id)); }

function itemForm(item) {
  const isNew = !item;
  const it = item || { name: "", unit: "pcs", kind: "auto", threshold_type: "percent", threshold_value: 30, supplier: "", cost: "", pack_size: "", stale_days: "", notes: "" };
  const fields = [
    { name: "name", label: "Name", value: it.name, required: true, placeholder: "e.g. Meesho cover, Marker pen, Tape" },
    { name: "unit", label: "Unit", value: it.unit, pair: true },
    { name: "kind", label: "How is stock tracked?", type: "select", value: it.kind,
      options: [["auto", "Auto - deducted from sales"], ["manual", "Manual - I update the count"]],
      help: "Auto items go into a product's needs. Manual items (tape, cartons, cards) you count yourself." },
  ];
  if (isNew) fields.push({ name: "initial_stock", label: "Stock you have right now", type: "number", step: "any", min: 0, value: "", help: "This becomes the opening stock and the 100% mark for the alarm." });
  fields.push(
    { name: "threshold_type", label: "Alarm when stock falls to", type: "select", value: it.threshold_type, pair: true,
      options: [["percent", "a percentage of the stock after my last restock"], ["number", "a fixed number"]] },
    { name: "threshold_value", label: "Alarm level", type: "number", step: "any", min: 0, value: it.threshold_value,
      help: "30 means 30%, or the fixed number you choose." },
    { name: "supplier", label: "Supplier", value: it.supplier, pair: true },
    { name: "cost", label: "Last cost per unit (optional)", type: "number", step: "any", min: 0, value: it.cost ?? "" },
    { name: "pack_size", label: "Buys in packs of (optional)", type: "number", step: "any", min: 0, value: it.pack_size ?? "", pair: true,
      help: "The reorder list rounds up to this." },
    { name: "stale_days", label: "Count reminder in days (manual items)", type: "number", step: "1", min: 0, value: it.stale_days ?? "",
      placeholder: "default", when: v => v.kind === "manual", help: "Blank uses the default from Settings. 0 turns the reminder off." },
    { name: "notes", label: "Notes", type: "textarea", value: it.notes },
  );
  openForm({
    title: isNew ? "Add inventory item" : `Edit ${it.name}`, fields, submit: isNew ? "Add item" : "Save",
    leftButton: isNew ? "" : `<button type="button" class="danger" data-act="delete-item" data-id="${it.id}">Delete…</button>`,
    onSubmit: async v => {
      const body = { ...v, stale_days: v.stale_days === "" ? null : v.stale_days };
      if (isNew) await api("POST", "/items", body); else await api("PUT", `/items/${it.id}`, body);
      toast(isNew ? "Inventory item added" : "Saved");
      await afterChange();
    },
  });
}

function stockForm(kind, item) {
  const unit = esc(item.unit);
  if (kind === "add") {
    return openForm({
      title: `Add stock - ${item.name}`, submit: "Add stock",
      intro: `Now ${fmt(item.on_hand)} ${unit}. Adding stock resets the alarm baseline to the new total.`,
      fields: [
        { name: "qty", label: `Quantity received (${item.unit})`, type: "number", step: "any", min: 0, required: true },
        { name: "supplier", label: "Supplier", value: item.supplier, pair: true },
        { name: "invoice", label: "Invoice / reference" },
        { name: "cost", label: "Cost per unit (optional)", type: "number", step: "any", min: 0, value: item.cost ?? "" },
        { name: "note", label: "Note" },
      ],
      onSubmit: async v => { await api("POST", `/items/${item.id}/stock`, { action: "add", ...v }); toast("Stock added"); await afterChange(); },
    });
  }
  if (kind === "reduce") {
    return openForm({
      title: `Reduce stock - ${item.name}`, submit: "Reduce",
      intro: `Now ${fmt(item.on_hand)} ${unit}. Use this for stock that left without a sale.`,
      fields: [
        { name: "qty", label: `Quantity (${item.unit})`, type: "number", step: "any", min: 0, required: true },
        { name: "action", label: "Reason", type: "select", options: [["reduce", "Used"], ["writeoff", "Damaged or lost"], ["sample", "Sample or gift"]] },
        { name: "note", label: "Note" },
      ],
      onSubmit: async v => { await api("POST", `/items/${item.id}/stock`, v); toast("Stock reduced"); await afterChange(); },
    });
  }
  return openForm({
    title: `Count - ${item.name}`, submit: "Save count",
    intro: `The system shows ${fmt(item.on_hand)} ${unit}. Type what you actually have; the difference is recorded for you.`,
    fields: [
      { name: "new_count", label: `Quantity you have now (${item.unit})`, type: "number", step: "any", min: 0, value: item.on_hand, required: true },
      { name: "reason", label: "The count is higher than before - why?", type: "select", value: "",
        options: [["", "Choose…"], ["restock", "I bought more (restock)"], ["correction", "Correction of an earlier mistake"]],
        when: v => Number(v.new_count) > item.on_hand },
      { name: "note", label: "Note" },
    ],
    onSubmit: async v => { await api("POST", `/items/${item.id}/stock`, { action: "count", ...v }); toast("Count saved"); await afterChange(); },
  });
}

function weeklyCheck() {
  const manual = S.items.filter(i => i.kind === "manual" && !i.archived);
  if (!manual.length) return toast("You have no manual items yet. Add one with “How is stock tracked? Manual”.", "err");
  const m = openModal({
    title: "Weekly check - manual items", wide: true,
    body: `<form id="wc"><div class="body"><p class="muted small">Type the count you have now for each item. Leave a row empty to skip it.</p>
      <div class="table-wrap"><table><thead><tr><th>Item</th><th>Last update</th><th class="num">System count</th><th>Your count</th><th>If higher</th></tr></thead><tbody>
      ${manual.map(i => `<tr data-id="${i.id}"><td><b>${esc(i.name)}</b>${i.stale_days_ago ? ' <span class="pill low">overdue</span>' : ""}</td>
        <td class="small">${esc(ago(i.last_update))}</td><td class="num">${fmt(i.on_hand)} ${esc(i.unit)}</td>
        <td><input type="number" step="any" min="0" data-count placeholder="${fmt(i.on_hand)}"></td>
        <td><select data-reason class="hidden"><option value="">Choose…</option><option value="restock">Bought more</option><option value="correction">Correction</option></select></td></tr>`).join("")}
      </tbody></table></div><div class="form-error hidden" id="wcerr"></div></div>
      <div class="foot"><button type="button" data-close>Cancel</button><button class="primary" type="submit">Save counts</button></div></form>`,
  });
  const form = $("#wc", m.el);
  form.addEventListener("input", e => {
    const tr = e.target.closest("tr");
    if (!tr || !e.target.matches("[data-count]")) return;
    const item = itemById(tr.dataset.id);
    $("[data-reason]", tr).classList.toggle("hidden", !(e.target.value !== "" && Number(e.target.value) > item.on_hand));
  });
  form.addEventListener("submit", async e => {
    e.preventDefault();
    const entries = $$("tbody tr", form).map(tr => ({
      item_id: Number(tr.dataset.id), new_count: $("[data-count]", tr).value, reason: $("[data-reason]", tr).value,
    })).filter(x => x.new_count !== "");
    const err = $("#wcerr", form);
    try {
      const r = await api("POST", "/bulk-count", { entries });
      m.close();
      toast(r.updated ? `${r.updated} count(s) saved` : "Nothing to save");
      await afterChange();
    } catch (ex) { err.textContent = ex.message; err.classList.remove("hidden"); }
  });
}

async function deleteItem(item) {
  if (!confirm(`Delete "${item.name}"?\n\nIf it has stock history it is archived instead (hidden, history kept).`)) return;
  try {
    const r = await api("DELETE", `/items/${item.id}`);
    toast(r.result === "archived" ? "Item archived (history kept)" : "Item deleted");
  } catch (e) {
    if (!e.data.products) return toast(e.message, "err");
    if (!confirm(`"${item.name}" is used by: ${e.data.products.join(", ")}.\n\nRemove it from those products and delete it?`)) return;
    const r = await api("DELETE", `/items/${item.id}?force=1`);
    toast(r.result === "archived" ? "Item archived and removed from products" : "Item deleted");
  }
  await afterChange();
}

/* ------------------------------------------------------------------ products */
function curProduct() { return S.products.find(p => p.id === S.productId) || null; }
const autoItems = () => S.items.filter(i => i.kind === "auto" && !i.archived);

VIEWS.products = async function () {
  const [products, items] = await Promise.all([
    api("GET", "/products?archived=" + (S.prod.archived ? "1" : "0")), api("GET", "/items")]);
  S.products = products;
  S.items = items;
  if (!curProduct()) S.productId = products.length ? products[0].id : null;
  view().innerHTML = `
    <div class="row space mb"><h2 style="margin:0">Products</h2><button class="primary" data-act="new-product">+ Add product</button></div>
    <div class="split">
      <div class="panel">
        <input id="prod-search" placeholder="Search products…" value="${esc(S.prod.search)}">
        <label class="row small muted mt" style="gap:6px"><input type="checkbox" id="prod-archived"${S.prod.archived ? " checked" : ""}> Show archived</label>
        <div class="plist" id="plist"></div>
      </div>
      <div id="pdetail"></div>
    </div>`;
  drawProductList();
  drawProductDetail();
};

function drawProductList() {
  const q = S.prod.search.trim().toLowerCase();
  const list = S.products.filter(p => !q || p.name.toLowerCase().includes(q));
  $("#plist").innerHTML = list.length ? list.map(p => `
    <button class="pitem${p.id === S.productId ? " active" : ""}" data-act="select-product" data-id="${p.id}">
      <span>${esc(p.name)}${p.archived ? ' <span class="muted small">(archived)</span>' : ""}</span>
      ${p.needs.length ? `<span class="muted small">${p.needs.length} need${p.needs.length > 1 ? "s" : ""}</span>` : `<span class="warn-dot" title="No needs configured">●</span>`}
    </button>`).join("") : `<div class="muted small" style="padding:8px">${S.products.length ? "No match." : "No products yet."}</div>`;
}

function platBoxes(selected) {
  const all = !selected.length;
  return PLATFORMS.map(([id, label]) =>
    `<label><input type="checkbox" data-plat value="${id}"${all || selected.includes(id) ? " checked" : ""}> ${label}</label>`).join("");
}

function needRow(n) {
  const opts = autoItems().map(i => `<option value="${i.id}"${i.id === n.item_id ? " selected" : ""}>${esc(i.name)}</option>`).join("");
  const stockNow = itemById(n.item_id);
  return `<tr data-need="${n.id}">
    <td><select data-f="item_id">${opts}</select></td>
    <td><input type="number" step="any" min="0" data-f="qty" value="${n.qty}"></td>
    <td><select data-f="per"><option value="unit"${n.per === "unit" ? " selected" : ""}>per unit sold</option><option value="order"${n.per === "order" ? " selected" : ""}>per order</option></select></td>
    <td><div class="plats">${platBoxes(n.platforms)}</div></td>
    <td class="num small muted">${stockNow ? fmt(stockNow.on_hand) + " " + esc(stockNow.unit) : "–"}</td>
    <td class="num"><button class="small danger" data-act="remove-need" data-id="${n.id}">Remove</button></td></tr>`;
}

function newNeedRow() {
  const opts = autoItems().map(i => `<option value="${i.id}">${esc(i.name)}</option>`).join("");
  return `<tr id="new-need">
    <td><select data-f="item_id">${opts || '<option value="">No auto items yet</option>'}</select></td>
    <td><input type="number" step="any" min="0" data-f="qty" value="1"></td>
    <td><select data-f="per"><option value="unit">per unit sold</option><option value="order">per order</option></select></td>
    <td><div class="plats">${platBoxes([])}</div></td><td></td>
    <td class="num"><button class="small primary" data-act="add-need">+ Add</button></td></tr>`;
}

function drawProductDetail() {
  const box = $("#pdetail");
  const p = curProduct();
  if (!p) {
    box.innerHTML = `<div class="panel"><h3>No product selected</h3><p class="muted">Add your first product to set what it needs.</p></div>`;
    return;
  }
  box.innerHTML = `
    <div class="panel">
      <div class="row space">
        <h2 style="margin:0">${esc(p.name)}${p.archived ? ' <span class="pill">Archived</span>' : ""}</h2>
        <div class="row"><button class="small" data-act="copy-needs">Copy needs from…</button>
          <button class="small" data-act="rename-product">Rename</button>
          ${p.archived ? `<button class="small" data-act="restore-product">Restore</button>` : `<button class="small danger" data-act="delete-product">Delete</button>`}</div>
      </div>
      <p class="muted small">The product name must match what Ops Hub reports, so sales find this recipe.</p>
      <div id="prod-meta"></div>
      <h3 class="mt">What one sale needs</h3>
      ${p.needs.length ? "" : `<div class="alert-box">This product has no needs yet, so its sales will not deduct any stock. Add its inventory items below.</div>`}
      <div class="table-wrap"><table><thead><tr><th>Inventory item</th><th>Quantity</th><th>Used</th><th>Applies to</th><th class="num">Stock now</th><th></th></tr></thead>
        <tbody id="needs-body">${p.needs.map(needRow).join("")}${p.archived ? "" : newNeedRow()}</tbody></table></div>
      <p class="muted small">Tip: a book, marker and duster are “per unit sold”; a shipping label, tape or carton is “per order”.
        Pick a platform to apply a line only there (e.g. Meesho cover on Meesho). Tapes, cartons and cards you count by hand are not listed here.</p>
    </div>
    <div class="panel" id="pv-panel"></div>`;
  drawProductMeta();
  drawPreview();
}

function drawProductMeta() {
  const p = curProduct();
  if (!p) return;
  $("#prod-meta").innerHTML = `<div class="chips">${p.needs.length ? capacityChips(p) : ""}</div>`;
  drawProductList();
}

function drawPreview() {
  const panel = $("#pv-panel");
  const p = curProduct();
  if (!p || !panel) return;
  const pv = S.pv;
  panel.innerHTML = `<h3>Try it: what would a sale deduct?</h3>
    <div class="row mb">
      <select id="pv-platform" class="inline-input">${PLATFORMS.map(([id, l]) => `<option value="${id}"${id === pv.platform ? " selected" : ""}>${l}</option>`).join("")}</select>
      <label class="row small muted" style="gap:6px">Units sold <input id="pv-units" type="number" min="0" step="1" value="${pv.units}" style="width:90px"></label>
      <label class="row small muted" style="gap:6px">Orders <input id="pv-orders" type="number" min="0" step="1" value="${pv.orders}" style="width:90px"></label>
    </div>
    <div id="pv-result"></div>`;
  drawPreviewResult();
}

// only the table is rebuilt while typing, so the inputs keep focus
function drawPreviewResult() {
  const p = curProduct();
  const out = $("#pv-result");
  if (!p || !out) return;
  const pv = S.pv;
  const amt = {};
  for (const n of p.needs) {
    if (n.platforms.length && !n.platforms.includes(pv.platform)) continue;
    amt[n.item_id] = (amt[n.item_id] || 0) + n.qty * (n.per === "unit" ? pv.units : pv.orders);
  }
  const rows = Object.entries(amt).map(([id, used]) => {
    const it = itemById(id);
    const now = it ? it.on_hand : 0;
    return `<tr><td>${esc(it ? it.name : "item " + id)}</td><td class="num">${signed(-used)}</td><td class="num">${fmt(now)}</td>
      <td class="num ${now - used <= 0 ? "neg" : ""}">${fmt(now - used)}</td></tr>`;
  }).join("");
  out.innerHTML = rows
    ? `<table><thead><tr><th>Item</th><th class="num">Change</th><th class="num">Stock now</th><th class="num">After</th></tr></thead><tbody>${rows}</tbody></table>`
    : `<p class="muted">Nothing would be deducted.</p>`;
}

async function refreshProductData() {
  S.products = await api("GET", "/products?archived=" + (S.prod.archived ? "1" : "0"));
  S.items = await api("GET", "/items");
  await refreshNotes();
}

function rowValues(tr) {
  const plats = $$("[data-plat]:checked", tr).map(c => c.value);
  return {
    item_id: Number($('[data-f="item_id"]', tr).value), qty: $('[data-f="qty"]', tr).value,
    per: $('[data-f="per"]', tr).value, platforms: plats, _noPlats: plats.length === 0,
  };
}

async function onNeedChange(tr) {
  const v = rowValues(tr);
  if (v._noPlats) { toast("Pick at least one platform (tick all three for every platform).", "err"); return drawProductDetail(); }
  try {
    await api("PUT", `/needs/${tr.dataset.need}`, v);
    await refreshProductData();
    drawProductMeta();
    drawPreview();
    const stockNow = itemById(v.item_id);
    $(".num.small", tr).textContent = stockNow ? `${fmt(stockNow.on_hand)} ${stockNow.unit}` : "–";
  } catch (e) {
    toast(e.message, "err");
    await refreshProductData();
    drawProductDetail();
  }
}

function productForm(prefillName = "") {
  const others = S.products.filter(p => !p.archived);
  openForm({
    title: "Add product",
    intro: "Use the exact product name Ops Hub shows in your daily report so sales are matched automatically.",
    fields: [
      { name: "name", label: "Product name", value: prefillName, required: true },
      { name: "start", label: "Start with", type: "select", value: "book",
        options: [["book", "A stock item for the product itself, e.g. its book (recommended)"], ["empty", "An empty list"], ...(others.length ? [["copy", "Copy needs from another product"]] : [])] },
      { name: "book_item_name", label: "Name of that stock item", value: "", placeholder: "Leave blank for “<product name> (book)”",
        when: v => v.start === "book" || (v.start === "copy" && v.also_book) },
      { name: "book_stock", label: "How many of it you have now", type: "number", step: "any", min: 0, value: "", when: v => v.start === "book" || (v.start === "copy" && v.also_book) },
      { name: "copy_from", label: "Copy from", type: "select", value: others[0] ? others[0].id : "",
        options: others.map(p => [p.id, p.name]), when: v => v.start === "copy" },
      { name: "also_book", label: "Also create a new stock item for this product", type: "checkbox", value: true, when: v => v.start === "copy",
        help: "Swaps the copied book line for this product's own item (works when the source's item is named “<product> (book)”)." },
    ],
    submit: "Add product",
    onSubmit: async v => {
      const body = { name: v.name, create_book_item: v.start === "book" || (v.start === "copy" && v.also_book),
        book_item_name: v.book_item_name, book_stock: v.book_stock || 0, copy_from: v.start === "copy" ? Number(v.copy_from) : null };
      const r = await api("POST", "/products", body);
      S.productId = r.id;
      S.prod.archived = false;
      toast("Product added. Now check what it needs.");
      await afterChange();
    },
  });
}

/* ------------------------------------------------------------------ sales sync */
VIEWS.sync = async function () {
  const st = await api("GET", "/settings");
  const sy = S.sync;
  view().innerHTML = `
    <h2>Sales sync</h2>
    <p class="muted">Reads Ops Hub's <b>daily_history.csv</b> and deducts what each sale uses. Posting the same day twice never double-counts; if Ops Hub's numbers change (late cancellations) only the difference is posted.</p>
    <div class="panel">
      <h3>1. Go-live date</h3>
      ${st.go_live_date ? "" : `<div class="alert-box">Set this once. Sales before this day are ignored, so enter your opening stock as of the morning of this day first.</div>`}
      <div class="row"><input type="date" id="golive" class="inline-input" value="${esc(st.go_live_date)}"><button data-act="save-golive">Save</button></div>
    </div>
    <div class="panel">
      <h3>2. Load the Ops Hub file</h3>
      <p class="muted small">In Ops Hub run <code>tools/ops_hub/daily &lt;orders folder&gt; --history</code> after each day's order files. It keeps every day in <b>daily_history.csv</b>.</p>
      <div class="row">
        <button class="primary" data-act="sync-saved"${st.history_path ? "" : " disabled"}>Preview saved file</button>
        <span class="muted small">${st.history_path ? esc(st.history_path) : "No saved path yet. Add it in Settings, or choose a file:"}</span>
      </div>
      <div class="row mt"><input type="file" id="sync-file" accept=".csv,text/csv" class="inline-input"><span class="muted small" id="sync-file-name">${sy.fileName ? "Loaded " + esc(sy.fileName) : ""}</span></div>
    </div>
    <div id="sync-result"></div>`;
  if (sy.preview) drawSyncPreview();
  else if (sy.posted) drawSyncPosted();
};

async function runPreview(body) {
  S.sync.posted = null;
  try {
    const p = await api("POST", "/sync/preview", body);
    if (p.need_go_live) { toast("Set the go-live date first.", "err"); return; }
    S.sync.preview = p;
    S.sync.saved = !!body.use_saved_path;
    drawSyncPreview();
  } catch (e) { toast(e.message, "err"); }
}

function drawSyncPreview() {
  const p = S.sync.preview;
  const box = $("#sync-result");
  if (!p) return;
  const total = p.new + p.changed;
  box.innerHTML = `
    <div class="panel"><h3>3. Preview (nothing is saved yet)</h3>
      <div class="cards">
        <div class="card good"><div class="k">New lines to post</div><div class="v">${p.new}</div></div>
        <div class="card ${p.changed ? "warn" : ""}"><div class="k">Changed since last sync</div><div class="v">${p.changed}</div></div>
        <div class="card"><div class="k">Already posted</div><div class="v">${p.unchanged}</div></div>
        <div class="card ${p.issues.length ? "bad" : ""}"><div class="k">Not posted (issues)</div><div class="v">${p.issues.length}</div></div>
      </div>
      <p class="muted small">Days in file after go-live (${esc(p.go_live_date)}): ${p.days.length ? esc(p.days[0]) + (p.days.length > 1 ? " to " + esc(p.days[p.days.length - 1]) : "") : "none"}.
        ${p.skipped_before_go_live ? `${p.skipped_before_go_live} older line(s) ignored.` : ""}</p>
      ${p.problems.length ? `<div class="alert-box">${p.problems.slice(0, 5).map(esc).join("<br>")}</div>` : ""}
      ${p.partial.length ? `<div class="alert-box">Partial data (the platform export ended before the day did): ${p.partial.map(esc).join(", ")}. Sync again later; only differences will be posted.</div>` : ""}
      ${p.item_changes.length ? `<div class="table-wrap"><table><thead><tr><th>Inventory item</th><th class="num">Change</th><th class="num">On hand now</th><th class="num">After posting</th></tr></thead><tbody>
        ${p.item_changes.map(c => `<tr><td>${esc(c.name)}</td><td class="num">${signed(c.change)} ${esc(c.unit)}</td><td class="num">${fmt(c.on_hand_now)}</td>
          <td class="num ${c.on_hand_after <= 0 ? "neg" : ""}">${fmt(c.on_hand_after)}</td></tr>`).join("")}</tbody></table></div>`
        : `<p class="muted">No stock changes to post.</p>`}
      <div class="row mt"><button class="primary" data-act="sync-apply"${total || p.issues.length ? "" : " disabled"}>${total ? `Post to stock (${total} line${total > 1 ? "s" : ""})` : p.issues.length ? "Record these issues in notifications" : "Nothing to post"}</button></div>
    </div>
    ${p.issues.length ? `<div class="panel"><h3>Not posted</h3><div class="table-wrap"><table><thead><tr><th>Day</th><th>Platform</th><th>Product</th><th class="num">Units</th><th>Problem</th><th></th></tr></thead><tbody>
      ${p.issues.map(i => `<tr><td>${esc(i.day)}</td><td>${esc(PLATFORM_NAME[i.platform] || i.platform)}</td><td>${esc(i.product)}</td><td class="num">${fmt(i.units, 0)}</td><td class="small">${esc(i.message)}</td>
        <td class="num">${i.reason === "product_not_set_up" ? `<button class="small primary" data-act="setup-product" data-name="${esc(i.product)}">Set up this product</button>`
          : i.reason === "no_needs" || i.reason === "product_archived" ? `<button class="small" data-act="open-product-name" data-name="${esc(i.product)}">Open product</button>` : ""}</td></tr>`).join("")}
      </tbody></table></div></div>` : ""}
    ${p.lines.length ? `<div class="panel"><details><summary>Show the ${p.lines.length} line(s) that will be posted</summary><div class="table-wrap"><table><thead><tr><th>Day</th><th>Platform</th><th>Product</th><th class="num">Units</th><th class="num">Orders</th><th></th><th>Effect</th></tr></thead><tbody>
      ${p.lines.map(l => `<tr><td>${esc(l.day)}</td><td>${esc(PLATFORM_NAME[l.platform] || l.platform)}</td><td>${esc(l.product)}${l.sku ? ` <span class="muted small">${esc(l.sku)}</span>` : ""}</td>
        <td class="num">${l.units}</td><td class="num">${l.orders}</td><td><span class="pill ${l.status === "changed" ? "low" : "ok"}">${l.status}</span></td>
        <td class="small">${l.effects.map(e => `${esc(e.item)} ${signed(e.change)}`).join(" · ")}</td></tr>`).join("")}</tbody></table></div></details></div>` : ""}`;
}

function drawSyncPosted() {
  const r = S.sync.posted;
  $("#sync-result").innerHTML = `<div class="panel"><div class="alert-box good"><b>Posted.</b> ${r.new} new line(s), ${r.changed} changed. A backup of the database was saved.</div>
    ${r.issues.length ? `<p class="muted">${r.issues.length} line(s) were not posted - see the notification bell.</p>` : ""}
    <div class="row"><button data-act="go" data-tab="dashboard">Open dashboard</button><button data-act="go" data-tab="inventory">Open inventory</button></div></div>`;
}

/* ------------------------------------------------------------------ ledger */
VIEWS.ledger = async function () {
  const L = S.led;
  const [items, data] = await Promise.all([
    api("GET", "/items?archived=1"),
    api("GET", `/ledger?limit=100&offset=${L.offset}${L.item ? "&item_id=" + L.item : ""}${L.kind ? "&kind=" + L.kind : ""}`)]);
  S.items = items;
  const pages = `${data.total ? L.offset + 1 : 0}–${Math.min(L.offset + 100, data.total)} of ${data.total}`;
  view().innerHTML = `
    <div class="row space mb"><h2 style="margin:0">Ledger</h2><span class="muted">${pages}</span></div>
    <div class="panel">
      <div class="row mb">
        <select id="led-item" class="inline-input"><option value="">All items</option>${items.map(i => `<option value="${i.id}"${String(i.id) === String(L.item) ? " selected" : ""}>${esc(i.name)}</option>`).join("")}</select>
        <select id="led-kind" class="inline-input"><option value="">All types</option>${Object.entries(KIND_TEXT).map(([k, t]) => `<option value="${k}"${k === L.kind ? " selected" : ""}>${t}</option>`).join("")}</select>
        <button class="small" data-act="led-prev"${L.offset ? "" : " disabled"}>Newer</button>
        <button class="small" data-act="led-next"${L.offset + 100 < data.total ? "" : " disabled"}>Older</button>
      </div>
      <div class="table-wrap"><table><thead><tr><th>#</th><th>Recorded</th><th>Day</th><th>Item</th><th class="num">Change</th><th>Type</th><th>Note</th><th></th></tr></thead><tbody>
      ${data.rows.length ? data.rows.map(r => `<tr class="${r.reversed ? "archived" : ""}"><td class="muted small">${r.id}</td><td class="small">${esc(r.ts.slice(0, 16).replace("T", " "))}</td><td class="small">${esc(r.day)}</td>
        <td>${esc(r.item_name)}</td><td class="num">${r.delta === 0 ? "0" : signed(r.delta)} ${esc(r.unit)}</td><td><span class="pill">${esc(KIND_TEXT[r.kind] || r.kind)}</span>${r.reversed ? ' <span class="pill low">reversed</span>' : ""}</td>
        <td class="small">${esc(r.note)}</td><td class="num">${r.can_reverse ? `<button class="small ghost" data-act="reverse" data-id="${r.id}">Reverse</button>` : ""}</td></tr>`).join("")
        : `<tr><td colspan="8" class="muted" style="padding:24px;text-align:center">No movements yet.</td></tr>`}
      </tbody></table></div>
      <p class="muted small mt">Sales rows are corrected by syncing the sales file again. Other entries can be reversed.</p>
    </div>`;
};

/* ------------------------------------------------------------------ reorder */
VIEWS.reorder = async function () {
  const r = await api("GET", "/reorder");
  view().innerHTML = `
    <div class="row space mb"><h2 style="margin:0">Reorder list</h2><button class="primary" data-act="copy-reorder">Copy as text</button></div>
    ${r.groups.length ? r.groups.map(g => `<div class="panel"><h3>${esc(g.supplier || "Supplier not set")}</h3><div class="table-wrap"><table>
      <thead><tr><th>Item</th><th class="num">On hand</th><th>Alarm at</th><th>Status</th><th class="num">Suggested order</th></tr></thead><tbody>
      ${g.items.map(i => `<tr><td>${esc(i.name)} ${kindPill(i)}</td><td class="num">${fmt(i.on_hand)} ${esc(i.unit)}</td><td class="small">${esc(alarmText(i))}</td>
        <td>${statusPill(i)}</td><td class="num">${i.suggest ? fmt(i.suggest) + " " + esc(i.unit) : "–"}</td></tr>`).join("")}</tbody></table></div></div>`).join("")
      : `<div class="alert-box good">Nothing is below its alarm level.</div>`}
    <div class="panel"><h3>Text version (for WhatsApp)</h3><pre class="copybox" id="reorder-text">${esc(r.text)}</pre></div>`;
};

/* ------------------------------------------------------------------ settings */
VIEWS.settings = async function () {
  const st = await api("GET", "/settings");
  const net = st.network;
  view().innerHTML = `
    <h2>Settings</h2>
    <div class="panel"><form id="settings-form">
      <div class="field"><label>Go-live date</label><input type="date" name="go_live_date" value="${esc(st.go_live_date)}">
        <div class="help">Sales before this day are never deducted.</div></div>
      <div class="field"><label>Path to Ops Hub's daily_history.csv</label><input name="history_path" value="${esc(st.history_path)}" placeholder="/Users/you/…/daily_history.csv">
        <div class="help">Saved so Sales sync can read it with one click.</div></div>
      <div class="field"><label>Default count reminder for manual items (days)</label><input type="number" min="0" step="1" name="stale_days" value="${esc(st.stale_days)}" style="max-width:140px">
        <div class="help">0 turns reminders off. You can override this per item.</div></div>
      <button class="primary" type="submit">Save settings</button>
    </form></div>
    <div class="panel"><h3>Use it from your other laptop</h3>
      ${net.lan ? `<p>Open one of these addresses on any computer on the same Wi-Fi (the first one keeps working when the router changes this computer's number):</p>
        <ul>${net.urls.map(u => `<li><code>${esc(u)}</code></li>`).join("")}</ul>
        ${net.auth ? `<p class="muted small">The browser asks you to sign in: leave the user name empty and type the access key as the password. It remembers it.</p>`
          : `<p class="muted small">No sign-in is needed, so anyone on this Wi-Fi can open the app. To require an access key later, run
            <code>INVENTORY_AUTH=1 tools/inventory_hub/service.sh install</code>.</p>`}`
      : `<div class="alert-box">Right now only this computer can open the app. To keep it running in the background and
        let your other laptop in, run <code>tools/inventory_hub/service.sh install</code> in Terminal once.</div>`}
      ${net.auth ? `<div class="field"><label>Access key</label>
        <div class="row"><input id="access-key" type="password" readonly value="${esc(st.access_key)}" style="max-width:280px">
          <button data-act="toggle-key">Show</button><button data-act="copy-value" data-target="#access-key">Copy</button></div></div>
        <div class="row"><input id="new-key" class="inline-input" placeholder="Choose your own key (8+ characters)" autocomplete="off">
          <button data-act="save-key">Change key</button><button data-act="new-key">Generate a new one</button></div>
        <p class="muted small">If you change the key, update the Ops Hub file below as well.</p>` : ""}
    </div>
    <div class="panel"><h3>Connect the daily orders script (Ops Hub)</h3>
      <p class="muted small">Save this as <code>tools/ops_hub/config/inventory_hub.json</code> on the computer that runs the daily script.
        After that, every <code>daily</code> run updates this app on its own and prints the stock calculations.</p>
      <pre class="copybox" id="ops-config">${esc(JSON.stringify(net.auth ? { url: net.urls[0], key: st.access_key } : { url: net.urls[0] }, null, 2))}</pre>
      <div class="row mt"><button data-act="copy-el" data-target="#ops-config">Copy</button></div>
    </div>
    <div class="panel"><h3>Your data</h3>
      <p class="muted small">Everything is stored in one file on the computer that runs the app: <code>${esc(st.database)}</code><br>
      A backup copy is saved after every sales sync and once a day in <code>${esc(st.backups)}</code> (the newest 30 are kept).
      Both laptops see the same data because there is only this one copy.</p>
      <a class="btn" href="/api/export.xlsx" download>Export everything to Excel</a></div>`;
};

/* ------------------------------------------------------------------ events */
const ACT = {
  go: el => go(el.dataset.tab),
  "save-golive": async () => {
    await api("PUT", "/settings", { go_live_date: $("#golive").value });
    toast("Go-live date saved");
    S.sync.preview = null;
    await afterChange();
  },
  "new-item": () => itemForm(null),
  "edit-item": el => itemForm(itemById(el.dataset.id)),
  "delete-item": el => { const it = itemById(el.dataset.id); closeAllModals(); return deleteItem(it); },
  "restore-item": async el => { await api("POST", `/items/${el.dataset.id}/restore`); toast("Item restored"); await afterChange(); },
  "add-stock": el => stockForm("add", itemById(el.dataset.id)),
  reduce: el => stockForm("reduce", itemById(el.dataset.id)),
  count: el => stockForm("count", itemById(el.dataset.id)),
  "weekly-check": () => weeklyCheck(),

  "new-product": () => productForm(),
  "select-product": el => { S.productId = Number(el.dataset.id); drawProductList(); drawProductDetail(); },
  "open-product": el => { S.productId = Number(el.dataset.id); go("products"); },
  "open-product-name": async el => {
    const p = (await api("GET", "/products?archived=1")).find(x => x.name.toLowerCase() === el.dataset.name.toLowerCase());
    if (p) { S.productId = p.id; S.prod.archived = p.archived === 1; }
    go("products");
  },
  "setup-product": async el => { await go("products"); productForm(el.dataset.name); },
  "rename-product": () => {
    const p = curProduct();
    openForm({ title: "Rename product", submit: "Rename", fields: [{ name: "name", label: "Product name", value: p.name, required: true }],
      onSubmit: async v => { await api("PUT", `/products/${p.id}`, v); toast("Renamed"); await afterChange(); } });
  },
  "delete-product": async () => {
    const p = curProduct();
    if (!confirm(`Delete "${p.name}"?\n\nIf it already has posted sales it is archived instead (history kept).`)) return;
    const r = await api("DELETE", `/products/${p.id}`);
    toast(r.result === "archived" ? "Product archived (it has sales history)" : "Product deleted");
    S.productId = null;
    await afterChange();
  },
  "restore-product": async () => { await api("POST", `/products/${S.productId}/restore`); toast("Product restored"); await afterChange(); },
  "copy-needs": () => {
    const p = curProduct();
    const others = S.products.filter(x => x.id !== p.id && !x.archived);
    if (!others.length) return toast("There is no other product to copy from.", "err");
    openForm({ title: `Copy needs into ${p.name}`, submit: "Copy",
      fields: [
        { name: "from_id", label: "Copy from", type: "select", options: others.map(x => [x.id, `${x.name} (${x.needs.length} needs)`]) },
        { name: "replace", label: "Replace the needs this product already has", type: "checkbox", value: !p.needs.length },
      ],
      onSubmit: async v => { await api("POST", `/products/${p.id}/copy-needs`, { from_id: Number(v.from_id), replace: v.replace }); toast("Needs copied"); await afterChange(); } });
  },
  "add-need": async el => {
    const tr = el.closest("tr");
    const v = rowValues(tr);
    if (!v.item_id) return toast("Add an auto inventory item first (Inventory tab).", "err");
    if (v._noPlats) return toast("Pick at least one platform.", "err");
    try {
      await api("POST", `/products/${S.productId}/needs`, v);
      await refreshProductData();
      drawProductDetail();
    } catch (e) { toast(e.message, "err"); }
  },
  "remove-need": async el => {
    await api("DELETE", `/needs/${el.dataset.id}`);
    await refreshProductData();
    drawProductDetail();
  },

  "sync-saved": () => runPreview({ use_saved_path: true }),
  "sync-apply": async el => {
    el.disabled = true;
    try {
      const body = S.sync.saved ? { use_saved_path: true } : { csv_text: S.sync.text };
      S.sync.posted = await api("POST", "/sync/apply", body);
      S.sync.preview = null;
      toast("Sales posted to stock");
      await refreshNotes();
      drawSyncPosted();
    } catch (e) { toast(e.message, "err"); el.disabled = false; }
  },

  "led-prev": () => { S.led.offset = Math.max(0, S.led.offset - 100); render(); },
  "led-next": () => { S.led.offset += 100; render(); },
  reverse: async el => {
    if (!confirm("Reverse this entry? A matching opposite entry will be added.")) return;
    await api("POST", `/ledger/${el.dataset.id}/reverse`);
    toast("Entry reversed");
    await afterChange();
  },
  "copy-reorder": async () => { await copyText($("#reorder-text").textContent); toast("Copied. Paste it into WhatsApp."); },
  "copy-el": async el => { await copyText($(el.dataset.target).textContent); toast("Copied"); },
  "copy-value": async el => { await copyText($(el.dataset.target).value); toast("Copied"); },
  "toggle-key": el => {
    const box = $("#access-key");
    box.type = box.type === "password" ? "text" : "password";
    el.textContent = box.type === "password" ? "Show" : "Hide";
  },
  "save-key": async () => {
    const key = $("#new-key").value.trim();
    if (!key) return toast("Type the key you want, or use “Generate a new one”.", "err");
    await changeKey(key);
  },
  "new-key": async () => {
    if (!confirm("Generate a new access key? Every device and the Ops Hub file must then use the new key.")) return;
    await changeKey("");
  },
};

async function changeKey(key) {
  await api("PUT", "/access-key", { key });
  toast("Key changed. Your browser will ask for the new key - and update the Ops Hub file.");
  setTimeout(() => location.reload(), 1200);
}

document.addEventListener("click", async e => {
  const tab = e.target.closest("[data-tab]:not([data-act])");
  if (tab && tab.closest("#tabs")) return go(tab.dataset.tab);
  const noteEl = e.target.closest("[data-note]");
  if (noteEl) return openNote(S.notes.find(n => n.id === Number(noteEl.dataset.note)));
  if (e.target.closest("#bell")) {
    const box = $("#notes");
    box.classList.toggle("hidden");
    if (!box.classList.contains("hidden")) drawNotes();
    return;
  }
  if (!e.target.closest("#notes")) $("#notes").classList.add("hidden");
  const el = e.target.closest("[data-act]");
  if (el && ACT[el.dataset.act]) {
    try { await ACT[el.dataset.act](el); } catch (err) { toast(err.message, "err"); }
  }
});

document.addEventListener("input", e => {
  const t = e.target;
  if (t.id === "inv-search") { S.inv.search = t.value; drawInventoryRows(); }
  else if (t.id === "prod-search") { S.prod.search = t.value; drawProductList(); }
  else if (t.id === "pv-units") {
    S.pv.units = Number(t.value) || 0;
    if (!S.pv.ordersTouched) { S.pv.orders = S.pv.units; $("#pv-orders").value = S.pv.orders; }
    drawPreviewResult();
  } else if (t.id === "pv-orders") { S.pv.orders = Number(t.value) || 0; S.pv.ordersTouched = true; drawPreviewResult(); }
});

document.addEventListener("change", async e => {
  const t = e.target;
  if (t.id === "inv-kind") { S.inv.kind = t.value; drawInventoryRows(); }
  else if (t.id === "inv-alarms") { S.inv.alarms = t.checked; drawInventoryRows(); }
  else if (t.id === "inv-archived") { S.inv.archived = t.checked; render(); }
  else if (t.id === "prod-archived") { S.prod.archived = t.checked; S.productId = null; render(); }
  else if (t.id === "pv-platform") { S.pv.platform = t.value; drawPreview(); }
  else if (t.id === "led-item") { S.led.item = t.value; S.led.offset = 0; render(); }
  else if (t.id === "led-kind") { S.led.kind = t.value; S.led.offset = 0; render(); }
  else if (t.id === "sync-file" && t.files[0]) {
    const file = t.files[0];
    S.sync.text = await file.text();
    S.sync.fileName = file.name;
    $("#sync-file-name").textContent = `Loaded ${file.name}`;
    await runPreview({ csv_text: S.sync.text });
  } else if (t.closest("#needs-body") && t.closest("tr[data-need]")) {
    onNeedChange(t.closest("tr"));
  }
});

document.addEventListener("submit", async e => {
  if (e.target.id !== "settings-form") return;
  e.preventDefault();
  const f = e.target;
  try {
    await api("PUT", "/settings", { go_live_date: f.go_live_date.value, history_path: f.history_path.value, stale_days: f.stale_days.value });
    toast("Settings saved");
    await afterChange();
  } catch (err) { toast(err.message, "err"); }
});

/* ------------------------------------------------------------------ start */
(async function start() {
  const hash = location.hash.slice(1);
  if (VIEWS[hash]) S.tab = hash;
  renderTabs();
  await refreshNotes();
  await render();
  setInterval(refreshNotes, 60000);
})();
