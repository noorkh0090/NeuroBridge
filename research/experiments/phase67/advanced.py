"""Optional Bistro Tier 2 and separate diagnostic query sweep."""
from pathlib import Path
import prepare
import bistro
import sponza
import subprocess
import os

MODES = bistro.MODES+["lp","combined","noAO_selective"]


def extra():
    source=prepare.SRC
    folder=source/"Rendering/DirectX"
    shaders=sponza.LIB/"VALAR-API-main/VALAR-API-main/VALAR/src"
    code=(shaders/"ValarLPCS.hlsl").read_text()
    code=code.replace("RWTexture2D<float4> ColorBuffer : register(u1)", "Texture2D<float4> ColorBuffer : register(t0)")
    code=code.replace("uint3 tileIndex =", "if(any(DTid.xy >= TextureSize/ShadingRateTileSize)) return; uint3 tileIndex =")
    code=code.replace("#define USE_VELOCITY","").replace("if (AllowQuarterRate)", "if (false)")
    path=folder/"lp67.hlsl"
    path.write_text(code)
    dxc=sorted(Path(os.environ["ProgramFiles(x86)"]).glob("Windows Kits/10/bin/*/x64/dxc.exe"))[-1]
    subprocess.run([dxc,"-I",shaders,"-T","cs_6_0","-E","main","-O3","-Qstrip_rootsignature",
                    "-Vn","bistro67","-Fh",folder/"bistro67.h",path],check=True)
    prepare.patch(source/"Project/VRS-DoF.cpp",
        ("int nb66=-1, variant67=0;", """int nb66=-1, variant67=0;
extern bool opaque67;
void historyPass67(vaRenderDeviceContext&, vaTexture&);
void collect67(vaRenderDeviceContext&);"""),
        ("0,5,5,2,0,0,0,0,5","0,5,5,2,0,0,0,0,5,0,5,0"),
        ("j<9;j++","j<12;j++"),("pass%2?8-j:j","pass%2?11-j:j"),
        ("k==1?-.25f","(k==1||k==10)?-.25f"),
        ("variant67!=4 && variant67!=5","variant67!=4 && variant67!=5 && variant67!=11"),
        ("if(variant67==5) drawFlags","if(variant67==5 || variant67==11) drawFlags"),
        ("if(variant67!=6) drawResults", "opaque67=true; if(variant67!=6) drawResults"),
        ("m_lighting->SetAOMap( nullptr );","opaque67=false; collect67(renderContext); m_lighting->SetAOMap( nullptr );"),
        ("m_currentFrameTexture = finalOutColor;", """if(variant67==9 || variant67==10){
            VA_TRACE_CPUGPU_SCOPE( Map67, mainContext );
            historyPass67(mainContext,*finalOutColor);
        }
        m_currentFrameTexture = finalOutColor;"""))
    prepare.patch(source/"Rendering/vaRenderMesh.cpp",
        ("using namespace Vanilla;","using namespace Vanilla;\nextern int variant67;"),
        ("// reset render item","if(variant67==11 && shaderType==vaRenderMaterialShaderType::DepthOnly && material->IsAlphaTested()) continue;\n        // reset render item"))
    prepare.patch(folder/"vaRenderDeviceContextDX12.cpp",
        ("using namespace Vanilla;", "using namespace Vanilla;\n"+Path(__file__).with_name("tier2.inc").read_text()),
        ("vaRenderDeviceContext::BeginItems( typeFlags, shaderGlobals );",
         """vaRenderDeviceContext::BeginItems( typeFlags, shaderGlobals );
    if(opaque67) begin67(m_commandList5.Get(),AsDX12(GetRenderDevice()).GetPlatformDevice().Get());"""),
        ("vaRenderDeviceContext::EndItems();",
         "if(opaque67){ end67(m_commandList5.Get()); m_commandListShadingRate=D3D12_SHADING_RATE_1X1; } vaRenderDeviceContext::EndItems();"),
        ("if( m_commandListShadingRate != shadingRate )",
         """if(opaque67 && image67 && (variant67==9 || variant67==10)){
            D3D12_SHADING_RATE_COMBINER op[]={D3D12_SHADING_RATE_COMBINER_PASSTHROUGH,
                variant67==9?D3D12_SHADING_RATE_COMBINER_OVERRIDE:D3D12_SHADING_RATE_COMBINER_MAX};
            m_commandList5->RSSetShadingRate(shadingRate,op);
        } else if( m_commandListShadingRate != shadingRate )"""))


def build():
    def instrument():
        bistro.instrument()
        extra()
    prepare.instrument=instrument
    try:
        return prepare.build()
    finally:
        prepare.instrument=bistro.original
