"""Guinevere's own icon on Windows: in the taskbar and on the window.

Started with `python main.py`, Windows would group the window under python.exe and show
Python's icon. Giving the process its own AppUserModelID makes the taskbar treat Guinevere
as its own app, and WM_SETICON puts guinevere.ico on the window and its taskbar button.
Nothing here runs on other systems.
"""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

ICON = Path(__file__).resolve().parent.parent / "assets" / "guinevere.ico"
APP_ID = "Nafee.Guinevere"

WM_SETICON, ICON_SMALL, ICON_BIG = 0x0080, 0, 1
IMAGE_ICON, LR_LOADFROMFILE = 1, 0x0010
SM_CXICON, SM_CYICON, SM_CXSMICON, SM_CYSMICON = 11, 12, 49, 50
GCLP_HICON, GCLP_HICONSM = -14, -34


def set_app_id() -> None:
    """Call before the window opens: Guinevere gets its own taskbar entry, not python.exe's."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except Exception:  # noqa: BLE001 - cosmetic only
        pass


def _hwnd(window, title: str) -> int:
    try:
        h = window.native.Handle            # pywebview's WinForms form
        return int(h.ToInt64()) if hasattr(h, "ToInt64") else int(h)
    except Exception:  # noqa: BLE001
        pass
    import ctypes
    return ctypes.windll.user32.FindWindowW(None, title) or 0


def apply_icon(window, title: str = "Guinevere") -> None:
    """Put guinevere.ico on the window (title bar, Alt+Tab, taskbar). Safe to call more than once."""
    if sys.platform != "win32" or not ICON.exists():
        return

    def work() -> None:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.LoadImageW.restype = wintypes.HANDLE
        user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        for _ in range(40):                  # the window may take a moment to exist
            hwnd = _hwnd(window, title)
            if hwnd:
                break
            time.sleep(0.1)
        else:
            return
        big = user32.LoadImageW(None, str(ICON), IMAGE_ICON, user32.GetSystemMetrics(SM_CXICON),
                                user32.GetSystemMetrics(SM_CYICON), LR_LOADFROMFILE)
        small = user32.LoadImageW(None, str(ICON), IMAGE_ICON, user32.GetSystemMetrics(SM_CXSMICON),
                                  user32.GetSystemMetrics(SM_CYSMICON), LR_LOADFROMFILE)
        if big:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, big)
        if small:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, small)
        try:                                 # also the window class, so every redraw keeps it
            setter = getattr(user32, "SetClassLongPtrW", None) or user32.SetClassLongW
            if big:
                setter(hwnd, GCLP_HICON, big)
            if small:
                setter(hwnd, GCLP_HICONSM, small)
        except Exception:  # noqa: BLE001
            pass

    threading.Thread(target=lambda: _safe(work), daemon=True).start()


def _safe(fn) -> None:
    try:
        fn()
    except Exception:  # noqa: BLE001 - an icon is never worth a crash
        pass
