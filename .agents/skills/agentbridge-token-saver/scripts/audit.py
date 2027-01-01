"""Offline Codex rollout summaries. No command execution or raw content export."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re

FIELDS = ("input_tokens", "cached_input_tokens", "output_tokens",
          "reasoning_output_tokens", "total_tokens")
LABELS = ("input", "cached", "output", "reasoning", "total")


def decode(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    return value if isinstance(value, dict) else {}


def classify(item):
    name = str(item.get("name", "")).lower()
    if name.startswith(("mcp__context_mode__", "mcp__context-mode__", "ctx_")):
        return "ctx_resume" if name.endswith("ctx_resume") else "ctx_other"
    if name in ("exec", "functions.exec"):
        return "exec_wrapper"
    if name not in ("exec_command", "shell", "shell_command", "local_shell", "powershell"):
        if name in ("apply_patch", "write_stdin", "spawn_agent", "wait_agent", "read_file"):
            return name
        return name if name in ("update_plan", "web_search", "view_image") else "other"
    args = decode(item.get("arguments")) or decode(item.get("action"))
    cmd = args.get("cmd") or args.get("command") or ""
    if isinstance(cmd, list):
        cmd = str(cmd[-1]) if cmd else ""
    cmd = str(cmd).lower()
    # Count command-shaped invocations only, never bare mentions in prose.
    start = r'(?:^|[;&|\n(])\s*(?:&\s*)?'
    if re.search(start + r'rtk(?:\.exe)?\s+(?!gain\b|--version)', cmd):
        return "rtk"
    if re.search(start + r'(?:\.[\\/])?nb(?:\.cmd)?\s+(?:analyze|compare)\b', cmd):
        return "agentbridge"
    if re.search(start + r'(?:["\']?[^\n;|]*[\\/])?agentbridge(?:\.exe)?["\']?\s+(?:project|log|analyze|compare|thermal|find|status|changes|map)\b', cmd):
        return "agentbridge"
    if re.search(start + r'git\s+', cmd):
        return "git"
    return "shell"


def turn(stamp):
    return dict(time=stamp, usage=Counter(), calls=Counter(), sizes=Counter(),
                events=0, missing=set(), largest=0)


def parse(path, project=""):
    turns = [turn("")]
    pending = {}
    previous = {}
    warnings = Counter()
    meta = False
    started = False
    last = ""
    with path.open(encoding="utf-8-sig", errors="replace") as stream:
        for line in stream:
            row = decode(line)
            if not row:
                warnings["invalid_lines"] += 1
                continue
            kind = row.get("type")
            p = decode(row.get("payload"))
            what = p.get("type")
            stamp = str(row.get("timestamp") or "")[:19]
            stamp = stamp if re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", stamp) else ""
            last = stamp or last
            if project and not meta and kind != "session_meta":
                continue
            if kind == "session_meta":
                cwd = str(p.get("cwd", "")).replace("\\", "/").rstrip("/")
                if project and project.casefold() not in (cwd.casefold(), cwd.split("/")[-1].casefold()):
                    return None
                meta = True
                if p.get("forked_from_id"):
                    warnings["fork_may_include_history"] += 1
                continue
            if kind == "event_msg" and (what in ("task_started", "turn_started")
                                        or (what == "user_message" and not started)):
                started = started or what != "user_message"
                turns.append(turn(stamp))
            t = turns[-1]
            if not t["time"]:
                t["time"] = stamp
            if kind == "event_msg" and what == "token_count":
                info = decode(p.get("info"))
                totals = decode(info.get("total_token_usage"))
                if not totals:
                    if info.get("last_token_usage"):
                        warnings["no_cumulative_usage"] += 1
                    continue
                if any(type(totals.get(k)) is not int or totals[k] < 0
                       for k in ("input_tokens", "output_tokens", "total_tokens")):
                    warnings["invalid_usage"] += 1
                    continue
                current = {k: totals[k] for k in FIELDS if type(totals.get(k)) is int}
                if current["total_tokens"] < previous.get("total_tokens", 0):
                    warnings["counter_reset"] += 1
                    previous = {}
                for key in FIELDS:
                    if key not in current or (previous and key not in previous):
                        t["missing"].add(key)
                        continue
                    diff = current[key] - previous.get(key, 0)
                    if diff < 0:
                        t["missing"].add(key)
                        warnings["counter_anomaly"] += 1
                        continue
                    t["usage"][key] += diff
                previous = current
                t["events"] += 1
            if kind != "response_item":
                continue
            ident = p.get("call_id")
            if what in ("function_call", "custom_tool_call", "local_shell_call"):
                category = classify(p) if what != "local_shell_call" else classify(dict(p, name="local_shell"))
                t["calls"][category] += 1
                if ident:
                    pending[ident] = t, category
            elif what in ("function_call_output", "custom_tool_call_output"):
                owner, category = pending.pop(ident, (t, "unmatched"))
                value = p.get("output", "")
                text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
                size = len(text.encode("utf-8", errors="replace"))
                owner["sizes"][category] += size
                owner["largest"] = max(owner["largest"], size)
    if project and not meta:
        return None
    if pending:
        warnings["unpaired_calls"] += len(pending)
    return [t for t in turns if t["events"] or t["calls"] or t["sizes"]], warnings, last


def summarize(t):
    u = t["usage"]
    counts = {label: u[key] if t["events"] and key not in t["missing"] else None
              for key, label in zip(FIELDS, LABELS)}
    if counts["cached"] is not None and counts["input"] >= counts["cached"]:
        counts["uncached"] = counts["input"] - counts["cached"]
    else:
        counts["uncached"] = None
    return dict(utc=t["time"], **counts, calls=dict(t["calls"]),
                tool_output_bytes=dict(t["sizes"].most_common()), largest_output=t["largest"])


def audit(path, project):
    parsed = parse(path, project)
    if not parsed:
        return None
    turns, warnings, end = parsed
    if not turns:
        return None
    combined = turn(turns[0]["time"])
    for t in turns:
        for key in ("calls", "sizes", "usage"):
            combined[key].update(t[key])
        combined["missing"].update(t["missing"])
        combined["events"] += t["events"]
        combined["largest"] = max(combined["largest"], t["largest"])
    return dict(session=path.stem[-8:] if re.fullmatch("[0-9a-f]{8}", path.stem[-8:]) else "local",
                end_utc=end, warnings=dict(warnings), summary=summarize(combined),
                turns=[summarize(t) for t in turns])


def show(row):
    print(" ", row["utc"], " ".join(f"{k}={row[k] if row[k] is not None else '?'}"
          for k in (*LABELS, "uncached")))
    print("  Calls", row["calls"], "Output bytes", row["tool_output_bytes"],
          "Largest", row["largest_output"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default="", help="Exact folder name or absolute path")
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--turns", type=int, default=3, help="Largest turns per session")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--source", type=Path, default=Path(os.environ.get("CODEX_HOME") or
                        Path.home() / ".codex") / "sessions")
    args = parser.parse_args()
    if args.limit < 1 or args.turns < 0:
        parser.error("Use a positive limit and nonnegative turns")
    files = [args.source] if args.source.is_file() else sorted(
        args.source.rglob("*.jsonl"), key=lambda p: p.stat().st_mtime_ns, reverse=True)
    reports = []
    skipped = 0
    for path in files:
        try:
            report = audit(path, args.project)
        except (OSError, ValueError, TypeError, RecursionError):
            skipped += 1
            continue
        if report:
            reports.append(report)
            if len(reports) >= args.limit:
                break
    if args.json:
        print(json.dumps(dict(skipped=skipped, sessions=reports)))
    else:
        for r in reports:
            print("Session", r["session"], "through", r["end_utc"], "UTC", r["warnings"])
            show(r["summary"])
            if len(r["turns"]) > 1 and args.turns:
                print(" Largest turns by recorded tokens")
                for row in sorted(r["turns"], key=lambda t: t["total"] or 0, reverse=True)[:args.turns]:
                    show(row)
        print("Cached is part of input. Reasoning is part of output. Calls are observed requests only.")
        print("No billing, hook execution or savings inferred. Unreadable files:", skipped)
    if not reports:
        if not args.json:
            print("No matching recorded sessions. Check --source and --project.")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
