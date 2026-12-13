/* Menu bar popover: live status, orb, last command and AI brain at a glance. */
(function () {
  const { $, on, ready, ORB_LABELS } = window.Aven;
  const orb = new Orb($("#orb"));
  let engineState = "starting";
  let micOn = true;
  let orbState = "idle";
  let brain = null;
  let health = { wake: true, missing: [] };

  const TITLES = {
    idle: "Ready", listening: "Listening…", thinking: "Thinking…", speaking: "Speaking", muted: "Microphone off",
  };

  function render() {
    const dot = $("#status-dot");
    let title, sub, cls;
    if (engineState === "error") {
      title = "Aven needs attention"; cls = "error";
      sub = "Open Settings → Logs to see what went wrong.";
    } else if (engineState !== "ready") {
      title = "Starting…"; cls = "idle";
      sub = $("#status-sub").dataset.download || "Getting ready — the first start can take a minute.";
    } else {
      title = TITLES[micOn ? orbState : "muted"]; cls = micOn ? (orbState === "idle" ? "ready" : "active") : "off";
      sub = micOn ? "Say “Hey Aven” or press <kbd>⌥</kbd> <kbd>Space</kbd>." : "Click the mic to start listening again.";
      if (micOn && !health.wake) sub = "“Hey Aven” is switched off — press <kbd>⌥</kbd> <kbd>Space</kbd> to talk.";
    }
    if (health.missing.length) {
      // macOS is blocking something Aven needs (updates can reset this): say so, one click to fix
      if (health.missing.includes("Microphone")) { title = "Microphone not allowed"; cls = "error"; }
      sub = `<a href="#" id="fix-perms" class="link">Allow ${health.missing.join(", ")} →</a>`;
    }
    $("#status-title").textContent = title;
    dot.className = `dot ${cls}`;
    $("#status-sub").innerHTML = sub;
    const fix = $("#fix-perms");
    if (fix) fix.onclick = (ev) => { ev.preventDefault(); window.pywebview.api.open_settings("permissions"); };
    $("#btn-mic").classList.toggle("muted", !micOn);
    $("#btn-mic").title = micOn ? "Mute microphone" : "Unmute microphone";
  }

  async function renderOpenJarvis(api) {
    const st = await api.openjarvis_status();
    $("#oj-sub").textContent = !st.installed ? "Not installed — click to set up"
      : st.busy ? "Working on a task…" : st.enabled ? "On · say “ask Jarvis to …”" : "Installed · off";
  }

  function renderBrain() {
    if (!brain) return;
    const name = brain.active_model_name;
    const mode = {
      cloud_only: "Cloud", offline_only: "Offline only", local_first: "Offline first", cloud_first: "Cloud first",
    }[brain.routing_mode] || "";
    if (brain.pill === "Basic mode") {
      $("#brain-name").textContent = "Basic mode";
      $("#brain-sub").textContent = "Mac commands only — add an AI key or offline brain";
    } else {
      $("#brain-name").textContent = brain.first_label || name || "Cloud AI";
      $("#brain-sub").textContent = `${mode} · ${brain.pill === "Offline Ready" ? "runs on your Mac" : "online"}`;
    }
  }

  on("orb", (e) => {
    orbState = e.state;
    orb.set(e.state, e.level);
    $("#orb-label").textContent = ORB_LABELS[e.state] || "";
    render();
  });
  on("mic", (e) => { micOn = e.on; render(); });
  on("transcript", (e) => {
    if (e.source === "user") { $("#heard").textContent = `“${e.text}”`; $("#reply").textContent = ""; }
    else if (e.source === "aven") $("#reply").textContent = e.text;
  });
  on("engine", (e) => {
    engineState = e.state === "downloading" ? "starting" : e.state;
    if (e.state === "downloading") $("#status-sub").dataset.download = e.message;
    if (e.brain) { brain = e.brain; renderBrain(); }
    if (e.state === "ready") $("#orb-label").textContent = ORB_LABELS.idle;
    render();
  });
  on("brain", (e) => { brain = e.brain; renderBrain(); });
  on("health", (e) => { health = e; render(); });

  ready.then(async (api) => {
    $("#btn-mic").onclick = () => api.toggle_mic();
    $("#btn-settings").onclick = () => api.open_settings("general");
    $("#btn-brain").onclick = () => api.open_settings("brain");
    $("#btn-about").onclick = () => api.open_settings("about");
    $("#btn-oj").onclick = () => api.open_settings("openjarvis");
    $("#btn-quit").onclick = () => api.quit();
    document.addEventListener("keydown", (ev) => { if (ev.key === "Escape") api.hide_popover(); });
    // Click anywhere else on screen -> the popover closes, like a native menu bar popover
    window.addEventListener("blur", () => api.popover_blur());
    window.addEventListener("focus", async () => { health = await api.health(); render(); renderOpenJarvis(api); });

    const boot = await api.bootstrap();
    brain = boot.brain;
    engineState = boot.engine_ready ? "ready" : "starting";
    micOn = boot.mic_on;
    health = await api.health();
    renderBrain();
    render();
    renderOpenJarvis(api);
  });
})();
