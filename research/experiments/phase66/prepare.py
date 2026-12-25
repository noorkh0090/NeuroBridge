from pathlib import Path
import shutil, subprocess, os
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
WORK=ROOT/"build/b66"
APP=WORK/"Build"
SRC=WORK/"Source"


def patch(path, *edits):
    data=path.read_bytes().decode("latin1")
    for old,new in edits:
        if data.count(old)!=1:
            raise RuntimeError(f"Wrong source revision: {path.name} {old}")
        data=data.replace(old,new)
    path.write_bytes(data.encode("latin1"))


def instrument():
    patch(SRC/"Project/VRS-DoF.cpp",
          ("static void VanillaMain", "int nb66=-1;\nstatic void VanillaMain"),
          ('if( !ImGui::CollapsingHeader( "Scripted tests"', (HERE/"auto.inc").read_text()+'\n    if( !ImGui::CollapsingHeader( "Scripted tests"'))
    patch(SRC/"Rendering/DirectX/vaGPUTimerDX12.cpp",
          ('//m_wholeFrameTraceHandle = Begin( "WholeFrame" );',
           'extern int nb66; tags66[m_currentBufferSet]=nb66; Begin("WholeFrame");'),
          ('//End( m_wholeFrameTraceHandle ); m_wholeFrameTraceHandle = -1;', 'End(0);'),
          ('void vaGPUContextTracerDX12::BeginFrame', 'static int tags66[16];\nvoid vaGPUContextTracerDX12::BeginFrame'),
          ('m_threadContext->BatchAddFrame( entries, outEntryCount );', '''
            if(tags66[m_currentBufferSet]>=0){
                static FILE* stream=fopen("gpu66.txt","w");
                for(int j=0;j<outEntryCount;j++){
                    auto &e=entries[j];
                    fprintf(stream,"%d %s %.6f\\n",tags66[m_currentBufferSet],
                        string(e.Name).c_str(),(e.End-e.Beginning)*1000.);
                }
            }
            m_threadContext->BatchAddFrame( entries, outEntryCount );'''))





def build(*,instrumenter=None,jobs=8):
    import tempfile
    global WORK, APP, SRC
    (ROOT/"build").mkdir(exist_ok=True)
    WORK = Path(tempfile.mkdtemp(prefix="b66_",dir=ROOT/"build"))
    APP = WORK/"Build"
    SRC = WORK/"Source"
    lib=Path(os.environ.get("NB_INTEL", "D:/Intel Projects"))
    src=lib/"VRS-DoF-master/VRS-DoF-master"
    for folder in ("VisualStudio","Source","Build"):
        shutil.copytree(src/folder,WORK/folder)
    print("Isolated sample",WORK,flush=True)
    header=SRC/"Core/vaStringTools.h"
    header.write_bytes(b"#include <algorithm>\n#include <iterator>\n"+header.read_bytes())
    dx=SRC/"IntegratedExternals/dxc/dxcapi.h"
    patch(dx,("static const UINT32 D3D_SIT_RTACCELERATIONSTRUCTURE", "// SDK supplies D3D_SIT_RTACCELERATIONSTRUCTURE"))
    # The upstream NMake PreBuild target embeds the sample's shaders and fonts.
    shutil.copytree(src/"Tools/Binaries",WORK/"Tools/Binaries")
    (instrumenter or instrument)()
    patch(SRC/"Project/VRS-DoF.cpp", ("hInstance; hPrevInstance;", 'if(getenv("NB66")) SetProcessDPIAware();\n    hInstance; hPrevInstance;'),
          ('static bool started=false;', '''static bool sized=false;
    if(!sized){sized=true; application.SetFullscreenState(vaFullscreenState::FullscreenBorderless); return;}
    static bool started=false;'''))
    vs=Path(os.environ.get("ProgramFiles","C:/Program Files"))/"Microsoft Visual Studio"
    msbuild=next(vs.glob("18/*/MSBuild/Current/Bin/MSBuild.exe"))
    subprocess.run([msbuild, WORK/"VisualStudio/VRS-DoF.sln", "/p:Configuration=Release",
                    "/p:Platform=x64", "/p:PlatformToolset=v145", "/p:PostBuildEventUseInBuild=false",
                    "/v:q"], check=True, env=dict(os.environ,CL=f"/MP{jobs} /D_SILENCE_ALL_CXX17_DEPRECATION_WARNINGS",_CL_=f"/WX- /MP{jobs}"))
    return APP
