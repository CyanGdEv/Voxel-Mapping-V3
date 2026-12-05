"""Experimental, opt-in live acquisition for one private regional plan.

Runs only from explicitly authorised local CLI or desktop pilot, never CI.
One active region at a time; upstream internally parallelises acquisitions.
No assembled world is published by this entry point.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import tempfile
from unittest.mock import patch
from contextlib import contextmanager
from .regional_world import read_plan,region_meta,canonical,disk_check
from .regional_prepare import run_phase55,source_inventory,policy_identity,worker_limit
from .regional_budget import RegionalBudget,paid_endpoint,month
from .backend_http import guard
from .settings import load
from voxel_mapper.public_evidence import sha

@contextmanager
def isolated_credentials(key):
    import requests,subprocess
    old={k:os.environ.get(k) for k in ("OS_DATA_HUB_API_KEY","GEOGRAPH_API_KEY")}
    original_init=requests.Session.__init__;original_popen=subprocess.Popen
    def session_init(self,*a,**kw):
        original_init(self,*a,**kw);self.trust_env=False
    def popen(*a,**kw):
        env=dict(kw.get("env") or os.environ)
        for k in old:env.pop(k,None)
        kw["env"]=env
        return original_popen(*a,**kw)
    os.environ["OS_DATA_HUB_API_KEY"]=key
    os.environ.pop("GEOGRAPH_API_KEY",None)
    try:
        with patch.object(requests.Session,"__init__",session_init),patch.object(subprocess,"Popen",popen):yield
    finally:
        for k,v in old.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v

def reject_secret(folder,key):
    needle=key.encode("utf-8")
    for p in Path(folder).rglob("*"):
        if not p.is_file():continue
        with p.open("rb") as stream:
            tail=b""
            while chunk:=stream.read(1024*1024):
                if needle in tail+chunk:raise ValueError("Credential found in private source output; region withheld.")
                tail=(tail+chunk)[-(len(needle)-1):]

def ngd_complete(source,region):
    from voxel_mapper.ngd_park import load as load_ngd,ROLES
    _,r=load_ngd(source)
    if r.get("bounds_bng")!=region["context_bounds_bng"] or r.get("catalogue_status")!="available" or set(r.get("collections",{}))!=set(ROLES):
        raise ValueError("NGD catalogue or region registration incomplete.")
    # Unlisted roles remain explicit limitations; incomplete advertised roles
    # cannot be cached as successful acquisition.
    if any(v.get("status") not in ("complete","not_listed") for v in r["collections"].values()):
        raise ValueError("Advertised NGD source incomplete; no successful region cached.")
    if not any(v.get("status")=="complete" for v in r["collections"].values()):
        raise ValueError("No completed NGD source collection.")
    return {k:v["status"] for k,v in r["collections"].items()}

def verify_cache(target,region,packs,names,identity):
    if target.is_symlink():raise ValueError("Unexpected region cache symlink.")
    receipt=json.loads((target/"live-receipt.json").read_text())
    _,_,fingerprint=region_meta(region,packs,names)
    if receipt.get("identity")!=identity or receipt.get("packed")!=fingerprint or receipt.get("source_files")!=source_inventory(target/"source") or receipt.get("audit",{}).get("passed_upstream_inspection") is not True:
        raise ValueError("Regional cache identity or checksum differs.")
    if receipt.get("ngd")!=ngd_complete(target/"source",region):raise ValueError("Cached NGD status differs.")
    return receipt

def live_prepare(plan_path,root,packs,*,baseline_pence,ceiling_pence,job_cap_pence,buffer_pence,account_month,authorised=False,progress=lambda e:None,checkpoint=lambda:None,binding_path=None):
    if not authorised or os.environ.get("VOXEL_STUDIO_EXPERIMENTAL_LIVE")!="1" or os.environ.get("GITHUB_ACTIONS")=="true":
        raise ValueError("Experimental local acquisition requires explicit opt-in and authorised private use; disabled in CI.")
    if not isinstance(ceiling_pence,int) or isinstance(ceiling_pence,bool):raise ValueError("Confirm integer paid-attempt price ceiling.")
    checkpoint()
    plan=read_plan(plan_path);root,packs=map(lambda p:Path(p).resolve(),(root,packs))
    if root==packs or packs in root.parents:raise ValueError("Separate private regional pack directory required.")
    worker_limit(1)
    import keyring
    from tools.generate_surveyed_park import NAMES
    backend=keyring.get_keyring()
    if backend.priority<1 or not any(name in type(backend).__module__ for name in ("Windows","macOS","SecretService","kwallet")):
        raise ValueError("Native credential vault unavailable.")
    key=keyring.get_password("VoxelMapperStudio","os-data-hub")
    if not isinstance(key,str) or not 8<=len(key)<=500 or not key.isascii() or not key.isprintable():raise ValueError("Save valid OS credentials in the desktop vault.")
    # Job identity is stable across resume, private to the selected account key.
    # The key itself and its fingerprint are not written into any receipt.
    import hashlib,hmac
    identity=hmac.new(key.encode(),canonical({"plan":plan["plan_sha256"],"policy":policy_identity(),"packs":str(packs)}).encode(),hashlib.sha256).hexdigest()
    job="regional:"+identity
    if binding_path is not None:
        # Bind the same account, plan, policy and pack directory before any
        # paid request. A changed key cannot reset a recovered job budget.
        binding=Path(binding_path)
        if binding.exists():
            if binding.read_text(encoding="utf-8")!=job:raise ValueError("Recovered live account or policy differs.")
        else:
            with binding.open("x",encoding="utf-8") as out:out.write(job);out.flush();os.fsync(out.fileno())
    packs.mkdir(parents=True,exist_ok=True)
    # Serialize experimental live jobs across the same application root.
    # Other OS clients and standard app instances are outside this lock.
    lock=root/"regional-live.lock"
    try:fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    except FileExistsError:raise ValueError("Private regional acquisition staging is locked.") from None
    os.close(fd)
    try:
        budget=RegionalBudget(root/"cache",load(root),job,baseline_pence=baseline_pence,ceiling_pence=ceiling_pence,job_cap_pence=job_cap_pence,buffer_pence=buffer_pence,account_month=account_month)
        cache=root/"backend-cache"
        counts={"prepared":0,"cache_hits":0}
        with isolated_credentials(key),guard(budget,job,key,checkpoint=checkpoint,validate_paid=paid_endpoint) as transport:
            for region in plan["regions"]:
                checkpoint();transport.check();budget.check();disk_check(packs)
                rid=region["id"];target=packs/rid
                rid_identity=canonical({"job":job,"region":region})
                if target.exists():
                    verify_cache(target,region,packs,NAMES,rid_identity);counts["cache_hits"]+=1
                    progress({"stage":"cache_hit","region":rid,**counts,"total":plan["region_count"],"budget":budget.summary()});continue
                def region_checkpoint():checkpoint();transport.check();budget.check()
                with tempfile.TemporaryDirectory(prefix=rid+"-",dir=packs) as tmp:
                    stage=Path(tmp);source=stage/"source";out=stage/"build"
                    audit=run_phase55(region,source,out,live=True,cache=cache,checkpoint=region_checkpoint)
                    region_checkpoint()
                    ngd=ngd_complete(source,region)
                    inventory=source_inventory(source)
                    reject_secret(source,key);reject_secret(out/"packed",key)
                    checked=stage/rid;(out/"packed").rename(checked)
                    _,_,fingerprint=region_meta(region,stage,NAMES)
                    source.rename(checked/"source")
                    receipt={"schema":1,"identity":rid_identity,"region":region,"source_files":inventory,"packed":fingerprint,
                             "audit":audit,"ngd":ngd,"private_use_only":True,"budget":budget.summary()}
                    (checked/"live-receipt.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
                    if target.exists():raise ValueError("Region cache already exists.")
                    checked.rename(target)
                counts["prepared"]+=1
                progress({"stage":"prepared","region":rid,**counts,"total":plan["region_count"],"budget":budget.summary()})
        checkpoint()
        return {**counts,"regions":plan["region_count"],"budget":budget.summary(),"assembled":False}
    finally:lock.unlink(missing_ok=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan",type=Path);p.add_argument("app_root",type=Path);p.add_argument("private_packs",type=Path)
    p.add_argument("--authorised-private-use",action="store_true")
    p.add_argument("--account-month",required=True)
    p.add_argument("--account-baseline-pence",type=int,required=True)
    p.add_argument("--confirmed-ceiling-pence",type=int,required=True)
    p.add_argument("--generation-cap-pence",type=int,required=True)
    p.add_argument("--buffer-pence",type=int,default=5000)
    a=p.parse_args()
    if not a.authorised_private_use:p.error("Confirm account terms and private use, and close other app instances before running.")
    try:
        result=live_prepare(a.plan,a.app_root,a.private_packs,baseline_pence=a.account_baseline_pence,ceiling_pence=a.confirmed_ceiling_pence,
                            job_cap_pence=a.generation_cap_pence,buffer_pence=a.buffer_pence,account_month=a.account_month,
                            authorised=True,progress=lambda e:print(json.dumps(e),flush=True))
    except Exception:
        # Never surface provider URLs, credentials or detailed private data.
        p.exit(1,"Experimental regional acquisition stopped. Inspect local budget and verified region receipts; no world was published.\n")
    print(json.dumps(result,indent=2))
if __name__=="__main__":main()
