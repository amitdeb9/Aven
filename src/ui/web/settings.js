/* Settings window: sidebar pages (General, AI Brain, Reminders, OpenJarvis, Commands, Logs, About) and first-launch onboarding. */
(function () {
  const { $, $$, esc, toast, on, ready } = window.Aven;

  let api = null;
  let boot = null;
  let brain = null;
  let engineState = "off";
  let page = "general";
  let obStep = 1;
  let obChoice = null;
  let heardSomething = false;
  let permTimer = null;
  let logTimer = null;
  let lastLogId = 0;
  let commands = [];
  let orbTest = null;

  // ── Helpers ──
  function confirmBox(text, okLabel = "Download anyway") {
    return new Promise((resolve) => {
      $("#modal-text").textContent = text;
      $("#modal-ok").textContent = okLabel;
      $("#modal").classList.remove("hidden");
      const done = (v) => { $("#modal").classList.add("hidden"); resolve(v); };
      $("#modal-ok").onclick = () => done(true);
      $("#modal-cancel").onclick = () => done(false);
    });
  }

  function progressText(d) {
    if (d.state === "verifying") return "Checking the download…";
    const pct = `${Math.floor(d.percent)}%`;
    if (d.state === "paused") return `Paused at ${pct}`;
    const speed = d.speed_mb_s ? ` · ${d.speed_mb_s} MB/s` : "";
    const eta = d.eta_seconds ? ` · ${d.eta_seconds > 90 ? Math.round(d.eta_seconds / 60) + " min" : d.eta_seconds + " s"} left` : "";
    return `${pct}${speed}${eta}`;
  }

  function setSideStatus() {
    const el = $("#side-status");
    const dot = $(".dot", el);
    let text = "Starting…", cls = "idle";
    if (engineState === "error") { text = "Needs attention"; cls = "error"; }
    else if (engineState === "ready" && brain) {
      text = brain.pill;
      cls = brain.pill === "Basic mode" ? "warn" : "ready";
    } else if (engineState === "downloading") text = "Setting up…";
    dot.className = `dot ${cls}`;
    $("span", el).textContent = text;
  }

  // ── Pages ──
  function showPage(name) {
    if (!$(`.page[data-page="${name}"]`)) name = "general";
    page = name;
    $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.page === name));
    $$(".page").forEach((p) => p.classList.toggle("hidden", p.dataset.page !== name));
    clearInterval(logTimer);
    if (name === "general") renderGeneral();
    if (name === "brain") { refreshBrain(); scanLocal(false); }
    if (name === "commands") renderCommands();
    if (name === "reminders") renderReminders();
    if (name === "openjarvis") renderOpenJarvis();
    if (name === "voice") renderVoice();
    if (name === "logs") { refreshLogs(); logTimer = setInterval(refreshLogs, 1000); }
    if (name === "about") $("#about-version").textContent = `Version ${boot.version} · ${boot.hardware.label}`;
  }

  $$(".nav-item").forEach((b) => (b.onclick = () => showPage(b.dataset.page)));

  // ── General ──
  async function renderGeneral() {
    const s = await api.get_settings();
    $("#set-wake").checked = !!s.wake_word_enabled;
    $("#set-convo").checked = s.conversation_mode !== false;
    $("#set-login").checked = !!s.launch_at_login;
    $("#set-voice").value = s.tts_voice;
    $("#set-unload").value = String(s.auto_unload_minutes);
    $("#set-stt").value = s.stt_engine || "whisper";
    showSttHint();
    $("#set-sens").value = s.mic_sensitivity || "normal";
    const perms = await api.get_permissions();
    const off = Object.entries(perms).filter(([, v]) => v !== "granted").map(([k]) => ({
      microphone: "Microphone", accessibility: "Mac Control", automation: "App Automation" }[k]));
    $("#perm-summary").textContent = off.length ? `Not allowed yet: ${off.join(", ")}` : "All allowed ✓";
  }
  $("#set-wake").onchange = (e) => {
    api.save_settings({ wake_word_enabled: e.target.checked });
    toast(e.target.checked ? "Aven listens for “Hey Aven” again" : "“Hey Aven” is off — Aven only listens after you press ⌥ Space", 5000);
  };
  $("#set-convo").onchange = (e) => {
    api.save_settings({ conversation_mode: e.target.checked });
    toast(e.target.checked ? "Say “Hey Aven” once — Aven keeps listening for your next commands" : "Aven needs “Hey Aven” before every command", 5000);
  };
  $("#set-login").onchange = (e) => api.save_settings({ launch_at_login: e.target.checked });
  $("#set-voice").onchange = (e) => api.save_settings({ tts_voice: e.target.value });
  $("#set-unload").onchange = (e) => api.save_settings({ auto_unload_minutes: +e.target.value });
  $("#set-sens").onchange = (e) => {
    api.save_settings({ mic_sensitivity: e.target.value });
    toast({ high: "Aven will hear quieter voices", normal: "Normal sensitivity", low: "Aven will only react to you, close to the Mac" }[e.target.value]);
  };
  const STT_INFO = {
    whisper: ["🔒 Offline · ~0.5 s per command · 140 MB one-time download", "Using Whisper Base (offline)"],
    whisper_tiny: ["🔒 Offline · fastest · 75 MB one-time download", "Using Whisper Tiny (offline)"],
    whisper_small: ["🔒 Offline · 2–4 s per command · 480 MB one-time download", "Using Whisper Small (offline)"],
    google: ["🌐 Online · ~1 s per command · switches to offline Whisper without internet", "Using Google (online)"],
    apple: ["🇮🇳 Apple's recognizer for Indian English · Whisper takes over if it can't answer", "Using Apple Speech (Indian English)"],
  };
  async function showSttHint() {
    const value = $("#set-stt").value;
    $("#stt-hint").textContent = (STT_INFO[value] || STT_INFO.whisper)[0];
    if (value !== "apple") return;
    const a = await api.apple_speech_status();
    let text;
    if (!a.installed) text = "⚠️ Apple Speech isn't available in this build — Whisper is used instead";
    else if (a.status === "denied" || a.status === "restricted") text = "⚠️ Speech Recognition is turned off for Aven — allow it in System Settings → Privacy & Security → Speech Recognition";
    else if (a.status === "not_determined") text = "Allow Speech Recognition when macOS asks — until then Whisper is used";
    else if (a.on_device) text = "🔒 Indian English · on this Mac, private, works without internet";
    else text = "🌐 Indian English · Apple's servers for now. For offline: System Settings → Keyboard → Dictation → add English (India)";
    $("#stt-hint").innerHTML = esc(text) + (a.on_device || a.status !== "authorized" ? "" : ' <a href="#" id="dictation-settings" class="link">Open</a>');
    const link = $("#dictation-settings");
    if (link) link.onclick = (ev) => { ev.preventDefault(); api.open_dictation_settings(); };
  }
  on("apple_speech", () => { if ($("#set-stt").value === "apple") showSttHint(); });
  $("#set-stt").onchange = (e) => {
    api.save_settings({ stt_engine: e.target.value });
    showSttHint();
    toast((STT_INFO[e.target.value] || STT_INFO.whisper)[1]);
  };
  $("#btn-perms").onclick = () => fixPermissions();

  // ── AI Brain ──
  async function refreshBrain() { brain = await api.brain_status(); renderBrain(); setSideStatus(); }

  $("#set-routing").onchange = async (e) => {
    const mode = e.target.value;
    if (mode !== "cloud_only" && !(brain && (brain.active_model || (brain.custom || []).some((p) => p.local)))) {
      toast("Download an offline brain or pick a local AI app first, then choose this.");
      e.target.value = brain.routing_mode;
      return;
    }
    await api.save_settings({ routing_mode: mode });
  };

  function modelCard(m) {
    const d = m.download;
    const active = brain.active_model === m.id;
    const badges = [
      m.recommended ? `<span class="badge rec">Recommended for your Mac</span>` : "",
      active ? `<span class="badge active">In use</span>` : "",
      !m.fits ? `<span class="badge heavy">Needs ${m.min_ram_gb} GB</span>` : "",
    ].join(" ");
    let body;
    if (d.state === "downloading" || d.state === "verifying") {
      body = `<div class="bar"><i style="width:${d.percent}%"></i></div><p class="bar-text">${progressText(d)}</p>
        <div class="model-actions"><button class="btn" data-act="pause">Pause</button></div>`;
    } else if (d.state === "paused") {
      body = `<div class="bar"><i style="width:${d.percent}%"></i></div><p class="bar-text">${progressText(d)}</p>
        <div class="model-actions"><button class="btn primary" data-act="download">Resume</button>
        <button class="btn ghost danger" data-act="delete">Delete</button></div>`;
    } else if (d.state === "done") {
      body = `<div class="model-actions">${active ? "" : `<button class="btn primary" data-act="use">Use this brain</button>`}
        <button class="btn" data-act="info">Details${active && brain.sharing ? " · 🌐 Shared" : ""}</button>
        <button class="btn ghost danger" data-act="delete">Delete</button></div>`;
    } else {
      body = `${d.state === "error" ? `<p class="err">${esc(d.error)}</p>` : ""}
        <div class="model-actions"><button class="btn" data-act="download">${d.state === "error" ? "Try again" : `Download · ${m.size_gb} GB`}</button></div>`;
    }
    return `<div class="model card" data-model="${esc(m.id)}">
      <div class="model-head"><b>${esc(m.name)}</b><span>${badges}</span></div>
      <p class="model-meta">${m.size_gb} GB · runs fully on your Mac</p>${body}</div>`;
  }

  // ── Offline brain details + share with other devices ──
  let infoModel = null;
  const copyField = (label, value) => `<label class="small">${label}</label>
    <div class="copy-field"><code>${esc(value)}</code><button class="btn ghost" data-copy="${esc(value)}">Copy</button></div>`;

  function renderModelInfo(m) {
    infoModel = m;
    $("#info-title").textContent = m.name;
    $("#info-sub").textContent = m.active ? (m.running ? "In use · loaded in memory now" : "In use · loads when needed") : "Downloaded";
    const rows = [
      ["Model ID", m.id], ["Tier", m.tier], ["Download size", `${m.size_gb} GB`],
      ["Quantization", m.quantization || "—"], ["Context window", `${m.context.toLocaleString()} tokens`],
      ["Needs", `${m.min_ram_gb} GB memory`], ["Runs on", `${m.engine} · ${m.gpu}`],
      ["Status", m.running ? `Running on port ${m.port}` : "Not loaded"],
      ["Downloaded", m.downloaded_at || "—"], ["File", m.path],
      ["Source", m.source], ["SHA-256", m.sha256],
    ];
    $("#info-list").innerHTML = rows.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("");

    let share;
    if (!m.active) {
      share = `<p class="muted small">To use this brain from other devices, click “Use this brain” first.</p>`;
    } else {
      share = `<div class="row"><span><b>Use on other devices</b><small>Phones, laptops and apps on the same Wi-Fi can chat with this brain. Keeps it loaded in memory.</small></span>
        <label class="switch"><input type="checkbox" id="info-share-on" ${m.sharing ? "checked" : ""}><i></i></label></div>`;
      if (m.sharing) {
        const url = m.lan_url || m.bonjour_url;
        share += (m.lan_url ? copyField("Server URL (same Wi-Fi)", m.lan_url) : `<p class="err">Not connected to a network — connect to Wi-Fi to share.</p>`)
          + (m.bonjour_url ? copyField("Or by name (if the IP changes)", m.bonjour_url) : "")
          + copyField("API key", m.api_key) + copyField("Model", m.model_name)
          + `<label class="small">Works in any OpenAI-compatible app (Open WebUI, Chatbox, Continue, LM Studio clients…). Test from another computer:</label>
          <pre>curl ${esc(url)}/chat/completions \\
  -H "Authorization: Bearer ${esc(m.api_key)}" \\
  -H "Content-Type: application/json" \\
  -d '{"model":"${esc(m.model_name)}","messages":[{"role":"user","content":"Hello"}]}'</pre>
          <div class="model-actions"><button class="btn ghost" id="info-newkey">New key</button></div>
          <p class="muted small">If macOS asks whether “llama-server” may accept incoming connections, click Allow. Your Mac must stay awake.</p>`;
      }
    }
    $("#info-share").innerHTML = share;
    $$("#info-modal [data-copy]").forEach((b) => (b.onclick = () => { api.copy_text(b.dataset.copy); toast("Copied"); }));
    const sw = $("#info-share-on");
    if (sw) sw.onchange = async (e) => {
      const r = await api.set_local_sharing(e.target.checked);
      if (r.ok === false) { toast(r.error); e.target.checked = false; return; }
      renderModelInfo(r);
      toast(e.target.checked ? "Shared on your network" : "Sharing off — only this Mac can use it");
      refreshBrain();
    };
    const nk = $("#info-newkey");
    if (nk) nk.onclick = async () => {
      if (await confirmBox("Make a new key? Devices using the old key will stop working.", "New key")) {
        renderModelInfo(await api.new_share_key()); toast("New key made");
      }
    };
  }

  async function showModelInfo(id) {
    const m = await api.model_info(id);
    if (m.ok === false) { toast(m.error); return; }
    renderModelInfo(m);
    $("#info-modal").classList.remove("hidden");
  }
  $("#info-close").onclick = () => $("#info-modal").classList.add("hidden");
  $("#info-reveal").onclick = () => infoModel && api.reveal_model(infoModel.id);

  function renderBrain() {
    if (!brain) return;
    $("#hw-pill").textContent = `Detected: ${boot.hardware.label}`;
    $("#set-routing").value = brain.routing_mode;
    $("#model-list").innerHTML = brain.catalog.tiers.map((t) => `
      <div class="tier"><h3>${esc(t.title)}</h3><small>${esc(t.subtitle)}</small></div>
      <div class="model-grid">${t.models.map(modelCard).join("")}</div>`).join("");
    $$("#model-list .model").forEach((card) => {
      const id = card.dataset.model;
      $$("[data-act]", card).forEach((b) => {
        b.onclick = async () => {
          const act = b.dataset.act;
          if (act === "download") startDownload(id);
          if (act === "pause") api.pause_download(id);
          if (act === "info") showModelInfo(id);
          if (act === "use") { const r = await api.use_model(id); if (r.brain) { brain = r.brain; renderBrain(); setSideStatus(); } }
          if (act === "delete" && await confirmBox("Delete this brain? You can download it again later.", "Delete")) {
            brain = await api.delete_model(id); renderBrain(); setSideStatus();
          }
        };
      });
    });
    $("#key-list").innerHTML = boot.providers.map((p) => `
      <div class="row key-row" data-provider="${esc(p.id)}">
        <span><b>${esc(p.label)}</b><small>${brain.keys[p.id] ? `<span class="key-set">✓ Connected</span>` : `<a href="#" class="link" data-url="${esc(p.url)}">Get a free key →</a>`}</small></span>
        <span class="key-input"><input type="password" placeholder="${brain.keys[p.id] ? "Replace key" : "Paste API key"}" autocomplete="off"><button class="btn" data-save>Save</button>${brain.keys[p.id] ? `<button class="btn ghost" data-test="${p.id === "gemini" ? "google" : esc(p.id)}">Test</button>` : ""}</span>
      </div>`).join("");
    $$("#key-list [data-provider]").forEach((row) => {
      $("[data-save]", row).onclick = async () => {
        const input = $("input", row);
        const res = await api.set_api_key(row.dataset.provider, input.value);
        brain = res.brain; renderBrain(); setSideStatus();
        toast(input.value.trim() ? "Key saved" : "Key removed");
      };
      const link = $("a", row);
      if (link) link.onclick = (ev) => { ev.preventDefault(); api.open_url(link.dataset.url); };
    });
    $("#or-model").value = brain.openrouter_model || "";
    $("#custom-list").innerHTML = (brain.custom || []).length ? brain.custom.map((p) => `
      <div class="row" data-custom="${esc(p.id)}">
        <span><b>${esc(p.name)}</b><small>${esc(p.model)} · ${esc(p.base_url)}${p.local ? " · runs locally" : p.has_key ? "" : " · no key"}</small></span>
        <span class="row-btns"><button class="btn ghost" data-test="${esc(p.id)}">Test</button><button class="btn ghost danger" data-remove>Remove</button></span>
      </div>`).join("") : `<p class="empty-row" style="border:0">Add any OpenAI-compatible service — OpenAI, Groq, DeepSeek, Mistral, Ollama, LM Studio…</p>`;
    $$("#custom-list [data-custom]").forEach((row) => {
      $("[data-remove]", row).onclick = async () => {
        if (await confirmBox("Remove this AI provider and its key?", "Remove")) { brain = await api.delete_custom_provider(row.dataset.custom); renderBrain(); setSideStatus(); }
      };
    });
    $$("[data-test]").forEach((b) => (b.onclick = async () => {
      b.disabled = true; b.textContent = "Testing…";
      const r = await api.test_provider(b.dataset.test);
      b.disabled = false; b.textContent = "Test";
      toast(r.ok ? `✓ Works — replied “${r.reply}”` : `✗ ${r.error}`, 5000);
    }));
  }

  $("#or-model-save").onclick = async () => {
    await api.save_settings({ openrouter_model: $("#or-model").value });
    toast($("#or-model").value.trim() ? "OpenRouter model saved" : "Using the default OpenRouter model");
  };

  // ── Local AI apps (Ollama, LM Studio) ──
  let localServers = [];
  function renderLocal() {
    $("#local-list").innerHTML = localServers.map((s, i) => {
      const used = s.models.find((m) => m.in_use);
      if (!s.running) return `<div class="row"><span><b>${esc(s.app)}</b><small>Not running on this Mac${s.get_url ? "" : " — check the address and that it accepts network connections"}</small></span>
        ${s.get_url ? `<button class="btn ghost" data-url="${esc(s.get_url)}">Get ${esc(s.app)}</button>` : ""}</div>`;
      if (!s.models.length) return `<div class="row"><span><b>${esc(s.app)}</b><small>Running, but it has no models yet${s.app === "Ollama" ? " — in Terminal: ollama pull llama3.2" : " — load a model in the app"}</small></span></div>`;
      return `<div class="row" data-server="${i}"><span><b>${esc(s.app)} ${used ? `<span class="badge active">In use</span>` : ""}</b><small>${s.models.length} model${s.models.length > 1 ? "s" : ""} found · ${esc(s.base_url)}</small></span>
        <span class="key-input"><select>${s.models.map((m) => `<option value="${esc(m.id)}" ${m.in_use ? "selected" : ""}>${esc(m.id)}${m.detail ? ` — ${esc(m.detail)}` : ""}</option>`).join("")}</select>
        <button class="btn primary" data-use>Use</button></span></div>`;
    }).join("");
    $$("#local-list [data-url]").forEach((b) => (b.onclick = () => api.open_url(b.dataset.url)));
    $$("#local-list [data-server]").forEach((row) => {
      $("[data-use]", row).onclick = async () => {
        const s = localServers[+row.dataset.server];
        const r = await api.use_local_ai(s.app, s.base_url, $("select", row).value);
        if (!r.ok) { toast(r.error); return; }
        brain = r.brain; renderBrain(); setSideStatus(); scanLocal(false);
        toast(`Aven now thinks with ${s.app} · ${$("select", row).value}`);
      };
    });
  }
  async function scanLocal(announce) {
    const found = (await api.scan_local_ai("")).servers;
    localServers = found.concat(localServers.filter((s) => !s.get_url && !found.some((f) => f.base_url === s.base_url)));
    renderLocal();
    if (announce) toast(found.some((s) => s.running) ? "Found a local AI app" : "No local AI app is running");
  }
  $("#local-scan").onclick = () => scanLocal(true);
  $("#local-url-scan").onclick = async () => {
    const url = $("#local-url").value.trim();
    if (!url) return;
    const s = (await api.scan_local_ai(url)).servers[0];
    localServers = localServers.filter((x) => x.base_url !== s.base_url).concat([s]);
    renderLocal();
    toast(s.running ? `Found ${s.models.length} model${s.models.length === 1 ? "" : "s"}` : "Nothing answered at that address", 4000);
  };

  // ── Custom AI providers ──
  const PRESETS = [
    { name: "OpenAI", url: "https://api.openai.com/v1", model: "gpt-4o-mini" },
    { name: "Groq", url: "https://api.groq.com/openai/v1", model: "llama-3.3-70b-versatile" },
    { name: "DeepSeek", url: "https://api.deepseek.com/v1", model: "deepseek-chat" },
    { name: "Mistral", url: "https://api.mistral.ai/v1", model: "mistral-small-latest" },
    { name: "Together", url: "https://api.together.xyz/v1", model: "meta-llama/Llama-3.3-70B-Instruct-Turbo" },
    { name: "Ollama", url: "http://localhost:11434/v1", model: "llama3.2" },
    { name: "LM Studio", url: "http://localhost:1234/v1", model: "local-model" },
  ];
  $("#custom-presets").innerHTML = PRESETS.map((p, i) => `<button class="chip" data-preset="${i}">${esc(p.name)}</button>`).join("");
  $$("[data-preset]").forEach((c) => (c.onclick = () => {
    const p = PRESETS[+c.dataset.preset];
    $("#cp-name").value = p.name; $("#cp-url").value = p.url; $("#cp-model").value = p.model; $("#cp-key").focus();
  }));
  $("#custom-add").onclick = () => {
    for (const id of ["cp-name", "cp-url", "cp-model", "cp-key"]) $(`#${id}`).value = "";
    $("#cp-error").classList.add("hidden");
    $("#custom-modal").classList.remove("hidden");
    $("#cp-name").focus();
  };
  $("#cp-cancel").onclick = () => $("#custom-modal").classList.add("hidden");
  $("#cp-save").onclick = async () => {
    const r = await api.add_custom_provider($("#cp-name").value, $("#cp-url").value, $("#cp-model").value, $("#cp-key").value);
    if (!r.ok) { $("#cp-error").textContent = r.error; $("#cp-error").classList.remove("hidden"); return; }
    $("#custom-modal").classList.add("hidden");
    brain = r.brain; renderBrain(); setSideStatus();
    toast("Added — use Test to check it works");
  };

  async function startDownload(id) {
    let res = await api.download_model(id, false);
    if (res.confirm) {
      if (!(await confirmBox(res.confirm))) return;
      res = await api.download_model(id, true);
    }
    if (!res.ok && res.error) toast(res.error);
  }

  on("download", (d) => {
    if (!brain) return;
    for (const t of brain.catalog.tiers) for (const m of t.models) if (m.id === d.model_id) m.download = d;
    if (d.state === "done") toast("Offline brain downloaded and checked ✓");
    if (d.state === "error") toast(d.error, 5000);
    if (page === "brain") {
      const card = $(`#model-list [data-model="${d.model_id}"]`);
      const bar = card && $(".bar i", card);
      if (bar && d.state === "downloading") {
        bar.style.width = `${d.percent}%`;
        $(".bar-text", card).textContent = progressText(d);
      } else renderBrain();
    }
    if (obStep === 2 && !$("#onboarding").classList.contains("hidden")) renderObModel();
  });
  on("brain", (e) => { brain = e.brain; if (page === "brain") renderBrain(); setSideStatus(); });

  // ── Reminders ──
  const MINUTE_CHOICES = [5, 10, 15, 20, 25, 30, 45, 60, 90, 120, 180];
  const minuteLabel = (key, m) => key === "idle_minutes"
    ? `after ${m} min`
    : (m < 60 || m % 60 ? `every ${m} min` : m === 60 ? "every hour" : `every ${m / 60} hours`);

  // 12-hour time picker built from selects (clearer than the native time field)
  function buildPicker(el, hhmm) {
    const [h24, m] = (hhmm || "09:00").split(":").map(Number);
    const h12 = h24 % 12 || 12;
    el.innerHTML = `<select class="tp-h">${Array.from({ length: 12 }, (_, i) => i + 1).map((h) => `<option ${h === h12 ? "selected" : ""}>${h}</option>`).join("")}</select>
      <span class="colon">:</span>
      <select class="tp-m">${Array.from({ length: 60 }, (_, i) => i).map((x) => `<option value="${x}" ${x === m ? "selected" : ""}>${String(x).padStart(2, "0")}</option>`).join("")}</select>
      <select class="tp-ap"><option ${h24 < 12 ? "selected" : ""}>AM</option><option ${h24 >= 12 ? "selected" : ""}>PM</option></select>`;
  }
  function readPicker(el) {
    let h = +$(".tp-h", el).value % 12;
    if ($(".tp-ap", el).value === "PM") h += 12;
    return `${String(h).padStart(2, "0")}:${String(+$(".tp-m", el).value).padStart(2, "0")}`;
  }
  const prettyTime = (hhmm) => { const [h, m] = hhmm.split(":").map(Number); return `${h % 12 || 12}:${String(m).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`; };

  function askTime(title, hhmm) {
    return new Promise((resolve) => {
      $("#time-title").textContent = title;
      const picker = $('[data-picker="modal"]');
      buildPicker(picker, hhmm);
      $("#time-modal").classList.remove("hidden");
      const done = (v) => { $("#time-modal").classList.add("hidden"); resolve(v); };
      $("#time-ok").onclick = () => done(readPicker(picker));
      $("#time-cancel").onclick = () => done(null);
    });
  }
  function askMinutes(title, current) {
    return new Promise((resolve) => {
      $("#mins-title").textContent = title;
      $("#mins-value").value = current;
      $("#mins-modal").classList.remove("hidden");
      $("#mins-value").focus();
      const done = (v) => { $("#mins-modal").classList.add("hidden"); resolve(v); };
      $("#mins-ok").onclick = () => { const v = Math.round(+$("#mins-value").value); done(v >= 1 && v <= 600 ? v : null); };
      $("#mins-cancel").onclick = () => done(null);
    });
  }

  function fillMinuteSelect(sel, cur) {
    const key = sel.dataset.min;
    const opts = MINUTE_CHOICES.includes(cur) ? MINUTE_CHOICES : [...MINUTE_CHOICES, cur].sort((a, b) => a - b);
    sel.innerHTML = opts.map((m) => `<option value="${m}">${minuteLabel(key, m)}</option>`).join("") + `<option value="custom">Custom…</option>`;
    sel.value = String(cur);
    sel.dataset.cur = String(cur);
  }

  let newsTime = "09:00";
  async function renderReminders() {
    const s = await api.get_settings();
    $$("[data-sw]").forEach((el) => (el.checked = !!s[el.dataset.sw]));
    $$("[data-min]").forEach((sel) => fillMinuteSelect(sel, +s[sel.dataset.min]));
    newsTime = s.news_time || "09:00";
    $("#news-time-label").textContent = prettyTime(newsTime);
    $("#news-topics").value = s.news_topics || "";
    renderReminderList(await api.list_reminders());
  }

  function whenText(r) {
    const t = new Date(r.next_run * 1000);
    const mins = Math.round((t - Date.now()) / 60000);
    const clock = t.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    if (mins <= 0) return "now";
    if (mins < 60) return `in ${mins} min · ${clock}`;
    return t.toDateString() === new Date().toDateString() ? `today at ${clock}` : `${t.toLocaleDateString([], { weekday: "short" })} at ${clock}`;
  }

  function renderReminderList(res) {
    const list = $("#rem-list");
    if (!res.ready) { list.innerHTML = `<p class="empty-row" style="border:0">Aven is still starting…</p>`; return; }
    list.innerHTML = res.items.length ? res.items.map((r) => `
      <div class="row rem-item" data-id="${esc(r.id)}">
        <span><b>${esc(r.message)}</b><small class="when">${whenText(r)}</small></span>
        <button class="btn ghost danger" data-del>Delete</button>
      </div>`).join("") : `<p class="empty-row" style="border:0">No reminders yet — click “+ Add reminder”, or say “Hey Aven, remind me in 20 minutes to stretch”.</p>`;
    $$("#rem-list [data-id]").forEach((row) => ($("[data-del]", row).onclick = async () => renderReminderList(await api.delete_reminder(row.dataset.id))));
  }

  $$("[data-sw]").forEach((el) => (el.onchange = () => api.save_settings({ [el.dataset.sw]: el.checked })));
  $$("[data-min]").forEach((sel) => (sel.onchange = async () => {
    let value = sel.value;
    if (value === "custom") {
      const label = sel.closest(".row").querySelector("b").textContent.replace(/^\W+/, "");
      const v = await askMinutes(`${label} — every how many minutes?`, +sel.dataset.cur);
      if (v === null) { sel.value = sel.dataset.cur; return; }
      value = v;
    }
    await api.save_settings({ [sel.dataset.min]: +value });
    fillMinuteSelect(sel, +value);
  }));
  $("#news-time-btn").onclick = async () => {
    const t = await askTime("Daily news briefing time", newsTime);
    if (!t) return;
    newsTime = t;
    await api.save_settings({ news_time: t });
    $("#news-time-label").textContent = prettyTime(t);
    toast(`News will be read daily at ${prettyTime(t)}`);
  };
  $("#news-topics").onchange = (e) => api.save_settings({ news_topics: e.target.value });
  $("#news-now").onclick = async () => {
    await api.save_settings({ news_topics: $("#news-topics").value });
    const r = await api.read_news_now();
    toast(r.ok ? "Reading the latest news…" : r.error, 4000);
  };

  // Add-reminder dialog
  let remWhen = "in";
  $("#rem-open").onclick = () => {
    $("#rem-text").value = "";
    $("#rem-mins").value = 10;
    $("#rem-error").classList.add("hidden");
    const soon = new Date(Date.now() + 60 * 60000);
    buildPicker($('[data-picker="rem"]'), `${soon.getHours()}:${soon.getMinutes()}`);
    setWhen("in");
    $("#rem-modal").classList.remove("hidden");
    $("#rem-text").focus();
  };
  function setWhen(w) {
    remWhen = w;
    $$("[data-when]").forEach((b) => b.classList.toggle("active", b.dataset.when === w));
    $("#rem-in").classList.toggle("hidden", w !== "in");
    $("#rem-at").classList.toggle("hidden", w !== "at");
  }
  $$("[data-when]").forEach((b) => (b.onclick = () => setWhen(b.dataset.when)));
  $$("[data-mins]").forEach((c) => (c.onclick = () => {
    $("#rem-mins").value = c.dataset.mins;
    $$("[data-mins]").forEach((x) => x.classList.toggle("active", x === c));
  }));
  $("#rem-cancel").onclick = () => $("#rem-modal").classList.add("hidden");
  $("#rem-add").onclick = async () => {
    const text = $("#rem-text").value;
    const r = remWhen === "at"
      ? await api.add_reminder(text, 0, readPicker($('[data-picker="rem"]')))
      : await api.add_reminder(text, +$("#rem-mins").value, "");
    if (!r.ok) { $("#rem-error").textContent = r.error; $("#rem-error").classList.remove("hidden"); return; }
    $("#rem-modal").classList.add("hidden");
    renderReminderList(r);
    toast("Reminder added ✓");
  };
  $("#rem-text").onkeydown = (e) => { if (e.key === "Enter") $("#rem-add").click(); };

  // ── My voice ──
  let vhPlaying = null;
  async function renderVoice(res) {
    res = res || await api.voice_history();
    $("#vh-enabled").checked = !!res.enabled;
    const n = res.items.length;
    $("#vh-count").textContent = n ? `Saved commands · ${n} · ${res.mb} MB` : "Saved commands";
    $("#vh-delete-all").disabled = !n;
    $("#vh-list").innerHTML = n ? res.items.map((i) => `
      <div class="row" data-id="${esc(i.id)}">
        <span><b>${esc(i.text || "(nothing understood)")}</b><small>${esc(new Date(i.time * 1000).toLocaleString())} · ${i.seconds} s</small></span>
        <span class="row-ctl"><button class="btn" data-play>${vhPlaying === i.id ? "■ Stop" : "▶ Play"}</button><button class="btn" data-del>Delete</button></span>
      </div>`).join("")
      : `<p class="empty-row" style="border:0">${res.enabled ? "Nothing yet — your next command will appear here." : "Switch on “Save my voice commands” to keep recordings of what you say to Aven."}</p>`;
    $$("#vh-list [data-id]").forEach((row) => {
      const id = row.dataset.id;
      $("[data-play]", row).onclick = async () => {
        if (vhPlaying === id) { await api.stop_voice(); vhPlaying = null; }
        else { const r = await api.play_voice(id); vhPlaying = r.ok ? id : null; if (!r.ok) toast(r.error); }
        renderVoice();
      };
      $("[data-del]", row).onclick = async () => { if (vhPlaying === id) vhPlaying = null; renderVoice(await api.delete_voice(id)); };
    });
  }
  on("voice_played", (e) => { if (vhPlaying === e.id) { vhPlaying = null; if (page === "voice") renderVoice(); } });
  $("#vh-enabled").onchange = async (e) => {
    await api.save_settings({ save_voice_commands: e.target.checked });
    toast(e.target.checked ? "Aven will save your voice commands" : "Voice commands won't be saved");
    renderVoice();
  };
  $("#vh-delete-all").onclick = async () => {
    if (!(await confirmBox("Delete every saved voice command permanently? This can't be undone.", "Delete all"))) return;
    vhPlaying = null;
    renderVoice(await api.delete_all_voice());
    toast("All voice recordings deleted");
  };

  // ── OpenJarvis ──
  let ojRunning = false;
  async function renderOpenJarvis() {
    const st = await api.openjarvis_status();
    $("#oj-enabled").checked = !!st.enabled;
    $("#oj-state").textContent = st.installed ? (st.busy ? "Installed · working…" : "Installed ✓") : "Not installed";
    $("#oj-detail").innerHTML = st.installed
      ? `<code>${esc(st.cli)}</code> · ${st.skills} skill${st.skills === 1 ? "" : "s"} installed`
      : `One line in Terminal: <code>${esc(st.install_command)}</code>`;
    $("#oj-install").classList.toggle("hidden", st.installed);
    $("#oj-doctor").classList.toggle("hidden", !st.installed);
    $("#oj-brain").textContent = `OpenJarvis runs on ${st.brain}, so no second model is loaded. Its always-on agents are never started.`;
    $("#oj-google").innerHTML = st.google_connected
      ? "Connected ✓ — the daily briefing reads today's schedule and priority emails."
      : "Connect once with <code>jarvis connect gdrive</code> — the daily briefing then reads today's schedule and priority emails.";
    setOjRunning(st.busy);
  }
  function setOjRunning(on) {
    ojRunning = on;
    $("#oj-run").classList.toggle("hidden", on);
    $("#oj-stop").classList.toggle("hidden", !on);
  }
  function ojPrint(text, cls = "") {
    const out = $("#oj-out");
    $(".empty", out)?.remove();
    const near = out.scrollHeight - out.scrollTop - out.clientHeight < 40;
    const p = document.createElement("p");
    if (cls) p.className = cls;
    p.textContent = text;
    out.appendChild(p);
    if (near) out.scrollTop = out.scrollHeight;
  }
  async function ojRun(line) {
    line = (line || "").trim();
    if (ojRunning) return;
    ojPrint(`$ jarvis ${line.replace(/^(jarvis|openjarvis)\s+/, "")}`, "cmd");
    const r = await api.openjarvis_run(line);
    if (!r.ok) { ojPrint(r.error, "fail"); return; }
    if (r.terminal) { ojPrint(`Opened in Terminal: ${r.command}`); return; }
    setOjRunning(true);
  }
  on("openjarvis", (e) => {
    if (e.line) ojPrint(e.line, e.done && !e.ok ? "fail" : "");
    if (e.done) {
      setOjRunning(false);
      ojPrint(e.ok ? "✓ done" : `✗ exited with code ${e.code}`, e.ok ? "cmd" : "fail");
    }
  });
  $("#oj-enabled").onchange = async (e) => {
    await api.save_settings({ openjarvis_enabled: e.target.checked });
    toast(e.target.checked ? "Heavy tasks go to OpenJarvis — say “Hey Aven, deep research …”" : "OpenJarvis is off — Aven handles everything itself", 5000);
  };
  $("#oj-run").onclick = () => ojRun($("#oj-cmd").value);
  $("#oj-cmd").onkeydown = (e) => { if (e.key === "Enter") ojRun($("#oj-cmd").value); };
  $("#oj-stop").onclick = () => api.openjarvis_cancel();
  $("#oj-doctor").onclick = () => ojRun("doctor");
  $("#oj-clear").onclick = () => { $("#oj-out").innerHTML = ""; };
  $("#oj-install").onclick = async () => {
    const r = await api.openjarvis_terminal("");
    toast(r.ok ? "Installer opened in Terminal — come back here when it's done" : r.error, 6000);
  };
  $("#oj-open-term").onclick = async () => {
    const r = await api.openjarvis_terminal($("#oj-cmd").value);
    if (!r.ok) toast(r.error, 6000);
  };
  $$("[data-oj-term]").forEach((b) => (b.onclick = async () => {
    const r = await api.openjarvis_terminal(b.dataset.ojTerm);
    toast(r.ok ? "Finish signing in to Google in your browser" : r.error, 6000);
  }));
  $$("[data-oj]").forEach((c) => (c.onclick = () => {
    const input = $("#oj-cmd");
    input.value = c.dataset.oj;
    input.focus();
    const quote = input.value.indexOf('""');
    if (quote !== -1) input.setSelectionRange(quote + 1, quote + 1);
  }));

  // ── Updates ──
  async function checkUpdates() {
    const st = $("#update-status");
    $("#update-install").classList.add("hidden");
    st.className = "muted";
    st.textContent = "Checking…";
    const r = await api.check_update();
    if (!r.ok) { st.textContent = r.error; return; }
    if (r.available) {
      st.innerHTML = `<b class="ok-text">Aven ${esc(r.latest)} is available</b> — you have ${esc(r.current)}.<br>`
        + (r.code_asset ? `Quick update · ${r.size_mb < 1 ? "under 1" : r.size_mb} MB · takes a few seconds`
                        : `Full update · ${r.size_mb} MB download`);
      if (r.can_install) $("#update-install").classList.remove("hidden");
      else st.innerHTML += "<br>Running from source: update with git pull.";
    } else if (r.newer_without_download) {
      st.textContent = `Aven ${r.latest} is being prepared for your Mac — check again soon.`;
    } else {
      st.innerHTML = `<span class="ok-text">✓ You’re up to date</span> (version ${esc(r.current)}).`;
    }
  }
  $("#update-check").onclick = checkUpdates;
  $("#update-install").onclick = async () => {
    $("#update-install").classList.add("hidden");
    $("#update-progress").classList.remove("hidden");
    $("#update-status").textContent = "Downloading update…";
    const r = await api.install_update();
    if (!r.ok) { $("#update-status").textContent = r.error; $("#update-progress").classList.add("hidden"); }
  };
  on("update", (u) => {
    const bar = $("#update-progress i");
    if (u.state === "downloading") { bar.style.width = `${u.percent}%`; $("#update-status").textContent = `Downloading update… ${Math.floor(u.percent)}%`; }
    if (u.state === "installing") $("#update-status").textContent = "Installing…";
    if (u.state === "restarting") $("#update-status").textContent = "Restarting Aven with the new version…";
    if (u.state === "error") { $("#update-status").textContent = u.error; $("#update-progress").classList.add("hidden"); $("#update-install").classList.remove("hidden"); }
  });

  // ── Commands ──
  async function renderCommands() {
    if (!commands.length) commands = await api.get_commands();
    const q = $("#cmd-search").value.trim().toLowerCase();
    const html = commands.map((cat) => {
      const items = cat.items.filter((it) => !q || it.action.toLowerCase().includes(q) || it.phrases.some((p) => p.toLowerCase().includes(q)));
      if (!items.length) return "";
      return `<h2>${esc(cat.category)}</h2><div class="group">${items.map((it) => `
        <div class="row cmd"><span><q>${esc(it.phrases[0])}</q>${it.phrases.length > 1 ? `<small>also: ${it.phrases.slice(1).map(esc).join(" · ")}</small>` : ""}</span>
        <span class="cmd-action">${esc(it.action)}</span></div>`).join("")}</div>`;
    }).join("");
    $("#cmd-list").innerHTML = html || `<p class="muted">No commands match “${esc(q)}”.</p>`;
    const total = commands.reduce((n, cat) => n + cat.items.length, 0);
    $("#cmd-count").textContent = q ? "" : `${total} commands in ${commands.length} groups. Chain them with “then”, or save them as routines.`;
  }
  $("#cmd-search").oninput = renderCommands;

  // Type a command instead of saying it (same path as voice; the reply is shown, not spoken)
  async function runTyped() {
    const text = $("#cmd-try").value.trim();
    if (!text) return;
    $("#cmd-run").disabled = true;
    $("#cmd-result").textContent = "Working…";
    try {
      const res = await api.run_command(text);
      $("#cmd-result").textContent = res.ok ? res.reply : res.error;
    } catch (err) {
      $("#cmd-result").textContent = "That didn’t work — see Logs.";
    }
    $("#cmd-run").disabled = false;
  }
  $("#cmd-run").onclick = runTyped;
  $("#cmd-try").onkeydown = (ev) => { if (ev.key === "Enter") runTyped(); };
  $("#cmd-list").onclick = (ev) => {
    const row = ev.target.closest(".cmd");
    if (!row) return;
    $("#cmd-try").value = row.querySelector("q").textContent;
    $("#cmd-try").focus();
  };

  // ── Logs ──
  async function refreshLogs() {
    const res = await api.get_logs(lastLogId);
    $("#logs-save").checked = res.save_logs;
    $("#logs-bg").checked = res.show_background;
    const list = $("#log-list");
    list.classList.toggle("hide-bg", !res.show_background);
    if (!res.lines.length) {
      if (!lastLogId) list.innerHTML = `<p class="empty">Nothing logged yet.</p>`;
      return;
    }
    const atBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 40;
    if (!lastLogId) list.innerHTML = "";
    for (const l of res.lines) {
      const existing = l.id <= lastLogId && list.querySelector(`p[data-id="${l.id}"]`);
      if (existing) { existing.dataset.kind = l.kind; continue; }  // re-tagged as background
      if (l.id <= lastLogId) continue;
      list.insertAdjacentHTML("beforeend", `<p class="${esc(l.level)}" data-id="${l.id}" data-kind="${esc(l.kind)}">${esc(l.text)}</p>`);
    }
    while (list.children.length > 1000) list.firstChild.remove();
    lastLogId = Math.max(lastLogId, ...res.lines.map((l) => l.id));
    if (atBottom) list.scrollTop = list.scrollHeight;
  }
  $("#logs-copy").onclick = () => {
    const r = document.createRange();
    r.selectNodeContents($("#log-list"));
    getSelection().removeAllRanges();
    getSelection().addRange(r);
    document.execCommand("copy");
    getSelection().removeAllRanges();
    toast("Logs copied");
  };
  $("#logs-clear").onclick = async () => { await api.clear_logs(); lastLogId = 0; $("#log-list").innerHTML = `<p class="empty">Cleared.</p>`; };
  $("#logs-reveal").onclick = () => api.reveal_logs();
  $("#logs-save").onchange = (e) => api.set_save_logs(e.target.checked);
  $("#logs-bg").onchange = (e) => {
    api.save_settings({ logs_show_background: e.target.checked });
    $("#log-list").classList.toggle("hide-bg", !e.target.checked);
  };

  // ── About ──
  $$(".about-links a").forEach((a) => (a.onclick = (ev) => { ev.preventDefault(); api.open_url(a.dataset.url); }));

  // ── Onboarding ──
  function showOnboarding(on) {
    $("#onboarding").classList.toggle("hidden", !on);
    $("#app").classList.toggle("hidden", on);
    if (!on) clearInterval(permTimer);
  }

  function goStep(n) {
    obStep = n;
    $$(".step").forEach((s) => s.classList.toggle("hidden", +s.dataset.step !== n));
    $$(".steps li").forEach((li) => li.classList.toggle("done", +li.dataset.step <= n));
    clearInterval(permTimer);
    if (n === 1) { refreshPerms(); permTimer = setInterval(refreshPerms, 1500); }
    if (n === 2) renderObModel();
    if (n === 3) { if (!orbTest) orbTest = new Orb($("#orb-test")); orbTest.resize(); updateTestStatus(); }
  }

  async function refreshPerms() {
    const perms = await api.get_permissions();
    $$(".perm").forEach((btn) => btn.classList.toggle("granted", perms[btn.dataset.perm] === "granted"));
    $("#perm-hint").textContent = perms.microphone === "denied"
      ? "Microphone is off for Aven. Click it to open System Settings and switch it on."
      : "After switching a toggle on in System Settings, come back here — it updates by itself.";
  }
  $$(".perm").forEach((btn) => (btn.onclick = async () => { await api.request_permission(btn.dataset.perm); refreshPerms(); }));
  // Permissions only (from Settings, or after an update reset them): one screen, then back
  let permsOnly = false;
  function fixPermissions() {
    permsOnly = true;
    $("#step1-next").textContent = "Done";
    showOnboarding(true); goStep(1);
  }
  $("#step1-next").onclick = () => {
    api.start_engine();
    if (permsOnly) { permsOnly = false; $("#step1-next").textContent = "Continue"; showOnboarding(false); showPage("general"); return; }
    goStep(2);
  };
  $$("[data-back]").forEach((b) => (b.onclick = () => goStep(+b.dataset.back)));
  $$(".choice-card").forEach((card) => {
    card.onclick = () => {
      obChoice = card.dataset.choice;
      $$(".choice-card").forEach((c) => c.classList.toggle("selected", c === card));
      $("#choice-cloud").classList.toggle("hidden", obChoice !== "cloud");
      $("#choice-offline").classList.toggle("hidden", obChoice !== "offline");
    };
  });

  function renderObModel() {
    if (!brain) return;
    let rec = null;
    for (const t of brain.catalog.tiers) for (const m of t.models) if (m.recommended) rec = { tier: t, model: m };
    if (!rec) return;
    const { tier, model } = rec;
    const d = model.download;
    let action;
    if (d.state === "done") action = `<p class="key-set">✓ Downloaded and ready</p>`;
    else if (d.state === "downloading" || d.state === "verifying")
      action = `<div class="bar"><i style="width:${d.percent}%"></i></div><p class="bar-text">${progressText(d)}</p>`;
    else action = `<button class="btn primary" data-ob-dl="${esc(model.id)}">${d.percent > 0 ? "Resume download" : `Download (${model.size_gb} GB)`}</button>`;
    $("#ob-model").innerHTML = `<b>${esc(tier.title)} <span class="badge rec">Recommended for your Mac</span></b>
      <small>${esc(tier.subtitle)}</small><small style="margin:4px 0 10px">${esc(boot.hardware.label)} · ${model.size_gb} GB download</small>${action}`;
    const btn = $("[data-ob-dl]");
    if (btn) btn.onclick = () => startDownload(model.id);
  }

  $("#step2-next").onclick = async () => {
    if (obChoice === "cloud" && $("#ob-key").value.trim()) {
      const res = await api.set_api_key($("#ob-provider").value, $("#ob-key").value.trim());
      brain = res.brain;
    }
    goStep(3);
  };
  $("#ob-get-key").onclick = (ev) => {
    ev.preventDefault();
    const p = boot.providers.find((x) => x.id === $("#ob-provider").value);
    if (p) api.open_url(p.url);
  };

  function updateTestStatus() {
    if (obStep !== 3 || heardSomething) return;
    const st = $("#test-status");
    st.classList.remove("ok");
    st.textContent = engineState === "ready" ? "Listening… say “Hey Aven, what time is it?”"
      : engineState === "error" ? "The microphone couldn’t start. Check step 1 and try again."
      : (st.dataset.download || "Getting the microphone ready… the first start downloads the speech model (about a minute).");
  }

  $("#finish").onclick = async () => {
    await api.complete_onboarding();
    showOnboarding(false);
    showPage("general");
  };

  // ── Events from Python ──
  on("orb", (e) => orbTest && orbTest.set(e.state, e.level));
  on("transcript", (e) => {
    if (e.source === "user" && obStep === 3 && !$("#onboarding").classList.contains("hidden")) {
      heardSomething = true;
      const st = $("#test-status");
      st.textContent = `✓ Heard you: “${e.text}”`;
      st.classList.add("ok");
    }
  });
  on("engine", (e) => {
    engineState = e.state;
    if (e.brain) brain = e.brain;
    if (e.state === "downloading") $("#test-status").dataset.download = e.message;
    setSideStatus();
    updateTestStatus();
  });
  on("navigate", (e) => {
    if (!$("#onboarding").classList.contains("hidden")) return;
    if (e.view === "permissions") { fixPermissions(); return; }
    showPage(e.view);
  });

  // ── Start ──
  ready.then(async (a) => {
    api = a;
    boot = await api.bootstrap();
    brain = boot.brain;
    engineState = boot.engine_ready ? "ready" : (boot.settings.onboarding_complete ? "starting" : "off");
    $("#set-voice").innerHTML = boot.voices.map((v) => `<option value="${esc(v.id)}">${esc(v.label)}</option>`).join("");
    $("#ob-provider").innerHTML = boot.providers.map((p) => `<option value="${esc(p.id)}">${esc(p.label)}</option>`).join("");
    setSideStatus();
    if (boot.settings.onboarding_complete) { showOnboarding(false); showPage(boot.start_page || "general"); }
    else { showOnboarding(true); goStep(1); }
  });
})();
