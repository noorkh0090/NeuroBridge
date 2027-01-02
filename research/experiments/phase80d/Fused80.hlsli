// Appended to the existing SSAO prepare PSO. Four 8x8 cells in a
// 16x16 group share the host's normalized, linear depth in g_CacheW.
#ifdef RATE
RWTexture2D<uint> rates : register(u6);
#endif
#ifndef RATE_ONLY
RWByteAddressBuffer exported : register(u5);
#endif
#ifdef GPU_ONLY
#include "Gain80.hlsli"
#endif
groupshared float4 spans[64];
float4 reducePair(float4 x, float4 y) {
    return float4(min(x.x,y.x),max(x.yzw,y.yzw));
}
void exportDepth(uint2 group, uint2 thread) {
    uint i=(thread.x*2)|(thread.y*32);
    float4 z=float4(g_CacheW[i],g_CacheW[i+1],g_CacheW[i+16],g_CacheW[i+17]);
    uint tile=(thread.x>>2)+2*(thread.y>>2);
    uint lane=(thread.x&3)+4*(thread.y&3);
    uint t=16*tile+lane;
    spans[t]=float4(min(min(z.x,z.y),min(z.z,z.w)),max(max(z.x,z.y),max(z.z,z.w)),
                    max(abs(z.x-z.y),abs(z.z-z.w)),max(abs(z.x-z.z),abs(z.y-z.w)));
    GroupMemoryBarrierWithGroupSync();
    if(lane<4){
        spans[t]=reducePair(reducePair(spans[t],spans[t+4]),
                            reducePair(spans[t+8],spans[t+12]));
    }
    GroupMemoryBarrierWithGroupSync();
    if(lane==0){
        spans[t]=reducePair(reducePair(spans[t],spans[t+1]),
                            reducePair(spans[t+2],spans[t+3]));
    }
    GroupMemoryBarrierWithGroupSync();
#ifdef RATE
    // Only wholly defocused, low depth-range tiles in this specific lens preset.
    // Host DoF circle of confusion radius = 16 * abs(z - .10) / .24.
    uint2 at=group*2+uint2(tile&1,tile>>1);
    uint w,h;
    rates.GetDimensions(w,h);
    if(lane==0 && at.x<w && at.y<h){
        float2 extent=spans[t].xy;
        bool eligible=(extent.y<.055 || extent.x>.145) && extent.y-extent.x<.003;
        uint choice=NbRate;
        if(NbRate==6){
            // Avoid the 32-pose camera cut and silhouettes. Coarsen the
            // smoother direction first. No luminance or history dependency.
            float2 slope=spans[t].zw;
            float spread=extent.y-extent.x;
            float blur=min(abs(extent.x-.10),abs(extent.y-.10));
            choice=slope.x<slope.y ? 4 : 1;
            if(blur>.055 && spread<.0015) choice=5;
            if(max(slope.x,slope.y)>.001 || spread>.0025 || NbCut) choice=0;
        }
        // 900 lines leave a partial bottom row. No padding may select coarse shading.
        rates[at]=eligible && !(h==113 && at.y==112) ? choice : 0;
    }
#endif
#ifndef RATE_ONLY
    if(lane==0 && !(tile&1) && group.x<80 && group.y<45){
        uint address=group.x+80*(2*group.y+(tile>>1));
#ifdef GPU_ONLY
        exported.Store(4*address,f32tof16(gain(spans[t]))|(f32tof16(gain(spans[t+16]))<<16));
#else
        uint4 pair=f32tof16(spans[t])|(f32tof16(spans[t+16])<<16);
        [unroll] for(uint c=0;c<4;c++) exported.Store(4*(address+c*7200),pair[c]);
#endif
    }
#endif
}
