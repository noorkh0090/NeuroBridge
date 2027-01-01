#define geometry layered
#include "../phase60/source.hlsl"
#undef geometry

// Repeated colonnade with fluted columns, capitals, beams and a tiled floor.
float courtyard(float3 p){
    float3 q=p;
    q.z=frac(q.z/3)*3-1.5;
    q.x=abs(q.x)-2;
    float shaft=length(q.xz)-.29-.015*cos(12*atan2(q.z,q.x));
    float cap=max(abs(q.x),abs(q.z))-.46;
    float col=min(max(shaft,abs(q.y-1.7)-1.7),max(cap,abs(abs(q.y-1.7)-1.5)-.21));
    float beam=max(abs(q.x)-.52,abs(q.y-3.55)-.18);
    return min(p.y,min(col,beam));
}
float4 traceCourt(float3 eye,float3 ray,float2 offset){
    float t=.05;
    [loop] for(int i=0;i<64;i++){
        float d=courtyard(eye+ray*t);
        if(d<.004||t>24) break;
        t+=d*.85;
    }
    if(t>24) return float4(.55,.76,.95,1);
    float3 p=eye+ray*t;
    float2 e=float2(.003,0);
    float3 n=normalize(float3(courtyard(p+e.xyy)-courtyard(p-e.xyy),
        courtyard(p+e.yxy)-courtyard(p-e.yxy),courtyard(p+e.yyx)-courtyard(p-e.yyx)));
    float3 sun=normalize(float3(.8+offset.x,1,.6+offset.y));
    float visibility=1;
    [loop] for(float s=.04;s<9;){
        float d=courtyard(p+n*.012+sun*s);
        visibility=min(visibility,10*d/s);
        if(visibility<.01) break;
        s+=max(.05,d);
    }
    float2 tile=frac(p.xz*1.4+p.y);
    float3 albedo=p.y<.01?float3(.75,.65,.52):float3(.87,.77,.62);
    albedo*=.65+.35*step(.025,min(tile.x,tile.y));
    albedo+=.04*sin(p.x*115+6*sin(p.z*24)+p.y*35);
    return float4(albedo*(.32+.68*saturate(dot(n,sun))*saturate(visibility)),saturate(t/24));
}
[numthreads(16,16,1)]
void geometry(uint2 id:SV_DispatchThreadID){
    if(any(id>=size)) return;
    float3 eye=float3(.65*sin(frame*.16),1.4,frame*.11+scene);
    float4 sum=0;
#if SAMPLES==25
    [loop] for(int i=0;i<SAMPLES;i++){
        float2 jitter=(float2(i%5,i/5)+.5)/5;
        float2 lightOffset=(frac(jitter*float2(3,2))-.5)*.13;
#else
    [unroll] for(int i=0;i<SAMPLES;i++){
        float2 jitter=SAMPLES==1?float2(.5,.5):float2(i%2,i/2)*.5+.25;
        float2 lightOffset=0;
#endif
        float2 uv=(id+jitter-size*.5)/size.y;
        sum+=traceCourt(eye,normalize(float3(uv.x,-uv.y,.74)),lightOffset);
    }
    float4 c=sum/SAMPLES;
    float2 v=(id+.5)*float2(1920,1080)/size;
    float x=v.x+frame*14;
    float blade=x+.24*v.y+7*sin(floor(x/18)+frame*.18);
    if(v.y>700+105*sin(floor(x/15)) && (blade%13<2 || (blade+v.y*.72)%21<3))
        c=float4(.12,.41,.08,.09);
    if(scene==4&&abs(v.x-frame*170)<132&&v.y>160) c=float4(.8,.17,.08,.06);
    target[id]=c;
}
