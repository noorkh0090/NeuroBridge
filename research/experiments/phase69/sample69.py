"""Instrument a disposable VRS-DoF copy only. Keep the Phase 66 camera and timer."""
import prepare

MODES = "native low low_raw medium_raw high high_raw tile fast_far fused shadow hybrid highest highest_raw".split()
original = prepare.instrument
PRESETS = {0:(1,1),1:(0,1),2:(0,0),3:(1,0),4:(2,1),5:(2,0),11:(3,1),12:(3,0)}


def controls(best):
    # Preserve the Phase 69 indices, including the two parent-specific controls.
    labels=MODES.copy()
    settings=[(*PRESETS.get(k,PRESETS[best]),int(k==7),int(k==6)) for k in range(len(labels))]
    for k,(quality,blur) in PRESETS.items():
        for fast,tile,suffix in [(1,0,"far"),(0,1,"tile"),(1,1,"far_tile")]:
            if k==best and not (fast and tile):
                continue
            labels.append(f"{MODES[k]}_{suffix}")
            settings.append((quality,blur,fast,tile))
    return labels,settings


def instrument(best):
    original()
    patch=prepare.patch
    src=prepare.SRC
    labels,settings=controls(best)
    table=",".join("{%d,%d,%d,%d}"%row for row in settings)
    patch(src/"Project/VRS-DoF.cpp",
          ("int nb66=-1;", "static const int control69[][4]={"+table+"};\n"+"""int nb66=-1, mode69=0, reduceAO69=0;
bool fastFar69=false, reject69=false;
int aoDraws70=0, farDispatches70=0;
int depth69(vaRenderDeviceContext&,vaTexture*,int,const float* = nullptr);"""),
          ('log<<"t "<<nb66<<" "<<ms', 'log<<"t "<<nb66<<" "<<ms<<" "<<aoDraws70<<" "<<farDispatches70'),
          ("const int modes[]={0,1,2,3,4,5,5,5};",""),
          ("j<8;j++",f"j<{len(labels)};j++"),
          ("int k=pass%2?7-j:j;", f"int k=pass%2?{len(labels)-1}-j:j; mode69=k;"),
          ("(VariableRateShadingType)modes[k]","(VariableRateShadingType)0"),
          ("k==6?-.25f:k==7?.25f:.05f",".05f"),
          ("pass==6?3:12","pass==6?4:20"),
          ("camera->SetPlayTime(3.f+.05f*i);",
           "int tick=pass==6?i/2*10+i%2:i; camera->SetPlayTime((tick<10?3.f:8.f)+.05f*(tick%10));"),
          ("globalSettings, m_sortDepthPrepass );","""globalSettings, m_sortDepthPrepass );
        reduceAO69=0;
        aoDraws70=farDispatches70=0;
        fastFar69=control69[mode69][2]!=0;
        reject69=control69[mode69][3]!=0;
        if(mode69>=8 && mode69<=10){
            const auto& projection=camera.GetProjMatrix();
            float mul=-projection.m[3][2], add=projection.m[2][2];
            float lens[]={mul,mul*add<0?-add:add,m_DepthOfField->Settings().InFocusTo};
            depth69(mainContext,mainDepthRT.get(),mode69==8?1:0,lens);
        }"""),
          ("ssaoBuffer = m_SSAOScratchBuffer;",f"""if(mode69>=8 && mode69<=10){{
            int suggestion=depth69(renderContext,nullptr,1);
            reduceAO69=mode69!=9 && suggestion;
        }}
        auto& ao=m_SSAO->GetSettings();
        ao.QualityLevel=control69[mode69][0];
        ao.BlurPassCount=reduceAO69?0:control69[mode69][1];
        ssaoBuffer = m_SSAOScratchBuffer;"""),
          ("// Apply depth of field!", """if(mode69>=8 && mode69<=10){
                int suggestion=depth69(mainContext,nullptr,2);
                fastFar69=mode69!=9 && suggestion;
            }
            // Apply depth of field!"""),
          ("if (started) { application.Quit(); return; }",
           "if (started) { mode69=0; depth69(*GetRenderDevice().GetMainContext(),nullptr,-1); application.Quit(); return; }"))
    patch(src/"Rendering/DirectX/vaRenderDeviceContextDX12.cpp",
          ("using namespace Vanilla;", """using namespace Vanilla;
extern int nb66;
int depth69(vaRenderDeviceContext& base,vaTexture* z,int op,const float* lens){
    using Fn=int (*)(ID3D12Device*,ID3D12CommandQueue*,ID3D12Resource*,int,int,const float*,double);
    static HMODULE lib=LoadLibraryW(L"encoder69.dll");
    static Fn fn=lib?(Fn)GetProcAddress(lib,"tick69"):nullptr;
    if(!fn) exit(68);
    auto& dev=AsDX12(base.GetRenderDevice());
    double flush=0;
    if(z){
        int slot=fn(dev.GetPlatformDevice().Get(),dev.GetCommandQueue().Get(),nullptr,nb66,3,nullptr,0);
        if(slot<0) exit(69);
        if(!slot) return 0;
        auto start=std::chrono::steady_clock::now();
        auto& ctx=AsDX12(base);
        AsDX12(*z).TransitionResource(ctx,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
        ctx.Flush();
        flush=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
    }
    int result=fn(dev.GetPlatformDevice().Get(),dev.GetCommandQueue().Get(),
                  z?AsDX12(*z).GetResource():nullptr,nb66,op,lens,flush);
    if(result<0) exit(69);
    return result;
}"""))
    effects=src/"Rendering/Effects"
    patch(effects/"vaASSAOLite.cpp",
          ("using namespace Vanilla;", "using namespace Vanilla;\nextern int aoDraws70;"),
          ("std::swap( pPingRT, pPongRT );","++aoDraws70; std::swap( pPingRT, pPongRT );"))
    patch(effects/"vaDepthOfField.h",("m_CSFarBlur[3]","m_CSFarBlur[4]"))
    patch(effects/"vaDepthOfField.cpp",
          ("using namespace Vanilla;", "using namespace Vanilla;\nextern bool fastFar69,reject69; extern int farDispatches70;"),
          ("m_CSFarBlur {params,params,params}", "m_CSFarBlur {params,params,params,params}"),
          ("m_CSSplitPlanes->CreateShaderFromFile", """m_CSFarBlur[3]->CreateShaderFromFile(L"vaDepthOfField.hlsl","cs_5_0","CSFarBlur",
        {{"DOF_BLUR_TYPE","0"},{"DOF_FAR_BLUR","1"},{"REJECT69","1"}},false);
    m_CSSplitPlanes->CreateShaderFromFile"""),
          ("for( int i = 1; i < 3; i++ )","if(!fastFar69) for( int i = 1; i < 3; i++ )"))
    file=effects/"vaDepthOfField.cpp"
    data=file.read_bytes()
    key=b"computeItem.ComputeShader = m_CSFarBlur[i];"
    if data.count(key)!=2:
        raise ValueError("Unexpected blur structure")
    file.write_bytes(data.replace(key,b"++farDispatches70; "+key).replace(
        key,b"computeItem.ComputeShader = m_CSFarBlur[reject69 && i==0?3:i];",1))
    patch(src/"Rendering/Shaders/vaDepthOfField.hlsl",
          ("[numthreads(8, 8, 1)]\nvoid CSFarBlur","""#ifdef REJECT69
groupshared uint anyFar69;
#endif
[numthreads(8, 8, 1)]
void CSFarBlur"""),
          ("float coc = g_coc.SampleLevel( g_samplerLinearClamp, coc_uv, 0 );","""float coc = g_coc.SampleLevel( g_samplerLinearClamp, coc_uv, 0 );
#ifdef REJECT69
    if(all(group_thread_id.xy==0)) anyFar69=0;
    GroupMemoryBarrierWithGroupSync();
    if(coc!=0) InterlockedOr(anyFar69,1);
    GroupMemoryBarrierWithGroupSync();
    if(!anyFar69){
        g_farblur_out[dof_pixel]=g_farblur_color.SampleLevel(g_samplerLinearClamp,coc_uv,0);
        return;
    }
#endif"""))
