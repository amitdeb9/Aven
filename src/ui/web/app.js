/* Aven UI controller: views, onboarding, settings, and events pushed from Python. */
(function () {
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  let api = null;
  let boot = null;          // bootstrap payload from Python
  let brain = null;         // latest brain_status()
  let engineState = "off";  // off | starting | ready | error
  let view = "panel";
  let obStep = 1;
  let obChoice = null;
  let heardSomething = false;
  let permTimer = null;
  let commands = [];
  let logTimer = null;      // polls the Logs screen while it is open
  let lastLogId = 0;

  const orb = new Orb($("#orb"));
  const orbTest = new Orb($("#orb-test"));
  const ORB_LABELS = { idle: "Ready", listening: "Listening", thinking: "Thinking", speaking: "Speaking", muted: "Mic off" };

  // ── Helpers ──
  function toast(text, ms = 2600) {
    const el = $("#toast");
    el.textContent = text;
    el.classList.remove("hidden");
    clearTimeout(toast.t);
    toast.t = setTimeout(() => el.classList.add("hidden"), ms);
  }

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

  function show(name) {
    view = name;
    for (const v of ["panel", "onboarding", "settings", "logs"]) $(`#view-${v}`).classList.toggle("hidden", v !== name);
    clearInterval(logTimer);
    if (name === "logs") { refreshLogs(); logTimer = setInterval(refreshLogs, 1000); }
    $("#btn-settings").classList.toggle("hidden", name !== "panel");
    if (name === "settings") renderSettings();
    orb.resize();
    orbTest.resize();
  }

  function setPill() {
    const pill = $("#pill");
    pill.className = "pill";
    let text = "Starting…";
    if (engineState === "error") { pill.classList.add("error"); text = "Needs attention"; }
    else if (engineState === "ready" && brain) {
      text = brain.pill;
      pill.classList.add(text === "Online" ? "online" : text === "Offline Ready" ? "offline" : "basic");
    } else if (engineState === "off" || engineState === "downloading") text = "Setting up";
    $("#pill-text").textContent = text;
  }

  // ── Events from Python ──
  window.avenEvent = function (e) {
    switch (e.type) {
      case "orb":
        orb.set(e.state, e.level);
        orbTest.set(e.state, e.level);
        $("#orb-label").textContent = ORB_LABELS[e.state] || "";
        break;
      case "transcript":
        if (e.source === "user") {
          $("#heard").textContent = `“${e.text}”`;
          if (view === "onboarding" && obStep === 3) {
            heardSomething = true;
            const st = $("#test-status");
            st.textContent = `✓ Heard you: “${e.text}”`;
            st.classList.add("ok");
          }
        } else if (e.source === "aven") {
          $("#reply").textContent = e.text;
        } else {
          $("#heard").textContent = e.text;
        }
        break;
      case "mic":
        $("#btn-mic").classList.toggle("muted", !e.on);
        $("#mic-text").textContent = e.on ? "Mic on" : "Mic off";
        break;
      case "engine":
        engineState = e.state;
        if (e.brain) brain = e.brain;
        if (e.state === "starting") {
          $("#orb-label").textContent = "Starting up";
          $("#reply").textContent = "Getting ready… the first start can take a minute.";
        } else if (e.state === "downloading") {
          $("#orb-label").textContent = "First-time setup";
          $("#reply").textContent = e.message;
          if (view === "onboarding" && obStep === 3 && !heardSomething) $("#test-status").textContent = e.message;
        } else if (e.state === "ready") {
          $("#reply").innerHTML = "Say “Hey Aven” or press <kbd>⌥</kbd> <kbd>Space</kbd>";
        } else if (e.state === "error") {
          $("#reply").textContent = `Aven couldn’t start: ${e.message}`;
        }
        setPill();
        updateTestStatus();
        break;
      case "brain":
        brain = e.brain;
        setPill();
        if (view === "settings") renderBrain();
        break;
      case "download":
        updateDownload(e);
        break;
      case "navigate":
        if ((e.view === "settings" || e.view === "logs") && view !== "onboarding") show(e.view);
        break;
      case "notice":
        toast(e.text, 4000);
        break;
    }
  };

  // ── Command panel ──
  $("#btn-mic").onclick = () => api.toggle_mic();
  $("#btn-settings").onclick = () => show("settings");
  $("#btn-hide").onclick = () => api.hide_window();
  document.addEventListener("keydown", (ev) => { if (ev.key === "Escape") api && api.hide_window(); });

  // ── Onboarding ──
  function goStep(n) {
    obStep = n;
    $$(".step").forEach((s) => s.classList.toggle("hidden", +s.dataset.step !== n));
    $$(".steps li").forEach((li) => li.classList.toggle("done", +li.dataset.step <= n));
    clearInterval(permTimer);
    if (n === 1) { refreshPerms(); permTimer = setInterval(refreshPerms, 1500); }
    if (n === 2) renderObModel();
    if (n === 3) { orbTest.resize(); updateTestStatus(); }
  }

  async function refreshPerms() {
    const perms = await api.get_permissions();
    $$(".perm").forEach((btn) => btn.classList.toggle("granted", perms[btn.dataset.perm] === "granted"));
    $("#perm-hint").textContent = perms.microphone === "denied"
      ? "Microphone is off for Aven. Click it to open System Settings and switch it on."
      : "After switching a toggle on in System Settings, come back here — it updates by itself.";
  }

  $$(".perm").forEach((btn) => {
    btn.onclick = async () => {
      await api.request_permission(btn.dataset.perm);
      refreshPerms();
    };
  });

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

  function recommendedModel() {
    if (!brain) return null;
    for (const t of brain.catalog.tiers) for (const m of t.models) if (m.recommended) return { tier: t, model: m };
    return null;
  }

  function renderObModel() {
    const rec = recommendedModel();
    if (!rec) return;
    const { tier, model } = rec;
    const d = model.download;
    let action = "";
    if (d.state === "done") action = `<p class="key-set">✓ Downloaded and ready</p>`;
    else if (d.state === "downloading" || d.state === "verifying")
      action = `<div class="bar"><i style="width:${d.percent}%"></i></div><p class="bar-text">${progressText(d)}</p>`;
    else action = `<button class="btn primary small" data-ob-dl="${esc(model.id)}">${d.percent > 0 ? "Resume download" : `Download (${model.size_gb} GB)`}</button>`;
    $("#ob-model").innerHTML = `
      <b>${esc(tier.title)} <span class="badge rec">Recommended for your Mac</span></b>
      <small>${esc(tier.subtitle)}</small>
      <small style="margin:4px 0 10px">${esc(boot.hardware.label)} · ${model.size_gb} GB download</small>
      ${action}`;
    const btn = $("[data-ob-dl]");
    if (btn) btn.onclick = () => startDownload(model.id);
  }

  $("#step2-next").onclick = async () => {
    if (obChoice === "cloud") {
      const key = $("#ob-key").value.trim();
      if (key) {
        const res = await api.set_api_key($("#ob-provider").value, key);
        brain = res.brain;
        setPill();
      }
    }
    goStep(3);
  };

  $("#ob-get-key").onclick = (ev) => {
    ev.preventDefault();
    const p = boot.providers.find((x) => x.id === $("#ob-provider").value);
    if (p) api.open_url(p.url);
  };

  function updateTestStatus() {
    if (view !== "onboarding" || obStep !== 3 || heardSomething) return;
    const st = $("#test-status");
    st.classList.remove("ok");
    st.textContent =
      engineState === "ready" ? "Listening… say “Hey Aven, what time is it?”"
      : engineState === "error" ? "The microphone couldn’t start. Check Step 1 and try again."
      : "Getting the microphone ready… the first start downloads the speech model (about a minute).";
  }

  $("#finish").onclick = async () => {
    clearInterval(permTimer);
    await api.complete_onboarding();
    show("panel");
  };

  // ── Settings ──
  $("#settings-back").onclick = () => show("panel");
  $$(".tab").forEach((tab) => {
    tab.onclick = () => {
      $$(".tab").forEach((t) => t.classList.toggle("active", t === tab));
      $$(".tab-body").forEach((b) => b.classList.toggle("hidden", b.dataset.tab !== tab.dataset.tab));
      if (tab.dataset.tab === "commands") renderCommands();
    };
  });

  async function renderSettings() {
    const s = await api.get_settings();
    $("#set-wake").checked = !!s.wake_word_enabled;
    $("#set-login").checked = !!s.launch_at_login;
    $("#set-voice").value = s.tts_voice;
    $("#set-unload").value = String(s.auto_unload_minutes);
    brain = await api.brain_status();
    renderBrain();
  }

  $("#set-wake").onchange = (e) => api.save_settings({ wake_word_enabled: e.target.checked });
  $("#set-login").onchange = (e) => api.save_settings({ launch_at_login: e.target.checked });
  $("#set-voice").onchange = (e) => api.save_settings({ tts_voice: e.target.value });
  $("#set-unload").onchange = (e) => api.save_settings({ auto_unload_minutes: +e.target.value });
  $("#set-routing").onchange = async (e) => {
    const mode = e.target.value;
    if (mode !== "cloud_only" && !(brain && brain.active_model)) {
      toast("Download an offline brain first, then choose this.");
      e.target.value = brain.routing_mode;
      return;
    }
    await api.save_settings({ routing_mode: mode });
  };
  $("#btn-quit").onclick = () => api.quit();
  $("#btn-logs").onclick = () => show("logs");

  // ── Logs ──
  async function refreshLogs() {
    const res = await api.get_logs(lastLogId);
    $("#logs-save").checked = res.save_logs;
    if (!res.lines.length) {
      if (!lastLogId) $("#log-list").innerHTML = `<p class="empty">Nothing logged yet.</p>`;
      return;
    }
    const list = $("#log-list");
    const atBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 40;
    if (!lastLogId) list.innerHTML = "";
    list.insertAdjacentHTML("beforeend", res.lines.map((l) => `<p class="${esc(l.level)}">${esc(l.text)}</p>`).join(""));
    while (list.children.length > 1000) list.firstChild.remove();
    lastLogId = res.lines[res.lines.length - 1].id;
    if (atBottom) list.scrollTop = list.scrollHeight;
  }
  $("#logs-back").onclick = () => show("panel");
  $("#logs-copy").onclick = async () => {
    const text = $$("#log-list p").map((p) => p.textContent).join("\n");
    try { await navigator.clipboard.writeText(text); toast("Logs copied"); }
    catch { const r = document.createRange(); r.selectNodeContents($("#log-list")); getSelection().removeAllRanges(); getSelection().addRange(r); document.execCommand("copy"); toast("Logs copied"); }
  };
  $("#logs-clear").onclick = async () => { await api.clear_logs(); lastLogId = 0; $("#log-list").innerHTML = `<p class="empty">Cleared.</p>`; };
  $("#logs-reveal").onclick = () => api.reveal_logs();
  $("#logs-save").onchange = (e) => api.set_save_logs(e.target.checked);

  function progressText(d) {
    if (d.state === "verifying") return "Checking the download…";
    const pct = `${Math.floor(d.percent)}%`;
    if (d.state === "paused") return `Paused at ${pct}`;
    const speed = d.speed_mb_s ? ` · ${d.speed_mb_s} MB/s` : "";
    const eta = d.eta_seconds ? ` · ${d.eta_seconds > 90 ? Math.round(d.eta_seconds / 60) + " min" : d.eta_seconds + " s"} left` : "";
    return `${pct}${speed}${eta}`;
  }

  function modelCard(tier, m) {
    const d = m.download;
    const active = brain.active_model === m.id;
    const badges = [
      m.recommended ? `<span class="badge rec">Recommended for your Mac</span>` : "",
      active ? `<span class="badge active">In use</span>` : "",
      !m.fits ? `<span class="badge heavy">Needs ${m.min_ram_gb} GB</span>` : "",
    ].join(" ");
    let body = "";
    if (d.state === "downloading" || d.state === "verifying") {
      body = `<div class="bar"><i style="width:${d.percent}%"></i></div><p class="bar-text">${progressText(d)}</p>
        <div class="model-actions"><button class="btn small" data-act="pause">Pause</button></div>`;
    } else if (d.state === "paused") {
      body = `<div class="bar"><i style="width:${d.percent}%"></i></div><p class="bar-text">${progressText(d)}</p>
        <div class="model-actions"><button class="btn small primary" data-act="download">Resume</button>
        <button class="btn small ghost danger" data-act="delete">Delete</button></div>`;
    } else if (d.state === "done") {
      body = `<div class="model-actions">${active ? "" : `<button class="btn small primary" data-act="use">Use this brain</button>`}
        <button class="btn small ghost danger" data-act="delete">Delete</button></div>`;
    } else {
      body = `${d.state === "error" ? `<p class="err">${esc(d.error)}</p>` : ""}
        <div class="model-actions"><button class="btn small" data-act="download">${d.state === "error" ? "Try again" : "Download"}</button></div>`;
    }
    return `<div class="card model" data-model="${esc(m.id)}">
      <div class="model-head"><b>${esc(m.name)}</b><span>${badges}</span></div>
      <p class="model-meta">${m.size_gb} GB download · runs fully on your Mac</p>
      ${body}</div>`;
  }

  function renderBrain() {
    if (!brain) return;
    $("#hw-pill").textContent = `Detected: ${boot.hardware.label}`;
    $("#set-routing").value = brain.routing_mode;
    $("#model-list").innerHTML = brain.catalog.tiers.map((t) => `
      <div class="tier"><h4>${esc(t.title)}</h4><small>${esc(t.subtitle)}</small></div>
      ${t.models.map((m) => modelCard(t, m)).join("")}`).join("");
    $$("#model-list .model").forEach((card) => {
      const id = card.dataset.model;
      $$("[data-act]", card).forEach((b) => {
        b.onclick = async () => {
          const act = b.dataset.act;
          if (act === "download") startDownload(id);
          if (act === "pause") api.pause_download(id);
          if (act === "use") { const r = await api.use_model(id); if (r.brain) { brain = r.brain; renderBrain(); setPill(); } }
          if (act === "delete") {
            if (await confirmBox("Delete this brain? You can download it again later.", "Delete")) {
              brain = await api.delete_model(id); renderBrain(); setPill();
            }
          }
        };
      });
    });
    $("#key-list").innerHTML = boot.providers.map((p) => `
      <div class="card field-card" data-provider="${esc(p.id)}">
        <b>${esc(p.label)}</b> ${brain.keys[p.id] ? `<span class="key-set">✓ Connected</span>` : ""}
        <div class="key-row" style="margin-top:8px">
          <input type="password" placeholder="${brain.keys[p.id] ? "Replace key" : "Paste API key"}" autocomplete="off">
          <button class="btn small">Save</button>
        </div>
        <a href="#" class="link" data-url="${esc(p.url)}">Get a key →</a>
      </div>`).join("");
    $$("#key-list [data-provider]").forEach((row) => {
      $("button", row).onclick = async () => {
        const input = $("input", row);
        const res = await api.set_api_key(row.dataset.provider, input.value);
        brain = res.brain;
        renderBrain();
        setPill();
        toast(input.value.trim() ? "Key saved" : "Key removed");
      };
      $("a", row).onclick = (ev) => { ev.preventDefault(); api.open_url(ev.target.dataset.url); };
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

  function updateDownload(d) {
    if (!brain) return;
    for (const t of brain.catalog.tiers) for (const m of t.models) if (m.id === d.model_id) m.download = d;
    if (d.state === "done") toast("Offline brain downloaded and checked ✓");
    if (d.state === "error") toast(d.error, 5000);
    if (view === "settings") {
      const card = $(`#model-list [data-model="${d.model_id}"]`);
      const bar = card && $(".bar i", card);
      if (bar && d.state === "downloading") {   // cheap in-place update while streaming
        bar.style.width = `${d.percent}%`;
        $(".bar-text", card).textContent = progressText(d);
      } else renderBrain();
    }
    if (view === "onboarding" && obStep === 2) renderObModel();
  }

  async function renderCommands() {
    if (!commands.length) commands = await api.get_commands();
    const q = $("#cmd-search").value.trim().toLowerCase();
    const html = commands.map((cat) => {
      const items = cat.items.filter((it) => !q || it.action.toLowerCase().includes(q) || it.phrases.some((p) => p.toLowerCase().includes(q)));
      if (!items.length) return "";
      return `<div class="cmd-cat"><h4>${esc(cat.category)}</h4>${items.map((it) =>
        `<div class="card cmd"><q>${esc(it.phrases[0])}</q>${it.phrases.length > 1 ? ` <small>also: ${it.phrases.slice(1).map(esc).join(" · ")}</small>` : ""}<small>${esc(it.action)}</small></div>`).join("")}</div>`;
    }).join("");
    $("#cmd-list").innerHTML = html || `<p class="hint">No commands match “${esc(q)}”.</p>`;
  }
  $("#cmd-search").oninput = renderCommands;

  // ── Start ──
  window.addEventListener("pywebviewready", async () => {
    api = window.pywebview.api;
    boot = await api.bootstrap();
    brain = boot.brain;
    engineState = boot.engine_ready ? "ready" : (boot.settings.onboarding_complete ? "starting" : "off");
    $("#set-voice").innerHTML = boot.voices.map((v) => `<option value="${esc(v.id)}">${esc(v.label)}</option>`).join("");
    $("#ob-provider").innerHTML = boot.providers.map((p) => `<option value="${esc(p.id)}">${esc(p.label)}</option>`).join("");
    setPill();
    if (boot.settings.onboarding_complete) show("panel");
    else { show("onboarding"); goStep(1); }
  });
})();
