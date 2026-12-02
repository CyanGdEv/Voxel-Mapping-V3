"""Experimental local-only premium preset wrapper. No paid calls in CI."""
import argparse
import json
import os
import threading
from pathlib import Path
from studio import costs,credentials

def run(park,root):
    if not costs.enabled():raise ValueError("Premium mode disabled.")
    from tools.build_os_park import run as build
    from tools.build_public_park import PARKS
    from studio.world_preview import optional_preview
    if park not in PARKS:raise ValueError("Unsupported premium preset.")
    key=credentials.get_key()
    if not key:raise ValueError("Saved OS credential required.")
    root.mkdir(parents=True,exist_ok=False,mode=0o700)
    os.environ["OS_DATA_HUB_API_KEY"]=key
    # Avoid inherited third-party proxy/auth configuration for credentialed calls.
    import requests
    original_init=requests.Session.__init__
    def local_init(self,*a,**kw):
        original_init(self,*a,**kw)
        self.trust_env=False
    requests.Session.__init__=local_init
    lock=threading.Lock()
    def stage(name):
        with lock:
            tmp=root/"stage.tmp"
            tmp.write_text(json.dumps({"stage":str(name)[:120]}),encoding="utf-8")
            tmp.replace(root/"stage.json")
    try:
        result=build(park,root/"source",root/"world",True,progress=stage,
                     preview_callback=lambda packed:optional_preview(packed,root))
        native=json.loads((root/"world"/(park+"-os.json")).read_text())
        if result["output_sha256"]!=native["output_sha256"] or result["chunks"]!=native["chunks"]:
            raise ValueError("Premium export report identity mismatch.")
        summary={"park":park,"output_sha256":result["output_sha256"],"chunks":result["chunks"],
                 "full_volume_voxels_checked":native["full_volume_voxels_checked"],
                 "archive_roundtrip_passed":result["archive_roundtrip_passed"],
                 "limitations":result["limitations"],"private_use_only":True}
        (root/"summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    finally:
        os.environ.pop("OS_DATA_HUB_API_KEY",None)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--park",required=True)
    p.add_argument("--output",required=True,type=Path)
    args=p.parse_args()
    run(args.park,args.output)
