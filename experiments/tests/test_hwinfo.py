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
live = import_module("08_live_upscaling")


def publication(poll=100, fan=None, throttle=0, maximum=69, package=71):
    rows = [(1, b"P-core 0", b"\xb0C", 61), (1, b"E-core 1", b"\xb0C", 65),
            (1, b"Core Max", b"\xb0C", maximum), (1, b"CPU Package", b"\xb0C", package),
            (8, b"Core Thermal Throttling", b"Yes/No", throttle)]
    if fan is not None:
        rows.append((3, b"CPU Fan", b"RPM", fan))
    header = hwinfo.HEADER.pack(b"HWiS", 2, 1, poll, 48, 264, 1, 312, 316, len(rows))
    return header.ljust(312, b"\0") + b"".join(
        hwinfo.READING.pack(kind, 0, i, name, unit, value).ljust(316, b"\0")
        for i, (kind, name, unit, value) in enumerate(rows))


class SensorTests(unittest.TestCase):
    def test_warning_blocks_fixture_before_launch(self):
        suite = import_module("validate_stability")
        with TemporaryDirectory() as tmp, patch.object(suite, "cooled", side_effect=RuntimeError("Thermal warning")), \
                patch.object(suite.subprocess, "call") as launch:
            self.assertEqual(suite.run(Path(tmp), Path(tmp), practical=720), 4)
            launch.assert_not_called()
            attempt, = Path(tmp).glob("*/10s_640_q1_cap30/attempt.json")
            self.assertFalse(live.json.loads(attempt.read_text())["workload_started"])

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

    def test_missing_invalid_and_truncated(self):
        for bad in (publication()[:-100], publication(maximum=float("nan")),
                    publication().replace(b"CPU Package", b"Other label"),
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

    def test_lost_core_stops_but_lost_fan_does_not(self):
        reader = hwinfo.Reader()
        with patch.object(hwinfo, "snapshot") as read, patch.object(hwinfo, "time", return_value=100):
            read.return_value = publication(fan=1800)
            reader.read(0)
            read.return_value = publication()
            self.assertIsNone(reader.read(1)["fan_rpm"])
            read.return_value = publication().replace(b"E-core 1", b"Other #1")
            with self.assertRaisesRegex(ValueError, "coverage"):
                reader.read(2)

    def test_optional_feed_loss_after_activation(self):
        reader = hwinfo.Reader()
        with patch.object(hwinfo, "snapshot", side_effect=[publication(), OSError("lost")]), \
                patch.object(hwinfo, "time", return_value=100):
            reader.optional(0)
            with self.assertRaises(OSError):
                reader.optional(1)

    def test_emergency_only_and_optional_hwinfo(self):
        for acpi, data, emergency in [(95, None, True), (97.05, publication(), True),
                                      (65.05, publication(maximum=89), False),
                                      (65.05, publication(package=95), True),
                                      (65.05, publication(throttle=1), False),
                                      (94.95, None, False)]:
            guard = live.Guard.__new__(live.Guard)
            guard.reason = guard.zones = guard.presenter_pid = None
            guard.cpu_sensors = hwinfo.Reader()
            guard.last_read_ns = 0
            guard.failed = live.Event()
            values = {live.TEMP: (273.15 + acpi) * 10, "coarse_kelvin": round(273.15 + acpi),
                      "throttle_reasons": 1, "passive_limit_percent": 80}
            guard.counters = SimpleNamespace(temperature_scale=10, values=lambda key, **kw: [("tz", values[key])])
            with patch.object(live.WindowsTelemetry, "read", return_value={live.TEMP: acpi}), \
                    patch.object(hwinfo, "time", return_value=100), \
                    patch.object(hwinfo, "snapshot", return_value=data, side_effect=None if data else OSError("missing")):
                row = guard.read()
                self.assertEqual(row["throttle_reasons"], 1)
                if data is None:
                    self.assertIsNone(row["thermal_throttling"])
                    self.assertIn("hwinfo_error", row)
                if emergency:
                    with self.assertRaisesRegex(RuntimeError, "Thermal emergency"):
                        guard.check()
                else:
                    guard.check()
