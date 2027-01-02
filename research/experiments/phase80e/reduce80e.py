"""Offline VALAR analysis. Require exact setting matches before comparison."""
from pathlib import Path
import json
import sys

import bench80e
import reduce80d as d
import reduce80c as host
from crops import contact_sheet
import numpy as np


def histogram(data,width,rate,choices):
    if width not in bench80e.WIDTHS or rate not in (1,4,5,6):
        raise ValueError("Unexpected scene or policy")
    w,h=width//8,(width*9//16+7)//8
    images=np.frombuffer(data,np.uint8).reshape(4,h,w)
    if h==113 and images[:,-1].any():
        raise ValueError("Partial tile row was shaded coarsely")
    rows=[]
    for i,(image,choice) in enumerate(zip(images,choices,strict=True)):
        if choice not in ({0,6,5} if rate==6 else {0} if rate==1 else {rate}):
            raise ValueError("Invalid shading choice")
        allowed={0,1,4,5} if choice==6 else {0,int(choice)}
        if choice==6 and i==0:
            allowed={0}
        if not set(np.unique(image))<=allowed or (rate==1 and image.any()):
            raise ValueError("Unexpected shading image")
        rows.append(dict(zip(("1x1","1x2","2x1","2x2"),
                             [int(np.sum(image==v)) for v in (0,1,4,5)])))
    return rows


def measures(folder,c):
    row=d.case_result(folder)
    if not c["complete"]:
        return row
    if not c["adaptive"] or c["width"] not in bench80e.WIDTHS:
        raise ValueError("Wrong replay")
    (w,h,target),a=d.read(folder/"adaptive.txt")
    clock,t=d.read(folder/"ticks.txt")
    _,u=d.read(folder/"early.txt")
    if ((w,h,target)!=(c["width"]//8,(c["width"]*9//16+7)//8,c["target"])
            or a.shape!=(len(t),7) or not np.array_equal(a[:,:3].sum(axis=1),t[:,9])
            or (a[:,:3]<0).any() or (a[:,1]<=0).any() or (a[:,6]<0).any() or (a[:,6]>np.arange(len(a))).any()
            or (np.diff(a[:,6])<0).any()):
        raise ValueError("PS, tile dimensions or retirement mismatch")
    d.ordered(np.column_stack([t[:,11],a[:,3:5],u[:,21]]))
    end=c["warm"]+c["count"]
    block=a[c["warm"]:end]
    if target:
        if not np.any(block[:,6]) or not set(a[:,5])<={0,6,5}:
            raise ValueError("Invalid feedback")
        if c.get("controller_version")==2 and (a[:c["warm"],5].any() or
                (c["width"] in (1536,1920) and (a[:,5]==5).any())):
            raise ValueError("Unqualified feedback policy")
    elif np.any(a[:,5]!=(0 if c["rate"]==1 else c["rate"])):
        raise ValueError("Unexpected controller switch")
    row.update(target=target,tiles=[w,h],transitions=int(np.count_nonzero(np.diff(block[:,5]))),
               decisions={int(v):int(np.sum(block[:,5]==v)) for v in np.unique(block[:,5])},
               depth_prepare_ms=d.stats((block[:,4]-block[:,3])*1000./clock[0]) if c["level"] else None,
               ps_segments={k:d.stats(block[:,i]) for i,k in enumerate(("before","opaque","after"))})
    if c["rate"]:
        row["sample_tiles"]=histogram((folder/"rates.bin").read_bytes(),c["width"],c["rate"],
                                      a[end+np.array([0,1,2,20]),5])
    return row


def matched(a,b):
    return a["complete"] and b["complete"] and all(a[k]==b[k] for k in
        ("display","warm","tail","count","sync","limit","drain","level","shadow","valar","life"))


def report(folder,reference=None):
    cases={p.parent:host.load(p.parent) for p in sorted(folder.glob("*/raw.json"))}
    if not cases:
        raise ValueError("Empty session")
    rows={p:measures(p,c) for p,c in cases.items()}
    def control(c,arm):
        return next((p for p,b in cases.items() if matched(c,b) and b["arm"]==arm
                     and b["width"]==c["width"] and b["mode"]==c["mode"]),None)
    if reference:
        native=host.load(reference)
        if not native.get("adaptive") or native["width"]!=1920 or native["arm"]!="intact" or native["mode"]!=0:
            raise ValueError("Expected intact native reference")
        native_row=measures(reference,native)
    for p,c in cases.items():
        if not c["complete"]:
            continue
        row=rows[p]
        if reference:
            if not matched(c,native):
                raise ValueError("Native setting mismatch")
            row["native"]=reference.parent.name+"/"+reference.name
            row["quality"]=host.assess(reference,p)
            row["vs_native_pct"]=100*(row["submitted_hz"]/native_row["submitted_hz"]-1)
        full,base=control(c,"fullrate"),control(c,"intact")
        if full and base:
            identity=all(m["changed_rgb10_pixels"]==0 for m in host.assess(base,full))
            metrics=d.rate_quality(full,p)
            row.update(fullrate_exact=identity,vs_fullrate=metrics,
                       sample_pass=identity and d.rate_screen(metrics),
                       saved_opaque_pct=100*(1-row["ps_segments"]["opaque"]["mean"]/
                                             rows[full]["ps_segments"]["opaque"]["mean"]),
                       hz_vs_full_pct=100*(row["submitted_hz"]/rows[full]["submitted_hz"]-1))
    out=d.ROOT/"results"/folder.name
    out.mkdir()
    (out/"summary.json").write_text(json.dumps(list(rows.values()),indent=2,allow_nan=False)+"\n")
    if reference and len(cases)==5 and all(c["complete"] and c["stage"]=="screen" for c in cases.values()):
        contact_sheet([reference,*cases],out/"crops.png")


if __name__=="__main__":
    report(*map(Path,sys.argv[1:]))
