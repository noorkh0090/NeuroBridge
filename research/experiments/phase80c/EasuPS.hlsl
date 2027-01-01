// Spatial resolve for linear, tone-mapped scene color. See AMD-FSR-LICENSE.txt
// in phase78a. Reuse the host's display transform and premultiplied overlay.
#include "ShaderUtility.hlsli"
#include "PresentRS.hlsli"
#define A_GPU 1
#define A_HLSL 1
#define FSR_EASU_F 1
#include "ffx_a.h"
cbuffer Params : register(b0) { uint2 sceneSize; uint2 outputSize; };
Texture2D<float3> scene : register(t0);
Texture2D<float4> ui : register(t1);
SamplerState linearClamp : register(s0);
AF4 FsrEasuRF(AF2 p) { return sqrt(saturate(scene.GatherRed(linearClamp,p))); }
AF4 FsrEasuGF(AF2 p) { return sqrt(saturate(scene.GatherGreen(linearClamp,p))); }
AF4 FsrEasuBF(AF2 p) { return sqrt(saturate(scene.GatherBlue(linearClamp,p))); }
#include "ffx_fsr1.h"

[RootSignature(Present_RootSig)]
float3 main(float4 position : SV_Position) : SV_Target0 {
    uint4 a,b,c,d;
    FsrEasuCon(a,b,c,d,sceneSize.x,sceneSize.y,sceneSize.x,sceneSize.y,
               outputSize.x,outputSize.y);
    float3 color;
    FsrEasuF(color,uint2(position.xy),a,b,c,d);
    float4 overlay = ui[uint2(position.xy)];
    return overlay.rgb + (1-overlay.a)*ApplyDisplayProfile(color*color, DISPLAY_PLANE_FORMAT);
}
