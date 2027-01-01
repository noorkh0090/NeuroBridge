// Optimized reference. Same fitted parameters, no cross-device export or list split.
#define GPU_ONLY
#include "Depth80.hlsl"
#include "Gain80.hlsli"

[numthreads(8,5,1)]
void main(uint3 id:SV_DispatchThreadID){
    uint2 p=id.xy*uint2(16,8);
    uint lo=f32tof16(gain(tile(p)));
    uint hi=f32tof16(gain(tile(p+uint2(8,0))));
    features.Store(4*(id.x+80*id.y),lo|(hi<<16));
}
