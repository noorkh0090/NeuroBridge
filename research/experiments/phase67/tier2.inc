// Private DX12 translation unit only. Record everything on the sample's direct queue.
#include "bistro67.h"
extern int variant67, nb66;
bool opaque67=false;
static bool queryOpen67=false, pending67=false;
static ComPtr<ID3D12QueryHeap> query67;
static ComPtr<ID3D12Resource> result67, image67;
static ComPtr<ID3D12DescriptorHeap> heap67;
static ComPtr<ID3D12RootSignature> root67;
static ComPtr<ID3D12PipelineState> pso67;
static ID3D12Resource* history67=nullptr;

static void check67(HRESULT hr) {
    if(FAILED(hr)) exit(71);
}

static void init67(ID3D12Device* d) {
    D3D12_FEATURE_DATA_D3D12_OPTIONS6 caps={};
    check67(d->CheckFeatureSupport(D3D12_FEATURE_D3D12_OPTIONS6,&caps,sizeof(caps)));
    if(caps.VariableShadingRateTier!=D3D12_VARIABLE_SHADING_RATE_TIER_2 || caps.ShadingRateImageTileSize!=8) exit(72);
    D3D12_DESCRIPTOR_HEAP_DESC h={D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV,2,D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE};
    check67(d->CreateDescriptorHeap(&h,IID_PPV_ARGS(&heap67)));
    D3D12_HEAP_PROPERTIES props={D3D12_HEAP_TYPE_DEFAULT};
    D3D12_RESOURCE_DESC r={D3D12_RESOURCE_DIMENSION_TEXTURE2D,0,240,135,1,1,DXGI_FORMAT_R8_UINT,
        {1,0},D3D12_TEXTURE_LAYOUT_UNKNOWN,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS};
    check67(d->CreateCommittedResource(&props,D3D12_HEAP_FLAG_NONE,&r,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
                                      nullptr,IID_PPV_ARGS(&image67)));
    d->CreateUnorderedAccessView(image67.Get(),nullptr,nullptr,heap67->GetCPUDescriptorHandleForHeapStart());
    D3D12_DESCRIPTOR_RANGE ranges[]={{D3D12_DESCRIPTOR_RANGE_TYPE_UAV,1,0,0,0},
                                     {D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,0,0,1}};
    D3D12_ROOT_PARAMETER params[2]={};
    params[0].ParameterType=D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;
    params[0].Constants={0,0,13};
    params[1].ParameterType=D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;
    params[1].DescriptorTable={2,ranges};
    D3D12_ROOT_SIGNATURE_DESC desc={2,params};
    ComPtr<ID3DBlob> blob;
    check67(D3D12SerializeRootSignature(&desc,D3D_ROOT_SIGNATURE_VERSION_1,&blob,nullptr));
    check67(d->CreateRootSignature(0,blob->GetBufferPointer(),blob->GetBufferSize(),IID_PPV_ARGS(&root67)));
    D3D12_COMPUTE_PIPELINE_STATE_DESC p={};
    p.pRootSignature=root67.Get();
    p.CS={bistro67,sizeof(bistro67)};
    check67(d->CreateComputePipelineState(&p,IID_PPV_ARGS(&pso67)));
}

// Called before the script advances the mode. A single resource identity is required.
void historyPass67(vaRenderDeviceContext& base, vaTexture& color) {
    auto& ctx=AsDX12(base);
    auto d=AsDX12(base.GetRenderDevice()).GetPlatformDevice();
    auto list=ctx.GetCommandList();
    auto& tex=AsDX12(color);
    auto resource=tex.GetResource();
    if(!resource || resource->GetDesc().Width!=1920 || resource->GetDesc().Height!=1080) exit(73);
    D3D12_RESOURCE_BARRIER barrier={};
    barrier.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
    if(!image67){
        init67(d.Get());
        history67=resource;
        auto dst=heap67->GetCPUDescriptorHandleForHeapStart();
        dst.ptr+=d->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV);
        d->CopyDescriptorsSimple(1,dst,tex.GetSRV()->GetCPUHandle(),D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV);
    } else {
        if(history67!=resource) exit(74);
        barrier.Transition={image67.Get(),0,D3D12_RESOURCE_STATE_SHADING_RATE_SOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS};
        list->ResourceBarrier(1,&barrier);
    }
    tex.TransitionResource(ctx,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    list->SetDescriptorHeaps(1,heap67.GetAddressOf());
    list->SetComputeRootSignature(root67.Get());
    list->SetPipelineState(pso67.Get());
    struct Settings { UINT w,h,tile; float sensitivity,env,k,weber; UINT flags[6]; };
    Settings settings={1920,1080,8,.15f,.05f,2.13f,1.f,{}};
    list->SetComputeRoot32BitConstants(0,13,&settings,0);
    list->SetComputeRootDescriptorTable(1,heap67->GetGPUDescriptorHandleForHeapStart());
    list->Dispatch(30,17,1);
    barrier.Transition={image67.Get(),0,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_SHADING_RATE_SOURCE};
    list->ResourceBarrier(1,&barrier);
    ctx.Flush(); // submit and restore sample heaps, roots and state
}

static void begin67(ID3D12GraphicsCommandList5* list,ID3D12Device* d) {
    if(!list) exit(75);
    if(variant67>=9 && variant67<=10 && image67)
        list->RSSetShadingRateImage(image67.Get());
    if(nb66<60000) return;
    if(!query67){
        D3D12_QUERY_HEAP_DESC q={D3D12_QUERY_HEAP_TYPE_PIPELINE_STATISTICS,1};
        check67(d->CreateQueryHeap(&q,IID_PPV_ARGS(&query67)));
        D3D12_HEAP_PROPERTIES props={D3D12_HEAP_TYPE_READBACK};
        D3D12_RESOURCE_DESC r={D3D12_RESOURCE_DIMENSION_BUFFER,0,sizeof(D3D12_QUERY_DATA_PIPELINE_STATISTICS),
            1,1,1,DXGI_FORMAT_UNKNOWN,{1,0},D3D12_TEXTURE_LAYOUT_ROW_MAJOR};
        check67(d->CreateCommittedResource(&props,D3D12_HEAP_FLAG_NONE,&r,D3D12_RESOURCE_STATE_COPY_DEST,
                                          nullptr,IID_PPV_ARGS(&result67)));
    }
    if(pending67 || queryOpen67) exit(76);
    list->BeginQuery(query67.Get(),D3D12_QUERY_TYPE_PIPELINE_STATISTICS,0);
    queryOpen67=true;
}

static void end67(ID3D12GraphicsCommandList5* list) {
    if(queryOpen67){
        list->EndQuery(query67.Get(),D3D12_QUERY_TYPE_PIPELINE_STATISTICS,0);
        list->ResolveQueryData(query67.Get(),D3D12_QUERY_TYPE_PIPELINE_STATISTICS,0,1,result67.Get(),0);
        pending67=true;
        queryOpen67=false;
    }
    if(image67) list->RSSetShadingRateImage(nullptr);
    list->RSSetShadingRate(D3D12_SHADING_RATE_1X1,nullptr);
}

void collect67(vaRenderDeviceContext& base) {
    if(!pending67) return;
    auto& dev=AsDX12(base.GetRenderDevice());
    AsDX12(base).Flush();
    ComPtr<ID3D12Fence> fence;
    check67(dev.GetPlatformDevice()->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)));
    check67(dev.GetCommandQueue()->Signal(fence.Get(),1));
    check67(fence->SetEventOnCompletion(1,nullptr));
    check67(dev.GetPlatformDevice()->GetDeviceRemovedReason());
    D3D12_QUERY_DATA_PIPELINE_STATISTICS* data=nullptr;
    D3D12_RANGE range={0,sizeof(*data)}, empty={};
    check67(result67->Map(0,&range,(void**)&data));
    static FILE* f=fopen("draw67.txt","w");
    fprintf(f,"%d %llu %llu %llu\n",nb66,data->IAPrimitives,data->VSInvocations,data->PSInvocations);
    fflush(f);
    result67->Unmap(0,&empty);
    pending67=false;
}
