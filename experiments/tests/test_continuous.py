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
import thermal_guard as thermal
import windows_telemetry as telemetry


class ContinuousTest(unittest.TestCase):
    def test_invalid_pdh_instance_cannot_disappear_from_safety_array(self):
        ct = live.ct
        items = (telemetry.CounterItem * 2)()
        items[0].name, items[1].name = "ok", "invalid"
        items[0].reading.value = 3402
        items[1].reading.status = 0xC0000BC6

        def read(_handle, _format, size, count, output):
            size._obj.value = ct.sizeof(items)
            count._obj.value = len(items)
            if output is None:
                return 0x800007D2
            ct.memmove(output, items, ct.sizeof(items))
            return 0

        counters = telemetry.PerformanceCounters.__new__(telemetry.PerformanceCounters)
        counters.handles = {thermal.TEMP: 1}
        counters.read_array = read
        self.assertEqual(list(counters.values(thermal.TEMP)), [("ok", 3402)])
        self.assertEqual(list(counters.values(thermal.TEMP, require_all=True)), [])

        items[1].name = "OK"
        items[1].reading.status = 0
        self.assertEqual(list(counters.values(thermal.TEMP, require_all=True)), [])

    def test_emergency_exit(self):
        with TemporaryDirectory() as folder, redirect_stderr(StringIO()), patch.object(
                sys, "argv", ["live", "--capture-exe", __file__, "--fps", "30", "--seconds", "3",
                              "--output-dir", folder]), patch.object(
                live, "execute", side_effect=RuntimeError("Thermal emergency at 95 C.")):
            self.assertEqual(live.main(), 4)
            metrics, = Path(folder).glob("*/metrics.json")
            self.assertEqual(json.loads(metrics.read_text())["thermal_screen"], "excluded")

    def test_affected_arm_keeps_correctness(self):
        stability = import_module("validate_stability")
        for arm in ("control", "direct-bgr", "early-admission", "fused-color", "direct-bgr+fused-color"):
            with (TemporaryDirectory() as folder, patch.object(stability, "cooled"),
                  patch.object(stability, "sleep") as wait,
                  patch.object(stability.subprocess, "call") as launch):
                def attempt(command):
                    for flag, value in (("--depth", "1"), ("--width", "640"), ("--duration", "10"),
                                        ("--processing-cap", "30"), ("--candidate", arm)):
                        self.assertEqual(command[command.index(flag)+1], value)
                    self.assertIn("--borderless", command)
                    path = Path(command[command.index("--output-dir")+1]) / "external_window_test"
                    path.mkdir()
                    (path / "metrics.json").write_text(json.dumps(dict(
                        thermal_screen="affected", python_resource_usage=dict(working_set_delta_bytes=None),
                        queue_first_ms=None, queue_last_ms=None, drop_breakdown=dict(expired=0),
                        presentation=dict(drop_breakdown=dict(expired=0)))))
                    return 0
                launch.side_effect = attempt
                self.assertEqual(stability.run(Path(folder), Path(folder), screen=arm), 0)
                launch.assert_called_once()
                wait.assert_called_once_with(25)
                attempt, = Path(folder).rglob("attempt.json")
                saved = json.loads(attempt.read_text())
                self.assertTrue(saved["validation_passed"])
                self.assertEqual(saved["thermal_screen"], "affected")

    def test_matrix_cools_and_stops_on_first_error(self):
        stability = import_module("validate_stability")
        with TemporaryDirectory() as folder:
            root = Path(folder)

            def attempt(command):
                case = Path(command[command.index("--output-dir") + 1])
                if case.name != "10s_640_q1":
                    return 4
                metrics = case / "external_window_test" / "metrics.json"
                metrics.parent.mkdir()
                metrics.write_text(json.dumps(dict(
                    thermal_screen="clear", python_resource_usage=dict(working_set_delta_bytes=None),
                    queue_first_ms=None, queue_last_ms=None, drop_breakdown=dict(expired=0),
                    presentation=dict(drop_breakdown=dict(expired=0)))))
                return 0

            with (patch.object(stability, "cooled", return_value=True),
                  patch.object(stability, "sleep") as wait,
                  patch.object(stability.subprocess, "call", side_effect=attempt) as launch):
                self.assertEqual(stability.run(root, root), 4)
                wait.assert_called_once_with(25)
                self.assertEqual(launch.call_count, 2)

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
        guard.zones = None
        guard.last_read_ns = 0
        guard.counters = SimpleNamespace(values=lambda _, **kw: [], temperature_scale=10)
        with patch.object(thermal.WindowsTelemetry, "read", return_value={}):
            guard.read()
            with self.assertRaises(RuntimeError):
                guard.check()

    def test_late_sample_or_lost_zone_latches_failure(self):
        for late in (True, False):
            guard = live.Guard.__new__(live.Guard)
            guard.failed, guard.affected = live.Event(), False
            guard.reason = guard.presenter_pid = guard.zones = None
            guard.last_read_ns = 0
            zones = ["a", "b"]
            values = {thermal.TEMP: 3302, "coarse_kelvin": 330, "throttle_reasons": 0, "passive_limit_percent": 100}
            guard.counters = SimpleNamespace(temperature_scale=10, values=lambda k, **kw: [(z, values[k]) for z in zones])
            def read(**kwargs):
                kwargs["zones"].update(guard.counters.values(thermal.TEMP))
                return {thermal.TEMP: 57.05}

            with patch.object(thermal.WindowsTelemetry, "read", side_effect=read):
                guard.read()
                guard.check()
                if late:
                    guard.last_read_ns -= 4_000_000_000
                else:
                    zones.pop()
                self.assertFalse(guard.read()["safety_valid"])
                with self.assertRaises(RuntimeError):
                    guard.check()
