"""Shared Windows safety checks for guarded offline, live and research experiments."""
import ctypes as ct
from ctypes import wintypes as wt
from threading import Event
from time import perf_counter_ns, sleep

import hwinfo
from windows_telemetry import GPU, TEMP, WindowsTelemetry, bind

START_C = 75
WARNING_C = 85
EMERGENCY_C = 95


def passive_gate(guard, samples, stop=None):
    """Require three cool samples and publisher progress for CPU-monitored runs."""
    guard.prime()
    for i in range(5):
        if i:
            sleep(1)
        row = guard.read()
        samples.append(row)
        guard.check()
        if stop is not None and stop.is_set():
            raise KeyboardInterrupt
        if row["safety_max_c"] > START_C:
            raise RuntimeError(f"Thermal warning: start requires at most {START_C} C")
        if i >= 2:
            polls = [s["hwinfo_poll_unix_s"] for s in samples if "hwinfo_poll_unix_s" in s]
            if not polls or polls[-1] > polls[0]:
                return
    raise RuntimeError("Thermal safety unavailable: HWiNFO publication stalled.")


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
        sample = super().read()
        high = dict(self.counters.values(TEMP, require_all=True))
        coarse = dict(self.counters.values("coarse_kelvin", require_all=True))
        throttle = dict(self.counters.values("throttle_reasons", require_all=True))
        passive = dict(self.counters.values("passive_limit_percent", require_all=True))
        if self.zones is None:
            self.zones = set(high)
        valid = (bool(high) and self.zones == high.keys() == coarse.keys() == throttle.keys() == passive.keys()
                 and self.counters.temperature_scale == 10
                 and all(abs(high[k] / 10 - coarse[k]) <= 1 and 0 <= high[k] / 10 - 273.15 <= 130
                         and 0 <= throttle[k] and 0 <= passive[k] <= 100 for k in high))
        sample.update(safety_valid=valid, throttle_reasons=max(throttle.values(), default=None),
                      passive_limit_percent=min(passive.values(), default=None))
        if self.presenter_pid is not None:
            prefix = f"pid_{self.presenter_pid}_"
            sample["presenter_process_busiest_gpu_engine_percent"] = max(
                (value for name, value in self.counters.values(GPU)
                 if name.startswith(prefix) and 0 <= value <= 100), default=None)
        temperature = sample.get(TEMP)
        if valid and temperature is not None:
            # Never mask a hotter zone if the aggregate and strict reads disagree.
            temperature = max(temperature, max(high.values()) / 10 - 273.15)
        if getattr(self, "cpu_sensors", None):
            try:
                sample.update(self.cpu_sensors.read(started))
                if temperature is not None and "hwinfo_poll_unix_s" in sample:
                    temperature = max(temperature, sample["core_max_c"], sample["cpu_package_c"],
                                      sample["hottest_core_reading_c"], sample["core_average_c"])
            except (OSError, ValueError) as error:
                sample.update(safety_valid=False, hwinfo_error=str(error), fan_rpm=None)
                self.reason = f"Thermal safety unavailable: {error}"
        sample["safety_max_c"] = temperature
        if perf_counter_ns() - (self.last_read_ns or started) > 3_000_000_000:
            sample["safety_valid"] = False
            self.reason = "Thermal safety sampling stalled."
        elif not valid or sample.get(TEMP) is None or not 0 <= sample[TEMP] <= 130:
            sample["safety_valid"] = False
            self.reason = "Thermal safety counters are missing or inconsistent."
        elif temperature >= EMERGENCY_C:
            self.reason = f"Thermal emergency at {temperature:.2f} C."
        elif temperature >= WARNING_C:
            self.reason = f"Thermal warning at {temperature:.2f} C."
        elif sample["throttle_reasons"] or sample["passive_limit_percent"] < 100:
            self.reason = "Thermal warning: ACPI throttling or passive limiting."
        elif sample.get("thermal_throttling") or sample.get("throttle_ambiguous") or not sample.get("throttle_known", True):
            self.reason = "Thermal warning: current or unresolved CPU throttling."
        if temperature is not None and temperature > START_C:
            self.affected = True
        sample["thermal_state"] = ("excluded" if self.reason else "affected" if getattr(self, "affected", False)
                                   else "observed" if "hwinfo_poll_unix_s" in sample else "acpi_only")
        if self.reason:
            if not self.failed.is_set():
                self.failure_sample = sample
            self.failed.set()
        else:
            self.last_read_ns = started
        return sample

    def admission_cap(self, requested):
        return min(requested or 15, 15) if self.affected else requested

    def screen(self, samples):
        """A clear screen is necessary but never sufficient for a fair comparison."""
        if self.failed.is_set():
            return "excluded"
        if self.affected:
            return "affected"
        polls = {s["values"].get("hwinfo_poll_unix_s") for s in samples}
        if None in polls or len(polls) < 2:
            return "insufficient_coverage"
        return "clear"

    def check(self):
        if not self.failed.is_set() and (not self.last_read_ns or perf_counter_ns() - self.last_read_ns > 3_000_000_000):
            self.reason = "Thermal safety sampling stalled."
            self.failed.set()
        if self.failed.is_set():
            raise RuntimeError(self.reason)
