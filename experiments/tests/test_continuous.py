"""Continuous live-mode tests without a capture session or hardware workload."""
from contextlib import redirect_stderr
from importlib import import_module
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
live = import_module("08_live_upscaling")


class ContinuousTest(unittest.TestCase):
    def test_rollover_and_stale_drop(self):
        class Source:
            marker = 0

            def read(self, destination):
                self.marker += 1
                now = live.perf_counter_ns()
                return self.marker, 0, now, now, now + 10**9, now, 0, self.marker == 2

        source = Source()
        pipeline = live.Pipeline([], source, 0, size=(16, 16))
        for _ in range(live.HISTORY * 3):
            self.assertTrue(pipeline.accept())
        self.assertEqual(pipeline.stale, 1)
        self.assertEqual(pipeline.admitted, source.marker - 1)
        self.assertEqual(pipeline.finished, pipeline.admitted)
        self.assertEqual(len(pipeline.completed), live.HISTORY)
        self.assertEqual(pipeline.accepted, pipeline.completed)
        self.assertEqual(len(pipeline.first_queue), 120)
        self.assertEqual(len(pipeline.samples["mailbox_queue_delay"]), live.HISTORY)
        source.marker -= 1
        with self.assertRaises(RuntimeError):
            pipeline.accept()

    def test_presenter_counts_survive_rollover(self):
        presenter = live.Presenter.__new__(live.Presenter)
        presenter.close = lambda: None
        presenter.process = SimpleNamespace(returncode=0)
        presenter.busy = presenter.replaced = 0
        presenter.copies = presenter.attempts = []
        presenter.published = total = live.HISTORY + 100
        native = dict(acquired=total, submitted_for_presentation=total, submitted_in_window=total,
                      expired=0, dxgi_busy=0, occluded=0,
                      submissions=[dict(marker=i) for i in range(101, total + 1)])
        with TemporaryDirectory() as folder:
            presenter.path = Path(folder) / "presentation.json"
            presenter.path.write_text(json.dumps(native))
            completed = range(101, total + 1)
            self.assertEqual(presenter.summarize(completed, total, 10)["submitted"], total)
            with self.assertRaises(RuntimeError):
                presenter.summarize(completed, total - 1, 10)

    def test_cli_limits(self):
        with TemporaryDirectory() as folder:
            command = ["live", "--capture-exe", __file__, "--presenter-exe", __file__,
                       "--select-window", "--output-dir", folder]
            with patch.object(live, "execute") as execute:
                for flags, duration in [(["--seconds", "60"], 60), (["--continuous", "--borderless"], 0)]:
                    with patch.object(sys, "argv", command + flags):
                        live.main()
                        self.assertEqual(execute.call_args.args[0].seconds, duration)
                for flags in (["--seconds", "61"], ["--seconds", "0"], ["--continuous", "--seconds", "10"]):
                    with patch.object(sys, "argv", command + flags), redirect_stderr(StringIO()):
                        with self.assertRaises(SystemExit):
                            live.main()

    def test_unsafe_sample_stops_guard(self):
        guard = live.Guard.__new__(live.Guard)
        guard.failed = live.Event()
        guard.reason = None
        guard.presenter_pid = None
        guard.counters = SimpleNamespace(values=lambda _: [], temperature_scale=10)
        with patch.object(live.WindowsTelemetry, "read", return_value={}):
            guard.read()
            with self.assertRaises(RuntimeError):
                guard.check()
