"""Experimental local-only desktop assembly of previously prepared packs.

The initial desktop gate is the verified 4 km2 synthetic assembly envelope,
not a claim of real-world source accuracy. No provider access.
"""
import time
from pathlib import Path
from .jobs import atomic_json,Cancelled
from .regional_world import assemble,read_plan,disk_check
from .phase55 import publish_world
MAX_DESKTOP_AREA=4_000_000

def validate_plan(plan):
    if plan["area_m2"]>MAX_DESKTOP_AREA:
        raise ValueError("Experimental desktop assembly currently supports up to 4 km². Larger stress tests remain pending.")
    if plan["region_count"]<2 or plan["halo_m"]<16:
        raise ValueError("Choose a multi-region plan with at least one chunk of overlap.")
    return plan

def worker(root,job_dir,plan_file,packs,name,events,cancel,pause):
    root,job_dir=Path(root),Path(job_dir)
    started=time.monotonic();sequence=0
    request={"engine":"regional-offline","edition":"bedrock","export_format":"bedrock-mcworld","name":name}
    manifest={"id":job_dir.name,"name":name,"request":request,"status":"running","created":time.time()}
    def emit(kind,**data):
        nonlocal sequence
        sequence+=1
        event={"type":kind,"seq":sequence,"job":job_dir.name,"elapsed":round(time.monotonic()-started,2),**data}
        with (job_dir/"events.jsonl").open("a",encoding="utf-8") as log:log.write(__import__("json").dumps(event)+"\n")
        events.put(event)
    def checkpoint():
        paused=pause.is_set()
        if paused:emit("paused",stage="Paused at a safe regional boundary")
        while pause.is_set():
            if cancel.wait(.1):raise Cancelled()
        if cancel.is_set():raise Cancelled()
        if paused:emit("resumed",stage="Resuming regional assembly")
    job_dir.mkdir(parents=True,exist_ok=False)
    atomic_json(job_dir/"job.json",manifest)
    try:
        plan=validate_plan(read_plan(plan_file));checkpoint()
        private=root/"private-regional"/job_dir.name;private.mkdir(parents=True,mode=0o700,exist_ok=False)
        private.chmod(0o700)
        disk_check(private);disk_check(job_dir)
        snapshot=private/"plan.json";atomic_json(snapshot,plan)
        manifest["plan_sha256"]=plan["plan_sha256"];atomic_json(job_dir/"job.json",manifest)
        emit("stage",stage="Validating prepared regional packs (offline)")
        def progress(e):
            emit("stage",stage=f"Verified region {e['index']} of {e['total']} — {e['stage']}")
        artifact=private/"regional.mcworld"
        receipt=assemble(snapshot,packs,private/"assembly",artifact,name=name,checkpoint=checkpoint,progress=progress)
        checkpoint()
        path=publish_world(artifact,job_dir/"regional.mcworld",receipt)
        export={"path":str(path),"edition":"bedrock","target_version":"1.21.120","format":"bedrock-mcworld",
                "chunks_read_back":receipt["chunks"],"blocks_read_back":receipt["blocks"]}
        report={"issues":[],"voxel_records":receipt["blocks"],"limitations":[
            "Offline experimental regional assembly of existing packs, not fresh geographical acquisition.",
            "Exact overlap and native voxel readback passed; real-world source accuracy and in-game import are not certified.",
            "No construction preview was generated. No paid requests were made."]}
        atomic_json(job_dir/"quality-report.json",report);atomic_json(job_dir/"export-validation.json",receipt)
        manifest.update(status="completed",report=report,blocks=receipt["blocks"],export=export)
        atomic_json(job_dir/"job.json",manifest)
        emit("complete",stage="Regional native archive validated",report=report,path=str(job_dir),native_export=True,export=export)
    except Cancelled:
        manifest["status"]="cancelled";emit("cancelled",stage="Cancelled; private checkpoints retained")
    except Exception:
        manifest.update(status="failed",error="Regional assembly stopped. Check matching pack identities, overlap consistency and free disk space. Private staging retained.")
        emit("error",message=manifest["error"])
    finally:atomic_json(job_dir/"job.json",manifest)
