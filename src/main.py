"""Aven entry point.

Main thread (Cocoa): pywebview window, menu bar icon, Option+Space shortcut.
Worker threads: the assistant engine (microphone, speech-to-text, AI, actions,
voice output) boots in the background so the window appears immediately.

Run from source:  python3 -m src.main
"""

import faulthandler
import logging
import multiprocessing
import os
import signal
import sys
import threading
import time
from pathlib import Path

if __package__ in (None, ""):  # `python src/main.py` and the PyInstaller entry script
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src import config as app_config  # noqa: E402

log = logging.getLogger(app_config.LOGGER_NAME)

POPOVER_W, POPOVER_H = 360, 526         # includes a 10px transparent margin for the shadow
SETTINGS_W, SETTINGS_H = 900, 620


def use_bundled_certificates() -> None:
    """Point OpenSSL at certifi's CA list for every HTTPS request (model downloads,
    updates, Google speech, weather…).

    The bundled OpenSSL looks for certificates where python.org's Python keeps them
    on the build machine, a folder most Macs don't have — so every HTTPS call failed.
    """
    try:
        import certifi
    except ImportError:
        return
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    os.environ.setdefault("REQUESTS_CA_BUNDLE", certifi.where())


def main() -> None:
    app_config.load_environment()
    # `kill -USR1 <pid>` writes every thread's Python stack to the log (diagnosing hangs)
    faulthandler.register(signal.SIGUSR1, all_threads=True)
    if app_config.is_frozen():
        # Bundled command-line tools (flac for Google speech-to-text)
        os.environ["PATH"] = f"{app_config.resource_path('bin/tools')}{os.pathsep}{os.environ.get('PATH', '')}"
        use_bundled_certificates()
    settings = app_config.load_settings()
    from src.macos import login_item
    at_login = login_item.started_at_login()   # opened by "Open at login": menu bar only, no windows
    if settings.get("launch_at_login"):
        try:
            login_item.refresh()
        except OSError:
            pass
    if not log.handlers:  # the engine adds the same console handler once it loads
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)-8s | %(message)s"))
        log.addHandler(handler)
        log.setLevel(logging.INFO)
    if settings.get("save_logs"):
        app_config.setup_logging()

    import webview
    from PyObjCTools import AppHelper

    from src.ui.bridge import LOG_BUFFER, Api, AvenUI, apply_settings, quit_app

    log.addHandler(LOG_BUFFER)  # in-app Logs screen (memory only)

    ui = AvenUI()
    boot_lock = threading.Lock()
    booted = {"started": False}

    def boot_engine() -> None:
        with boot_lock:
            if booted["started"]:
                return
            booted["started"] = True

        def run() -> None:
            ready = threading.Event()
            threading.Thread(target=watch_speech_model_download, args=(ready,), name="stt-download", daemon=True).start()
            try:
                ui.emit("engine", state="starting")
                from src.core.assistant_engine import Jarvis
                apply_settings(app_config.load_settings())
                engine = Jarvis(gui=ui)
                ui.attach_engine(engine)
                engine.start_services()
                if os.environ.get("AVEN_SELFTEST_COMMANDS"):  # developer check: run typed commands
                    for cmd in os.environ["AVEN_SELFTEST_COMMANDS"].split(";"):
                        log.info("SELFTEST → %s", cmd)
                        engine._handle_text(cmd.strip())
                        log.info("SELFTEST ✓ %s", cmd)
                ready.set()
                ui.engine_text = "Ready"
                ui.emit("engine", state="ready", brain=api.brain_status())
                report_health()
            except Exception as e:
                ready.set()
                log.exception("Engine failed to start")
                ui.engine_text = "Couldn’t start"
                ui.emit("engine", state="error", message=str(e))

        threading.Thread(target=run, name="engine-boot", daemon=True).start()

    def report_health() -> None:
        """Log what macOS allows; after the app itself was replaced, offer the permissions screen once.

        macOS ties permissions to the app's signature. A build with a different signature
        starts with them switched off, even though System Settings still shows Aven as allowed.
        The screen opens only on the first start of a newly installed app — never on every
        launch, and not after a small code update (that leaves the app and its permissions alone).
        The menu bar panel keeps showing what is missing, with a link to fix it.
        """
        from src.ui.bridge import health_status
        for _ in range(20):  # give the microphone a moment to deliver its first sound
            if ui._engine is None or ui._engine.voice.hearing:
                break
            time.sleep(0.1)
        health = health_status(ui._engine)
        log.info("🔐 Permissions: %s · “Hey Aven” listening: %s",
                 ", ".join(f"{k}={v}" for k, v in health["permissions"].items()), "on" if health["wake"] else "OFF")
        ui.emit("health", **health)
        try:
            app_build = f"{os.stat(sys.executable).st_mtime_ns}" if app_config.is_frozen() else "source"
        except OSError:
            app_build = "unknown"
        current = app_config.load_settings()
        if current.get("last_run_app") == app_build:
            return
        app_config.save_settings({"last_run_app": app_build})
        if current.get("onboarding_complete") and health["missing"] and not at_login:
            log.warning("New app installed and macOS wants permissions again (%s) — opening the permissions screen",
                        ", ".join(health["missing"]))
            open_settings("permissions")

    def watch_speech_model_download(ready: threading.Event) -> None:
        """First launch downloads the Whisper model (75–480 MB): show how far along it is."""
        hf_home = Path(os.environ.get("HF_HOME") or Path.home() / ".cache" / "huggingface")
        cache = Path(os.environ.get("HF_HUB_CACHE") or hf_home / "hub")
        while not ready.wait(1.0):
            try:
                sizes = [f.stat().st_size for f in cache.glob("models--Systran--faster-whisper-*/blobs/*.incomplete")]
            except OSError:
                continue
            mb = max(sizes, default=0) / 1e6
            if mb < 1:
                continue
            ui.engine_text = f"Downloading speech model ({mb:.0f} MB)"
            ui.emit("engine", state="downloading",
                    message=f"Downloading the speech model — {mb:.0f} MB so far. This only happens once.")

    # ── Windows ──────────────────────────────────────────────
    # popover: frameless panel under the menu bar icon (like a native menu bar app)
    # settings: a normal Mac window with a sidebar; Aven shows in the Dock while it's open
    state = {"popover": False, "settings": False, "popover_hidden_at": 0.0}

    def update_activation() -> None:
        from AppKit import NSApp
        NSApp.setActivationPolicy_(0 if state["settings"] else 1)  # Dock icon only with Settings open
        ui.visible = state["popover"] or state["settings"]
        if not ui.visible:
            # macOS leaves the Dock icon of a still-active app in place after the switch to a menu bar
            # app; hiding it removes the icon (the menu bar icon stays)
            NSApp.hide_(None)

    def place_and_show_popover() -> None:  # main thread
        from AppKit import NSApp
        from src.macos import status_item
        pos = status_item.popover_origin(POPOVER_W)
        if pos:
            popover.move(int(pos[0]), int(pos[1]) - 4)
        state["popover"] = True
        update_activation()
        NSApp.unhide_(None)
        popover.show()
        NSApp.activateIgnoringOtherApps_(True)

    def show_popover() -> None:
        AppHelper.callAfter(place_and_show_popover)

    def hide_popover() -> None:
        if state["popover"]:
            state["popover"] = False
            state["popover_hidden_at"] = time.monotonic()
            popover.hide()
            AppHelper.callAfter(update_activation)

    def toggle_popover() -> None:
        # A click on the icon first blurs (hides) an open popover; don't reopen it right away
        if state["popover"]:
            hide_popover()
        elif time.monotonic() - state["popover_hidden_at"] > 0.35:
            show_popover()

    def popover_blur() -> None:
        threading.Timer(0.12, hide_popover).start()  # let a click on the icon register first

    def open_settings(page: str = "general") -> None:
        hide_popover()
        state["settings"] = True

        def show() -> None:
            from AppKit import NSApp
            update_activation()
            NSApp.unhide_(None)
            settings_win.show()
            AppHelper.callAfter(style_settings_window)  # the window may only exist after its first show
            NSApp.activateIgnoringOtherApps_(True)
        AppHelper.callAfter(show)
        ui.emit("navigate", view=page)

    def on_settings_closing() -> bool:
        state["settings"] = False
        settings_win.hide()  # keep the page alive; the red button just hides the window
        AppHelper.callAfter(update_activation)
        return False

    def on_hotkey() -> None:
        show_popover()
        if ui._engine is not None:
            ui._engine.activate()

    api = Api(ui, start_engine=boot_engine, open_settings=open_settings,
              hide_popover=hide_popover, popover_blur=popover_blur)
    web = lambda name: str(app_config.resource_path(f"src/ui/web/{name}"))  # noqa: E731

    popover = webview.create_window(
        app_config.APP_NAME, url=web("popover.html"), js_api=api,
        width=POPOVER_W, height=POPOVER_H, resizable=False, frameless=True, easy_drag=False,
        on_top=True, transparent=True, hidden=True, focus=True,
    )
    first_launch = not app_config.load_settings().get("onboarding_complete")
    settings_win = webview.create_window(
        f"{app_config.APP_NAME} Settings", url=web("settings.html"), js_api=api,
        width=SETTINGS_W, height=SETTINGS_H, min_size=(760, 520), hidden=not first_launch,
        background_color="#0E1118",
    )
    state["settings"] = first_launch
    ui.attach_window("popover", popover)
    ui.attach_window("settings", settings_win)
    settings_win.events.closing += on_settings_closing
    settings_win.events.shown += lambda: AppHelper.callAfter(style_settings_window)

    def style_settings_window() -> None:  # main thread
        """Sidebar under the traffic lights: full-size content + transparent title bar."""
        from AppKit import NSColor
        native = settings_win.native
        if native is None:
            return  # not created yet; the "shown" event applies the style
        native.setStyleMask_(native.styleMask() | (1 << 15))   # NSWindowStyleMaskFullSizeContentView
        native.setTitlebarAppearsTransparent_(True)
        native.setTitleVisibility_(1)                          # NSWindowTitleHidden
        native.setMovableByWindowBackground_(False)
        # pywebview paints an opaque bar behind the title; make it see-through
        try:
            bar = native.contentView().superview().subviews().lastObject()
            if bar is not None and bar.respondsToSelector_("setBackgroundColor:"):
                bar.setBackgroundColor_(NSColor.clearColor())
        except Exception:
            log.debug("Title bar tweak skipped", exc_info=True)
        log.info("Settings window styled (full-size content: %s, title hidden: %s)",
                 bool(native.styleMask() & (1 << 15)), native.titleVisibility() == 1)

    def setup_native() -> None:
        from src.macos import hotkey, status_item

        update_activation()
        style_settings_window()
        status_item.install({
            "toggle": toggle_popover,
            "show": show_popover,
            "settings": lambda: open_settings("general"),
            "logs": lambda: open_settings("logs"),
            "mic": ui.toggle_mic,
            "quit": lambda: quit_app(ui),
            "status_text": ui.status_text,
            "mic_on": ui.mic_on,
        })
        try:
            hotkey.GlobalHotkey(settings.get("hotkey", "option+space"), on_hotkey).register()
        except hotkey.HotkeyError as e:
            log.warning("Global shortcut unavailable: %s", e)
            ui.emit("notice", text=f"Shortcut unavailable: {e}")
        if os.environ.get("AVEN_SELFTEST_SETTINGS"):  # developer check: open Settings at launch
            open_settings(os.environ["AVEN_SELFTEST_SETTINGS"])
        elif not first_launch and not at_login:
            show_popover()  # show where Aven lives once at launch; it hides on the next click elsewhere
        elif at_login:
            log.info("Started at login: menu bar only")

    def on_started() -> None:
        app_config.mark_started()
        AppHelper.callAfter(setup_native)
        if not first_launch:
            boot_engine()  # first launch waits until onboarding grants the microphone

    webview.start(on_started, gui="cocoa", debug=bool(os.environ.get("AVEN_DEBUG")))


if __name__ == "__main__":
    # In Aven.app, helper processes (multiprocessing resource tracker) re-launch this
    # executable; freeze_support() runs the helper instead of a second Aven.
    multiprocessing.freeze_support()
    main()
