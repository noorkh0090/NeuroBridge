"""Pinned VALAR ModelViewer adapter. Modify only the private copy."""
from upstream80c import HERE
from pathlib import Path
import os
import subprocess
import struct
import json


def unpack_hero(folder):
    # VALAR's glTF loader only resolves external image URIs. Extract the
    # original embedded PNGs without decoding or modifying their contents.
    glb = (folder/"AntiqueCamera.glb").read_bytes()
    size = struct.unpack_from("<I",glb,12)[0]
    model = json.loads(glb[20:20+size])
    data = glb[28+size:]
    model["buffers"][0]["uri"] = "camera.bin"
    files = {"camera.bin":data}
    for i,image in enumerate(model["images"]):
        view = model["bufferViews"][image.pop("bufferView")]
        start = view.get("byteOffset",0)
        asset = data[start:start+view["byteLength"]]
        if not asset.startswith(b"\x89PNG") or len(asset)!=view["byteLength"]:
            raise ValueError("Bad GLB image")
        image["uri"] = f"hero{i}.png"
        files[image["uri"]] = asset
    files["camera.gltf"] = json.dumps(model).encode()
    for name,blob in files.items():
        p=folder/name
        if not p.exists() or p.read_bytes()!=blob:
            p.write_bytes(blob)


def integrate(edit, app):
    unpack_hero(app/"ModelViewer/Hero")
    compiler = sorted(Path(os.environ["ProgramFiles(x86)"]).glob("Windows Kits/10/bin/*/x64/dxc.exe"))[-1]
    header = app/"Core/nbPS.h"
    tmp = header.with_suffix(".tmp")
    subprocess.run([compiler,"-I",app/"Core/Shaders","-I",HERE.parent/"phase78a","-T","ps_6_2",
                    "-HV","2018","-E","main","-O3","-Vn","nbPS","-Fh",tmp,HERE/"EasuPS.hlsl"],check=True)
    if not header.exists() or header.read_bytes()!=tmp.read_bytes():
        tmp.replace(header)
    for name in ["resolve.hpp","probe.hpp","lifecycle.inc"]:
        target = app/"Core"/name
        data = (HERE/name).read_bytes()
        if not target.exists() or target.read_bytes()!=data:
            target.write_bytes(data)
    includes = '''
#include "CommandContext.h"
#include "ColorBuffer.h"
#include "CommandListManager.h"
#include "probe.hpp"
'''
    edit("Model/Renderer.cpp",("D3D12_RANGE range = { 0 };","D3D12_RANGE range = { 0,sizeof(*pResult) };"),
         ("m_queryResult->Map(0, &range, (void**)&pResult);",
          "if(FAILED(m_queryResult->Map(0, &range, (void**)&pResult))) ExitProcess(100);"))
    edit("Core/VRS.cpp",('Calculate %s", true','Calculate %s", false'),('VRS Debug/Debug", true','VRS Debug/Debug", false'),
         ('"VRS/Enable", true','"VRS/Enable", false'))
    edit("Core/SSAO.cpp",('Level", kSsaoQualityHigh,','Level", kSsaoQualityVeryHigh,'))
    edit("Core/DepthOfField.cpp",('Focal Radius", 0.1f','Focal Radius", 0.24f'))
    edit("Core/BufferManager.cpp",('g_ShadowBuffer.Create( L"Shadow Map", 2048, 2048, esram );',
         '''char setting[8]={};
                    auto len=GetEnvironmentVariableA("NB_SHADOW",setting,sizeof(setting));
                    UINT size=atoi(setting);
                    if(len!=4 || (size!=2048 && size!=4096 && size!=8192)) ExitProcess(111);
                    g_ShadowBuffer.Create( L"Shadow Map", size, size, esram );'''))
    edit("ModelViewer/ModelViewer.cpp",
         ("Hero/AntiqueCamera.glb","Hero/camera.gltf"),
         ('#include "VRSTest.h"', '#include "VRSTest.h"'+includes),
         ("m_ModelInst = nullptr;", "m_heroModelInst = nullptr; m_ModelInst = nullptr;"),
         ("PostEffects::EnableAdaptation = true;",'''PostEffects::EnableAdaptation = false;
    PostEffects::BloomEnable = probe::session().level>0;
    DepthOfField::Enable = probe::session().level==2;'''),
         ("SSAO::Enable = true;", "SSAO::Enable = probe::session().level>0;"),
         ("m_CameraController->Update(deltaT);",'''deltaT=1.f/60;
    float t=float(probe::session().pose());
    float x=-880.f+5.f*t;
    m_Camera.SetEyeAtUp(Vector3(x,185.f,-40.f+2*t),Vector3(400.f,215.f,-40.f),Vector3(kYUnitVector));
    m_Camera.Update();'''),
         ("VRSTest::Update(m_CameraController.get(), deltaT);","VRS::Enable=false;"),
         ('GraphicsContext::Begin(L"Scene Update");','GraphicsContext::Begin(L"Scene Update"); probe::session().mark(gfxContext.GetCommandList(),0);'),
         ('const D3D12_RECT& scissor = m_MainScissor;', '''const D3D12_RECT& scissor = m_MainScissor;
    UINT w=probe::session().width, h=w*9/16;
    auto z=g_SceneDepthBuffer.GetResource()->GetDesc();
    auto rt=g_SceneColorBuffer.GetResource()->GetDesc();
    probe::check(viewport.Width==w && viewport.Height==h && scissor.right==LONG(w) && scissor.bottom==LONG(h) &&
                 rt.Width==w && rt.Height==h && z.Width==w && z.Height==h,101);'''),
         ("SSAO::Render(gfxContext, m_Camera);","probe::session().mark(gfxContext.GetCommandList(),1);\n        SSAO::Render(gfxContext, m_Camera);"),
         ("TemporalEffects::ResolveImage(gfxContext);","probe::session().mark(gfxContext.GetCommandList(),2);\n    TemporalEffects::ResolveImage(gfxContext);"),
         ("gfxContext.Finish(true);","probe::session().mark(gfxContext.GetCommandList(),3);\n    gfxContext.Finish(true);"))
    edit("Core/GameCore.cpp",('#include "VRS.h"', '#include "VRS.h"\n#include "TextRenderer.h"'+includes),
         ("EngineTuning::Display( UiContext, 10.0f, 40.0f, 1900.0f, 1040.0f );","// Exclude changing profiler labels in every arm."),
         ("EngineProfiling::Update();",'''auto& s=probe::session();
        extern HWND g_hWnd;
        #include "lifecycle.inc"
        s.start(g_CommandManager.GetCommandQueue());
        EngineProfiling::Update();
        s.row().engine=probe::now();'''),
         ("game.RenderScene();","game.RenderScene(); s.row().sceneDone=probe::now();"),
         ("game.RenderUI(UiContext);",'''game.RenderUI(UiContext);
        TextContext hud(UiContext);
        hud.Begin(); hud.SetTextSize(24); hud.SetCursorX(12); hud.SetCursorY(10);
        hud.DrawString("SPONZA   |   1080p"); hud.End();'''),
         ("Display::Present();","s.row().compose=probe::now(); Display::Present();"),
         ("VRS::PipelineStatistics = Renderer::PipelineStatistics;","VRS::PipelineStatistics = Renderer::PipelineStatistics;\n        s.row().invocations=Renderer::PipelineStatistics.PSInvocations;"),
         ("return !game.IsDone();",'''++s.frame;
        if(s.frame==s.warm+s.measured) s.cost=probe::cpu()-s.cost;
        return s.frame<s.total() && !game.IsDone();'''),
         ("InitializeApplication(app);",'''probe::permit('G');
        InitializeApplication(app);'''),
         ("ShowWindow( g_hWnd, SW_MAXIMIZE);",'''SetWindowLongPtr(g_hWnd,GWL_STYLE,WS_POPUP);
        SetWindowPos(g_hWnd,HWND_TOP,0,0,1920,1080,SWP_FRAMECHANGED|SWP_SHOWWINDOW);
        ShowWindow(g_hWnd,SW_SHOW);'''),
         ("TerminateApplication(app);",'''probe::check(probe::session().frame==probe::session().total(),102);
        g_CommandManager.IdleGPU();
        probe::session().finish(g_CommandManager.GetCommandQueue());
        TerminateApplication(app);'''),
         ("case WM_SIZE:",'''case WM_SIZE:
            if(wParam==SIZE_MINIMIZED) break;'''))
    edit("Core/Display.cpp",('#include "ImageScaling.h"', '#include "ImageScaling.h"\n#include "nbPS.h"'+includes),
         ("ResolutionToUINT(eResolution((int)NativeResolution), NativeWidth, NativeHeight);",
          "NativeWidth=probe::session().width; NativeHeight=NativeWidth*9/16;"),
         ("GraphicsPSO CompositeSDRPS(", 'GraphicsPSO EasuPS(L"EASU"); GraphicsPSO CompositeSDRPS('),
         ("CreatePSO(CompositeSDRPS, g_pCompositeSDRPS);","CreatePSO(CompositeSDRPS, g_pCompositeSDRPS);\n    if(probe::session().mode==3){ CreatePSO(EasuPS, nbPS); }"),
         ("DXGI_SWAP_CHAIN_FULLSCREEN_DESC fsSwapChainDesc = {};","if(probe::session().latency) swapChainDesc.Flags|=DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT;\n    DXGI_SWAP_CHAIN_FULLSCREEN_DESC fsSwapChainDesc = {};"),
         ("&s_SwapChain1));",'''&s_SwapChain1));
    probe::check(IsDeviceIntel(g_Device),103);
    probe::session().init(g_Device,g_CommandManager.GetCommandQueue(),s_SwapChain1);'''),
         ("g_SupportTearing ? (DXGI_SWAP_CHAIN_FLAG_ALLOW_MODE_SWITCH | DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING) : DXGI_SWAP_CHAIN_FLAG_ALLOW_MODE_SWITCH));",
          "(probe::session().latency?DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT:0) | (g_SupportTearing ? (DXGI_SWAP_CHAIN_FLAG_ALLOW_MODE_SWITCH | DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING) : DXGI_SWAP_CHAIN_FLAG_ALLOW_MODE_SWITCH)));"),
         ("g_DisplayWidth = width;","++probe::session().resized; g_DisplayWidth = width;"),
         ("Context.SetPipelineState(NeedsScaling ? ScaleAndCompositeSDRPS : CompositeSDRPS);",'''auto& s=probe::session();
        bool use=s.mode==1||s.mode==3;
        if(!use) Context.SetPipelineState(NeedsScaling ? ScaleAndCompositeSDRPS : CompositeSDRPS);'''),
        ("Context.Draw(3);\n    }\n    else\n    {\n        ColorBuffer& Dest",'''probe::check(((g_DisplayWidth==1920 && g_DisplayHeight==1080) ||
           (s.lifecycle && s.frame<s.warm && g_DisplayWidth==1600 && g_DisplayHeight==900)) &&
           g_OverlayBuffer.GetWidth()==g_DisplayWidth && g_OverlayBuffer.GetHeight()==g_DisplayHeight,104);
        Context.FlushResourceBarriers();
        auto list=Context.GetCommandList();
        s.mark(list,4);
        if(use){
            if(!s.provider.device || s.provider.outW!=g_DisplayWidth || s.provider.outH!=g_DisplayHeight)
                s.provider.resize(g_Device,s.mode==1?nb::Method::Identity:nb::Method::Easu,
                                  g_NativeWidth,g_NativeHeight,g_DisplayWidth,g_DisplayHeight);
            nb::Frame frame={s.frame+1,g_SceneColorBuffer.GetResource(),g_DisplayPlane[g_CurrentBuffer].GetResource()};
            s.provider.record(list,frame,1,CompositeSDRPS.GetPipelineStateObject(),EasuPS.GetPipelineStateObject());
        }
        Context.Draw(3);
        s.mark(list,5);
        s.snapshot(Context,g_DisplayPlane[g_CurrentBuffer]);
    }
    else
    {
        ColorBuffer& Dest'''),
         ("if (s_EnableVSync)\n        s_SwapChain1->Present(1, 0);\n    else\n    {\n        s_SwapChain1->Present(0, (g_SupportTearing && !fullscreenState) ? DXGI_PRESENT_ALLOW_TEARING : 0);\n    }",
          '''auto& s=probe::session();
    probe::check(!g_bEnableHDROutput && !fullscreenState,105);
    probe::check(SUCCEEDED(g_CommandManager.GetCommandQueue()->Signal(s.fence.Get(),s.frame+1)),106);
    UINT interval=s.sync || (s.syncTail && s.frame>=s.total()-24);
    UINT flags=(!interval && g_SupportTearing)?DXGI_PRESENT_ALLOW_TEARING:0;
    if(s.frame<s.warm+s.measured) s.flags=flags;
    s.row().entered=probe::now();
    auto hr=s_SwapChain1->Present(interval,flags);
    s.row().returned=probe::now();
    probe::check(hr==S_OK && SUCCEEDED(s_SwapChain1->GetLastPresentCount(&s.row().present)),107);'''))
