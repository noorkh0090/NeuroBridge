// Real D32 depth to an edge signal. Synthetic output is always offscreen.
Texture2D<float> depth68 : register(t0);
RWTexture2D<float4> preview : register(u0);
RWByteAddressBuffer a : register(u2);
RWByteAddressBuffer b : register(u3);
cbuffer Params : register(b0) { uint2 size; uint tag; uint unused; }

float signal(uint2 p) {
    uint2 xy=p*4+2;
    float z=depth68[xy];
    return saturate(abs(z-depth68[xy+uint2(1,0)]) / max(z,1e-6));
}
[numthreads(16,16,1)]
void features(uint2 p:SV_DispatchThreadID) {
    if(any(p>=uint2(120,270))) return;
    uint packed=0;
    [unroll] for(uint i=0;i<4;i++)
        packed|=uint(round(signal(uint2(p.x*4+i,p.y))*255.0))<<(8*i);
    a.Store((p.y*120+p.x)*4,packed);
}
[numthreads(16,16,1)]
void pack68(uint2 p:SV_DispatchThreadID) {
    if(any(p>=uint2(240,270))) return;
    uint i=p.y*240+p.x;
    uint pair=a.Load((i>>1)*4)>>((i&1)*16);
    float2 v=float2(pair&255,(pair>>8)&255)/255.0;
    if(i==0) v.x=(tag%127+1)/128.0;
    b.Store(i*4,f32tof16(v.x)|(f32tof16(v.y)<<16));
}
float feature(uint2 p) {
    uint i=p.y*480+p.x;
    return f16tof32(b.Load((i>>1)*4)>>((i&1)*16));
}
[numthreads(16,16,1)]
void compose68(uint2 p:SV_DispatchThreadID) {
    if(any(p>=uint2(1920,1080))) return;
    uint2 center=p/4, other=min(center+uint2(1,0),uint2(479,269));
    float z=depth68[p];
    float weight=saturate(1-abs(z-depth68[other*4+2])/max(z,1e-6))*(p.x%4)*.25;
    float f=lerp(feature(center),feature(other),weight);
    preview[p]=float4(f,f,f,1);
}
