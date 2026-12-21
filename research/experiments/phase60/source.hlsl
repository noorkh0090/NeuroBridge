#include "../phase56/pipeline.hlsl"
[numthreads(16,16,1)]
void stampId(uint2 p:SV_DispatchThreadID) {
    if(p.x>=384) return;
    uint bits=(frame&65535)|((~frame&65535)<<16);
    float v=(bits>>(p.x/12))&1;
    target[p+uint2(8,48)]=float4(v,v,v,1);
}
