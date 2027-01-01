// Exact current 1280x720 prepass. Collapse 8x8 to nearest/farthest
// normalized linear Z and maximum horizontal/vertical within-quad edges.
// Two adjacent tiles per thread so every FP16 pair has one aligned writer.
Texture2D<float> depth : register(t0);
RWByteAddressBuffer features : register(u0);
cbuffer Lens : register(b0) { float zMagic; };

float4 tile(uint2 p) {
    float4 v=float4(1,0,0,0);
    [loop] for(uint j=0;j<8;j+=2)
    [unroll] for(uint i=0;i<8;i+=2){
        uint2 a=p+uint2(i,j);
        float4 d=rcp(1+zMagic*float4(depth[a],depth[a+uint2(1,0)],
                                    depth[a+uint2(0,1)],depth[a+1]));
        v.x=min(v.x,min(min(d.x,d.y),min(d.z,d.w)));
        v.y=max(v.y,max(max(d.x,d.y),max(d.z,d.w)));
        v.z=max(v.z,max(abs(d.x-d.y),abs(d.z-d.w)));
        v.w=max(v.w,max(abs(d.x-d.z),abs(d.y-d.w)));
    }
    return v;
}

#ifndef GPU_ONLY
[numthreads(8,5,1)]
void main(uint3 id:SV_DispatchThreadID){
    uint2 p=id.xy*uint2(16,8);
    uint4 pair=f32tof16(tile(p)) | (f32tof16(tile(p+uint2(8,0)))<<16);
    [unroll] for(uint c=0;c<4;c++) features.Store(4*(id.x+80*id.y+c*7200),pair[c]);
}
#endif
