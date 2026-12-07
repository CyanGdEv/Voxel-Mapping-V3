"""Local, conservative regional acquisition approval. No network operations."""
import os
from datetime import datetime,timezone
from .regional_budget import ALLOWANCE,PROVIDER,month
from .acquisition import Acquisition

LIVE_MAX_AREA=4_000_000

def live_enabled():
    return os.environ.get("VOXEL_STUDIO_EXPERIMENTAL_LIVE")=="1" and os.environ.get("GITHUB_ACTIONS")!="true"

def approve(root,plan,settings,*,baseline_pence,ceiling_pence,job_cap_pence,buffer_pence,account_month,authorised):
    if not live_enabled() or authorised is not True:
        raise ValueError("Experimental live acquisition requires local opt-in and explicit private-use approval.")
    if not 2<=plan["region_count"] or plan["halo_m"]<16 or plan["area_m2"]>LIVE_MAX_AREA:
        raise ValueError("Live pilot requires multiple overlapping regions and at most 4 km².")
    if account_month!=month():raise ValueError("Confirm current UTC-month provider usage.")
    amounts=(baseline_pence,ceiling_pence,job_cap_pence,buffer_pence)
    if any(type(x) is not int for x in amounts) or not (0<=baseline_pence<=ALLOWANCE and 1<=ceiling_pence<=job_cap_pence<=ALLOWANCE and 0<=buffer_pence<=ALLOWANCE):
        raise ValueError("Confirm valid integer-pence spending limits and price ceiling.")
    for key in ("generation","daily","monthly"):
        if type(settings.get(key)) is not int or not 1<=settings[key]<=1_000_000:
            raise ValueError("Existing request limits must be positive; no limits were raised.")
    a=Acquisition(root,settings)
    now=datetime.now(timezone.utc).isoformat()
    with a.connection() as db:
        daily=db.execute("SELECT count(*) FROM requests WHERE substr(stamp,1,10)=?",(now[:10],)).fetchone()[0]
        monthly=db.execute("SELECT count(*) FROM requests WHERE substr(stamp,1,7)=?",(account_month,)).fetchone()[0]
        paid=db.execute("SELECT count(*) FROM requests WHERE provider=? AND substr(stamp,1,7)=?",(PROVIDER,account_month)).fetchone()[0]
    safe=max(0,ALLOWANCE-baseline_pence-paid*ceiling_pence-buffer_pence)
    attempts=min(settings["generation"],max(0,settings["daily"]-daily),max(0,settings["monthly"]-monthly))
    if job_cap_pence>safe or attempts<1:raise ValueError("Approved job cap exceeds conservatively remaining allowance, or local request budget is exhausted.")
    return {"baseline_pence":baseline_pence,"ceiling_pence":ceiling_pence,"job_cap_pence":job_cap_pence,
            "buffer_pence":buffer_pence,"account_month":account_month,"authorised":True,
            "local_attempts_remaining_upper_bound":attempts,
            "paid_attempts_upper_bound":min(attempts,job_cap_pence//ceiling_pence),
            "safe_remaining_before_job_pence":safe,"estimated_not_actual_billing":True}

APPROVAL_KEYS=("baseline_pence","ceiling_pence","job_cap_pence","buffer_pence","account_month","authorised")
