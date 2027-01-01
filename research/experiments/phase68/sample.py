"""Patch a fresh copy only. Reuse Phase 66's existing DX12 timestamp ring."""
import prepare

MODES="native low low_unblurred medium_unblurred high noAO noDoF concurrent extract shared staged noAO_shared noDoF_shared".split()


def instrument():
    original()
    prepare.patch(prepare.SRC/"Project/VRS-DoF.cpp",
        ("int nb66=-1;", """int nb66=-1, mode68=0;
void probe68(vaRenderDeviceContext&,vaTexture*,int);"""),
        ("const int modes[]={0,1,2,3,4,5,5,5};",""),
        ("j<8;j++","j<13;j++"),
        ("int k=pass%2?7-j:j;", "int k=pass%2?12-j:j; mode68=k; s.EnableDOF=k!=6 && k!=12;"),
        ("(VariableRateShadingType)modes[k]","(VariableRateShadingType)0"),
        ("pass==6?3:12","pass==6?4:20"),
        ("camera->SetPlayTime(3.f+.05f*i);",
         "int tick=pass==6?i/2*10+i%2:i; camera->SetPlayTime((tick<10?3.f:8.f)+.05f*(tick%10));"),
        ("m_skybox->IsEnabled( ), true, globalSettings, m_sortOpaque",
         "m_skybox->IsEnabled( ), mode68!=5 && mode68!=11, globalSettings, m_sortOpaque"),
        ("ssaoBuffer = m_SSAOScratchBuffer;", """auto& ao=m_SSAO->GetSettings();
        ao.QualityLevel=mode68==1 || mode68==2?0:mode68==4?2:1;
        ao.BlurPassCount=mode68==2 || mode68==3?0:1;
        ssaoBuffer = m_SSAOScratchBuffer;"""),
        ("drawResults |= DrawSceneDepthPrePass( mainContext, m_selectedOpaque",
         """if(mode68==7) probe68(mainContext,nullptr,7);
        drawResults |= DrawSceneDepthPrePass( mainContext, m_selectedOpaque"""),
        ("globalSettings, m_sortDepthPrepass );", """globalSettings, m_sortDepthPrepass );
        if(mode68>=8 && mode68<=11) probe68(mainContext,mainDepthRT.get(),mode68);"""),
        ("// Apply depth of field!", """if(mode68==12) probe68(mainContext,mainDepthRT.get(),12);
            // Apply depth of field!"""),
        ("m_currentFrameTexture = finalOutColor;", """if(mode68==7) probe68(mainContext,nullptr,-1);
    m_currentFrameTexture = finalOutColor;"""),
        ("if (started) { application.Quit(); return; }","if (started) { mode68=0; probe68(*GetRenderDevice().GetMainContext(),nullptr,-2); application.Quit(); return; }"))
    prepare.patch(prepare.SRC/"Rendering/DirectX/vaRenderDeviceContextDX12.cpp",
                  ("using namespace Vanilla;", """using namespace Vanilla;
extern int nb66;
void probe68(vaRenderDeviceContext& base,vaTexture* depth,int mode){
    using Fn=int (*)(ID3D12Device*,ID3D12CommandQueue*,ID3D12Resource*,int,int);
    static HMODULE lib=LoadLibraryW(L"probe68.dll");
    static Fn fn=lib?(Fn)GetProcAddress(lib,"tick68"):nullptr;
    if(!fn) exit(68);
    auto& dev=AsDX12(base.GetRenderDevice());
    if(depth){
        auto& ctx=AsDX12(base);
        AsDX12(*depth).TransitionResource(ctx,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
        ctx.Flush();
    }
    if(fn(dev.GetPlatformDevice().Get(),dev.GetCommandQueue().Get(),
          depth?AsDX12(*depth).GetResource():nullptr,mode,nb66)) exit(69);
}"""))


original=prepare.instrument


def build():
    prepare.instrument=instrument
    try:
        return prepare.build()
    finally:
        prepare.instrument=original
