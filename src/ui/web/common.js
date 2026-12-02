/* Shared helpers for the Aven popover and Settings window. */
(function () {
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const handlers = {};
  // Python pushes events with window.avenEvent({type, ...})
  window.avenEvent = (e) => (handlers[e.type] || []).forEach((fn) => fn(e));

  function toast(text, ms = 2600) {
    let el = $("#toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "toast";
      el.className = "toast hidden";
      document.body.appendChild(el);
    }
    el.textContent = text;
    el.classList.remove("hidden");
    clearTimeout(toast.t);
    toast.t = setTimeout(() => el.classList.add("hidden"), ms);
  }

  // Notices from Python (e.g. "Shortcut unavailable") show as a toast in any window
  (handlers.notice = handlers.notice || []).push((e) => toast(e.text, 4000));

  window.Aven = {
    $, $$, esc, toast,
    on(type, fn) { (handlers[type] = handlers[type] || []).push(fn); },
    ready: new Promise((resolve) => window.addEventListener("pywebviewready", () => resolve(window.pywebview.api))),
    ORB_LABELS: { idle: "Ready", listening: "Listening", thinking: "Thinking", speaking: "Speaking", muted: "Mic off" },
  };
})();
