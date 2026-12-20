// Discovery only. No model compilation, GPU commands or inference.
#include <windows.h>
#include <d3d12.h>
#include <dxgi1_4.h>
#include <wrl/client.h>
#include <openvino/openvino.hpp>
#include <openvino/runtime/intel_gpu/remote_properties.hpp>
#include <openvino/runtime/intel_npu/level_zero/level_zero.hpp>

using Microsoft::WRL::ComPtr;
namespace npu = ov::intel_npu;
namespace gpu = ov::intel_gpu;
struct Handle {
    HANDLE value=nullptr;
    ~Handle() { if(value) CloseHandle(value); }
};
#define STEP(op) do { *stage++ = (op); if(FAILED(stage[-1])) return; } while(0)

extern "C" __declspec(dllexport) void imports54(int id, HRESULT* stage, char* errors) {
    ComPtr<IDXGIFactory1> factory;
    ComPtr<IDXGIAdapter1> adapter;
    STEP(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
    for(UINT i=0;;i++) {
        if(FAILED(factory->EnumAdapters1(i,&adapter))) return;
        DXGI_ADAPTER_DESC1 desc{};
        if(SUCCEEDED(adapter->GetDesc1(&desc)) && desc.VendorId==0x8086 && desc.DeviceId==id) break;
    }
    ComPtr<ID3D12Device> device;
    STEP(D3D12CreateDevice(adapter.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&device)));
    D3D12_HEAP_DESC hd{};
    hd.Alignment=hd.SizeInBytes=65536;
    hd.Properties.Type=D3D12_HEAP_TYPE_CUSTOM;
    hd.Properties.CPUPageProperty=D3D12_CPU_PAGE_PROPERTY_NOT_AVAILABLE;
    hd.Properties.MemoryPoolPreference=D3D12_MEMORY_POOL_L0;
    hd.Properties.CreationNodeMask=hd.Properties.VisibleNodeMask=1;
    hd.Flags=D3D12_HEAP_FLAG_SHARED|D3D12_HEAP_FLAG_SHARED_CROSS_ADAPTER;
    ComPtr<ID3D12Heap> heap;
    STEP(device->CreateHeap(&hd,IID_PPV_ARGS(&heap)));
    D3D12_RESOURCE_DESC desc{D3D12_RESOURCE_DIMENSION_BUFFER,65536,65536,1,1,1,
        DXGI_FORMAT_UNKNOWN,{1,0},D3D12_TEXTURE_LAYOUT_ROW_MAJOR,
        D3D12_RESOURCE_FLAG_ALLOW_CROSS_ADAPTER|D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS};
    ComPtr<ID3D12Resource> buffer;
    STEP(device->CreatePlacedResource(heap.Get(),0,&desc,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
                                     nullptr,IID_PPV_ARGS(&buffer)));
    Handle handle;
    STEP(device->CreateSharedHandle(heap.Get(),nullptr,GENERIC_ALL,nullptr,&handle.value));
    try {
        ov::Core core;
        ov::Shape shape{1,32768};
        ov::RemoteTensor a,b;
        try {
            a=core.get_default_context("GPU").create_tensor(ov::element::f16,shape,
                {{gpu::shared_mem_type.name(),gpu::SharedMemType::BUFFER_FROM_HANDLE},
                 {gpu::os_handle.name(),handle.value}});
            stage[0]=a.get_byte_size()==65536?S_OK:E_FAIL;
        } catch(const std::exception& e) { strncpy_s(errors,1024,e.what(),_TRUNCATE); }
        npu::level_zero::ZeroContext ctx(core);
        b=ctx.create_tensor(ov::element::f16,shape,handle.value,npu::MemType::SHARED_BUF,npu::TensorType::INPUT);
        stage[1]=b.get_byte_size()==65536?S_OK:E_FAIL;
    } catch(const std::exception& e) { strncpy_s(errors+1024,1024,e.what(),_TRUNCATE); }
}
