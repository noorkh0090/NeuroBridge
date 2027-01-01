"""Offline CPU light mask for a fixed 90-degree horizontal FOV and positive view Z."""
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np


def cells():
    # Four sides at near and far. Ball around their AABB contains the convex cell.
    z,y,x=np.indices((8,18,32)).reshape(3,-1)
    return np.stack([np.stack(((x+i)/16-1,(9-y-j)/16,np.ones_like(z)),axis=1)
                     * (0.125*2**(z+k))[:,None]
                     for k in (0,1) for j in (0,1) for i in (0,1)])


def encode(vertices,spots):
    """One bit per light in shader order. Keep the lamp's emissive sphere too."""
    if len(spots)>32 or not np.isfinite(spots).all():
        raise ValueError("Invalid light list")
    center=(vertices.min(0)+vertices.max(0))/2
    radius=np.linalg.norm(vertices-center,axis=2).max(0)+1e-4
    words=np.zeros(len(center),dtype='<u4')
    for i,(x,y,z,u,v,w,reach,size,outer) in enumerate(spots):
        if abs(np.linalg.norm([u,v,w])-1)>1e-6 or min(size,reach)<=0 or not 0<=outer<=np.pi:
            raise ValueError("Invalid spot")
        delta=center-[x,y,z]
        distance=np.linalg.norm(delta,axis=1)
        # Upper bound on axis projection versus lower bound on cos(angle)*distance.
        c=np.cos(outer)
        lower=np.maximum(distance-radius,0) if c>=0 else distance+radius
        inside=(delta*[u,v,w]).sum(1)+radius>=c*lower-1e-5*distance
        words[(distance<=radius+size)|((distance<=reach+radius)&inside)] |= np.uint32(1<<i)
    return words.tobytes()


def select(ready,key,deadline_ns):
    """Snapshot at Forward recording. None selects the original GPU loop immediately."""
    if ready is None:
        return None
    tag,published_ns,mask=ready
    if tag==key and published_ns<=deadline_ns and type(mask) is bytes and len(mask)==18432:
        return mask
    return None


def missing(words,points,spots):
    # Independent point test using the angle formula in the Filament shader.
    misses=0
    for i,s in enumerate(spots):
        delta=points-s[:3]
        d=np.linalg.norm(delta,axis=2)
        angle=np.arccos(np.clip((delta*s[3:6]).sum(2)/np.maximum(d,1e-12),-1,1))
        required=(d<s[7])|((d<s[6])&(angle<s[8]))
        misses+=int(np.count_nonzero(required & ((words & (1<<i))==0)))
    return misses


def screen():
    path=Path(os.getenv("NB_INTEL","D:/Intel Projects"))/"VRS-DoF-master/VRS-DoF-master/Build/Media/Bistro.scene.xml"
    lights=ET.fromstring("<root>"+path.read_text()+"</root>").find("VanillaScene/Lights")
    def vector(light,name):
        return np.fromstring(light.findtext(name).strip("{}"),sep=",")
    world=np.array([[*vector(l,"Position"),*vector(l,"Direction"),
                     *[float(l.findtext(k)) for k in ("Range","Size","SpotOuterAngle")]]
                    for l in lights if l.findtext("Type")=="3"])
    if len(world)!=14:
        raise ValueError("Unexpected Bistro light set")
    vertices=cells()
    points=np.concatenate([vertices,vertices.mean(0,keepdims=True)])
    rows=[]
    for frame,x in enumerate((3,6,9)):
        # Synthetic horizontal cameras facing world +Y, up +Z.
        spots=world[:,[0,2,1,3,5,4,6,7,8]].copy()
        spots[:,:3]-=[x,1.65,-7]
        mask=encode(vertices,spots)
        key=(frame,1,1)  # sequence, camera revision, ordered light revision
        words=np.frombuffer(select((key,1,mask),key,1),dtype='<u4')
        misses=missing(words,points,spots)
        negative=missing(np.zeros_like(words),points,spots)
        if misses or not negative:
            raise ValueError("Coverage check failed")
        rows.append(dict(camera_world=[x,-7,1.65],checks=len(spots)*len(words)*len(points),
                         omitted_required=misses,corrupt_mask_misses=negative,
                         excluded_pairs=sum(len(spots)-int(v).bit_count() for v in words),
                         total_pairs=len(spots)*len(words)))
    return dict(scope="offline geometric screen, synthetic views, no raster or timing",
                grid_xyz=[32,18,8],light_count=len(world),mask_bytes=len(mask),
                min_range=float(world[:,6].min()),max_range=float(world[:,6].max()),views=rows)


if __name__=="__main__":
    data=screen()
    root=Path(__file__).resolve().parents[3]/datetime.now(UTC).strftime("results/phase71_%Y%m%dT%H%M%S.%fZ")
    root.mkdir()
    (root/"clusters.json").write_text(json.dumps(data,indent=2)+"\n")
    print(root.name,data)
