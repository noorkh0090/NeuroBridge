"""Terminal front end for the existing Windows live runtime."""
import ctypes as ct
from ctypes import wintypes as wt
from datetime import UTC, datetime
import hashlib
from importlib import import_module
import json
from pathlib import Path
import shutil
import subprocess
import sys
from time import monotonic, sleep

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
nb gaming  Native observation, DXGI stretch, GPU Sharp or FSR 1 (optional RCAS)
nb refs    Optional research snapshots: list, status, missing, verify, restore [ID] [--dry-run]
nb benchmark  Compare Spatial and experimental NPU Detail on one 720p window
nb benchmark --pacing  Compare strict and average cap 30 for each mode
nb benchmark --overlap  Owned 720p fixture, Detail Phase Q1 vs earlier demand Q1/Q2
nb benchmark --performance  Controlled 120 Hz throughput and 60 Hz practical comparison
nb list    List windows without capture
nb check   Check runtime dependencies and Release files
nb build   Configure and build Release targets
nb help    Show this help
Ctrl+Alt+F10 exits capture. Ctrl+C cancels."""


def build_tree(folder):
    """Keep a removed VS installation's cache intact and retain the Release ABI path."""
    cache = folder / "CMakeCache.txt"
    if cache.is_file():
        for line in cache.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("CMAKE_GENERATOR_INSTANCE:"):
                instance = line.partition("=")[2].split(",", 1)[0]
                if instance and not (Path(instance) / "MSBuild/Current/Bin/MSBuild.exe").is_file():
                    return folder / "reconfigured", [f"-DCMAKE_RUNTIME_OUTPUT_DIRECTORY_RELEASE={folder / 'Release'}"]
                break
    return folder, []


def build():
    if not shutil.which("cmake"):
        raise RuntimeError("CMake unavailable. Use a Visual Studio developer terminal with CMake.")
    folder, extra = build_tree(BUILD)
    if not (folder / "CMakeCache.txt").exists():
        subprocess.run(["cmake", "-S", str(ROOT / "experiments/native/cpp"), "-B", str(folder),
                        "-A", "x64", "-DNEUROBRIDGE_CAPTURE_ONLY=ON", *extra], check=True)
    subprocess.run(["cmake", "--build", str(folder), "--config", "Release", "--parallel", "1",
                    "--target", *TARGETS], check=True)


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
    print("Device execution is not tested here. Timed trials use the watchdog.")


def output_size(source, monitor):
    w, h = source
    mw, mh = min(1920, monitor[0]), min(1080, monitor[1])
    return min(mw, (mh*w+h//2)//h), min(mh, (mw*h+w//2)//w)


class Monitor(ct.Structure):
    _fields_ = [("size", wt.DWORD), ("rect", wt.RECT), ("work", wt.RECT), ("flags", wt.DWORD)]


def client_size(hwnd, *, monitor=False):
    user = ct.WinDLL("user32", use_last_error=True)
    dpi = user.SetThreadDpiAwarenessContext
    dpi.argtypes, dpi.restype = [wt.HANDLE], wt.HANDLE
    previous = dpi(-4)  # Per-monitor aware v2 for this thread only.
    if not previous:
        return None
    try:
        if monitor:
            nearest = user.MonitorFromWindow
            nearest.restype = wt.HANDLE
            handle = nearest(wt.HWND(hwnd), 0)
            info = Monitor(ct.sizeof(Monitor))
            if not handle or not user.GetMonitorInfoW(wt.HANDLE(handle), ct.byref(info)):
                raise ValueError("Cannot determine source monitor.")
            return info.rect.right - info.rect.left, info.rect.bottom - info.rect.top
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
    print("\n  #  Client       Title")
    for n, (hwnd, _, title, size) in enumerate(rows, 1):
        print(f"{n:3}  {dims(size):12} {title} [{hwnd:#x}]")
    return rows


def inspect_source(live, row):
    hwnd, pid, _, client = row
    selection = live.window_selection
    if selection.identity(hwnd) != pid or client_size(hwnd) != client or not client:
        raise ValueError("Source changed or unavailable. Refresh the list.")
    size, surface, crop = selection.source_geometry(RELEASE / "native_window_capture.exe", hwnd, pid)
    if size != client:
        raise ValueError("Client changed during selection. Refresh the list.")
    print(f"Client: {dims(client)} | WGC: {dims(surface)} | Crop: {dims(crop[2:])}")
    if client not in live.GAME_SIZES:
        raise ValueError("Unsupported client size. Choose " + ", ".join(map(dims, live.GAME_SIZES)))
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
    print("Legacy research only | ESPCN fixed 2x | NPU")
    print("1 Standard   Experimental: 2 Fused Color  3 Direct BGR  4 Combined")
    preset = list(PRESETS)[int(choose("Mode", ("1", "2", "3", "4"))) - 1]
    cap = choose("FPS 30/45/60/0 (uncapped)", ("30", "45", "60", "0"))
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
    if choose("Experimental early admission y/n", ("n", "y")) == "y":
        args.append("--early-admission")
    return args


def game(live, row):
    hwnd, pid, _, size = row
    if size not in live.GAME_SIZES:
        raise ValueError("Unsupported client. Choose " + ", ".join(map(dims, live.GAME_SIZES)))
    display = client_size(hwnd, monitor=True)
    if not display:
        raise ValueError("Cannot inspect monitor DPI.")
    final = output_size(size, display)
    print(f"Source {dims(size)} | Monitor {dims(display)} | Display limit {dims(final)}")
    if final[0] <= size[0] or final[1] <= size[1]:
        mode = "1"
    else:
        print("1 Native / Bypass   2 Spatial GPU   3 NPU Detail Balanced Q1   4 NPU Detail Performance Q2   5 Advanced")
        mode = choose("Mode", ("2", "1", "3", "4", "5"))
    if mode == "1":
        print(f"Native {dims(size)} | No capture, scaling, queue, cap or presentation.")
        return None
    if mode in ("3", "4") and size != (1280, 720):
        raise ValueError("NPU Detail requires 1280x720. No native fractional NPU model or fallback.")
    if mode == "5" and size not in live.FUSED_SIZES:
        raise ValueError("Legacy research in nb supports only 1280x720 and 1600x900.")
    inspect_source(live, row)
    if mode == "5":
        print(f"Legacy inference {dims(size)} | reconstruction {dims(size, 2)} | display {dims(final)}")
        return configure(hwnd, size)
    depth = 2 if mode == "4" else 1
    if mode in ("3", "4"):
        print("NPU Detail | inference 640x360 | blend 1280x720 | DXGI", dims(final), f"| Q{depth}")
    else:
        print(f"D3D11/DXGI stretch | GPU copy {dims(size)} | inference none | reconstruction none | "
              f"display {dims(final)} | Q1")
    cap = choose("Cap 30/45/60/0 (uncapped research)", ("30", "45", "60", "0"))
    duration = choose("Seconds 10/30/60/c (continuous)", ("10", "30", "60", "c"))
    if mode == "2":
        return trial_args(row, "spatial", cap, duration)
    return trial_args(row, "detail", cap, duration) + detail_options(depth)


def detail_options(depth):
    return ["--phase-pacing", "--overlap-demand", "--queue-depth", str(depth), "--fresh-input"]


def trial_args(row, mode, cap="30", duration="10"):
    return ["--window-handle", str(row[0]), "--input-resolution", dims(row[3]), "--" + mode,
            "--processing-cap", cap, "--stats"] + (["--continuous"] if duration == "c" else ["--seconds", duration])


def overlap_benchmark(live, root=ROOT / "results", trial=None):
    binaries(False)
    source_rate = trial["source_hz"] if trial else 60
    logging = ["--paint-log", "--output-dir", str(root / "source")] if trial else []
    source = subprocess.Popen([str(RELEASE / "native_window_capture.exe"), "--fixture-source",
                               "--width", "1280", "--height", "720", "--fps", str(source_rate), "--seconds", "90" if trial else "150", *logging])
    hwnd = None
    try:
        deadline = monotonic() + 12
        while monotonic() < deadline and source.poll() is None:
            for handle, pid, title in live.window_selection.visible_windows():
                if pid == source.pid and title == "NeuroBridge capture test":
                    hwnd = handle
                    row = (hwnd, pid, title, client_size(hwnd))
                    return compare(live, root, row, fixture=source, trial=trial)
            sleep(0.1)
        raise RuntimeError(f"Controlled fixture unavailable (exit {source.poll()}).")
    finally:
        if source.poll() is None:
            try:
                if hwnd and live.window_selection.identity(hwnd) == source.pid:
                    ct.WinDLL("user32").PostMessageW(wt.HWND(hwnd), 0x0010, 0, 0)  # WM_CLOSE
            except (ValueError, OSError):
                pass  # Already closing. Wait for the owned process below.
            try:
                source.wait(timeout=3)
            except subprocess.TimeoutExpired:
                source.terminate()
                source.wait(timeout=3)
        if trial and source.returncode and sys.exc_info()[0] is None:
            raise RuntimeError(f"Controlled source stopped with exit {source.returncode}.")


def benchmark(live, root=ROOT / "results", pacing=False):
    rows = listing(live.window_selection)
    if not rows:
        raise ValueError("No visible sources.")
    value = input("720p window number (q cancels) > ").strip()
    if value.lower() == "q":
        return 130
    if not value.isascii() or not value.isdecimal() or not 1 <= int(value) <= len(rows):
        raise ValueError("Invalid window number.")
    return compare(live, root, rows[int(value)-1], pacing)


def compare(live, root, row, pacing=False, fixture=None, trial=None):
    if row[3] != (1280, 720):
        raise ValueError("Matched comparison requires a 1280x720 client.")
    monitor = client_size(row[0], monitor=True)
    if not monitor or output_size(row[3], monitor) != (1920, 1080):
        raise ValueError("Comparison requires a monitor supporting 1920x1080 output.")
    binaries(False)
    cap = trial["cap"] if trial else 30
    if trial:
        print("Controlled", trial)
    elif fixture:
        print("Controlled Detail Phase | baseline Q1 then overlap Q1 and Q2 | 30/s | 10s each")
    else:
        print("Spatial then experimental NPU Detail | 720p -> 1080p | Q1 cap 30 | 10s each")
    if pacing:
        print("Four cases: strict then average cap for each mode. Average allows shorter intervals.")
    print("Keep the same scene active. Ctrl+Alt+F10 exits capture. Ctrl+C cancels.")
    if not fixture and choose("Start after qualification? n/y", ("n", "y")) != "y":
        return 130
    now = datetime.now(UTC)
    folder = root / f"comparison_{now:%Y%m%dT%H%M%S.%fZ}"
    folder.mkdir(parents=True)
    path = folder / "comparison.json"
    report = dict(started_utc=now.isoformat(), source_wh=row[3], display_wh=[1920, 1080],
                  cap=cap, queue_depth=None if fixture else 1, seconds=10, status="incomplete", cases=[])

    def save():
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8")
        tmp.replace(path)

    print("Comparison:", path)
    try:
        policies = ("strict", "phase") if pacing else ("strict",)
        cases = [(m, p, 1, False) for m in ("spatial", "detail") for p in policies]
        if fixture:
            cases = [("detail", "phase", 1, False), ("detail", "phase", 1, True), ("detail", "phase", 2, True)]
        if trial:
            cases = [(trial["mode"], "phase" if cap else "uncapped", trial["depth"], trial["mode"]=="detail")]
        for mode, policy, depth, overlap in cases:
            if report["cases"]:
                print("25 second cooldown. Keep the source active.", flush=True)
                if fixture:
                    try:
                        fixture.wait(timeout=25)
                    except subprocess.TimeoutExpired:
                        pass  # Successful cooldown with the fixture still running.
                    else:
                        raise RuntimeError(f"Fixture stopped during cooldown (exit {fixture.returncode}).")
                else:
                    sleep(25)
            inspect_source(live, row)
            if client_size(row[0], monitor=True) != monitor:
                raise ValueError("Monitor changed. Comparison stopped.")
            dest = folder / (f"{mode}_{policy}" if pacing else mode)
            options = ["--phase-pacing"] if policy == "phase" else []
            if fixture:
                dest = folder / (f"overlap_q{depth}" if overlap else "baseline_q1")
                options += ["--queue-depth", str(depth)]
                if overlap:
                    options.append("--overlap-demand")
            if trial:
                dest = folder / "session"
                options = detail_options(depth) if overlap else ["--phase-pacing"]
            case = dict(mode=mode, policy=policy, queue_depth=depth, overlap_demand=overlap, status="incomplete")
            report["cases"].append(case)
            save()
            try:
                code = live.main(trial_args(row, mode, str(cap)) + options + ["--output-dir", str(dest)], selected_owner=row[1])
                case["exit_code"] = code
            finally:
                files = list(dest.glob("external_window_*/metrics.json"))
                try:
                    data = json.loads(files[0].read_text(encoding="utf8")) if len(files) == 1 else None
                except (OSError, ValueError):
                    data = None
                if isinstance(data, dict):
                    case["record"] = files[0].relative_to(folder).as_posix()
                    for key in ("status", "thermal_screen", "session", "execution_devices", "verification",
                                "scaling", "postprocessing", "compilation_ms", "warmup_ms", "presentation",
                                "model_sha256", "processing_cap", "input_age_limit_ms", "drop_breakdown", "error"):
                        if key in data:
                            case[key] = data[key]
                else:
                    from session_report import recover
                    children = list(dest.glob("external_window_*"))
                    if len(children) == 1:
                        case["session"] = recover(children[0], {"mode": mode})
                save()
            session = case.get("session", {})
            if (code or (fixture and fixture.poll() is not None) or case["status"] != "completed" or not session.get("useful_fps")
                    or session.get("display_wh") != report["display_wh"]
                    or (mode == "detail" and not case.get("verification"))):
                print("Comparison incomplete. Inspect the saved case before continuing.")
                return code or 1
        report["status"] = "completed"
        return 0
    except KeyboardInterrupt:
        report["status"] = "interrupted"
        raise
    finally:
        save()


def performance_plan():
    for cap in (30, 45, 60, 0):
        yield dict(category="throughput", source_hz=120, mode="detail", depth=2, cap=cap)
    for mode, depth in (("spatial", 1), ("detail", 1), ("detail", 2)):
        yield dict(category="practical", source_hz=60, mode=mode, depth=depth, cap=30)


def collect_case(folder, trial):
    reports = list(folder.glob("comparison_*/comparison.json"))
    if not reports:
        return
    record = json.loads(reports[0].read_text(encoding="utf8"))
    if not record["cases"]:
        return
    trial.update(record["cases"][0])
    session = trial.get("session") or {}
    trial["wgc_fps"] = session.get("capture_fps")
    trial["paint_fps"] = None
    if "record" not in trial:
        return
    raw = reports[0].parent / trial["record"]
    trial["record"] = raw.relative_to(folder.parent).as_posix()
    logs = list((folder/"source").glob("window_capture_*.json"))
    captures = list(raw.parent.glob("window_capture_*.json"))
    if len(logs) == len(captures) == 1 and session.get("elapsed_s"):
        paints = json.loads(logs[0].read_text())["paint_return_qpc_s"]
        start = json.loads(captures[0].read_text())["measurement_start_qpc_seconds"]
        seconds = session["elapsed_s"]
        trial["paint_fps"] = sum(start <= t < start+seconds for t in paints)/seconds


def performance(live, root=ROOT / "results"):
    now = datetime.now(UTC)
    folder = root / f"performance_{now:%Y%m%dT%H%M%S.%fZ}"
    folder.mkdir(parents=True)
    path = folder / "comparison.json"
    report = dict(status="incomplete", started_utc=now.isoformat(), seconds=10,
                  source_wh=[1280,720], display_wh=[1920,1080], cases=[])
    print("Performance report:", path, flush=True)

    def save():
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf8")
        tmp.replace(path)

    try:
        for index, trial in enumerate(performance_plan()):
            if index:
                print("25 second cooldown. Ctrl+C cancels.", flush=True)
                sleep(25)
            dest = folder / f"{index+1}_{trial['category']}"
            report["cases"].append(trial)
            save()
            try:
                code = overlap_benchmark(live, dest, trial)
            finally:
                collect_case(dest, trial)
                save()
            if code or trial.get("status") != "completed" or not trial.get("paint_fps"):
                return code or 1
        report["status"] = "completed"
        return 0
    except KeyboardInterrupt:
        report["status"] = "interrupted"
        raise
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        report["error"] = str(error)
        raise
    finally:
        save()


def menu(live):
    next_start = 0
    print("NeuroBridge | Max 1080p | Ctrl+Alt+F10 exits capture | q quits")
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
            args = game(live, row)
            if args is None:
                return 0
        except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as error:
            print(error)
            continue
        if "--spatial" not in args:
            binaries("--fused-color" in args)
        if "--continuous" not in args and monotonic() < next_start:
            print("Wait for the 25-second cooldown before another trial.")
            continue
        if choose("Start session? n/y" if "--continuous" in args else "Start after qualification? n/y", ("n", "y")) == "n":
            continue
        code = live.main(args, selected_owner=row[1])
        if code:
            return code
        if "--continuous" not in args:
            next_start = monotonic() + 25


def main(argv):
    try:
        if argv in (["help"], ["--help"], ["-h"]):
            print(HELP)
        elif argv == ["build"]:
            build()
        elif argv == ["benchmark", "--performance"]:
            return performance(import_module("08_live_upscaling"))
        elif argv == ["benchmark", "--overlap"]:
            return overlap_benchmark(import_module("08_live_upscaling"))
        elif argv in (["benchmark"], ["benchmark", "--pacing"]):
            return benchmark(import_module("08_live_upscaling"), pacing=len(argv) == 2)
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
