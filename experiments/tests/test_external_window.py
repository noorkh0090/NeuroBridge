"""Exercise static shape negotiation and external mailbox rules without capture."""

import ctypes as ct
import hashlib
import json
from contextlib import ExitStack, redirect_stdout, redirect_stderr
from tempfile import TemporaryDirectory
from importlib import import_module
from io import StringIO
from pathlib import Path
import sys
from time import perf_counter_ns
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
live = import_module("08_live_upscaling")
selection = live.window_selection


class ExternalWindowTest(unittest.TestCase):
    def test_title_requires_unique_exact_visible_owner(self):
        windows = [(10, 11, "Game"), (20, 21, "Game guide")]
        with patch.object(selection, "visible_windows", return_value=windows), \
                patch.object(selection, "identity", return_value=11) as owner:
            self.assertEqual(selection.titled_window("GAME"), (10, 11))
            with self.assertRaises(ValueError):
                selection.titled_window("gam")
            owner.return_value = 12
            with self.assertRaisesRegex(ValueError, "owner"):
                selection.titled_window("Game")
            windows.append((30, 31, "game"))
            with self.assertRaisesRegex(ValueError, "exact"):
                selection.titled_window("Game")

    def test_list_does_not_capture(self):
        with patch.object(sys, "argv", ["live", "--list-windows"]), \
                patch.object(selection, "visible_windows", return_value=[(1, 2, "Source")]), \
                patch.object(live, "execute") as execute, redirect_stdout(StringIO()) as output:
            self.assertEqual(live.main(), 0)
            execute.assert_not_called()
            self.assertEqual(output.getvalue().strip(), "Source")

    def test_game_configuration_and_exit_codes(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            exe = str(Path(__file__).resolve())
            base = ["live", "--window-title", "Source", "--output-dir", tmp,
                    "--capture-exe", exe, "--presenter-exe", exe, "--processing-cap", "30", "--stats"]
            for size, output in [("640x360", "1280x720"), ("960x540", "1920x1080"),
                                 ("1280x720", "2560x1440"), ("1600x900", "3200x1800")]:
                for flags, status, code in [([], "manual_exit", 0), (["--direct-bgr"], "source_closed", 0),
                                            (["--fused-color"], "source_unavailable", 7),
                                            (["--fused-color", "--direct-bgr"], "source_resized", 5)]:
                    def finish(args, directory, stop, result):
                        self.assertEqual((args.mode, args.processing_cap, args.queue_depth), ("npu", 30, 1))
                        self.assertTrue(args.borderless and args.continuous)
                        self.assertEqual(args.direct_bgr, "--direct-bgr" in flags)
                        self.assertEqual(args.fused_color, "--fused-color" in flags)
                        result.update(status=status, changed_source_wh=[800, 600])
                    argv = base + ["--input-resolution", size, "--output-resolution", output] + flags
                    with patch.object(sys, "argv", argv), patch.object(live, "execute", finish):
                        self.assertEqual(live.main(), code)
            for flags in ([], ["--size", "800x600"], ["--size", "640x360", "--output-resolution", "1920x1080"],
                          ["--size", "640x360", "--mode", "bridge"], ["--size", "640x360", "--sample-image"]):
                with patch.object(sys, "argv", base + flags), patch.object(live, "execute") as run:
                    with self.assertRaises(SystemExit):
                        live.main()
                    run.assert_not_called()

    def test_game_size_mismatch_before_model_or_capture(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            argv = ["live", "--window-title", "Game", "--size", "640x360", "--seconds", "10",
                    "--output-dir", tmp, "--capture-exe", __file__, "--presenter-exe", __file__]
            with patch.object(sys, "argv", argv), patch.object(selection, "titled_window", return_value=(1, 2)), \
                    patch.object(selection, "source_size", return_value=(641, 360)), patch.object(live, "Guard") as guard:
                self.assertEqual(live.main(), 1)
                guard.assert_not_called()
                record = json.loads(next(Path(tmp).rglob("metrics.json")).read_text())
                self.assertIn("must match", record["error"])
                self.assertNotIn("Game", json.dumps(record))

    def test_session_stats_distinguish_zero_and_missing(self):
        line = live.session_stats(dict(processing_fps=0.0, latency_breakdown=dict(
            stage_ms=dict(inference=dict(mean=11.5), dequeue_to_present_return=dict(mean=28.5)))))
        self.assertIn("Processed/s 0.00", line)
        self.assertIn("System CPU % n/a", line)
        self.assertIn("NPU request ms 11.50", line)
        self.assertIn("Software age ms 28.50", line)

    def test_static_workspace_and_exact_size(self):
        self.assertEqual(live.checked_size((481, 271)), (481, 271))
        with self.assertRaisesRegex(ValueError, "must match"):
            live.checked_size((640, 360), (512, 288))
        for invalid in ((15, 360), (1920, 1080), (640, 1081)):
            with self.assertRaisesRegex(ValueError, "workspace"):
                live.checked_size(invalid)

    def test_pinned_espcn_has_two_times_static_output_before_device_compile(self):
        root = live.image.MODEL_DIR
        metadata = json.loads((root / "provenance.json").read_text(encoding="utf-8"))
        model_path = root / metadata["file"]
        with model_path.open("rb") as stream:
            self.assertEqual(hashlib.file_digest(stream, "sha256").hexdigest(), metadata["sha256"])
        model = live.ov.Core().read_model(model_path)
        model.reshape({0: [1, 1, 271, 481]})
        self.assertEqual(list(model.output().shape), [1, 1, 542, 962])
        self.assertEqual(model.output().element_type, live.ov.Type.f32)
        for w, h in ((1280, 720), (1600, 900)):
            model.reshape({0: [1, 1, h, w]})
            self.assertEqual(list(model.output().shape), [1, 1, 2*h, 2*w])

    def test_selector_requires_choice_and_rejects_presenter(self):
        def name(hwnd, buffer, _length):
            buffer.value = {30: "NeuroBridgeESPCNOutput", 40: "Progman"}.get(hwnd, "Source")
            return len(buffer.value)

        def pid(hwnd, pointer):
            ct.cast(pointer, ct.POINTER(selection.wt.DWORD))[0] = hwnd + 100
            return 1

        def enumerate_windows(callback, _):
            for window in (10, 20, 30, 40):
                callback(window, 0)
            return True

        with (patch.object(selection, "enum_windows", enumerate_windows),
              patch.object(selection, "visible", return_value=True),
              patch.object(selection, "iconic", return_value=False),
              patch.object(selection, "get_ancestor", side_effect=lambda hwnd, _: hwnd),
              patch.object(selection, "get_class", name),
              patch.object(selection, "get_title", name),
              patch.object(selection, "get_pid", pid),
              redirect_stdout(StringIO())):
            with self.assertRaisesRegex(ValueError, "separate"):
                selection.identity(30)
            with self.assertRaisesRegex(ValueError, "top-level application"):
                selection.identity(40)
            with patch("builtins.input", return_value="2"):
                self.assertEqual(selection.choose_window(), (20, 120))
            with patch("builtins.input", return_value=""):
                with self.assertRaises(KeyboardInterrupt):
                    selection.choose_window()

    def test_paint_timestamp_is_optional_only_for_external_source(self):
        frame = np.empty((17, 19, 3), dtype=np.uint8)
        for general in (True, False):
            with ExitStack() as stack:
                mailbox = live.Mailbox(stack, (19, 17), general)
                mailbox.rgb[:] = [11, 22, 33]
                now = perf_counter_ns() / 1e9
                live.HEADER.pack_into(mailbox.mapping, 0, 1, 0, 9, 0, now - .001, now, now + .1)
                if general:
                    data = mailbox.read(frame)
                    self.assertEqual(data[:2], (9, 0))
                    self.assertEqual(frame[0, 0].tolist(), [33, 22, 11])
                else:
                    with self.assertRaisesRegex(RuntimeError, "timestamps"):
                        mailbox.read(frame)
