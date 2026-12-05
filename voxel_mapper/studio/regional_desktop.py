"""Experimental desktop assembly and separately gated live acquisition.

The prepared-pack envelope is based on synthetic 25 km2 assembly tests.
The opt-in live pilot remains limited to 4 km2, not certified real-source parity.
"""
import time
from pathlib import Path
from .jobs import atomic_json,Cancelled
from .regional_world import assemble,read_plan,disk_check
from .phase55 import publish_world
from .regional_resources import VALIDATED_OFFLINE_AREA,require_resources,ResourceError,describe
MAX_DESKTOP_AREA=VALIDATED_OFFLINE_AREA

def validate_plan(plan):
    if plan["area_m2"]>MAX_DESKTOP_AREA:
        raise ValueError("Experimental prepared-pack assembly currently supports up to 25.08 km². Larger stress tests remain pending.")
    if plan["region_count"]<2 or plan["halo_m"]<16:
        raise ValueError("Choose a multi-region plan with at least one chunk of overlap.")
    return plan

def worker(root,job_dir,plan_file,packs,name,events,cancel,pause,approval=None,recovery=False):
    import threading,json
    from .regional_recovery import descriptor,job_lease
    from .regional_approval import approve,APPROVAL_KEYS
    from .settings import load
    from .large_world import partition
    from .regional_live import live_prepare
    from .acquisition import BudgetExceeded
    live=approval is not None
    main_thread=threading.get_ident()
    root,job_dir=Path(root),Path(job_dir)
    started=time.monotonic();sequence=0
    request={"engine":"regional-live" if live else "regional-offline","edition":"bedrock","export_format":"bedrock-mcworld","name":name}
    manifest={"id":job_dir.name,"name":name,"request":request,"status":"running","created":time.time()}
    def emit(kind,**data):
        nonlocal sequence
        sequence+=1
        event={"type":kind,"seq":sequence,"job":job_dir.name,"elapsed":round(time.monotonic()-started,2),**data}
        with (job_dir/"events.jsonl").open("a",encoding="utf-8") as log:log.write(__import__("json").dumps(event)+"\n")
        events.put(event)
    def checkpoint():
        paused=pause.is_set()
        if paused and threading.get_ident()==main_thread:emit("paused",stage="Paused at a safe regional boundary")
        while pause.is_set():
            if cancel.wait(.1):raise Cancelled()
        if cancel.is_set():raise Cancelled()
        if paused and threading.get_ident()==main_thread:emit("resumed",stage="Resuming regional assembly")
    lease=None;lease_acquired=False;owns_manifest=False;preview=None;preview_error=False
    try:
        if recovery:
            private,d,plan,old=descriptor(root,job_dir)
            lease=job_lease(private);lease.__enter__();lease_acquired=True
            private,d,plan,old=descriptor(root,job_dir)
            name=d["name"];packs=d["packs"];approval=d["approval"];live=approval is not None
            request=old["request"];manifest={**old,"status":"running","regional_preview_complete":False,"recovery_count":old.get("recovery_count",0)+1}
            manifest.pop("error",None)
            owns_manifest=True
            # A new preview is reconstructed from native readback; never append
            # duplicate or uncommitted tiles from the previous attempt.
            for file in ("preview.json","placements.bin"):(job_dir/file).unlink(missing_ok=True)
            atomic_json(job_dir/"job.json",manifest)
        else:
            job_dir.mkdir(parents=True,exist_ok=False)
            owns_manifest=True
            atomic_json(job_dir/"job.json",manifest)
        if recovery:emit("stage",stage="Recovering original regional checkpoints")
        if recovery:pass
        elif live:
            plan=partition(plan_file["bounds_bng"],plan_file["core_side_m"],plan_file["halo_m"])
            if plan!=plan_file:raise ValueError("Regional plan identity changed.")
        else:plan=read_plan(plan_file)
        plan=validate_plan(plan);checkpoint()
        if not recovery:
            private=root/"private-regional"/job_dir.name;private.mkdir(parents=True,mode=0o700,exist_ok=False)
            private.chmod(0o700)
            lease=job_lease(private);lease.__enter__();lease_acquired=True
            packs=private/"packs" if live else Path(packs).resolve()
            atomic_json(private/"plan.json",plan)
            atomic_json(private/"recovery.json",{"schema":1,"job":job_dir.name,"engine":request["engine"],"name":name,
                "plan_sha256":plan["plan_sha256"],"packs":str(packs.resolve()),
                "approval":{k:approval[k] for k in APPROVAL_KEYS} if live else None})
        disk_check(private);disk_check(job_dir)
        snapshot=private/"plan.json"
        manifest["plan_sha256"]=plan["plan_sha256"];atomic_json(job_dir/"job.json",manifest)
        resources=require_resources(plan,private,job_dir,live=live)
        atomic_json(private/"resource-preflight.json",resources)
        emit("resources",stage="Checking local generation resources",resources=resources)
        if live:
            approved=approve(root/"cache",plan,load(root),**{k:approval[k] for k in APPROVAL_KEYS})
            if approved["paid_attempts_upper_bound"]<1:raise BudgetExceeded("No approved paid attempts remain.")
            atomic_json(private/"approval.json",approved)
            packs=private/"packs"
            emit("stage",stage="Acquiring regional source data under approved local spending cap")
            def acquired(e):
                checkpoint()
                budget=e["budget"]
                emit("regional_budget",stage=f"Prepared {e['prepared']+e['cache_hits']} of {e['total']} regions",budget=budget)
            acquisition=live_prepare(snapshot,root,packs,**{k:approved[k] for k in APPROVAL_KEYS},progress=acquired,checkpoint=checkpoint,binding_path=private/"live-binding.txt")
            atomic_json(private/"acquisition-summary.json",acquisition)
            emit("regional_budget",stage="Source acquisition complete; validating overlaps",budget=acquisition["budget"])
            resources=require_resources(plan,private,job_dir,live=False)
            atomic_json(private/"resource-before-assembly.json",resources)
        else:emit("stage",stage="Validating prepared regional packs (offline)")
        from .regional_preview import RegionalOverview
        from tools.generate_surveyed_park import NAMES
        def disable_preview():
            nonlocal preview,preview_error
            if preview:
                try:preview.close()
                except OSError:pass
            preview=None;preview_error=True
            emit("preview_warning",message="Regional overview unavailable; export verification continues.")
        try:
            legend=[{"id":i+1,"kind":n,"name":n,"priority":0,"confidence":"see backend provenance"} for i,n in enumerate(NAMES)]
            preview=RegionalOverview(job_dir,legend,(plan["height_m"],plan["width_m"]))
            emit("palette",**preview.info)
        except Exception:disable_preview()
        total_blocks=0;total_chunks=0
        def verified(x,z,v,start):
            nonlocal total_blocks,total_chunks
            total_chunks+=1
            # The count is from the verified native input, never estimated.
            import numpy as np
            total_blocks+=int(np.count_nonzero(v))
            if preview is not None:
                try:preview.write_native(x,z,v,start)
                except Exception:disable_preview()
        def progress(e):
            if preview is not None:
                try:preview.commit_region()
                except Exception:disable_preview()
            emit("blocks",records=total_blocks,preview_records=preview.count if preview else 0,
                 chunks_touched=total_chunks,features=None,rate=round(total_blocks/max(.001,time.monotonic()-started)))
            emit("stage",stage=f"Verified region {e['index']} of {e['total']} — {e['stage']}")
        artifact=private/"regional.mcworld"
        receipt=assemble(snapshot,packs,private/"assembly",artifact,name=name,checkpoint=checkpoint,progress=progress,on_verified_chunk=verified)
        checkpoint()
        if preview is not None:
            try:preview.close()
            except Exception:disable_preview()
        path=publish_world(artifact,job_dir/"regional.mcworld",receipt)
        export={"path":str(path),"edition":"bedrock","target_version":"1.21.120","format":"bedrock-mcworld",
                "chunks_read_back":receipt["chunks"],"blocks_read_back":receipt["blocks"]}
        report={"issues":[],"voxel_records":receipt["blocks"],"limitations":[
            ("Experimental automatic regional acquisition; local estimates are not verified provider billing." if live else "Offline experimental regional assembly of existing packs, not fresh geographical acquisition."),
            "Exact overlap and native voxel readback passed; real-world source accuracy and in-game import are not certified.",
            ("Inspect private acquisition receipts for local spending reservations." if live else "No paid requests were made."),
            ("Construction overview shows representative verified surface samples, not full block geometry." if preview and preview.count else "Construction overview unavailable.")],
            "preview_records":preview.count if preview else 0}
        if live:report["regional_budget"]=acquisition["budget"]
        atomic_json(job_dir/"quality-report.json",report);atomic_json(job_dir/"export-validation.json",receipt)
        manifest.update(status="completed",report=report,blocks=receipt["blocks"],export=export,regional_preview_complete=bool(preview and preview.count and not preview_error))
        atomic_json(job_dir/"job.json",manifest)
        emit("complete",stage="Regional native archive validated",report=report,path=str(job_dir),native_export=True,export=export)
    except Cancelled:
        manifest["status"]="cancelled";emit("cancelled",stage="Cancelled; private checkpoints retained")
    except ResourceError as exc:
        manifest.update(status="failed",error=str(exc))
        emit("error",message=manifest["error"])
    except BudgetExceeded:
        manifest.update(status="failed",error="Approved local request or monetary budget reached. No world published; private checkpoints retained.")
        emit("error",message=manifest["error"])
    except Exception:
        if not owns_manifest:
            events.put({"type":"error","job":job_dir.name,"message":"Recovery unavailable or owned by another process. Original checkpoint unchanged."});return
        manifest.update(status="failed",error=("Regional acquisition or assembly stopped. Check source permissions, budget, completeness, overlap and disk space. Private staging retained." if live else "Regional assembly stopped. Check matching pack identities, overlap consistency and free disk space. Private staging retained."))
        emit("error",message=manifest["error"])
    finally:
        try:
            if preview is not None:preview.close()
            if owns_manifest:atomic_json(job_dir/"job.json",manifest)
        finally:
            if lease_acquired:lease.__exit__(None,None,None)
