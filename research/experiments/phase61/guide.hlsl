#define TAPS 16
#include "../phase54/scene.hlsl"
RWStructuredBuffer<uint> planes : register(u2);
RWStructuredBuffer<uint> residual : register(u3);
float luma(int2 p) {
    return dot(image[p].rgb,float3(.299,.587,.114));
}

// 16 triples per 8x8 input tile. Four FP16 features in planar order.
float4 features(int2 cell) {
    float2 energy=0;
    float peak=0;
    [unroll] for(int j=0;j<16;j++){
        int2 p=cell*8+2*int2(j%4,j/4);
        float y=luma(p);
        float2 d=abs(y-float2(luma(p+int2(1,0)),luma(p+int2(0,1))));
        energy+=d;
        peak=max(peak,max(d.x,d.y));
    }
    return float4(energy/16,peak,1);
}
[numthreads(4,4,1)]
void prepare(uint2 id:SV_DispatchThreadID) {
    if(id.y>=90) return;
    uint i=id.y*80+id.x;
    float4 a=features(int2(2*id.x,id.y)), b=features(int2(2*id.x+1,id.y));
    [unroll] for(uint k=0;k<4;k++) planes[k*7200+i]=f32tof16(a[k])|(f32tof16(b[k])<<16);
}

void reconstruct61(uint2 id,float4 w) {
    w=max(0,w);
    float2 phase=float2(w.y+w.w,w.z+w.w)/max(.001,dot(w,float4(1,1,1,1)));
    float2 p=(id+.5)*(2./3)-.5;
    float2 f=frac(p);
    float2 q=floor(p)+lerp(f,smoothstep(0,1,f),phase);
    target[id]=image.SampleLevel(linearClamp,(q+.5)/float2(1280,720),0);
}

[numthreads(16,16,1)]
void guided(uint2 id:SV_DispatchThreadID) {
    if(id.y>=1080) return;
    uint i=(id.y/12)*160+id.x/12;
    float4 w;
    [unroll] for(uint k=0;k<4;k++) w[k]=f16tof32(residual[k*7200+i/2]>>((i%2)*16));
    reconstruct61(id,w);
}
[numthreads(16,16,1)]
void steep(uint2 id:SV_DispatchThreadID) {
    if(id.y<1080) reconstruct61(id,float4(0,0,0,1));
}
#ifdef FITTED
static const float weights61[64]={FITTED};
groupshared float4 selection;
[numthreads(12,12,1)]
void local61(uint2 cell:SV_GroupID,uint tid:SV_GroupIndex,uint2 id:SV_DispatchThreadID){
    if(!tid){
        float4 x=f16tof32(f32tof16(features(cell)));
        float4 w=0;
        [unroll] for(uint j=0;j<8;j++){
            float a=0;
            [unroll] for(uint k=0;k<4;k++) a+=weights61[j*4+k]*x[k];
            a=f16tof32(f32tof16(max(0,a)));
            [unroll] for(uint c=0;c<4;c++) w[c]+=a*weights61[32+c*8+j];
        }
        selection=f16tof32(f32tof16(w));
    }
    GroupMemoryBarrierWithGroupSync();
    reconstruct61(id,selection);
}
#endif
