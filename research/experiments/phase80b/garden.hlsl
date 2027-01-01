// Phase 65 material, camera, mesh and native UI. A separate draw supplies grass.
#include "../phase65/scene.hlsl"

Vertex gardenVS(uint v:SV_VertexID, uint id:SV_InstanceID) {
    if (lights != 128) return geometry(v,id);
    float2 uv = corners[v];
    float side = id%2 ? -1 : 1;
    float3 p = float3(side*(1.45+frac(id*.731)*1.2),0,2+frac(id*.1771)*11);
    p.x += (uv.x-.5)*.036 + uv.y*.09*sin(id+tick*.13);
    p.y += uv.y*(.16+.29*frac(id*.371));
    float3 q=p-eye();
    q.y+=q.z*.15;
    Vertex o;
    o.clip=float4(q.x*.93,q.y*1.65,q.z*1.001-.06,q.z);
    o.world=p;
    o.normal=float3(0,1,0);
    o.uv=uv;
    o.id=id;
    return o;
}

// Soft shadows from an area of sky. Intersect the actual box bounds,
// using the opposite mesh corners from the same animation as the VS.
float skyVisibility(float3 origin) {
    float4 vis=1;
    const float4 x=float4(.24,.32,.24,.32);
    const float4 z=float4(.26,.26,.34,.34);
    [loop] for(uint id=1;id<52;id++){
        float3 a=geometry(0,id).world-origin;
        float3 b=geometry(8,id).world-origin;
        if(b.y<=0 || b.z<0 || b.x<0) continue;
        float4 nearT=max(max(a.x/x,a.z/z),max(a.y,0));
        float4 farT=min(min(b.x/x,b.z/z),b.y);
        vis*=step(farT,nearT);
        if(!any(vis)) break;
    }
    return dot(vis,.25);
}
float4 gardenPS(Vertex i):SV_Target {
    if(lights==128){
        clip(.5-.47*i.uv.y-abs(i.uv.x-.5));
        return float4(lerp(float3(.07,.19,.04),float3(.42,.68,.17),i.uv.y),1);
    }
    float4 c=shade(i);
    if(lights>1) c.rgb*=sqrt(.36+.64*skyVisibility(i.world+.002*i.normal));
    return c;
}
