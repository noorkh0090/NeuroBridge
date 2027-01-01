// Optimized reference. Same fitted parameters, no cross-device export or list split.
#define GPU_ONLY
#include "Depth80.hlsl"
#include "weights80.h"

float gain(float4 x){
    x=f16tof32(f32tof16(x));
    float g=0;
    [unroll] for(uint i=0;i<12;i++){
        float4 w=float4(stem80[4*i],stem80[4*i+1],stem80[4*i+2],stem80[4*i+3]);
        float v=max(0,dot(w,x)+bias80[i]);
        g+=head80[i]*f16tof32(f32tof16(v));
    }
    return g;
}

[numthreads(8,5,1)]
void main(uint3 id:SV_DispatchThreadID){
    uint2 p=id.xy*uint2(16,8);
    uint lo=f32tof16(gain(tile(p)));
    uint hi=f32tof16(gain(tile(p+uint2(8,0))));
    features.Store(4*(id.x+80*id.y),lo|(hi<<16));
}
