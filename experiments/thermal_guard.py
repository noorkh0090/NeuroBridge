"""Shared Windows safety checks for guarded offline, live and research experiments."""
import ctypes as ct
from ctypes import wintypes as wt
from threading import Event
from time import perf_counter_ns, time_ns

import hwinfo
from windows_telemetry import GPU, TEMP, WindowsTelemetry, bind

EMERGENCY_C = 95


def passive_gate(guard, samples, stop=None):
    """Validate the emergency monitor once, independently of optional CPU diagnostics."""
    guard.prime()
    samples.append(guard.read())
    guard.check()
    if stop is not None and stop.is_set():
        raise KeyboardInterrupt


class Guard(WindowsTelemetry):
    """Cross-check the same ACPI fields that the native capture process checks."""

    def __init__(self, luids, sample_cpu=False):
        super().__init__(luids)
        self.cpu_sensors = hwinfo.Reader() if sample_cpu else None
        self.failure_sample = None
        self.affected = False
        self.thermal_paths = {}
        self.presenter_pid = None
        self.last_read_ns = 0
        self.zones = None
        self.failed = Event()
        self.reason = None
        add = bind(ct.WinDLL("pdh"), "PdhAddEnglishCounterW", wt.DWORD, wt.HANDLE,
                   wt.LPCWSTR, ct.c_size_t, ct.POINTER(wt.HANDLE))
        for metric, counter in (("coarse_kelvin", "Temperature"), ("throttle_reasons", "Throttle Reasons"),
                                ("passive_limit_percent", "% Passive Limit")):
            handle = wt.HANDLE()
            path = rf"\Thermal Zone Information(*)\{counter}"
            status = add(self.counters.query, path, 0, ct.byref(handle)) if self.counters.query else None
            self.thermal_paths[metric] = dict(path=path, pdh_status=f"0x{status:08X}" if status is not None else None)
            if status == 0:
                self.counters.handles[metric] = handle

    def prime(self):
        if not super().prime():
            self.reason = "Thermal safety counter initialization failed."
            self.failed.set()
            raise RuntimeError(self.reason)
        return True

    def read(self):
        started = perf_counter_ns()
        high = {}
        collected_from = time_ns()
        sample = super().read(zones=high)
        sample.update(pdh_read_start_unix_ns=collected_from, pdh_read_end_unix_ns=time_ns())
        coarse = dict(self.counters.values("coarse_kelvin", require_all=True))
        throttle = dict(self.counters.values("throttle_reasons", require_all=True))
        passive = dict(self.counters.values("passive_limit_percent", require_all=True))
        if self.zones is None:
            self.zones = set(high)
        valid = (bool(high) and self.zones == high.keys() == coarse.keys()
                 and self.counters.temperature_scale == 10
                 and all(abs(high[k] / 10 - coarse[k]) <= 1 and 0 <= high[k] / 10 - 273.15 <= 130
                         for k in high))
        sample.update(
            safety_valid=valid,
            throttle_reasons=max((v for k, v in throttle.items() if k in high and v >= 0), default=None),
            passive_limit_percent=min((v for k, v in passive.items() if k in high and 0 <= v <= 100), default=None),
        )
        if self.presenter_pid is not None:
            prefix = f"pid_{self.presenter_pid}_"
            sample["presenter_process_busiest_gpu_engine_percent"] = max(
                (value for name, value in self.counters.values(GPU)
                 if name.startswith(prefix) and 0 <= value <= 100), default=None)
        if getattr(self, "cpu_sensors", None):
            sample.update(self.cpu_sensors.optional_sample(started))
        self._check_emergency(sample, started, valid)
        limit = sample["passive_limit_percent"]
        if (sample["throttle_reasons"] or (limit is not None and limit < 100)
                or sample.get("thermal_throttling") or sample.get("throttle_ambiguous")):
            self.affected = True
        sample["thermal_state"] = ("excluded" if self.reason else "affected" if self.affected
                                   else "observed" if "hwinfo_poll_unix_s" in sample else "acpi_only")
        return sample

    def _check_emergency(self, sample, started, valid):
        temperature = max((v for v in (sample.get(TEMP), sample.get("cpu_safety_max_c"))
                           if v is not None), default=None)
        sample["safety_max_c"] = temperature
        stalled = perf_counter_ns() - (self.last_read_ns or started) > 3_000_000_000
        if stalled:
            sample["safety_valid"] = False
        if temperature is not None and temperature >= EMERGENCY_C:
            self.reason = f"Thermal emergency at {temperature:.2f} C."
        elif sample.get("critical_temperature"):
            self.reason = "Thermal emergency: current critical temperature flag."
        elif stalled:
            self.reason = "Thermal safety sampling stalled."
        elif not valid or sample.get(TEMP) is None or not 0 <= sample[TEMP] <= 130:
            sample["safety_valid"] = False
            self.reason = "Thermal safety counters are missing or inconsistent."
        if self.reason:
            if not self.failed.is_set():
                self.failure_sample = sample
            self.failed.set()
        else:
            self.last_read_ns = started

    def screen(self, samples):
        """Describe sensor observations independently of benchmark validity."""
        if self.failed.is_set():
            return "excluded"
        if self.affected:
            return "affected"
        polls = set()
        for sample in samples:
            values = sample["values"]
            if not values.get("cpu_coverage", True) or not values.get("throttle_known", True):
                return "insufficient_coverage"
            polls.add(values.get("hwinfo_poll_unix_s"))
        if None in polls or len(polls) < 2:
            return "insufficient_coverage"
        return "clear"

    def check(self):
        if not self.failed.is_set() and (not self.last_read_ns or perf_counter_ns() - self.last_read_ns > 3_000_000_000):
            self.reason = "Thermal safety sampling stalled."
            self.failed.set()
        if self.failed.is_set():
            raise RuntimeError(self.reason)
