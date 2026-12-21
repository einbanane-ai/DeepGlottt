// DeepGlottt for Mac: the setup questions, the install progress, the phone code.
// The window shows this page until DeepGlottt runs, then the app itself.
"use strict";

const { invoke } = window.__TAURI__.core;
const { listen } = window.__TAURI__.event;
const view = location.hash.slice(1) || "main"; // main | setup | phone
const app = document.getElementById("app");

const SERVER_GUIDE = "https://github.com/einbanane-ai/DeepGlottt#server";
const OWN_MODELS = [
  { model: "gemma4:e2b", label: "Small: Gemma 4 E2B", size: 4.6, note: "4.6 GB download, fine with 8 GB of memory" },
  { model: "gemma4:12b", label: "Better: Gemma 4 12B", size: 8.0, note: "8 GB download, needs 16 GB of memory" },
];
const PROVIDERS = [
  ["openai", "OpenAI"], ["anthropic", "Anthropic"], ["gemini", "Google Gemini"], ["openrouter", "OpenRouter"],
  ["mistral", "Mistral"], ["deepseek", "DeepSeek"], ["xai", "xAI (Grok)"], ["groq", "Groq"],
  ["custom", "Another (OpenAI-compatible)"],
];
// Cheaper, quicker models suit a tutor; the first match in the provider's list is suggested.
const SUGGEST = [/haiku/, /flash(?!.*(image|tts|audio|live))/, /mini(?!.*(tts|audio|transcribe|realtime|search))/, /small/, /chat/];

let machine = null;
let answers = {};
let key = "";
let cloudModels = [];
let unlisten = [];

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const $ = (sel) => app.querySelector(sel);
const on = (sel, event, fn) => { const el = $(sel); if (el) el.addEventListener(event, fn); };

function show(html, focus = "h1") {
  app.innerHTML = html;
  const el = $(focus);
  if (el) { el.setAttribute("tabindex", "-1"); el.focus({ preventScroll: true }); }
}

async function init() {
  machine = await invoke("machine");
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
      <h1>Learn languages on your own Mac</h1>
      <p class="muted">DeepGlottt runs on this computer, and your words and progress stay on it.
      Answer two short questions and it downloads only what you picked.</p>
      <p><button class="primary" id="go">Set up DeepGlottt</button></p>
      <p><button class="link" id="server">I'd rather run it on a home server</button></p>
      <p class="small muted">Version ${esc(machine.version)} · free and open source</p>
    </section>`);
  on("#go", "click", renderAi);
  on("#server", "click", renderServer);
}

function renderServer() {
  show(`
    <div class="steps">Home server</div>
    <h1>Run DeepGlottt on a home server</h1>
    <p class="muted">On a Raspberry Pi or any Linux computer with Docker, one command asks the same questions
    and sets everything up. Every phone and computer at home can then use it.</p>
    <pre>git clone https://github.com/einbanane-ai/DeepGlottt.git
cd DeepGlottt
./deploy/install.sh</pre>
    <div class="actions">
      <button class="left" id="back">Back</button>
      <button class="primary" id="guide">Open the guide</button>
    </div>`);
  on("#back", "click", renderWelcome);
  on("#guide", "click", () => window.__TAURI__.opener.openUrl(SERVER_GUIDE));
}

// ------------------------------------------------------------------------------------------
function localOptions() {
  const theirs = machine.user_ollama_models || [];
  const opts = theirs.map((m) => ({ value: `user:${m}`, label: `${m} (already in Ollama on this Mac)` }));
  for (const m of OWN_MODELS) opts.push({ value: `own:${m.model}`, label: `${m.label} (${m.note})` });
  return opts;
}

function localValue() {
  if (answers.ai === "local" && answers.model) return `${answers.user_ollama ? "user" : "own"}:${answers.model}`;
  const theirs = machine.user_ollama_models || [];
  if (theirs.length) return `user:${theirs.find((m) => /gemma|qwen|llama|mistral/i.test(m)) || theirs[0]}`;
  return `own:${machine.memory_gb >= 16 ? "gemma4:12b" : "gemma4:e2b"}`;
}

function renderAi() {
  const ai = answers.ai || (machine.claude_signed_in ? "claude" : "local");
  const title = view === "setup" ? "Change setup" : "Step 1 of 2";
  const providerOpts = PROVIDERS.map(([v, l]) => `<option value="${v}" ${answers.provider === v ? "selected" : ""}>${esc(l)}</option>`).join("");
  const keptKey = machine.choices.ai === "cloud" && machine.choices.provider === answers.provider;
  show(`
    <div class="steps">${title}</div>
    <h1>Which AI should be your tutor?</h1>
    <p class="muted">It explains words, chats with you, writes readings and checks your sentences. You can change this any time.</p>
    <div role="radiogroup" aria-label="AI">
      <label class="option"><input type="radio" name="ai" value="local" ${ai === "local" ? "checked" : ""}>
        <span><b>On this Mac: private and free</b><span class="muted">A model runs on this computer. Nothing is sent anywhere.</span>
        <span class="sub" data-for="local"><label class="field">Model<select id="local-model">${localOptions().map((o) => `<option value="${esc(o.value)}" ${o.value === localValue() ? "selected" : ""}>${esc(o.label)}</option>`).join("")}</select></label>
        <span class="small muted">This Mac has ${machine.memory_gb} GB of memory.</span></span></span></label>
      <label class="option"><input type="radio" name="ai" value="cloud" ${ai === "cloud" ? "checked" : ""}>
        <span><b>A cloud AI, with your own key</b><span class="muted">OpenAI, Anthropic, Gemini, OpenRouter and others. The provider bills you for what you use; your key stays on this Mac.</span>
        <span class="sub" data-for="cloud">
          <label class="field">Provider<select id="provider">${providerOpts}</select></label>
          <label class="field" id="base-wrap" ${answers.provider === "custom" ? "" : "hidden"}>Address<input type="text" id="base-url" placeholder="https://…/v1" value="${esc(answers.base_url)}"></label>
          <label class="field">Key<input type="password" id="key" autocomplete="off" placeholder="${keptKey ? "Saved: leave empty to keep it" : "Paste your key"}" value="${esc(key)}"></label>
          <span class="row"><button id="check">Check the key</button><span id="check-result" class="small muted" role="status"></span></span>
          <label class="field">Model<span id="model-wrap"></span></label>
        </span></span></label>
      <label class="option"><input type="radio" name="ai" value="claude" ${ai === "claude" ? "checked" : ""}>
        <span><b>Claude, with your Claude subscription</b><span class="muted">Uses the Claude Code sign-in on this Mac. ${machine.claude_signed_in ? "Found a Claude sign-in." : "Install Claude Code and sign in first."}</span>
        <span class="sub" data-for="claude"><label class="field">Model<select id="claude-model">
          <option value="sonnet" ${answers.model !== "haiku" ? "selected" : ""}>Sonnet: the most accurate</option>
          <option value="haiku" ${answers.model === "haiku" ? "selected" : ""}>Haiku: faster, uses less of your plan</option>
        </select></label></span></span></label>
      <label class="option"><input type="radio" name="ai" value="none" ${ai === "none" ? "checked" : ""}>
        <span><b>No AI for now</b><span class="muted">Reviews, words, forms, listening, your own material and progress all work. The tutor tools stay off until you add an AI.</span></span></label>
    </div>
    <p id="ai-error" class="note bad" hidden role="alert"></p>
    <div class="actions">
      ${view === "setup" ? "" : '<button class="left" id="back">Back</button>'}
      <button class="primary" id="next">Next</button>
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
    wrap.innerHTML = `<input type="text" id="cloud-model" placeholder="Check the key to see the models, or type one" value="${esc(current)}">`;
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
  result.innerHTML = '<span class="spin" aria-hidden="true"></span> Checking…';
  try {
    cloudModels = await invoke("check_key", { provider: answers.provider, baseUrl: answers.base_url, key });
    result.textContent = `The key works: ${cloudModels.length} models.`;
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
  if (!ai) return fail("Choose one.");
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
    if (!key.trim() && !kept) return fail("Paste your key.");
    if (answers.provider === "custom" && !answers.base_url) return fail("Enter the provider's address.");
    if (!answers.model) return fail("Choose a model: check the key, or type the model's name.");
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
    <div class="steps">${view === "setup" ? "Change setup" : "Step 2 of 2"}</div>
    <h1>Anything else?</h1>
    <label class="option"><input type="checkbox" id="speech" ${answers.speech ? "checked" : ""}>
      <span><b>Check my pronunciation</b><span class="muted">Speech recognition on this Mac listens when you read aloud or shadow, and marks the words it heard. About 150 MB more.</span></span></label>
    <label class="option"><input type="checkbox" id="phone" ${answers.phone ? "checked" : ""}>
      <span><b>Use it on my phone too</b><span class="muted">Scan a code with a phone on the same Wi-Fi while DeepGlottt is open here. Anyone on that Wi-Fi could open it, so leave this off on shared networks.</span></span></label>
    <div class="actions">
      <button class="left" id="back">Back</button>
      <button class="primary" id="next">Next</button>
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
  if (first) rows.push(["DeepGlottt and Python", answers.speech ? 470 : 320], ["Web interface runtime", 50], ["Reading scanned textbooks", 20]);
  else if (answers.speech && !prev.speech) rows.push(["Speech recognition", 150]);
  if (answers.ai === "local" && !answers.user_ollama) {
    const m = OWN_MODELS.find((x) => x.model === answers.model);
    const already = prev.ai === "local" && !prev.user_ollama && prev.model === answers.model;
    if (!already) rows.push([`${m ? m.label : answers.model}`, Math.round((m ? m.size : 5) * 1000)]);
    if (!(prev.ai === "local" && !prev.user_ollama)) rows.push(["Ollama, to run it", 200]);
  }
  if (answers.ai === "claude" && prev.ai !== "claude") rows.push(["Claude connector", 70]);
  return rows;
}

function aiLabel() {
  if (answers.ai === "local") return `${answers.model}, on this Mac`;
  if (answers.ai === "cloud") return `${PROVIDERS.find(([v]) => v === answers.provider)?.[1]}: ${answers.model}`;
  if (answers.ai === "claude") return `Claude ${answers.model[0].toUpperCase()}${answers.model.slice(1)}`;
  return "None for now";
}

function renderSummary() {
  const rows = sizes();
  const total = rows.reduce((s, [, mb]) => s + mb, 0);
  const fmt = (mb) => (mb >= 1000 ? `${(mb / 1000).toFixed(1)} GB` : `${mb} MB`);
  show(`
    <div class="steps">Ready</div>
    <h1>${view === "setup" ? "Apply these changes?" : "Ready to set up"}</h1>
    <ul class="summary">
      <li><span>AI tutor</span><span class="muted">${esc(aiLabel())}</span></li>
      <li><span>Pronunciation checks</span><span class="muted">${answers.speech ? "On" : "Off"}</span></li>
      <li><span>Phone on this Wi-Fi</span><span class="muted">${answers.phone ? "On" : "Off"}</span></li>
    </ul>
    <h2>Downloads</h2>
    ${rows.length ? `<ul class="summary">${rows.map(([l, mb]) => `<li><span>${esc(l)}</span><span class="muted">about ${fmt(mb)}</span></li>`).join("")}
      <li><b>Total</b><b>about ${fmt(total)}</b></li></ul>` : '<p class="muted">Nothing new to download.</p>'}
    <p class="small muted">Everything goes into your Library › Application Support › DeepGlottt folder.</p>
    <div class="actions">
      <button class="left" id="back">Back</button>
      <button class="primary" id="install">${view === "setup" ? "Apply" : "Install"}</button>
    </div>`);
  on("#back", "click", renderExtras);
  on("#install", "click", install);
}

// ------------------------------------------------------------------------------------------
const STEPS = [
  ["tools", "Installer"],
  ["python", "Python"],
  ["packages", "DeepGlottt's packages"],
  ["node", "Web interface runtime"],
  ["ocr", "Reading scanned textbooks"],
  ["ai", "AI tutor"],
  ["configure", "Your choices"],
];

async function install() {
  show(`
    <div class="steps">Setting up</div>
    <h1>Setting up DeepGlottt</h1>
    <p class="muted">This takes a few minutes, longer for a local AI. You can leave it running.</p>
    <ol class="progress-list">${STEPS.map(([id, label]) => `
      <li id="step-${id}" data-state="wait"><div class="head"><span class="icon" aria-hidden="true">·</span><span>${esc(label)}</span></div>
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
    box.textContent = `${String(error).replace(/[.\s]*$/, ".")} Details are in the setup log (Setup › Show logs).`;
    box.hidden = false;
    $("#install-actions").innerHTML = '<button class="left" id="back">Back</button><button class="primary" id="retry">Try again</button>';
    on("#back", "click", renderSummary);
    on("#retry", "click", install);
    return;
  }
  key = "";
  if (view === "setup") {
    $("#install-actions").innerHTML = '<span class="muted">Restarting DeepGlottt…</span>';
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
  show(`<section class="center"><img src="logo.png" alt="" class="logo"><h1>Starting DeepGlottt…</h1>
    <p class="muted"><span class="spin" aria-hidden="true"></span> The first start takes a little longer.</p></section>`);
  try {
    const url = await invoke("start");
    location.replace(url);
  } catch (err) {
    show(`<section class="center"><img src="logo.png" alt="" class="logo"><h1>DeepGlottt didn't start</h1>
      <p class="note bad">${esc(err)}</p>
      <p><button class="primary" id="retry">Try again</button> <button id="change">Change setup</button></p></section>`);
    on("#retry", "click", startApp);
    on("#change", "click", renderAi);
  }
}

async function renderPhone() {
  const phone = await invoke("phone");
  if (!phone.allowed) {
    show(`<h1>Use DeepGlottt on your phone</h1>
      <p class="muted">Phone access is off. Turn on “Use it on my phone too” under Setup › Change setup…, then come back here.</p>`);
    return;
  }
  if (!phone.url) {
    show(`<h1>Use DeepGlottt on your phone</h1><p class="muted">This Mac isn't on a network right now. Connect to Wi-Fi and open this again.</p>`);
    return;
  }
  show(`<h1>Use DeepGlottt on your phone</h1>
    <p class="muted">Scan this with your phone's camera. The phone must be on the same Wi-Fi, and DeepGlottt must be open on this Mac.</p>
    <div class="qr" aria-hidden="true">${phone.qr_svg}</div>
    <p class="url">${esc(phone.url)}</p>
    <p class="small muted">Tip: add it to your Home Screen for an app icon. Browsers allow the microphone only on secure addresses, so pronunciation checks work here on the Mac, not over Wi-Fi.</p>`);
}

init().catch((err) => show(`<section class="center"><h1>Something went wrong</h1><p class="note bad">${esc(err)}</p></section>`));
