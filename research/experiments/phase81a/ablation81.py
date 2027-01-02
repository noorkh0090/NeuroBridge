"""Remove the host TAA anchor from the oracle. Reuse the same raw samples and targets."""
import json

import cv2
import numpy as np

from replay81 import (COUNT,TRACKS,dataset,metrics,output,regions,save,summarize)
from temporal81 import Replay,gray,segments


def directional(img):
    # Current-only alternative. Restore contrast across the dominant edge normal
    # and limit overshoot to the immediate neighborhood.
    y=gray(img)
    sx=cv2.convertScaleAbs(cv2.Sobel(y,cv2.CV_16S,1,0))
    sy=cv2.convertScaleAbs(cv2.Sobel(y,cv2.CV_16S,0,1))
    blur=cv2.GaussianBlur(img,(1,3),0)
    cv2.copyTo(cv2.GaussianBlur(img,(3,1),0),(sx>sy).astype(np.uint8),blur)
    sharp=cv2.addWeighted(img,1.6,blur,-.6,0)
    return cv2.min(cv2.max(sharp,cv2.erode(img,None)),cv2.dilate(img,None))


def ablate(root):
    folder=output(root)
    clips=dataset(root)
    primary=json.loads((folder/"quality.json").read_bytes())
    manifest=json.loads((folder/"manifest.json").read_bytes())
    if any(manifest["controls"][k]["sha256"]!=c.sha for k,c in clips.items()):
        raise ValueError("Mismatched input")
    replay=Replay(clips["single"])
    rows=[]
    previous={}
    for i in range(COUNT):
        if i%8==0:
            original=json.loads((root/(TRACKS[i//8]+".json")).read_bytes())
        state=replay.next(i)
        if state["flow"] is None:
            previous.clear()
        truth=clips["native"].rgb(i)
        masks=regions(truth,state)
        row={k:original[i%8][k] for k in ("low","high")}
        candidates=dict(segments(state["current"],state["current"].copy(),state["warped"],truth,"raw"))
        candidates["directional_current"]=directional(state["current"])
        candidates["directional_temporal"]=directional(state["temporal"])
        for name,image in candidates.items():
            row[name],previous[name]=metrics(truth,image,state,masks,previous.get(name))
        if row["raw0"]!=original[i%8]["current"]:
            raise ValueError("Current control drift")
        rows.append(row)
        if i%8==7:
            print(TRACKS[i//8],summarize(rows[-8:])["raw4"]["recovery_pct"],flush=True)
    test=summarize(rows[24:])
    if test["low"]!=primary["test"]["low"] or test["high"]!=primary["test"]["high"]:
        raise ValueError("Baseline drift")
    save(folder/"ablation.json",dict(dataset=root.name,test=test,all_frames=summarize(rows),
            tracks={name:summarize(rows[i*8:i*8+8]) for i,name in enumerate(TRACKS)}))
