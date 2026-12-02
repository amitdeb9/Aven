/* Settings window: sidebar pages (General, AI Brain, Commands, Logs, About) and first-launch onboarding. */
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
    if (name === "brain") refreshBrain();
    if (name === "commands") renderCommands();
    if (name === "logs") { refreshLogs(); logTimer = setInterval(refreshLogs, 1000); }
    if (name === "about") $("#about-version").textContent = `Version ${boot.version} · ${boot.hardware.label}`;
  }

  $$(".nav-item").forEach((b) => (b.onclick = () => showPage(b.dataset.page)));

  // ── General ──
  async function renderGeneral() {
    const s = await api.get_settings();
    $("#set-wake").checked = !!s.wake_word_enabled;
    $("#set-login").checked = !!s.launch_at_login;
    $("#set-voice").value = s.tts_voice;
    $("#set-unload").value = String(s.auto_unload_minutes);
    const perms = await api.get_permissions();
    const off = Object.entries(perms).filter(([, v]) => v !== "granted").map(([k]) => ({
      microphone: "Microphone", accessibility: "Mac Control", automation: "App Automation" }[k]));
    $("#perm-summary").textContent = off.length ? `Not allowed yet: ${off.join(", ")}` : "All allowed ✓";
  }
  $("#set-wake").onchange = (e) => api.save_settings({ wake_word_enabled: e.target.checked });
  $("#set-login").onchange = (e) => api.save_settings({ launch_at_login: e.target.checked });
  $("#set-voice").onchange = (e) => api.save_settings({ tts_voice: e.target.value });
  $("#set-unload").onchange = (e) => api.save_settings({ auto_unload_minutes: +e.target.value });
  $("#btn-perms").onclick = () => { showOnboarding(true); goStep(1); };

  // ── AI Brain ──
  async function refreshBrain() { brain = await api.brain_status(); renderBrain(); setSideStatus(); }

  $("#set-routing").onchange = async (e) => {
    const mode = e.target.value;
    if (mode !== "cloud_only" && !(brain && brain.active_model)) {
      toast("Download an offline brain first, then choose this.");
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
        <button class="btn ghost danger" data-act="delete">Delete</button></div>`;
    } else {
      body = `${d.state === "error" ? `<p class="err">${esc(d.error)}</p>` : ""}
        <div class="model-actions"><button class="btn" data-act="download">${d.state === "error" ? "Try again" : `Download · ${m.size_gb} GB`}</button></div>`;
    }
    return `<div class="model card" data-model="${esc(m.id)}">
      <div class="model-head"><b>${esc(m.name)}</b><span>${badges}</span></div>
      <p class="model-meta">${m.size_gb} GB · runs fully on your Mac</p>${body}</div>`;
  }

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
        <span class="key-input"><input type="password" placeholder="${brain.keys[p.id] ? "Replace key" : "Paste API key"}" autocomplete="off"><button class="btn">Save</button></span>
      </div>`).join("");
    $$("#key-list [data-provider]").forEach((row) => {
      $("button", row).onclick = async () => {
        const input = $("input", row);
        const res = await api.set_api_key(row.dataset.provider, input.value);
        brain = res.brain; renderBrain(); setSideStatus();
        toast(input.value.trim() ? "Key saved" : "Key removed");
      };
      const link = $("a", row);
      if (link) link.onclick = (ev) => { ev.preventDefault(); api.open_url(link.dataset.url); };
    });
  }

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
  }
  $("#cmd-search").oninput = renderCommands;

  // ── Logs ──
  async function refreshLogs() {
    const res = await api.get_logs(lastLogId);
    $("#logs-save").checked = res.save_logs;
    const list = $("#log-list");
    if (!res.lines.length) {
      if (!lastLogId) list.innerHTML = `<p class="empty">Nothing logged yet.</p>`;
      return;
    }
    const atBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 40;
    if (!lastLogId) list.innerHTML = "";
    list.insertAdjacentHTML("beforeend", res.lines.map((l) => `<p class="${esc(l.level)}">${esc(l.text)}</p>`).join(""));
    while (list.children.length > 1000) list.firstChild.remove();
    lastLogId = res.lines[res.lines.length - 1].id;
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
  $("#step1-next").onclick = () => { api.start_engine(); goStep(2); };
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
