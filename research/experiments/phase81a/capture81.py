"""Independent VALAR cache. Only the second, unmeasured replay reads GPU surfaces."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"phase80d"))
import build80d as valar
import suite80c as host

ROOT = host.ROOT
DEST = ROOT/"build/valar81a"
APP = DEST/"source"
ARMS = {"low": (1280, 2), "single": (1280, 2), "native": (1920, 0),
        "high": (1600, 2), "easu": (1280, 3)}
TRACKS = ("fit_slide", "fit_orbit", "validation_reverse", "test_static",
          "test_strafe", "test_turn", "test_forward", "test_cut")
COUNT = 64

# Each track has its own view. A cut inside the last track tests history invalidation.
RAILS = """
    auto& run=probe::session();
    float t=float(run.sample()%8);
    Vector3 up(kYUnitVector);
    switch(run.sample()/8){
    case 0: m_Camera.SetEyeAtUp(Vector3(-560,142,-90+6*t),Vector3(180,180,90),up); break;
    case 1: m_Camera.SetEyeAtUp(Vector3(280+3*t,230,35),Vector3(480+15*t,330,440),up); break;
    case 2: m_Camera.SetEyeAtUp(Vector3(890-15*t,170,-65),Vector3(-210,155,-80+6*t),up); break;
    case 3: m_Camera.SetEyeAtUp(Vector3(-880,185,-40),Vector3(400,215,-40),up); break;
    case 4: m_Camera.SetEyeAtUp(Vector3(-700,180,-70+2*t),Vector3(400,180,-70+2*t),up); break;
    case 5: m_Camera.SetEyeAtUp(Vector3(-230,260,85),Vector3(390,240,-260+86*t),up); break;
    case 6: m_Camera.SetEyeAtUp(Vector3(620-27*t,118,90),Vector3(-880,118,90),up); break;
    case 7:
        if(t<4) m_Camera.SetEyeAtUp(Vector3(-350,255,-65),Vector3(55,420,-330+10*t),up);
        else m_Camera.SetEyeAtUp(Vector3(740,190,25),Vector3(940,180,200+10*t),up);
        break;
    }
"""

TAPS = """
    auto& rec=probe::session();
    if(rec.recording()){
        rec.meta<<rec.sample()<<" "<<rec.frame<<" "<<rec.cut()<<" "<<viewport.TopLeftX<<" "
                <<viewport.TopLeftY<<" "<<float(PostEffects::Exposure);
        rec.matrix(&m_Camera.GetViewMatrix());
        rec.matrix(&m_Camera.GetProjMatrix());
        rec.matrix(&m_Camera.GetViewProjMatrix());
        rec.matrix(&m_Camera.GetReprojectionMatrix());
        rec.plane(gfxContext,g_SceneColorBuffer,DXGI_FORMAT_R11G11B10_FLOAT,4,w);
        rec.plane(gfxContext,g_LinearDepth[FrameIndex],DXGI_FORMAT_R16_UNORM,2,w);
        rec.plane(gfxContext,g_VelocityBuffer,DXGI_FORMAT_R32_UINT,4,w);
    }
    if(!rec.single){
        if(rec.cut()) TemporalEffects::ClearHistory(gfxContext);
        TemporalEffects::ResolveImage(gfxContext);
        if(rec.recording())
            rec.plane(gfxContext,g_SceneColorBuffer,DXGI_FORMAT_R11G11B10_FLOAT,4,w);
    }
"""


def extend(app):
    def change(rel, *pairs):
        p = app/rel
        data = p.read_bytes().decode("latin1")
        for old, new in pairs:
            if data.count(old) != 1:
                raise ValueError((rel, old))
            data = data.replace(old, new)
        p.write_bytes(data.encode("latin1"))

    change("Core/probe.hpp", ("tail=48", "tail=64"),
           ("    UINT total()", (HERE/"capture.inc").read_text()+"\n    UINT total()"),
           ("check(total()<=Max", "prepare81(d); check(total()<=Max"))
    change("ModelViewer/ModelViewer.cpp",
           ("""    float t=float(probe::session().pose());
    float x=-880.f+5.f*t;
    m_Camera.SetEyeAtUp(Vector3(x,185.f,-40.f+2*t),Vector3(400.f,215.f,-40.f),Vector3(kYUnitVector));""", RAILS),
           ("Graphics::GetFrameTime());", "1.f/60);"),
           ("TemporalEffects::ResolveImage(gfxContext);", TAPS))
    change("Core/Display.cpp",
           ("s.snapshot(Context,g_DisplayPlane[g_CurrentBuffer]);", """
        if(s.recording()){
            if(s.single) s.plane(Context,g_SceneColorBuffer,DXGI_FORMAT_R11G11B10_FLOAT,4,s.width);
            s.plane(Context,g_DisplayPlane[g_CurrentBuffer],DXGI_FORMAT_R10G10B10A2_UNORM,4,1920);
        }"""),
           ("// Close the final context to be executed before frame present.\n    Context.Finish();\n\n}\n\nvoid Display::Present",
            """auto& trace=probe::session();
    Context.Finish(trace.recording());
    if(trace.recording()) trace.store();

}

void Display::Present"""))


def build():
    valar.prepare(DEST)
    valar.prev.build(DEST, extend)


def planes(arm):
    w = ARMS[arm][0]
    h = w*9//16
    return [("pre", w, h, 4), ("z", w, h, 2), ("mv", w, h, 4),
            ("sdr" if arm=="single" else "taa", w, h, 4), ("display", 1920, 1080, 4)]


def size(arm):
    return sum((w*b+255)//256*256*h for _,w,h,b in planes(arm))


def capture():
    build()
    root = ROOT/"build"/datetime.now(timezone.utc).strftime("phase81a_%Y%m%dT%H%M%S.%fZ")
    root.mkdir()
    need = sum(size(a) for a in ARMS)*COUNT
    free = shutil.disk_usage(root).free
    print(root.name, "payload", need, "available", free, flush=True)
    if free < need + 5*1024**3:
        raise OSError("Insufficient local storage")
    owner = host.Owner()
    for i, (arm, (w, mode)) in enumerate(ARMS.items()):
        folder = root/arm
        folder.mkdir()
        case = next(host.cases("screen"))
        case.update(index=i, stage="temporal", mode=mode, width=w, tail=COUNT, arm=arm)
        try:
            with host.base.monitor72.monitor(owner,case) as check:
                d=case["display"]
                if not d or d["primary_wh"]!=[1920,1080] or d["refresh_hz"]!=60:
                    raise RuntimeError("Requires a 1080p60 desktop")
                host.run(folder, case, check, owner, exe=APP/host.EXE.relative_to(host.APP),
                         app=APP, extra={"NB_SINGLE":str(int(arm=="single"))})
            src=folder/"planes.bin"
            if src.stat().st_size!=size(arm)*COUNT:
                raise ValueError("Incomplete readback")
            with src.open("rb") as f:
                case.update(sha256=hashlib.file_digest(f, "sha256").hexdigest(), complete=True)
            print(arm, src.stat().st_size, flush=True)
        except BaseException as exc:
            case["error"]=repr(exc)
            raise
        finally:
            (folder/"raw.json").write_text(json.dumps(case,allow_nan=False))
    return root
