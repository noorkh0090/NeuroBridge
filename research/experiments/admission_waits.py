"""Offline Phase 37 paired comparison. No device, telemetry or real-time waits."""
from datetime import UTC, datetime
from itertools import product
import json

from deadline_simulation import END, NS, ROOT, SCENES, simulate, wait_timeout


def run(hz, cap, depth, scene, gap, enabled):
    probe = dict(enabled=enabled, gap_ns=gap, attempts=0, retries=0, wakeups=0,
                 fallbacks=0, wait_ns=0, fallback_ns=0)
    result = simulate(hz, cap, depth, scene, "relative", probe=probe)
    return dict(fallbacks=probe["fallbacks"], requested_fallback_ms=10*probe["fallbacks"],
                actual_fallback_ms=probe["fallback_ns"]/1e6, total_wait_ms=probe["wait_ns"]/1e6,
                retries=probe["retries"], wakeups_s=probe["wakeups"]*NS/END,
                cpu_proxy_attempts_s=probe["attempts"]*NS/END,
                **{k: result[k] for k in ("useful_fps", "residence_ms", "age_ms",
                                           "deadline_misses", "violations")})


def matrix():
    for hz, cap, depth, scene, gap in product((30, 60, 120), (0, 30, 45), (1, 2),
                                              SCENES, (0, 5000, 50000)):
        args = hz, cap, depth, scene, gap
        yield dict(hz=hz, cap=cap, depth=depth, scene=scene, gap_ns=gap,
                   baseline=run(*args, False), candidate=run(*args, True))


if __name__ == "__main__":
    now = datetime.now(UTC)
    path = ROOT / f"results/native_runtime/admission_waits_{now:%Y%m%dT%H%M%S.%fZ}.json"
    report = dict(utc=now.isoformat(), synthetic=True, reference="26436a7561b108b4bdc72241322ecc1e973b68be",
                  percentiles=[50, 95, 99], duration_ns=END,
                  forced_expiry_timeout_ms=[wait_timeout(True, 0, enabled, False) for enabled in (False, True)],
                  cases=list(matrix()))
    with path.open("x", encoding="utf8") as stream:
        json.dump(report, stream, allow_nan=False, separators=(",", ":"))
        stream.write("\n")
    print(path.name)
