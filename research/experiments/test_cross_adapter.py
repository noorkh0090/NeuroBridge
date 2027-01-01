"""No sensor access or real device admissions."""
import io
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

import cross_adapter as probe


class CrossAdapter(unittest.TestCase):
    def test_stop_before_launch(self):
        with patch.object(probe.live, "Guard"), patch.object(probe, "run_native") as launch, \
                patch.object(probe, "gate", side_effect=RuntimeError("unsafe")) as gate:
            cases = []
            with self.assertRaisesRegex(RuntimeError, "unsafe"):
                probe.compare(Path("unused"), cases)
            gate.assert_called_once()
            launch.assert_not_called()
            self.assertFalse(cases[0]["launched"])

    def test_no_shared_after_failed_control(self):
        with patch.object(probe.live, "Guard") as guard, patch.object(probe, "gate"), \
                patch.object(probe, "run_native", side_effect=RuntimeError("A0 failed")) as launch:
            guard.return_value.__enter__.return_value.capture.return_value.__enter__.return_value.error = None
            with self.assertRaisesRegex(RuntimeError, "A0 failed"):
                probe.compare(Path("unused"), [])
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[1], "staged")

    def test_interrupted_parent_closes_pipe_and_waits(self):
        child = MagicMock(stdout=io.StringIO("ready\nready\n"))
        child.wait.return_value = 1
        authorize = MagicMock(side_effect=[None, KeyboardInterrupt])
        with patch.object(probe.subprocess, "Popen") as popen:
            popen.return_value.__enter__.return_value = child
            with self.assertRaises(KeyboardInterrupt):
                probe.run_native(Path("unused"), "shared", {}, authorize)
        child.stdin.write.assert_called_once_with("go\n")
        child.stdin.close.assert_called_once()
        child.wait.assert_called_once()
        child.kill.assert_not_called()

    def test_import_is_not_proof_of_transfer(self):
        result = dict(mode="A1", gpu_import=True, npu_import=True, status="passed", verified_device_patterns=0)
        child = MagicMock(stdout=io.StringIO(probe.json.dumps(result)))
        child.wait.return_value = 0
        with patch.object(probe.subprocess, "Popen") as popen:
            popen.return_value.__enter__.return_value = child
            with self.assertRaisesRegex(RuntimeError, "incomplete"):
                probe.run_native(Path("unused"), "shared", {}, None)
