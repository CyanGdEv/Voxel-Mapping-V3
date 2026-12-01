"""Run an authorised OS test without exposing premium data on public CI."""
import argparse,os,sys,tempfile,zipfile,io,shutil
from pathlib import Path
from tools.build_os_park import PARKS,run
from tools.os_export_crypto import encrypt,MAX_BYTES

def quiet_build(park,source,output):
    # Suppress native/library output at FD level as well as Python messages.
    # Public CI only emits controlled status; never include exceptions/URLs.
    sys.stdout.flush();sys.stderr.flush()
    stdout=os.dup(1);stderr=os.dup(2)
    try:
        with open(os.devnull,"wb") as null:
            os.dup2(null.fileno(),1);os.dup2(null.fileno(),2)
            try:
                return run(park,source,output,fetch_os=True)
            finally:
                sys.stdout.flush();sys.stderr.flush()
    finally:
        os.dup2(stdout,1);os.dup2(stderr,2);os.close(stdout);os.close(stderr)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--park",choices=PARKS,required=True)
    p.add_argument("--encrypted",type=Path,required=True)
    p.add_argument("--vegetation-evidence",type=Path,required=True)
    a=p.parse_args();os.umask(0o077)
    key=os.environ.get("OS_DATA_HUB_API_KEY","")
    password=os.environ.get("OS_WORLD_EXPORT_PASSPHRASE") or key
    if not key or len(password)<20:sys.exit("Missing OS secret or insufficient export passphrase.")
    if a.encrypted.exists():sys.exit("Encrypted destination already exists.")
    print("Starting bounded MasterMap acquisition, full reconstruction and native readback.",flush=True)
    with tempfile.TemporaryDirectory(prefix="voxel-os-",dir=os.environ.get("RUNNER_TEMP")) as tmp:
        root=Path(tmp)
        try:
            from voxel_mapper.park_vegetation import load
            profiles,source_receipt=load(a.vegetation_evidence,PARKS[a.park]["bounds_bng"])
            if source_receipt.get("park")!=a.park or source_receipt.get("multilevel_columns",0)<=0:raise ValueError("Required park vegetation evidence unavailable")
            del profiles
            source=root/"source";source.mkdir()
            target=source/"vegetation-evidence";target.mkdir()
            for name in ("report.json","vegetation-profiles.npz"):shutil.copyfile(a.vegetation_evidence/name,target/name)
            report=quiet_build(a.park,source,root/"output")
        except Exception as exc:
            allowed={"OS tile incomplete; preserve cache for review, no partial export","Incomplete merged OS inventory","OS paving polygon coverage mismatch","OS path material overwritten","Unexpected diagnostic-only geometry","No OS paving polygons","Required hybrid forest generation failed","Required park vegetation evidence unavailable","Vegetation source identity mismatch","Vegetation evidence grid mismatch","OS and LiDAR grids differ","Complete aligned bounded terrain required","EA source does not match exact native grid","Incomplete terrain; no synthetic terrain fallback","Conflicting shared feature revision","Native reference metadata not recognised","Native reference generation failed","Full native voxel readback differs","Native heightmap differs","Native archive roundtrip differs"}
            reason=str(exc)
            print("Build failed: "+(reason if reason in allowed else type(exc).__name__)+". No premium artifact uploaded.",flush=True)
            sys.exit(1)
        if report.get("archive_roundtrip_passed") is not True or report["paving_audit"]["missing_os_paving_cells"]!=0:
            sys.exit("Native or OS path verification failed.")
        if report.get("raw_vegetation_guide",{}).get("accepted_context_columns",0)<=0:
            sys.exit("No corroborated vertical vegetation guidance accepted; no fallback export.")
        world=root/"output"/(a.park+"-os.mcworld")
        receipt=root/"output/private-export-report.json"
        if world.stat().st_size+receipt.stat().st_size>MAX_BYTES-4096:sys.exit("Bundle exceeds export budget.")
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,"w",zipfile.ZIP_DEFLATED) as z:
            z.write(world,world.name);z.write(receipt,"private-export-report.json")
        a.encrypted.parent.mkdir(parents=True,exist_ok=True)
        with a.encrypted.open("xb") as f:f.write(encrypt(buffer.getvalue(),password))
    print("Full native verification and OS path coverage audit passed. Authenticated encrypted bundle created; temporary source and plaintext output removed.",flush=True)
if __name__=="__main__":main()
