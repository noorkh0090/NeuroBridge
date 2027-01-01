#include "../phase56/pipeline.hlsl"

// Sample a rectangular light through a slatted screen above two receiver planes.
float2 random2(float2 p) {
    float3 v=frac(float3(p.xyx)*float3(.1031,.1030,.0973));
    v+=dot(v,v.yzx+33.33);
    return frac((v.xx+v.yz)*v.zy);
}
float4 visibility(uint2 id, uint side) {
    float2 p=id+.5;
    bool raised = abs(p.x-940)<330 && abs(p.y-530)<260;
    float distance = raised ? 10 : 34;
    float2 shift = random2(p+frame*19);
    float sum=0;
    [loop] for (uint k=0;k<side*side;k++) {
        float2 offset=(float2(k%side,k/side)+shift)/side-.5;
        float2 q=p+offset*distance+float2(frame*9,0);
        float2 grid=abs(frac(float2(q.x+.28*q.y,q.y)/float2(83,165))-.5);
        sum += grid.x>.115 && grid.y>.04 ? 1 : 0;
    }
    return float4((raised?float3(.85,.68,.39):float3(.58,.68,.76))*
        (.16+.84*sum/(side*side)),raised?.35:.8);
}
[numthreads(16,16,1)]
void noisy(uint2 id:SV_DispatchThreadID) {
    if(id.y<1080) target[id]=visibility(id,2);
}
[numthreads(16,16,1)]
void reference(uint2 id:SV_DispatchThreadID) {
    if(id.y<1080) target[id]=visibility(id,8);
}
float4 filtered(uint2 id,int radius) {
    float depth=image[id].a;
    float4 accum=0;
    for(int y=-radius;y<=radius;y++) for(int x=-radius;x<=radius;x++) {
        float4 c=image[clamp(int2(id)+int2(x,y),0,int2(1919,1079))];
        float weight=(depth==c.a)?(radius+1-abs(x))*(radius+1-abs(y)):0;
        accum+=float4(c.rgb,1)*weight;
    }
    return float4(accum.rgb/accum.a,depth);
}
[numthreads(16,16,1)]
void wide(uint2 id:SV_DispatchThreadID) {
    if(id.y<1080) target[id]=filtered(id,2);
}
[numthreads(16,16,1)]
void cheap(uint2 id:SV_DispatchThreadID) {
    if(id.y<1080) target[id]=filtered(id,1);
}

// One group of four corrected pixels shares chroma-free luma taps.
[numthreads(16,16,1)]
void blockDetail(uint2 id:SV_DispatchThreadID) {
    if(id.y>=360) return;
    float local[9];
    [unroll] for(int j=0;j<9;j++) local[j]=tap(int2(id)+int2(j%3,j/3)-1);
    [unroll] for(int k=0;k<4;k++) {
        int a=k%2+3*(k/2);
        uint2 p=2*id+uint2(k%2,k/2);
        float2 f=.75-.5*float2(k%2,k/2);
        float y=lerp(lerp(local[a],local[a+1],f.x),lerp(local[a+3],local[a+4],f.x),f.y);
        float delta=clamp(round((predicted[p.y*1280+p.x]-y)*(65025.0/876)),-6,6);
        target[p]=float4(saturate(image[p].rgb+delta/255),1);
    }
}

// Single filtered sample with a steeper phase near transitions.
[numthreads(16,16,1)]
void sharp(uint2 id:SV_DispatchThreadID) {
    if(id.y>=1080) return;
    float2 p=(id+.5)*(2./3)-.5;
    float2 q=floor(p)+lerp(frac(p),smoothstep(0,1,frac(p)),.5);
    target[id]=image.SampleLevel(linearClamp,(q+.5)/float2(1280,720),0);
}
