"""Resource-aware desktop preflight; estimates are not guarantees.

Keep the validated envelope separate from hardware limits. The synthetic
25 km² archive compressed to about 37 MB, which is NOT representative of
dense real-world block palettes, LiDAR inputs or temporary storage.
"""
import os
import shutil
from pathlib import Path
from .regional_prepare import available_memory

MIB=1024**2
GIB=1024**3
# Planning policy, deliberately not derived from unusually compressible
# synthetic worlds. Native export can exceed this estimate.
CHUNK_DISK_ESTIMATE=16*1024
SOURCE_BYTES_PER_CONTEXT_CELL=128
DISK_RESERVE=512*MIB
RAM_RESERVE=2*GIB
VALIDATED_OFFLINE_AREA=25_080_064
LIVE_PILOT_AREA=4_000_000

class ResourceError(ValueError):
    pass

def context_cells(plan):
    return sum((e-w)*(n-s) for w,s,e,n in (r["context_bounds_bng"] for r in plan["regions"]))

def requirements(plan,*,live=False):
    native=plan["chunks"]*CHUNK_DISK_ESTIMATE
    # Private native DB, archive and extracted verification copy.
    sources=context_cells(plan)*SOURCE_BYTES_PER_CONTEXT_CELL if live else 0
    # Reserve for the UI/OS, one raster pack, decode/encode and bounded batches.
    assembly_ram=RAM_RESERVE+512*MIB+plan["max_region_context_m2"]*128
    ram=max(5*GIB,assembly_ram) if live else assembly_ram
    return {"native_estimated_bytes":native,"source_estimated_bytes":sources,
            "staging_required_bytes":3*native+sources+DISK_RESERVE,
            "output_required_bytes":native+DISK_RESERVE,
            "available_ram_required_bytes":ram,
            "validated_area_m2":LIVE_PILOT_AREA if live else VALIDATED_OFFLINE_AREA}

def evaluate(plan,*,live=False,memory,staging_free,output_free,shared_volume):
    r=requirements(plan,live=live)
    issues=[]
    if plan["area_m2"]>r["validated_area_m2"]:issues.append("Outside the currently validated experimental area envelope.")
    if memory is None:issues.append("Available physical RAM could not be measured.")
    elif memory<r["available_ram_required_bytes"]:issues.append("Not enough available physical RAM for this plan.")
    need=r["staging_required_bytes"]+(r["output_required_bytes"] if shared_volume else 0)
    if staging_free<need:issues.append("Insufficient estimated free space on the staging volume.")
    if not shared_volume and output_free<r["output_required_bytes"]:issues.append("Insufficient estimated free space on the output volume.")
    return {**r,"available_ram_bytes":memory,"staging_free_bytes":staging_free,
            "output_free_bytes":output_free,"shared_volume":shared_volume,
            "shared_or_staging_required_bytes":need,"ready":not issues,"issues":issues,
            "estimated_not_guaranteed":True,"live":live}

def existing_parent(path):
    p=Path(path).resolve()
    while not p.exists():
        if p.parent==p:raise ResourceError("Storage volume unavailable.")
        p=p.parent
    return p

def inspect_resources(plan,staging,output,*,live=False):
    a,b=existing_parent(staging),existing_parent(output)
    same=a.anchor.casefold()==b.anchor.casefold() if os.name=="nt" else a.stat().st_dev==b.stat().st_dev
    return evaluate(plan,live=live,memory=available_memory(),staging_free=shutil.disk_usage(a).free,
                    output_free=shutil.disk_usage(b).free,shared_volume=same)

def require_resources(plan,staging,output,*,live=False):
    report=inspect_resources(plan,staging,output,live=live)
    if not report["ready"]:raise ResourceError(" ".join(report["issues"]))
    return report

def describe(report):
    return (f"Estimated free-space requirement: staging {report['staging_required_bytes']/GIB:.2f} GiB, "
            f"output {report['output_required_bytes']/GIB:.2f} GiB"
            + (f" (shared volume {report['shared_or_staging_required_bytes']/GIB:.2f} GiB total)." if report["shared_volume"] else ".")
            + f" Available RAM target {report['available_ram_required_bytes']/GIB:.2f} GiB. "
            "Actual source and world sizes may exceed these planning estimates.")
