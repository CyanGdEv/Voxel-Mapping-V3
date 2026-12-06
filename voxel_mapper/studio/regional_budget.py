"""Conservative local reservation ledger for experimental large-world jobs.

Uses the desktop's existing usage.sqlite request ledger. Price ceiling and
account-wide dashboard baseline are explicitly supplied, in integer GBP pence.
Not an invoice or a verified provider tariff. Never raises existing call caps.
"""
from datetime import datetime,timezone
from urllib.parse import urlsplit,parse_qsl
import re
from .acquisition import Acquisition,BudgetExceeded

ALLOWANCE=100_000
PROVIDER="os-features-ngd"

def paid_endpoint(request):
    """Restrict charged requests to known GET endpoints and <=100 features."""
    u=urlsplit(request.url)
    if request.method!="GET" or u.scheme!="https" or u.hostname!="api.os.uk" or u.port not in (None,443) or u.username or u.password or u.fragment:
        raise ValueError("Unsupported paid request endpoint.")
    pairs=parse_qsl(u.query,keep_blank_values=True);q={}
    for k,v in pairs:
        k=k.lower()
        if k in q:raise ValueError("Duplicate paid query parameter.")
        q[k]=v
    if u.path=="/features/v1/wfs":
        op=q.get("request","").lower()
        if op=="getcapabilities":return
        if op=="getfeature" and q.get("count","").isdigit() and 1<=int(q["count"])<=100:return
    base="/features/ngd/ofa/v1/collections"
    if u.path==base:return
    if re.fullmatch(base+r"/[a-z]+-[a-z]+-[a-z]+-\d+/items",u.path) and q.get("limit","").isdigit() and 1<=int(q["limit"])<=100:return
    raise ValueError("Unsupported paid operation or page size.")

def month(now=None):
    return (now or datetime.now(timezone.utc)).strftime("%Y-%m")

class RegionalBudget(Acquisition):
    def __init__(self,root,settings,job,*,baseline_pence,ceiling_pence,job_cap_pence,buffer_pence,account_month):
        super().__init__(root,settings)
        if not isinstance(job,str) or not re.fullmatch(r"regional:[a-f0-9]{64}",job):
            raise ValueError("Invalid regional job identity.")
        if any(type(x) is not int for x in (baseline_pence,ceiling_pence,job_cap_pence,buffer_pence)) or not (0<=baseline_pence<=ALLOWANCE and 1<=ceiling_pence<=ALLOWANCE and ceiling_pence<=job_cap_pence<=ALLOWANCE and 0<=buffer_pence<=ALLOWANCE):
            raise ValueError("Invalid explicitly approved monetary caps.")
        if account_month!=month():raise ValueError("A current UTC-month account baseline is required.")
        for k in ("generation","daily","monthly"):
            if type(self.settings[k]) is not int or not 1<=self.settings[k]<=1_000_000:raise ValueError("Existing request limit is invalid or disabled.")
        self.job=job;self.account_month=account_month
        self.baseline=baseline_pence;self.ceiling=ceiling_pence;self.cap=job_cap_pence;self.buffer=buffer_pence
        values=(account_month,baseline_pence,ceiling_pence,job_cap_pence,buffer_pence)
        with self.connection() as db:
            db.execute("CREATE TABLE IF NOT EXISTS regional_budget(job TEXT PRIMARY KEY,month TEXT,baseline INTEGER,ceiling INTEGER,cap INTEGER,buffer INTEGER,blocked INTEGER DEFAULT 0)")
            db.execute("BEGIN IMMEDIATE")
            old=db.execute("SELECT month,baseline,ceiling,cap,buffer,blocked FROM regional_budget WHERE job=?",(job,)).fetchone()
            if old and (old[:5]!=values or old[5]):raise BudgetExceeded("Existing regional approval changed or is blocked; review budget before creating a new approval.")
            if not old:db.execute("INSERT INTO regional_budget(job,month,baseline,ceiling,cap,buffer) VALUES (?,?,?,?,?,?)",(job,*values))
    def summary(self):
        with self.connection() as db:
            used=db.execute("SELECT count(*) FROM requests WHERE provider=? AND job=?",(PROVIDER,self.job)).fetchone()[0]
            # Count all known local OS feature attempts for the month, even
            # those already included in the manual account baseline.
            local=db.execute("SELECT count(*) FROM requests WHERE provider=? AND substr(stamp,1,7)=?",(PROVIDER,self.account_month)).fetchone()[0]
            count=db.execute("SELECT count(*) FROM requests WHERE job=?",(self.job,)).fetchone()[0]
            blocked=db.execute("SELECT blocked FROM regional_budget WHERE job=?",(self.job,)).fetchone()[0]
        return {"job_attempts":count,"job_reserved_pence":used*self.ceiling,"job_cap_pence":self.cap,
                "account_baseline_pence":self.baseline,"local_month_reserved_pence":local*self.ceiling,
                "safe_remaining_pence":max(0,ALLOWANCE-self.baseline-local*self.ceiling-self.buffer),
                "account_month_utc":self.account_month,"blocked":bool(blocked),"estimated_not_actual_billing":True}
    def check(self):
        if self.account_month!=month() or self.summary()["blocked"]:raise BudgetExceeded("Regional budget is blocked or its month expired.")
    def reserve(self,provider,job,*,cost_millipence=0):
        if job!=self.job:raise BudgetExceeded("Regional job identity mismatch.")
        now=datetime.now(timezone.utc).isoformat();failure=None
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            blocked=db.execute("SELECT blocked FROM regional_budget WHERE job=?",(job,)).fetchone()[0]
            if blocked or now[:7]!=self.account_month:failure="Regional approval blocked or expired."
            if not failure:
                for column,value,limit in (("job",job,self.settings["generation"]),("substr(stamp,1,10)",now[:10],self.settings["daily"]),("substr(stamp,1,7)",now[:7],self.settings["monthly"])):
                    if db.execute(f"SELECT count(*) FROM requests WHERE {column}=?",(value,)).fetchone()[0]>=limit:
                        failure="Shared request limit reached.";break
            if not failure and provider==PROVIDER:
                used=db.execute("SELECT count(*) FROM requests WHERE provider=? AND job=?",(PROVIDER,job)).fetchone()[0]
                local=db.execute("SELECT count(*) FROM requests WHERE provider=? AND substr(stamp,1,7)=?",(PROVIDER,self.account_month)).fetchone()[0]
                if (used+1)*self.ceiling>self.cap:failure="Approved generation monetary ceiling reached."
                elif self.baseline+(local+1)*self.ceiling+self.buffer>ALLOWANCE:failure="Protected monthly allowance reached."
            if failure:db.execute("UPDATE regional_budget SET blocked=1 WHERE job=?",(job,))
            else:db.execute("INSERT INTO requests VALUES (?,?,?)",(provider,job,now))
        if failure:raise BudgetExceeded(failure)
