"""Names of the characters whose EVE clients are running, read from window titles ("EVE - Name")."""
import ctypes
import sys
from ctypes import wintypes

PREFIX = "EVE - "


def running():
    if sys.platform != "win32":
        return []
    user32 = ctypes.windll.user32
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    names = set()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        size = user32.GetWindowTextLengthW(hwnd)
        if size > len(PREFIX):
            buf = ctypes.create_unicode_buffer(size + 1)
            user32.GetWindowTextW(hwnd, buf, size + 1)
            if buf.value.startswith(PREFIX):
                names.add(buf.value[len(PREFIX):].strip())
        return True

    user32.EnumWindows(each, 0)
    return sorted(names)
