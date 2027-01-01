// Isolated RGBA8 dispatch comparison. No WGC, Present or neural requests.
#include "../phase57/workloads.cpp"

namespace {
std::unique_ptr<Gpu> scaler;
Pso filters[2];

void copy78(Gpu& gpu, Texture index, bool toHost) {
    auto image=gpu.tex[index].Get();
    auto desc=image->GetDesc();
    D3D12_TEXTURE_COPY_LOCATION texture{},buffer{};
    texture.pResource=image;
    buffer.pResource=toHost?gpu.pixels.Get():gpu.upload.Get();
    buffer.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
    buffer.PlacedFootprint.Footprint={desc.Format,UINT(desc.Width),desc.Height,1,UINT(desc.Width*4)};
    gpu.barrier(image,UAV,toHost?Src:Dst);
    if(toHost) gpu.list->CopyTextureRegion(&buffer,0,0,0,&texture,nullptr);
    else gpu.list->CopyTextureRegion(&texture,0,0,0,&buffer,nullptr);
    gpu.barrier(image,toHost?Src:Dst,UAV);
}
}

API const char* setup78(const wchar_t* sharp,const wchar_t* easu) try {
    guard();
    ov::Core core;
    D3DResource match;
    create_matching_device(core,core.get_default_context("GPU"),match);
    scaler=std::make_unique<Gpu>();
    auto& g=*scaler;
    g.init(match.device.Get());
    HR(g.queue->GetTimestampFrequency(&g.freq));
    if(!g.freq) throw std::runtime_error("Missing GPU timestamps");
    D3D12_QUERY_HEAP_DESC q{D3D12_QUERY_HEAP_TYPE_TIMESTAMP,4,0};
    HR(g.d->CreateQueryHeap(&q,IID_PPV_ARGS(&g.queries)));
    g.times=g.resource(32,D3D12_HEAP_TYPE_READBACK,Dst);
    g.pixels=g.resource(Width*Height*4,D3D12_HEAP_TYPE_READBACK,Dst);
    g.upload=g.resource(1600*900*4,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
    filters[0]=effects.load(g,sharp,"sharp");
    filters[1]=effects.load(g,easu,"easu");
    return nullptr;
} FAIL

API const char* source78(UINT w,const void* rgba) try {
    if(!scaler || !rgba || (w!=1280 && w!=1600)) throw std::runtime_error("Invalid source");
    const UINT h=w*9/16;
    auto& g=*scaler;
    // All previous work is retired. Keep one exact-size SRV so Gather clamps at the real edges.
    if(g.tex[Color]->GetDesc().Width!=w){
        g.tex[Color]=g.resource(w,D3D12_HEAP_TYPE_DEFAULT,UAV,h);
        auto view=g.heap->GetCPUDescriptorHandleForHeapStart();
        view.ptr+=2*Color*g.stride;
        g.d->CreateShaderResourceView(g.tex[Color].Get(),nullptr,view);
    }
    void* p=nullptr;
    HR(g.upload->Map(0,nullptr,&p));
    memcpy(p,rgba,w*h*4);
    g.upload->Unmap(0,nullptr);
    g.begin(0,0);
    g.stamp(0);
    copy78(g,Color,false);
    double ignored;
    g.finish(&ignored,1);
    return nullptr;
} FAIL

API const char* draw78(UINT mode,void* pixels,double* timing) try {
    if(!scaler || mode>1 || !timing) throw std::runtime_error("Invalid filter");
    auto& g=*scaler;
    const auto d=g.tex[Color]->GetDesc();
    const UINT params[]={UINT(d.Width),d.Height,Width,Height};
    g.begin(0,0);
    g.list->SetComputeRoot32BitConstants(0,4,params,0);
    g.stamp(0);
    dispatch(g,Cubic,filters[mode],Color,Final);
    if(pixels){
        g.stamp(1);
        copy78(g,Final,true);
    }
    g.finish(timing,pixels?2:1);
    if(pixels){
        void* p=nullptr;
        HR(g.pixels->Map(0,nullptr,&p));
        memcpy(pixels,p,Width*Height*4);
        g.pixels->Unmap(0,nullptr);
    }
    return nullptr;
} FAIL

API void release78(){
    for(auto& ps:filters) ps.Reset();
    scaler.reset();
}
