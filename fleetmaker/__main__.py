import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import webbrowser
from pathlib import Path

from . import clients
from .core import Desk
from .esi import Esi
from .hotkeys import Hotkeys
from .server import PORT, App, make_server
from .store import Store

URL = f"http://localhost:{PORT}/"
IDLE_SECONDS = 180


def open_window():
    """Show the interface as its own window (Edge or Chrome app mode), else in the default browser."""
    roots = [os.environ.get(v, "") for v in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData")]
    for exe in [Path(r) / p for r in roots if r for p in (
            "Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe")]:
        if exe.exists():
            subprocess.Popen([str(exe), f"--app={URL}", "--window-size=1400,900"])
            return
    webbrowser.open(URL)


def main():
    demo = "--demo" in sys.argv
    if demo:
        from .demo import PILOTS, FakeEsi, demo_store
        tmp = tempfile.mkdtemp()
        desk = Desk(FakeEsi(), demo_store(Store(Path(tmp) / "data.json")), lambda: PILOTS)
    else:
        desk = Desk(Esi(), Store(), clients.running)
    hotkeys = Hotkeys(desk.action)
    app = App(desk, hotkeys)
    try:
        server = make_server(app)
    except OSError:  # already running: just show its window
        open_window()
        return
    hotkeys.start()
    hotkeys.set(desk.d["settings"]["hotkeys"])
    threading.Thread(target=server.serve_forever, daemon=True).start()
    desk.refresh()
    if "--no-window" not in sys.argv:
        open_window()
    while True:
        desk.watching = time.time() - app.last_seen < 10
        time.sleep(2 if desk.watching else 5)
        try:
            desk.poll()
        except Exception:  # noqa: BLE001 - one bad update must not close the app and its hotkeys; the next one retries
            traceback.print_exc()
        # Quit when the window is closed and no game client is left to press hotkeys for.
        if time.time() - app.last_seen > IDLE_SECONDS and not desk.running:
            if demo:
                shutil.rmtree(tmp, ignore_errors=True)
            return


if __name__ == "__main__":
    main()
