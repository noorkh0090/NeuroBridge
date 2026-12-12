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
    for i in range(count):
        kind, _, _, label, unit, value = READING.unpack_from(data, offset + stride * i)
        name = label.split(b"\0")[0].decode("ascii", "replace").lower()
        units = unit.split(b"\0")[0].lower()
        if kind == 3 and units == b"rpm" and math.isfinite(value) and 0 <= value < 100000:
            fans.append(value)
        elif "thermal throttling" in name:
            if value not in (0, 1):
                raise ValueError("invalid HWiNFO throttle flag")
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
            else:
                continue
            if not units.endswith(b"c") or not 0 < value <= 130:
                raise ValueError("invalid HWiNFO CPU temperature or units")
            target.append(value)
    if not ((averages or cores) and maxima and packages and throttles):
        raise ValueError("missing HWiNFO core temperatures, Core Max, CPU Package or thermal throttling")
    return dict(hwinfo_poll_unix_s=poll, core_average_c=fmean(cores or averages),
                cpu_sensor_counts=[len(group) for group in (cores, averages, maxima, packages, throttles)],
                core_max_c=max(maxima), cpu_package_c=max(packages), package_readings_c=packages,
                hottest_core_reading_c=max(cores + averages), thermal_throttling=any(throttles),
                fan_rpm=max(fans, default=None))


class Reader:
    def __init__(self):
        self.poll = self.advanced_ns = None
        self.counts = None

    def read(self, now_ns):
        row = decode(snapshot())
        if self.counts is not None and self.counts != row["cpu_sensor_counts"]:
            raise ValueError("HWiNFO CPU sensor coverage changed")
        self.counts = row["cpu_sensor_counts"]
        poll = row["hwinfo_poll_unix_s"]
        if not 0 <= int(time()) - poll <= 3 or (self.poll is not None and poll < self.poll):
            raise ValueError("old or invalid HWiNFO poll timestamp")
        if poll != self.poll:
            self.poll, self.advanced_ns = poll, now_ns
        if now_ns - self.advanced_ns > 3_000_000_000:
            raise ValueError("HWiNFO publisher stopped advancing")
        return row
