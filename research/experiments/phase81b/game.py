"""Isolated Godot host adapter. Leave the source snapshot and other launchers alone."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from prepare81b import CACHE, ENGINE, HERE, PROJECT, prepare

GAME = CACHE/"game"
PRESETS = {"native": 1080, "optimized": 1080, "quality": 900, "balanced": 720,
           "adaptive": 900, "864": 864, "original": 1080}


def stage():
    prepare()
    (CACHE/"_sc_").touch()
    if not GAME.exists():
        shutil.copytree(PROJECT, GAME)
    shutil.copyfile(HERE/"integration.gd", GAME/"integration.gd")
    # Never edit the pinned sources. Only these two generated config files vary.
    (GAME/"project.godot").write_bytes((PROJECT/"project.godot").read_bytes() +
        b'\n[autoload]\nNeuroBridge="*res://integration.gd"\n')
    if not (GAME/".imported81").exists():
        result = subprocess.run([ENGINE, "--headless", "--path", GAME, "--import"],
                                capture_output=True, timeout=120)
        log = result.stdout+result.stderr
        (CACHE/"import.log").write_bytes(log)
        # Dummy renderer cannot read editor texture previews. No other errors allowed.
        diagnostic = (b'ERROR: Parameter "t" is null.\n'
                      b'   at: texture_2d_get (servers/rendering/dummy/storage/texture_storage.h:107)')
        if result.returncode or b"ERROR:" in log.replace(b"\r\n",b"\n").replace(diagnostic,b""):
            raise RuntimeError(f"Godot import failed. Inspect {CACHE/'import.log'}")
        (GAME/".imported81").touch()


def config(preset, scaler=None, queue=False, vrs=False):
    h = PRESETS[preset]
    if h == 1080 and scaler:
        raise ValueError("Choose a sub-native preset for reconstruction")
    if preset == "original" and (vrs or queue):
        raise ValueError("Original reference uses the stock rendering policy")
    default = "native" if h==1080 else ("fsr" if preset=="adaptive" else "linear")
    return dict(preset=preset, height=h, scaler=scaler or default,
                queue=queue or preset=="optimized", vrs=vrs or preset=="optimized")


def command(options, borderless=True, report=None, frames=96, lifecycle=False, immediate=False):
    queue = "[rendering]\nrendering_device/vsync/frame_queue_size=2\n" if options["queue"] else ""
    (GAME/"override.cfg").write_text(queue, encoding="utf-8")
    args = [str(ENGINE), "--path", str(GAME), "--rendering-driver", "d3d12",
            "--rendering-method", "forward_plus", "--disable-crash-handler"]
    if borderless:
        args += ["--resolution", "1920x1080", "--position", "0,0"]
    else:
        args += ["--resolution", "1600x900"]
    if report or immediate:
        args += ["--disable-vsync"]
    if report:
        args += ["--fixed-fps", "60", "--audio-driver", "Dummy"]
    settings = dict(options, borderless=borderless, frames=frames, lifecycle=lifecycle,
                    report=Path(report).as_posix() if report else "")
    return args, dict(os.environ, NB_PLATFORMER=json.dumps(settings))


def main():
    p = argparse.ArgumentParser(description="Godot Platformer 3D / D3D12 Forward+ / GPU only")
    p.add_argument("preset", nargs="?", choices=[*PRESETS, "setup", "screen", "confirm", "lifecycle"])
    p.add_argument("--scaler", choices=["linear", "fsr", "fsr2"])
    p.add_argument("--queue", action="store_true", help="request two engine frames in flight")
    p.add_argument("--vrs", action="store_true", help="diagnostic attachment only, requires --measure")
    p.add_argument("--immediate", action="store_true", help="request unsynchronized play, may tear")
    p.add_argument("--windowed", action="store_true")
    p.add_argument("--measure", action="store_true")
    a = p.parse_args()
    if not a.preset:
        names = ["native","quality","balanced","adaptive","864"]
        print("Platformer 3D | In-engine D3D12 | NPU unavailable | Esc to exit")
        for i, name in enumerate(names):
            scale = "720-900" if name=="adaptive" else str(PRESETS[name])
            print(i+1, name, scale+"p at 1080p output")
        value = input("Preset [2], Q to cancel: ").strip() or "2"
        if value.lower()=="q":
            return 0
        if value not in "12345" or len(value)!=1:
            p.error("Choose 1 through 5")
        a.preset = names[int(value)-1]
    if (a.vrs or a.preset=="optimized") and not a.measure:
        p.error("VRS is attachment-only on this Godot D3D12 build. Use --measure for diagnostics.")
    if a.preset not in PRESETS and any((a.scaler,a.queue,a.vrs,a.measure,a.windowed,a.immediate)):
        p.error("Use a named gameplay preset with these modifiers")
    if a.preset in PRESETS:
        opts = config(a.preset,a.scaler,a.queue,a.vrs)
    stage()
    if a.preset=="setup":
        return 0
    if a.preset=="lifecycle":
        args,env = command(config("adaptive"),False,lifecycle=True)
        test = subprocess.run(args,env=env,capture_output=True,timeout=45)
        print(test.stdout.decode(errors="replace"))
        if test.returncode or b"ERROR:" in test.stderr or test.stdout.count(b"Platformer 3D |")<3:
            raise RuntimeError(f"Lifecycle check failed {test.returncode} {test.stderr[-400:]!r}")
        return 0
    if a.preset in ("screen","confirm") or a.measure:
        from screen import screen
        screen(a)
        return 0
    args, env = command(opts,not a.windowed,immediate=a.immediate)
    print("D3D12 / host presentation / Esc exits / neural enhancement unavailable", flush=True)
    return subprocess.call(args, env=env)


if __name__=="__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        sys.exit(130)
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(f"Platformer unavailable: {exc}")
