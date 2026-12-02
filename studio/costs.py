"""Conservative Premium Plan estimator, not provider billing data.

All currency is integer GBP pence, excluding VAT. No OS paid acquisition is
enabled in v0.6. The guard is ready for explicitly authorised WFS pages only.
"""
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit,parse_qs

RATE=19
ALLOWANCE=100000
DEFAULT_CAP=2500
DEFAULT_BUFFER=5000
PRICE_SOURCE="https://osdatahub.os.uk/support/plans"
PRICE_CHECKED="2026-12-02"

def month():
    return datetime.now(ZoneInfo("Europe/London")).strftime("%Y-%m")

def init(c):
    c.execute("CREATE TABLE IF NOT EXISTS money_settings(name TEXT PRIMARY KEY,value INTEGER NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS money_baseline(month TEXT PRIMARY KEY,pence INTEGER NOT NULL,recorded TEXT NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS money_jobs(id TEXT PRIMARY KEY,cap INTEGER NOT NULL,reserved INTEGER NOT NULL DEFAULT 0)")
    c.execute("CREATE TABLE IF NOT EXISTS money_usage(month TEXT PRIMARY KEY,reserved INTEGER NOT NULL)")

def settings(c):
    return {"cap":DEFAULT_CAP,"buffer":DEFAULT_BUFFER,**dict(c.execute("SELECT name,value FROM money_settings"))}

def valid_pence(v,maximum):
    if type(v) is not int or not 0<=v<=maximum:
        raise ValueError("Enter a valid amount in whole pence.")
    return v

def save_settings(c,body):
    if not isinstance(body,dict) or set(body)!={"cap","buffer"}:raise ValueError("Provide generation cap and safety buffer.")
    cap=valid_pence(body["cap"],ALLOWANCE)
    buffer=valid_pence(body["buffer"],ALLOWANCE)
    c.executemany("INSERT INTO money_settings VALUES (?,?) ON CONFLICT(name) DO UPDATE SET value=excluded.value",[("cap",cap),("buffer",buffer)])

def sync(c,body):
    if not isinstance(body,dict) or body.get("month")!=month() or body.get("confirmed") is not True:
        raise ValueError("Confirm the current month's account-wide dashboard amount.")
    pence=valid_pence(body.get("pence"),100000000)
    c.execute("INSERT INTO money_baseline VALUES (?,?,?) ON CONFLICT(month) DO UPDATE SET pence=excluded.pence,recorded=excluded.recorded",
              (month(),pence,datetime.now(ZoneInfo("Europe/London")).isoformat()))

def state(c):
    m=month();s=settings(c)
    baseline=c.execute("SELECT pence,recorded FROM money_baseline WHERE month=?",(m,)).fetchone()
    reserved=c.execute("SELECT reserved FROM money_usage WHERE month=?",(m,)).fetchone()
    reserved=reserved[0] if reserved else 0
    # Intentionally conservative: dashboard may already include local reserves.
    # Never subtract unverified billed transactions or silently assume zero.
    used=baseline[0]+reserved if baseline else None
    return {"month":m,"baseline_pence":baseline[0] if baseline else None,
            "baseline_recorded":baseline[1] if baseline else None,"reserved_pence":reserved,
            "estimated_used_pence":used,"remaining_pence":max(0,ALLOWANCE-used) if used is not None else None,
            "safe_remaining_pence":max(0,ALLOWANCE-s["buffer"]-used) if used is not None else None,
            "allowance_pence":ALLOWANCE,"rate_pence":RATE,"price_source":PRICE_SOURCE,
            "price_checked":PRICE_CHECKED,"cap_pence":s["cap"],"buffer_pence":s["buffer"],
            "premium_enabled":False,"basis":"Manual account-wide amount plus all local premium reserves this month; may double count."}

def begin(c,job):
    c.execute("INSERT INTO money_jobs(id,cap) VALUES (?,?)",(job,settings(c)["cap"]))

def job_state(c,job):
    row=c.execute("SELECT cap,reserved FROM money_jobs WHERE id=?",(job,)).fetchone()
    return {"cap_pence":row[0],"reserved_pence":row[1]} if row else None

def classify(url,method="GET"):
    p=urlsplit(url)
    if p.hostname!="api.os.uk":return 0
    if p.scheme!="https" or p.port not in (None,443) or p.path!="/features/v1/wfs" or method!="GET":
        raise ValueError("Unpriced OS operation blocked.")
    q={k.lower():v for k,v in parse_qs(p.query).items()}
    op=q.get("request",[])
    if len(op)!=1:raise ValueError("Unknown OS operation blocked.")
    if op[0].lower() in ("getcapabilities","describefeaturetype"):return 0
    if op[0].lower()!="getfeature":raise ValueError("Unknown OS operation blocked.")
    count=q.get("count",[])
    if len(count)!=1 or not count[0].isdigit() or not 1<=int(count[0])<=100:
        raise ValueError("Unpriced feature page size blocked.")
    # Charge a worst-case premium reserve even if it fails or returns OpenData.
    return RATE

def can_reserve(c,job,pence):
    if not pence:return True
    info=state(c);row=job_state(c,job)
    return bool(row and info["safe_remaining_pence"] is not None and
                pence<=info["safe_remaining_pence"] and
                row["reserved_pence"]+pence<=min(row["cap_pence"],info["cap_pence"]))

def reserve(c,job,pence):
    if pence:
        c.execute("UPDATE money_jobs SET reserved=reserved+? WHERE id=?",(pence,job))
        c.execute("INSERT INTO money_usage VALUES (?,?) ON CONFLICT(month) DO UPDATE SET reserved=reserved+excluded.reserved",(month(),pence))

def estimate(c,body):
    if not isinstance(body,dict):raise ValueError("Invalid estimate.")
    mode=body.get("mode")
    s=state(c)
    if mode=="public":
        return {"mode":mode,"cost_pence":0,"payable_pence":0,"after_pence":s["remaining_pence"],"enabled":True,
                "basis":"Current public-source builder makes no OS premium feature requests."}
    if mode!="premium_wfs":raise ValueError("Unknown cost model.")
    # Four tiles, three WFS layers, up to 30 pages per layer in acquire_os.
    # This is a user-selected page-count scenario, not a feature density prediction.
    pages=body.get("pages")
    if type(pages) is not int or not 0<=pages<=360:raise ValueError("Enter 0–360 feature pages.")
    charge=pages*RATE
    left=s["remaining_pence"]
    return {"mode":mode,"pages":pages,"cost_pence":charge,"max_base_pence":360*RATE,
            "payable_pence":max(0,charge-left) if left is not None else None,
            "after_pence":max(0,left-charge) if left is not None else None,
            "within_money_limits":s["safe_remaining_pence"] is not None and charge<=min(s["cap_pence"],s["safe_remaining_pence"]),
            "enabled":False,"basis":"Scenario for base MasterMap WFS only; excludes NGD supplements, other products, VAT, and unknown cache/density. Not a full premium generation quote."}
