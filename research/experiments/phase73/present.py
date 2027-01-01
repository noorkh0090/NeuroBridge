"""Read-only PresentMon 2 SDK client, restricted to the owned source and preview."""
import ctypes as c
import math
import os
from pathlib import Path
import re
import struct

SDK=Path(os.environ["ProgramFiles"])/"Intel/PresentMon/SDK"
FIELDS=dict(SWAP_CHAIN_ADDRESS="Q",PRESENT_START_QPC="Q",PRESENT_MODE="I",FRAME_TYPE="I",
            RENDER_PRESENT_LATENCY="d",UNTIL_DISPLAYED="d",IN_PRESENT_API="d")


class Element(c.Structure):
    _fields_=[(k,c.c_uint32) for k in ("metric","stat","device","index")]+[
        ("offset",c.c_uint64),("size",c.c_uint64)]


class Observer:
    fields=FIELDS
    def __init__(self):
        self.pids=[]
        self.session=c.c_void_p()
        self.query=c.c_void_p()
        self.size=c.c_uint32()
        header=(SDK/"PresentMonAPI.h").read_text(encoding="utf-8-sig")
        enum=header.split("enum PM_METRIC\n")[1].split("};")[0]
        if "=" in enum:
            raise ValueError("Unsupported SDK enum")
        ids=re.findall(r"^\s*PM_METRIC_(\w+),",enum,re.M)
        self.elements=(Element*len(self.fields))(*(Element(ids.index(k)) for k in self.fields))
        self.api=c.CDLL(str(SDK/"PresentMonAPI2Loader.dll"))

    def call(self,name,*args):
        status=getattr(self.api,name)(*args)
        if status:
            raise RuntimeError(f"{name} status {status}")

    def __enter__(self):
        self.call("pmOpenSession",c.byref(self.session))
        try:
            self.call("pmRegisterFrameQuery",self.session,c.byref(self.query),self.elements,
                      c.c_uint64(len(self.fields)),c.byref(self.size))
            for e,fmt in zip(self.elements,self.fields.values()):
                if e.size!=struct.calcsize(fmt) or e.offset+e.size>self.size.value:
                    raise ValueError("Unexpected frame layout")
            self.buffer=c.create_string_buffer(512*self.size.value)
            return self
        except BaseException:
            self.__exit__()
            raise

    def track(self,pid):
        self.call("pmStartTrackingProcess",self.session,pid)
        self.pids.append(pid)

    def read(self,pid):
        count=c.c_uint32(512)
        self.call("pmConsumeFrames",self.query,pid,self.buffer,c.byref(count))
        if count.value>=512:
            raise RuntimeError("Observer capacity reached")
        rows=[]
        for i in range(count.value):
            row=[]
            for e,fmt in zip(self.elements,self.fields.values()):
                v=struct.unpack_from(fmt,self.buffer,i*self.size.value+e.offset)[0]
                row.append(v if math.isfinite(v) else None)
            rows.append(row)
        return rows

    def __exit__(self,*args):
        for pid in self.pids:
            self.api.pmStopTrackingProcess(self.session,pid)
        if self.query:
            self.api.pmFreeFrameQuery(self.query)
        self.api.pmCloseSession(self.session)
