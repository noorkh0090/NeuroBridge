#include "interop_common.hpp"
#include <d3dcompiler.h>
#include <psapi.h>
#include <atomic>
#include <thread>

namespace {
using Resource = ComPtr<ID3D12Resource>;
using State = D3D12_RESOURCE_STATES;
constexpr auto UAV = D3D12_RESOURCE_STATE_UNORDERED_ACCESS;
constexpr auto Read = D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE;
constexpr auto Src = D3D12_RESOURCE_STATE_COPY_SOURCE;
constexpr auto Dst = D3D12_RESOURCE_STATE_COPY_DEST;
constexpr UINT Ybytes = 640*360*4, PredBytes = Ybytes*4;
constexpr UINT Width=1920, Height=1080;
const ov::Shape smallShape{1,1,360,640}, largeShape{1,1,720,1280};
#define HR(op) require_success((op),#op)
std::atomic<bool> stopped{false};
void guard() { if(stopped) throw std::runtime_error("Admission stopped"); }
double now() { return std::chrono::duration<double,std::milli>(Clock::now().time_since_epoch()).count(); }

enum Texture { Depth, Color, Second, Enhanced, Native, Final, TextureCount };
Texture sourceFor(int mode,int id) { return mode==7 && (id&1)?Second:Color; }
enum Kernel { Geometry, Occlusion, Label, Extract, Detail, Linear, Cubic, KernelCount };
const char* entries[]={"geometry","occlusion","label","extract","detail","reconstruct","cubic"};
ComPtr<ID3DBlob> code[KernelCount];
void shaders(const wchar_t* file) {
    for(int i=0;i<KernelCount;i++) {
        ComPtr<ID3DBlob> errors;
        auto status=D3DCompileFromFile(file,nullptr,D3D_COMPILE_STANDARD_FILE_INCLUDE,entries[i],
            "cs_5_1",D3DCOMPILE_OPTIMIZATION_LEVEL3,0,&code[i],&errors);
        if(FAILED(status) && errors) throw std::runtime_error((char*)errors->GetBufferPointer());
        HR(status);
    }
}

struct Gpu {
    ComPtr<ID3D12Device> d;
    ComPtr<ID3D12CommandQueue> queue;
    ComPtr<ID3D12CommandAllocator> allocator;
    ComPtr<ID3D12GraphicsCommandList> list;
    ComPtr<ID3D12RootSignature> root;
    ComPtr<ID3D12DescriptorHeap> heap;
    ComPtr<ID3D12PipelineState> pso[KernelCount];
    ComPtr<ID3D12QueryHeap> queries;
    ComPtr<ID3D12Fence> fence;
    WindowsHandle event;
    UINT64 serial=0, freq=0;
    UINT stride=0;
    Resource tex[TextureCount], times, pixels, readback, upload, localIn, localOut;
    double waitMs=0;

    Resource resource(UINT width, D3D12_HEAP_TYPE type, State state, UINT height=1) {
        D3D12_HEAP_PROPERTIES props{};
        props.Type=type;
        props.CreationNodeMask=props.VisibleNodeMask=1;
        D3D12_RESOURCE_DESC desc{};
        desc.Dimension=height==1?D3D12_RESOURCE_DIMENSION_BUFFER:D3D12_RESOURCE_DIMENSION_TEXTURE2D;
        desc.Width=width;
        desc.Height=height;
        desc.DepthOrArraySize=desc.MipLevels=desc.SampleDesc.Count=1;
        desc.Layout=height==1?D3D12_TEXTURE_LAYOUT_ROW_MAJOR:D3D12_TEXTURE_LAYOUT_UNKNOWN;
        if(height!=1) desc.Format=DXGI_FORMAT_R8G8B8A8_UNORM;
        if(type==D3D12_HEAP_TYPE_DEFAULT) desc.Flags=D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
        Resource r;
        HR(d->CreateCommittedResource(&props,D3D12_HEAP_FLAG_NONE,&desc,state,nullptr,IID_PPV_ARGS(&r)));
        return r;
    }

    void init(ID3D12Device* device) {
        d=device;
        D3D12_COMMAND_QUEUE_DESC q{};
        HR(d->CreateCommandQueue(&q,IID_PPV_ARGS(&queue)));
#ifndef NB_RUNTIME63
        HR(queue->GetTimestampFrequency(&freq));
        if(!freq) throw std::runtime_error("No GPU clock");
#endif
        HR(d->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)));
        event.value=CreateEvent(nullptr,FALSE,FALSE,nullptr);
        if(!event.value) throw std::runtime_error("CreateEvent failed");
        HR(d->CreateCommandAllocator(q.Type,IID_PPV_ARGS(&allocator)));
        HR(d->CreateCommandList(0,q.Type,allocator.Get(),nullptr,IID_PPV_ARGS(&list)));
        HR(list->Close());
#ifndef NB_RUNTIME63
        D3D12_QUERY_HEAP_DESC query{D3D12_QUERY_HEAP_TYPE_TIMESTAMP,4,0};
        HR(d->CreateQueryHeap(&query,IID_PPV_ARGS(&queries)));
        times=resource(32,D3D12_HEAP_TYPE_READBACK,Dst);
        pixels=resource(Width*Height*4,D3D12_HEAP_TYPE_READBACK,Dst);
        readback=resource(Ybytes,D3D12_HEAP_TYPE_READBACK,Dst);
        upload=resource(PredBytes,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
        localIn=resource(Ybytes,D3D12_HEAP_TYPE_DEFAULT,UAV);
        localOut=resource(PredBytes,D3D12_HEAP_TYPE_DEFAULT,UAV);
#endif
        D3D12_DESCRIPTOR_HEAP_DESC hd{D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV,
            2*TextureCount,D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE,0};
        HR(d->CreateDescriptorHeap(&hd,IID_PPV_ARGS(&heap)));
        stride=d->GetDescriptorHandleIncrementSize(hd.Type);
        auto cpu=heap->GetCPUDescriptorHandleForHeapStart();
        for(int i=0;i<TextureCount;i++) {
            bool big=i==Depth || i==Native || i==Final;
            tex[i]=resource(big?Width:1280,D3D12_HEAP_TYPE_DEFAULT,UAV,big?Height:720);
            d->CreateShaderResourceView(tex[i].Get(),nullptr,cpu);
            cpu.ptr+=stride;
            d->CreateUnorderedAccessView(tex[i].Get(),nullptr,nullptr,cpu);
            cpu.ptr+=stride;
        }
        D3D12_ROOT_PARAMETER args[5]{};
        args[0].ParameterType=D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;
        args[0].Constants={0,0,4};
        D3D12_DESCRIPTOR_RANGE ranges[2]={{D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,0,0,0},
                                          {D3D12_DESCRIPTOR_RANGE_TYPE_UAV,1,0,0,0}};
        for(int i=0;i<2;i++) {
            args[1+i].ParameterType=D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;
            args[1+i].DescriptorTable={1,&ranges[i]};
            args[3+i].ParameterType=D3D12_ROOT_PARAMETER_TYPE_UAV;
            args[3+i].Descriptor={UINT(2+i),0};
        }
        D3D12_STATIC_SAMPLER_DESC sampler{};
        sampler.Filter=D3D12_FILTER_MIN_MAG_MIP_LINEAR;
        sampler.AddressU=sampler.AddressV=sampler.AddressW=D3D12_TEXTURE_ADDRESS_MODE_CLAMP;
        sampler.ComparisonFunc=D3D12_COMPARISON_FUNC_NEVER;
        sampler.MaxLOD=D3D12_FLOAT32_MAX;
        D3D12_ROOT_SIGNATURE_DESC desc{5,args,1,&sampler,D3D12_ROOT_SIGNATURE_FLAG_NONE};
        ComPtr<ID3DBlob> blob;
        HR(D3D12SerializeRootSignature(&desc,D3D_ROOT_SIGNATURE_VERSION_1,&blob,nullptr));
        HR(d->CreateRootSignature(0,blob->GetBufferPointer(),blob->GetBufferSize(),IID_PPV_ARGS(&root)));
#ifndef NB_RUNTIME63
        for(int i=0;i<KernelCount;i++) {
            D3D12_COMPUTE_PIPELINE_STATE_DESC pipe{};
            pipe.pRootSignature=root.Get();
            pipe.CS={code[i]->GetBufferPointer(),code[i]->GetBufferSize()};
            HR(d->CreateComputePipelineState(&pipe,IID_PPV_ARGS(&pso[i])));
        }
#endif
    }

    void barrier(ID3D12Resource* r,State a,State b) {
        D3D12_RESOURCE_BARRIER t{};
        if(a==b) {
            t.Type=D3D12_RESOURCE_BARRIER_TYPE_UAV;
            t.UAV.pResource=r;
        } else t.Transition={r,0,a,b};
        list->ResourceBarrier(1,&t);
    }
    void stamp(int i) { list->EndQuery(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,i); }
    void begin(UINT scene,UINT frame,bool big=false) {
        guard();
        HR(allocator->Reset());
        HR(list->Reset(allocator.Get(),nullptr));
        list->SetComputeRootSignature(root.Get());
        list->SetDescriptorHeaps(1,heap.GetAddressOf());
        UINT constants[]={big?Width:1280,big?Height:720,scene,frame};
        list->SetComputeRoot32BitConstants(0,4,constants,0);
#ifndef NB_RUNTIME63
        stamp(0);
#endif
    }
    void dispatch(Kernel k,Texture src,Texture dst,UINT w,UINT h) {
        bool reads=k!=Geometry && k!=Label;
        if(reads) barrier(tex[src].Get(),UAV,Read);
        auto base=heap->GetGPUDescriptorHandleForHeapStart().ptr;
        list->SetComputeRootDescriptorTable(1,{base+2*src*stride});
        list->SetComputeRootDescriptorTable(2,{base+(2*dst+1)*stride});
        list->SetPipelineState(pso[k].Get());
        list->Dispatch((w+15)/16,(h+15)/16,1);
        if(reads) barrier(tex[src].Get(),Read,UAV);
        if(k!=Extract) barrier(tex[dst].Get(),UAV,UAV);
    }
    void finish(double* costs,UINT n) {
        stamp(n);
        list->ResolveQueryData(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,0,n+1,times.Get(),0);
        HR(list->Close());
        ID3D12CommandList* commands[]={list.Get()};
        queue->ExecuteCommandLists(1,commands);
        double start=now();
        HR(queue->Signal(fence.Get(),++serial));
        HR(fence->SetEventOnCompletion(serial,event.value));
        if(WaitForSingleObject(event.value,3000)!=WAIT_OBJECT_0)
            throw std::runtime_error("D3D12 timeout");
        HR(d->GetDeviceRemovedReason());
        waitMs=now()-start;
        UINT64* t=nullptr;
        HR(times->Map(0,nullptr,(void**)&t));
        for(UINT i=0;i<n;i++) costs[i]=1000.*(double(t[i+1])-double(t[i]))/freq;
        times->Unmap(0,nullptr);
        for(UINT i=0;i<n;i++) if(costs[i]<0) throw std::runtime_error("GPU clock reversed");
    }
    double snapshot(Texture src,UINT w,UINT h,void* dest) {
        begin(0,0);
#ifdef NB_RUNTIME63
        // begin() omits timestamps during play. Only diagnostic replay calls snapshot.
        stamp(0);
#endif
        auto* t=tex[src].Get();
        barrier(t,UAV,Src);
        D3D12_TEXTURE_COPY_LOCATION from{},to{};
        from.pResource=t;
        to.pResource=pixels.Get();
        to.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
        to.PlacedFootprint.Footprint={DXGI_FORMAT_R8G8B8A8_UNORM,w,h,1,w*4};
        list->CopyTextureRegion(&to,0,0,0,&from,nullptr);
        barrier(t,Src,UAV);
        double ignored;
        finish(&ignored,1);
        void* ptr;
        HR(pixels->Map(0,nullptr,&ptr));
        memcpy(dest,ptr,w*h*4);
        pixels->Unmap(0,nullptr);
        return ignored;
    }
};

struct Slot {
    D3DResource in,out;
    ov::Tensor input,output;
    std::atomic<double> completed{0};
    double submit=0;
    int owner=-1;
    ov::InferRequest req;
    bool active=false;
    ~Slot() { if(active) try { req.wait(); } catch(...) {} }
    void init(ID3D12Device* d,npu_api::level_zero::ZeroContext& context,Compiled& model,bool host) {
        if(host) {
            input=ov::Tensor(ov::element::f32,smallShape);
            output=ov::Tensor(ov::element::f32,largeShape);
        } else {
            in.device=out.device=d;
            allocate_heap(in,Ybytes);
            allocate_heap(out,PredBytes);
            input=context.create_tensor(ov::element::f32,smallShape,in.handle.value,
                                        npu_api::MemType::SHARED_BUF,npu_api::TensorType::INPUT);
            output=context.create_tensor(ov::element::f32,largeShape,out.handle.value,
                                         npu_api::MemType::SHARED_BUF,npu_api::TensorType::OUTPUT);
        }
        if(input.get_shape()!=smallShape || output.get_shape()!=largeShape ||
           input.get_strides()!=ov::Strides{Ybytes,Ybytes,640*4,4} ||
           output.get_strides()!=ov::Strides{PredBytes,PredBytes,1280*4,4})
            throw std::runtime_error("Unexpected FP32 layout");
        req=model.model.create_infer_request();
        req.set_input_tensor(input);
        req.set_output_tensor(output);
        req.set_callback([this](std::exception_ptr failure) {
            completed.store(failure?-1.:now());
        });
    }
    void drain() {
        if(!active) return;
        if(!req.wait_for(std::chrono::seconds(3))) {
            stopped=true;
            req.wait();
            throw std::runtime_error("NPU timeout, request drained");
        }
        active=false;
        if(completed.load()<=0) throw std::runtime_error("Missing or failed NPU completion");
    }
};

struct Pipeline {
    ov::Core core;
    npu_api::level_zero::ZeroContext context{core};
    Compiled compiled;
    D3DResource match;
    Gpu gpu;
    Slot slots[3]; // staged, shared 0, shared 1
    void init(const char* path) {
        create_matching_device(core,core.get_default_context("GPU"),match);
        gpu.init(match.device.Get());
        auto model=core.read_model(path);
        model->reshape(ov::PartialShape{1,1,360,640});
        if(model->input().get_shape()!=smallShape || model->output().get_shape()!=largeShape ||
           model->input().get_element_type()!=ov::element::f32 ||
           model->output().get_element_type()!=ov::element::f32) throw std::runtime_error("ESPCN contract");
        guard();
        compiled=compile(core,model,context,"NPU");
        for(int i=0;i<3;i++) slots[i].init(gpu.d.Get(),context,compiled,i==0);
    }

    void produce(int mode,int id,int scene,int frame,int index,double cutoff,double* row) {
        const bool native=mode==0;
        const bool host=index==0;
        UINT w=native?Width:1280,h=native?Height:720;
        Texture dest=native?Native:sourceFor(mode,id);
        row[0]=now();
        gpu.begin(scene,frame,native);
        gpu.dispatch(Geometry,Color,Depth,w,h);
        gpu.dispatch(Occlusion,Depth,dest,w,h);
        gpu.dispatch(Label,Depth,dest,420,72);
        gpu.stamp(1);
        if(index>=0) {
            auto& s=slots[index];
            if(s.active) throw std::logic_error("Busy request reuse");
            auto* input=host?gpu.localIn.Get():s.in.buffer.Get();
            gpu.list->SetComputeRootUnorderedAccessView(3,input->GetGPUVirtualAddress());
            gpu.dispatch(Extract,dest,Depth,640,360);
            gpu.barrier(input,UAV,UAV);
            if(host) {
                gpu.barrier(input,UAV,Src);
                gpu.list->CopyBufferRegion(gpu.readback.Get(),0,input,0,Ybytes);
                gpu.barrier(input,Src,UAV);
            }
        }
        gpu.finish(row+1,2);
        row[3]=gpu.waitMs;
        row[4]=now();
        if(index<0) return;
        auto& s=slots[index];
        if(host) {
            void* mapped;
            HR(gpu.readback->Map(0,nullptr,&mapped));
            memcpy(s.input.data(),mapped,Ybytes);
            gpu.readback->Unmap(0,nullptr);
        }
        guard();
        if(now()>=cutoff) return;
        s.owner=id;
        s.completed=0;
        s.submit=row[5]=now();
        s.req.start_async();
        s.active=true;
        row[6]=now();
    }

    void compose(int mode,int id,int index,double cutoff,double* row) {
        row[8]=now();
        bool use=false;
        if(index>=0 && row[5]>0) {
            Slot& s=slots[index];
            if(s.owner!=id || !s.active) throw std::logic_error("Wrong frame owner");
            if(cutoff==0 || s.completed.load()!=0) {
                s.drain();
                row[7]=s.completed.load();
                use=cutoff==0 || row[7]<=cutoff;
            }
        }
        row[9]=use;
        if(mode!=0) {
            gpu.begin(0,0);
            if(use) {
                auto& s=slots[index];
                auto* input=index?s.in.buffer.Get():gpu.localIn.Get();
                auto* output=index?s.out.buffer.Get():gpu.localOut.Get();
                if(!index) {
                    void* p;
                    HR(gpu.upload->Map(0,nullptr,&p));
                    memcpy(p,s.output.data(),PredBytes);
                    gpu.upload->Unmap(0,nullptr);
                    gpu.barrier(output,UAV,Dst);
                    gpu.list->CopyBufferRegion(output,0,gpu.upload.Get(),0,PredBytes);
                    gpu.barrier(output,Dst,UAV);
                }
                gpu.barrier(output,UAV,UAV);
                gpu.list->SetComputeRootUnorderedAccessView(3,input->GetGPUVirtualAddress());
                gpu.list->SetComputeRootUnorderedAccessView(4,output->GetGPUVirtualAddress());
                gpu.dispatch(Detail,sourceFor(mode,id),Enhanced,1280,720);
            }
            gpu.stamp(1);
            gpu.dispatch(mode==5?Cubic:Linear,use?Enhanced:sourceFor(mode,id),Final,Width,Height);
            gpu.finish(row+10,2);
            row[12]=gpu.waitMs;
        }
        row[13]=now();
    }
};
std::unique_ptr<Pipeline> pipe56;
std::string error;
}
#define API extern "C" __declspec(dllexport)
#define FAIL catch(const std::exception& e) { error=e.what(); return error.c_str(); }
API void cancel55() { stopped=true; } // Phase 55 watchdog ABI
API double clock56() { return now(); }
API void close56() { pipe56.reset(); }
API const char* compile56(const wchar_t* file) try { shaders(file); return nullptr; } FAIL
API const char* init56(const char* model,double* ms) try {
    pipe56=std::make_unique<Pipeline>();
    pipe56->init(model);
    *ms=pipe56->compiled.compilation_ms;
    return nullptr;
} FAIL
API const char* device56() { return pipe56->compiled.devices.front().c_str(); }
API const char* host56(int upload,void* rgba,double* row) try {
    auto& g=pipe56->gpu;
    if(!upload) {
        row[2]=g.snapshot(Color,1280,720,rgba);
        row[3]+=g.waitMs;
    } else {
        void* p;
        HR(g.upload->Map(0,nullptr,&p));
        memcpy(p,rgba,PredBytes);
        g.upload->Unmap(0,nullptr);
        g.begin(0,0);
        auto* t=g.tex[Enhanced].Get();
        g.barrier(t,UAV,Dst);
        D3D12_TEXTURE_COPY_LOCATION from{},to{};
        from.pResource=g.upload.Get();
        from.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
        from.PlacedFootprint.Footprint={DXGI_FORMAT_R8G8B8A8_UNORM,1280,720,1,1280*4};
        to.pResource=t;
        g.list->CopyTextureRegion(&to,0,0,0,&from,nullptr);
        g.barrier(t,Dst,UAV);
        g.stamp(1);
        g.dispatch(Linear,Enhanced,Final,Width,Height);
        g.finish(row+10,2);
        row[12]=g.waitMs;
        row[13]=now();
    }
    return nullptr;
} FAIL
API const char* produce56(int mode,int id,int scene,int frame,int index,double cutoff,double* row) try {
    pipe56->produce(mode,id,scene,frame,index,cutoff,row);
    return nullptr;
} FAIL
API const char* compose56(int mode,int id,int index,double cutoff,double* row) try {
    pipe56->compose(mode,id,index,cutoff,row);
    return nullptr;
} FAIL
API const char* reap56(int index,int id,int drain,double* row) try {
    auto& s=pipe56->slots[index];
    if(s.owner!=id || !s.active) throw std::logic_error("Orphaned frame");
    if(drain || s.completed.load()!=0) {
        s.drain();
        row[7]=s.completed.load();
    } else if(now()-s.submit>3000) throw std::runtime_error("Stalled inference");
    return nullptr;
} FAIL
API const char* snapshot56(int mode,void* pixels,void* source,void* detail,void* prediction) try {
    auto& g=pipe56->gpu;
    g.snapshot(mode?Final:Native,Width,Height,pixels);
    if(source) {
        g.snapshot(Color,1280,720,source);
        g.snapshot(Enhanced,1280,720,detail);
        memcpy(prediction,pipe56->slots[0].output.data(),PredBytes);
    }
    return nullptr;
} FAIL
API size_t memory56() {
    PROCESS_MEMORY_COUNTERS c{};
    return GetProcessMemoryInfo(GetCurrentProcess(),&c,sizeof(c))?c.WorkingSetSize:0;
}
