"""Independent Phase 81A entry point."""
import argparse
from pathlib import Path


def main():
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=("build","capture","verify","evaluate","ablate","probe","detail"))
    p.add_argument("dataset",nargs="?",type=Path)
    args=p.parse_args()
    if args.action in ("capture","build"):
        import capture81
        getattr(capture81,args.action)()
    else:
        if args.dataset is None:
            p.error("Supply build/phase81a_<timestamp> from capture")
        if args.action in ("probe","detail"):
            from probe81 import profile
            profile(args.dataset,args.action=="detail")
        elif args.action=="ablate":
            from ablation81 import ablate
            ablate(args.dataset)
        else:
            import replay81
            getattr(replay81,args.action)(args.dataset)


if __name__=="__main__":
    main()
