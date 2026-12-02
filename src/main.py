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
from pathlib import Path

if __package__ in (None, ""):  # `python src/main.py` and the PyInstaller entry script
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src import config as app_config  # noqa: E402

log = logging.getLogger(app_config.LOGGER_NAME)

PANEL_WIDTH, PANEL_HEIGHT = 400, 600


def main() -> None:
    app_config.load_environment()
    # `kill -USR1 <pid>` writes every thread's Python stack to the log (diagnosing hangs)
    faulthandler.register(signal.SIGUSR1, all_threads=True)
    if app_config.is_frozen():
        # Bundled command-line tools (flac for Google speech-to-text)
        os.environ["PATH"] = f"{app_config.resource_path('bin/tools')}{os.pathsep}{os.environ.get('PATH', '')}"
    settings = app_config.load_settings()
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
            except Exception as e:
                ready.set()
                log.exception("Engine failed to start")
                ui.engine_text = "Couldn’t start"
                ui.emit("engine", state="error", message=str(e))

        threading.Thread(target=run, name="engine-boot", daemon=True).start()

    def watch_speech_model_download(ready: threading.Event) -> None:
        """First launch downloads the Whisper model (~480 MB): show how far along it is."""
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
                    message=f"Downloading the speech model — {mb:.0f} MB of about 480 MB. This only happens once.")

    def activate_app() -> None:
        from AppKit import NSApp
        NSApp.setActivationPolicy_(0)  # regular: Aven shows in the Dock while its window is open
        NSApp.activateIgnoringOtherApps_(True)

    def to_menu_bar_only() -> None:
        from AppKit import NSApp
        NSApp.setActivationPolicy_(1)  # accessory: menu bar only

    def show_window() -> None:
        ui.visible = True
        window.show()
        AppHelper.callAfter(activate_app)

    def hide_window() -> None:
        ui.visible = False
        window.hide()
        AppHelper.callAfter(to_menu_bar_only)

    def on_hotkey() -> None:
        show_window()
        if ui._engine is not None:
            ui._engine.activate()

    api = Api(ui, start_engine=boot_engine, show_window=show_window, hide_window=hide_window)

    x = None
    try:
        screen = webview.screens[0]
        x = screen.width - PANEL_WIDTH - 16
    except Exception:
        pass
    window = webview.create_window(
        app_config.APP_NAME,
        url=str(app_config.resource_path("src/ui/web/index.html")),
        js_api=api,
        width=PANEL_WIDTH, height=PANEL_HEIGHT, x=x, y=36,
        resizable=False, frameless=True, easy_drag=False, on_top=True,
        background_color="#0B0E14",
    )
    ui.attach_window(window)

    def on_closing() -> bool:
        hide_window()  # Cmd+W hides the panel; Quit lives in the menu bar
        return False

    window.events.closing += on_closing

    def setup_native() -> None:
        from AppKit import NSApp
        from src.macos import hotkey, status_item

        NSApp.setActivationPolicy_(0)  # the panel opens at launch, so start with a Dock icon
        status_item.install({
            "show": show_window,
            "settings": lambda: (show_window(), ui.emit("navigate", view="settings")),
            "logs": lambda: (show_window(), ui.emit("navigate", view="logs")),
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

    def on_started() -> None:
        AppHelper.callAfter(setup_native)
        if app_config.load_settings().get("onboarding_complete"):
            boot_engine()  # first launch waits until onboarding grants the microphone

    webview.start(on_started, gui="cocoa", debug=bool(os.environ.get("AVEN_DEBUG")))


if __name__ == "__main__":
    # In Aven.app, helper processes (multiprocessing resource tracker) re-launch this
    # executable; freeze_support() runs the helper instead of a second Aven.
    multiprocessing.freeze_support()
    main()
