// Isolated translation unit: reuse the complete Phase 56 harness without changing its ABI.
#include "../phase56/pipeline.cpp"

namespace {
using Pso = ComPtr<ID3D12PipelineState>;
struct Extras {
    Pso reference, noisy, wide, cheap, sharp, block, pack, combine, direct;
    Pso load(Gpu& g,const wchar_t* file,const char* name,const char* weights=nullptr) {
        D3D_SHADER_MACRO macros[]={{"FITTED",weights},{nullptr,nullptr}};
        ComPtr<ID3DBlob> blob, errors;
        auto status=D3DCompileFromFile(file,weights?macros:nullptr,D3D_COMPILE_STANDARD_FILE_INCLUDE,
            name,"cs_5_1",D3DCOMPILE_OPTIMIZATION_LEVEL3,0,&blob,&errors);
        if(FAILED(status) && errors) throw std::runtime_error((char*)errors->GetBufferPointer());
        HR(status);
        D3D12_COMPUTE_PIPELINE_STATE_DESC desc{};
        desc.pRootSignature=g.root.Get();
        desc.CS={blob->GetBufferPointer(),blob->GetBufferSize()};
        Pso result;
        HR(g.d->CreateComputePipelineState(&desc,IID_PPV_ARGS(&result)));
        return result;
    }
};
Extras effects;
std::unique_ptr<Gpu> shadows;
struct Fraction {
    Compiled model;
    Slot slot;
    void init(Pipeline& p,const char* path,size_t height=360,size_t width=640,int outputs=9) {
        auto net=p.core.read_model(path);
        model=compile(p.core,net,p.context,"NPU");
        auto create=[&](D3DResource& resource,int planes,npu_api::TensorType role) {
            ov::Shape shape{1,size_t(planes),height,width};
            const size_t plane=height*width*2,bytes=planes*plane;
            resource.device=p.gpu.d;
            allocate_heap(resource,bytes);
            auto t=p.context.create_tensor(ov::element::f16,shape,resource.handle.value,
                                          npu_api::MemType::SHARED_BUF,role);
            if(t.get_shape()!=shape || t.get_byte_size()!=bytes ||
               t.get_strides()!=ov::Strides{bytes,plane,width*2,2}) throw std::runtime_error("FP16 layout");
            return t;
        };
        slot.input=create(slot.in,4,npu_api::TensorType::INPUT);
        slot.output=create(slot.out,outputs,npu_api::TensorType::OUTPUT);
        slot.req=model.model.create_infer_request();
        slot.req.set_input_tensor(slot.input);
        slot.req.set_output_tensor(slot.output);
        slot.req.set_callback([this](std::exception_ptr e){slot.completed.store(e?-1.:now());});
    }
};
std::unique_ptr<Fraction> fraction;

// Reuse the same descriptor bindings and barrier policy with a specialized shader.
void dispatch(Gpu& g,Kernel k,Pso& ps,Texture src,Texture dst,UINT w=1920,UINT h=1080) {
    g.pso[k].Swap(ps);
    g.dispatch(k,src,dst,w,h);
    g.pso[k].Swap(ps);
}

void upload(Gpu& g,void* rgba) {
    void* p;
    HR(g.upload->Map(0,nullptr,&p));
    memcpy(p,rgba,PredBytes);
    g.upload->Unmap(0,nullptr);
    g.begin(0,0);
    auto* dest=g.tex[Color].Get();
    g.barrier(dest,UAV,Dst);
    D3D12_TEXTURE_COPY_LOCATION from{},to{};
    from.pResource=g.upload.Get();
    from.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
    from.PlacedFootprint.Footprint={DXGI_FORMAT_R8G8B8A8_UNORM,1280,720,1,1280*4};
    to.pResource=dest;
    g.list->CopyTextureRegion(&to,0,0,0,&from,nullptr);
    g.barrier(dest,Dst,UAV);
    double ignore;
    g.finish(&ignore,1);
}
}

API const char* shadowInit(const wchar_t* file) try {
    ov::Core core;
    D3DResource match;
    create_matching_device(core,core.get_default_context("GPU"),match);
    shadows=std::make_unique<Gpu>();
    auto& g=*shadows;
    g.init(match.device.Get());
    effects.reference=effects.load(g,file,"reference");
    effects.noisy=effects.load(g,file,"noisy");
    effects.wide=effects.load(g,file,"wide");
    effects.cheap=effects.load(g,file,"cheap");
    return nullptr;
} FAIL

API const char* shadowFrame(int method,int id,double* r,void* output) try {
    auto& g=*shadows;
    double start=now();
    g.begin(0,id,true);
    dispatch(g,Geometry,method?effects.noisy:effects.reference,Color,Native);
    g.stamp(1);
    if(method>=2) dispatch(g,Linear,method==2?effects.wide:effects.cheap,Native,Final);
    g.finish(r,2);
    r[2]=now()-start;
    r[3]=g.waitMs;
    if(output) g.snapshot(method>=2?Final:Native,Width,Height,output);
    return nullptr;
} FAIL

API void endShadow(){ shadows.reset(); effects=Extras{}; }
API const char* extraInit(const wchar_t* fx,const wchar_t* file,const char* weights,
                          const char* path,double* compileMs) try {
    auto& g=pipe56->gpu;
    effects.sharp=effects.load(g,fx,"sharp");
    effects.block=effects.load(g,fx,"blockDetail");
    effects.pack=effects.load(g,file,"packY");
    effects.combine=effects.load(g,file,"combine");
    effects.direct=effects.load(g,file,"direct",weights);
    fraction=std::make_unique<Fraction>();
    fraction->init(*pipe56,path);
    *compileMs=fraction->model.compilation_ms;
    return nullptr;
} FAIL
API const char* fractionDevice(){ return fraction->model.devices.front().c_str(); }
API void end57(){ fraction.reset(); endShadow(); close56(); }

// 0 native, 1 linear, 2 cubic, 3 sharp, 4 ESPCN, 5 tiled ESPCN,
// 6 fractional NPU, 7 same fit on GPU. Optional replay input is quality-only.
API const char* render57(int mode,int scene,int frame,void* input,void* output,double* r) try {
    auto& g=pipe56->gpu;
    bool native=mode==0, learned=mode==6;
    bool neural=mode>=4 && mode<=6;
    auto& s=learned?fraction->slot:pipe56->slots[1];
    if(input) upload(g,input);
    double start=now();
    g.begin(scene,frame,native);
    if(!input) {
        UINT w=native?1920:1280, h=native?1080:720;
        auto dest=native?Native:Color;
        g.dispatch(Geometry,Color,Depth,w,h);
        g.dispatch(Occlusion,Depth,dest,w,h);
        g.dispatch(Label,Depth,dest,420,72);
    }
    g.stamp(1);
    if(neural) {
        auto* buf=s.in.buffer.Get();
        g.list->SetComputeRootUnorderedAccessView(3,buf->GetGPUVirtualAddress());
        if(learned) dispatch(g,Extract,effects.pack,Color,Depth,320,360);
        else g.dispatch(Extract,Color,Depth,640,360);
        g.barrier(buf,UAV,UAV);
        g.finish(r,2);
        r[4]=g.waitMs;
        guard();
        s.completed=0;
        double submit=now();
        s.req.start_async();
        s.active=true;
        s.drain();
        r[5]=s.completed.load()-submit;
        r[6]=now()-submit;
        g.begin(scene,frame);
        auto* out=s.out.buffer.Get();
        g.barrier(out,UAV,UAV);
        g.list->SetComputeRootUnorderedAccessView(3,buf->GetGPUVirtualAddress());
        g.list->SetComputeRootUnorderedAccessView(4,out->GetGPUVirtualAddress());
        if(learned) dispatch(g,Linear,effects.combine,Color,Final);
        else {
            if(mode==4) g.dispatch(Detail,Color,Enhanced,1280,720);
            else dispatch(g,Detail,effects.block,Color,Enhanced,640,360);
            g.stamp(1);
            g.dispatch(Linear,Enhanced,Final,Width,Height);
        }
        g.finish(r+2,learned?1:2);
    } else {
        if(mode==1 || mode==2) g.dispatch(mode==1?Linear:Cubic,Color,Final,Width,Height);
        if(mode==3) dispatch(g,Linear,effects.sharp,Color,Final);
        if(mode==7) dispatch(g,Linear,effects.direct,Color,Final,640,360);
        g.finish(r,2);
        r[2]=r[1];
        r[1]=0;
    }
    r[4]+=g.waitMs;
    r[7]=now()-start;
    if(output) g.snapshot(native?Native:Final,Width,Height,output);
    return nullptr;
} FAIL

API const char* audit57(void* source,void* luma,void* prediction) try {
    auto& p=*pipe56;
    p.gpu.snapshot(Color,1280,720,source);
    // Recompute staged luma and inference on the same scene using the Phase 56 control.
    memcpy(luma,p.slots[0].input.data(),Ybytes);
    memcpy(prediction,p.slots[0].output.data(),PredBytes);
    return nullptr;
} FAIL
