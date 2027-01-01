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
