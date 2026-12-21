// DeepGlottt for Mac: the setup questions, the install progress, the phone code.
// The window shows this page until DeepGlottt runs, then the app itself.
"use strict";

const { invoke } = window.__TAURI__.core;
const { listen } = window.__TAURI__.event;
const view = location.hash.slice(1) || "main"; // main | setup | phone
const app = document.getElementById("app");

const SERVER_GUIDE = "https://github.com/einbanane-ai/DeepGlottt#server";
const OWN_MODELS = [
  { model: "gemma4:e2b", key: "ai.small", size: 4.6 },
  { model: "gemma4:12b", key: "ai.big", size: 8.0 },
];
const PROVIDERS = [
  ["openai", "OpenAI"], ["anthropic", "Anthropic"], ["gemini", "Google Gemini"], ["openrouter", "OpenRouter"],
  ["mistral", "Mistral"], ["deepseek", "DeepSeek"], ["xai", "xAI (Grok)"], ["groq", "Groq"],
  ["custom", null],
];
// Cheaper, quicker models suit a tutor; the first match in the provider's list is suggested.
const SUGGEST = [/haiku/, /flash(?!.*(image|tts|audio|live))/, /mini(?!.*(tts|audio|transcribe|realtime|search))/, /small/, /chat/];

let machine = null;
let answers = {};
let key = "";
let cloudModels = [];
let unlisten = [];
let words = {};
let lang = "en";

/** A message in the Mac's language, with its {placeholders} filled in. */
function t(key, vars = {}) {
  return (words[key] ?? key).replace(/\{(\w+)\}/g, (m, name) => (name in vars ? String(vars[name]) : m));
}
const providerName = (v) => (v === "custom" ? t("ai.custom") : PROVIDERS.find(([p]) => p === v)?.[1] ?? v);

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const $ = (sel) => app.querySelector(sel);
const on = (sel, event, fn) => { const el = $(sel); if (el) el.addEventListener(event, fn); };

function show(html, focus = "h1") {
  app.innerHTML = html;
  const el = $(focus);
  if (el) { el.setAttribute("tabindex", "-1"); el.focus({ preventScroll: true }); }
}

async function init() {
  [machine, words] = await Promise.all([invoke("machine"), invoke("messages")]);
  lang = machine.lang || "en";
  document.documentElement.lang = lang;
  const c = machine.choices;
  answers = {
    ai: c.ai || "",
    provider: c.provider || "openai",
    base_url: c.ai === "cloud" ? c.base_url : "",
    model: c.model || "",
    user_ollama: !!c.user_ollama,
    speech: c.done ? !!c.speech : true,
    phone: !!c.phone,
  };
  if (view === "phone") return renderPhone();
  if (view === "main" && c.done) return startApp();
  if (view === "setup") return renderAi();
  renderWelcome();
}

// ------------------------------------------------------------------------------------------
function renderWelcome() {
  show(`
    <section class="center">
      <img src="logo.png" alt="" class="logo">
      <h1>${esc(t("welcome.title"))}</h1>
      <p class="muted">${esc(t("welcome.body"))}</p>
      <p><button class="primary" id="go">${esc(t("welcome.go"))}</button></p>
      <p><button class="link" id="server">${esc(t("welcome.server"))}</button></p>
      <p class="small muted">${esc(t("welcome.version", { version: machine.version }))}</p>
    </section>`);
  on("#go", "click", renderAi);
  on("#server", "click", renderServer);
}

function renderServer() {
  show(`
    <div class="steps">${esc(t("server.step"))}</div>
    <h1>${esc(t("server.title"))}</h1>
    <p class="muted">${esc(t("server.body"))}</p>
    <pre>git clone https://github.com/einbanane-ai/DeepGlottt.git
cd DeepGlottt
./deploy/install.sh</pre>
    <div class="actions">
      <button class="left" id="back">${esc(t("common.back"))}</button>
      <button class="primary" id="guide">${esc(t("server.guide"))}</button>
    </div>`);
  on("#back", "click", renderWelcome);
  on("#guide", "click", () => window.__TAURI__.opener.openUrl(SERVER_GUIDE));
}

// ------------------------------------------------------------------------------------------
// The Mac app can bring its own Ollama; on Linux the models go into the Ollama already there.
const mac = () => machine.os !== "linux";
const canRunLocal = () => mac() || machine.user_ollama_models != null;

function localOptions() {
  const theirs = machine.user_ollama_models || [];
  const opts = theirs.map((m) => ({ value: `user:${m}`, label: t("ai.local_theirs", { model: m }) }));
  for (const m of OWN_MODELS) {
    if (!mac() && theirs.some((x) => x === m.model || x === `${m.model}:latest`)) continue;
    opts.push({ value: `${mac() ? "own" : "user"}:${m.model}`, label: t(m.key) });
  }
  return opts;
}

function localValue() {
  if (answers.ai === "local" && answers.model) return `${answers.user_ollama ? "user" : "own"}:${answers.model}`;
  const theirs = machine.user_ollama_models || [];
  if (theirs.length) return `user:${theirs.find((m) => /gemma|qwen|llama|mistral/i.test(m)) || theirs[0]}`;
  return `${mac() ? "own" : "user"}:${machine.memory_gb >= 16 ? "gemma4:12b" : "gemma4:e2b"}`;
}

function renderAi() {
  let ai = answers.ai || (machine.claude_signed_in ? "claude" : canRunLocal() ? "local" : "none");
  if (ai === "local" && !canRunLocal()) ai = "none";
  const title = view === "setup" ? t("common.change") : t("ai.step");
  const providerOpts = PROVIDERS.map(([v]) => `<option value="${v}" ${answers.provider === v ? "selected" : ""}>${esc(providerName(v))}</option>`).join("");
  const intel = mac() && machine.arch !== "aarch64" ? `<span class="small muted">${esc(t("ai.intel"))}</span>` : "";
  const keptKey = machine.choices.ai === "cloud" && machine.choices.provider === answers.provider;
  show(`
    <div class="steps">${esc(title)}</div>
    <h1>${esc(t("ai.title"))}</h1>
    <p class="muted">${esc(t("ai.body"))}</p>
    <div role="radiogroup" aria-label="AI">
      <label class="option"><input type="radio" name="ai" value="local" ${ai === "local" ? "checked" : ""} ${canRunLocal() ? "" : "disabled"}>
        <span><b>${esc(t("ai.local"))}</b><span class="muted">${esc(t(canRunLocal() ? "ai.local_body" : "ai.no_ollama"))}</span>
        <span class="sub" data-for="local"><label class="field">${esc(t("ai.model"))}<select id="local-model">${localOptions().map((o) => `<option value="${esc(o.value)}" ${o.value === localValue() ? "selected" : ""}>${esc(o.label)}</option>`).join("")}</select></label>
        <span class="small muted">${esc(t("ai.memory", { gb: machine.memory_gb }))}</span>${intel}</span></span></label>
      <label class="option"><input type="radio" name="ai" value="cloud" ${ai === "cloud" ? "checked" : ""}>
        <span><b>${esc(t("ai.cloud"))}</b><span class="muted">${esc(t("ai.cloud_body"))}</span>
        <span class="sub" data-for="cloud">
          <label class="field">${esc(t("ai.provider"))}<select id="provider">${providerOpts}</select></label>
          <label class="field" id="base-wrap" ${answers.provider === "custom" ? "" : "hidden"}>${esc(t("ai.address"))}<input type="text" id="base-url" placeholder="https://…/v1" value="${esc(answers.base_url)}"></label>
          <label class="field">${esc(t("ai.key"))}<input type="password" id="key" autocomplete="off" placeholder="${esc(t(keptKey ? "ai.key_saved" : "ai.key_paste"))}" value="${esc(key)}"></label>
          <span class="row"><button id="check">${esc(t("ai.check"))}</button><span id="check-result" class="small muted" role="status"></span></span>
          <label class="field">${esc(t("ai.model"))}<span id="model-wrap"></span></label>
        </span></span></label>
      <label class="option"><input type="radio" name="ai" value="claude" ${ai === "claude" ? "checked" : ""}>
        <span><b>${esc(t("ai.claude"))}</b><span class="muted">${esc(t("ai.claude_body"))} ${esc(t(machine.claude_signed_in ? "ai.claude_found" : "ai.claude_missing"))}</span>
        <span class="sub" data-for="claude"><label class="field">${esc(t("ai.model"))}<select id="claude-model">
          <option value="sonnet" ${answers.model !== "haiku" ? "selected" : ""}>${esc(t("ai.sonnet"))}</option>
          <option value="haiku" ${answers.model === "haiku" ? "selected" : ""}>${esc(t("ai.haiku"))}</option>
        </select></label></span></span></label>
      <label class="option"><input type="radio" name="ai" value="none" ${ai === "none" ? "checked" : ""}>
        <span><b>${esc(t("ai.none"))}</b><span class="muted">${esc(t("ai.none_body"))}</span></span></label>
    </div>
    <p id="ai-error" class="note bad" hidden role="alert"></p>
    <div class="actions">
      ${view === "setup" ? "" : `<button class="left" id="back">${esc(t("common.back"))}</button>`}
      <button class="primary" id="next">${esc(t("common.next"))}</button>
    </div>`);
  renderModelField();
  const sync = () => {
    const chosen = app.querySelector("input[name=ai]:checked")?.value;
    app.querySelectorAll(".sub[data-for]").forEach((s) => { s.hidden = s.dataset.for !== chosen; });
  };
  app.querySelectorAll("input[name=ai]").forEach((r) => r.addEventListener("change", sync));
  sync();
  on("#provider", "change", (e) => {
    answers.provider = e.target.value;
    cloudModels = [];
    $("#base-wrap").hidden = answers.provider !== "custom";
    $("#check-result").textContent = "";
    renderModelField();
  });
  on("#key", "input", (e) => { key = e.target.value; });
  on("#check", "click", checkKey);
  on("#back", "click", renderWelcome);
  on("#next", "click", () => { if (readAi()) renderExtras(); });
}

function renderModelField() {
  const wrap = $("#model-wrap");
  if (!wrap) return;
  const current = answers.ai === "cloud" ? answers.model : "";
  if (cloudModels.length) {
    const pick = cloudModels.includes(current) ? current : suggest(cloudModels);
    wrap.innerHTML = `<select id="cloud-model">${cloudModels.map((m) => `<option ${m === pick ? "selected" : ""}>${esc(m)}</option>`).join("")}</select>`;
  } else {
    wrap.innerHTML = `<input type="text" id="cloud-model" placeholder="${esc(t("ai.model_hint"))}" value="${esc(current)}">`;
  }
}

function suggest(models) {
  for (const re of SUGGEST) {
    const hit = models.find((m) => re.test(m.toLowerCase()));
    if (hit) return hit;
  }
  return models[0];
}

async function checkKey() {
  const result = $("#check-result");
  const button = $("#check");
  answers.base_url = $("#base-url")?.value.trim() || "";
  button.disabled = true;
  result.innerHTML = `<span class="spin" aria-hidden="true"></span> ${esc(t("ai.checking"))}`;
  try {
    cloudModels = await invoke("check_key", { provider: answers.provider, baseUrl: answers.base_url, key });
    result.textContent = t("ai.key_works", { count: cloudModels.length });
    renderModelField();
  } catch (err) {
    cloudModels = [];
    result.textContent = String(err);
    renderModelField();
  } finally {
    button.disabled = false;
  }
}

function readAi() {
  const error = $("#ai-error");
  const fail = (msg) => { error.textContent = msg; error.hidden = false; return false; };
  const ai = app.querySelector("input[name=ai]:checked")?.value;
  if (!ai) return fail(t("ai.err_choose"));
  answers.ai = ai;
  if (ai === "local") {
    const [where, ...rest] = $("#local-model").value.split(":");
    answers.user_ollama = where === "user";
    answers.model = rest.join(":");
    answers.base_url = "";
  } else if (ai === "cloud") {
    answers.base_url = answers.provider === "custom" ? $("#base-url").value.trim() : "";
    answers.model = $("#cloud-model").value.trim();
    const kept = machine.choices.ai === "cloud" && machine.choices.provider === answers.provider;
    if (!key.trim() && !kept) return fail(t("ai.err_key"));
    if (answers.provider === "custom" && !answers.base_url) return fail(t("ai.err_address"));
    if (!answers.model) return fail(t("ai.err_model"));
  } else if (ai === "claude") {
    answers.model = $("#claude-model").value;
    answers.base_url = "";
  } else {
    answers.model = "";
    answers.base_url = "";
  }
  return true;
}

// ------------------------------------------------------------------------------------------
function renderExtras() {
  show(`
    <div class="steps">${esc(view === "setup" ? t("common.change") : t("extras.step"))}</div>
    <h1>${esc(t("extras.title"))}</h1>
    <label class="option"><input type="checkbox" id="speech" ${answers.speech ? "checked" : ""}>
      <span><b>${esc(t("extras.speech"))}</b><span class="muted">${esc(t("extras.speech_body"))}</span></span></label>
    <label class="option"><input type="checkbox" id="phone" ${answers.phone ? "checked" : ""}>
      <span><b>${esc(t("extras.phone"))}</b><span class="muted">${esc(t("extras.phone_body"))}</span></span></label>
    <div class="actions">
      <button class="left" id="back">${esc(t("common.back"))}</button>
      <button class="primary" id="next">${esc(t("common.next"))}</button>
    </div>`);
  on("#back", "click", renderAi);
  on("#next", "click", () => {
    answers.speech = $("#speech").checked;
    answers.phone = $("#phone").checked;
    renderSummary();
  });
}

function sizes() {
  const prev = machine.choices;
  const first = !prev.done;
  const rows = [];
  if (first) rows.push([t("summary.core"), answers.speech ? 470 : 320], [t("summary.web"), 50], [t("summary.ocr"), 20]);
  else if (answers.speech && !prev.speech) rows.push([t("summary.speech_dl"), 150]);
  if (answers.ai === "local" && !answers.user_ollama) {
    const m = OWN_MODELS.find((x) => x.model === answers.model);
    const already = prev.ai === "local" && !prev.user_ollama && prev.model === answers.model;
    if (!already) rows.push([answers.model, Math.round((m ? m.size : 5) * 1000)]);
    if (!(prev.ai === "local" && !prev.user_ollama)) rows.push([t("summary.ollama"), 200]);
  } else if (answers.ai === "local") {
    // A model that the Ollama on this computer doesn't have yet is downloaded into it.
    const theirs = machine.user_ollama_models || [];
    const m = OWN_MODELS.find((x) => x.model === answers.model);
    if (m && !theirs.some((x) => x === m.model || x === `${m.model}:latest`)) rows.push([answers.model, Math.round(m.size * 1000)]);
  }
  if (answers.ai === "claude" && prev.ai !== "claude") rows.push([t("summary.claude"), 70]);
  return rows;
}

function aiLabel() {
  if (answers.ai === "local") return t("summary.ai_local", { model: answers.model });
  if (answers.ai === "cloud") return `${providerName(answers.provider)}: ${answers.model}`;
  if (answers.ai === "claude") return `Claude ${answers.model[0].toUpperCase()}${answers.model.slice(1)}`;
  return t("summary.ai_none");
}

function renderSummary() {
  const rows = sizes();
  const total = rows.reduce((s, [, mb]) => s + mb, 0);
  const num = (n, digits) => new Intl.NumberFormat(lang, { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(n);
  const fmt = (mb) => (mb >= 1000 ? `${num(mb / 1000, 1)} GB` : `${num(mb, 0)} MB`);
  show(`
    <div class="steps">${esc(t("summary.step"))}</div>
    <h1>${esc(t(view === "setup" ? "summary.title_change" : "summary.title"))}</h1>
    <ul class="summary">
      <li><span>${esc(t("summary.ai"))}</span><span class="muted">${esc(aiLabel())}</span></li>
      <li><span>${esc(t("summary.speech"))}</span><span class="muted">${esc(t(answers.speech ? "common.on" : "common.off"))}</span></li>
      <li><span>${esc(t("summary.phone"))}</span><span class="muted">${esc(t(answers.phone ? "common.on" : "common.off"))}</span></li>
    </ul>
    <h2>${esc(t("summary.downloads"))}</h2>
    ${rows.length ? `<ul class="summary">${rows.map(([l, mb]) => `<li><span>${esc(l)}</span><span class="muted">${esc(t("summary.about", { size: fmt(mb) }))}</span></li>`).join("")}
      <li><b>${esc(t("summary.total"))}</b><b>${esc(t("summary.about", { size: fmt(total) }))}</b></li></ul>` : `<p class="muted">${esc(t("summary.nothing"))}</p>`}
    <p class="small muted">${esc(t("summary.where"))}</p>
    <div class="actions">
      <button class="left" id="back">${esc(t("common.back"))}</button>
      <button class="primary" id="install">${esc(t(view === "setup" ? "summary.apply" : "summary.install"))}</button>
    </div>`);
  on("#back", "click", renderExtras);
  on("#install", "click", install);
}

// ------------------------------------------------------------------------------------------
const STEPS = ["tools", "python", "packages", "node", "ocr", "ai", "configure"];

async function install() {
  show(`
    <div class="steps">${esc(t("install.step"))}</div>
    <h1>${esc(t("install.title"))}</h1>
    <p class="muted">${esc(t("install.body"))}</p>
    <ol class="progress-list">${STEPS.map((id) => `
      <li id="step-${id}" data-state="wait"><div class="head"><span class="icon" aria-hidden="true">·</span><span>${esc(t(`step.${id}`))}</span></div>
      <div class="detail"></div><div class="bar" hidden><i></i></div></li>`).join("")}</ol>
    <p id="install-error" class="note bad" hidden role="alert"></p>
    <div class="actions" id="install-actions"></div>`);
  unlisten.forEach((u) => u());
  unlisten = [
    await listen("setup-step", ({ payload }) => updateStep(payload)),
    await listen("setup-finished", ({ payload }) => finished(payload)),
  ];
  try {
    await invoke("install", { request: { choices: { ...answers, done: false }, key } });
  } catch (err) {
    finished(String(err));
  }
}

function updateStep({ id, state, detail, progress }) {
  const li = document.getElementById(`step-${id}`);
  if (!li) return;
  li.dataset.state = state;
  li.querySelector(".icon").innerHTML = state === "run" ? '<span class="spin"></span>' : state === "done" ? "✓" : state === "fail" ? "✕" : "·";
  li.querySelector(".detail").textContent = detail || "";
  const bar = li.querySelector(".bar");
  bar.hidden = !(state === "run" && progress != null);
  if (progress != null) bar.firstElementChild.style.width = `${Math.round(progress * 100)}%`;
}

async function finished(error) {
  unlisten.forEach((u) => u());
  unlisten = [];
  if (error) {
    const box = $("#install-error");
    box.textContent = t("install.failed", { error: String(error).trim().replace(/([^.!?。！？])$/u, "$1.") });
    box.hidden = false;
    $("#install-actions").innerHTML = `<button class="left" id="back">${esc(t("common.back"))}</button><button class="primary" id="retry">${esc(t("common.retry"))}</button>`;
    on("#back", "click", renderSummary);
    on("#retry", "click", install);
    return;
  }
  key = "";
  if (view === "setup") {
    $("#install-actions").innerHTML = `<span class="muted">${esc(t("install.restarting"))}</span>`;
    try {
      await invoke("restart");
      await window.__TAURI__.window.getCurrentWindow().close();
    } catch (err) {
      $("#install-actions").innerHTML = `<p class="note bad">${esc(err)}</p>`;
    }
    return;
  }
  startApp();
}

// ------------------------------------------------------------------------------------------
async function startApp() {
  show(`<section class="center"><img src="logo.png" alt="" class="logo"><h1>${esc(t("start.title"))}</h1>
    <p class="muted"><span class="spin" aria-hidden="true"></span> ${esc(t("start.body"))}</p></section>`);
  try {
    const url = await invoke("start");
    location.replace(url);
  } catch (err) {
    show(`<section class="center"><img src="logo.png" alt="" class="logo"><h1>${esc(t("start.failed"))}</h1>
      <p class="note bad">${esc(err)}</p>
      <p><button class="primary" id="retry">${esc(t("common.retry"))}</button> <button id="change">${esc(t("common.change"))}</button></p></section>`);
    on("#retry", "click", startApp);
    on("#change", "click", renderAi);
  }
}

async function renderPhone() {
  const phone = await invoke("phone");
  if (!phone.allowed) {
    show(`<h1>${esc(t("phone.title"))}</h1><p class="muted">${esc(t("phone.off"))}</p>`);
    return;
  }
  if (!phone.url) {
    show(`<h1>${esc(t("phone.title"))}</h1><p class="muted">${esc(t("phone.offline"))}</p>`);
    return;
  }
  show(`<h1>${esc(t("phone.title"))}</h1>
    <p class="muted">${esc(t("phone.scan"))}</p>
    <div class="qr" aria-hidden="true">${phone.qr_svg}</div>
    <p class="url">${esc(phone.url)}</p>
    <p class="small muted">${esc(t("phone.tip"))}</p>`);
}

init().catch((err) => show(`<section class="center"><h1>${esc(t("common.wrong"))}</h1><p class="note bad">${esc(err)}</p></section>`));
