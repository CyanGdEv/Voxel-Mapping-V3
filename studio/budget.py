"""Persistent, process-safe HTTP attempt ledger for Studio-controlled calls.

Only instrumented generation workers and OS connection tests are counted.
Browser tiles, address lookup, manual datum setup and other apps are excluded.
No URL, query, credential or response body is persisted.
"""
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit
from studio import costs

DATABASE = Path.home()/".voxel-mapper-studio"/"usage.sqlite3"
DEFAULTS={"generation":30,"daily":100,"monthly":1000}

class BudgetExceeded(ValueError):
    pass

def validate_limits(values):
    if not isinstance(values,dict) or set(values)!=set(DEFAULTS):
        raise ValueError("Provide generation, daily and monthly limits.")
    if any(type(v) is not int or not 1<=v<=100000 for v in values.values()):
        raise ValueError("Limits must be whole numbers from 1 to 100,000.")
    if not values["generation"]<=values["daily"]<=values["monthly"]:
        raise ValueError("Generation limit must not exceed daily or monthly limits.")
    return values

@contextmanager
def db():
    DATABASE.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(DATABASE,timeout=15,isolation_level=None)
    try:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS settings(name TEXT PRIMARY KEY,value INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS generations(id TEXT PRIMARY KEY,cap INTEGER NOT NULL,used INTEGER NOT NULL DEFAULT 0,blocked INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS usage(day TEXT NOT NULL,provider TEXT NOT NULL,count INTEGER NOT NULL,PRIMARY KEY(day,provider));
        """)
        c.execute("BEGIN IMMEDIATE")
        costs.init(c)
        try:
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
    finally:c.close()

def limits(c):
    return {**DEFAULTS,**dict(c.execute("SELECT name,value FROM settings"))}

def save_limits(values):
    validate_limits(values)
    with db() as c:
        c.executemany("INSERT INTO settings VALUES (?,?) ON CONFLICT(name) DO UPDATE SET value=excluded.value",values.items())

def period():
    day=datetime.now(timezone.utc).date().isoformat()
    return day,day[:7]

def totals(c,day,month):
    return (c.execute("SELECT COALESCE(SUM(count),0) FROM usage WHERE day=?",(day,)).fetchone()[0],
            c.execute("SELECT COALESCE(SUM(count),0) FROM usage WHERE substr(day,1,7)=?",(month,)).fetchone()[0])

def snapshot():
    with db() as c:
        day,month=period()
        today,total=totals(c,day,month)
        settings=limits(c)
        by_provider=dict(c.execute("SELECT provider,SUM(count) FROM usage WHERE day=? GROUP BY provider",(day,)))
        return {"limits":settings,"today":today,"month":total,"today_by_provider":by_provider,
                "available":max(0,min(settings["generation"],settings["daily"]-today,settings["monthly"]-total)),
                "day_utc":day,"month_utc":month}

def begin_generation(job,approved_pence=None):
    with db() as c:
        day,month=period();today,total=totals(c,day,month);settings=limits(c)
        if min(settings["daily"]-today,settings["monthly"]-total,settings["generation"])<=0:
            raise BudgetExceeded("HTTP request budget exhausted.")
        c.execute("INSERT INTO generations(id,cap) VALUES (?,?)",(job,settings["generation"]))
        costs.begin(c,job,approved_pence)

def job_usage(job):
    with db() as c:
        row=c.execute("SELECT cap,used,blocked FROM generations WHERE id=?",(job,)).fetchone()
        return dict(cap=row[0],used=row[1],blocked=bool(row[2])) if row else None

def provider_for(url):
    host=(urlsplit(url).hostname or "").lower()
    if host=="api.os.uk":return "OS Data Hub"
    if host.endswith(".data.gov.uk"):return "Environment Agency / government"
    if host=="api.openstreetmap.org":return "OpenStreetMap"
    if host=="cdn.proj.org":return "PROJ datum"
    return "Other HTTP"

def reserve(provider,job=None,*,premium_pence=0):
    if type(premium_pence) is not int or premium_pence not in (0,costs.RATE):raise ValueError('Unsupported premium reserve.')
    denied=False
    with db() as c:
        day,month=period();today,total=totals(c,day,month);settings=limits(c)
        denied=today>=settings["daily"] or total>=settings["monthly"]
        if job is not None:
            row=c.execute("SELECT cap,used,blocked FROM generations WHERE id=?",(job,)).fetchone()
            if row is None:raise BudgetExceeded("Unregistered generation.")
            denied=denied or bool(row[2]) or row[1]>=min(row[0],settings["generation"])
            if denied:c.execute("UPDATE generations SET blocked=1 WHERE id=?",(job,))
        if premium_pence and not costs.can_reserve(c,job,premium_pence):
            denied=True
            if job is not None:c.execute("UPDATE generations SET blocked=1 WHERE id=?",(job,))
        if not denied:
            costs.reserve(c,job,premium_pence)
            c.execute("INSERT INTO usage VALUES (?,?,1) ON CONFLICT(day,provider) DO UPDATE SET count=count+1",(day,provider))
            if job is not None:c.execute("UPDATE generations SET used=used+1 WHERE id=?",(job,))
    if denied:raise BudgetExceeded("HTTP request limit reached; no further request sent.")

def install_worker_guard(job,*,premium=False):
    # Only install in a dedicated worker process. Requests dispatches each
    # redirect through HTTPAdapter.send. Disable urllib3 internal retries so
    # one reservation cannot cover multiple outbound attempts.
    import requests
    from urllib3.util.retry import Retry
    if premium and not costs.enabled():raise BudgetExceeded('Premium mode is not enabled locally.')
    original=requests.adapters.HTTPAdapter.send
    def guarded(self,request,*args,**kwargs):
        if self.max_retries.total not in (0,False):
            raise BudgetExceeded("Unmetered automatic HTTP retry policy rejected.")
        provider=provider_for(request.url)
        parsed=urlsplit(request.url)
        premium_pence=0
        def block():
            with db() as c:c.execute("UPDATE generations SET blocked=1 WHERE id=?",(job,))
            raise BudgetExceeded("Unauthorised or unpriced OS request blocked.")
        if provider=="OS Data Hub":
            if not premium:block()
            try:costs.classify(request.url,request.method)
            except ValueError:block()
            # Reserve even metadata attempts at the feature rate; this is
            # deliberately a worst-case reserve, not a claim of billed cost.
            premium_pence=costs.RATE
        elif (parsed.hostname or "").lower().endswith(".os.uk"):
            block()
        if premium and provider!="OS Data Hub":
            from urllib.parse import parse_qs
            if any(k.lower() in ("key","apikey","api_key") for k in parse_qs(parsed.query)) or request.headers.get("Authorization"):
                block()
        reserve(provider,job,premium_pence=premium_pence)
        self.max_retries=Retry(total=0,redirect=0)
        return original(self,request,*args,**kwargs)
    requests.adapters.HTTPAdapter.send=guarded
