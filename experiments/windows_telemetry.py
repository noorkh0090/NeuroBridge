"""In-process Windows resource sampling for parallel benchmark windows."""

import ctypes as ct
import math
import os
from ctypes import wintypes as wt
from statistics import fmean
from threading import Event, Thread
from time import perf_counter_ns


INTERVAL_NS = 1_000_000_000
PKG_INSTANCE = "rapl_package0_pkg"
GPU = "gpu_process_busiest_engine_percent"
NPU = "npu_process_busiest_engine_percent"
POWER = "package_power_watts"
TEMP = "thermal_zone_max_celsius"
ENGINE_COUNTER = r"\GPU Engine(*)\Utilization Percentage"
SOURCES = {
    "system_ram_used_bytes": ("bytes", "GlobalMemoryStatusEx"),
    "process_working_set_bytes": ("bytes", "GetProcessMemoryInfo"),
    "system_cpu_utilization_percent": ("percent", "GetSystemTimes"),
    GPU: ("percent", ENGINE_COUNTER),
    NPU: ("percent", ENGINE_COUNTER),
    POWER: ("watts", r"\Energy Meter(*)\Power"),
    TEMP: ("celsius", r"\Thermal Zone Information(*)\High Precision Temperature"),
}


class MemoryStatus(ct.Structure):
    _fields_ = [("length", wt.DWORD), ("load", wt.DWORD)] + [
        (name, ct.c_ulonglong) for name in (
            "total_phys", "available_phys", "total_page", "available_page",
            "total_virtual", "available_virtual", "available_extended_virtual",
        )
    ]


class ProcessMemory(ct.Structure):
    _fields_ = [("size", wt.DWORD), ("page_faults", wt.DWORD)] + [
        (name, ct.c_size_t) for name in (
            "peak_working_set", "working_set", "peak_paged_pool", "paged_pool",
            "peak_nonpaged_pool", "nonpaged_pool", "pagefile", "peak_pagefile",
        )
    ]


class CounterValue(ct.Structure):
    # PDH_FMT_COUNTERVALUE with the double member selected by PDH_FMT_DOUBLE.
    _fields_ = [("status", wt.DWORD), ("value", ct.c_double)]


class CounterItem(ct.Structure):
    _fields_ = [("name", wt.LPWSTR), ("reading", CounterValue)]


def bind(library, name: str, result_type, *arg_types):
    function = getattr(library, name)
    function.restype = result_type
    function.argtypes = arg_types
    return function


def engine_prefix(luid: str) -> str | None:
    try:
        identifier = bytes.fromhex(luid)
    except (TypeError, ValueError):
        return None
    if len(identifier) != 8 or not any(identifier):
        return None
    low = int.from_bytes(identifier[:4], "little")
    high = int.from_bytes(identifier[4:], "little")
    return f"pid_{os.getpid()}_luid_0x{high:08x}_0x{low:08x}_"


class PerformanceCounters:
    """One native PDH query, populated only with recognized hardware counters."""

    def __init__(self) -> None:
        self.query = wt.HANDLE()
        self.handles = {}
        self.paths = {}
        self.unavailable = {}
        self.temperature_scale = 10
        dll = ct.WinDLL("pdh")
        self.close_query = bind(dll, "PdhCloseQuery", wt.DWORD, wt.HANDLE)
        self.collect_query = bind(dll, "PdhCollectQueryData", wt.DWORD, wt.HANDLE)
        self.read_array = bind(
            dll, "PdhGetFormattedCounterArrayW", wt.DWORD, wt.HANDLE, wt.DWORD,
            ct.POINTER(wt.DWORD), ct.POINTER(wt.DWORD), ct.c_void_p,
        )
        add = bind(
            dll, "PdhAddEnglishCounterW", wt.DWORD, wt.HANDLE, wt.LPCWSTR,
            ct.c_size_t, ct.POINTER(wt.HANDLE),
        )
        open_query = bind(
            dll, "PdhOpenQueryW", wt.DWORD, wt.LPCWSTR, ct.c_size_t, ct.POINTER(wt.HANDLE),
        )
        status = open_query(None, 0, ct.byref(self.query))
        for metric in (GPU, POWER, TEMP):
            candidates = [SOURCES[metric][1]]
            if metric == TEMP:
                candidates.append(r"\Thermal Zone Information(*)\Temperature")
            failures = []
            for path in candidates:
                handle = wt.HANDLE()
                error = status or add(self.query, path, 0, ct.byref(handle))
                if error:
                    failures.append(f"{path}: PDH 0x{error:08X}")
                    continue
                self.handles[metric] = handle
                self.paths[metric] = path
                if metric == TEMP and path.endswith(r")\Temperature"):
                    self.temperature_scale = 1
                break
            else:
                self.unavailable[metric] = "; ".join(failures)

    def close(self) -> None:
        if self.query:
            self.close_query(self.query)

    def collect(self) -> bool:
        return bool(self.handles) and self.collect_query(self.query) == 0

    def values(self, metric: str, *, require_all=False):
        handle = self.handles.get(metric)
        if handle is None:
            return
        size, count = wt.DWORD(), wt.DWORD()
        double_format = 0x00000200 | 0x00008000  # PDH_FMT_DOUBLE | PDH_FMT_NOCAP100
        status = self.read_array(handle, double_format, ct.byref(size), ct.byref(count), None)
        if status != 0x800007D2 or not size.value:  # PDH_MORE_DATA
            return
        buffer = ct.create_string_buffer(size.value)
        if self.read_array(handle, double_format, ct.byref(size), ct.byref(count), buffer):
            return
        items = ct.cast(buffer, ct.POINTER(CounterItem))
        if require_all and any(not items[i].name or items[i].reading.status not in (0, 1)
                               or not math.isfinite(items[i].reading.value) for i in range(count.value)):
            return
        if require_all and len({items[i].name.casefold() for i in range(count.value)}) != count.value:
            return
        for index in range(count.value):
            item = items[index]
            if item.name and item.reading.status in (0, 1) and math.isfinite(item.reading.value):
                yield item.name.casefold(), item.reading.value


class WindowsTelemetry:
    def __init__(self, device_luids: dict[str, str]) -> None:
        kernel = ct.WinDLL("kernel32")
        self.memory_status = bind(kernel, "GlobalMemoryStatusEx", wt.BOOL, ct.POINTER(MemoryStatus))
        self.process_memory = bind(
            kernel, "K32GetProcessMemoryInfo", wt.BOOL, wt.HANDLE, ct.POINTER(ProcessMemory), wt.DWORD,
        )
        current_process = bind(kernel, "GetCurrentProcess", wt.HANDLE)
        self.system_times = bind(kernel, "GetSystemTimes", wt.BOOL, *[ct.POINTER(wt.FILETIME)] * 3)
        self.process = current_process()
        gpu_prefix = engine_prefix(device_luids.get("GPU", ""))
        npu_prefix = engine_prefix(device_luids.get("NPU", ""))
        self.engine_prefixes = {GPU: gpu_prefix, NPU: npu_prefix} if gpu_prefix != npu_prefix else {}
        self.memory = MemoryStatus(length=ct.sizeof(MemoryStatus))
        self.working_set = ProcessMemory(size=ct.sizeof(ProcessMemory))
        self.cpu_times = (wt.FILETIME(), wt.FILETIME(), wt.FILETIME())
        self.prev_cpu_times = None
        self.counters = PerformanceCounters()

    def __enter__(self):
        return self

    def __exit__(self, *_exc) -> None:
        self.counters.close()

    def capture(self) -> "TelemetryWindow":
        return TelemetryWindow(self)

    def cpu_percent(self) -> float | None:
        previous = self.prev_cpu_times
        if not self.system_times(*(ct.byref(value) for value in self.cpu_times)):
            self.prev_cpu_times = None
            return None
        self.prev_cpu_times = tuple(
            (value.dwHighDateTime << 32) | value.dwLowDateTime for value in self.cpu_times
        )
        if previous is None:
            return None
        idle, kernel, user = (now - then for now, then in zip(self.prev_cpu_times, previous))
        total = kernel + user  # Kernel time includes idle time.
        return 100 * (total - idle) / total if total > 0 and 0 <= idle <= total else None

    def prime(self) -> bool:
        self.prev_cpu_times = None
        self.cpu_percent()
        return self.counters.collect()

    def read(self, *, zones=None) -> dict:
        """Optionally retain the complete validated zone array from the same PDH read."""
        sample = dict.fromkeys(SOURCES)
        if self.memory_status(ct.byref(self.memory)):
            sample["system_ram_used_bytes"] = self.memory.total_phys - self.memory.available_phys
        if self.process_memory(self.process, ct.byref(self.working_set), self.working_set.size):
            sample["process_working_set_bytes"] = self.working_set.working_set
        sample["system_cpu_utilization_percent"] = self.cpu_percent()
        if self.counters.collect():
            for name, value in self.counters.values(GPU):
                if 0 <= value <= 100:
                    for metric, prefix in self.engine_prefixes.items():
                        current = sample[metric]
                        if prefix and name.startswith(prefix) and (current is None or value > current):
                            sample[metric] = value
            sample[POWER] = next(
                (value / 1000 for name, value in self.counters.values(POWER)
                 if name == PKG_INSTANCE and value >= 0),
                None,
            )
            temperatures = self.counters.values(TEMP, require_all=zones is not None)
            if zones is not None:
                zones.update(temperatures)
                temperatures = zones.items()
            sample[TEMP] = max(
                (value / self.counters.temperature_scale - 273.15 for _, value in temperatures if value > 0),
                default=None,
            )
        return sample

    def describe(self, scenarios: dict) -> dict:
        metrics = {}
        for metric, (unit, default_source) in SOURCES.items():
            available = any(scenario["telemetry"]["summary"][metric]["count"] for scenario in scenarios.values())
            metrics[metric] = {
                "unit": unit,
                "source": self.counters.paths.get(metric, default_source),
                "status": "available" if available else "unavailable",
            }
            if not available:
                counter = GPU if metric == NPU else metric
                reason = "No valid in-window samples."
                if metric in (GPU, NPU):
                    reason = (
                        "No valid per-process engine counter matched the device LUID."
                        if self.engine_prefixes.get(metric)
                        else "No distinct Windows adapter LUID was available from OpenVINO."
                    )
                metrics[metric]["reason"] = self.counters.unavailable.get(counter, reason)
        return {"sample_interval_seconds": INTERVAL_NS / 1e9, "metrics": metrics}


class TelemetryWindow:
    """Sample a single scenario after its benchmark barrier sets the window."""

    def __init__(self, reader: WindowsTelemetry) -> None:
        self.reader = reader
        self.ready = Event()
        self.stop = Event()
        self.worker = Thread(target=self.run, name="windows-telemetry")
        self.start_ns = self.deadline_ns = 0
        self.samples = []
        self.error = None

    def __enter__(self):
        self.worker.start()
        return self

    def __exit__(self, exc_type, *_exc) -> None:
        self.stop.set()
        self.ready.set()
        self.worker.join()
        if exc_type is None and self.error is not None and not getattr(self.reader, 'passive', False):
            raise RuntimeError(f"Windows telemetry worker failed: {self.error}") from self.error

    def begin(self, started_ns: int, deadline_ns: int) -> None:
        self.start_ns, self.deadline_ns = started_ns, deadline_ns
        self.ready.set()

    def run(self) -> None:
        try:
            self.ready.wait()
            if self.stop.is_set():
                return
            self.reader.prime()
            next_sample = self.start_ns + INTERVAL_NS
            while next_sample < self.deadline_ns:
                if self.stop.wait(max(0, next_sample - perf_counter_ns()) / 1e9):
                    break
                if perf_counter_ns() >= self.deadline_ns:
                    break
                values = self.reader.read()
                sampled_ns = perf_counter_ns()
                if sampled_ns >= self.deadline_ns:
                    break
                self.samples.append({
                    "monotonic_ns": sampled_ns,
                    "offset_seconds": (sampled_ns - self.start_ns) / 1e9,
                    "values": values,
                })
                next_sample = self.start_ns + ((sampled_ns - self.start_ns) // INTERVAL_NS + 1) * INTERVAL_NS
        except Exception as error:
            self.error = error

    def summarize(self) -> dict:
        summary = {}
        for metric in SOURCES:
            values = [
                sample["values"][metric] for sample in self.samples if sample["values"][metric] is not None
            ]
            summary[metric] = {
                "status": "available" if values else "unavailable",
                "count": len(values),
                "min": min(values, default=None),
                "mean": fmean(values) if values else None,
                "max": max(values, default=None),
            }
        return {
            "window_start_monotonic_ns": self.start_ns,
            "window_end_monotonic_ns": self.deadline_ns,
            "samples": self.samples,
            "summary": summary,
        }
