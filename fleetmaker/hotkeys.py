"""Global hotkeys that work while the game window is focused.

Keyboard keys use the Windows RegisterHotKey API. Mouse buttons cannot be registered that way, so a
low-level mouse hook is installed, and only while at least one hotkey uses a mouse button. The hook
only watches: every click is passed on unchanged.
"""
import ctypes
import sys
import threading
from ctypes import wintypes

MODS = {"ALT": 1, "CTRL": 2, "SHIFT": 4, "WIN": 8}
MOUSE = {"MOUSE3": 4, "MOUSE4": 5, "MOUSE5": 6}  # middle, back, forward -> virtual key codes
MOD_KEYS = {0x12: 1, 0x11: 2, 0x10: 4}           # Alt, Ctrl, Shift virtual keys -> modifier bits
NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_APP = 0x8000
WH_MOUSE_LL = 14
WM_MBUTTONDOWN = 0x0207
WM_XBUTTONDOWN = 0x020B


def parse(text):
    """'Ctrl+Alt+K' -> (modifiers, virtual key). Raises ValueError for anything it does not know."""
    parts = [p.strip().upper() for p in text.split("+") if p.strip()]
    if not parts:
        raise ValueError("empty hotkey")
    key = parts[-1]
    try:
        mods = sum(MODS[p] for p in parts[:-1])
    except KeyError as e:
        raise ValueError(f"unknown modifier {e}") from None
    if key in MOUSE:
        return mods, MOUSE[key]
    if len(key) == 1 and key.isalnum() and key.isascii():
        return mods, ord(key)
    if key[0] == "F" and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        return mods, 0x70 + int(key[1:]) - 1
    if key.startswith("NUMPAD") and key[6:].isdigit() and len(key) == 7:
        return mods, 0x60 + int(key[6:])
    raise ValueError(f"unknown key {key}")


class _MouseInfo(ctypes.Structure):
    _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_void_p)]


class Hotkeys(threading.Thread):
    def __init__(self, on_action):
        super().__init__(daemon=True)
        self.on_action = on_action
        self.mapping = {}   # action -> hotkey text
        self.failed = []    # actions whose hotkey could not be registered
        self.actions = []
        self.mouse = {}     # (modifiers, mouse virtual key) -> action
        self.hook = None
        self.ready = threading.Event()
        self.thread_id = 0

    def set(self, mapping):
        self.mapping = dict(mapping)
        if sys.platform == "win32" and self.ready.wait(5):
            ctypes.windll.user32.PostThreadMessageW(self.thread_id, WM_APP, 0, 0)

    def _fire(self, action):
        threading.Thread(target=self.on_action, args=(action,), daemon=True).start()

    def _register(self, user32):
        for i in range(len(self.actions)):
            user32.UnregisterHotKey(None, i + 1)
        self.actions = list(self.mapping)
        failed, mouse = [], {}
        for i, action in enumerate(self.actions):
            try:
                mods, vk = parse(self.mapping[action])
            except ValueError:
                if self.mapping[action]:
                    failed.append(action)
                continue
            if vk in MOUSE.values():
                mouse[(mods, vk)] = action
            elif not user32.RegisterHotKey(None, i + 1, mods | NOREPEAT, vk):
                failed.append(action)
        self.mouse = mouse
        if mouse and not self.hook:
            self.hook = user32.SetWindowsHookExW(
                WH_MOUSE_LL, self._on_mouse, ctypes.windll.kernel32.GetModuleHandleW(None), 0)
            if not self.hook:
                failed += mouse.values()
        elif not mouse and self.hook:
            user32.UnhookWindowsHookEx(self.hook)
            self.hook = None
        self.failed = failed

    def run(self):
        if sys.platform != "win32":
            return
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        result = ctypes.c_ssize_t
        proc = ctypes.WINFUNCTYPE(result, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        user32.SetWindowsHookExW.argtypes = [ctypes.c_int, proc, ctypes.c_void_p, wintypes.DWORD]
        user32.SetWindowsHookExW.restype = ctypes.c_void_p
        user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
        user32.CallNextHookEx.restype = result
        user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
        kernel32.GetModuleHandleW.restype = ctypes.c_void_p

        def on_mouse(code, wparam, lparam):
            if code == 0 and wparam in (WM_XBUTTONDOWN, WM_MBUTTONDOWN):
                if wparam == WM_MBUTTONDOWN:
                    vk = 4
                else:
                    info = ctypes.cast(lparam, ctypes.POINTER(_MouseInfo)).contents
                    vk = 4 + (info.mouseData >> 16)
                mods = sum(bit for key, bit in MOD_KEYS.items() if user32.GetAsyncKeyState(key) & 0x8000)
                action = self.mouse.get((mods, vk))
                if action:
                    self._fire(action)
            return user32.CallNextHookEx(None, code, wparam, lparam)

        self._on_mouse = proc(on_mouse)  # kept on self so it is not garbage collected
        self.thread_id = kernel32.GetCurrentThreadId()
        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)  # creates the message queue
        self._register(user32)
        self.ready.set()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_APP:
                self._register(user32)
            elif msg.message == WM_HOTKEY and 0 < msg.wParam <= len(self.actions):
                self._fire(self.actions[msg.wParam - 1])
