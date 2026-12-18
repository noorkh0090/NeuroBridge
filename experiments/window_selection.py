"""Select a local top-level window without acquiring any capture surfaces."""

import ctypes as ct
from ctypes import wintypes as wt
import json
import subprocess

from windows_telemetry import bind

user = ct.WinDLL("user32", use_last_error=True)
WindowCallback = ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
enum_windows = bind(user, "EnumWindows", wt.BOOL, WindowCallback, wt.LPARAM)
visible = bind(user, "IsWindowVisible", wt.BOOL, wt.HWND)
iconic = bind(user, "IsIconic", wt.BOOL, wt.HWND)
get_class = bind(user, "GetClassNameW", ct.c_int, wt.HWND, wt.LPWSTR, ct.c_int)
get_title = bind(user, "GetWindowTextW", ct.c_int, wt.HWND, wt.LPWSTR, ct.c_int)
get_pid = bind(user, "GetWindowThreadProcessId", wt.DWORD, wt.HWND, ct.POINTER(wt.DWORD))
get_ancestor = bind(user, "GetAncestor", wt.HWND, wt.HWND, wt.UINT)
EXCLUDED_CLASSES = {"NeuroBridgeESPCNOutput", "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}


def identity(hwnd):
    """Return the current owner PID of an eligible window."""
    name = ct.create_unicode_buffer(256)
    pid = wt.DWORD()
    if (not visible(hwnd) or iconic(hwnd) or get_ancestor(hwnd, 2) != hwnd
            or not get_class(hwnd, name, len(name))
            or name.value in EXCLUDED_CLASSES or not get_pid(hwnd, ct.byref(pid))):
        raise ValueError("Select a visible top-level application window separate from the NeuroBridge output.")
    return pid.value


def visible_windows():
    windows = []

    @WindowCallback
    def collect(hwnd, _):
        try:
            pid = identity(hwnd)
        except ValueError:
            return True
        name = ct.create_unicode_buffer(1024)
        # Never offer a truncated prefix as an exact title match.
        if 0 < get_title(hwnd, name, len(name)) < len(name) - 1:
            title = "".join(ch if ch.isprintable() else " " for ch in name.value).strip()
            if title:
                windows.append((hwnd, pid, title))
        return True

    if not enum_windows(collect, 0):
        error = ct.get_last_error()
        if error:
            raise ct.WinError(error)
        raise RuntimeError("Cannot enumerate windows. Run from an interactive Windows desktop.")
    if not windows:
        raise RuntimeError("No eligible titled windows are visible on this desktop.")
    return windows


def titled_window(title):
    matches = [(hwnd, pid) for hwnd, pid, name in visible_windows()
               if name.casefold() == title.strip().casefold()]
    if len(matches) != 1:
        raise ValueError("Expected one exact visible title. Check --list-windows for missing or duplicate names.")
    hwnd, pid = matches[0]
    if identity(hwnd) != pid:
        raise ValueError("The selected window changed owner.")
    return hwnd, pid


def choose_window():
    windows = visible_windows()
    for index, (_, _, title) in enumerate(windows, 1):
        print(f"{index:>3}  {title}")
    try:
        selected = input("Select a source window by number (Enter cancels): ").strip()
    except EOFError:
        raise KeyboardInterrupt from None
    if not selected:
        raise KeyboardInterrupt
    if not selected.isascii() or not selected.isdecimal() or not 1 <= int(selected) <= len(windows):
        raise ValueError("Choose a number from the source-window list.")
    hwnd, pid, _ = windows[int(selected) - 1]
    if identity(hwnd) != pid:
        raise ValueError("The selected window changed owner. Select it again.")
    return hwnd, pid


def source_geometry(executable, hwnd, pid):
    result = subprocess.run([str(executable.resolve()), "--window-handle", str(hwnd),
                             "--window-pid", str(pid), "--window-info"],
                            capture_output=True, text=True, timeout=5, check=False)
    if result.returncode:
        detail = result.stderr.strip()
        raise RuntimeError(f"Windows Graphics Capture could not inspect the selected window. {detail}")
    return validate_geometry(json.loads(result.stdout))


def validate_geometry(info):
    try:
        w, h = info["resolution_wh"]
        cw, ch = info["client_wh"]
        x, y, width, height = info["crop_xywh"]
    except (KeyError, TypeError, ValueError) as error:
        raise RuntimeError("Missing capture geometry. Run nb build.") from error
    if (not all(type(v) is int for v in (w, h, cw, ch, x, y, width, height))
            or min(x, y) < 0 or min(cw, ch) <= 0 or (width, height) != (cw, ch)
            or x + width > w or y + height > h):
        raise ValueError("Invalid client crop bounds. Restore the source and select it again.")
    return (cw, ch), (w, h), (x, y, width, height)


def source_size(executable, hwnd, pid):
    return source_geometry(executable, hwnd, pid)[0]
