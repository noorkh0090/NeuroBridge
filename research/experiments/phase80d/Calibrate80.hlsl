// Diagnostic targets only, after timing. Encode the actual scene's two
// display-space filter responses in the existing excluded replay snapshots.
#include "ShaderUtility.hlsli"
#include "PresentRS.hlsli"
Texture2D<float3> scene : register(t0);
SamplerState linearClamp : register(s0);
cbuffer Params : register(b0) { float2 stepUV; };

[RootSignature(Present_RootSig)]
float3 main(float4 pos:SV_Position, float2 uv:TexCoord0) : SV_Target0 {
    float3 c=scene.SampleLevel(linearClamp,uv,0);
    float3 avg=.25*(scene.SampleLevel(linearClamp,uv+stepUV,0)
        +scene.SampleLevel(linearClamp,uv-stepUV,0)
        +scene.SampleLevel(linearClamp,uv+float2(stepUV.x,-stepUV.y),0)
        +scene.SampleLevel(linearClamp,uv+float2(-stepUV.x,stepUV.y),0));
    float3 k=float3(.212671,.715160,.072169);
    return float3(dot(k,ApplyDisplayProfile(c,DISPLAY_PLANE_FORMAT)),
                  dot(k,ApplyDisplayProfile(saturate(c+c-avg),DISPLAY_PLANE_FORMAT)),
                  dot(k,ApplyDisplayProfile(saturate(1.4*c-.4*avg),DISPLAY_PLANE_FORMAT)));
}
