"""One-to-one crops of measured VALAR backbuffer samples, outside the timed region."""
from pathlib import Path
import sys

from reduce80c import compatible, load, rgb, as8, cv2, np


def crops(screen, scale, dest):
    columns = [screen/"0", scale/"0", screen/"1", scale/"1", scale/"3"]
    native = load(columns[0])
    arms = [load(p) for p in columns]
    if ([(a["mode"],a["width"]) for a in arms] !=
            [(0,1920),(3,1600),(3,1536),(2,1536),(3,1280)]
            or not all(compatible(a,native) for a in arms)):
        raise ValueError("Mismatched screen and scale replays")
    contact_sheet(columns,dest)


def contact_sheet(columns,dest):
    panels=[]
    for p in columns:
        a=rgb(p,0)
        b=rgb(p,3)
        panels.append(np.vstack([a[:44,:252],a[108:260,890:1142],
                                 a[492:644,546:798],b[20:172,530:782]]))
    if dest.exists():
        raise FileExistsError(dest)
    if not cv2.imwrite(str(dest),as8(np.hstack(panels))[:,:,::-1]):
        raise OSError(dest)


if __name__ == "__main__":
    crops(*map(Path,sys.argv[1:]))
