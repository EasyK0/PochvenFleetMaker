"""Settings, logins and history in one JSON file. Refresh tokens are encrypted with Windows DPAPI."""
import base64
import ctypes
import json
import os
import sys
import time
from ctypes import wintypes
from pathlib import Path

DEFAULTS = {
    "chars": {},     # character id -> {"name", "refresh"}
    "history": {},   # character id -> {"name", "last", "times"}
    "groups": {},    # group name -> [character ids], for kicking and inviting
    "folders": {},   # folder name -> [character ids], for planning layouts
    "layouts": {},   # layout name -> {"squads": [squads per wing], "pilots": [{"id", "role", "wing", "squad"}]}
    "names": {},     # id -> name cache (characters, ships, systems)
    "ids": {},       # character name -> id cache (0 = not a character)
    "settings": {
        "lang": "",
        "onboarded": False,
        "layout": "",             # layout used for invites, "" = none
        "client_id": "",
        "boss_position": "wing",  # wing | squad | none
        "hotkey_group": "",
        # F keys: AltGr is Ctrl+Alt on many keyboards, so Ctrl+Alt+letter also catches typed letters (AltGr+L
        # is "ł"), and Ctrl+Shift+letter takes common shortcuts from other programs. AltGr+F key types nothing.
        # Not F12: Windows keeps it for debuggers and RegisterHotKey must not use it.
        "hotkeys": {"kick_group": "Ctrl+Alt+F8", "invite_back": "Ctrl+Alt+F9", "invite_all": "Ctrl+Alt+F10",
                    "apply_layout": "Ctrl+Alt+F11"},
    },
}
# Defaults of 0.5.4 and earlier. Saved hotkeys still set to these get the new defaults; changed ones stay.
OLD_HOTKEYS = {"kick_group": "Ctrl+Alt+K", "invite_back": "Ctrl+Alt+B", "invite_all": "Ctrl+Alt+I",
               "apply_layout": "Ctrl+Alt+L"}


class _Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]


def _dpapi(name, data):
    buf = ctypes.create_string_buffer(data, len(data))
    src = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = _Blob()
    fn = getattr(ctypes.windll.crypt32, name)
    if not fn(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError(name + " failed")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        ctypes.windll.kernel32.LocalFree(out.data)


class Store:
    def __init__(self, path=None):
        base = Path(os.environ.get("APPDATA") or Path.home()) / "PochvenFleetMaker"
        self.path = Path(path) if path else base / "data.json"
        self.data = json.loads(json.dumps(DEFAULTS))
        if self.path.exists():
            try:
                saved = json.loads(self.path.read_text("utf-8"))
            except ValueError:
                saved = None
            if not isinstance(saved, dict):  # unreadable (cut off by a power loss, edited by hand): keep a copy
                self.path.replace(self.path.with_name(f"data.broken-{int(time.time())}.json"))
                saved = {}
            # A value of the wrong kind (for example null) falls back to its default instead of crashing later.
            saved = {k: v for k, v in saved.items() if k not in DEFAULTS or isinstance(v, type(DEFAULTS[k]))}
            settings = {**self.data["settings"], **saved.get("settings", {})}
            hotkeys = settings.get("hotkeys") if isinstance(settings.get("hotkeys"), dict) else {}
            hotkeys = {k: v for k, v in hotkeys.items() if OLD_HOTKEYS.get(k) != v}
            settings["hotkeys"] = {**DEFAULTS["settings"]["hotkeys"], **hotkeys}
            self.data.update(saved)
            self.data["settings"] = settings

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(json.dumps(self.data, ensure_ascii=False))
            f.flush()
            os.fsync(f.fileno())  # on disk before it replaces the old file, so a power loss leaves one of the two
        tmp.replace(self.path)

    @staticmethod
    def protect(text):
        raw = text.encode()
        if sys.platform == "win32":
            raw = _dpapi("CryptProtectData", raw)
        return base64.b64encode(raw).decode()

    @staticmethod
    def unprotect(text):
        raw = base64.b64decode(text)
        if sys.platform == "win32":
            raw = _dpapi("CryptUnprotectData", raw)
        return raw.decode()
