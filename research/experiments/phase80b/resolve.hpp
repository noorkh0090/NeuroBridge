// The host owns every resource and submits the only direct list.
// Input arrives as RT. The provider restores RT and leaves output in UAV.
struct ResolveFrame {
    UINT64 id;
    UINT width, height;
    ID3D12GraphicsCommandList* list;
    ID3D12Resource* color;
    ID3D12Resource* output;
    ID3D12Resource* depth; // optional, still depth-write. Unused by spatial resolve.
    // No velocity, jitter, exposure or producer fence on this spatial host.
};

struct Spatial {
    ComPtr<ID3D12RootSignature> signature;
    ComPtr<ID3D12PipelineState> pipeline;
    D3D12_GPU_DESCRIPTOR_HANDLE table{};
    ID3D12Resource *input=nullptr,*result=nullptr;
    UINT64 last=0;

    void init(Lab& g,ID3D12Resource* src,ID3D12Resource* dst){
        input=src;
        result=dst;
        auto h=g.views->GetCPUDescriptorHandleForHeapStart();
        h.ptr+=g.stride;
        g.device->CreateShaderResourceView(src,nullptr,h);
        h.ptr+=g.stride;
        g.device->CreateUnorderedAccessView(dst,nullptr,nullptr,h);
        table=g.views->GetGPUDescriptorHandleForHeapStart();
        table.ptr+=g.stride;
        D3D12_DESCRIPTOR_RANGE views[]={{D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,0,0,0},
                                        {D3D12_DESCRIPTOR_RANGE_TYPE_UAV,1,0,0,1}};
        D3D12_ROOT_PARAMETER p[2]{};
        p[0].ParameterType=D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;
        p[0].Constants={0,0,4};
        p[1].DescriptorTable={2,views};
        D3D12_STATIC_SAMPLER_DESC sampler{};
        sampler.Filter=D3D12_FILTER_MIN_MAG_MIP_LINEAR;
        sampler.AddressU=sampler.AddressV=sampler.AddressW=D3D12_TEXTURE_ADDRESS_MODE_CLAMP;
        sampler.MaxLOD=D3D12_FLOAT32_MAX;
        sampler.ComparisonFunc=D3D12_COMPARISON_FUNC_ALWAYS;
        D3D12_ROOT_SIGNATURE_DESC desc{2,p,1,&sampler};
        Blob blob;
        CHECK(D3D12SerializeRootSignature(&desc,D3D_ROOT_SIGNATURE_VERSION_1,&blob,nullptr));
        CHECK(g.device->CreateRootSignature(0,blob->GetBufferPointer(),blob->GetBufferSize(),IID_PPV_ARGS(&signature)));
        D3D12_COMPUTE_PIPELINE_STATE_DESC compute{};
        compute.pRootSignature=signature.Get();
        compute.CS=code(4);
        CHECK(g.device->CreateComputePipelineState(&compute,IID_PPV_ARGS(&pipeline)));
    }

    void record(Lab& g,const ResolveFrame& f){
        if(f.id<=last || f.color!=input || f.output!=result || f.list!=g.cmd.Get())
            throw std::logic_error("Unexpected resolve identity or binding");
        last=f.id;
        g.transition(input,RT,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
        f.list->SetComputeRootSignature(signature.Get());
        f.list->SetPipelineState(pipeline.Get());
        UINT sizes[]={f.width,f.height,W,H};
        f.list->SetComputeRoot32BitConstants(0,4,sizes,0);
        f.list->SetComputeRootDescriptorTable(1,table);
        f.list->Dispatch((W+15)/16,(H+15)/16,1);
        g.transition(input,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,RT);
    }
};
