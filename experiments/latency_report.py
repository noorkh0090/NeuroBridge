"""Join live QPC traces after drain or summarize a compatible archived metrics.json."""
import argparse
import json
import math
from pathlib import Path
from statistics import median

# Each retained row describes a retired slot, in admission order.
FIELDS = ("marker", "dequeue", "copied", "admitted", "pre_start", "pre_end", "submit",
          "submit_return", "callback", "post_start", "ready", "occupied")


def stats(values):
    if not values:
        return None
    values = sorted(values)
    if not all(math.isfinite(v) and v >= 0 for v in values):
        raise ValueError("Invalid timing or occupancy")
    return {"samples": len(values), "mean": sum(values) / len(values),
            "median": median(values), "max": values[-1],
            **{f"p{p}": values[(len(values) * p + 99) // 100 - 1] for p in (50, 95, 99)}}


def budgets(ns):
    if not ns:
        return None
    return {str(rate): dict(budget_ms=round(1000 / rate, 2), samples=len(ns),
                            within=sum(t * rate <= 10**9 for t in ns)) for rate in (30, 45, 60)}


def qpc_ns(seconds):
    if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("Invalid QPC timestamp")
    return round(seconds * 1e9)


def breakdown(metrics, capture, presenter):
    """Session counts and retained samples have independent denominators."""
    if tuple(metrics.get("frame_trace_fields", FIELDS)) != FIELDS:
        raise ValueError("Unknown frame trace schema")
    frames = {}
    occupied, submit, publication = [], [], []
    previous = 0
    rows = metrics.get("frame_trace_ns", [])
    for row in rows:
        marker, dq, copied, admitted, pre, prepared, start, returned, callback, post, ready, slots = row
        if not all(type(x) is int and x > 0 for x in row) or not (
                previous < marker and dq <= copied <= admitted <= pre <= prepared <= start <= callback <= post <= ready
                and start <= returned <= post and slots <= metrics["queue_depth"]):
            raise ValueError("Invalid frame identity, timestamps or occupancy")
        previous = marker
        frames[marker] = (dq, ready)
        occupied.append(slots)
        submit.append((returned - start) / 1e6)
        publication.append((copied - dq) / 1e6)

    intervals, to_call, elapsed = [], [], []
    retained = missing = 0
    adjacent = False
    previous = 0
    joined = 0
    last_return = 0
    for event in presenter.get("submissions", []):
        marker = event["marker"]
        if type(marker) is not int or marker <= previous:
            raise ValueError("Duplicate or reversed presentation ID")
        previous = marker
        if rows and marker >= rows[0][0] and marker not in frames:
            raise ValueError("Submission ID missing from retained completions")
        if event.get("in_window") is not True:
            adjacent = False
            continue
        retained += 1
        if event.get("return_qpc_s") is None or event.get("start_qpc_s") is None:
            missing += 1
            adjacent = False
            continue
        end = qpc_ns(event["return_qpc_s"])
        start = qpc_ns(event["start_qpc_s"])
        if not last_return <= start <= end or start <= 0:
            raise ValueError("Invalid Present interval")
        if adjacent:
            intervals.append(end - last_return)
        adjacent = True
        last_return = end
        dq = event.get("dequeue_qpc_s")
        if dq is not None:
            dq = qpc_ns(dq)
        if marker in frames:
            source, ready = frames[marker]
            if ready > start or (dq is not None and dq != source):
                raise ValueError("Mismatched frame clocks")
            dq = source
            joined += 1
        if dq is not None:
            if not 0 < dq <= start:
                raise ValueError("Invalid dequeue timestamp")
            to_call.append((start - dq) / 1e6)
            elapsed.append(end - dq)

    output = metrics.get("presentation", {})
    before = metrics.get("drop_breakdown", {})
    after = output.get("drop_breakdown", {})
    native = capture.get("latency_ms", {})
    stages = {k: native.get(k) for k in ("d3d_copy_submit", "staging_map_wait", "bgra_to_rgb",
                                        "bgra_to_bgr", "first_observation_from_paint")}
    stages.update(metrics.get("latency_ms", {}))
    stages.update(presenter.get("latency_ms", {}))
    stages.update(native_input_copy=metrics.get("native_mailbox_copy_ms"),
                  python_output_copy=output.get("python_copy_ms"), dequeue_to_input_copy=stats(publication),
                  start_async_host=stats(submit), in_window_dequeue_to_present_call=stats(to_call),
                  in_window_dequeue_to_present_return=stats([x/1e6 for x in elapsed]),
                  in_window_return_interval=stats([x/1e6 for x in intervals]))
    return dict(stage_ms=stages, display_latency_ms=None,
                device_execution_ms=None, useful_submission_fps=output.get("unique_submission_fps"),
                submitted_in_window=output.get("submitted_in_window"), retained_in_window=retained,
                missing_present_timestamps=missing, missing_latency_pairs=retained - len(elapsed),
                matched_processing_rows=joined, occupied_slots_after_submit=stats(occupied),
                full_at_submit=occupied.count(metrics.get("queue_depth")) if occupied else None,
                dropped_before_accept=metrics.get("dropped_before_accept"), stale_input=before.get("expired"),
                dropped_after_processing=output.get("dropped"), stale_output=after.get("expired"),
                software_latency_budgets=budgets(elapsed), submission_interval_budgets=budgets(intervals))


def archived(path):
    metrics = json.loads(path.read_text(encoding="utf-8"))
    def sibling(record):
        name = record.get("native_result")
        return json.loads(path.with_name(name).read_text(encoding="utf-8")) if name else {}
    report = breakdown(metrics, sibling(metrics), sibling(metrics.get("presentation", {})))
    return dict(status=metrics.get("status"), thermal_screen=metrics.get("thermal_screen"), **report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metrics", type=Path)
    print(json.dumps(archived(parser.parse_args().metrics), indent=2, allow_nan=False))
