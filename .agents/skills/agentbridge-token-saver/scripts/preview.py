"""Bounded diagnostic preview of a trusted local log."""
import argparse
from collections import deque
from pathlib import Path
import re

def preview(path):
    first, tail = [], deque(maxlen=6)
    n = 0
    with path.open(encoding="utf-8-sig", errors="replace") as stream:
        for n, raw in enumerate(stream, 1):
            line = raw.rstrip()
            if not line:
                continue
            if re.search(r"password|authorization|bearer |api[_-]?key|secret|token[=:]|private key", line, re.I):
                line = "[sensitive line omitted]"
            item = (n, line[:240] + ("…" if len(line) > 240 else ""))
            if len(first) < 8 and re.search(r"error|fail|fatal|panic|warning|traceback|denied|blocked", line, re.I):
                first.append(item)
            tail.append(item)
    rows = dict(first + list(tail))
    print(f"{path.stat().st_size} bytes, {n} lines, showing {len(rows)}. Inspect original for omissions.")
    for i in sorted(rows):
        print(f"{i} {rows[i]}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    preview(parser.parse_args().log)
