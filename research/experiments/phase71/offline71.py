"""Compile representative shader permutations with the installed SDK, without devices."""
from datetime import datetime, UTC
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from unittest.mock import patch

import suite71
import lighting
import native_tools

# Material node output macros normally generated from scene assets by vaRenderMaterial.
DEFINES="""#define VA_COMPILED_AS_SHADER_CODE 1
#define VA_DIRECTX 12
#define VA_DXC 1
#define VA_RM_ACCEPTSHADOWS 1
#define VA_RM_ALPHATEST_THRESHOLD 0.5
#define VA_RM_TEXTURE_DECLARATIONS Texture2D<float4> probeTexture : register(t0)
#define VA_RM_NODES_DECLARATIONS
#define VA_RM_INPUTS_DECLARATIONS float4 BaseColor; float4 Albedo; float4 Color; float4 Normal;
#define VA_RM_INPUTS_LOADING inputs.BaseColor=probeTexture.Load(int3(int2(vertex.Texcoord01.xy*256)&255,0)); inputs.Albedo=inputs.Color=inputs.BaseColor; inputs.Normal=float4(0,0,1,0);
#define VA_RM_HAS_INPUT_BaseColor 1
#define VA_RM_HAS_INPUT_Albedo 1
"""


def check(masks=False):
    kits=native_tools.roots()[2]
    sdk=native_tools.require()[-1]
    dxc=next(root/"bin"/sdk/"x64/dxc.exe" for root in kits if (root/"bin"/sdk/"x64/dxc.exe").is_file())
    source=Path(os.getenv("NB_INTEL","D:/Intel Projects"))/"VRS-DoF-master/VRS-DoF-master/Source"
    compiled=[]
    with tempfile.TemporaryDirectory() as tmp,patch.object(lighting.prepare,"SRC",Path(tmp)):
        root=Path(tmp)
        shaders=root/"Rendering/Shaders"
        shutil.copytree(source/"Rendering/Shaders",shaders)
        for f in lighting.FILES[:4]:
            (root/f).parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(source/f,root/f)
        lighting.instrument()
        if masks:
            # Offline consumer only. Separate descriptor space, no changes to the live root signature.
            lighting.prepare.patch(root/lighting.FILES[6],
                ("void evaluatePunctualLights(", """StructuredBuffer<uint> clusters71 : register(t0, space71);
cbuffer Selection71 : register(b0, space71) { uint ready71; float3 eye71; float3 forward71; };
uint eligible71(RenderMaterialInterpolants vertex) {
    float z=dot(vertex.WorldspacePos.xyz-eye71,forward71);
    uint2 tile=uint2(vertex.Position.xy)/60;
    if (!ready71 || !(z>=0.125 && z<32) || tile.x>=32 || tile.y>=18) return 0xffffffffu;
    uint slice=(asuint(z)>>23)-124;
    return clusters71[(slice*18+tile.y)*32+tile.x];
}
void evaluatePunctualLights("""),
                ("for( uint i = 0; i < g_Lighting.LightCountSpotAndPoint; i++ )",
                 "uint mask71=eligible71(vertex);\n    for( uint i = 0; i < g_Lighting.LightCountSpotAndPoint; i++ )"),
                ("LightParams light = getSpotLight( vertex, shading, i );",
                 "if((mask71 & (1u<<i))==0) continue;\n        LightParams light = getSpotLight( vertex, shading, i );"))
        for material in ("STANDARD","SPECGLOSS","BASIC"):
            for alpha in (0,1):
                file="vaMaterialBasic.hlsl" if material=="BASIC" else "vaMaterialFilament.hlsl"
                (shaders/"MagicMacrosMagicFile.h").write_text(
                    DEFINES+f'#define VA_FILAMENT_{material} 1\n#define VA_RM_ALPHATEST {alpha}\n')
                output=root/"check.dxil"
                subprocess.run([dxc,"-HV","2018","-T","ps_6_0","-E","PS_Forward","-O3","-Fo",output,
                                "-DVA_COMPILED_AS_SHADER_CODE=1","-DVA_DXC=1","-DVA_DIRECTX=12",
                                "-I",shaders,"-I",source,shaders/file],check=True)
                data=output.read_bytes()
                if data[:4]!=b"DXBC":
                    raise ValueError("Invalid DXIL container")
                compiled.append(dict(material=material,alpha_test=alpha,bytes=len(data),
                                     sha256=hashlib.sha256(data).hexdigest()))
    return dict(sdk=sdk,profile="ps_6_0",inputs="representative material macros",compiled=compiled,
                filament_mask_consumer=masks)


if __name__=="__main__":
    record={"diagnostics":check(), "consumer":check(True)}
    root=suite71.ROOT/datetime.now(UTC).strftime("results/phase71_%Y%m%dT%H%M%S.%fZ")
    root.mkdir()
    (root/"offline.json").write_text(json.dumps(record,indent=2)+"\n")
    print(root.name)
