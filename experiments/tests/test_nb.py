"""Offline launcher contracts. No desktop capture or device execution."""
from contextlib import redirect_stdout
from importlib import import_module
from io import StringIO
from pathlib import Path
import sys
import json
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nb

live = import_module("08_live_upscaling")


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.output = StringIO()
        self.enterContext(redirect_stdout(self.output))

    def test_defaults_refresh_duplicate_titles_and_return(self):
        runtime = Mock(GAME_SIZES=live.GAME_SIZES)
        selection = runtime.window_selection
        selection.visible_windows.return_value = [(7, 8, "Private"), (9, 10, "Private")]
        selection.identity.return_value = 10
        selection.source_geometry.return_value = (1280, 720), (1282, 759), (1, 38, 1280, 720)
        runtime.main.return_value = 0
        answers = ["r", "0", "invalid", "2", "5", "", "", "", "y", "q"]
        with patch.object(nb, "client_size", side_effect=lambda h, monitor=False: (1920,1080) if monitor else (1280,720)), patch.object(nb, "binaries"), \
                patch("builtins.input", side_effect=answers):
            self.assertEqual(nb.menu(runtime), 0)
        runtime.main.assert_called_once_with(
            ["--window-handle", "9", "--input-resolution", "1280x720", "--spatial", "--processing-cap",
             "30", "--stats", "--seconds", "10"], selected_owner=10)
        self.assertIn("Client: 1280x720 | WGC: 1282x759 | Crop: 1280x720", self.output.getvalue())
        self.assertIn("Invalid window", self.output.getvalue())

    def test_presets_and_runtime_parser(self):
        for n, expected in enumerate([(), ("--fused-color",), ("--direct-bgr",),
                                      ("--fused-color", "--direct-bgr")], 1):
            with patch("builtins.input", side_effect=[str(n), "0", "2", "c", "n", "n"]):
                args = nb.configure(77, (1600, 900))
            self.assertEqual(args[8:], [*expected, "--continuous"])
            with TemporaryDirectory() as tmp, patch.object(live, "execute") as execute, \
                    patch.object(Path, "is_file", return_value=True):
                execute.side_effect = lambda a, d, s, r: r.update(status="manual_exit")
                self.assertEqual(live.main(args + ["--output-dir", tmp], selected_owner=88), 0)
                actual = execute.call_args.args[0]
                self.assertTrue(actual.game_mode and actual.borderless and actual.continuous)
                self.assertEqual((actual.queue_depth, actual.processing_cap, actual.mode), (2, 0, "npu"))
                self.assertFalse(actual.stats)

    def test_owner_and_size_rejection(self):
        row = (1, 2, "Test", (1280, 720))
        with patch.object(nb, "client_size", return_value=row[3]), \
                patch.object(live.window_selection, "identity", side_effect=[3, 2]), \
                patch.object(live.window_selection, "source_geometry", return_value=((642, 362), (642, 362), (0, 0, 642, 362))) as size:
            with self.assertRaisesRegex(ValueError, "changed"):
                nb.inspect_source(live, row)
            size.assert_not_called()
            with self.assertRaisesRegex(ValueError, "changed"):
                nb.inspect_source(live, row)

    def test_silksong_crop_and_borderless(self):
        validate = live.window_selection.validate_geometry
        for w, h in live.FUSED_SIZES:
            for x, y, right, bottom in [(0, 0, 0, 0), (1, 38, 1, 1), (2, 57, 3, 2)]:
                info = dict(client_wh=[w, h], resolution_wh=[w+x+right, h+y+bottom], crop_xywh=[x,y,w,h])
                self.assertEqual(validate(info)[0], (w, h))
        row = (1, 2, "Silksong", (1280, 720))
        with patch.object(nb, "client_size", return_value=row[3]), \
                patch.object(live.window_selection, "identity", return_value=2), \
                patch.object(live.window_selection, "source_geometry",
                             return_value=(row[3], (1282, 759), (1, 38, 1280, 720))):
            self.assertEqual(nb.inspect_source(live, row), row[3])
        self.assertIn("Client: 1280x720 | WGC: 1282x759 | Crop: 1280x720",
                      self.output.getvalue())

    def test_invalid_crop_and_unsupported_client(self):
        for crop in [(-1, 0, 1280, 720), (3, 0, 1280, 720), (0, 40, 1280, 720), (0, 0, 1280, 719)]:
            with self.assertRaises(ValueError):
                live.window_selection.validate_geometry(dict(client_wh=[1280,720], resolution_wh=[1282,759],
                                                            crop_xywh=crop))
        row = (1, 2, "Test", (800, 600))
        with patch.object(nb, "client_size", return_value=row[3]), \
                patch.object(live.window_selection, "identity", return_value=2), \
                patch.object(live.window_selection, "source_geometry", return_value=(row[3], row[3], (0,0,800,600))):
            with self.assertRaisesRegex(ValueError, "Unsupported"):
                nb.inspect_source(live, row)

    def test_game_limits_and_bypass(self):
        with patch.object(nb, "client_size", return_value=(2560, 1440)), patch.object(nb, "inspect_source") as inspect:
            for source in live.GAME_SIZES:
                w, h = nb.output_size(source, (2560, 1440))
                self.assertTrue(w <= 1920 and h <= 1080)
                self.assertLessEqual(abs(w*source[1] - h*source[0]), max(source))
                row = (1, 2, "Fixture", source)
                with patch("builtins.input", side_effect=["", "", ""]):
                    args = nb.game(live, row)
                if source == (1920, 1080):
                    self.assertIsNone(args)
                else:
                    self.assertIn("--spatial", args)
                    with TemporaryDirectory() as tmp, patch.object(live, "execute") as execute, \
                            patch.object(Path, "is_file", return_value=True):
                        execute.side_effect = lambda a,d,s,r: r.update(status="completed")
                        self.assertEqual(live.main(args + ["--output-dir", tmp], selected_owner=2), 0)
                        parsed = execute.call_args.args[0]
                        self.assertIsNone(parsed.presenter_exe)
                        self.assertEqual(parsed.mode, "capture")
            self.assertEqual(inspect.call_count, 5)
            with patch("builtins.input", return_value="3"), self.assertRaisesRegex(ValueError, "fractional"):
                nb.game(live, (1, 2, "Fixture", (1280, 720)))
            for removed in [(640,360), (960,540)]:
                with self.assertRaises(ValueError):
                    nb.game(live, (1, 2, "Fixture", removed))
        self.assertEqual(nb.output_size((1280,720),(1366,768)),(1365,768))

    def test_partial_and_spatial_reporting(self):
        from session_report import recover
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            result = dict(status="interrupted", continuous=True, partial_pipeline=dict(accepted=4, completed=3))
            self.assertIsNone(recover(folder, result)["capture_fps"])
            native = dict(status="interrupted", measurement_start_qpc_seconds=2, measurement_elapsed_s=1,
                          capture_sequence_count=8, live_mailbox=dict(read_back=7))
            path = folder / "window_capture_test.json"
            path.write_text(json.dumps(native))
            (folder / "presentation.json").write_text(json.dumps(dict(submitted_for_presentation=3,
                submissions=[dict(return_qpc_s=t) for t in (2,2.5,3)])))
            report = recover(folder, result)
            self.assertEqual((report["unused_readbacks"],report["useful_fps"],report["unfinished"]), (3,2,1))
            native.update(spatial_processed=6, spatial_submitted=5)
            path.write_text(json.dumps(native))
            report = recover(folder, dict(mode="spatial"))
            self.assertEqual((report["readbacks"],report["input_drops"],report["output_drops"]), (0,2,1))
            self.assertIsNone(report["request_mean_ms"])

    def test_missing_binaries(self):
        with TemporaryDirectory() as tmp, patch.object(nb, "RELEASE", Path(tmp)):
            with self.assertRaisesRegex(RuntimeError, "nb build"):
                nb.binaries(False)
            for target in nb.TARGETS[:2]:
                (nb.RELEASE / (target + ".exe")).write_bytes(b"fixture")
            nb.binaries(False)
            with self.assertRaisesRegex(RuntimeError, "fused_color"):
                nb.binaries(True)

    def test_cancel_and_watchdog_stop(self):
        with patch.object(nb, "listing", return_value=[(1, 2, "Game", (960, 540))]), \
                patch.object(nb, "binaries"), patch.object(nb, "game", return_value=["--spatial"]), \
                patch.object(live, "main", return_value=4) as launch:
            with patch("builtins.input", side_effect=EOFError):
                self.assertEqual(nb.main([]), 130)
            launch.assert_not_called()
            with patch("builtins.input", side_effect=["1", "y"]):
                self.assertEqual(nb.menu(live), 4)
            launch.assert_called_once()
