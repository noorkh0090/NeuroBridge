"""Extend only the disposable Phase 66 build."""
import prepare

original = prepare.instrument
MODES = "native conservative balanced fixed22 noAO noAO_noZ noOpaque noDoF aggressive".split()


def instrument():
    original()
    prepare.patch(prepare.SRC/"Project/VRS-DoF.cpp",
        ("int nb66=-1;", "int nb66=-1, variant67=0;"),
        ("0,1,2,3,4,5,5,5", "0,5,5,2,0,0,0,0,5"),
        ("j<8;j++", "j<9;j++"),
        ("int k=pass%2?7-j:j;", "int k=pass%2?8-j:j; variant67=k; s.EnableDOF=k!=7;"),
        ("k==6?-.25f:k==7?", "k==1?-.25f:k==8?"),
        ("pass==6?3:12", "pass==6?4:20"),
        ("camera->SetPlayTime(3.f+.05f*i);",
         "int tick=pass==6?i/2*10+i%2:i; camera->SetPlayTime((tick<10?3.f:8.f)+.05f*(tick%10));"),
        ("drawResults |= DrawSceneDepthPrePass( mainContext, m_selectedOpaque",
         """if(variant67==5) mainDepthRT->ClearDSV(mainContext,true,camera.GetUseReversedZ()?0.f:1.f,false,0);
        else drawResults |= DrawSceneDepthPrePass( mainContext, m_selectedOpaque"""),
        ("m_skybox->IsEnabled( ), true, globalSettings, m_sortOpaque",
         "m_skybox->IsEnabled( ), variant67!=4 && variant67!=5, globalSettings, m_sortOpaque"),
        ("drawResults |= GetRenderDevice( ).GetMeshManager( ).Draw( drawContext, *renderSelection.MeshList, vaBlendMode::Opaque, drawFlags, sortSettings );",
         """if(variant67==5) drawFlags=vaRenderMeshDrawFlags::EnableDepthTest | vaRenderMeshDrawFlags::EnableDepthWrite | vaRenderMeshDrawFlags::DepthTestIncludesEqual;
        if(variant67!=6) drawResults |= GetRenderDevice( ).GetMeshManager( ).Draw( drawContext, *renderSelection.MeshList, vaBlendMode::Opaque, drawFlags, sortSettings );"""))


def build():
    prepare.instrument = instrument
    try:
        return prepare.build()
    finally:
        prepare.instrument = original
