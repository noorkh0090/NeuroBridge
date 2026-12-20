// Orthographic layered scene. Linear RGB and normalized depth in alpha.
cbuffer Params : register(b0) { uint2 size; uint scene; uint frame; };
Texture2D<float4> image : register(t0);
Texture2D<uint> rates : register(t1);
RWTexture2D<float4> target : register(u0);
RWTexture2D<uint> tiles : register(u1);
SamplerState linearClamp : register(s0);

[numthreads(16,16,1)]
void geometry(uint2 id : SV_DispatchThreadID) {
    if (any(id >= size)) return;
    float2 p = (id + .5) * float2(1920,1080) / size;
    float x = p.x + (scene == 2 ? frame * 11.5 : 0);
    float y = p.y;
    float4 c = float4(lerp(float3(.25,.5,.8), float3(.86,.92,1), y/1080), .98);
    if (y > 710) c = float4(.32,.43,.19,.78);
    if (scene != 1) {
        float2 block = float2(x + 48 * (floor(y/44)%2), y);
        if (y > 180 && y < 800 && x%490 < 416) {
            float2 edge = block % float2(96,44);
            float mortar = min(edge.x,edge.y) < 3;
            c = float4(float3(.57,.31,.19) + .14*mortar,.68+.018*mortar);
            if (x%156 < 70 && y%226 < 155)
                c = float4(.08,.19,.26,.74);
        }
        if (abs(y-640)<6 || (x%55 < 4 && y>640 && y<920))
            c = float4(.12,.14,.17,.41);
        if (scene == 3 || scene == 2) {
            float stem = x + (900-y)*.11*sin(floor(x/43));
            if (y>470+90*sin(floor(x/13)) && y<950 &&
                (stem%17 < 2 || (stem+y*.8)%38 < 3))
                c = float4(.09,.48,.08,.29);
        }
        if (scene == 4 && abs(p.x-(200+frame*240))<180 && y>85)
            c = float4(.74,.16,.06,.17);
    }
    target[id] = c;
}

// Full 8-pixel halo. Only skip AO when every possible tap sees flat depth.
groupshared uint varyingDepth;
[numthreads(16,16,1)]
void classify(uint2 id : SV_DispatchThreadID, uint index : SV_GroupIndex, uint2 g : SV_GroupID) {
    if (!index) varyingDepth = 0;
    GroupMemoryBarrierWithGroupSync();
    float z = image[g*16].a;
    [unroll] for(int i=0;i<4;i++) {
        int2 q = int2(id) + int2(i&1,i>>1)*16-8;
        if (image[clamp(q,0,int2(size)-1)].a != z) InterlockedOr(varyingDepth,1);
    }
    GroupMemoryBarrierWithGroupSync();
    if (!index) tiles[g] = varyingDepth*16;
}

static const int2 disk[16] = {
    int2(2,0),int2(0,-4),int2(-6,0),int2(0,8),
    int2(-1,-1),int2(-3,3),int2(4,4),int2(6,-6),
    int2(0,2),int2(4,0),int2(0,-6),int2(-8,0),
    int2(-1,1),int2(3,3),int2(4,-4),int2(-6,-6)
};
[numthreads(16,16,1)]
void occlusion(uint2 id : SV_DispatchThreadID) {
    if (any(id >= size)) return;
    float4 c = image[id];
#if TAPS
    uint count = TAPS;
#else
    uint count = rates[id/16];
#endif
    float shadow = 0;
    [loop] for (uint k=0;k<count;k++) {
        int2 q = clamp(int2(id)+disk[k],0,int2(size)-1);
        float dz = c.a - image[q].a;
        shadow += saturate((dz-.005)*60)*saturate(1-dz*1.6);
    }
    target[id] = float4(c.rgb*(1-.65*shadow/max(count,1u)),1);
}

[numthreads(16,16,1)]
void reconstruct(uint2 id : SV_DispatchThreadID) {
    if (any(id >= uint2(1920,1080))) return;
    target[id] = image.SampleLevel(linearClamp,(id+.5)/float2(1920,1080),0);
}
