// Same five bilinear taps as the host. Only the sharpening coefficient changes.
#include "ShaderUtility.hlsli"
#include "PresentRS.hlsli"
#include "weights80.h"
Texture2D<float3> scene : register(t0);
Texture2D<float4> ui : register(t1);
ByteAddressBuffer gain : register(t2);
SamplerState linearClamp : register(s0);
cbuffer Params : register(b0) { float2 stepUV; };

#ifndef FIXED_GAIN
float readGain(int2 p){
    p=clamp(p,int2(0,0),int2(159,89));
    uint n=p.y*160+p.x;
    return saturate(f16tof32(gain.Load((n>>1)*4)>>((n&1)*16)));
}
float filterGain(float2 p){
    float2 a=p/12-.5, f=frac(a);
    int2 base=int2(floor(a));
    return lerp(lerp(readGain(base),readGain(base+int2(1,0)),f.x),
                lerp(readGain(base+int2(0,1)),readGain(base+1),f.x),f.y);
}
#endif

[RootSignature(Present_RootSig)]
float3 main(float4 pos:SV_Position, float2 uv:TexCoord0) : SV_Target0 {
#ifdef FIXED_GAIN
    float k=fixed80;
#else
    float k=filterGain(uv*float2(1920,1080));
#endif
    float3 c=scene.SampleLevel(linearClamp,uv,0);
    float3 avg=.25*(scene.SampleLevel(linearClamp,uv+stepUV,0)
        +scene.SampleLevel(linearClamp,uv-stepUV,0)
        +scene.SampleLevel(linearClamp,uv+float2(stepUV.x,-stepUV.y),0)
        +scene.SampleLevel(linearClamp,uv+float2(-stepUV.x,stepUV.y),0));
    float4 overlay=ui[(int2)pos.xy];
    return overlay.rgb+(1-overlay.a)*ApplyDisplayProfile(c+k*(c-avg),DISPLAY_PLANE_FORMAT);
}
