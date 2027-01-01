"""Synthetic SM2 publications and live guard decisions, without device workloads."""
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import hwinfo
import thermal_guard as thermal
live = import_module("08_live_upscaling")


def publication(poll=100, fan=None, throttle=0, maximum=69, package=71, extra=()):
    rows = [(1, b"P-core 0", b"\xb0C", 61), (1, b"E-core 1", b"\xb0C", 65),
            (1, b"Core Max", b"\xb0C", maximum), (1, b"CPU Package", b"\xb0C", package),
            (8, b"Core Thermal Throttling", b"Yes/No", throttle)]
    rows.extend(extra)
    if fan is not None:
        rows.append((3, b"CPU Fan", b"RPM", fan))
    header = hwinfo.HEADER.pack(b"HWiS", 2, 1, poll, 48, 264, 1, 312, 316, len(rows))
    return header.ljust(312, b"\0") + b"".join(
        hwinfo.READING.pack(kind, 0, i, name, unit, value).ljust(316, b"\0")
        for i, (kind, name, unit, value) in enumerate(rows))


class SensorTests(unittest.TestCase):
    def test_emergency_blocks_fixture_before_launch(self):
        suite = import_module("validate_stability")
        with TemporaryDirectory() as tmp, patch.object(suite, "cooled", side_effect=RuntimeError("Thermal emergency")), \
                patch.object(suite.subprocess, "call") as launch:
            self.assertEqual(suite.run(Path(tmp), Path(tmp), practical=720), 4)
            launch.assert_not_called()
            attempt, = Path(tmp).glob("*/10s_640_q1_cap30/attempt.json")
            record = live.json.loads(attempt.read_text())
            self.assertFalse(record["workload_started"])
            self.assertEqual(record["output_wh"], [1280, 720])
            self.assertEqual(record["candidate"], "control")

    def test_current_core_mean_and_optional_fan(self):
        row = hwinfo.decode(publication())
        self.assertEqual(row["core_average_c"], 63)
        self.assertIsNone(row["fan_rpm"])
        self.assertEqual(hwinfo.decode(publication(fan=2100))["fan_rpm"], 2100)
        self.assertIsNone(hwinfo.decode(publication(fan=float("nan")))["fan_rpm"])

    def test_low_power_core_and_hotter_second_package(self):
        data = bytearray(publication())
        data[40:44] = (7).to_bytes(4, "little")
        for name, value in ((b"E-core (LP) 12", 57), (b"CPU Package", 91)):
            data.extend(hwinfo.READING.pack(1, 0, 10, name, b"C", value).ljust(316, b"\0"))
        row = hwinfo.decode(data)
        self.assertEqual(row["core_average_c"], 61)
        self.assertEqual(row["cpu_package_c"], 91)
        packages = [r for r in row["hwinfo_channels"] if r["label"] == "cpu package"]
        self.assertEqual([(r["id"], r["value"]) for r in packages], [(3, 71), (10, 91)])
        self.assertEqual(packages[1]["unit"], "C")
        self.assertEqual(row["hwinfo_poll_unix_s"], 100)

    def test_missing_invalid_and_truncated(self):
        for bad in (publication()[:-100],
                    publication().replace(b"HWiS", b"DEAD")):
            with self.assertRaises(ValueError):
                hwinfo.decode(bad)

    def test_publisher_clock_independent_of_temperature(self):
        reader = hwinfo.Reader()
        with patch.object(hwinfo, "snapshot") as read, patch.object(hwinfo, "time") as wall:
            for i in range(30):
                wall.return_value = 100 + i
                read.return_value = publication(100 + i // 2 * 2)
                self.assertEqual(reader.read(i * 10**9)["core_average_c"], 63)
            with self.assertRaisesRegex(ValueError, "stopped"):
                reader.read(32 * 10**9)
            wall.return_value = 140
            with self.assertRaisesRegex(ValueError, "timestamp"):
                hwinfo.Reader().read(0)

    def test_partial_coverage_preserves_emergency_readings(self):
        reader = hwinfo.Reader()
        with patch.object(hwinfo, "snapshot") as read, patch.object(hwinfo, "time", return_value=100):
            read.return_value = publication(fan=1800)
            reader.read(0)
            read.return_value = publication()
            self.assertIsNone(reader.read(1)["fan_rpm"])
            read.return_value = publication(package=95).replace(b"E-core 1", b"Other #1")
            row = reader.read(2)
            self.assertFalse(row["cpu_coverage"])
            self.assertEqual(row["cpu_indicator"], "emergency")

    def test_reader_reports_feed_loss_after_activation(self):
        reader = hwinfo.Reader()
        with patch.object(hwinfo, "snapshot", side_effect=[publication(), OSError("lost")]), \
                patch.object(hwinfo, "time", return_value=100):
            reader.read(0)
            with self.assertRaises(OSError):
                reader.read(1)

    def test_failed_prime_blocks_gate(self):
        guard = live.Guard.__new__(live.Guard)
        guard.failed = live.Event()
        with patch.object(thermal.WindowsTelemetry, "prime", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "initialization"):
                live.passive_gate(guard, [])
        self.assertTrue(guard.failed.is_set())

    def test_optional_clock_and_critical_flag(self):
        row = hwinfo.decode(publication(extra=[(6, b"Core 0 Clock", b"MHz", 2310),
                                               (5, b"CPU Package Power", b"W", 19.5),
                                               (8, b"Core Critical Temperature", b"Yes/No", 1)]))
        self.assertEqual(list(row["core_clocks_mhz"].values()), [2310])
        self.assertTrue(row["critical_temperature"])
        self.assertEqual(row["hwinfo_package_watts"], [19.5])

    def test_guard_policy(self):
        for acpi, data, throttle, passive, failure in [
                (95, None, 0, 100, "emergency"), (95, publication(), 0, 100, "emergency"),
                (65, publication(package=95), 0, 100, "emergency"),
                (65, publication(package=95, maximum=float("nan")), 0, 100, "emergency"),
                (60, publication(extra=[(8, b"Core Critical Temperature", b"Yes/No", 1)]), 0, 100, "emergency"),
                (65, publication(maximum=85), 0, 100, None),
                (65, publication(throttle=1), 0, 100, None),
                (65, None, 0, 100, None),
                (65, publication(poll=90), 0, 100, None),
                (65, publication(), 1, 100, None),
                (65, publication(), 0, 80, None),
                (94.99, publication(), 0, 100, None)]:

            guard = live.Guard.__new__(live.Guard)
            guard.reason = guard.zones = guard.presenter_pid = None
            guard.cpu_sensors = hwinfo.Reader()
            guard.last_read_ns = 0
            guard.failed, guard.affected = live.Event(), False
            values = {live.TEMP: (273.15 + acpi) * 10, "coarse_kelvin": round(273.15 + acpi),
                      "throttle_reasons": throttle, "passive_limit_percent": passive}
            guard.counters = SimpleNamespace(temperature_scale=10, values=lambda key, **kw: [("tz", values[key])])
            def read(*, zones):
                zones.update(guard.counters.values(live.TEMP))
                return {live.TEMP: acpi}

            with patch.object(thermal.WindowsTelemetry, "read", side_effect=read), \
                    patch.object(hwinfo, "time", return_value=100), \
                    patch.object(hwinfo, "snapshot", return_value=data, side_effect=None if data else OSError("missing")):
                row = guard.read()
                self.assertEqual(row["throttle_reasons"], throttle)
                if data is None:
                    self.assertIsNone(row["core_average_c"])
                    self.assertIsNone(row["thermal_throttling"])
                    self.assertIn("hwinfo_error", row)
                if failure:
                    self.assertEqual(row["thermal_state"], "excluded")
                    with self.assertRaisesRegex(RuntimeError, failure):
                        guard.check()
                else:
                    guard.check()
                    affected = bool(throttle or passive < 100 or row.get("thermal_throttling"))
                    self.assertEqual(guard.screen([]), "affected" if affected else "insufficient_coverage")
                    self.assertTrue(row["safety_valid"])

    def test_single_strict_zone_read_with_historical_flag_and_no_diagnostics(self):
        from struct import pack_into
        from unittest.mock import Mock
        data = bytearray(publication())
        pack_into("<d", data, 312 + 4 * 316 + 300, 1)
        guard = live.Guard.__new__(live.Guard)
        guard.reason = guard.zones = guard.presenter_pid = None
        guard.cpu_sensors = hwinfo.Reader()
        guard.last_read_ns = 0
        guard.failed, guard.affected = live.Event(), False
        guard.memory = live.ct.c_int()
        guard.working_set = import_module("windows_telemetry").ProcessMemory()
        guard.process = 0
        guard.memory_status = guard.process_memory = lambda *args: False
        guard.cpu_percent = lambda: None
        values = {live.TEMP: 3302, "coarse_kelvin": 330, "throttle_reasons": 0, "passive_limit_percent": 100}
        calls = []
        def counters(key, *, require_all=False):
            if key in values:
                calls.append((key, require_all))
                return [("tz", values[key])]
            return []
        guard.counters = SimpleNamespace(values=counters, temperature_scale=10, collect=Mock(return_value=True))
        with patch.object(hwinfo, "time", return_value=100), patch.object(hwinfo, "snapshot", return_value=data):
            sample = guard.read()
            guard.check()
            self.assertEqual(calls, [(key, True) for key in values])
            self.assertAlmostEqual(sample[live.TEMP], 57.05)
            self.assertEqual(sample["cpu_safety_max_c"], 71)
            self.assertTrue(sample["throttle_flags"][0]["historical_max"])
            self.assertFalse(guard.affected)
            guard.counters.values = lambda key, **kw: [("tz", values[key])] if key in (live.TEMP, "coarse_kelvin") else []
            sample = guard.read()
            guard.check()
            self.assertIsNone(sample["throttle_reasons"])
            self.assertIsNone(sample["passive_limit_percent"])
            self.assertLessEqual(sample["pdh_read_start_unix_ns"], sample["pdh_read_end_unix_ns"])
            guard.counters.collect.return_value = False
            self.assertFalse(guard.read()["safety_valid"])
            with self.assertRaisesRegex(RuntimeError, "counters"):
                guard.check()

    def test_cpu_emergency_visible_even_when_zone_data_missing(self):
        guard = live.Guard.__new__(live.Guard)
        guard.reason = guard.zones = guard.presenter_pid = None
        guard.cpu_sensors = hwinfo.Reader()
        guard.last_read_ns = 0
        guard.failed, guard.affected = live.Event(), False
        guard.counters = SimpleNamespace(values=lambda *args, **kw: [])
        with patch.object(thermal.WindowsTelemetry, "read", return_value={live.TEMP: None}), \
                patch.object(hwinfo, "snapshot", return_value=publication(package=95)), \
                patch.object(hwinfo, "time", return_value=100):
            row = guard.read()
            self.assertFalse(row["safety_valid"])
            self.assertIsNone(row[live.TEMP])
            self.assertEqual(row["safety_max_c"], 95)
            with self.assertRaisesRegex(RuntimeError, "emergency"):
                guard.check()

    def test_coverage_requires_distinct_cpu_publications(self):
        guard = live.Guard.__new__(live.Guard)
        guard.failed, guard.affected = live.Event(), False
        rows = [{"values": {"hwinfo_poll_unix_s": t}} for t in [1, 1, 3]]
        self.assertEqual(guard.screen(rows[:2]), "insufficient_coverage")
        self.assertEqual(guard.screen([{"values": {live.TEMP: 65}}]), "insufficient_coverage")
        self.assertEqual(guard.screen(rows), "clear")
        rows[1]["values"]["cpu_coverage"] = False
        self.assertEqual(guard.screen(iter(rows)), "insufficient_coverage")
        guard.failed.set()
        self.assertEqual(guard.screen(rows), "excluded")
