// One 8x8 output group and a one-tile apron. Binary masks are exactly FP16.
Texture2D<float> depth : register(t0);
RWByteAddressBuffer raw : register(u2);
RWByteAddressBuffer encoded : register(u3);
cbuffer Lens : register(b0) { float mulZ, addZ, farFocus; uint diagnostic; }
groupshared uint2 tiles[100];

uint2 classify(int2 tile) {
    if(any(tile<0) || any(tile>=int2(240,135))) return 0;
    float lo=1e30, hi=0;
    [unroll] for(int y=1;y<8;y+=3)
    [unroll] for(int x=1;x<8;x+=3) {
        float z=mulZ/(addZ-depth[tile*8+int2(x,y)]);
        lo=min(lo,z);
        hi=max(hi,z);
    }
    // AO uncertainty (confidence is its complement), far defocus support.
    return uint2(hi-lo>0.02*lo, hi>farFocus);
}

uint2 pool(uint i) {
    uint2 mask=0;
    [unroll] for(int y=0;y<3;y++)
    [unroll] for(int x=0;x<3;x++) mask |= tiles[i+y*10+x];
    return mask;
}

uint packPair(uint x,uint y) { return (x*0x3c00u)|(y*0x3c000000u); }

[numthreads(8,8,1)]
void encode(uint2 group:SV_GroupID,uint index:SV_GroupIndex,uint2 p:SV_DispatchThreadID) {
#if FUSED
    for(uint i=index;i<100;i+=64)
        tiles[i]=classify(int2(group*8)+int2(i%10,i/10)-1);
    GroupMemoryBarrierWithGroupSync();
#endif
    if(p.y>=135 || (p.x&1)) return;
    uint offset=(p.y*240+p.x)*2;
#if FUSED
    uint j=index%8+10*(index/8);
    uint2 a=pool(j), b=pool(j+1);
    encoded.Store(offset,packPair(a.x,b.x));
    encoded.Store(offset+64800,packPair(a.y,b.y));
    if(!diagnostic) return;
    a=tiles[j+11]; b=tiles[j+12];
#else
    uint2 a=classify(p), b=classify(p+uint2(1,0));
#endif
    raw.Store(offset,packPair(a.x,b.x));
    raw.Store(offset+64800,packPair(a.y,b.y));
}
