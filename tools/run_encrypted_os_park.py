"""Run an authorised OS test without exposing premium data on public CI."""
import argparse,os,sys,tempfile,zipfile,io,shutil,time,threading
from pathlib import Path
from tools.build_os_park import PARKS,run
from tools.os_export_crypto import encrypt,MAX_BYTES

def quiet_build(park,source,output,**kwargs):
    # Suppress native/library output at FD level as well as Python messages.
    # Public CI only emits controlled status; never include exceptions/URLs.
    sys.stdout.flush();sys.stderr.flush()
    stdout=os.dup(1);stderr=os.dup(2)
    started=time.monotonic()
    allowed={'base_acquisition','base_acquisition_complete','supplement_acquisition','supplement_acquisition_complete','reconstruction','source_audit','native_reference','native_compose_encode','archive_roundtrip','full_voxel_readback','verified'}
    from voxel_mapper.ngd_park import ROLES
    sources={'os_mastermap','ea_dtm','ea_dsm','os_ngd','material_evidence','bathymetry','osm_guides','lidar_intensity','overture_surfaces','geograph_metadata','expanded_lidar'}|{'ngd_'+role for role in ROLES}
    allowed.update(name+suffix for name in sources for suffix in ('_start','_end'))
    allowed.update({'native_chunks_checkpoint','readback_chunks_checkpoint'})
    stop=threading.Event();lock=threading.Lock();active=set();last=['starting']
    def log(message):
        os.write(stdout,(message+' | elapsed '+str(int(time.monotonic()-started))+'s\n').encode('ascii'))
    def progress(stage):
        if stage not in allowed:raise ValueError('Unknown progress stage')
        with lock:
            if stage.endswith('_start'):active.add(stage[:-6])
            elif stage.endswith('_end'):active.discard(stage[:-4])
            last[0]=stage
            log('Stage: '+stage)
    def heartbeat():
        while not stop.wait(60):
            with lock:
                log('Heartbeat: last='+last[0]+' | active_sources='+(','.join(sorted(active)) or 'none'))
    thread=threading.Thread(target=heartbeat,daemon=True)
    try:
        with open(os.devnull,"wb") as null:
            os.dup2(null.fileno(),1);os.dup2(null.fileno(),2)
            thread.start()
            try:
                return run(park,source,output,progress=progress,**kwargs)
            finally:
                stop.set();thread.join()
                sys.stdout.flush();sys.stderr.flush()
    finally:
        os.dup2(stdout,1);os.dup2(stderr,2);os.close(stdout);os.close(stderr)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--park",choices=PARKS,required=True)
    p.add_argument("--encrypted",type=Path,required=True)
    p.add_argument("--vegetation-evidence",type=Path,required=False)
    p.add_argument("--source-cache-in",type=Path)
    p.add_argument("--source-cache-out",type=Path)
    p.add_argument("--cache-max-age-days",type=int,default=7)
    p.add_argument("--prior-world",type=Path)
    p.add_argument("--prior-report",type=Path)
    p.add_argument("--prior-encrypted-bundle",type=Path,help="Authenticated previous private export; authorised local/private builds only")
    p.add_argument("--public-elevation-cache",type=Path,help="Isolated cache of public EA DTM/DSM only")
    p.add_argument("--lidar-materials",action="store_true",help="Acquire raw public LiDAR intensity for material calibration")
    p.add_argument("--public-lidar-cache",type=Path,help="Isolated public EA intensity raster cache")
    p.add_argument("--reviewed-materials",type=Path,help="Reviewed BNG material polygons, private local builds only")
    p.add_argument("--registered-rgb",type=Path,help="Rights-cleared untinted native-grid RGB GeoTIFF")
    p.add_argument("--registered-rgb-receipt",type=Path,help="Reviewed RGB registration and source provenance")
    p.add_argument("--material-completion",action="store_true",help="Bounded same-polygon material completion and private QA preview")
    p.add_argument("--connected-materials",action="store_true",help="NGD-constrained network material continuation (replaces basic fill)")
    p.add_argument("--lidar-calibration",action="store_true",help="Experimental held-out mapped or reviewed LiDAR calibration for unresolved paving")
    p.add_argument("--explicit-material-areas",action="store_true",help="Restore hash-checked existing user material area corrections")
    p.add_argument("--extra-material-sources",action="store_true",help="Acquire optional Overture and Geograph evidence and use scoped mapped line seeds")
    p.add_argument("--expanded-lidar",action="store_true",help="Acquire published intensity and earlier raw national surveys as separate evidence")
    p.add_argument("--os-cache-dir",type=Path,help="Automatic encrypted per-park MasterMap and NGD cache in authorised storage")
    p.add_argument("--refresh-os-cache",action="store_true",help="Force fresh OS acquisition and replace eligible cache entries")
    p.add_argument("--authorised-cache-retention",action="store_true",help="Confirm local premium data retention is permitted by your licence")
    a=p.parse_args();os.umask(0o077)
    using_cache=bool(a.source_cache_in or a.source_cache_out or a.prior_world or a.prior_report or a.prior_encrypted_bundle)
    if using_cache and (not a.authorised_cache_retention or os.environ.get("GITHUB_ACTIONS")=="true"):
        p.error("Cache and prior-world reuse require authorised local/private storage; disabled on hosted Actions")
    if a.source_cache_in and a.source_cache_out:p.error("Do not renew snapshot age without fresh acquisition")
    from voxel_mapper.premium_os_cache import PremiumOSCache,authorised_environment
    if a.os_cache_dir and (not a.authorised_cache_retention or not authorised_environment()):p.error("Automatic OS cache requires authorised local or private self-hosted storage")
    if a.os_cache_dir and (a.source_cache_in or a.source_cache_out):p.error("Choose automatic OS cache or a complete source snapshot")
    if a.refresh_os_cache and not a.os_cache_dir:p.error("Refresh requires an OS cache directory")
    if bool(a.prior_world)!=bool(a.prior_report):p.error("Both prior world and receipt are required")
    if a.prior_encrypted_bundle and (a.prior_world or a.prior_report):p.error("Choose one prior world input")
    if a.source_cache_in and (a.public_elevation_cache or a.lidar_materials or a.expanded_lidar):p.error("Fresh acquisition required for new LiDAR material evidence")
    if a.public_lidar_cache and not a.lidar_materials:p.error("LiDAR cache requires --lidar-materials")
    if bool(a.registered_rgb)!=bool(a.registered_rgb_receipt):p.error("RGB and registration receipt must be supplied together")
    if (a.reviewed_materials or a.registered_rgb) and (not a.authorised_cache_retention or os.environ.get("GITHUB_ACTIONS")=="true"):p.error("Reviewed material inputs require authorised local storage")
    key=os.environ.get("OS_DATA_HUB_API_KEY","")
    password=os.environ.get("OS_WORLD_EXPORT_PASSPHRASE") or key
    if (not key and not (a.source_cache_in or a.os_cache_dir)) or len(password)<20:sys.exit("Missing OS secret or insufficient export passphrase.")
    cache_password=os.environ.get("OS_SOURCE_CACHE_PASSPHRASE") or os.environ.get("OS_WORLD_EXPORT_PASSPHRASE","")
    if a.os_cache_dir and len(cache_password)<20:p.error("Persistent cache needs a separate configured passphrase; never use the API key as cache password")
    if a.encrypted.exists():sys.exit("Encrypted destination already exists.")
    print("Starting source reuse or bounded acquisition, reconstruction and full native readback.",flush=True)
    with tempfile.TemporaryDirectory(prefix="voxel-os-",dir=os.environ.get("RUNNER_TEMP")) as tmp:
        root=Path(tmp)
        try:
            source=root/"source";source.mkdir()
            from voxel_mapper.park_source_cache import create,restore
            cached=None
            if a.source_cache_in:
                cached=restore(a.source_cache_in,source,password,a.park,PARKS[a.park]["bounds_bng"],max_age_days=a.cache_max_age_days)
            prior_world,prior_report=a.prior_world,a.prior_report
            if a.prior_encrypted_bundle:
                from tools.prior_export import unpack_prior
                prior_world,prior_report=unpack_prior(a.prior_encrypted_bundle,root/'prior',password,a.park)
            premium_cache=PremiumOSCache(a.os_cache_dir,a.park,PARKS[a.park]["bounds_bng"],cache_password,max_age_days=a.cache_max_age_days,refresh=a.refresh_os_cache) if a.os_cache_dir else None
            report=quiet_build(a.park,source,root/"output",fetch_os=not bool(cached),reuse_sources=bool(cached),source_cache_report=cached,prior_world=prior_world,prior_report=prior_report,public_elevation_cache=a.public_elevation_cache,lidar_materials=a.lidar_materials,public_lidar_cache=a.public_lidar_cache,reviewed_materials=a.reviewed_materials,registered_rgb=a.registered_rgb,registered_rgb_receipt=a.registered_rgb_receipt,material_completion=a.material_completion,extra_material_sources=a.extra_material_sources,expanded_lidar=a.expanded_lidar,connected_materials=a.connected_materials,lidar_calibration=a.lidar_calibration,explicit_material_areas=a.explicit_material_areas,premium_os_cache=premium_cache)
            for group,result in sorted(report.get("premium_os_cache",{}).items()):
                print("Premium cache "+group+": "+result["status"]+"; API requests "+str(result["requests"]),flush=True)
        except Exception as exc:
            allowed={"OS tile incomplete; preserve cache for review, no partial export","Incomplete merged OS inventory","OS paving polygon coverage mismatch","OS path material overwritten","Unexpected diagnostic-only geometry","No OS paving polygons","Required hybrid forest generation failed","Required park vegetation evidence unavailable","Vegetation source identity mismatch","Vegetation evidence grid mismatch","OS and LiDAR grids differ","Complete aligned bounded terrain required","EA source does not match exact native grid","Incomplete terrain; no synthetic terrain fallback","Conflicting shared feature revision","Native reference metadata not recognised","Native reference generation failed","Full native voxel readback differs","Native heightmap differs","Native archive roundtrip differs"}
            reason=str(exc)
            print("Build failed: "+(reason if reason in allowed else type(exc).__name__)+". No premium artifact uploaded.",flush=True)
            sys.exit(1)
        if report.get("archive_roundtrip_passed") is not True or report["paving_audit"]["missing_os_paving_cells"]!=0:
            sys.exit("Native or OS path verification failed.")
        if report.get("trees_enabled") is not False or not report.get("structures",{}).get("layer_columns"):
            sys.exit("Tree-free structural verification failed.")
        world=root/"output"/(a.park+"-os.mcworld")
        receipt=root/"output/private-export-report.json"
        if world.stat().st_size+receipt.stat().st_size>MAX_BYTES-4096:sys.exit("Bundle exceeds export budget.")
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,"w",zipfile.ZIP_DEFLATED) as z:
            z.write(world,world.name);z.write(receipt,"private-export-report.json")
            for name in ("construction-guides.npz","construction-guides.json","material-coverage.npz","material-preview.png"):
                path=root/"output"/name
                if path.exists():z.write(path,name)
        if a.source_cache_out:
            create(source,a.source_cache_out,password,a.park,PARKS[a.park]["bounds_bng"])
        a.encrypted.parent.mkdir(parents=True,exist_ok=True)
        with a.encrypted.open("xb") as f:f.write(encrypt(buffer.getvalue(),password))
    print("Full native verification and OS path coverage audit passed. Authenticated encrypted bundle created; temporary source and plaintext output removed.",flush=True)
if __name__=="__main__":main()
