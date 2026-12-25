"""Patch only the private Bistro copy. Change one opaque shading input per arm."""
import prepare

MODES="native neutral_filament no_directional no_punctual no_ibl no_cube_shadow albedo flat repeat".split()
FILES=("Project/VRS-DoF.cpp","Rendering/DirectX/vaGPUTimerDX12.cpp",
       "Rendering/vaRenderGlobals.cpp","Rendering/vaLighting.cpp",
       "Rendering/Shaders/vaMaterialFilament.hlsl","Rendering/Shaders/vaMaterialBasic.hlsl",
       "Rendering/Shaders/Filament/light_punctual.va.fs")


def instrument():
    prepare.instrument()
    src=prepare.SRC
    patch=prepare.patch
    shaders=src/"Rendering/Shaders"
    # The original scalar has no shader readers in this sample. Restrict overrides
    # to the main opaque draw, including neither shadow generation nor transparencies.
    for f in shaders.rglob("*"):
        if f.is_file() and f.name!="vaSharedTypes.h" and b"SinTime1Pi" in f.read_bytes():
            raise ValueError("Conflicting uniform reader")
    patch(src/FILES[0],
          ("int nb66=-1;", """int nb66=-1, mode71=0, opaque71=-1;
int counts71[5]={};"""),
          ("const int modes[]={0,1,2,3,4,5,5,5};",""),
          ("j<8;j++","j<9;j++"),
          ("int k=pass%2?7-j:j;", "int k=pass%2?8-j:j; mode71=k==8?0:k;"),
          ("(VariableRateShadingType)modes[k]","(VariableRateShadingType)0"),
          ("k==6?-.25f:k==7?.25f:.05f",".05f"),
          ("ssaoBuffer = m_SSAOScratchBuffer;", """auto& ao=m_SSAO->GetSettings();
        ao.QualityLevel=0;
        ao.BlurPassCount=0;
        ssaoBuffer = m_SSAOScratchBuffer;"""),
          ("pass==6?3:12","pass==6?4:20"),
          ("camera->SetPlayTime(3.f+.05f*i);",
           "int tick=pass==6?i/2*10+i%2:i; camera->SetPlayTime((tick<10?3.f:8.f)+.05f*(tick%10));"),
          ("VA_TRACE_CPUGPU_SCOPE( Forward, renderContext );","""VA_TRACE_CPUGPU_SCOPE( Forward, renderContext );
        if(applySSAO){ opaque71=mode71; counts71[0]=-1; }"""),
          ("m_lighting->SetAOMap( nullptr );","opaque71=-1; m_lighting->SetAOMap( nullptr );"),
          ('log<<"t "<<nb66<<" "<<ms','log<<"t "<<nb66<<" "<<ms<< " "<<counts71[0]<<" "<<counts71[1]<<" "<<counts71[2]<<" "<<counts71[3]<<" "<<counts71[4]'),
          ("if (started) { application.Quit(); return; }",
           'if (started) { std::ofstream("closed71.txt")<<"stopped"<<std::endl; application.Quit(); return; }'))
    patch(src/FILES[2],("using namespace Vanilla;","using namespace Vanilla;\nextern int opaque71;"),
          ("(float)sin( totalTime * VA_PI );","(float)opaque71;"))
    key="m_constantsBuffer.Update( drawContext.RenderDeviceContext, consts );"
    patch(src/FILES[3],("using namespace Vanilla;","using namespace Vanilla;\nextern int opaque71,counts71[5];"),
          (key,"""if(opaque71>=0){
        counts71[0]=consts.LightCountDirectional;
        counts71[1]=consts.LightCountSpotAndPoint;
        counts71[2]=0;
        for(int j=0;j<counts71[1];++j) counts71[2]+=consts.LightsSpotAndPoint[j].CubeShadowIndex>=0;
        counts71[3]=consts.LocalIBL.Enabled?1:0;
        counts71[4]=consts.DistantIBL.Enabled?1:0;
    }
    """+key))
    mode="g_Global.SinTime1Pi"
    patch(src/FILES[4],
          ("if( shading.IBL.UseLocal || shading.IBL.UseDistant )",
           f"[branch] if({mode}!=4 && (shading.IBL.UseLocal || shading.IBL.UseDistant))"),
          ("evaluateDirectionalLights( shading,",f"[branch] if({mode}!=2) evaluateDirectionalLights( shading,"),
          ("evaluatePunctualLights( vertex,",f"[branch] if({mode}!=3) evaluatePunctualLights( vertex,"),
          ("const RenderMaterialInputs materialInputs = LoadRenderMaterialInputs( vertex );",
           f"""#if !VA_RM_ALPHATEST
    [branch] if({mode}==1) return InitMaterial();
#endif
    const RenderMaterialInputs materialInputs = LoadRenderMaterialInputs( vertex );"""),
          ("ShadingParams shading = ComputeShadingParams( vertex, material, isFrontFace );",
           f"""[branch] if({mode}==7) return float4(0.5,0.5,0.5,1);
    [branch] if({mode}==6) return float4(material.BaseColor.rgb,1);
    ShadingParams shading = ComputeShadingParams( vertex, material, isFrontFace );"""))
    patch(src/FILES[5],
          ("i < g_Lighting.LightCountDirectional;",f"i < ({mode}==2?0:g_Lighting.LightCountDirectional);"),
          ("i < g_Lighting.LightCountSpotAndPoint;",f"i < ({mode}==3?0:g_Lighting.LightCountSpotAndPoint);"),
          ("            if( light.CubeShadowIndex >= 0 )",f"            if({mode}!=5 && light.CubeShadowIndex >= 0 )"),
          ("float4 finalColor = MeshColor( vertex, material );",f"""[branch] if({mode}==7) return float4(0.5,0.5,0.5,1);
    [branch] if({mode}==6) return float4(material.Albedo,1);
    float4 finalColor = MeshColor( vertex, material );"""))
    patch(src/FILES[6],("if( light.Attenuation > 0 && lightIn.CubeShadowIndex >= 0 )",
                        f"if({mode}!=5 && light.Attenuation > 0 && lightIn.CubeShadowIndex >= 0 )"))
