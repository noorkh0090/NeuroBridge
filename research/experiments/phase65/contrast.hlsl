// Previous frame, nine luma samples spanning each 8x8 tile.
RWTexture2D<uint> rates : register(u0);
RWTexture2D<float4> history : register(u1);

[numthreads(8,8,1)]
void main(uint3 id:SV_DispatchThreadID) {
    if (id.x>=240 || id.y>=135) return;
    float lo=1, hi=0;
    [unroll] for(int y=0;y<3;y++)
    [unroll] for(int x=0;x<3;x++) {
        float luma=dot(history[id.xy*8+uint2(x,y)*3].rgb,float3(.213,.715,.072));
        lo=min(lo,luma);
        hi=max(hi,luma);
    }
    rates[id.xy]=(hi-lo<.035) ? 5 : 0;
}
