"""PTQ feasibility on the context convolution only. Never infer native precision from ports."""
from time import perf_counter
import numpy as np
import openvino as ov
import models62 as nn


def mixed(layers):
    op=ov.opset13
    x=op.parameter([1,4,90,160],np.float16)
    def quant(v,lo,hi,n):
        a,b=[op.constant(np.array([t],np.float16)) for t in (lo,hi)]
        return op.fake_quantize(v,a,b,a,b,n)
    z=x
    for i,w in enumerate(layers):
        k=op.constant(w)
        if i==1:
            z=quant(z,0,2,256)
            k=quant(k,-1,1,255)
        pad=[w.shape[-1]//2]*2
        z=op.relu(op.convolution(z,k,[1,1],pad,pad,[1,1]))
    return ov.Model([z],[x])


def probe(result,auth):
    layers=nn.fit()["B"]
    feature=nn.model.features(nn.model.heldout("grove",1)[0])
    expected=nn.forward(feature,layers)
    core=ov.Core()
    for device in ("NPU","GPU"):
        auth()
        rec=result.setdefault("ptq",{})[device]={}
        rec["capabilities"]=core.get_property(device,"OPTIMIZATION_CAPABILITIES")
        graph=mixed(layers)
        start=perf_counter()
        net=core.compile_model(graph,device,{"PERFORMANCE_HINT":"LATENCY"})
        rec["compile_ms"]=1000*(perf_counter()-start)
        devices=rec["devices"]=net.get_property("EXECUTION_DEVICES")
        if not devices or any(d.split(".")[0]!=device for d in devices):
            raise RuntimeError("Mixed device mismatch")
        request=net.create_infer_request()
        np.copyto(request.get_input_tensor().data[0],feature.transpose(2,0,1))
        request.infer()
        rec["ms"]=[]
        for _ in range(8):
            auth()
            t=perf_counter()
            request.infer()
            rec["ms"].append(1000*(perf_counter()-t))
        rec["max_error"]=float(abs(request.get_output_tensor().data[0].transpose(1,2,0)-expected).max())
        try:
            runtime=net.get_runtime_model()
            rec["runtime"]=[{k:str(v.value) for k,v in node.get_rt_info().items()
                             if k in ("layerType","runtimePrecision")} for node in runtime.get_ops()]
        except RuntimeError as exc:
            rec["unavailable"]=str(exc)
