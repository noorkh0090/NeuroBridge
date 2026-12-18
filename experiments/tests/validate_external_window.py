"""Short hardware validation using only a separately owned animated fixture."""

import argparse
from contextlib import redirect_stdout
from ctypes import wintypes as wt
from datetime import UTC, datetime
from importlib import import_module
import json
from io import StringIO
from pathlib import Path
from queue import Empty, Queue
import signal
import subprocess
import sys
from threading import Thread
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
live = import_module("08_live_upscaling")
from window_selection import identity, user

post = live.bind(user, "PostMessageW", wt.BOOL, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
find = live.bind(user, "FindWindowW", wt.HWND, wt.LPCWSTR, wt.LPCWSTR)
position = live.bind(user, "SetWindowPos", wt.BOOL, wt.HWND, wt.HWND, wt.INT, wt.INT, wt.INT, wt.INT, wt.UINT)
foreground = live.bind(user, "GetForegroundWindow", wt.HWND)


class GuiThreadInfo(live.ct.Structure):
    _fields_ = [("size", wt.DWORD), ("flags", wt.DWORD), ("active", wt.HWND), ("focus", wt.HWND),
                ("other_windows", wt.HWND * 4), ("caret", wt.RECT)]


gui_info = live.bind(user, "GetGUIThreadInfo", wt.BOOL, wt.DWORD, live.ct.POINTER(GuiThreadInfo))


def verify_fixture_pixels(path, shape):
    """Decode the source fixture's own marker independently of the live frame IDs."""
    sample = live.cv2.imread(str(path), live.cv2.IMREAD_COLOR)
    assert sample is not None and sample.shape == shape
    values = [int(sample[110, 2 * (12 + 12 * bit)].sum()) for bit in range(32)]
    assert all(value < 189 or value > 576 for value in values)
    marker = sum((value > 576) << bit for bit, value in enumerate(values))
    fixture_id = marker & 0xffff
    assert marker >> 16 == (~fixture_id & 0xffff)
    return fixture_id


def run(args):
    if not __debug__:
        raise RuntimeError("Validation requires enabled assertions.")
    if args.candidate != "control" and args.case != "sustained":
        raise ValueError("Candidate comparisons require the sustained case.")
    odd = args.case == "odd"
    width, height, depth = (481, 271, 2) if odd else (640, 360, 1)
    sustained = args.case == "sustained"
    if sustained:
        width, height, depth = args.width, args.width * 9 // 16, args.depth
    seconds = args.duration if sustained else 3
    before = set(args.output_dir.glob("external_window_*"))
    fixture = subprocess.Popen([str(args.capture.resolve()), "--fixture-source", "--width", str(width),
                                "--height", str(height), "--fps", "60" if odd or sustained else "30",
                                "--seconds", str(seconds + 18),
                                "--output-dir", str(args.output_dir)],
                               text=True, stdout=subprocess.PIPE)
    ready = Queue()
    Thread(target=lambda: ready.put(fixture.stdout.readline()), daemon=True).start()
    hwnd = None
    actions = []
    try:
        try:
            announcement = ready.get(timeout=8)
        except Empty:
            raise RuntimeError("Controlled fixture did not announce its HWND.") from None
        if not announcement.startswith("Fixture HWND: "):
            status = fixture.wait(timeout=2)
            if status in (3, 4):
                return status
            raise RuntimeError("Controlled fixture did not start.")
        hwnd = int(announcement.split(": ")[1])
        assert fixture.pid == identity(hwnd)
        argv = ["08_live_upscaling.py", "--capture-exe", str(args.capture), "--presenter-exe", str(args.presenter),
                "--window-handle", str(hwnd), "--queue-depth", str(depth), "--seconds", str(seconds),
                "--processing-cap", str(args.processing_cap),
                "--output-dir", str(args.output_dir)]
        if args.case in ("normal", "odd", "chooser"):
            argv += ["--sample-image"]
        if args.candidate != "control":
            argv.extend("--" + flag for flag in args.candidate.split("+"))
        if sustained and args.borderless:
            argv.append("--borderless")
        if args.case in ("minimize", "interrupt"):
            index = argv.index("--seconds")
            del argv[index:index + 2]
            argv.append("--continuous")
            if args.case == "minimize":
                argv.append("--borderless")
        if args.case == "chooser":
            position_of_handle = argv.index("--window-handle")
            argv[position_of_handle:position_of_handle + 2] = ["--select-window"]
        if args.case == "mismatch":
            argv += ["--size", "512x288"]
        original = live.Pipeline.finish
        validate = live.Pipeline.validate_references

        def independent(pipeline, guard, stop):
            checks = validate(pipeline, guard, stop)
            # Repeat experiment 06's blocking path with separate storage and request.
            if sustained:
                request = pipeline.slots[0].request.get_compiled_model().create_infer_request()
                for check, (source, expected) in zip(checks, pipeline.references, strict=True):
                    guard.read()
                    guard.check()
                    if stop.is_set():
                        raise KeyboardInterrupt
                    buffers = live.image.OptimizedBuffers(source.copy())
                    request.set_input_tensor(buffers.input_tensor)
                    request.set_output_tensor(buffers.output_tensor)
                    buffers.preprocess()
                    request.infer()
                    buffers.postprocess()
                    guard.read()
                    guard.check()
                    assert live.np.array_equal(buffers.pixels, expected)
                    check["independent_synchronous_match"] = True
            return checks

        def finish(pipeline, *values):
            original(pipeline, *values)
            if (args.case in ("minimize", "interrupt") or (sustained and args.borderless)) and (
                    pipeline.finished in (12, 90) or pipeline.finished % 300 == 0):
                info = GuiThreadInfo(size=live.ct.sizeof(GuiThreadInfo))
                focused = bool(info.focus == hwnd) if gui_info(0, live.ct.byref(info)) else None
                actions.append(dict(completed=pipeline.finished, source_foreground=foreground() == hwnd,
                                    source_keyboard_focus=focused))
                if sustained:
                    output = find("NeuroBridgeESPCNOutput", None)
                    owner = wt.DWORD()
                    assert output and live.window_selection.get_pid(output, live.ct.byref(owner))
                    assert owner.value == pipeline.presenter.process.pid
                    style = live.bind(user, "GetWindowLongW", wt.LONG, wt.HWND, wt.INT)(output, -16)
                    actions[-1]["borderless"] = bool(style & 0x80000000 and not style & 0x00C00000)
            if pipeline.finished != (90 if args.case in ("minimize", "interrupt") else 12):
                return
            if args.case in ("normal", "odd", "chooser", "output-close"):
                output = find("NeuroBridgeESPCNOutput", None)
                pid = wt.DWORD()
                assert output and live.window_selection.get_pid(output, live.ct.byref(pid))
                assert pid.value == pipeline.presenter.process.pid
                try:
                    identity(output)
                except ValueError:
                    actions.append("recursive_target_rejected")
                else:
                    raise AssertionError("The presenter was accepted as a capture source.")
                if args.case == "chooser":
                    title = live.ct.create_unicode_buffer(512)
                    assert live.window_selection.get_title(output, title, len(title))
                    assert all(word in title.value for word in ("NPU", "Ready", "Submit", "Skipped", "Dequeue"))
                    actions.append("output_status_visible")
                    assert position(output, None, 0, 0, 840, 520, 0x0016)
                    actions.append("output_resized")
                if args.case == "output-close":
                    assert post(output, 0x0010, 0, 0)
                    actions.append("output_closed")
            elif args.case in ("resize", "source-close"):
                assert identity(hwnd) == fixture.pid
                if args.case == "resize":
                    assert position(hwnd, None, 0, 0, 670, 380, 0x0016)
                    actions.append("source_resized")
                else:
                    assert post(hwnd, 0x0010, 0, 0)
                    actions.append("source_closed")
            elif args.case == "minimize":
                assert identity(hwnd) == fixture.pid
                assert post(hwnd, 0x0112, 0xF020, 0)
                actions.append("source_minimized")
            elif args.case == "interrupt":
                signal.raise_signal(signal.SIGINT)
                actions.append("sigint")

        choose = live.window_selection.choose_window

        def choose_only_fixture():
            titles = StringIO()

            def answer(_prompt):
                lines = [line.split(maxsplit=1) for line in titles.getvalue().splitlines()]
                choice, = [number for number, title in lines if title == "NeuroBridge capture test"]
                return choice

            with redirect_stdout(titles), patch("builtins.input", answer):
                chosen = choose()
            if chosen != (hwnd, fixture.pid):
                raise RuntimeError("The chooser did not resolve the controlled fixture's exact HWND and owner.")
            actions.append("interactive_chooser_selected_owned_fixture")
            return chosen

        children = []
        spawn = subprocess.Popen

        def track(*values, **options):
            child = spawn(*values, **options)
            children.append(child)
            return child

        with (patch.object(sys, "argv", argv), patch.object(live.Pipeline, "finish", finish),
              patch.object(live.Pipeline, "validate_references", independent),
              patch.object(subprocess, "Popen", track),
              patch.object(live.window_selection, "choose_window", choose_only_fixture)):
            status = live.main()
        assert all(child.poll() is not None for child in children)
        actions.append("live_children_exited")
        if status in (3, 4):
            return status
        directory, = set(args.output_dir.glob("external_window_*")) - before
        report = json.loads((directory / "metrics.json").read_text())
        if args.case == "mismatch":
            assert status == 1 and "requested static size must match" in report["error"]
            assert not (directory / "presentation.json").exists()
        elif args.case in ("output-close", "interrupt"):
            assert status == 130 and report["status"] == "interrupted"
            assert report["stop_reason"] == ("output_window_closed" if args.case == "output-close" else "user_interrupted")
            capture, = directory.glob("window_capture_*.json")
            assert json.loads(capture.read_text())["status"] == "interrupted"
        else:
            assert status == {"resize": 5, "minimize": 7}.get(args.case, 0)
            assert report["status"] == {"resize": "source_resized", "source-close": "source_closed", "minimize": "source_unavailable"}.get(args.case, "completed")
            assert report["execution_devices"] == ["NPU.0"]
            assert report["accepted_markers"] == report["completed_markers"] == sorted(set(report["completed_markers"]))
            assert report["unique_captured"] is None and report["capture_sequence_count"] > 0
            assert report["latency_ms"]["frame_age_at_output_ready"] is None
            assert report["verification"] and all(v["max_abs_pixel_difference"] == 0 for v in report["verification"])
            native = json.loads((directory / "presentation.json").read_text())
            assert native["backbuffer_wh"] == [width * 2, height * 2]
            assert native["fixture_marker_validation"] is None
            assert native["latency_ms"]["paint_to_present_return"] is None
            if sustained:
                assert report["early_admission"] == (args.candidate == "early-admission")
                assert report["mailbox_format"] == ("BGR24-v1" if "direct-bgr" in args.candidate else "RGB24")
                assert report["postprocessing"] == ("fused_color" if "fused-color" in args.candidate else "lut_merge_add")
                assert report["seconds"] == seconds and report["processing_fps"] > 0
                assert report["processing_cap"] == args.processing_cap
                if args.processing_cap:
                    assert report["accepted"] <= seconds * args.processing_cap + 1
                assert report["capture_sequence_count"] == report["accepted"] + report["dropped_before_accept"]
                assert report["completed"] == report["presentation"]["submitted"] + report["presentation"]["dropped"]
                assert report["completed_in_window"] > 0 and len(report["verification"]) == 2
                assert all(v["independent_synchronous_match"] for v in report["verification"])
                assert report["dxgi_submissions_per_second"] > 0
                assert report["physical_display_fps"] is None
                assert report["completed"] == report["accepted"]
                assert native["submitted_for_presentation"] == report["presentation"]["submitted"]
                assert report["python_resource_usage"]["samples"]
                actions.append("sustained_accounting_checked")
                if args.borderless:
                    checks = [a for a in actions if isinstance(a, dict)]
                    assert checks and all(a["source_foreground"] and a["source_keyboard_focus"]
                                          and a["borderless"] for a in checks), checks
            if args.case == "chooser":
                assert native["client_size_changes"] >= 1
            if args.case == "resize":
                # This harness can be DPI-virtualized. Verify the new physical
                # content size through WGC instead of treating Win32 coordinates as pixels.
                assert report["changed_source_wh"] != [width, height]
                assert tuple(report["changed_source_wh"]) == live.window_selection.source_size(
                    args.capture, hwnd, fixture.pid)
            if args.case in ("normal", "odd", "chooser"):
                assert native["snapshot_gpu_readback_equal"] is True
                assert report["sample_image"]["matches_sequential"] is True
                fixture_id = verify_fixture_pixels(directory / "output-sample.bmp", (height * 2, width * 2, 3))
                actions.append(f"independent_fixture_marker_{fixture_id}")
        with (directory / "validation.json").open("x", encoding="utf-8") as stream:
            json.dump({"timestamp_utc": datetime.now(UTC).isoformat(), "case": args.case,
                       "result": "passed", "actions": actions, "exit_code": status}, stream, indent=2)
            stream.write("\n")
        print(f"External validation passed: {args.case} ({directory})", flush=True)
        return 0
    finally:
        if fixture.poll() is None:
            if hwnd:
                try:
                    if identity(hwnd) == fixture.pid:
                        post(hwnd, 0x0010, 0, 0)
                except ValueError:
                    pass
            try:
                fixture.wait(timeout=2)
            except subprocess.TimeoutExpired:
                fixture.terminate()
                fixture.wait(timeout=2)
        if fixture.returncode == 4 and hwnd:
            raise RuntimeError("Controlled fixture stopped on an unsafe or unavailable thermal reading.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", required=True, type=Path)
    parser.add_argument("--presenter", required=True, type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("results/external_window_validation"))
    parser.add_argument("--width", type=int, choices=(640, 960), default=640)
    parser.add_argument("--depth", type=int, choices=(1, 2), default=1)
    parser.add_argument("--duration", type=int, choices=(10, 30, 60), default=10)
    parser.add_argument("--processing-cap", type=int, choices=(0, 30, 45), default=0)
    parser.add_argument("--candidate", choices=("control", "direct-bgr", "early-admission", "fused-color", "direct-bgr+fused-color"), default="control")
    parser.add_argument("--borderless", action="store_true")
    parser.add_argument("case", choices=("sustained", "minimize", "normal", "odd", "chooser", "resize", "source-close", "output-close", "interrupt", "mismatch"))
    sys.exit(run(parser.parse_args()))
