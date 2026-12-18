"""Offline launcher contracts. No desktop capture or device execution."""
from contextlib import redirect_stdout
from importlib import import_module
from io import StringIO
from pathlib import Path
import sys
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
        runtime = Mock(FUSED_SIZES=live.FUSED_SIZES)
        selection = runtime.window_selection
        selection.visible_windows.return_value = [(7, 8, "Private"), (9, 10, "Private")]
        selection.identity.return_value = 10
        selection.source_size.return_value = (640, 360)
        runtime.main.return_value = 0
        answers = ["r", "0", "invalid", "2", "5", "", "", "", "", "", "y", "q"]
        with patch.object(nb, "client_size", return_value=(630, 320)), patch.object(nb, "binaries"), \
                patch("builtins.input", side_effect=answers):
            self.assertEqual(nb.menu(runtime), 0)
        runtime.main.assert_called_once_with(
            ["--window-handle", "9", "--input-resolution", "640x360", "--processing-cap",
             "30", "--queue-depth", "1", "--seconds", "10", "--stats"], selected_owner=10)
        self.assertIn("Client 630x320 | WGC 640x360 | 2x 1280x720", self.output.getvalue())
        self.assertIn("Invalid window", self.output.getvalue())

    def test_presets_and_runtime_parser(self):
        for n, expected in enumerate([(), ("--fused-color",), ("--direct-bgr",),
                                      ("--fused-color", "--direct-bgr")], 1):
            with patch("builtins.input", side_effect=[str(n), "0", "2", "c", "n"]):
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
        row = (1, 2, "Test", (640, 360))
        with patch.object(nb, "client_size", return_value=row[3]), \
                patch.object(live.window_selection, "identity", side_effect=[3, 2]), \
                patch.object(live.window_selection, "source_size", return_value=(642, 362)) as size:
            with self.assertRaisesRegex(ValueError, "changed"):
                nb.inspect_source(live, row)
            size.assert_not_called()
            with self.assertRaisesRegex(ValueError, "Unsupported"):
                nb.inspect_source(live, row)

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
                patch.object(nb, "binaries"), patch.object(nb, "inspect_source", return_value=(960, 540)), \
                patch.object(live, "main", return_value=4) as launch:
            with patch("builtins.input", side_effect=EOFError):
                self.assertEqual(nb.main([]), 130)
            launch.assert_not_called()
            with patch("builtins.input", side_effect=["1", "1", "45", "1", "60", "n", "y"]):
                self.assertEqual(nb.menu(live), 4)
            launch.assert_called_once()
