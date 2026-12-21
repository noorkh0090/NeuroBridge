cbuffer Params : register(b0) { uint2 size; uint2 outputSize; };
Texture2D<float4> image : register(t0);
RWTexture2D<float4> target : register(u0);
SamplerState linearClamp : register(s0);
[numthreads(16,16,1)]
void sharp(uint2 id:SV_DispatchThreadID){
    if(any(id>=outputSize)) return;
    float2 p=(id+.5)*(float2(size)/float2(outputSize))-.5;
    float2 q=floor(p)+lerp(frac(p),smoothstep(0,1,frac(p)),.5);
    target[id]=image.SampleLevel(linearClamp,(q+.5)/size,0);
}
