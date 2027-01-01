"""Replay the historical swap comparison without initializing OpenVINO."""
from pathlib import Path
import json
import numpy as np

ROOT = Path(__file__).resolve().parents[3]


def historical():
    d = json.loads((ROOT/"results/phase59_20261220T181657.200435Z/swap.json").read_text())
    run = d["sources"][0]
    latencies = []
    ids = paints = 0
    for b in run["blocks"]:
        if b["buffers"] != 3:
            continue
        a,z = b["bounds"]
        cohort = {i for i,p in enumerate(run["paints"],1) if a<=p[3]<z}
        output = [r for r in b["rows"] if r[7] in cohort and r[16]==1]
        latencies.extend(r[15]-r[1] for r in output)
        ids += len({r[7] for r in output})
        paints += len(cohort)
    return dict(paints=paints, unique=ids, n=len(latencies), mean=float(np.mean(latencies)),
                p95_p99=np.percentile(latencies,[95,99],method="inverted_cdf").tolist())


if __name__=="__main__":
    print(historical())
