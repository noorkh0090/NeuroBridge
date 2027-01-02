"""Cross-check the two real 80D orders. Never infer performance from the tile policy."""
from pathlib import Path
import json
import sys

import reduce80e as e
from reduce80e import host, d, np
from fit80d import tiles
from compare80d import pairs, replay
from crops import contact_sheet


def mixed(x,cut):
    near,far,dx,dy=x.astype(float).transpose(2,0,1)
    span=far-near
    use=((far<.055)|(near>.145)) & (span<.003) & (span<=.0025) & (np.maximum(dx,dy)<=.001)
    value=np.where(dx<dy,4,1)
    value=np.where((np.minimum(abs(near-.1),abs(far-.1))>.055)&(span<.0015),5,value)
    return np.where(use & (not cut),value,0).astype(np.uint8)


def audit(first,second,stock,features):
    a,b=replay(first),replay(second)
    rows=pairs(first,second)
    native=stock/"1"
    nc=host.load(native)
    def compatible(p):
        c=host.load(p)
        # The only drain change is after all four diagnostic images.
        return host.compatible(dict(c,tail=nc["tail"]),nc) and c["valar"]==nc["valar"]
    if (not all(compatible(p) for p in [*a.values(),*b.values(),features])
            or host.load(features)["arm"]!="hybrid" or host.load(features)["width"]!=1280):
        raise ValueError("Mismatched native or feature reference")
    result={"inputs":[str(p.name) for p in (first,second,stock)],
            "estimated_features":features.parent.name+"/"+features.name,
            "policy_estimate_only":[],"arms":{}}
    for i,(x,_) in enumerate(tiles(features)):
        m=mixed(x,i==0)
        result["policy_estimate_only"].append({str(k):int((m==k).sum()) for k in (0,1,4,5)})
    for arm,records in rows.items():
        same=[int(np.count_nonzero(np.any(host.rgb(a[arm],i)!=host.rgb(b[arm],i),axis=2))) for i in range(4)]
        if any(same):
            raise ValueError("Camera order mismatch")
        q=d.rate_quality(a["fullrate"],a[arm])
        if arm=="intact" and any(m["changed_rgb10_pixels"] for m in host.assess(a["fullrate"],a[arm])):
            raise ValueError("1x1 control changed the image")
        result["arms"][arm]=dict(
            order_changed_rgb10=same,vs_full=q,passes_screen=d.rate_screen(q),
            vs_native=host.assess(native,a[arm]),
            hz_change_pct=[100*(r["submitted_hz"]/base["submitted_hz"]-1)
                           for r,base in zip(records,rows["fullrate"])],
            ps_removed_pct=[100*(1-r["ps_invocations"]["mean"]/base["ps_invocations"]["mean"])
                           for r,base in zip(records,rows["fullrate"])])
    dest=d.ROOT/"results"/second.name
    with (dest/"crosscheck.json").open("x") as f:
        f.write(json.dumps(result,indent=2,allow_nan=False)+"\n")
    contact_sheet([native,a["intact"],a["fullrate"],a["half"],a["coarse"]],dest/"crops.png")


if __name__=="__main__":
    audit(*map(Path,sys.argv[1:]))
