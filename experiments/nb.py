"""Terminal front end for the existing Windows live runtime."""
import ctypes as ct
from ctypes import wintypes as wt
import hashlib
from importlib import import_module
import json
from pathlib import Path
import shutil
import subprocess
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
RELEASE = BUILD / "Release"
TARGETS = ("native_window_capture", "native_window_present", "fused_color_test")
PRESETS = {
    "Standard": (),
    "Fused Color": ("--fused-color",),
    "Direct BGR": ("--direct-bgr",),
    "Combined": ("--fused-color", "--direct-bgr"),
}
HELP = """nb         Select a visible window and start a session
nb list    List windows without capture
nb check   Check runtime dependencies and Release files
nb build   Configure and build Release targets
nb help    Show this help
Ctrl+Alt+F10 exits capture. Ctrl+C cancels."""


def build():
    if not shutil.which("cmake"):
        raise RuntimeError("CMake unavailable. Use a Visual Studio developer terminal with CMake.")
    if not (BUILD / "CMakeCache.txt").exists():
        subprocess.run(["cmake", "-S", str(ROOT / "experiments/native/cpp"), "-B", str(BUILD),
                        "-A", "x64", "-DNEUROBRIDGE_CAPTURE_ONLY=ON"], check=True)
    subprocess.run(["cmake", "--build", str(BUILD), "--config", "Release", "--target", *TARGETS], check=True)


def binaries(fused):
    files = [RELEASE / (name + ".exe") for name in TARGETS[:2]]
    if fused:
        files.append(RELEASE / "fused_color_test.dll")
    missing = [p.name for p in files if not p.is_file() or not p.stat().st_size]
    if missing:
        raise RuntimeError("Missing or empty: " + ", ".join(missing) + ". Run nb build.")


def check(live):
    print("Python", sys.version.split()[0], "| OpenVINO", live.ov.__version__,
          "| OpenCV", live.cv2.__version__, "| NumPy", live.np.__version__)
    binaries(True)
    directory = live.image.MODEL_DIR
    meta = json.loads((directory / "provenance.json").read_text())
    if hashlib.sha256((directory / meta["file"]).read_bytes()).hexdigest() != meta["sha256"]:
        raise RuntimeError("Restore the pinned ESPCN model. SHA-256 mismatch.")
    live.load_fused_kernel()
    print("Release executables present | ESPCN hash OK | Fused DLL and SIMD OK")
    print("NPU execution and watchdog are checked at session start.")


def client_size(hwnd):
    user = ct.WinDLL("user32", use_last_error=True)
    dpi = user.SetThreadDpiAwarenessContext
    dpi.argtypes, dpi.restype = [wt.HANDLE], wt.HANDLE
    previous = dpi(-4)  # Per-monitor aware v2 for this thread only.
    if not previous:
        return None
    try:
        rect = wt.RECT()
        if user.GetClientRect(wt.HWND(hwnd), ct.byref(rect)) and rect.right > 0 and rect.bottom > 0:
            return rect.right, rect.bottom
    finally:
        if not dpi(previous):
            raise ct.WinError(ct.get_last_error())


def dims(size, scale=1):
    return f"{size[0]*scale}x{size[1]*scale}" if size else "n/a"


def listing(selection):
    rows = [(hwnd, pid, title, client_size(hwnd)) for hwnd, pid, title in selection.visible_windows()]
    print("\n  #  Client       2x estimate   Title")
    for n, (hwnd, _, title, size) in enumerate(rows, 1):
        print(f"{n:3}  {dims(size):12} {dims(size, 2):13} {title} [{hwnd:#x}]")
    return rows


def inspect_source(live, row):
    hwnd, pid, _, client = row
    selection = live.window_selection
    if selection.identity(hwnd) != pid or client_size(hwnd) != client or not client:
        raise ValueError("Source changed or unavailable. Refresh the list.")
    size, surface, crop = selection.source_geometry(RELEASE / "native_window_capture.exe", hwnd, pid)
    if size != client:
        raise ValueError("Client changed during selection. Refresh the list.")
    print(f"Client: {dims(client)} | WGC: {dims(surface)} | Crop: {dims(crop[2:])} | Output: {dims(size, 2)}")
    if client not in live.FUSED_SIZES:
        raise ValueError("Unsupported client size. Choose " + ", ".join(map(dims, live.FUSED_SIZES)))
    return client


def choose(prompt, options):
    while True:
        value = input(prompt + " [" + options[0] + "] > ").strip().lower()
        if value == "q":
            raise KeyboardInterrupt
        if not value or value in options:
            return value or options[0]
        print("Choose " + ", ".join(options) + " or q to quit.")


def configure(hwnd, size):
    print("1 Standard   Experimental: 2 Fused Color  3 Direct BGR  4 Combined")
    preset = list(PRESETS)[int(choose("Mode", ("1", "2", "3", "4"))) - 1]
    cap = choose("FPS 30/45/0 (uncapped)", ("30", "45", "0"))
    depth = choose("Queue 1/2", ("1", "2"))
    duration = choose("Seconds 10/30/60/c (continuous)", ("10", "30", "60", "c"))
    stats = choose("Detailed stats y/n", ("y", "n"))
    print(f"NPU | {preset} | {dims(size)} -> {dims(size, 2)} | Q{depth} | "
          f"{cap if cap != '0' else 'uncapped'} | {duration+'s' if duration != 'c' else 'continuous'}")
    args = ["--window-handle", str(hwnd), "--input-resolution", dims(size),
            "--processing-cap", cap, "--queue-depth", depth, *PRESETS[preset]]
    args += ["--continuous"] if duration == "c" else ["--seconds", duration]
    if stats == "y":
        args.append("--stats")
    return args


def menu(live):
    binaries(False)
    next_start = 0
    print("NeuroBridge | Intel NPU | Ctrl+Alt+F10 exits capture | q quits")
    while True:
        rows = listing(live.window_selection)
        value = input("Window number / r refresh / q quit > ").strip().lower()
        if value == "q":
            return 0
        if value == "r":
            continue
        if not value.isascii() or not value.isdecimal() or len(value) > 6 or not 1 <= int(value) <= len(rows):
            print("Invalid window number.")
            continue
        row = rows[int(value)-1]
        try:
            size = inspect_source(live, row)
        except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as error:
            print(error)
            continue
        args = configure(row[0], size)
        binaries("--fused-color" in args)
        if monotonic() < next_start:
            print("Wait for the 25-second cooldown before another trial.")
            continue
        if choose("Start after qualification? n/y", ("n", "y")) == "n":
            continue
        code = live.main(args, selected_owner=row[1])
        if code:
            return code
        next_start = monotonic() + 25


def main(argv):
    try:
        if argv in (["help"], ["--help"], ["-h"]):
            print(HELP)
        elif argv == ["build"]:
            build()
        elif argv == ["list"]:
            listing(import_module("window_selection"))
        elif argv == ["check"]:
            check(import_module("08_live_upscaling"))
        elif not argv:
            return menu(import_module("08_live_upscaling"))
        else:
            print(HELP, file=sys.stderr)
            return 2
        return 0
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled.")
        return 130
    except ImportError as error:
        print(f"{error}. Use the project Python environment.", file=sys.stderr)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
