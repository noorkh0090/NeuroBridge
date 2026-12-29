// SM5.1 integration of AMD FidelityFX FSR 1 EASU. Local MIT headers only.
// See research/EXTERNAL_REFERENCES.md R29. No RCAS, half conversion or gamma change.
#define A_GPU 1
#define A_HLSL 1
#define FSR_EASU_F 1
#include "ffx_a.h"
cbuffer Params : register(b0) { uint2 size; uint2 outputSize; };
Texture2D<float4> image : register(t0);
RWTexture2D<float4> target : register(u0);
SamplerState linearClamp : register(s0);
AF4 FsrEasuRF(AF2 p) { return image.GatherRed(linearClamp,p); }
AF4 FsrEasuGF(AF2 p) { return image.GatherGreen(linearClamp,p); }
AF4 FsrEasuBF(AF2 p) { return image.GatherBlue(linearClamp,p); }
#include "ffx_fsr1.h"

[numthreads(64,1,1)]
void easu(uint lane:SV_GroupIndex, uint3 group:SV_GroupID) {
    uint4 c0,c1,c2,c3;
    FsrEasuCon(c0,c1,c2,c3,size.x,size.y,size.x,size.y,outputSize.x,outputSize.y);
    uint2 base=group.xy*16+ARmp8x8(lane);
    [unroll] for(uint k=0;k<4;k++){
        uint2 xy=base+8*uint2(k&1,k>>1);
        if(all(xy<outputSize)){
            float3 color;
            FsrEasuF(color,xy,c0,c1,c2,c3);
            target[xy]=float4(color,1);
        }
    }
}
