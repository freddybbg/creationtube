/* CreatorTube (antes CreationTube) SPA (Fase 1) — vanilla JS, sin build, sin CDN, offline.
   Regla: ningun dato inventado y ningun boton muerto. Lo que aun no esta
   conectado se marca "Pendiente" con su fase y se deshabilita. */
"use strict";
const $ = (s, el) => (el || document).querySelector(s);
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g,
  c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
let LANG = localStorage.getItem("ct_lang") || "es";
const t = k => (window.I18N[LANG] && window.I18N[LANG][k]) || window.I18N.es[k] || k;
const state = { screen: "dashboard", project: null, scenes: [], step: 1,
  channels: [], styles: [], settings: null, pollTimer: null, presetFormat: null };

async function api(method, path, body) {
  const tok = (document.querySelector('meta[name="ct-token"]') || {}).content || "";
  const r = await fetch(path, { method,
    headers: {"Content-Type": "application/json", "X-CreatorTube-Token": tok},
    body: body ? JSON.stringify(body) : undefined });
  const ctype = r.headers.get("content-type") || "";
  const data = ctype.includes("json") ? await r.json().catch(() => ({}))
                                      : await r.text();
  if (!r.ok) {
    const msg = (data && (data.detail_es || data.error)) || ("HTTP " + r.status);
    const e = new Error(msg); e.data = data; e.status = r.status; throw e;
  }
  return data;
}
let toastTimer = null;
function toast(msg, isErr) {
  const el = $("#toast"); el.textContent = msg; el.hidden = false;
  el.className = "toast" + (isErr ? " err" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, isErr ? 7000 : 3800);
}
const fail = e => toast(e.message || String(e), true);
function fmtNum(n) {
  if (n == null || n === "") return t("missing_data");
  return Number(n).toLocaleString(LANG === "es" ? "es" : "en");
}
function statusPill(s) {
  const map = { listo: "ok", ok: "ok", connected: "ok", available: "ok",
    produciendo: "warn", corriendo: "warn", en_curso: "warn", en_cola: "warn",
    pausado: "warn", configuration_required: "warn", not_verified: "warn",
    error: "err", cancelado: "err", missing: "err", incompatible: "err",
    pendiente: "", warn: "warn" };
  return `<span class="pill ${map[s] || ""}">${esc(estadoEs(s) || t("pending"))}</span>`;
}
const ESTADO_ES = { missing: "apagado (arranca solo)", connected: "conectado",
  available: "disponible", listo: "listo", error: "error" };
function estadoEs(s){ return (typeof ESTADO_ES!=="undefined" && ESTADO_ES[s]) || s || ""; }
function dot(s) { return `<span class="dot ${esc(s || "pendiente")}"></span>`; }
function emptyBox(msg) { return `<div class="empty">${esc(msg)}</div>`; }
function loading() { $("#view").innerHTML = `<div class="empty">${t("loading")}</div>`; }

/* ---------------- navegación ---------------- */
const NAV = [
  ["nav_workspace", [
    ["dashboard","🏠"],["projects","🎞️"],["channels","📺"],
    ["studio","🎬"],["shorts","📱"]]],
  ["nav_intel", [
    ["niche","🎯"],["trend","📈"],["topics","💡"],["competitor","🕵️"],
    ["opportunity","🧭",3],["radar","📡",3],["launcher","🛫",3],
    ["strategy","🧭",4],["script","✍️"],["seo","🔍"],
    ["compliance","🛡️",3]]],
  ["nav_creative", [
    ["imagegen","🖼️"],["videogen","🎥",2],["voice","🎙️"],["thumbnail","🌆"],
    ["styles","🎨"],["subtitles","💬"],["music","🎵"],["media","🗂️"]]],
  ["nav_auto", [
    ["factory","🏭",4],["autopilot","🤖",6],["batch","📦",4],
    ["calendar","🗓️",4],["shortsengine","✂️",2],
    ["queue","⏳"],["publishing","🚀",5]]],
  ["nav_perf", [
    ["intelligence","🧠",6],["analytics","📊",6],["channelperf","📺",6],
    ["optimizer","🎛️",6],["costs","💵"],["monetization","💰",6]]],
  ["nav_system", [
    ["install","🧰"],["models","🧠"],["health","🩺"],["resources","♻️",2],
    ["integrations","🔌"],["settings","⚙️"],
    ["updates","⬆️"],["help","❓"]]],
];
const PENDING_PHASE = {};
NAV.forEach(([, items]) => items.forEach(([id, , phase]) => {
  if (phase) PENDING_PHASE[id] = phase;
}));
function renderNav() {
  $("#nav").innerHTML = NAV.map(([group, items]) => `
    <div class="nav-group"><h3>${t(group)}</h3>
    ${items.map(([id, ic, phase]) => `
      <button class="nav-btn ${state.screen === id ? "on" : ""}" data-screen="${id}"
        title="${esc(t(id))}${phase ? " — " + t("pending_phase") + " " + phase : ""}">
        <span class="ic">${ic}</span><span class="lbl">${t(id)}</span>
        ${phase ? `<span class="badge-pend">${t("pending")} F${phase}</span>` : ""}
      </button>`).join("")}
    </div>`).join("");
  document.querySelectorAll(".nav-btn").forEach(b =>
    b.onclick = () => go(b.dataset.screen));
}
function setTitle(screen, sub) {
  $("#page-title").textContent = t(screen);
  $("#page-sub").textContent = sub || "";
}
async function go(screen, opts) {
  clearInterval(state.pollTimer);
  state.screen = screen;
  if (screen !== "shorts") state.presetFormat = null;
  renderNav();
  $("#sidebar").classList.remove("open");
  window.scrollTo({top: 0, behavior: "smooth"});
  const fn = SCREENS[screen] || SCREENS.pending;
  try { await fn(opts || {}); } catch (e) {
    $("#view").innerHTML = `<div class="notice err">${esc(e.message)}</div>`;
  }
}
function pendingScreen(screen) {
  setTitle(screen, `${t("pending_phase")} ${PENDING_PHASE[screen] || ""}`);
  $("#view").innerHTML = `
    <div class="card glass" style="text-align:center;padding:52px 30px">
      <div style="font-size:54px">🛠️</div>
      <h2>${t(screen)}</h2>
      <span class="pill warn">${t("pending_phase")} ${PENDING_PHASE[screen] || ""}</span>
      <p style="max-width:560px;margin:16px auto">${t("pending_body")}</p>
      <button class="ghost-btn" disabled title="${esc(t("pending_body"))}">
        ${t(screen)} — ${t("pending")}</button>
    </div>`;
}

/* ---------------- panel principal ---------------- */
async function screenDashboard() {
  setTitle("dashboard", t("dash_sub")); loading();
  const d = await api("GET", "/api/dashboard");
  updateModePill(d.mode);
  const conn = d.connections || {};
  const connRow = (name, s) => `<div class="kv"><span>${dot(s)}${name}</span>
    <b>${esc(estadoEs(s) || t("missing_data"))}</b></div>`;
  $("#view").innerHTML = `
    <div class="grid stats">
      <div class="stat glass"><div class="num">${d.channels}</div><div class="lbl">${t("channels_count")}</div></div>
      <div class="stat glass"><div class="num">${d.projects.active}</div><div class="lbl">${t("proj_active")}</div></div>
      <div class="stat glass"><div class="num">${d.projects.done}</div><div class="lbl">${t("proj_done")}</div></div>
      <div class="stat glass"><div class="num">${d.projects.pending}</div><div class="lbl">${t("proj_pending")}</div></div>
      <div class="stat glass"><div class="num">${d.jobs_running}</div><div class="lbl">${t("jobs_running")}</div></div>
      <div class="stat glass"><div class="num">$${Number(d.costs.ledger_total || 0).toFixed(2)}</div><div class="lbl">${t("costs_real")}</div></div>
    </div>
    <div class="card glass"><h2>${t("quick")}</h2>
      <div class="qa-grid">
        <button class="qa" id="qa-long">${t("qa_long")}</button>
        <button class="qa" id="qa-short">${t("qa_short")}</button>
        <button class="qa" id="qa-channel">${t("qa_channel")}</button>
        <button class="qa" id="qa-trend">${t("qa_trend")}</button>
        <button class="qa" id="qa-continue">${t("qa_continue")}</button>
        <button class="qa" id="qa-produce">${t("qa_produce")}</button>
      </div></div>
    <div class="grid two">
      <div class="card glass"><h2>${t("recent")}</h2>
        ${d.recent_projects.length ? d.recent_projects.map(p => `
          <div class="kv"><span>${p.thumbnail_url ? `<img src="${esc(p.thumbnail_url)}" alt="" style="width:74px;aspect-ratio:16/9;object-fit:cover;border-radius:10px;vertical-align:middle;margin-right:10px">` : ""}
            <b>${esc(p.title || t("missing_data"))}</b><br><small class="mut">${esc(p.format || "")} · ${esc(p.style || "")} · ${esc(p.updated_at || "")}</small></span>
            <span>${statusPill(p.status)} <button class="ghost-btn" data-open="${esc(p.id)}">${t("open")}</button></span></div>`).join("")
          : emptyBox(t("no_recent"))}
      </div>
      <div class="card glass"><h2>${t("connections")}</h2>
        ${connRow("ComfyUI (FLUX/Wan)", conn.comfyui)}
        ${connRow("Ollama", conn.ollama)}
        ${connRow("edge-tts", conn.edge_tts)}
        ${connRow("FFmpeg", conn.ffmpeg)}
        <div class="kv"><span>GPU</span><b>${d.gpu ? esc(d.gpu.name) +
          (d.gpu.vram_total_gb ? ` · VRAM ${d.gpu.vram_total_gb} GB` : "") : t("gpu_none")}</b></div>
        <div class="kv"><span>RAM</span><b>${d.ram ? `${d.ram.used_gb} / ${d.ram.total_gb} GB` : t("missing_data")}</b></div>
        <div class="kv"><span>${LANG === "es" ? "Disco libre" : "Free disk"}</span>
          <b>${d.disk ? d.disk.free_gb + " GB" : t("missing_data")}</b></div>
        <div class="kv"><span>${LANG === "es" ? "Versión" : "Version"}</span><b>${esc(d.version)}</b></div>
      </div>
    </div>`;
  $("#qa-long").onclick = () => { state.project = null; state.step = 1; go("studio", {format: "long"}); };
  $("#qa-short").onclick = () => go("shorts");
  $("#qa-channel").onclick = () => go("channels", {create: true});
  $("#qa-trend").onclick = () => go("trend");
  $("#qa-continue").onclick = () => go("projects");
  $("#qa-produce").onclick = () => go("studio", {step: 7});
  document.querySelectorAll("[data-open]").forEach(b =>
    b.onclick = () => openProject(b.dataset.open));
}
function updateModePill(mode) {
  const diag = mode === "diagnostic";
  const pill = $("#mode-pill");
  pill.textContent = diag ? t("mode_diagnostic") : t("mode_production");
  pill.className = "pill " + (diag ? "mode-diag" : "mode-prod");
  const banner = $("#diag-banner");
  banner.hidden = !diag; banner.textContent = t("diag_banner");
}

/* ---------------- proyectos ---------------- */
async function openProject(id, step) {
  const d = await api("GET", "/api/projects/" + encodeURIComponent(id));
  state.project = d.project; state.scenes = d.scenes || [];
  state.step = step || d.project.step || 1;
  go("studio");
}
async function screenProjects() {
  setTitle("projects"); loading();
  const {projects} = await api("GET", "/api/projects");
  $("#view").innerHTML = `
    <div class="row spread"><span></span>
      <button class="go" id="new-proj">＋ ${t("new_project")}</button></div>
    ${projects.length ? `<div class="grid cards">${projects.map(p => `
      <div class="proj-card glass">
        ${p.thumbnail_url ? `<img class="thumb" src="${esc(p.thumbnail_url)}" alt="">`
          : `<div class="thumb-empty">${LANG === "es" ? "Sin miniatura todavía" : "No thumbnail yet"}</div>`}
        <h3>${esc(p.title || t("missing_data"))}</h3>
        <div>${statusPill(p.status)}<span class="pill">${esc(p.format || "")}</span>
             <span class="pill">${esc(p.style || "")}</span>
             <span class="pill">${esc(p.language || "")}</span></div>
        <small class="mut">${esc(p.topic || "")}<br>${esc(p.updated_at || "")}</small>
        <div class="row tight">
          <button class="go" data-open="${esc(p.id)}">${t("open")}</button>
          <button class="danger-btn" data-del="${esc(p.id)}">${t("delete")}</button>
        </div>
      </div>`).join("")}</div>` : emptyBox(t("empty_projects"))}`;
  $("#new-proj").onclick = () => { state.project = null; state.step = 1; go("studio"); };
  document.querySelectorAll("[data-open]").forEach(b =>
    b.onclick = () => openProject(b.dataset.open).catch(fail));
  document.querySelectorAll("[data-del]").forEach(b =>
    b.onclick = async () => {
      if (!confirm(LANG === "es" ? "¿Borrar este proyecto? Los archivos de output/ no se borran."
                                 : "Delete this project? Files in output/ are kept.")) return;
      await api("DELETE", "/api/projects/" + b.dataset.del).catch(fail);
      screenProjects();
    });
}

/* ---------------- canales ---------------- */
const CHANNEL_FIELDS_UI = [
  ["name","name","text"],["niche","niche_f","text"],["language","language","lang"],
  ["audience","audience","text"],["fmt","format","format"],["style","style","text"],
  ["quality","quality","quality"],["voice","voice","text"],
  ["visual_identity",null,"text"],["script_style",null,"text"],
  ["duration","duration","text"],["subtitle_format",null,"text"],
  ["thumbnail_config",null,"text"],["seo_config",null,"text"],
  ["cadence","cadence","text"],["logo","Logo URL","text"],["banner","Banner URL","text"],
  ["rules","rules","textarea"]];
const EXTRA_LABELS = {
  es: {visual_identity:"Identidad visual", script_style:"Estilo de guion",
    subtitle_format:"Formato de subtítulos", thumbnail_config:"Config. de miniatura",
    seo_config:"Config. SEO", voice:"Voz por defecto"},
  en: {visual_identity:"Visual identity", script_style:"Script style",
    subtitle_format:"Subtitle format", thumbnail_config:"Thumbnail config",
    seo_config:"SEO config", voice:"Default voice"}};
function channelForm(ch) {
  ch = ch || {};
  const label = (key, lbl) => lbl && I18N_KEY(lbl) ? t(lbl) :
    (EXTRA_LABELS[LANG][key] || lbl || key);
  function I18N_KEY(k) { return !!(window.I18N.es[k]); }
  return `<div class="form-grid">${CHANNEL_FIELDS_UI.map(([key, lbl, kind]) => {
    const v = esc(ch[key] || "");
    let input;
    if (kind === "textarea") input = `<textarea name="${key}" style="min-height:84px">${v}</textarea>`;
    else if (kind === "lang") input = `<select name="${key}">
      ${["es","en","pt"].map(l => `<option ${ch[key] === l ? "selected" : ""}>${l}</option>`).join("")}</select>`;
    else if (kind === "format") input = `<select name="${key}">
      ${["long","short","square"].map(l => `<option ${ch[key] === l ? "selected" : ""}>${l}</option>`).join("")}</select>`;
    else if (kind === "quality") input = `<select name="${key}">
      ${["gratis","barato","pro"].map(l => `<option ${ch[key] === l ? "selected" : ""}>${l}</option>`).join("")}</select>`;
    else input = `<input name="${key}" value="${v}">`;
    return `<label class="f"><span>${esc(label(key, lbl))}</span>${input}</label>`;
  }).join("")}</div>
  <p><small class="mut">${LANG === "es"
    ? "Logo/banner: pega una URL o anota la ruta del archivo en tu PC (Fase 1 no sube archivos)."
    : "Logo/banner: paste a URL or note the file path on your PC (Phase 1 does not upload files)."}</small></p>`;
}
function readForm(root) {
  const out = {};
  root.querySelectorAll("[name]").forEach(el => { out[el.name] = el.value; });
  return out;
}
function modal(html) {
  $("#modal-root").innerHTML = `<div class="modal-back"><div class="modal glass">${html}</div></div>`;
  $(".modal-back").onclick = e => { if (e.target.classList.contains("modal-back")) closeModal(); };
}
function closeModal() { $("#modal-root").innerHTML = ""; }
async function screenChannels(opts) {
  setTitle("channels"); loading();
  const {channels} = await api("GET", "/api/channels");
  state.channels = channels;
  $("#view").innerHTML = `
    <div class="row spread"><p style="color:var(--muted);margin:0;max-width:640px">
      ${LANG === "es" ? "Cada canal guarda su nicho, idioma, estilo, voz y reglas. Sus proyectos nunca se mezclan."
                      : "Each channel keeps its niche, language, style, voice and rules. Projects never mix."}</p>
      <button class="go" id="new-chan">＋ ${t("new_channel")}</button></div>
    ${channels.length ? `<div class="grid cards">${channels.map(ch => `
      <div class="chan-card glass">
        <h3>${esc(ch.name)} ${ch.active ? `<span class="pill ok">✔ ${t("active")}</span>` : ""}</h3>
        <p style="color:var(--muted);margin:0">${esc(ch.niche || "")}</p>
        <div><span class="pill">${esc(ch.language)}</span><span class="pill">${esc(ch.fmt)}</span>
          <span class="pill">${esc(ch.style)}</span><span class="pill">${esc(ch.voice || "")}</span>
          <span class="pill">${esc(ch.cadence || "")}</span></div>
        <small class="mut">${esc(ch.rules || "")}</small>
        <div class="row tight">
          ${ch.active ? "" : `<button class="go" data-act="${esc(ch.id)}">${t("activate")}</button>`}
          <button class="ghost-btn" data-edit="${esc(ch.id)}">${t("edit")}</button>
          <button class="ghost-btn" data-dup="${esc(ch.id)}">${t("duplicate")}</button>
          <button class="danger-btn" data-del="${esc(ch.id)}">${t("delete")}</button>
        </div>
      </div>`).join("")}</div>` : emptyBox(t("empty_channels"))}`;
  const openForm = ch => {
    modal(`<h2>${ch ? t("edit") : t("new_channel")}</h2>
      <form id="chan-form">${channelForm(ch)}
      <div class="row"><button type="submit" class="go">${t("save")}</button>
      <button type="button" class="ghost-btn" id="chan-cancel">${t("cancel")}</button></div></form>`);
    $("#chan-cancel").onclick = closeModal;
    $("#chan-form").onsubmit = async e => {
      e.preventDefault();
      const data = readForm(e.target);
      try {
        if (ch) await api("PUT", "/api/channels/" + ch.id, data);
        else await api("POST", "/api/channels", data);
        closeModal(); toast(t("saved")); screenChannels({});
      } catch (err) { fail(err); }
    };
  };
  $("#new-chan").onclick = () => openForm(null);
  if (opts && opts.create) openForm(null);
  document.querySelectorAll("[data-act]").forEach(b => b.onclick = async () => {
    await api("POST", `/api/channels/${b.dataset.act}/activate`).catch(fail);
    screenChannels({}); });
  document.querySelectorAll("[data-edit]").forEach(b => b.onclick = () =>
    openForm(channels.find(c => c.id === b.dataset.edit)));
  document.querySelectorAll("[data-dup]").forEach(b => b.onclick = async () => {
    await api("POST", `/api/channels/${b.dataset.dup}/duplicate`).catch(fail);
    screenChannels({}); });
  document.querySelectorAll("[data-del]").forEach(b => b.onclick = async () => {
    if (!confirm(LANG === "es" ? "¿Borrar este canal?" : "Delete this channel?")) return;
    await api("DELETE", "/api/channels/" + b.dataset.del).catch(fail);
    screenChannels({}); });
}

/* ---------------- estudio de video (7 pasos) ---------------- */
const STEP_NAMES = {
  es: ["Configuración","Guion","Voz","Visuales","Escenas","Miniatura + SEO","Render + Exportar"],
  en: ["Configuration","Script","Voice","Visuals","Scenes","Thumbnail + SEO","Render + Export"]};
async function ensureChannelsStyles() {
  if (!state.channels.length)
    state.channels = (await api("GET", "/api/channels")).channels;
  if (!state.styles.length)
    state.styles = (await api("GET", "/api/styles")).styles;
}
async function saveProject(extra) {
  if (!state.project) return;
  const data = Object.assign({step: state.step}, extra || {});
  const d = await api("PUT", "/api/projects/" + state.project.id, data);
  if (d.project) state.project = d.project;
}
async function screenStudio(opts) {
  if (opts && opts.format && !state.project) state.presetFormat = opts.format;
  if (opts && opts.step) state.step = opts.step;
  setTitle(state.presetFormat === "short" ? "shorts" : "studio",
    state.project ? state.project.title : "");
  loading();
  await ensureChannelsStyles();
  const names = STEP_NAMES[LANG];
  $("#view").innerHTML = `
    ${state.presetFormat === "short" ? `<div class="notice info">📱 ${t("shorts_note")}</div>` : ""}
    <div class="steps">${names.map((n, i) => `
      <button class="step-btn ${state.step === i + 1 ? "on" : ""} ${state.project && (state.project.step || 1) > i + 1 ? "done" : ""}"
        data-step="${i + 1}"><span class="n">${i + 1}</span>${n}</button>`).join("")}
    </div>
    <div id="step-body"></div>
    <div class="row spread">
      <button class="ghost-btn" id="step-back" ${state.step === 1 ? "disabled" : ""}>‹ ${t("back")}</button>
      <button class="go" id="step-next" ${state.step === 7 ? "disabled" : ""}>${t("next")} ›</button>
    </div>`;
  document.querySelectorAll("[data-step]").forEach(b =>
    b.onclick = () => gotoStep(Number(b.dataset.step)));
  $("#step-back").onclick = () => gotoStep(state.step - 1);
  $("#step-next").onclick = () => gotoStep(state.step + 1);
  await renderStep();
}
async function gotoStep(n) {
  try { await collectStep(); } catch (e) { /* guardar es best-effort al navegar */ }
  state.step = Math.min(7, Math.max(1, n));
  if (state.project) saveProject().catch(() => {});
  screenStudio({});
}
async function collectStep() {
  const body = $("#step-body"); if (!body || !state.project) return;
  if (state.step === 1) {
    const d = readForm(body);
    Object.assign(state.project, d);
    await saveProject(d);
  } else if (state.step === 6) {
    const seo = readForm(body);
    state.project.seo = seo;
    await saveProject({seo});
  }
}
function needProject() {
  $("#step-body").innerHTML = `<div class="empty">
    ${LANG === "es" ? "Primero crea el proyecto en el Paso 1 (Configuración)."
                    : "First create the project in Step 1 (Configuration)."}
    <div class="row" style="justify-content:center">
      <button class="go" id="need-step1">${t("step")} 1</button></div></div>`;
  $("#need-step1").onclick = () => gotoStep(1);
}
async function renderStep() {
  const body = $("#step-body"); const p = state.project;
  if (state.step === 1) {
    const cur = p || { format: state.presetFormat || "long", style:
      localStorage.getItem("ct_style") || "stickman-storytelling", language: "es",
      quality: "gratis", mode: "production",
      channel_id: (state.channels.find(c => c.active) || {}).id || "" };
    body.innerHTML = `<div class="card glass"><h2>${t("step")} 1 · ${STEP_NAMES[LANG][0]}</h2>
      <div class="form-grid">
        <label class="f"><span>${t("title")}</span><input name="title" value="${esc(cur.title || "")}"></label>
        <label class="f"><span>${t("topic")}</span><input name="topic" value="${esc(cur.topic || "")}"></label>
        <label class="f"><span>${t("channel")}</span><select name="channel_id">
          ${state.channels.map(c => `<option value="${esc(c.id)}" ${cur.channel_id === c.id ? "selected" : ""}>${esc(c.name)}${c.active ? " ✔" : ""}</option>`).join("")}
        </select></label>
        <label class="f"><span>${t("format")}</span><select name="format">
          ${[["long","Largo YouTube 16:9"],["short","Short vertical 9:16"],["square","Cuadrado 1:1"]]
            .map(([v, l]) => `<option value="${v}" ${cur.format === v ? "selected" : ""}>${l}</option>`).join("")}
        </select></label>
        <label class="f"><span>${t("style")}</span><select name="style">
          ${state.styles.map(s => `<option value="${esc(s.id)}" ${cur.style === s.id ? "selected" : ""}
            ${s.status !== "functional" ? "disabled" : ""}>${esc(LANG === "en" ? (s.label_en || s.label) : (s.label_es || s.label))}${s.status !== "functional" ? " (" + t("pending") + ")" : ""}</option>`).join("")}
        </select></label>
        <label class="f"><span>${t("language")}</span><select name="language">
          ${["es","en","pt"].map(l => `<option ${cur.language === l ? "selected" : ""}>${l}</option>`).join("")}
        </select></label>
        <label class="f"><span>${t("quality")}</span><select name="quality">
          <option value="gratis" ${cur.quality === "gratis" ? "selected" : ""}>${LANG === "es" ? "Gratis local ($0)" : "Free local ($0)"}</option>
          <option value="barato" ${cur.quality === "barato" ? "selected" : ""}>${LANG === "es" ? "Barato API (si está activada)" : "Cheap API (if enabled)"}</option>
          <option value="pro" ${cur.quality === "pro" ? "selected" : ""}>Pro API</option>
        </select></label>
        <label class="f"><span>${LANG === "es" ? "Modo" : "Mode"}</span><select name="mode">
          <option value="production" ${cur.mode !== "diagnostic" ? "selected" : ""}>${t("mode_production")}</option>
          <option value="diagnostic" ${cur.mode === "diagnostic" ? "selected" : ""}>${t("mode_diagnostic")}</option>
        </select></label>
      </div>
      <div class="notice warn" id="diag-warn" ${cur.mode === "diagnostic" ? "" : "hidden"}>${t("diag_banner")}</div>
      <div class="row"><button class="go" id="cfg-save">${p ? t("save") : t("create") + " " + t("new_project").toLowerCase()}</button></div>
    </div>`;
    body.querySelector("[name=mode]").onchange = e =>
      { $("#diag-warn").hidden = e.target.value !== "diagnostic"; };
    $("#cfg-save").onclick = async () => {
      const d = readForm(body);
      try {
        if (state.project) { Object.assign(state.project, d); await saveProject(d); }
        else {
          const r = await api("POST", "/api/projects", d);
          state.project = r.project; state.scenes = [];
        }
        toast(t("saved")); gotoStep(2);
      } catch (e) { fail(e); }
    };
    return;
  }
  if (!p) return needProject();
  if (state.step === 2) {
    const models = await api("GET", "/api/ollama/models").catch(() => ({models: []}));
    body.innerHTML = `<div class="grid two">
      <div class="card glass"><h2>${LANG === "es" ? "Pegar pack (de Milo)" : "Paste pack (from Milo)"}</h2>
        <p>${LANG === "es" ? "Formato: Title / Thumbnail text / Description / Tags, # Capítulos, [IMG: prompt] narración."
                           : "Format: Title / Thumbnail text / Description / Tags, # Chapters, [IMG: prompt] narration."}</p>
        <textarea id="pack" style="min-height:300px" placeholder="Title: ...&#10;&#10;# Chapter&#10;[IMG: prompt] Narration...">${esc((p.meta || {}).pack_text || "")}</textarea>
        <div class="row"><button class="go" id="pack-save">${LANG === "es" ? "Validar y guardar guion" : "Validate and save script"}</button></div>
        <div id="script-msg"></div>
      </div>
      <div class="card glass"><h2>${LANG === "es" ? "Generar con Ollama (local, $0)" : "Generate with Ollama (local, $0)"}</h2>
        ${models.models.length ? `
          <label class="f"><span>${t("topic")}</span><input id="ol-topic" value="${esc(p.topic || p.title || "")}"></label>
          <label class="f"><span>${LANG === "es" ? "Minutos" : "Minutes"}</span>
            <input id="ol-min" type="number" min="1" max="30" value="${p.format === "short" ? 1 : 10}"></label>
          <label class="f"><span>${LANG === "es" ? "Modelo" : "Model"}</span><select id="ol-model">
            ${models.models.map(m => `<option>${esc(m.name)}</option>`).join("")}</select></label>
          <div class="row"><button class="go" id="ol-go">${LANG === "es" ? "Generar guion" : "Generate script"}</button></div>`
        : `<div class="notice warn">${LANG === "es"
            ? "Ollama no responde o no tiene modelos en esta PC. Abre Ollama o pega un pack de Milo."
            : "Ollama is not responding or has no models on this PC. Open Ollama or paste a pack from Milo."}</div>`}
        <h3>${t("scenes")}: ${state.scenes.length}</h3>
        <p>${state.scenes.length
          ? esc(state.scenes.slice(0, 3).map(s => s.narration).join(" · ")) + "…"
          : (LANG === "es" ? "Sin escenas todavía." : "No scenes yet.")}</p>
      </div></div>`;
    const submitScript = async payload => {
      const msg = $("#script-msg");
      try {
        const r = await api("POST", `/api/projects/${p.id}/script`, payload);
        state.scenes = r.scenes || [];
        if (payload.text) await saveProject({meta: Object.assign({}, p.meta, {pack_text: payload.text})});
        toast(`✔ ${state.scenes.length} ${t("scenes").toLowerCase()}`);
        gotoStep(3);
      } catch (e) {
        const errs = (e.data && e.data.errors) || [e.message];
        msg.innerHTML = `<div class="notice err">${errs.map(esc).join("<br>")}</div>`;
      }
    };
    $("#pack-save").onclick = () =>
      submitScript({source: "pack", text: $("#pack").value});
    const olGo = $("#ol-go");
    if (olGo) olGo.onclick = () => { olGo.disabled = true;
      olGo.textContent = LANG === "es" ? "Generando… (puede tardar)" : "Generating…";
      submitScript({source: "ollama", topic: $("#ol-topic").value,
        minutes: Number($("#ol-min").value), model: $("#ol-model").value})
        .finally(() => { olGo.disabled = false; }); };
    return;
  }
  if (state.step === 3) {
    body.innerHTML = `<div class="card glass"><h2>${t("step")} 3 · ${STEP_NAMES[LANG][2]}</h2>
      ${voicePanelHtml(p)}
      <h3>${t("scenes")} (${state.scenes.length})</h3>
      ${state.scenes.length ? state.scenes.map((s, i) => `
        <div class="kv"><span><b>${i + 1}.</b> ${esc(s.narration.slice(0, 110))}…</span>
        <button class="ghost-btn" data-regen-voice="${esc(s.id)}">${t("regenerate")} 🎙️</button></div>`).join("")
        : emptyBox(LANG === "es" ? "Sin escenas: completa el Paso 2." : "No scenes: finish Step 2.")}
    </div>`;
    wireVoicePanel(body);
    wireRegen(body);
    return;
  }
  if (state.step === 4) {
    const models = await api("GET", "/api/models").catch(() => ({models: []}));
    const comfy = models.models.find(m => m.id === "comfyui") || {};
    body.innerHTML = `<div class="card glass"><h2>${t("step")} 4 · ${STEP_NAMES[LANG][3]}</h2>
      <div class="kv"><span>${dot(comfy.state)}ComfyUI / FLUX</span><b>${esc(comfy.detail || t("missing_data"))}</b></div>
      <p>${LANG === "es"
        ? "En modo Producción no se usan imágenes de relleno: si FLUX no está conectado, la producción se detiene con un error claro en vez de entregar basura."
        : "In Production mode no placeholder images are used: if FLUX is not connected, production stops with a clear error instead of delivering garbage."}</p>
      <div class="row"><button class="ghost-btn" id="go-styles">🎨 ${t("styles")}</button>
        <button class="ghost-btn" id="go-imagegen">🖼️ ${t("imagegen")}</button>
        <button class="ghost-btn" id="go-models">🧠 ${t("models")}</button></div>
      <h3>${LANG === "es" ? "Prompts por escena" : "Scene prompts"} (${state.scenes.length})</h3>
      ${state.scenes.length ? state.scenes.map((s, i) => `
        <div class="kv"><span><b>${i + 1}.</b> ${esc(s.prompt || "")}</span>
        ${statusPill(s.state)}</div>`).join("")
        : emptyBox(LANG === "es" ? "Sin escenas todavía." : "No scenes yet.")}
    </div>`;
    $("#go-styles").onclick = () => go("styles");
    $("#go-imagegen").onclick = () => go("imagegen");
    $("#go-models").onclick = () => go("models");
    return;
  }
  if (state.step === 5) { body.innerHTML = sceneEditorHtml(); wireSceneEditor(body); return; }
  if (state.step === 6) { body.innerHTML = seoPanelHtml(p); wireSeoPanel(body, p); return; }
  if (state.step === 7) {
    body.innerHTML = `<div class="card glass"><h2>${t("step")} 7 · ${STEP_NAMES[LANG][6]}</h2>
      <p>${state.scenes.length} ${t("scenes").toLowerCase()} · ${esc(p.format)} · ${esc(p.style)} · ${esc(p.language)}</p>
      <div class="row">
        <label class="pill"><input type="checkbox" id="st-voice" checked style="width:auto"> 🎙️ ${LANG === "es" ? "Voz" : "Voice"}</label>
        <label class="pill"><input type="checkbox" id="st-images" checked style="width:auto"> 🖼️ ${LANG === "es" ? "Imágenes" : "Images"}</label>
        <label class="pill"><input type="checkbox" id="st-render" checked style="width:auto"> 🎬 Render</label>
      </div>
      <div class="row"><button class="go" id="produce-btn">${t("produce")}</button>
        <button class="ghost-btn" id="qc-btn">✅ ${t("qc")}</button>
        <button class="ghost-btn" id="export-btn">⬇ publicar.txt</button>
        <button class="ghost-btn" id="queue-btn">⏳ ${t("queue")}</button></div>
      <div id="job-box"></div><div id="qc-box"></div>
      <h3>🎬 Centro de Producción</h3><div id="prod-box">…</div>
      <h3>Log</h3><pre class="log" id="log-box">…</pre>
    </div>`;
    const refreshLog = async () => {
      const d = await api("GET", "/api/log").catch(() => ({lines: []}));
      const box = $("#log-box"); if (box) box.textContent = d.lines.slice(-40).join("\n") || "—";
    };
    refreshLog();
    const refreshProd = async () => {
      const box = $("#prod-box"); if (!box) return;
      try {
        const d = await api("GET", `/api/projects/${p.id}/production`);
        box.innerHTML = `<div class="progress"><i style="width:${d.progress}%"></i></div>
          <p><small>${d.progress}% · GPU ${esc(JSON.stringify(d.gpu||{}))} · RAM ${d.ram_gb} GB · ` +
          (d.disks||[]).map(x=>`${esc(x.label)}: ${x.free_gb} GB libres`).join(" · ") + `</small></p>` +
          d.scenes.map(sc=>`<div class="row" style="align-items:flex-start">
            ${sc.image_url?`<img src="${sc.image_url}" style="width:160px;border-radius:10px">`:"<span class='pill'>pendiente</span>"}
            <div><b>Escena ${sc.index+1}</b> · ${esc(sc.format)} ${sc.image_ready?"✅":"⏳"}<br>
            <small>${esc(sc.narration)}</small><br>
            ${sc.regen&&sc.regen.status==="generando"?`<span class="pill">⏳ Generando imagen nueva… puede tardar 1-3 min, no cierres</span><br>`:""}
            ${sc.regen&&sc.regen.status==="error"?`<span class="pill">❌ ${esc(sc.regen.msg||"Error al regenerar")} Tu imagen anterior sigue intacta.</span><br>`:""}
            ${sc.regen&&sc.regen.status==="lista"?`<span class="pill">✅ Imagen nueva lista</span><br>`:""}
            <button class="ghost-btn" data-regen="${sc.id}" ${sc.regen&&sc.regen.status==="generando"?"disabled":""}>↻ Regenerar imagen</button></div></div>`).join("");
        box.querySelectorAll("[data-regen]").forEach(b=>b.onclick=async()=>{
          await api("POST", `/api/scenes/${b.dataset.regen}/regenerate`, {what:"image"}).catch(fail);
          toast("Regenerando escena…"); setTimeout(refreshProd, 4000);
        });
      } catch(e) { box.textContent = "—"; }
    };
    refreshProd(); setInterval(refreshProd, 4000); setInterval(refreshLog, 4000);
    $("#produce-btn").onclick = async () => {
      const steps = [["voice", "#st-voice"], ["images", "#st-images"], ["render", "#st-render"]]
        .filter(([, s]) => $(s).checked).map(([v]) => v);
      try {
        const r = await api("POST", `/api/projects/${p.id}/produce`, {steps});
        toast(LANG === "es" ? "Producción iniciada ✔" : "Production started ✔");
        pollJob(r.job && r.job.id, refreshLog);
      } catch (e) {
        const errs = (e.data && e.data.errors) || [e.message];
        $("#job-box").innerHTML = `<div class="notice err">${errs.map(esc).join("<br>")}</div>`;
      }
    };
    $("#qc-btn").onclick = async () => {
      try {
        const {qc} = await api("GET", `/api/projects/${p.id}/qc`);
        $("#qc-box").innerHTML = `<div class="notice ${qc.ok ? "ok" : "warn"}">
          <b>QC ${qc.ok ? "✔" : "⚠"}</b><br>
          ${(qc.checks || []).map(c => `${c.ok ? "✅" : "❌"} ${esc(c.name)} — ${esc(c.detail || "")}`).join("<br>")}
          ${qc.note_es ? `<br><small>${esc(qc.note_es)}</small>` : ""}</div>`;
      } catch (e) { fail(e); }
    };
    $("#export-btn").onclick = () => downloadText(p);
    $("#queue-btn").onclick = () => go("queue");
    return;
  }
}
function pollJob(jobId, refreshLog) {
  clearInterval(state.pollTimer);
  const tick = async () => {
    const {jobs} = await api("GET", "/api/jobs").catch(() => ({jobs: []}));
    const job = jobs.find(j => j.id === jobId) || jobs[0];
    const box = $("#job-box");
    if (!job || !box) { clearInterval(state.pollTimer); return; }
    box.innerHTML = `<div class="notice ${job.status === "error" ? "err" : job.status === "listo" ? "ok" : "info"}">
      <b>${esc(job.title || "")}</b> — ${esc(job.status)}
      ${job.error ? "<br>" + esc(job.error) : ""}
      ${job.output_dir ? `<br>📁 output/${esc(job.output_dir)}` : ""}</div>
      <div class="progress"><i style="width:${job.progress || (job.status === "listo" ? 100 : 12)}%"></i></div>`;
    if (refreshLog) refreshLog();
    if (["listo", "error", "cancelado", "pausado"].includes(job.status))
      clearInterval(state.pollTimer);
  };
  tick(); state.pollTimer = setInterval(tick, 2500);
}
async function downloadText(p) {
  try {
    const text = await api("GET", `/api/projects/${p.id}/export`);
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], {type: "text/plain"}));
    a.download = "publicar.txt"; a.click(); URL.revokeObjectURL(a.href);
  } catch (e) { fail(e); }
}
function wireRegen(root) {
  root.querySelectorAll("[data-regen-voice],[data-regen-image]").forEach(b =>
    b.onclick = async () => {
      const what = b.hasAttribute("data-regen-voice") ? "voice" : "image";
      const id = b.dataset.regenVoice || b.dataset.regenImage;
      try {
        await api("POST", `/api/scenes/${id}/regenerate`, {what});
        toast("✔");
      } catch (e) { fail(e); }
    });
}

/* ---------------- editor de escenas ---------------- */
function sceneEditorHtml() {
  if (!state.scenes.length)
    return emptyBox(LANG === "es" ? "Sin escenas todavía. Completa el Paso 2 (Guion)."
                                  : "No scenes yet. Finish Step 2 (Script).");
  return state.scenes.map((s, i) => `
    <div class="scene glass" data-scene="${esc(s.id)}">
      <div>${s.image_url ? `<img src="${esc(s.image_url)}" alt="">`
        : `<div class="noimg">${LANG === "es" ? "Sin imagen todavía" : "No image yet"}</div>`}
        <div class="row tight" style="justify-content:center">
          <span class="pill">${esc(s.asset_type || "image")}</span>${statusPill(s.state)}
          ${s.provider ? `<span class="pill">${esc(s.provider)}</span>` : ""}
          ${s.duration ? `<span class="pill">${esc(s.duration)}s</span>` : ""}
        </div></div>
      <div>
        <div class="row tight spread"><b>${t("scenes").slice(0, -1)} ${i + 1}${s.chapter ? " · " + esc(s.chapter) : ""}</b>
          <span>
            <button class="ghost-btn" data-up="${esc(s.id)}" ${i === 0 ? "disabled" : ""}>↑</button>
            <button class="ghost-btn" data-down="${esc(s.id)}" ${i === state.scenes.length - 1 ? "disabled" : ""}>↓</button>
            <button class="ghost-btn" data-dup="${esc(s.id)}">${t("duplicate")}</button>
            <button class="danger-btn" data-del="${esc(s.id)}">${t("delete")}</button>
          </span></div>
        <label class="f"><span>${t("narration")}</span>
          <textarea name="narration">${esc(s.narration || "")}</textarea></label>
        <label class="f"><span>${t("visual_prompt")}</span>
          <textarea name="prompt" class="mini">${esc(s.prompt || "")}</textarea></label>
        <div class="row tight">
          <button class="go" data-save-scene="${esc(s.id)}">${t("save")}</button>
          <button class="ghost-btn" data-regen-voice="${esc(s.id)}">${t("regenerate")} 🎙️</button>
          <button class="ghost-btn" data-regen-image="${esc(s.id)}">${t("regenerate")} 🖼️</button>
        </div>
      </div>
    </div>`).join("");
}
function wireSceneEditor(root) {
  const reload = async () => {
    const d = await api("GET", `/api/projects/${state.project.id}/scenes`);
    state.scenes = d.scenes; screenStudio({});
  };
  root.querySelectorAll("[data-save-scene]").forEach(b => b.onclick = async () => {
    const card = b.closest("[data-scene]");
    try {
      await api("PUT", "/api/scenes/" + b.dataset.saveScene, readForm(card));
      toast(t("saved"));
    } catch (e) { fail(e); }
  });
  root.querySelectorAll("[data-del]").forEach(b => b.onclick = async () => {
    if (!confirm(LANG === "es" ? "¿Borrar esta escena?" : "Delete this scene?")) return;
    await api("DELETE", "/api/scenes/" + b.dataset.del).catch(fail); reload();
  });
  root.querySelectorAll("[data-dup]").forEach(b => b.onclick = async () => {
    await api("POST", `/api/scenes/${b.dataset.dup}/duplicate`).catch(fail); reload();
  });
  const move = async (id, dir) => {
    const ids = state.scenes.map(s => s.id);
    const i = ids.indexOf(id), j = i + dir;
    if (j < 0 || j >= ids.length) return;
    [ids[i], ids[j]] = [ids[j], ids[i]];
    await api("POST", `/api/scenes/${id}/reorder`, {order: ids}).catch(fail);
    reload();
  };
  root.querySelectorAll("[data-up]").forEach(b => b.onclick = () => move(b.dataset.up, -1));
  root.querySelectorAll("[data-down]").forEach(b => b.onclick = () => move(b.dataset.down, 1));
  wireRegen(root);
}

/* ---------------- voz / SEO / miniatura (paneles reutilizables) ---------------- */
const EDGE_VOICES = [
  ["es-MX-JorgeNeural","Jorge · español MX masculino"],
  ["es-MX-DaliaNeural","Dalia · español MX femenina"],
  ["es-ES-AlvaroNeural","Álvaro · español ES masculino"],
  ["en-US-ChristopherNeural","Christopher · English US male"],
  ["en-US-AriaNeural","Aria · English US female"],
  ["en-GB-RyanNeural","Ryan · English UK male"]];
function voicePanelHtml(p) {
  return `<div class="form-grid">
    <label class="f"><span>${LANG === "es" ? "Voz (edge-tts gratis)" : "Voice (free edge-tts)"}</span>
      <select id="voice-sel">${EDGE_VOICES.map(([v, l]) =>
        `<option value="${v}" ${p && p.voice === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
    <label class="f"><span>${LANG === "es" ? "Texto de prueba" : "Test text"}</span>
      <input id="voice-text" value="${esc((state.scenes[0] || {}).narration || (LANG === "es" ? "Hola, soy la voz de tu canal." : "Hello, I am your channel voice."))}"></label>
  </div>
  <div class="row"><button class="go" id="voice-preview">▶ ${LANG === "es" ? "Escuchar prueba" : "Play preview"}</button>
  ${p ? `<button class="ghost-btn" id="voice-save">${t("save")} ${LANG === "es" ? "en el proyecto" : "to project"}</button>` : ""}</div>
  <div id="voice-out"></div>
  <p><small class="mut">${LANG === "es"
    ? "ElevenLabs (pagada) solo funciona si activas las APIs pagadas en Ajustes. Por defecto: $0."
    : "ElevenLabs (paid) only works if you enable paid APIs in Settings. Default: $0."}</small></p>`;
}
function wireVoicePanel(root) {
  const btn = $("#voice-preview", root);
  if (btn) btn.onclick = async () => {
    btn.disabled = true;
    try {
      const r = await api("POST", "/api/voice/preview", {
        text: $("#voice-text", root).value, voice: $("#voice-sel", root).value,
        language: LANG});
      $("#voice-out", root).innerHTML = r.audio_url
        ? `<audio controls autoplay src="${esc(r.audio_url)}?t=${Date.now()}"></audio>`
        : `<div class="notice ok">✔ ${esc(r.voice || "")}</div>`;
    } catch (e) { fail(e); }
    btn.disabled = false;
  };
  const save = $("#voice-save", root);
  if (save) save.onclick = async () => {
    await saveProject({voice: $("#voice-sel", root).value}).catch(fail);
    toast(t("saved"));
  };
}
function seoPanelHtml(p) {
  const seo = Object.assign({}, p.meta || {}, p.seo || {});
  const vertical = p.format === "short";
  return `<div class="grid two">
    <div class="card glass"><h2>🌆 ${t("thumbnail")}</h2>
      ${p.thumbnail_url ? `<img class="thumb" src="${esc(p.thumbnail_url)}" alt="">`
        : `<div class="thumb-empty ${vertical ? "vertical" : ""}">${LANG === "es"
            ? "Sin miniatura todavía: se crea al producir el video."
            : "No thumbnail yet: it is created when you produce the video."}</div>`}
      <label class="f" style="margin-top:14px"><span>${LANG === "es" ? "Texto de la miniatura" : "Thumbnail text"}</span>
        <input name="thumbnail_text" value="${esc(seo.thumbnail_text || "")}"></label>
      <div class="row"><button class="ghost-btn" id="thumb-gen">
        ${LANG === "es" ? "Generar miniatura nueva" : "Generate new thumbnail"}</button></div>
    </div>
    <div class="card glass"><h2>🔍 SEO</h2>
      <label class="f"><span>${t("title")}</span><input name="title" value="${esc(seo.title || p.title || "")}"></label>
      <label class="f"><span>${LANG === "es" ? "Descripción" : "Description"}</span>
        <textarea name="description">${esc(seo.description || "")}</textarea></label>
      <label class="f"><span>Tags</span><input name="tags" value="${esc(seo.tags || "")}"></label>
      <label class="f"><span>Hashtags</span><input name="hashtags" value="${esc(seo.hashtags || "")}"></label>
      <label class="f"><span>${LANG === "es" ? "Capítulos" : "Chapters"}</span>
        <textarea name="chapters" class="mini" style="min-height:64px">${esc(seo.chapters || "")}</textarea></label>
      <div class="row">
        <button class="go" id="seo-save">${t("save")}</button>
        <button class="ghost-btn" id="seo-gen">${LANG === "es" ? "Sugerir con Ollama ($0)" : "Suggest with Ollama ($0)"}</button>
        <button class="ghost-btn" id="seo-export">⬇ publicar.txt</button>
      </div><div id="seo-msg"></div>
    </div></div>`;
}
function wireSeoPanel(root, p) {
  const collect = () => readForm(root);
  const saveBtn = $("#seo-save", root);
  if (saveBtn) saveBtn.onclick = async () => {
    const seo = collect(); state.project.seo = seo;
    await saveProject({seo}).catch(fail); toast(t("saved"));
  };
  const gen = $("#seo-gen", root);
  if (gen) gen.onclick = async () => {
    gen.disabled = true;
    try {
      const r = await api("POST", "/api/seo/generate",
        {topic: p.topic || p.title, language: p.language});
      Object.entries(r.seo || {}).forEach(([k, v]) => {
        const el = root.querySelector(`[name="${k}"]`); if (el && v) el.value = v;
      });
      $("#seo-msg", root).innerHTML = `<div class="notice ok">✔ ${LANG === "es"
        ? "Sugerencia de Ollama cargada. Revísala y guarda." : "Ollama suggestion loaded. Review and save."}</div>`;
    } catch (e) { fail(e); }
    gen.disabled = false;
  };
  const exp = $("#seo-export", root);
  if (exp) exp.onclick = async () => {
    await saveProject({seo: collect()}).catch(() => {}); downloadText(p);
  };
  const tg = $("#thumb-gen", root);
  if (tg) tg.onclick = async () => {
    try { await api("POST", "/api/thumbnail/generate", {project_id: p.id}); toast("✔"); }
    catch (e) { fail(e); }
  };
}

/* ---------------- Shorts / guion / SEO / miniatura / subtítulos ---------------- */
async function screenShorts() {
  setTitle("shorts", t("shorts_note")); loading();
  const {projects} = await api("GET", "/api/projects");
  const shorts = projects.filter(p => p.format === "short");
  $("#view").innerHTML = `
    <div class="notice info">📱 ${t("shorts_note")}</div>
    <div class="row"><button class="go" id="new-short">＋ ${LANG === "es" ? "Crear Short vertical 9:16" : "Create vertical Short 9:16"}</button></div>
    ${shorts.length ? `<div class="grid cards">${shorts.map(p => `
      <div class="proj-card glass">
        ${p.thumbnail_url ? `<img class="thumb" src="${esc(p.thumbnail_url)}" alt="">`
          : `<div class="thumb-empty vertical">${LANG === "es" ? "Sin miniatura todavía" : "No thumbnail yet"}</div>`}
        <h3>${esc(p.title)}</h3><div>${statusPill(p.status)}<span class="pill">9:16</span></div>
        <div class="row tight"><button class="go" data-open="${esc(p.id)}">${t("open")}</button></div>
      </div>`).join("")}</div>`
      : emptyBox(LANG === "es" ? "Sin Shorts todavía." : "No Shorts yet.")}`;
  $("#new-short").onclick = () => {
    state.project = null; state.scenes = []; state.step = 1;
    state.presetFormat = "short"; go("studio", {format: "short"});
  };
  document.querySelectorAll("[data-open]").forEach(b =>
    b.onclick = () => openProject(b.dataset.open).catch(fail));
}
async function projectPicker(step, screen, sub) {
  setTitle(screen, sub || ""); loading();
  const {projects} = await api("GET", "/api/projects");
  if (!projects.length) {
    $("#view").innerHTML = emptyBox(t("empty_projects")) +
      `<div class="row" style="justify-content:center;margin-top:16px">
       <button class="go" id="pp-new">＋ ${t("new_project")}</button></div>`;
    $("#pp-new").onclick = () => { state.project = null; state.step = 1; go("studio"); };
    return;
  }
  $("#view").innerHTML = `<div class="card glass">
    <h2>${LANG === "es" ? "Elige un proyecto" : "Pick a project"}</h2>
    ${projects.map(p => `<div class="kv"><span><b>${esc(p.title)}</b>
      <small class="mut"> · ${esc(p.format)} · ${esc(p.status)}</small></span>
      <button class="go" data-open="${esc(p.id)}">${t("open")}</button></div>`).join("")}
  </div>`;
  document.querySelectorAll("[data-open]").forEach(b =>
    b.onclick = () => openProject(b.dataset.open, step).catch(fail));
}
async function screenSubtitles() {
  setTitle("subtitles"); loading();
  const [{projects}, {settings}] = await Promise.all([
    api("GET", "/api/projects"), api("GET", "/api/settings")]);
  state.settings = settings;
  $("#view").innerHTML = `<div class="card glass"><h2>💬 ${t("subtitles")}</h2>
    <div class="kv"><span>${LANG === "es" ? "Quemar subtítulos en el video" : "Burn subtitles into video"}</span>
      <label class="switch"><input type="checkbox" id="burn" ${settings.burn_subtitles ? "checked" : ""}>
      <span class="track"></span></label></div>
    <p><small class="mut">${LANG === "es"
      ? "Siempre se genera subtitles.srt aparte para YouTube. Los tiempos salen de la voz real al producir."
      : "A subtitles.srt is always generated separately for YouTube. Timings come from the real voice at production."}</small></p>
    <h3>${t("projects")}</h3>
    ${projects.length ? projects.map(p => `<div class="kv"><span><b>${esc(p.title)}</b></span>
      <button class="ghost-btn" data-open="${esc(p.id)}">${t("open")} · ${t("scenes")}</button></div>`).join("")
      : emptyBox(t("empty_projects"))}
  </div>`;
  $("#burn").onchange = async e => {
    await api("PUT", "/api/settings", {burn_subtitles: e.target.checked}).catch(fail);
    toast(t("saved"));
  };
  document.querySelectorAll("[data-open]").forEach(b =>
    b.onclick = () => openProject(b.dataset.open, 5).catch(fail));
}

/* ---------------- estilos ---------------- */
function stylePreview(s) {
  const pal = (s.palette || []).map(c =>
    Array.isArray(c) ? `rgb(${c.join(",")})` : c);
  const a = pal[0] || "#1e2a5a", b = pal[1] || "#3b1d5e", c = pal[2] || "#0e3a44";
  return `<div class="style-preview" style="background:
    radial-gradient(120% 130% at 18% 0%, ${c}, transparent 55%),
    linear-gradient(145deg, ${a}, ${b})"><span class="play">▶</span></div>`;
}
async function screenStyles() {
  setTitle("styles", LANG === "es"
    ? "Vista previa generada con CSS (sin fotos falsas). Elegir un estilo funcional lo aplica de verdad."
    : "CSS-generated previews (no fake photos). Picking a functional style really applies it.");
  loading();
  const {styles} = await api("GET", "/api/styles");
  state.styles = styles;
  const current = state.project ? state.project.style
    : localStorage.getItem("ct_style");
  $("#view").innerHTML = `<div class="grid styles">${styles.map(s => `
    <div class="style-card glass ${current === s.id ? "sel" : ""}" data-style="${esc(s.id)}">
      ${stylePreview(s)}
      <h3 style="margin:0 0 6px">${esc(LANG === "en" ? (s.label_en || s.label) : (s.label_es || s.label))}</h3>
      ${s.status === "functional"
        ? `<span class="pill ok">✔ ${LANG === "es" ? "Funcional" : "Functional"}</span>`
        : `<span class="pill warn">${t("pending")}</span>`}
      ${current === s.id ? `<span class="pill">● ${LANG === "es" ? "Elegido" : "Selected"}</span>` : ""}
      <p><small class="mut">${esc(s.reason_es || s.image_style || "")}</small></p>
      <button class="ghost-btn" data-pick="${esc(s.id)}" ${s.status !== "functional" ? "disabled" : ""}>
        ${s.status === "functional" ? (LANG === "es" ? "Usar este estilo" : "Use this style") : t("pending")}</button>
    </div>`).join("")}</div>`;
  document.querySelectorAll("[data-pick]").forEach(b => b.onclick = async () => {
    localStorage.setItem("ct_style", b.dataset.pick);
    if (state.project) {
      await saveProject({style: b.dataset.pick}).catch(fail);
      toast(`${t("saved")} · ${state.project.title}`);
    } else toast(LANG === "es" ? "Estilo guardado para tu próximo proyecto ✔"
                               : "Style saved for your next project ✔");
    screenStyles();
  });
}

/* ---------------- investigación ---------------- */
function researchTable(videos, showTitles) {
  if (!videos.length)
    return emptyBox(LANG === "es" ? "Sin resultados reales en esta búsqueda."
                                  : "No real results in this search.");
  return `<div style="overflow:auto"><table class="tbl"><thead><tr>
    <th>${t("title")}</th><th>${t("views")}</th><th>${t("subs")}</th>
    <th>${t("date")}</th><th>${t("velocity")}</th><th>${t("outlier")}</th><th>${t("signal")}</th>
    </tr></thead><tbody>
    ${videos.map(v => `<tr>
      <td><a href="${esc(v.url)}" target="_blank" rel="noopener">${esc(v.title || "")}</a>
        <br><small class="mut">${esc(v.channel || "")}</small>
        ${showTitles && v.model_titles ? `<br>${v.model_titles.map(mt =>
          `<button class="pill" data-topic="${esc(mt)}" style="cursor:pointer">💡 ${esc(mt)}</button>`).join("")}` : ""}
      </td>
      <td>${fmtNum(v.views)}</td><td>${fmtNum(v.subs)}</td>
      <td>${esc(v.upload_date || t("missing_data"))}</td>
      <td>${fmtNum(v.views_per_day)}</td>
      <td>${v.outlier_ratio ? "x" + v.outlier_ratio : t("missing_data")}</td>
      <td>${esc(v.signal || "")}</td></tr>`).join("")}
    </tbody></table></div>
    <p><small class="mut">${LANG === "es"
      ? "Datos reales de YouTube vía yt-dlp. Lo que no se pudo obtener se marca «sin dato». Modela la estructura y cambia el ángulo: nunca copies guion ni miniatura."
      : "Real YouTube data via yt-dlp. Anything unavailable is marked “no data”. Model the structure and change the angle: never copy script or thumbnail."}</small></p>`;
}
async function runScan(query, lang, box, showTitles) {
  box.innerHTML = `<div class="empty">🔎 ${LANG === "es"
    ? "Investigando en YouTube… puede tardar un minuto." : "Researching on YouTube… may take a minute."}</div>`;
  try {
    const r = await api("POST", "/api/research/scan", {query, lang});
    box.innerHTML = researchTable(r.videos, showTitles);
    box.querySelectorAll("[data-topic]").forEach(b => b.onclick = async () => {
      const p = await api("POST", "/api/projects",
        {title: b.dataset.topic, topic: b.dataset.topic, language: lang,
         format: "long", style: localStorage.getItem("ct_style") || "stickman-storytelling"});
      openProject(p.project.id, 2).catch(fail);
    });
  } catch (e) {
    box.innerHTML = `<div class="notice err">${esc(e.message)}</div>`;
  }
}
function scanControls(placeholder) {
  return `<div class="row">
    <input id="scan-q" style="flex:1;min-width:240px" placeholder="${esc(placeholder)}">
    <select id="scan-lang" style="width:auto">
      <option value="es">Español</option><option value="en">English</option>
      <option value="pt">Português</option></select>
    <button class="go" id="scan-go">🔎 ${t("search")}</button></div>
    <div id="scan-out"></div>`;
}
async function screenResearch(mode) {
  const titles = { niche: "niche", trend: "trend", topics: "topics",
                   competitor: "competitor" };
  setTitle(titles[mode]); loading();
  let extra = "";
  if (mode === "niche") {
    const d = await api("GET", "/api/research/niches");
    extra = `<div class="grid cards" style="margin-bottom:20px">${d.niches.map(n => `
      <div class="chan-card glass"><h3>${esc(n.id)}</h3>
        <div><span class="pill warn">RPM ${esc(n.rpm_tier)}</span></div>
        <small class="mut">${esc(n.queries.en)} · ${esc(n.queries.es)}</small>
        <div class="row tight"><button class="go" data-niche="${esc(n.id)}">🔎 ${t("search")}</button></div>
      </div>`).join("")}</div>
      <div class="notice warn">${t("rpm_note")}</div>`;
  }
  const placeholders = {
    niche: LANG === "es" ? "o escribe un tema libre" : "or type a free topic",
    trend: LANG === "es" ? "Tema en tendencia, ej: prehistoric ocean" : "Trending topic, e.g. prehistoric ocean",
    topics: LANG === "es" ? "Tema base para generar ideas modeladas" : "Base topic for modeled ideas",
    competitor: LANG === "es" ? "Canal o tema de la competencia" : "Competitor channel or topic" };
  const {reports} = await api("GET", "/api/research/reports").catch(() => ({reports: []}));
  $("#view").innerHTML = `${extra}
    <div class="card glass"><h2>${t(titles[mode])}</h2>
      ${scanControls(placeholders[mode])}</div>
    <div class="card glass"><h2>${LANG === "es" ? "Reportes guardados" : "Saved reports"}</h2>
      ${reports.length ? reports.map((r, i) => `
        <div class="kv"><span><b>${esc(r.name)}</b><br><small class="mut">${esc(r.modified)}</small></span>
        <button class="ghost-btn" data-report="${i}">${t("open")}</button></div>`).join("")
        : emptyBox(t("empty_reports"))}
      <pre class="log" id="report-box" hidden></pre>
    </div>`;
  $("#scan-go").onclick = () => {
    const q = $("#scan-q").value.trim();
    if (!q) return toast(LANG === "es" ? "Escribe un tema primero." : "Type a topic first.", true);
    runScan(q, $("#scan-lang").value, $("#scan-out"), mode === "topics");
  };
  document.querySelectorAll("[data-niche]").forEach(b => b.onclick = () =>
    runScan(b.dataset.niche, $("#scan-lang").value, $("#scan-out"), false));
  document.querySelectorAll("[data-report]").forEach(b => b.onclick = () => {
    const box = $("#report-box"); box.hidden = false;
    box.textContent = reports[Number(b.dataset.report)].text;
    box.scrollIntoView({behavior: "smooth"});
  });
}

/* ---------------- voz / imagen / música / medios ---------------- */
async function screenVoice() {
  setTitle("voice"); loading(); await ensureChannelsStyles();
  $("#view").innerHTML = `<div class="card glass"><h2>🎙️ ${t("voice")}</h2>
    ${voicePanelHtml(state.project)}</div>`;
  wireVoicePanel($("#view"));
}
async function screenImageGen() {
  setTitle("imagegen"); loading(); await ensureChannelsStyles();
  const {models} = await api("GET", "/api/models");
  const comfy = models.find(m => m.id === "comfyui") || {};
  const {files} = await api("GET", "/api/media").catch(() => ({files: []}));
  const images = files.filter(f => /\.(png|jpe?g|webp)$/i.test(f.name)).slice(0, 12);
  $("#view").innerHTML = `<div class="card glass"><h2>🖼️ ${t("imagegen")}</h2>
    <div class="kv"><span>${dot(comfy.state)}ComfyUI / FLUX</span><b>${esc(comfy.detail || "")}</b></div>
    <label class="f"><span>Prompt</span><textarea id="img-prompt" class="mini"
      placeholder="Mr. Taro shocked looking at a giant credit card bill, no text"></textarea></label>
    <label class="f"><span>${t("style")}</span><select id="img-style">
      ${state.styles.map(s => `<option value="${esc(s.id)}">${esc(LANG === "en" ? (s.label_en || s.label) : (s.label_es || s.label))}</option>`).join("")}</select></label>
    <div class="row"><button class="go" id="img-go">${LANG === "es" ? "Generar imagen" : "Generate image"}</button>
    <button class="ghost-btn" id="img-models">🧠 ${t("models")}</button></div>
    <div id="img-out"></div></div>
    <div class="card glass"><h2>${LANG === "es" ? "Imágenes reales en output/" : "Real images in output/"}</h2>
    ${images.length ? `<div class="grid styles">${images.map(f =>
      `<div><img class="thumb" src="${esc(f.url)}" alt=""><small class="mut">${esc(f.path)}</small></div>`).join("")}</div>`
      : emptyBox(LANG === "es" ? "Sin imágenes producidas todavía." : "No produced images yet.")}</div>`;
  $("#img-models").onclick = () => go("models");
  $("#img-go").onclick = async () => {
    const btn = $("#img-go"); btn.disabled = true;
    const es = LANG === "es"; const t0 = Date.now();
    const stages = es ? ["Arrancando ComfyUI (si está apagado)…","Generando imagen con FLUX…","Casi lista…"]
                      : ["Starting ComfyUI (if off)…","Generating image with FLUX…","Almost done…"];
    const tick = () => {
      const sec = Math.floor((Date.now() - t0) / 1000);
      const st = sec < 20 ? stages[0] : (sec < 90 ? stages[1] : stages[2]);
      const pct = Math.min(95, 5 + sec);
      $("#img-out").innerHTML = `<div class="notice info">⏳ ${st}
        <b>${sec}s</b><div style="height:12px;border-radius:8px;background:rgba(255,255,255,.12);margin-top:8px;overflow:hidden">
        <div style="height:100%;width:${pct}%;border-radius:8px;background:linear-gradient(90deg,#00dde0,#8b5cf6);transition:width 1s"></div></div>
        <small>${es ? "No cierres esta pantalla. La primera vez tarda más porque ComfyUI arranca solo." : "Do not close this screen. First time takes longer while ComfyUI starts."}</small></div>`;
    };
    tick(); const iv = setInterval(tick, 1000);
    try {
      const r = await api("POST", "/api/images/generate",
        {prompt: $("#img-prompt").value, style: $("#img-style").value});
      clearInterval(iv);
      const sec = Math.floor((Date.now() - t0) / 1000);
      $("#img-out").innerHTML = (r.image_url
        ? `<div class="notice ok">✅ ${es ? "Imagen lista" : "Image ready"} · ${sec}s</div><img class="thumb" src="${esc(r.image_url)}?v=${Date.now()}" alt="">`
        : `<div class="notice ok">✔ ${sec}s</div>`);
    } catch (e) {
      clearInterval(iv);
      $("#img-out").innerHTML = `<div class="notice warn">❌ ${esc(e.message)}</div>`;
    } finally { btn.disabled = false; }
  };
}
async function screenMusic() {
  setTitle("music", t("music_note")); loading();
  const [{files}, {settings}] = await Promise.all([
    api("GET", "/api/music"), api("GET", "/api/settings")]);
  $("#view").innerHTML = `<div class="card glass"><h2>🎵 ${t("music")}</h2>
    <div class="notice info">${t("music_note")}</div>
    <div class="kv"><span>${LANG === "es" ? "Música actual" : "Current music"}</span>
      <b>${esc(settings.music_file || (LANG === "es" ? "ninguna" : "none"))}</b></div>
    ${files.length ? files.map(f => `<div class="kv"><span>🎵 ${esc(f.name)}</span>
      <button class="ghost-btn" data-music="${esc(f.path)}">${LANG === "es" ? "Usar esta" : "Use this"}</button></div>`).join("")
      : emptyBox(LANG === "es"
        ? "Sin archivos en music/. Copia ahí un mp3/wav libre de derechos y recarga."
        : "No files in music/. Copy a royalty-free mp3/wav there and reload.")}
    <div class="row"><button class="ghost-btn" id="music-none">
      ${LANG === "es" ? "Sin música" : "No music"}</button></div></div>`;
  document.querySelectorAll("[data-music]").forEach(b => b.onclick = async () => {
    await api("PUT", "/api/settings", {music_file: b.dataset.music}).catch(fail);
    toast(t("saved")); screenMusic();
  });
  $("#music-none").onclick = async () => {
    await api("PUT", "/api/settings", {music_file: ""}).catch(fail);
    toast(t("saved")); screenMusic();
  };
}
async function screenMedia() {
  setTitle("media"); loading();
  const {files} = await api("GET", "/api/media");
  $("#view").innerHTML = files.length ? `<div class="grid cards">${files.map(f => `
    <div class="proj-card glass">
      ${/\.(png|jpe?g|webp)$/i.test(f.name) ? `<img class="thumb" src="${esc(f.url)}" alt="">`
        : /\.mp4$/i.test(f.name) ? `<video class="thumb" src="${esc(f.url)}" controls preload="metadata"></video>`
        : `<div class="thumb-empty">${esc(f.name.split(".").pop().toUpperCase())}</div>`}
      <b>${esc(f.name)}</b><small class="mut">${esc(f.path)}<br>${f.size_mb} MB · ${esc(f.modified)}</small>
      <div class="row tight"><a class="ghost-btn" href="${esc(f.url)}" download
        style="text-decoration:none">${t("download")}</a></div>
    </div>`).join("")}</div>` : emptyBox(t("empty_media"));
}

/* ---------------- cola / costos ---------------- */
async function screenQueue() {
  setTitle("queue"); loading();
  const render = async () => {
    const {jobs} = await api("GET", "/api/jobs");
    const view = $("#view"); if (!view || state.screen !== "queue") return;
    view.innerHTML = jobs.length ? `<div class="card glass">
      <div style="overflow:auto"><table class="tbl"><thead><tr>
        <th>${t("title")}</th><th>${t("status")}</th><th>${LANG === "es" ? "Prioridad" : "Priority"}</th>
        <th>${LANG === "es" ? "Creado" : "Created"}</th><th></th></tr></thead><tbody>
      ${jobs.map(j => `<tr><td><b>${esc(j.title || j.project_id || "")}</b>
          ${j.error ? `<br><small style="color:var(--err)">${esc(j.error)}</small>` : ""}
          ${j.output_dir ? `<br><small class="mut">output/${esc(j.output_dir)}</small>` : ""}
          <div class="progress" style="margin-top:8px"><i style="width:${j.progress || (j.status === "listo" ? 100 : 10)}%"></i></div></td>
        <td>${statusPill(j.status)}</td>
        <td><input type="number" value="${j.priority || 0}" data-prio="${esc(j.id)}" style="width:76px"></td>
        <td>${esc(j.created_at || "")}</td>
        <td><div class="row tight">
          ${["corriendo","en_cola"].includes(j.status)
            ? `<button class="danger-btn" data-cancel="${esc(j.id)}">${t("cancel")}</button>` : ""}
          ${["error","cancelado","pausado"].includes(j.status)
            ? `<button class="ghost-btn" data-retry="${esc(j.id)}">${LANG === "es" ? "Reintentar" : "Retry"}</button>` : ""}
        </div></td></tr>`).join("")}
      </tbody></table></div></div>` : emptyBox(t("empty_jobs"));
    view.querySelectorAll("[data-cancel]").forEach(b => b.onclick = async () => {
      const r = await api("POST", `/api/jobs/${b.dataset.cancel}/cancel`).catch(fail);
      if (r && r.note_es) toast(r.note_es); render();
    });
    view.querySelectorAll("[data-retry]").forEach(b => b.onclick = async () => {
      await api("POST", `/api/jobs/${b.dataset.retry}/retry`).catch(fail); render();
    });
    view.querySelectorAll("[data-prio]").forEach(inp => inp.onchange = async () => {
      await api("PUT", "/api/jobs/" + inp.dataset.prio,
        {priority: Number(inp.value)}).catch(fail);
      toast(t("saved"));
    });
  };
  await render();
  state.pollTimer = setInterval(render, 4000);
}
async function screenCosts() {
  setTitle("costs"); loading();
  const c = await api("GET", "/api/costs");
  const est = c.estimates_10min_60scenes || {};
  $("#view").innerHTML = `
    <div class="grid stats">
      <div class="stat glass"><div class="num">$${Number(c.ledger_total).toFixed(2)}</div>
        <div class="lbl">${LANG === "es" ? "Gasto real total (libro)" : "Real total spend (ledger)"}</div></div>
      ${Object.entries(c.by_provider).map(([k, v]) => `
        <div class="stat glass"><div class="num">$${Number(v).toFixed(2)}</div>
        <div class="lbl">${esc(k)}</div></div>`).join("")}
    </div>
    <div class="notice ${c.paid_enabled ? "warn" : "ok"}">${c.paid_enabled ? t("paid_on") : t("paid_off")}</div>
    <div class="card glass"><h2>${LANG === "es" ? "Estimación por video (10 min, 60 escenas)" : "Estimate per video (10 min, 60 scenes)"}</h2>
      ${Object.entries(est).map(([mode, e]) => `<div class="kv">
        <span>${esc(mode)}</span><b>$${e.total} <small class="mut">
        (${LANG === "es" ? "guion" : "script"} $${e.guion_claude} · ${LANG === "es" ? "voz" : "voice"} $${e.voz} ·
         ${LANG === "es" ? "imágenes" : "images"} $${e.imagenes} · clips $${e.clips_video})</small></b></div>`).join("")}
      <p><small class="mut">${esc(c.note_es || "")}</small></p></div>
    <div class="card glass"><h2>${LANG === "es" ? "Libro de gastos" : "Spend ledger"}</h2>
      ${c.ledger.length ? c.ledger.slice().reverse().map(e => `<div class="kv">
        <span>${esc(e.fecha || "")} · ${esc(e.proveedor || "")} · ${esc(e.nota || "")}</span>
        <b>$${Number(e.usd || 0).toFixed(4)}</b></div>`).join("")
        : emptyBox(LANG === "es" ? "Sin gastos registrados. Ruta gratis: $0." : "No spend recorded. Free route: $0.")}
    </div>`;
}

/* ---------------- modelos / salud ---------------- */
async function screenModels() {
  setTitle("models"); loading();
  const {models} = await api("GET", "/api/models");
  $("#view").innerHTML = `
    <div class="grid cards">${models.map(m => `
      <div class="model-card glass">
        <h3>${dot(m.state)}${esc(m.name)}</h3>
        <div>${statusPill(m.state)}<span class="pill">${esc(m.kind || "")}</span>
          ${m.paid ? `<span class="pill warn">${LANG === "es" ? "pagada" : "paid"}</span>`
                   : `<span class="pill ok">$0</span>`}</div>
        <small class="mut">${esc(m.detail || "")}</small>
        <div class="row tight"><button class="ghost-btn" data-test="${esc(m.id)}"
          ${["pendiente","not_verified"].includes(m.state) && m.id === "wan" ? "disabled" : ""}>${t("test")}</button></div>
        <div id="test-${esc(m.id)}"></div>
      </div>`).join("")}</div>
    <div class="card glass"><h2>🔎 ${LANG === "es" ? "Detectar mis modelos FLUX/Wan" : "Detect my FLUX/Wan models"}</h2>
      <p>${LANG === "es" ? "Abre OmniTube primero para encender ComfyUI. Guarda reporte-comfyui.txt para enviárselo a Milo."
                         : "Open OmniTube first to start ComfyUI. Saves reporte-comfyui.txt to send to Milo."}</p>
      <div class="row"><button class="go" id="discover-btn">${LANG === "es" ? "Detectar modelos" : "Detect models"}</button></div>
      <pre class="log" id="discover-out" hidden></pre>
      <h3>${LANG === "es" ? "Workflow ComfyUI (API JSON)" : "ComfyUI workflow (API JSON)"}</h3>
      <textarea id="wf-json" class="mini" placeholder='{"3":{"class_type":"KSampler",...}}'></textarea>
      <div class="row"><button class="ghost-btn" id="wf-btn">${LANG === "es" ? "Validar workflow" : "Validate workflow"}</button></div>
      <div id="wf-out"></div>
    </div>`;
  document.querySelectorAll("[data-test]").forEach(b => b.onclick = async () => {
    const box = $("#test-" + b.dataset.test);
    box.innerHTML = `<small class="mut">${t("loading")}</small>`;
    try {
      const r = await api("POST", `/api/models/${b.dataset.test}/test`);
      box.innerHTML = `<div class="notice ${r.ok ? "ok" : "warn"}">${esc(r.msg_es || "")}</div>`;
    } catch (e) { box.innerHTML = `<div class="notice err">${esc(e.message)}</div>`; }
  });
  $("#discover-btn").onclick = async () => {
    const out = $("#discover-out"); out.hidden = false;
    out.textContent = t("loading");
    try {
      const r = await api("POST", "/api/comfyui/discover");
      out.textContent = r.report || JSON.stringify(r, null, 2);
    } catch (e) { out.textContent = e.message; }
  };
  $("#wf-btn").onclick = async () => {
    try {
      const r = await api("POST", "/api/comfyui/workflow", {json: $("#wf-json").value});
      $("#wf-out").innerHTML = `<div class="notice ${r.ok ? "ok" : "warn"}">
        ${r.nodes != null ? `${r.nodes} ${LANG === "es" ? "nodos" : "nodes"}: ${esc((r.classes || []).join(", "))}<br>` : ""}
        ${esc(r.note_es || r.msg_es || "")}</div>`;
    } catch (e) { fail(e); }
  };
}
async function screenHealth() {
  setTitle("health"); loading();
  const h = await api("GET", "/api/health");
  updateModePill(h.mode);
  $("#view").innerHTML = `<div class="card glass"><h2>🩺 ${t("health")}</h2>
    ${h.components.map(c => `<div class="kv">
      <span>${dot(c.state)}<b>${esc(c.name)}</b><br><small class="mut">${esc(c.detail || "")}</small>
      ${c.fix_es && c.state !== "ok" ? `<br><small>→ ${esc(c.fix_es)}</small>` : ""}</span>
      ${statusPill(c.state)}</div>`).join("")}
    <div class="kv"><span>GPU</span><b>${h.gpu ? esc(h.gpu.name) +
      (h.gpu.vram_total_gb ? ` · VRAM ${h.gpu.vram_total_gb} GB` : "") : t("gpu_none")}</b></div>
    <div class="kv"><span>RAM</span><b>${h.ram ? `${h.ram.used_gb} / ${h.ram.total_gb} GB` : t("missing_data")}</b></div>
    <div class="kv"><span>${LANG === "es" ? "Disco libre" : "Free disk"}</span>
      <b>${h.disk ? h.disk.free_gb + " GB" : t("missing_data")}</b></div>
    <div class="row">
      <button class="go" id="health-again">↻ ${LANG === "es" ? "Revisar otra vez" : "Check again"}</button>
      <button class="ghost-btn" id="health-export">⬇ ${t("export")} (${LANG === "es" ? "sin secretos" : "no secrets"})</button>
      <button class="ghost-btn" id="health-log">Log</button>
    </div>
    <pre class="log" id="health-out" hidden></pre></div>`;
  $("#health-again").onclick = () => screenHealth();
  $("#health-export").onclick = async () => {
    const text = await api("GET", "/api/health/export").catch(e => e.message);
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], {type: "text/plain"}));
    a.download = "salud-creationtube.txt"; a.click(); URL.revokeObjectURL(a.href);
  };
  $("#health-log").onclick = async () => {
    const d = await api("GET", "/api/log");
    const out = $("#health-out"); out.hidden = false;
    out.textContent = d.lines.join("\n") || "—";
  };
}


async function screenInstall() {
  setTitle("install"); loading();
  const h = await api("GET", "/api/health");
  const es = LANG === "es";
  const card = (lbl, val) => `<div class="stat glass"><div class="num" style="font-size:20px">${esc(val)}</div><div class="lbl">${esc(lbl)}</div></div>`;
  $("#view").innerHTML = `
    <div class="card glass"><h2>🧰 ${t("install")}</h2>
      <p class="mut">${es ? "Tu computadora detectada y cada componente con su estado real. Nada se instala ni se descarga sin tu permiso." : "Your PC detected and every component with its real state. Nothing installs or downloads without your permission."}</p>
      <div class="grid stats">
        ${card("GPU", h.gpu ? h.gpu.name + (h.gpu.vram_total_gb ? " · " + h.gpu.vram_total_gb + " GB" : "") : (es?"no detectada":"not detected"))}
        ${card("RAM", h.ram ? h.ram.total_gb + " GB" : (es?"sin dato":"no data"))}
        ${card(es?"Disco libre":"Free disk", h.disk ? h.disk.free_gb + " GB" : (es?"sin dato":"no data"))}
        ${card(es?"Versión":"Version", h.version || "")}
      </div></div>
    <div class="card glass"><h2>${es ? "Componentes" : "Components"}</h2>
      ${h.components.map(c => `<div class="kv">
        <span>${dot(c.state)}<b>${esc(c.name)}</b><br><small class="mut">${esc(c.detail || "")}</small>
        ${c.fix_es && c.state !== "connected" && c.state !== "available" ? `<br><small>→ ${esc(c.fix_es)}</small>` : ""}</span>
        ${statusPill(c.state)}</div>`).join("")}
      <div class="row">
        <button class="go" id="inst-comfy">▶ ${es ? "Arrancar ComfyUI" : "Start ComfyUI"}</button>
        <button class="ghost-btn" id="inst-vhs">🎬 ${es ? "Instalar video animado (Wan)" : "Install animated video (Wan)"}</button>
        <button class="go" id="inst-wan">▶ ${es ? "Probar clip animado" : "Test animated clip"}</button>
        <button class="ghost-btn" id="inst-again">↻ ${es ? "Revisar otra vez" : "Check again"}</button>
      </div>
      <pre class="log" id="inst-out" hidden></pre></div>`;
  $("#inst-again").onclick = () => screenInstall();
  $("#inst-wan").onclick = async () => {
    const out = $("#inst-out"); out.hidden = false;
    const t0 = Date.now();
    const tick = setInterval(() => { out.textContent = `Generando clip animado Wan… ${Math.round((Date.now()-t0)/1000)}s. Puede tardar varios minutos, no cierres esta pantalla.`; }, 1000);
    try {
      const r = await api("POST", "/api/wan/test");
      clearInterval(tick); out.textContent = r.msg_es || JSON.stringify(r);
    } catch (e) { clearInterval(tick); out.textContent = e.message; }
  };
  $("#inst-vhs").onclick = async () => {
    const out = $("#inst-out"); out.hidden = false;
    out.textContent = "Instalando video animado (Wan)… puede tardar 1-3 minutos. No cierres esta pantalla.";
    try {
      const r = await api("POST", "/api/comfyui/install-vhs");
      out.textContent = r.msg_es || JSON.stringify(r);
    } catch (e) { out.textContent = e.message; }
  };
  $("#inst-comfy").onclick = async () => {
    const out = $("#inst-out"); out.hidden = false;
    out.textContent = es ? "Arrancando ComfyUI correcto… puede tardar 1-2 minutos." : "Starting the correct ComfyUI… may take 1-2 minutes.";
    try {
      const r = await api("POST", "/api/comfyui/start");
      out.textContent = r.msg_es || JSON.stringify(r);
      if (r.ok) setTimeout(screenInstall, 1500);
    } catch (e) { out.textContent = e.message; }
  };
}

/* ---------------- integraciones / ajustes / actualizaciones / ayuda ---------------- */
const API_PROVIDERS = [
  ["claude_key", "Claude (guion)"], ["elevenlabs_key", "ElevenLabs (voz)"],
  ["wavespeed_key", "WaveSpeed (imagen)"], ["higgsfield_key", "Higgsfield (clips)"]];
function apisPanelHtml(settings) {
  const apis = settings.apis || {};
  return `<div class="notice ${apis.enabled ? "warn" : "ok"}">
      ${apis.enabled ? t("paid_on") : t("paid_off")}</div>
    <div class="kv"><span><b>${LANG === "es" ? "Activar APIs pagadas" : "Enable paid APIs"}</b><br>
      <small class="mut">${LANG === "es"
        ? "Apagado por defecto. Encenderlo permite gastar dinero real con tus claves."
        : "Off by default. Turning it on allows spending real money with your keys."}</small></span>
      <label class="switch warn-switch"><input type="checkbox" id="apis-enabled"
        ${apis.enabled ? "checked" : ""}><span class="track"></span></label></div>
    ${API_PROVIDERS.map(([key, label]) => `
      <label class="f"><span>${label} — ${apis[key] === "set" ? "✔ " + t("key_set") : t("key_empty")}</span>
      <input type="password" name="api_${key}" autocomplete="off"
        placeholder="${apis[key] === "set"
          ? (LANG === "es" ? "•••••• (déjala vacía para no cambiarla)" : "•••••• (leave empty to keep)")
          : (LANG === "es" ? "Pega tu clave solo aquí, en tu PC" : "Paste your key only here, on your PC")}"></label>`).join("")}
    <p><small class="mut">${LANG === "es"
      ? "Las claves viven solo en config.json de tu PC. Nunca se muestran ni se pegan en chats."
      : "Keys live only in config.json on your PC. They are never shown or pasted in chats."}</small></p>`;
}
function collectApis(root) {
  const apis = {enabled: $("#apis-enabled", root).checked};
  API_PROVIDERS.forEach(([key]) => {
    const v = root.querySelector(`[name="api_${key}"]`).value.trim();
    if (v) apis[key] = v;
  });
  return apis;
}
async function screenIntegrations() {
  setTitle("integrations"); loading();
  const {settings} = await api("GET", "/api/settings");
  state.settings = settings;
  $("#view").innerHTML = `<div class="card glass"><h2>🔌 ${t("integrations")}</h2>
    ${apisPanelHtml(settings)}
    <div class="row"><button class="go" id="int-save">${t("save")}</button>
    <button class="ghost-btn" id="int-models">🧠 ${t("models")}</button></div></div>`;
  $("#int-models").onclick = () => go("models");
  $("#int-save").onclick = async () => {
    await api("PUT", "/api/settings", {apis: collectApis($("#view"))}).catch(fail);
    toast(t("saved")); screenIntegrations();
  };
}
async function screenSettings() {
  setTitle("settings"); loading();
  const {settings} = await api("GET", "/api/settings");
  state.settings = settings; updateModePill(settings.mode);
  const diag = settings.mode === "diagnostic";
  $("#view").innerHTML = `
    <div class="card glass"><h2>⚙️ ${t("settings")}</h2>
      <div class="kv"><span><b>${LANG === "es" ? "Modo Diagnóstico" : "Diagnostic mode"}</b><br>
        <small class="mut">${LANG === "es"
          ? "Solo para probar la tubería: permite rellenos y tonos. Producción (defecto) los bloquea."
          : "Pipeline testing only: allows placeholders and tones. Production (default) blocks them."}</small></span>
        <label class="switch warn-switch"><input type="checkbox" id="mode-diag"
          ${diag ? "checked" : ""}><span class="track"></span></label></div>
      <div class="notice warn" id="mode-warn" ${diag ? "" : "hidden"}>${t("diag_banner")}</div>
      <div class="form-grid" style="margin-top:16px">
        <label class="f"><span>ComfyUI URL</span>
          <input name="comfyui_url" value="${esc(settings.comfyui_url || "http://127.0.0.1:8188")}"></label>
        <label class="f"><span>Ollama URL</span>
          <input name="ollama_url" value="${esc(settings.ollama_url || "http://127.0.0.1:11434")}"></label>
        <label class="f"><span>${LANG === "es" ? "Ruta workflow ComfyUI" : "ComfyUI workflow path"}</span>
          <input name="comfyui_workflow" value="${esc(settings.comfyui_workflow || "")}"></label>
        <label class="f"><span>FFmpeg</span>
          <input name="ffmpeg_path" value="${esc(settings.ffmpeg_path || "ffmpeg")}"></label>
        <label class="f"><span>${LANG === "es" ? "Voz español (edge-tts)" : "Spanish voice (edge-tts)"}</span>
          <input name="edge_voice_es" value="${esc(settings.edge_voice_es || "")}"></label>
        <label class="f"><span>${LANG === "es" ? "Voz inglés (edge-tts)" : "English voice (edge-tts)"}</span>
          <input name="edge_voice_en" value="${esc(settings.edge_voice_en || "")}"></label>
        <label class="f"><span>${LANG === "es" ? "Archivo de música" : "Music file"}</span>
          <input name="music_file" value="${esc(settings.music_file || "")}"></label>
        <label class="f"><span>${LANG === "es" ? "URL de actualizaciones" : "Update URL"}</span>
          <input name="update_manifest_url" value="${esc(settings.update_manifest_url || "")}"></label>
      </div>
      <div class="kv"><span>${LANG === "es" ? "Quemar subtítulos" : "Burn subtitles"}</span>
        <label class="switch"><input type="checkbox" id="burn-subs"
          ${settings.burn_subtitles ? "checked" : ""}><span class="track"></span></label></div>
    </div>
    <div class="card glass"><h2>🔌 ${t("integrations")}</h2>
      ${apisPanelHtml(settings)}
      <div class="row"><button class="go" id="set-save">${t("save")}</button></div>
    </div>`;
  $("#mode-diag").onchange = e => { $("#mode-warn").hidden = !e.target.checked; };
  $("#set-save").onclick = async () => {
    const data = readForm($("#view"));
    Object.keys(data).forEach(k => { if (k.startsWith("api_")) delete data[k]; });
    data.mode = $("#mode-diag").checked ? "diagnostic" : "production";
    data.burn_subtitles = $("#burn-subs").checked;
    data.apis = collectApis($("#view"));
    try {
      const r = await api("PUT", "/api/settings", data);
      state.settings = r.settings; updateModePill(r.settings.mode);
      toast(t("saved")); screenSettings();
    } catch (e) { fail(e); }
  };
}
async function screenUpdates() {
  setTitle("updates"); loading();
  const es = LANG === "es";
  const st = await api("GET", "/api/update/status").catch(() => ({}));
  const s = st.settings || {};
  const hist = (st.history || []).slice().reverse();
  $("#view").innerHTML = `
  <div class="card glass"><h2>⬆️ ${es ? "Centro de actualizaciones" : "Update Center"}</h2>
    <div class="kv"><span>${es ? "Versión instalada" : "Installed version"}</span>
      <b>${esc(st.installed || t("missing_data"))}</b></div>
    <div class="kv"><span>${es ? "Canal" : "Channel"}</span>
      <b>${esc(s.channel || "stable")}</b></div>
    <div class="kv"><span>${es ? "Última revisión" : "Last check"}</span>
      <b>${esc(st.last_check || (es ? "nunca" : "never"))}</b></div>
    <p>${es
      ? "Instalas una vez y todo lo demás llega desde aquí: sin ZIP manuales, sin Git, sin reinstalar. Antes de instalar se crea un respaldo, se verifica la integridad (sha256) y, si algo falla, se revierte solo a tu versión anterior. Nunca toca tus proyectos, canales, base de datos, ajustes ni claves."
      : "Install once and everything else arrives from here: no manual ZIPs, no Git, no reinstalls. Before installing it backs up, verifies integrity (sha256), and rolls back automatically on failure. It never touches your projects, channels, database, settings or keys."}</p>
    <div class="row">
      <button class="go" id="upd-check">${t("check_updates")}</button>
      <button class="go" id="upd-install" hidden>${es ? "Descargar e instalar" : "Download & install"}</button>
      <button class="ghost-btn" id="upd-restart" hidden>${es ? "Reiniciar CreatorTube" : "Restart CreatorTube"}</button>
    </div>
    <div id="upd-progress" hidden>
      <div class="progress-track"><div class="progress-bar" id="upd-bar"></div></div>
      <p id="upd-progress-msg" class="muted"></p>
    </div>
    <pre class="log" id="upd-out" hidden></pre>
  </div>
  <div class="card glass"><h2>⚙️ ${es ? "Ajustes de actualización" : "Update settings"}</h2>
    <label class="f"><span>${es ? "Canal" : "Channel"}</span>
      <select id="upd-channel">
        <option value="stable" ${s.channel !== "beta" ? "selected" : ""}>Stable (${es ? "recomendado" : "recommended"})</option>
        <option value="beta" ${s.channel === "beta" ? "selected" : ""}>Beta (${es ? "experimental, apagado por defecto" : "experimental, off by default"})</option>
      </select></label>
    <label class="check"><input type="checkbox" id="upd-startup" ${s.check_on_startup ? "checked" : ""}>
      ${es ? "Revisar al arrancar" : "Check on startup"}</label>
    <label class="f"><span>${es ? "Revisar cada (horas, 0 = solo manual)" : "Check every (hours, 0 = manual only)"}</span>
      <input type="number" id="upd-interval" min="0" max="168" value="${esc(s.check_interval_hours ?? 24)}"></label>
    <label class="check"><input type="checkbox" id="upd-auto-install" ${s.auto_install ? "checked" : ""}>
      ${es ? "Instalar automáticamente actualizaciones autorizadas (apagado por defecto)" : "Auto-install authorized updates (off by default)"}</label>
    <div class="row"><button class="go" id="upd-save">${t("save")}</button></div>
  </div>
  <div class="card glass"><h2>🕘 ${es ? "Historial de versiones" : "Version history"}</h2>
    ${hist.length ? hist.map(h => `<div class="kv"><span>${esc(h.at || "")} · ${esc(h.from || "?")} → ${esc(h.to || "?")} (${esc(h.channel || "stable")})</span><b>${esc(h.result || "")}</b></div>`).join("")
      : emptyBox(es ? "Sin actualizaciones todavía." : "No updates yet.")}
  </div>`;
  const out = $("#upd-out");
  $("#upd-check").onclick = async () => {
    out.hidden = false; out.textContent = t("loading");
    try {
      const r = await api("GET", "/api/update/check");
      out.textContent = r.update
        ? `⬆ ${es ? "ACTUALIZACIÓN DISPONIBLE" : "UPDATE AVAILABLE"}: ${r.version} (${es ? "tienes" : "you have"} ${r.current})\n${r.notes || ""}\n${es ? "Integridad" : "Integrity"}: ${r.integrity || "none"}`
        : (r.msg || JSON.stringify(r));
      $("#upd-install").hidden = !r.update;
    } catch (e) { out.textContent = e.message; }
  };
  $("#upd-install").onclick = async () => {
    $("#upd-progress").hidden = false; out.hidden = true;
    try {
      await api("POST", "/api/update/install");
      const poll = setInterval(async () => {
        const pr = await api("GET", "/api/update/progress").catch(() => null);
        if (!pr) return;
        $("#upd-bar").style.width = (pr.percent || 0) + "%";
        $("#upd-progress-msg").textContent = pr.message || pr.phase || "";
        if (!pr.running) {
          clearInterval(poll);
          out.hidden = false; out.textContent = pr.result || "✔";
          $("#upd-restart").hidden = !pr.needs_restart;
          $("#upd-install").hidden = true;
          refreshSideStatus(); refreshBell();
        }
      }, 800);
    } catch (e) { out.hidden = false; out.textContent = e.message; }
  };
  $("#upd-restart").onclick = async () => {
    out.hidden = false;
    out.textContent = es ? "Reiniciando… espera unos segundos y recarga la página."
                         : "Restarting… wait a few seconds and reload the page.";
    await api("POST", "/api/update/restart").catch(() => {});
  };
  $("#upd-save").onclick = async () => {
    try {
      await api("PUT", "/api/update/settings", {
        channel: $("#upd-channel").value,
        check_on_startup: $("#upd-startup").checked,
        check_interval_hours: parseInt($("#upd-interval").value || "24", 10),
        auto_install: $("#upd-auto-install").checked });
      toast(t("saved"));
    } catch (e) { fail(e); }
  };
}
async function refreshBell() {
  try {
    const r = await api("GET", "/api/notifications");
    const badge = $("#bell-badge");
    if (badge) {
      badge.hidden = !r.unread;
      badge.textContent = r.unread > 9 ? "9+" : String(r.unread || "");
    }
  } catch (e) { /* sin servidor, sin campana */ }
}
async function screenNotifications() {
  setTitle("notifications"); loading();
  const es = LANG === "es";
  const r = await api("GET", "/api/notifications");
  const items = r.notifications || [];
  $("#view").innerHTML = `<div class="card glass"><h2>🔔 ${t("notifications")}</h2>
    ${items.length ? items.map(n => `
      <div class="kv"><span>${n.read ? "" : "● "}${esc(n.message)}</span>
      <span class="muted">${esc(n.at || "")}</span>
      ${n.read ? "" : `<button class="ghost-btn" data-read="${esc(n.id)}">${es ? "Marcar leída" : "Mark read"}</button>`}
      </div>`).join("")
      : emptyBox(es ? "Sin notificaciones. Aquí verás trabajos terminados, errores y actualizaciones disponibles."
                    : "No notifications. Finished jobs, errors and available updates will appear here.")}
    <p class="muted">${es ? "Notificaciones externas (correo/Telegram): Pendiente, apagadas por defecto."
                           : "External notifications (email/Telegram): Pending, off by default."}</p>
  </div>`;
  document.querySelectorAll("[data-read]").forEach(b => b.onclick = async () => {
    await api("POST", `/api/notifications/${encodeURIComponent(b.dataset.read)}/read`);
    refreshBell(); screenNotifications();
  });
}
function screenHelp() {
  setTitle("help", t("help_sub"));
  const es = LANG === "es";
  const blocks = es ? [
    ["Crear un video paso a paso", "1) Panel → Crear video largo. 2) Paso 1: canal, formato, estilo. 3) Paso 2: pega el pack de Milo o genera con Ollama. 4) Paso 3: escucha la voz. 5) Paso 5: revisa escenas. 6) Paso 6: título, miniatura y SEO. 7) Paso 7: Producir. El video sale en output/ con miniatura.jpg y publicar.txt."],
    ["Conectar FLUX (imágenes IA)", "Abre OmniTube para encender ComfyUI, luego Gestor de modelos IA → Detectar mis modelos FLUX/Wan. Envía reporte-comfyui.txt a Milo. Sin FLUX, en modo Producción la creación se detiene con error claro: nunca entrega imágenes de relleno como si fueran reales."],
    ["Investigar un nicho", "Buscador de nichos → elige uno o escribe un tema. Ves vistas, suscriptores, fecha, velocidad y outlier reales de YouTube. Modela la estructura y cambia el ángulo; nunca copies guion ni miniatura. El nivel RPM es orientativo, no garantía."],
    ["Canales", "Mis canales: The Paper Dollar, Finvora Money y el canal en español ya vienen creados. El canal activo manda en idioma y estilo por defecto."],
    ["Costos y claves", "Ruta gratis = $0 (edge-tts + FLUX local + Ollama). Las APIs pagadas están desactivadas por defecto y solo gastan si tú las activas en Ajustes. Tus claves viven solo en config.json de tu PC; nunca las pegues en chats."],
    ["Actualizar", "Sistema → Actualizaciones: revisa, descarga e instala en un clic con respaldo y reversión automática si algo falla. Nunca toca tus proyectos, canales, ajustes ni claves. CreatorTube es el nombre nuevo de CreationTube; tu repo y tus datos no cambian."],
    ["Si algo falla", "Salud del sistema te dice qué falta y cómo arreglarlo en español claro. Exporta el reporte (sin secretos) y mándaselo a Milo con una captura."],
  ] : [
    ["Create a video step by step", "1) Dashboard → Create Long Video. 2) Step 1: channel, format, style. 3) Step 2: paste Milo's pack or generate with Ollama. 4) Step 3: listen to the voice. 5) Step 5: review scenes. 6) Step 6: title, thumbnail and SEO. 7) Step 7: Produce. The video lands in output/ with miniatura.jpg and publicar.txt."],
    ["Connect FLUX (AI images)", "Open OmniTube to start ComfyUI, then AI Model Manager → Detect my FLUX/Wan models. Send reporte-comfyui.txt to Milo. Without FLUX, Production mode stops with a clear error: it never ships placeholder images as if they were real."],
    ["Research a niche", "Niche Finder → pick one or type a topic. You see real YouTube views, subscribers, date, velocity and outlier. Model the structure and change the angle; never copy script or thumbnail. RPM tier is indicative, not a guarantee."],
    ["Channels", "My Channels: The Paper Dollar, Finvora Money and the Spanish channel are pre-created. The active channel sets default language and style."],
    ["Costs and keys", "Free route = $0 (edge-tts + local FLUX + Ollama). Paid APIs are off by default and only spend if you enable them in Settings. Your keys live only in config.json on your PC; never paste them in chats."],
    ["Update", "Updates → Check for updates → Update now. It backs up your version and never touches config.json or output/."],
    ["If something fails", "System Health tells you what is missing and how to fix it in clear language. Export the report (no secrets) and send it to Milo with a screenshot."],
  ];
  $("#view").innerHTML = blocks.map(([h, p]) =>
    `<div class="card glass"><h2>${esc(h)}</h2><p>${esc(p)}</p></div>`).join("");
}

/* ---------------- registro de pantallas + arranque ---------------- */
const SCREENS = {
  dashboard: screenDashboard, projects: screenProjects, channels: screenChannels,
  studio: screenStudio, shorts: screenShorts,
  niche: () => screenResearch("niche"), trend: () => screenResearch("trend"),
  topics: () => screenResearch("topics"), competitor: () => screenResearch("competitor"),
  script: () => projectPicker(2, "script"), seo: () => projectPicker(6, "seo"),
  thumbnail: () => projectPicker(6, "thumbnail"),
  imagegen: screenImageGen, voice: screenVoice, styles: screenStyles,
  subtitles: screenSubtitles, music: screenMusic, media: screenMedia,
  queue: screenQueue, costs: screenCosts, models: screenModels,
  health: screenHealth, install: screenInstall, integrations: screenIntegrations,
  settings: screenSettings, updates: screenUpdates, help: screenHelp,
  notifications: screenNotifications,
  pending: () => pendingScreen(state.screen),
};
Object.keys(PENDING_PHASE).forEach(id => {
  SCREENS[id] = () => pendingScreen(id);
});
function applyLang() {
  document.documentElement.lang = LANG;
  $("#brand-sub").textContent = t("brand_sub");
  $("#foot").textContent = t("foot");
  $("#top-update").textContent = t("check_updates");
  $("#lang-es").classList.toggle("on", LANG === "es");
  $("#lang-en").classList.toggle("on", LANG === "en");
  renderNav();
}
async function refreshSideStatus() {
  try {
    const d = await api("GET", "/api/dashboard");
    updateModePill(d.mode);
    $("#side-status").innerHTML =
      `${dot(d.connections.comfyui)}ComfyUI · ${dot(d.connections.ollama)}Ollama<br>
       ${d.projects.total} ${t("projects").toLowerCase()} · ${d.jobs_running} ${t("jobs_running").toLowerCase()}<br>
       v${esc(d.version)} · ${LANG === "es" ? "local en tu PC" : "local on your PC"}`;
  } catch (e) {
    $("#side-status").textContent = LANG === "es"
      ? "Sin conexión con el servidor local." : "No connection to the local server.";
  }
}
document.addEventListener("DOMContentLoaded", () => {
  if (localStorage.getItem("ct_theme") === "light")
    document.body.classList.add("light");
  if (localStorage.getItem("ct_sidebar") === "collapsed")
    $("#sidebar").classList.add("collapsed");
  $("#lang-es").onclick = () => { LANG = "es"; localStorage.setItem("ct_lang", LANG); applyLang(); go(state.screen); };
  $("#lang-en").onclick = () => { LANG = "en"; localStorage.setItem("ct_lang", LANG); applyLang(); go(state.screen); };
  $("#theme-btn").onclick = () => {
    const light = document.body.classList.toggle("light");
    localStorage.setItem("ct_theme", light ? "light" : "dark");
  };
  $("#collapse-btn").onclick = () => {
    const c = $("#sidebar").classList.toggle("collapsed");
    localStorage.setItem("ct_sidebar", c ? "collapsed" : "open");
  };
  $("#menu-btn").onclick = () => $("#sidebar").classList.toggle("open");
  $("#top-update").onclick = () => go("updates");
  const bell = $("#top-bell"); if (bell) bell.onclick = () => go("notifications");
  applyLang();
  refreshSideStatus(); refreshBell();
  setInterval(refreshSideStatus, 30000);
  setInterval(refreshBell, 30000);
  const start = (location.hash || "").replace("#", "");
  go(SCREENS[start] ? start : "dashboard");
});
