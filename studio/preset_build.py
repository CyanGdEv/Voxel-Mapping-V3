"""Studio-only preset wrapper; the standard public build is unchanged."""
import argparse
from pathlib import Path

def main():
    from tools.build_public_park import PARKS,run
    from studio.world_preview import optional_preview
    p=argparse.ArgumentParser()
    p.add_argument("--park",choices=PARKS,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    run(args.park,args.output,preview_callback=optional_preview)

if __name__=="__main__":
    main()
