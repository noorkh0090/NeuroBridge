#define TAPS 16
#include "../phase54/scene.hlsl"
RWStructuredBuffer<uint> planes : register(u2);
RWStructuredBuffer<uint> residual : register(u3);

float luma(int2 p) {
    return dot(image[clamp(p,0,int2(1279,719))].rgb,float3(.299,.587,.114));
}
[numthreads(16,16,1)]
void packY(uint2 id:SV_DispatchThreadID) {
    if(id.y>=360) return;
    int2 origin=int2(id)*int2(4,2);
    [unroll] for(int c=0;c<4;c++) {
        int2 p=origin+int2(c%2,c/2);
        planes[c*115200+id.y*320+id.x]=f32tof16(luma(p))|(f32tof16(luma(p+int2(2,0)))<<16);
    }
}

void writePixel(uint2 id, float correction) {
    float3 base=image.SampleLevel(linearClamp,(id+.5)/float2(1920,1080),0).rgb;
    target[id]=float4(saturate(base+clamp(correction,-.125,.125)),1);
}
[numthreads(16,16,1)]
void combine(uint2 id:SV_DispatchThreadID) {
    if(id.y>=1080) return;
    uint2 tile=id/3;
    uint phase=(id.y%3)*3+id.x%3;
    uint i=phase*230400+tile.y*640+tile.x;
    float y=f16tof32(residual[i/2]>>((i%2)*16));
    writePixel(id,any(tile==0)||any(tile==uint2(639,359))?0:y);
}

#ifdef FITTED
static const float coeff[144]={FITTED};
[numthreads(16,16,1)]
void direct(uint2 tile:SV_DispatchThreadID) {
    if(tile.y>=360) return;
    float feature[16];
    [unroll] for(int c=0;c<4;c++) {
        int2 p=int2(tile*2)+int2(c%2,c/2);
        [unroll] for(int axis=0;axis<2;axis++) {
            int2 d=int2(1-axis,axis);
            float h=luma(p)-.5*(luma(p+d)+luma(p-d));
            int j=c*4+axis*2;
            feature[j]=max(0,h-.008);
            feature[j+1]=max(0,-h-.008);
        }
    }
    [unroll] for(int k=0;k<9;k++) {
        float v=0;
        [unroll] for(int j=0;j<16;j++) v+=feature[j]*coeff[k*16+j];
        writePixel(tile*3+uint2(k%3,k/3),any(tile==0)||any(tile==uint2(639,359))?0:v);
    }
}
#endif
