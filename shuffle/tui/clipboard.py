"""Best-effort read/write of the system clipboard for the terminal UI."""

from __future__ import annotations

import subprocess
import sys
import time


def write_clipboard(text: str) -> bool:
    """Put text on the system clipboard. Returns False when no native method worked."""
    try:
        if sys.platform.startswith("win"):
            import ctypes

            kernel32, user32 = ctypes.windll.kernel32, ctypes.windll.user32
            kernel32.GlobalAlloc.restype = ctypes.c_void_p
            kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
            kernel32.GlobalLock.restype = ctypes.c_void_p
            kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
            kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
            kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
            user32.SetClipboardData.restype = ctypes.c_void_p
            user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
            data = (text + "\0").encode("utf-16-le")
            handle = kernel32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
            if not handle:
                return False
            ptr = kernel32.GlobalLock(handle)
            if not ptr:
                kernel32.GlobalFree(handle)
                return False
            ctypes.memmove(ptr, data, len(data))
            kernel32.GlobalUnlock(handle)
            for _ in range(5):
                if user32.OpenClipboard(None):
                    break
                time.sleep(0.05)
            else:
                kernel32.GlobalFree(handle)
                return False
            try:
                user32.EmptyClipboard()
                if not user32.SetClipboardData(13, handle):  # CF_UNICODETEXT
                    kernel32.GlobalFree(handle)
                    return False
            finally:
                user32.CloseClipboard()
            return True
        if sys.platform == "darwin":
            out = subprocess.run(["pbcopy"], input=text, text=True, timeout=2)
            return out.returncode == 0
        for command in (["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
            try:
                out = subprocess.run(command, input=text, text=True, timeout=2)
            except FileNotFoundError:
                continue
            if out.returncode == 0:
                return True
        return False
    except Exception:
        return False


def read_clipboard() -> str:
    """Return the clipboard's text, or '' when it can't be read. Never raises."""
    try:
        if sys.platform.startswith("win"):
            import ctypes

            user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
            user32.GetClipboardData.restype = ctypes.c_void_p
            user32.GetClipboardData.argtypes = [ctypes.c_uint]
            kernel32.GlobalLock.restype = ctypes.c_void_p
            kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
            kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
            if not user32.OpenClipboard(None):
                return ""
            try:
                if not user32.IsClipboardFormatAvailable(13):  # CF_UNICODETEXT
                    return ""
                handle = user32.GetClipboardData(13)
                if not handle:
                    return ""
                ptr = kernel32.GlobalLock(handle)
                if not ptr:
                    return ""
                try:
                    return ctypes.wstring_at(ptr)
                finally:
                    kernel32.GlobalUnlock(handle)
            finally:
                user32.CloseClipboard()
        if sys.platform == "darwin":
            out = subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=1)
            return out.stdout if out.returncode == 0 else ""
        for command in (["wl-paste", "--no-newline"], ["xclip", "-selection", "clipboard", "-o"],
                        ["xsel", "--clipboard", "--output"]):
            try:
                out = subprocess.run(command, capture_output=True, text=True, timeout=1)
            except FileNotFoundError:
                continue
            if out.returncode == 0:
                return out.stdout
        return ""
    except Exception:
        return ""
