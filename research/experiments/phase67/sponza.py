"""Instrument a private MiniEngine copy. Keep all upstream source and shaders local."""
import os
from pathlib import Path
import subprocess
from restore import DEST, restore

LIB = Path(os.getenv("NB_INTEL", "D:/Intel Projects"))
SRC = LIB/"VALAR-main/VALAR-main"
MODES = "native map11 fixed12 fixed21 fixed22 legacy lp_low lp_balanced lp_high lp_motion".split()


def edit(name, *changes):
    data = (SRC/name).read_bytes().decode("latin1").replace("\r\n","\n")
    for old,new in changes:
        if old not in data:
            raise ValueError(name+" missing "+old)
        data = data.replace(old,new)
    dest = DEST/name
    if dest.read_bytes()!=data.encode("latin1"):
        dest.write_bytes(data.encode("latin1"))


def shaders():
    src = LIB/"VALAR-API-main/VALAR-API-main/VALAR/src"
    compiler = sorted(Path(os.environ["ProgramFiles(x86)"]).glob("Windows Kits/10/bin/*/x64/dxc.exe"))[-1]
    lp = (src/"ValarLPCS.hlsl").read_text()
    lp = lp.replace("if (UseUpscaledMotionVectors)", "if (false)").replace("if (AllowQuarterRate)", "if (false)")
    lp = lp.replace("uint3 tileIndex =", "if(any(DTid.xy >= TextureSize/ShadingRateTileSize)) return; uint3 tileIndex =")
    fixed = lp.replace("D3D12_MAKE_COARSE_SHADING_RATE(xRate, yRate)", "(uint)SensitivityThreshold")
    for variant,code in (("lp",lp),("fixed",fixed)):
        path = DEST/(variant+".hlsl")
        path.write_text(code)
        subprocess.run([compiler,"-I",src,"-T","cs_6_0","-E","main","-O3","-Qstrip_rootsignature",
                        "-Vn",variant+"67","-Fh",DEST/"Core"/(variant+"67.h"),path],check=True)


def build():
    MS = next(Path(os.environ["ProgramFiles"]).glob("Microsoft Visual Studio/18/*/MSBuild/Current/Bin/MSBuild.exe"), None)
    if MS is None:
        raise FileNotFoundError("Visual Studio 18 MSBuild required to build Sponza")
    if not (DEST/"origins.json").exists():
        restore()
    shaders()
    edit("PropertySheets/Desktop.props",("<FxCompile>", "<FxCompile><AdditionalOptions>-HV 2018 %(AdditionalOptions)</AdditionalOptions>"))
    edit("Core/Display.cpp",('Timing/VSync", true','Timing/VSync", false'))
    edit("Core/VRS.cpp",
         ('#include "CompiledShaders/VRSContrastAdaptive8x8_RGB_CS.h"', '''#include "CompiledShaders/VRSContrastAdaptive8x8_RGB_CS.h"
#include "lp67.h"
#include "fixed67.h"
int frame67=0, mode67=0;'''),
         ('Calculate %s", true','Calculate %s", false'),('VRS Debug/Debug", true','VRS Debug/Debug", false'),
         ('ComputePSO VRSContrastAdaptiveCS','ComputePSO lpPSO(L"LP"), fixedPSO(L"Fixed"); ComputePSO VRSContrastAdaptiveCS'),
         ('CreatePSO(VRSContrastAdaptiveCS, g_pVRSContrastAdaptive8x8_RGB2_CS);',
          '''CreatePSO(VRSContrastAdaptiveCS, g_pVRSContrastAdaptive8x8_RGB2_CS);
                CreatePSO(lpPSO,lp67);
                CreatePSO(fixedPSO,fixed67);'''),
         ('Context.SetConstant(0, 3, (float)ContrastAdaptiveSensitivityThreshold);',
          '''float threshold[]={0,0,1,4,5,.15f,.075f,.15f,.30f,.15f};
            Context.SetConstant(0, 3, threshold[mode67]);'''),
         ("(bool)ContrastAdaptiveUseMotionVectors);","(bool)(mode67==9));"),
         ("Context.SetPipelineState(VRSContrastAdaptiveCS);",
          """Context.SetPipelineState(mode67<5?fixedPSO:mode67==5?VRSContrastAdaptiveCS:lpPSO);
            if(mode67!=5) Context.Dispatch(30,17); else"""))
    edit("Core/PostEffects.cpp",('Adaptive Exposure", true','Adaptive Exposure", false'),
         ("VRS::Render(Context);",
          '''if(VRS::Enable && mode67<10){
        EngineProfiling::BeginBlock(L"Map67",&Context);
        VRS::Render(Context);
        EngineProfiling::EndBlock(&Context);
    }'''),
         ('#include "VRS.h"', '#include "VRS.h"\nextern int mode67;'))
    edit("ModelViewer/ModelViewer.cpp",
         ("m_ModelInst = nullptr;", "m_heroModelInst = nullptr; m_ModelInst = nullptr;"),
         ('#include "VRSTest.h"','#include "VRSTest.h"\nextern int frame67, mode67;'),
         ("m_CameraController->Update(deltaT);","deltaT=1.f/60;"),
         ("VRSTest::Update(m_CameraController.get(), deltaT);", """int t=frame67%32;
    static bool light=getenv("NB67_LIGHT")!=nullptr;
    if(light) g_SunOrientation=-.65f+.025f*t;
    float x=(t<20?-900.f:-430.f)+3.f*(t<20?t:t-20)+(light?180.f:0.f);
    m_Camera.SetEyeAtUp(Vector3(x,t<20?200.f:160.f,t<20?-40.f:150.f),
        t<20?Vector3(400.f,240.f,-40.f):Vector3(-400.f,200.f,-300.f),Vector3(kYUnitVector));
    m_Camera.Update();
    VRS::Enable=mode67!=0;"""),
         ("gfxContext.GetCommandList()->RSSetShadingRate(VRS::", "if(VRS::Enable) gfxContext.GetCommandList()->RSSetShadingRate(VRS::"),
         ("gfxContext.BeginQuery(", "if(diag67) gfxContext.BeginQuery("),
         ("gfxContext.EndQuery(", "if(diag67) gfxContext.EndQuery("),
         ("gfxContext.ResolveQueryData(", "if(diag67) gfxContext.ResolveQueryData("),
         ("extern int frame67, mode67;", "extern int frame67, mode67; extern bool diag67;"),
         ('ScopedTimer _prof(L"VRS", gfxContext);', '''EngineProfiling::BeginBlock(L"Bind67",&gfxContext);
            if(mode67>=10){
                static unsigned char maps[32][135][256]={};
                static bool loaded=false;
                if(!loaded){
                    FILE* f=fopen("oracle.bin","rb");
                    if(!f || fread(maps,1,sizeof(maps),f)!=sizeof(maps)) exit(69);
                    fclose(f); loaded=true;
                }
                auto mem=gfxContext.ReserveUploadMemory(135*256);
                memcpy(mem.DataPtr,maps[(frame67+32-(mode67==11))%32],135*256);
                gfxContext.TransitionResource(g_VRSTier2Buffer,D3D12_RESOURCE_STATE_COPY_DEST,true);
                D3D12_TEXTURE_COPY_LOCATION src={},dest={};
                src.pResource=mem.Buffer.GetResource();
                src.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
                src.PlacedFootprint={mem.Offset,{DXGI_FORMAT_R8_UINT,240,135,1,256}};
                dest.pResource=g_VRSTier2Buffer.GetResource();
                dest.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
                gfxContext.GetCommandList()->CopyTextureRegion(&dest,0,0,0,&src,nullptr);
            }'''),
         ("RSSetShadingRateImage(g_VRSTier2Buffer.GetResource());",
          "RSSetShadingRateImage(g_VRSTier2Buffer.GetResource()); EngineProfiling::EndBlock(&gfxContext);"),
         ('ScopedTimer _prof(L"Render Color", gfxContext);','EngineProfiling::BeginBlock(L"Color67",&gfxContext);'),
         ("heroSorter.RenderMeshes(MeshSorter::kTransparent, gfxContext, globals);",
          "heroSorter.RenderMeshes(MeshSorter::kTransparent, gfxContext, globals); EngineProfiling::EndBlock(&gfxContext);"),
         ("gfxContext.Finish(true);",'''extern double wait67;
    LARGE_INTEGER a,b,hz;
    QueryPerformanceFrequency(&hz);
    QueryPerformanceCounter(&a);
    gfxContext.Finish(true);
    QueryPerformanceCounter(&b);
    wait67=1000.*(b.QuadPart-a.QuadPart)/hz.QuadPart;'''))
    edit("Model/Renderer.cpp",("D3D12_RANGE range = { 0 };","D3D12_RANGE range = { 0,sizeof(*pResult) };"),
         ("m_queryResult->Map(0, &range, (void**)&pResult);",
          "if(FAILED(m_queryResult->Map(0, &range, (void**)&pResult))) exit(67);"))
    edit("Core/GameCore.cpp",
         ('#include "VRS.h"', '#include "VRS.h"\n#include <chrono>\nextern int frame67, mode67; bool diag67=false; double wait67=0;'),
         ("EngineProfiling::Update();",'''static FILE* host=fopen("host67.txt","w");
        if(VRS::ShadingRateTier!=D3D12_VARIABLE_SHADING_RATE_TIER_2 || VRS::ShadingRateTileSize!=8 ||
            !g_bTypedUAVLoadSupport_R11G11B10_FLOAT || g_SceneColorBuffer.GetWidth()!=1920 ||
            g_SceneColorBuffer.GetHeight()!=1080) exit(68);
        int block=frame67/32, t=frame67%32;
        static bool oracle=getenv("NB67_ORACLE")!=nullptr;
        static bool light=getenv("NB67_LIGHT")!=nullptr;
        int count=oracle?5:light?4:10;
        diag67=block>=6*count;
        int order[]={0,7,9,10,11};
        int k=block/count%2?count-1-block%count:block%count;
        int holdout[]={0,4,7,9};
        mode67=oracle?order[k]:light?holdout[k]:k;
        auto start=std::chrono::steady_clock::now();
        EngineProfiling::Update();'''),
         ("Renderer::ReadPipelineStatistics();",'''double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
        if(diag67){
            Renderer::ReadPipelineStatistics();
            if((!oracle && !light && (mode67==0 || (mode67>=2 && mode67<=4))) || t==16 || t==17 || t==28 || t==29){
                std::wstring path=L"q"+std::to_wstring(mode67)+L"_"+std::to_wstring(t);
                g_SceneColorBuffer.ExportToFile(path+L".raw");
                if(mode67) g_VRSTier2Buffer.ExportToFile(path+L".map");
            }
        }
        fprintf(host,"%d %d %.6f %llu %.6f\\n",frame67,mode67,ms,Renderer::PipelineStatistics.PSInvocations,wait67);
        if(t==31) fflush(host);'''),
         ("return !game.IsDone();",'''if(++frame67==224*count){fprintf(host,"done\\n"); fclose(host); return false;}
        return !game.IsDone();'''))
    edit("Core/EngineProfiling.cpp",('#include "pch.h"', '''#include "pch.h"
extern int frame67;
static void emit67(const wchar_t* name,float ms){
    static FILE* trace=fopen("trace67.txt","w");
    if(ms>0) fprintf(trace,"%d %ls %.6f\\n",frame67-2,name,ms);
}'''),
         ("m_GpuTime.RecordStat(FrameIndex,", '''emit67(m_Name.c_str(),1000.f*m_GpuTimer.GetTime()); m_GpuTime.RecordStat(FrameIndex,'''),
         ("sm_RootScope.GatherTimes(FrameIndex);",'emit67(L"WholeFrame",1000.f*GpuTimeManager::GetTime(0)); sm_RootScope.GatherTimes(FrameIndex);'))
    subprocess.run([MS,DEST/"ModelViewer/ModelViewer.sln","/p:Platform=Windows","/p:Configuration=Release",
                    "/p:PlatformToolset=v145","/p:WindowsTargetPlatformVersion=10.0","/v:q"],
                   check=True,env=dict(os.environ,_CL_="/WX- /MP6"))
    return DEST/"ModelViewer"
