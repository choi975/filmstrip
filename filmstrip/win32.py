from __future__ import annotations

import contextlib
import ctypes
from pathlib import Path

FILE_ATTRIBUTE_HIDDEN = 0x2

kernel32 = ctypes.windll.kernel32
user32 = ctypes.windll.user32
shell32 = ctypes.windll.shell32
dwmapi = ctypes.windll.dwmapi

kernel32.GetFileAttributesW.argtypes = [ctypes.c_wchar_p]
kernel32.GetFileAttributesW.restype = ctypes.c_uint
kernel32.SetFileAttributesW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint]
kernel32.SetFileAttributesW.restype = ctypes.c_int
imm32 = ctypes.windll.imm32
imm32.ImmDisableIME.argtypes = [ctypes.c_uint]
imm32.ImmDisableIME.restype = ctypes.c_bool
user32.GetParent.argtypes = [ctypes.c_void_p]
user32.GetParent.restype = ctypes.c_void_p
shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [ctypes.c_wchar_p]
shell32.SetCurrentProcessExplicitAppUserModelID.restype = ctypes.c_long
dwmapi.DwmSetWindowAttribute.argtypes = [
    ctypes.c_void_p,
    ctypes.c_uint,
    ctypes.c_void_p,
    ctypes.c_uint,
]
dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long


def set_dpi_awareness() -> None:
    """Use physical pixels on high-DPI displays for crisp image scaling."""
    with contextlib.suppress(AttributeError, OSError):
        shcore = ctypes.windll.shcore
        shcore.SetProcessDpiAwareness.argtypes = [ctypes.c_int]
        shcore.SetProcessDpiAwareness.restype = ctypes.c_long
        shcore.SetProcessDpiAwareness(2)


def set_app_user_model_id(app_id: str) -> None:
    with contextlib.suppress(AttributeError, OSError):
        shell32.SetCurrentProcessExplicitAppUserModelID(app_id)


def disable_ime() -> None:
    """Disable IME composition so letter shortcuts work with Chinese input methods."""
    with contextlib.suppress(AttributeError, OSError):
        imm32.ImmDisableIME(0)


def hide_path(path: Path) -> None:
    attributes = kernel32.GetFileAttributesW(str(path))
    if attributes == 0xFFFFFFFF:
        return
    with contextlib.suppress(OSError):
        kernel32.SetFileAttributesW(
            str(path),
            attributes | FILE_ATTRIBUTE_HIDDEN,
        )


def set_dark_titlebar(window) -> None:
    """Ask DWM for a dark title bar on Windows 10/11."""
    with contextlib.suppress(AttributeError, OSError):
        window.update_idletasks()
        hwnd = user32.GetParent(window.winfo_id())
        enabled = ctypes.c_int(1)
        dwmapi.DwmSetWindowAttribute(
            hwnd,
            20,
            ctypes.byref(enabled),
            ctypes.sizeof(enabled),
        )


def center_window(window, width: int, height: int) -> None:
    screen_width = window.winfo_screenwidth()
    screen_height = window.winfo_screenheight()
    x = max(0, (screen_width - width) // 2)
    y = max(0, (screen_height - height) // 2)
    window.geometry(f"{width}x{height}+{x}+{y}")
