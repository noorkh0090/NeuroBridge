#define TAPS 16
#include "../phase54/scene.hlsl"

RWStructuredBuffer<float> lowY : register(u2);
RWStructuredBuffer<float> predicted : register(u3);

// Project-owned bitmap HUD "N B 5 6" and thin rules.
static const uint glyphs[20] = {5,7,7,7,5, 6,5,6,5,6, 7,4,7,1,7, 7,4,7,5,7};
[numthreads(16,16,1)]
void label(uint2 i : SV_DispatchThreadID) {
    uint2 p = (uint2)((i+.5)*float2(1920,1080)/size);
    if (p.x >= 420 || p.y >= 72) return;
    uint2 q = p%uint2(84,24);
    bool ink = q.x<64 && q.x%16<12 && q.y<20 &&
        (glyphs[q.x/16*5+min(q.y/4,4u)] & (4u >> ((q.x/4)%4))) != 0;
    target[i] = float4((ink || q.y==22) ? float3(1,.9,.5) : float3(.02,.04,.10),1);
}

[numthreads(16,16,1)]
void extract(uint2 i : SV_DispatchThreadID) {
    if(any(i>=uint2(640,360))) return;
    uint2 p=i*2;
    float3 sum=image[p].rgb+image[p+uint2(0,1)].rgb+
        image[p+uint2(1,0)].rgb+image[p+1].rgb;
    float3 rgb=floor(sum*(255.0/4)+.5001);
    lowY[i.y*640+i.x]=(dot(rgb,float3(65.481,128.553,24.966))+4080)/65025;
}

float tap(int2 p) {
    p=clamp(p,0,int2(639,359));
    return lowY[p.y*640+p.x];
}

[numthreads(16,16,1)]
void detail(uint2 i : SV_DispatchThreadID) {
    if(any(i>=uint2(1280,720))) return;
    float2 f=(i+.5)*.5-.5;
    int2 p=int2(floor(f));
    float2 a=frac(f);
    float y=lerp(lerp(tap(p),tap(p+int2(1,0)),a.x),
                 lerp(tap(p+int2(0,1)),tap(p+1),a.x),a.y);
    float delta=clamp(round((predicted[i.y*1280+i.x]-y)*(65025.0/876)),-6,6);
    target[i]=float4(saturate(image[i].rgb+delta/255),1);
}

// GPU-only alternative: 4x4 Catmull-Rom resolve.
float4 weights(float f) {
    return float4(-.5*f+f*f-.5*f*f*f,1-2.5*f*f+1.5*f*f*f,
                  .5*f+2*f*f-1.5*f*f*f,-.5*f*f+.5*f*f*f);
}
[numthreads(16,16,1)]
void cubic(uint2 i : SV_DispatchThreadID) {
    if(any(i>=uint2(1920,1080))) return;
    float2 p=(i+.5)*(2.0/3)-.5;
    int2 q=int2(floor(p))-1;
    float4 wx=weights(frac(p.x)),wy=weights(frac(p.y));
    float3 rgb=0;
    [unroll] for(int y=0;y<4;y++)
        [unroll] for(int x=0;x<4;x++)
            rgb+=image[clamp(q+int2(x,y),0,int2(1279,719))].rgb*wx[x]*wy[y];
    target[i]=float4(rgb,1);
}
