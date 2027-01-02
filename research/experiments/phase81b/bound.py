"""Distinguish failure of the exact training target from failure to regress its coefficients."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from learn import correct, design, label
from hdr import SOURCE, ROOT, Replay, byte, data, hdr, resize


def bound(root):
    stamp = datetime.now(timezone.utc)
    dest = ROOT/"results"/stamp.strftime("phase81b_bound_%Y%m%dT%H%M%S.%fZ")
    print(dest.name,flush=True)
    clips = data.dataset(root)
    manifest = json.loads((data.output(root)/"manifest.json").read_bytes())
    if any(c.sha!=manifest["controls"][k]["sha256"] for k,c in clips.items()):
        raise ValueError("Unexpected inputs")
    c = clips["low"]
    replay = Replay(c,lambda i:hdr(c.plane["pre"][i]))
    prev,rows = {},[]
    for i in range(24,64):
        if c.cut[i]:
            prev.clear()
        state = replay.next(i)
        _,axes = design(state)
        ref = byte(hdr(clips["native"].plane["taa"][i]))
        low = byte(resize(hdr(c.plane["taa"][i])))
        masks = data.regions(ref,state)
        row = {}
        for k,img in (("low",low),("high",byte(resize(hdr(clips["high"].plane["taa"][i])))),
                      ("raw_target",state["temporal"]),("taa_target",low)):
            if k.endswith("_target"):
                img = correct(img,axes,label(img,axes,ref))
            row[k],prev[k] = data.metrics(ref,img,state,masks,prev.get(k))
        rows.append(row)
    data.save(dest/"targets.json",dict(dataset=root.name,test=data.summarize(rows),
        tracks={name:data.summarize(rows[k*8:k*8+8]) for k,name in enumerate(data.TRACKS[3:])}))


if __name__=="__main__":
    bound(Path(sys.argv[1]) if len(sys.argv)>1 else SOURCE)
