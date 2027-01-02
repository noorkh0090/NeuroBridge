"""Anchored additions after the 80C edits. Compile in a different private tree."""
def extend(app, lib):
    def update(name, *changes):
        p=app/name
        original=p.read_bytes()
        text=original.decode("latin1").replace("\r\n","\n")
        for old,new in changes:
            if text.count(old)!=1:
                raise ValueError(f"Unexpected {name} match count for {old}")
            text=text.replace(old,new)
        if original!=text.encode("latin1"):
            p.write_bytes(text.encode("latin1"))

    update("Core/probe.hpp",("warm=32, tail=48","warm=32, tail=128"))
    includes='''#include "probe.hpp"
#include "DepthBuffer.h"
#include "timing.hpp"'''
    update("Core/SSAO.cpp",('#include "CommandContext.h"','#include "CommandContext.h"\n#include "CommandListManager.h"\n'+includes),
           ("// Phase 1:  Decompress, linearize, downsample, and deinterleave the depth buffer",'''auto& exporter=early::trace();
    const bool share=exporter.fused && (exporter.input || !early::needsPack(exporter.arm));
    if(share){
        probe::check(!AsyncCompute && Depth.GetWidth()==probe::session().width && Depth.GetHeight()==probe::session().width*9/16 &&
                     g_DepthTiled2.GetWidth()*16==Depth.GetWidth() && g_DepthTiled2.GetHeight()==(Depth.GetHeight()+15)/16,125);
        Context.SetRootSignature(exporter.sig);
    }'''),
           ("Context.SetPipelineState(s_DepthPrepare1CS);",'''if(share){
        if(exporter.rate){
            probe::check(g_VRSTier2Buffer.GetWidth()==Depth.GetWidth()/8 && g_VRSTier2Buffer.GetHeight()==(Depth.GetHeight()+7)/8,128);
            Context.TransitionResource(g_VRSTier2Buffer,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
            Context.SetDynamicDescriptor(4,0,g_VRSTier2Buffer.GetUAV());
            Context.SetConstant(0,1,exporter.adaptive.selected);
            Context.SetConstant(0,2,probe::session().pose()==0?1u:0u);
        }
        if(exporter.input)
            Context.GetCommandList()->SetComputeRootUnorderedAccessView(4,exporter.input->GetGPUVirtualAddress());
        Context.SetPipelineState(exporter.pack);
    }else Context.SetPipelineState(s_DepthPrepare1CS);'''),
           ("Context.Dispatch2D(g_DepthTiled2.GetWidth() * 8, g_DepthTiled2.GetHeight() * 8);",
            '''exporter.adaptive.stamp(Context.GetCommandList(),0);
    Context.Dispatch2D(g_DepthTiled2.GetWidth() * 8, g_DepthTiled2.GetHeight() * 8);
    exporter.adaptive.stamp(Context.GetCommandList(),1);
    if(share){
        exporter.produced=true;
        Context.SetRootSignature(s_RootSignature);
    }'''))
    update("ModelViewer/ModelViewer.cpp",
           ("float x=-880.f+5.f*t;", "float x=(early::trace().calibrate?-570.f:-880.f)+5.f*t;"),
           ('#include "probe.hpp"',includes+f'\n#pragma comment(lib,"{(lib/"early80.lib").as_posix()}")'),
           ('ScopedTimer _prof(L"Depth Pre-Pass", gfxContext);',
            'early::trace().mark(gfxContext.GetCommandList(),0);\n            ScopedTimer _prof(L"Depth Pre-Pass", gfxContext);'),
           ('SSAO::Render(gfxContext, m_Camera);','''auto& work=early::trace();
        work.reserve();
        if(work.fused){
            work.current().ao=probe::now();
            SSAO::Render(gfxContext, m_Camera);
        }
#ifdef QUERY_PSINVOCATIONS
        // A pipeline statistics query cannot straddle a command list reset.
        if(early::needsSplit(work.arm)){
            gfxContext.EndQuery(Renderer::m_queryHeap,D3D12_QUERY_TYPE_PIPELINE_STATISTICS,0);
            gfxContext.ResolveQueryData(Renderer::m_queryHeap,D3D12_QUERY_TYPE_PIPELINE_STATISTICS,0,1,
                                        Renderer::m_queryResult,sizeof(D3D12_QUERY_DATA_PIPELINE_STATISTICS));
        }
#endif
        work.produce(gfxContext,g_SceneDepthBuffer,(m_Camera.GetFarClip()-m_Camera.GetNearClip())/m_Camera.GetNearClip());
#ifdef QUERY_PSINVOCATIONS
        if(early::needsSplit(work.arm))
            gfxContext.BeginQuery(Renderer::m_queryHeap,D3D12_QUERY_TYPE_PIPELINE_STATISTICS,0);
#endif
        if(!probe::session().level){
            work.adaptive.stamp(gfxContext.GetCommandList(),0);
            work.adaptive.stamp(gfxContext.GetCommandList(),1);
        }
        if(!work.fused) SSAO::Render(gfxContext, m_Camera);
        work.mark(gfxContext.GetCommandList(),3);'''),
           ('shadowSorter.RenderMeshes(MeshSorter::kZPass, gfxContext, globals);',
            '''shadowSorter.RenderMeshes(MeshSorter::kZPass, gfxContext, globals);
                work.mark(gfxContext.GetCommandList(),4);
                work.current().shading=probe::now();'''),
           ('                sorter.RenderMeshes(MeshSorter::kOpaque, gfxContext, globals);',
            '''                auto list80=gfxContext.GetCommandList();
                if(work.adaptive.enabled) work.adaptive.segment(gfxContext,Renderer::m_queryHeap,0);
                if(work.rate && work.produced){
                    D3D12_SHADING_RATE_COMBINER c[]={D3D12_SHADING_RATE_COMBINER_PASSTHROUGH,
                                                    D3D12_SHADING_RATE_COMBINER_OVERRIDE};
                    gfxContext.TransitionResource(g_VRSTier2Buffer,D3D12_RESOURCE_STATE_SHADING_RATE_SOURCE,true);
                    list80->RSSetShadingRate(D3D12_SHADING_RATE_1X1,c);
                    list80->RSSetShadingRateImage(g_VRSTier2Buffer.GetResource());
                }
                sorter.RenderMeshes(MeshSorter::kOpaque, gfxContext, globals);
                if(work.rate && work.produced){
                    list80->RSSetShadingRateImage(nullptr);
                    if(work.adaptive.enabled) work.adaptive.capture(gfxContext,g_VRSTier2Buffer);
                    list80->RSSetShadingRate(D3D12_SHADING_RATE_1X1,nullptr);
                }
                if(work.adaptive.enabled) work.adaptive.segment(gfxContext,Renderer::m_queryHeap,1);'''),
           ('TemporalEffects::ResolveImage(gfxContext);','''TemporalEffects::ResolveImage(gfxContext);
    early::trace().mark(gfxContext.GetCommandList(),5);'''),
           ('if (DepthOfField::Enable)','early::trace().current().dof=probe::now();\n    if (DepthOfField::Enable)'))
    update("Model/Renderer.cpp",
           ("BufferDesc.Width = sizeof(D3D12_QUERY_DATA_PIPELINE_STATISTICS);",
            "BufferDesc.Width = 2*sizeof(D3D12_QUERY_DATA_PIPELINE_STATISTICS);"),
           ("D3D12_RANGE range = { 0,sizeof(*pResult) };",
            "D3D12_RANGE range = { 0,2*sizeof(*pResult) };"),
           ("m_queryResult->Unmap(0, nullptr);",'''static const bool split=[](){
        char arm[8]={}; GetEnvironmentVariableA("NB_ARM",arm,sizeof(arm)); return atoi(arm)>0 && atoi(arm)<=5;
    }();
    if(split) PipelineStatistics.PSInvocations+=pResult[1].PSInvocations;
    m_queryResult->Unmap(0, nullptr);'''))
    update("Core/GameCore.cpp",('#include "probe.hpp"',includes),
           ("PostEffects::Render();","early::trace().current().post=probe::now(); PostEffects::Render();"),
           ("UiContext.Finish();","early::trace().mark(UiContext.GetCommandList(),8); UiContext.Finish();"),
           ("probe::session().finish(g_CommandManager.GetCommandQueue());",
            "early::trace().finish(); probe::session().finish(g_CommandManager.GetCommandQueue());"),
           ("case WM_SIZE:",'''case WM_SETFOCUS:
        case WM_KILLFOCUS:
            ++early::trace().generation;
            break;
        case WM_SIZE:
            ++early::trace().generation;'''))
    update("Core/PostEffects.cpp",('#include "PostEffects.h"','#include "PostEffects.h"\n#include "ColorBuffer.h"\n#include "CommandListManager.h"\n#include "CommandContext.h"\n'+includes),
           ('ComputeContext::Begin(L"Post Effects");',
            'ComputeContext::Begin(L"Post Effects"); early::trace().mark(Context.GetCommandList(),6);'),
           ('Context.Finish();','early::trace().mark(Context.GetCommandList(),7); Context.Finish();'))
    update("Core/Display.cpp",('#include "probe.hpp"',includes),
           ('#include "nbPS.h"','#include "nbPS.h"\n#include "Calibrate80.h"\n#include "Learned80.h"\n#include "Fixed80.h"'),
           ('GraphicsPSO EasuPS(', 'GraphicsPSO GainPS(L"Gain"), FixedPS(L"Fixed"), CalPS(L"Calibration"); GraphicsPSO EasuPS('),
           ("CreatePSO(CompositeSDRPS, g_pCompositeSDRPS);",
            '''CreatePSO(CompositeSDRPS, g_pCompositeSDRPS);
    if(early::trace().calibrate){ CreatePSO(CalPS, Calibrate80); }
    if(early::trace().arm==early::Fixed){ CreatePSO(FixedPS, Fixed80); }
    if(early::trace().arm==early::GpuMap || early::trace().arm==early::Hybrid){ CreatePSO(GainPS, Learned80); }'''),
           ("if(!use) Context.SetPipelineState",'''if(work.calibrate && s.width==1280 && s.frame>=s.warm+s.measured)
            Context.SetPipelineState(CalPS);
        else if(gain) Context.SetPipelineState(GainPS);
        else if(work.arm==early::Fixed) Context.SetPipelineState(FixedPS);
        else if(!use) Context.SetPipelineState'''),
           ('s.mark(list,4);','''s.mark(list,4);
        if(gain){
            work.sample(list,gain,1);
            work.barrier(list,gain,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
            list->SetGraphicsRootShaderResourceView(2,gain->GetGPUVirtualAddress());
        }'''),
           ('s.mark(list,5);','''if(gain) work.barrier(list,gain,D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
        s.mark(list,5);'''),
           ("s.frame>=s.total()-24","s.frame>=s.total()-104"),
           ("probe::session().init(g_Device,g_CommandManager.GetCommandQueue(),s_SwapChain1);",
            '''probe::session().init(g_Device,g_CommandManager.GetCommandQueue(),s_SwapChain1);
    early::trace().init(g_Device,g_CommandManager.GetCommandQueue());'''),
           ("probe::check(((g_DisplayWidth==1920","bool validGeometry=((g_DisplayWidth==1920"),
           ("g_OverlayBuffer.GetHeight()==g_DisplayHeight,104);",'''g_OverlayBuffer.GetHeight()==g_DisplayHeight;
        if(!validGeometry){
            std::ofstream(s.dir+"geometry.txt")<<s.frame<<" "<<g_DisplayWidth<<" "<<g_DisplayHeight
                <<" "<<g_OverlayBuffer.GetWidth()<<" "<<g_OverlayBuffer.GetHeight();
            probe::check(false,104);
        }'''),
           ("bool use=s.mode==1||s.mode==3;",
            '''bool use=s.mode==1||s.mode==3;
        auto& work=early::trace();
        auto gain=early::take80(&work.current(),work.generation);'''))
