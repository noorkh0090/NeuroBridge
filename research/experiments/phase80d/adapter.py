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
    update("ModelViewer/ModelViewer.cpp",
           ('#include "probe.hpp"',includes+f'\n#pragma comment(lib,"{(lib/"early80.lib").as_posix()}")'),
           ('ScopedTimer _prof(L"Depth Pre-Pass", gfxContext);',
            'early::trace().mark(gfxContext.GetCommandList(),0);\n            ScopedTimer _prof(L"Depth Pre-Pass", gfxContext);'),
           ('SSAO::Render(gfxContext, m_Camera);','''auto& work=early::trace();
#ifdef QUERY_PSINVOCATIONS
        // A pipeline statistics query cannot straddle a command list reset.
        if(work.arm>=early::Split){
            gfxContext.EndQuery(Renderer::m_queryHeap,D3D12_QUERY_TYPE_PIPELINE_STATISTICS,0);
            gfxContext.ResolveQueryData(Renderer::m_queryHeap,D3D12_QUERY_TYPE_PIPELINE_STATISTICS,0,1,
                                        Renderer::m_queryResult,sizeof(D3D12_QUERY_DATA_PIPELINE_STATISTICS));
        }
#endif
        work.produce(gfxContext,g_SceneDepthBuffer,(m_Camera.GetFarClip()-m_Camera.GetNearClip())/m_Camera.GetNearClip());
#ifdef QUERY_PSINVOCATIONS
        if(work.arm>=early::Split)
            gfxContext.BeginQuery(Renderer::m_queryHeap,D3D12_QUERY_TYPE_PIPELINE_STATISTICS,0);
#endif
        SSAO::Render(gfxContext, m_Camera);
        work.mark(gfxContext.GetCommandList(),3);'''),
           ('shadowSorter.RenderMeshes(MeshSorter::kZPass, gfxContext, globals);',
            '''shadowSorter.RenderMeshes(MeshSorter::kZPass, gfxContext, globals);
                work.mark(gfxContext.GetCommandList(),4);
                work.current().shading=probe::now();'''),
           ('TemporalEffects::ResolveImage(gfxContext);','''TemporalEffects::ResolveImage(gfxContext);
    early::trace().mark(gfxContext.GetCommandList(),5);'''),
           ('if (DepthOfField::Enable)','early::trace().current().dof=probe::now();\n    if (DepthOfField::Enable)'))
    update("Model/Renderer.cpp",
           ("BufferDesc.Width = sizeof(D3D12_QUERY_DATA_PIPELINE_STATISTICS);",
            "BufferDesc.Width = 2*sizeof(D3D12_QUERY_DATA_PIPELINE_STATISTICS);"),
           ("D3D12_RANGE range = { 0,sizeof(*pResult) };",
            "D3D12_RANGE range = { 0,2*sizeof(*pResult) };"),
           ("m_queryResult->Unmap(0, nullptr);",'''static const bool split=[](){
        char arm[8]={}; GetEnvironmentVariableA("NB_ARM",arm,sizeof(arm)); return atoi(arm)>0;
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
           ("s.frame>=s.total()-24","s.frame>=s.total()-104"),
           ("probe::session().init(g_Device,g_CommandManager.GetCommandQueue(),s_SwapChain1);",
            '''probe::session().init(g_Device,g_CommandManager.GetCommandQueue(),s_SwapChain1);
    early::trace().init(g_Device,g_CommandManager.GetCommandQueue());'''),
           ("bool use=s.mode==1||s.mode==3;",
            '''bool use=s.mode==1||s.mode==3;
        auto& work=early::trace();
        early::take80(&work.current(),work.generation);'''))
