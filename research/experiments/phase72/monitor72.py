"""Session-level readings from the existing one-second passive sampler."""
import ctypes as ct
import math
import struct

import samples
from suite55 import Guard, watchdog, ov
from windows_telemetry import GPU, ProcessMemory, engine_prefix
import hwinfo


def display():
    # DEVMODEW dmSize, dmPelsWidth/Height, dmDisplayFlags and dmDisplayFrequency.
    buf=ct.create_string_buffer(220)
    struct.pack_into("<H",buf,68,len(buf))
    if ct.windll.user32.EnumDisplaySettingsW(None,-1,buf):
        w,h,_,hz=struct.unpack_from("<4I",buf,172)
        return dict(primary_wh=[w,h],refresh_hz=hz if hz>1 else None)
    return None


def adapters():
    core=ov.Core()
    ids={}
    for name in ("GPU","NPU"):
        try:
            prefix=engine_prefix(core.get_property(name,"DEVICE_LUID"))
        except (RuntimeError,ValueError,TypeError):
            continue
        if prefix:
            ids[name]=prefix[prefix.index("_luid_"):]
    return ids if len(set(ids.values()))==len(ids) else {}


def engines(values,ids,pid):
    out={k:None for k in ("gpu_3d","gpu_videodecode","gpu_copy","gpu_compute","gpu_videoencode",
                          "renderer_gpu","renderer_npu")}
    for name,value in values:
        if not 0<=value<=100:
            continue
        for device,prefix in ids.items():
            if prefix not in name:
                continue
            kind=name.partition("_engtype_")[2].split("_")[0].rstrip("0123456789")
            keys=["gpu_"+kind] if device=="GPU" else []
            if pid and name.startswith(f"pid_{pid}_"):
                keys.append("renderer_"+device.lower())
            for key in keys:
                if key in out and (out[key] is None or out[key]<value):
                    out[key]=value
    return out


def clock_mhz():
    try:
        data=hwinfo.snapshot()
        _,start,stride,count=hwinfo.layout(data[:hwinfo.HEADER.size])
        readings=[]
        for i in range(count):
            kind,_,_,label,unit,v=hwinfo.READING.unpack_from(data,start+i*stride)
            if (kind==6 and label.split(b"\0")[0].lower()==b"gpu clock"
                    and unit.split(b"\0")[0].lower()==b"mhz" and math.isfinite(v) and v>=0):
                readings.append(v)
        return readings[0] if len(readings)==1 else None
    except (OSError,ValueError,struct.error,RuntimeError):
        return None


def monitor(child,case):
    ids=adapters()
    case["display"]=display()
    case["mapped_devices"]=sorted(ids)

    class Observed(Guard):
        def read(self):
            sample=super().read()
            proc=child.process
            memory=ProcessMemory(size=ct.sizeof(ProcessMemory))
            sample["renderer_working_set_bytes"]=(memory.working_set if proc and
                self.process_memory(int(proc._handle),ct.byref(memory),memory.size) else None)
            sample["available_ram_bytes"]=self.memory.available_phys if sample["system_ram_used_bytes"] is not None else None
            sample["busiest_instance_percent"]=engines(self.counters.values(GPU),ids,proc.pid if proc else None)
            sample["gpu_clock_mhz"]=clock_mhz() if sample.get("fresh_publication") else None
            return sample
    return watchdog(child,case,guard_factory=Observed)
