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
    return dict(preset=preset, height=h, scaler=scaler or ("native" if h==1080 else "fsr"),
                queue=queue or preset=="optimized", vrs=vrs or preset=="optimized")


def command(options, borderless=True, report=None, frames=96, lifecycle=False):
    queue = "[rendering]\nrendering_device/vsync/frame_queue_size=2\n" if options["queue"] else ""
    (GAME/"override.cfg").write_text(queue, encoding="utf-8")
    args = [str(ENGINE), "--path", str(GAME), "--rendering-driver", "d3d12",
            "--rendering-method", "forward_plus", "--disable-crash-handler"]
    if borderless:
        args += ["--resolution", "1920x1080", "--position", "0,0"]
    else:
        args += ["--resolution", "1600x900"]
    if report:
        args += ["--fixed-fps", "60", "--disable-vsync", "--audio-driver", "Dummy"]
    settings = dict(options, borderless=borderless, frames=frames, lifecycle=lifecycle,
                    report=Path(report).as_posix() if report else "")
    return args, dict(os.environ, NB_PLATFORMER=json.dumps(settings))


def main():
    p = argparse.ArgumentParser(description="Godot Platformer 3D / D3D12 Forward+ / GPU only")
    p.add_argument("preset", nargs="?", choices=[*PRESETS, "setup", "screen"])
    p.add_argument("--scaler", choices=["linear", "fsr", "fsr2"])
    p.add_argument("--queue", action="store_true", help="request two engine frames in flight")
    p.add_argument("--vrs", action="store_true", help="require peripheral shading attachment")
    p.add_argument("--windowed", action="store_true")
    p.add_argument("--measure", action="store_true")
    a = p.parse_args()
    if not a.preset:
        names = list(PRESETS)[:6]
        print("Platformer 3D | In-engine D3D12 | NPU unavailable | Esc to exit")
        for i, name in enumerate(names):
            print(i+1, name, str(PRESETS[name])+"p at 1080p output")
        value = input("Preset [3], Q to cancel: ").strip() or "3"
        if value.lower()=="q":
            return 0
        if value not in "123456" or len(value)!=1:
            p.error("Choose 1 through 6")
        a.preset = names[int(value)-1]
    stage()
    if a.preset=="setup":
        return 0
    if a.preset=="screen" or a.measure:
        from screen import screen
        screen(a)
        return 0
    args, env = command(config(a.preset,a.scaler,a.queue,a.vrs),not a.windowed)
    print("D3D12 / host presentation / Esc exits / neural enhancement unavailable", flush=True)
    return subprocess.call(args, env=env)


if __name__=="__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        sys.exit(130)
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(f"Platformer unavailable: {exc}")
