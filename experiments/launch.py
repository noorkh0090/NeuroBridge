"""Interactive launcher for an explicitly selected application window."""
import argparse
from pathlib import Path
from importlib import import_module
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, default=Path("build/Release"))
    parser.add_argument("--depth", type=int, choices=(1, 2), default=1)
    parser.add_argument("--presentation", choices=("windowed", "borderless"), default="windowed")
    args = parser.parse_args()
    command = ["08_live_upscaling.py",
               "--capture-exe", str(args.build / "native_window_capture.exe"),
               "--presenter-exe", str(args.build / "native_window_present.exe"),
               "--select-window", "--continuous", "--queue-depth", str(args.depth)]
    if args.presentation == "borderless":
        command.append("--borderless")
    print(f"ESPCN x2 | depth {args.depth} | {args.presentation} | Ctrl+C to stop", flush=True)
    sys.argv = command
    return import_module("08_live_upscaling").main()


if __name__ == "__main__":
    sys.exit(main())
