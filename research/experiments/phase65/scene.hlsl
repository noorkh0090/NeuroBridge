cbuffer Frame : register(b0) { uint tick, scene, lights; }
Texture2D<float4> material : register(t0);
SamplerState repeatLinear : register(s0);

struct Vertex {
    float4 clip : SV_Position;
    float3 world : POSITION;
    float3 normal : NORMAL;
    float2 uv : TEXCOORD;
    nointerpolation uint id : INDEX;
};

static const float2 corners[6] = {float2(0,0),float2(1,0),float2(1,1),
                                  float2(1,1),float2(0,1),float2(0,0)};
float3 eye() { return float3(.043*tick-.5,1.55,.055*tick); }

// Instanced boxes. Courtyard pillars or a quay with narrow railings.
Vertex geometry(uint v : SV_VertexID, uint id : SV_InstanceID) {
    float3 center = float3(0,-.1,13), extent = float3(18,.1,16);
    if (id == 1) {
        center = float3(-1.8+.19*tick,1.05,4.4);
        extent = float3(.63,1.05,.63);
    } else if (id >= 2) {
        uint n = (id-2)/2;
        float side = id%2 ? -1 : 1;
        float h = scene ? .52 : 1.8+.55*sin(n*31.7);
        center = float3(side*(scene ? 1.95 : 2.85), h, 2+n*(scene ? .61 : 1.42));
        extent = scene ? float3(.025,h,.025) : float3(.44,h,.48);
        if (n >= 18) {
            center = float3(side*(scene ? 4 : 2.85),scene ? .55 : 3.85,3+(n-18)*3);
            extent = scene ? float3(1,.55,1.15) : float3(.66,.16,1.5);
        }
    }
    uint axis = v/12;
    float3 N = float3(axis==0,axis==1,axis==2)*(v/6%2 ? 1 : -1);
    float3 U = abs(N.zxy), V = abs(N.yzx);
    float2 p = corners[v%6]*2-1;
    float3 pos = center + extent*(N+p.x*U+p.y*V);
    float3 q = pos-eye();
    q.y += q.z*.15;
    Vertex o;
    o.clip = float4(q.x*.93,q.y*1.65,q.z*1.001-.06,q.z);
    o.world = pos;
    o.normal = N;
    o.uv = float2(dot(pos,U),dot(pos,V))*.55;
    o.id = id;
    return o;
}

float4 shade(Vertex i) : SV_Target {
    float4 tile = material.Sample(repeatLinear,i.uv);
    float3 n = normalize(i.normal + (tile.r-.5)*abs(i.normal.zxy)*.36
                                  + (tile.g-.5)*abs(i.normal.yzx)*.36);
    float3 albedo = i.id==1 ? float3(.91,.35,.1) :
        (scene ? float3(.28,.56,.62) : float3(.72,.56,.41));
    if (i.id==0) albedo = scene ? float3(.25,.32,.38) : float3(.48,.46,.41);
    albedo *= lerp(1,tile.b,scene && i.id!=1 ? .18 : .84);
    float3 result = albedo*(.25+.54*saturate(dot(n,float3(.36,.8,-.48))));
    float3 view = normalize(eye()-i.world);
    [loop] for (uint k=0;k<lights;k++) {
        float3 delta = float3(k%2 ? 1.7 : -1.7,2.5,3+3*k)-i.world;
        float3 L = normalize(delta);
        float spec = pow(saturate(dot(n,normalize(L+view))),32);
        float3 tint = k%2 ? float3(.43,.68,1) : float3(1,.72,.45);
        result += tint*(albedo+.45*spec)*saturate(dot(n,L))/(1+.32*dot(delta,delta));
    }
    return float4(sqrt(saturate(result)),1);
}

float4 hudVS(uint v:SV_VertexID) : SV_Position {
    return float4(corners[v]*float2(320./1920,-104./1080)+float2(-1,1),0,1);
}
float4 hudPS(float4 p:SV_Position) : SV_Target {
    // Opaque full-rate HUD, bitmap VRS and a one-pixel rule.
    uint rows[21] = {17,17,17,17,17,10,4,30,17,17,30,20,18,17,15,16,16,14,1,1,30};
    uint2 pt = uint2(p.xy);
    uint2 cell = (pt-uint2(15,11))/4;
    bool on = false;
    if (cell.x<18 && cell.y<7 && cell.x%6<5)
        on = (rows[7*(cell.x/6)+cell.y] & (16>>(cell.x%6)))!=0;
    return on || pt.y==45 || (pt.x>100 && pt.y>14 && pt.y<37 && pt.x%6==1)
        ? float4(.4,1,.95,1) : float4(.03,.08,.14,1);
}
