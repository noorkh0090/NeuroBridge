"""Offline cross-check and publication sheets for complete Phase 65 replays."""
import json
from pathlib import Path
import sys

import cv2
import numpy as np

from suite65 import compare, X, Y, W, H


def sheet(folder):
    rows = []
    for name in ("native", "2x2", "valar", "contrast", "oracle", "stale"):
        def read(suffix=""):
            img = cv2.imread(str(folder / (name+suffix+".png")))
            if img is None:
                raise ValueError("Missing image " + name + suffix)
            return img
        image = read()
        row = np.full((178, 992, 3), (29, 18, 12), np.uint8)
        cv2.putText(row, name, (8, 95), cv2.FONT_HERSHEY_SIMPLEX, .59, (255,230,90), 1, cv2.LINE_AA)
        row[8:170, 108:396] = cv2.resize(image, (288,162), interpolation=cv2.INTER_AREA)
        crop = np.s_[470:632, 548:710]
        row[8:170, 410:572] = image[crop]
        if name != "native":
            row[8:170, 578:740] = read("_error")[crop]
            row[21:156, 748:988] = read("_rates")
        rows.append(row)
    if not cv2.imwrite(str(folder.parent / (folder.name+".png")), np.vstack(rows)):
        raise IOError("Sheet write failed")


def review(root):
    raw = json.loads((root/"trace.json").read_text())
    stored = json.loads((root/"comparison.json").read_text())
    if raw["status"] != "completed" or not all(c["complete"] for c in raw["cases"]):
        raise ValueError("Interrupted suite")
    if [c["scene"] for c in raw["cases"]] != ["court", "quay"]:
        raise ValueError("Missing comparison scene")
    result = {"tier": raw["adapter"]["tier"], "scenes": {}}
    if root.name == "phase65_20261221T183214.171900Z" and result["tier"] == 0:
        # Original formatter divided SDK enum 2 by 10 after a mandatory Tier 2 check.
        result.update(tier=2, correction="Tier 2 enforced by init65. Raw tier field misformatted.")
    for case in raw["cases"]:
        key = case["scene"]
        data = compare(case)
        if data != stored[key]:
            raise ValueError("Summary mismatch")
        diag = case["diagnostics"]
        if diag["native"]["ps"] != diag["full"]["ps"]:
            raise ValueError("1x1 statistics changed")
        for name, d in diag.items():
            if name not in ("native", "delete") and sum(d["tiles"].values()) != 8*X*Y:
                raise ValueError("Incorrect rate counts")
            if name != "delete" and d["quality"]["hud_changed"]:
                raise ValueError("HUD mismatch")
        # Independently calculate nearest-rank P95 from sorted raw timestamp spans.
        p95 = {}
        for name, m in data["modes"].items():
            samples = sorted(row[0] for b in case["blocks"] if b["mode"] == name for row in b["rows"])
            if len(samples) != 48 or m["gpu_ms"]["p95"] != samples[45]:
                raise ValueError("Wrong percentile or sample count")
            p95[name] = samples[45]
        gap = p95[data["best_eligible"]] - p95["oracle"]
        result["scenes"][key] = dict(
            best_control=data["best_eligible"], deletion_ms=p95["native"]-p95["delete"],
            oracle_gap_ms=gap, budget_for_one_ms_gain_ms=gap-1,
            adaptive_minus_oracle_ms=p95["contrast"]-p95["oracle"],
            native_pixels=W*H, tested_tiles=X*Y, train_screen=data["screen"])
        if (root/key/"native.png").exists():
            sheet(root/key)
    return result


if __name__ == "__main__":
    print(json.dumps(review(Path(sys.argv[1])), indent=2))
