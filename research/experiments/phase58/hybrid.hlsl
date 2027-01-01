#include "../phase57/fractional.hlsl"

[numthreads(16,16,1)]
void hybrid(uint2 id:SV_DispatchThreadID) {
    if(id.y>=1080) return;
    uint2 t=id/3;
    uint i=((id.y%3)*3+id.x%3)*230400+t.y*640+t.x;
    float r=f16tof32(residual[i/2]>>((i%2)*16));
    float2 p=(id+.5)*(2./3)-.5;
    float2 q=floor(p)+lerp(frac(p),smoothstep(0,1,frac(p)),.5);
    float3 base=image.SampleLevel(linearClamp,(q+.5)/float2(1280,720),0).rgb;
    if(any(t==0)||any(t==uint2(639,359))) r=0;
    target[id]=float4(saturate(base+clamp(r,-.04,.04)),1);
}

// Two passes of separable soft focus on a full-sized rendered surface.
[numthreads(16,16,1)]
void blur(uint2 id:SV_DispatchThreadID) {
    if(id.y>=1080) return;
    int2 d=scene==0?int2(1,0):int2(0,1);
    float4 total=image[id]*6;
    for(int k=-2;k<=2;k++) if(k)
        total+=image[clamp(int2(id)+k*d,0,int2(1919,1079))]*(abs(k)==1?4:1);
    target[id]=total/16;
}
