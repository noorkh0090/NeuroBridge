"""Join bounded runtime records after shutdown, including interrupted sessions."""
import json
from bisect import bisect_right
from collections import Counter
from statistics import fmean, pstdev


def pacing_metrics(capture, submissions, spatial, cap=30):
    """Report actual in-window returns. Never infer rejected timestamps from ID gaps."""
    rows = capture.get("opportunities", [])
    complete = bool(rows) and len(rows) == capture.get("capture_sequence_count")
    if spatial:
        times = [ns / 1e6 for _, _, decision, ns in rows if decision == "submitted"] if complete else []
    else:
        times = [r["return_qpc_s"] * 1000 for r in submissions if r.get("in_window")]
    intervals = [b-a for a,b in zip(times, times[1:])]
    bins = {}
    for _, ns, decision, _ in rows:
        bins.setdefault(ns*cap//10**9, set()).add(decision)
    used = {"readback", "submitted", "late", "not_submitted"}
    return dict(trace_complete=complete, recorded=len(rows), decisions=dict(Counter(r[2] for r in rows)),
                bin_rate_hz=cap or None, occupied_bins_without_attempt=sum(not bool(v & used) for v in bins.values()) if complete and cap else None,
                interval_count=len(intervals), mean_interval_ms=fmean(intervals) if intervals else None,
                jitter_std_ms=pstdev(intervals) if len(intervals)>1 else None,
                intervals_over_50ms=sum(t > 50 for t in intervals) if intervals else None)


def demand_metrics(capture, result, submissions):
    rows = {r[0]: dict(zip(result["frame_trace_fields"], r)) for r in result.get("frame_trace_ns", [])}
    events = capture.get("opportunities", [])
    presented = {r["marker"]: r for r in submissions if "marker" in r}
    grants = result.get("demand_ns", [])
    releases = dict(result.get("slot_release_ns", []))
    offsets = {rows[i]["dequeue"]-ns for i, ns, action, _ in events if action == "readback" and i in rows}
    if len(offsets) != 1:
        return None
    origin = offsets.pop()
    counts = Counter()
    previous = None
    delays = []
    for marker, ns, action, _ in events:
        t = origin + ns
        if action == "readback":
            previous = rows.get(marker)
            index = bisect_right(grants, t)
            if previous and index < len(grants):
                delays.append((grants[index]-previous["ready"])/1e6)
        elif action == "no_demand":
            counts["total"] += 1
            if not previous:
                counts["unknown"] += 1
                continue
            if t < previous["callback"]:
                counts["before_callback"] += 1
            elif t < previous["ready"]:
                counts["callback_to_ready"] += 1
            else:
                counts["after_ready"] += 1
                key = previous["marker"]
                ret = presented.get(key, {})
                for field, label in (("start_qpc_s","after_present_start"), ("return_qpc_s","after_return"),
                                     ("ack_qpc_s","after_ack")):
                    if field in ret and t >= round(ret[field]*1e9):
                        counts[label] += 1
                if key in releases and t >= releases[key]:
                    counts["after_slot_release"] += 1
    return dict(no_demand=dict(counts), matched_readbacks=len(rows.keys() & {r[0] for r in events if r[2]=="readback"}),
                ack_recorded=any("ack_qpc_s" in r for r in submissions), releases_recorded=bool(releases),
                next_grant_minus_ready_mean_ms=fmean(delays) if delays else None, grant_pairs=len(delays))


def recover(directory, result):
    def read(pattern):
        matches = list(directory.glob(pattern))
        if len(matches) != 1:
            return {}
        try:
            return json.loads(matches[0].read_text(encoding="utf8"))
        except (ValueError, OSError):
            return {}

    capture = read("window_capture_*.json")
    presenter = read("presentation.json")
    spatial = result.get("mode") == "spatial"
    pipe = result.get("partial_pipeline", result)
    mailbox = capture.get("live_mailbox") or {}
    seconds = capture.get("measurement_elapsed_s")
    start = capture.get("measurement_start_qpc_seconds")
    end = start + seconds if start is not None and seconds else None
    submissions = presenter.get("submissions", [])
    submitted = capture.get("spatial_submitted") if spatial else presenter.get("submitted_for_presentation")
    window_count = submitted if spatial else presenter.get("submitted_in_window")
    if not spatial and result.get("continuous"):
        window_count = (sum(start <= r["return_qpc_s"] < end for r in submissions)
                        if end and len(submissions) == submitted else None)
    processed = capture.get("spatial_processed") if spatial else pipe.get("completed")
    captured = capture.get("capture_sequence_count")
    readback = 0 if spatial and capture else mailbox.get("read_back")
    accepted = pipe.get("accepted")
    samples = result.get("partial_resource_samples", result.get("python_resource_usage", {}).get("samples", []))
    host = [r["values"] for r in samples]
    native = capture.get("telemetry", [])

    def aggregate(rows, key, fn=fmean):
        return fn([r[key] for r in rows if r.get(key) is not None]) if any(
            r.get(key) is not None for r in rows) else None

    def rate(value):
        return value / seconds if seconds and value is not None else None

    def difference(a, b):
        return a-b if a is not None and b is not None and a >= b else None

    stages = dict(pipe.get("latency_ms", {}))
    stages.update((capture if spatial else presenter).get("latency_ms", {}))
    window = [r["values"] for r in samples if end and start <= r.get("monotonic_ns", -1)/1e9 < end]
    watts = [v.get("package_power_watts") for v in window]
    memory = [v["process_working_set_bytes"] for v in window if v.get("process_working_set_bytes") is not None]
    energy = (fmean(watts)*seconds/window_count if window_count and len(watts)>=2
              and all(w is not None and w>0 for w in watts) else None)
    return dict(demand=demand_metrics(capture, result, submissions) if not spatial else None,
                estimated_submissions_per_joule=1/energy if energy else None,
                estimated_package_j_per_submission=energy, power_window_samples=len(watts),
                python_working_set_change_bytes=memory[-1]-memory[0] if len(memory)>=2 else None,
                software_age_p95_ms=(stages.get("dequeue_to_present_return") or {}).get("p95"),
                pacing=pacing_metrics(capture, submissions, spatial, result.get("processing_cap", 30)),
                accepted_per_readback=accepted / readback if readback and accepted is not None else None,
                display_wh=capture.get("display_wh") if spatial else presenter.get("initial_client_wh"),
                inference_wh=None if spatial else result.get("inference_wh", result.get("resolution_wh")),
                reconstruction_wh=None if spatial else result.get("output_resolution_wh"),
                status=result.get("status"), termination=result.get("error") or result.get("stop_reason")
                or result.get("status"), capture_status=capture.get("status"), presenter_status=presenter.get("status"),
                elapsed_s=seconds, captured=captured, readbacks=readback, accepted=accepted,
                processed=processed, submitted=submitted, submitted_in_window=window_count,
                capture_fps=rate(captured), readback_fps=rate(readback), processed_fps=rate(processed),
                submitted_fps=rate(submitted), useful_fps=rate(window_count),
                input_drops=difference(captured, processed if spatial else accepted),
                output_drops=difference(processed, submitted), unused_readbacks=difference(readback, accepted),
                duplicates=result.get("duplicate_frames"), unfinished=difference(accepted, processed),
                rejected_before_readback=mailbox.get("rejected_before_readback"),
                replaced=mailbox.get("replaced"),
                replaced_percent=(100 * mailbox["replaced"] / readback
                                  if readback and mailbox.get("replaced") is not None else None), latency_ms=stages,
                request_mean_ms=(stages.get("inference") or {}).get("mean"),
                software_age_mean_ms=(stages.get("dequeue_to_present_return") or {}).get("mean"),
                cpu_percent=aggregate(host, "system_cpu_utilization_percent"),
                npu_engine_percent=aggregate(host, "npu_process_busiest_engine_percent"),
                python_gpu_engine_percent=aggregate(host, "gpu_process_busiest_engine_percent"),
                capture_gpu_engine_percent=aggregate(native, "capture_process_busiest_gpu_engine_percent"),
                presenter_gpu_engine_percent=aggregate(host, "presenter_process_busiest_gpu_engine_percent"),
                python_peak_sample_bytes=aggregate(host, "process_working_set_bytes", max),
                capture_peak_bytes=aggregate(native, "process_peak_working_set_bytes", max),
                presenter_peak_bytes=presenter.get("peak_process_working_set_bytes"),
                ram_peak_sample_bytes=aggregate(host, "system_ram_used_bytes", max),
                acpi_peak_c=aggregate(native, "acpi_max_celsius", max),
                core_average_c=aggregate(host, "core_average_c"),
                cpu_peak_c=aggregate(host, "cpu_safety_max_c", max),
                throttling=aggregate(host, "thermal_throttling", any),
                package_w=aggregate(host, "package_power_watts"),
                capture_latency_ms=capture.get("latency_ms"))
