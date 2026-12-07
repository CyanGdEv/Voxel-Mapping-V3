"""Private desktop recovery descriptors and process leases.

No credentials, new budget approvals or automatic stale-lock removal.
A persistent lease file uses an OS lock released when its process exits.
"""
import json
from pathlib import Path
from contextlib import contextmanager
import os
from .regional_world import read_plan
from .regional_approval import APPROVAL_KEYS

@contextmanager
def job_lease(private):
    path=Path(private)/"desktop.lease"
    with path.open("a+b") as stream:
        if path.stat().st_size==0:stream.write(b"\0");stream.flush()
        stream.seek(0)
        try:
            if os.name=="nt":
                import msvcrt
                msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:raise ValueError("Another process owns this regional job.") from exc
        try:yield
        finally:
            stream.seek(0)
            if os.name=="nt":msvcrt.locking(stream.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(stream.fileno(),fcntl.LOCK_UN)

def descriptor(root,job_dir):
    root,job_dir=Path(root).resolve(),Path(job_dir).resolve()
    private=(root/"private-regional"/job_dir.name).resolve()
    if private.parent!=(root/"private-regional").resolve():raise ValueError("Invalid private recovery directory.")
    m=json.loads((job_dir/"job.json").read_text(encoding="utf-8"))
    d=json.loads((private/"recovery.json").read_text(encoding="utf-8"))
    plan=read_plan(private/"plan.json")
    if (d.get("schema")!=1 or d.get("job")!=job_dir.name or m.get("id")!=job_dir.name or
        d.get("plan_sha256")!=plan["plan_sha256"] or m.get("plan_sha256")!=plan["plan_sha256"] or
        m.get("name")!=d.get("name") or m.get("request",{}).get("engine")!=d.get("engine") or
        d.get("engine") not in ("regional-live","regional-offline") or m.get("status") not in ("running","interrupted","failed","cancelled")):
        raise ValueError("Recovery identity or status differs.")
    if (job_dir/"regional.mcworld").exists():raise ValueError("World already published; inspect existing files instead.")
    if (private/"assembly/assembly.lock").exists():raise ValueError("Stale assembly lock requires manual review; no automatic lock deletion.")
    if (private/"regional.mcworld").exists() or (private/"regional.json").exists() or (private/"regional.mcworld.partial").exists():
        raise ValueError("Existing private archive requires manual review before recovery.")
    if d["engine"]=="regional-live":
        approval=d.get("approval")
        if not isinstance(approval,dict) or set(approval)!=set(APPROVAL_KEYS):raise ValueError("Original approval unavailable.")
        if (root/"regional-live.lock").exists():raise ValueError("Live acquisition lock requires manual review.")
        if Path(d["packs"]).resolve()!=(private/"packs").resolve():raise ValueError("Live pack location differs.")
        if (private/"packs").exists() and not (private/"live-binding.txt").is_file():raise ValueError("Original live account binding missing.")
    elif d.get("approval") is not None:raise ValueError("Offline recovery cannot approve paid acquisition.")
    packs=Path(d["packs"])
    if not packs.is_absolute() or (d["engine"]=="regional-offline" and not packs.is_dir()):
        raise ValueError("Original prepared packs unavailable.")
    return private,d,plan,m

def recoverable(root,job_dir):
    try:descriptor(root,job_dir);return True
    except (OSError,ValueError,KeyError,TypeError):return False
