"""Read the current CPU sensor publication from HWiNFO's Windows SM2 interface."""
import ctypes as ct
from ctypes import wintypes as wt
import math
import re
from statistics import fmean
from struct import Struct
from time import time

from windows_telemetry import bind

HEADER = Struct("<4sIIq6I")
READING = Struct("<III128s128x16sd")
HISTORY = Struct("<ddd")  # ValueMin, ValueMax, ValueAvg following SM2 Value
NAME = r"Global\HWiNFO_SENS_SM2"
kernel = ct.WinDLL("kernel32", use_last_error=True)
open_mapping = bind(kernel, "OpenFileMappingW", wt.HANDLE, wt.DWORD, wt.BOOL, wt.LPCWSTR)
map_view = bind(kernel, "MapViewOfFile", ct.c_void_p, wt.HANDLE, wt.DWORD, wt.DWORD, wt.DWORD, ct.c_size_t)
unmap = bind(kernel, "UnmapViewOfFile", wt.BOOL, ct.c_void_p)
close = bind(kernel, "CloseHandle", wt.BOOL, wt.HANDLE)


def layout(header):
    signature, version, _, poll, start, size, groups, offset, stride, count = HEADER.unpack(header)
    if (signature != b"HWiS" or version != 2 or start < HEADER.size or size < 264 or not groups
            or offset < start + size * groups or stride < READING.size or not count
            or offset + stride * count > 16 * 1024 * 1024):
        raise ValueError("inactive, empty or unsupported HWiNFO SM2 layout")
    return poll, offset, stride, count


def snapshot():
    # Open existing data only. Never create a mapping or keep a stopped publisher alive.
    handle = open_mapping(4, False, NAME)
    if not handle:
        raise OSError(f"HWiNFO SM2 unavailable (WinError {ct.get_last_error()}). "
                      "Check Sensors and Shared Memory Support.")

    def copy(length):
        view = map_view(handle, 4, 0, 0, length)
        if not view:
            raise ct.WinError(ct.get_last_error())
        try:
            return ct.string_at(view, length)
        finally:
            unmap(view)

    try:
        for _ in range(3):
            header = copy(HEADER.size)
            _, offset, stride, count = layout(header)
            data = copy(offset + stride * count)
            if data[:HEADER.size] == header == copy(HEADER.size):
                return data
        raise ValueError("HWiNFO publication changed during read")
    finally:
        close(handle)


def decode(data):
    poll, offset, stride, count = layout(data[:HEADER.size])
    if len(data) < offset + stride * count:
        raise ValueError("truncated HWiNFO publication")
    cores, averages, maxima, packages, throttles, fans = [], [], [], [], [], []
    individual, flags = {}, []
    clocks, critical, power = {}, [], []
    invalid = False
    channels = []
    _, _, _, _, start, size, groups, *_ = HEADER.unpack_from(data)
    for i in range(count):
        pos = offset + stride * i
        kind, group, ident, label, unit, value = READING.unpack_from(data, pos)
        name = label.split(b"\0")[0].decode("ascii", "replace").lower()
        units = unit.split(b"\0")[0].lower()
        if (name in ("cpu package", "cpu package power", "core max") or "critical temperature" in name):
            # Keep duplicate labels distinct, including the original SM2 sensor group.
            channel = dict(index=i, group=group, id=ident, label=name, kind=kind,
                           unit=unit.split(b"\0")[0].decode("latin1"), value=value if math.isfinite(value) else None)
            if group < groups:
                base = start + group * size
                channel["sensor"] = data[base+8:base+136].split(b"\0")[0].decode("ascii", "replace")
                channel["sensor_id"], channel["instance"] = Struct("<II").unpack_from(data, base)
            channels.append(channel)
        if kind == 3 and units == b"rpm" and math.isfinite(value) and 0 <= value < 100000:
            fans.append(value)
        elif kind == 5 and name == "cpu package power" and units == b"w" and math.isfinite(value) and value >= 0:
            power.append(value)
        elif kind == 6 and units == b"mhz" and "core" in name and math.isfinite(value) and value >= 0:
            clocks[f"{group}:{ident}:{name}"] = value
        elif kind == 8 and units == b"yes/no" and "critical temperature" in name and value in (0, 1):
            critical.append(bool(value))
        elif "thermal throttling" in name:
            if value not in (0, 1):
                invalid = True
                continue
            known = (kind == 8 and units == b"yes/no" and
                     re.fullmatch(r"(?:core|package/ring|(?:p-|e-)?core (?:\(lp\) )?#?\d+) thermal throttling", name))
            peak = None
            if stride >= READING.size + HISTORY.size:
                maximum = HISTORY.unpack_from(data, pos + READING.size)[1]
                if maximum in (0, 1):
                    peak = bool(maximum)
            flags.append(dict(label=name, group=group, id=ident, kind=kind,
                              unit=units.decode("ascii", "replace"), current=bool(value),
                              interpretation="current" if known else "ambiguous", historical_max=peak))
            if known:
                throttles.append(bool(value))
        elif kind == 1:
            if name == "core temperatures":
                target = averages
            elif name == "core max":
                target = maxima
            elif name == "cpu package":
                target = packages
            elif re.fullmatch(r"(?:(?:p|e|lp e)-)?core (?:\(lp\) )?#?\d+(?: \([pe]-core\))?", name):
                target = cores
                key = f"{group}:{ident}:{name}"
            else:
                continue
            if not units.endswith(b"c") or not 0 < value <= 130:
                invalid = True
                continue
            if target is cores:
                if key in individual:
                    invalid = True
                    value = max(value, individual[key])
                individual[key] = value
            target.append(value)
    return dict(hwinfo_poll_unix_s=poll, hwinfo_channels=channels, core_average_c=fmean(cores) if cores else None,
                cpu_coverage=bool(not invalid and cores and maxima and packages and throttles),
                cpu_safety_max_c=max(cores + averages + maxima + packages, default=None),
                cpu_sensor_counts=[len(group) for group in (cores, averages, maxima, packages, throttles)],
                core_max_c=max(maxima, default=None), cpu_package_c=max(packages, default=None), package_readings_c=packages,
                hottest_core_reading_c=max(cores + averages, default=None),
                thermal_throttling=any(throttles) if throttles else None,
                hwinfo_package_watts=power or None,
                core_clocks_mhz=clocks or None, critical_temperature=any(critical) if critical else None,
                core_temperatures_c=individual, throttle_flags=flags,
                throttle_ambiguous=any(f["current"] and f["interpretation"] == "ambiguous" for f in flags),
                throttle_known=bool(throttles), fan_rpm=max(fans, default=None))


class Reader:
    def __init__(self):
        self.poll = self.advanced_ns = None
        self.counts = None
        self.hot = {}
        self.last_ns = None

    def optional_sample(self, now_ns):
        try:
            return self.read(now_ns)
        except (OSError, ValueError) as error:
            return dict(hwinfo_error=str(error), fan_rpm=None, core_clocks_mhz=None,
                        core_average_c=None, core_max_c=None, cpu_package_c=None,
                        hwinfo_package_watts=None, critical_temperature=None,
                        thermal_throttling=None, cpu_safety_max_c=None)

    def read(self, now_ns):
        try:
            return self._read(now_ns)
        except (ValueError, OSError):
            self.hot.clear()
            self.last_ns = self.advanced_ns = self.poll = None
            raise

    def _read(self, now_ns):
        row = decode(snapshot())
        coverage = (row["cpu_sensor_counts"], set(row["core_temperatures_c"]),
                    {(f["group"], f["id"], f["label"], f["kind"], f["unit"]) for f in row["throttle_flags"]})
        poll = row["hwinfo_poll_unix_s"]
        if not 0 <= int(time()) - poll <= 3 or (self.poll is not None and poll < self.poll):
            raise ValueError("old or invalid HWiNFO poll timestamp")
        if self.last_ns is not None and now_ns < self.last_ns:
            raise ValueError("HWiNFO clock reversed")
        self.last_ns = now_ns
        fresh = poll != self.poll
        if fresh:
            if self.poll is not None and (poll - self.poll > 3 or now_ns - self.advanced_ns > 3_000_000_000):
                # The current publication is fresh, but continuous coverage was lost.
                self.hot.clear()
                row["cpu_coverage"] = False
                row["hwinfo_gap"] = True
            self.poll, self.advanced_ns = poll, now_ns
        if now_ns - self.advanced_ns > 3_000_000_000:
            raise ValueError("HWiNFO publisher stopped advancing")
        if not row["cpu_coverage"] or (self.counts is not None and self.counts != coverage):
            self.hot.clear()
            row["cpu_coverage"] = False
        self.counts = coverage
        for key, temp in row["core_temperatures_c"].items():
            if temp < 90:
                self.hot.pop(key, None)
            elif fresh:
                self.hot.setdefault(key, now_ns)
        durations = {k: (self.advanced_ns - start) / 1e9 for k, start in self.hot.items()}
        row.update(fresh_publication=fresh, sample_ns=now_ns, core_90_seconds=durations)
        if row["critical_temperature"] or (row["cpu_safety_max_c"] is not None and row["cpu_safety_max_c"] >= 95):
            row["cpu_indicator"] = "emergency"
        elif row["thermal_throttling"]:
            row["cpu_indicator"] = "current throttling"
        elif row["throttle_ambiguous"] or not row["throttle_known"]:
            row["cpu_indicator"] = "ambiguous throttling metadata"
        elif any(seconds >= 10 for seconds in durations.values()):
            row["cpu_indicator"] = "sustained core"
        return row
