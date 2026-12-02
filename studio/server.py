"""Local Studio prototype. Run from the repository root: python -m studio.server."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import uuid
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from studio.geography import plan, provider_config, search, setup_datum
from studio.custom_area import resolve_plan
from studio import budget, credentials, costs

ROOT = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).resolve().parent
PARKS = {"alton-towers": "Alton Towers", "chessington": "Chessington World of Adventures"}
# The public inspection pipeline currently accepts only its exact named park grids.
# These approximate WGS84 rectangles are for the map UI only, never acquisition.
DISPLAY_BOUNDS = {"alton-towers": [-1.902, 52.983, -1.869, 52.994],
                  "chessington": [-0.329, 51.341, -0.304, 51.355]}
JOBS = {}
LOCK = threading.Lock()
OUTPUT = Path.home() / ".voxel-mapper-studio" / "worlds"
PORT = 8765

def validate_request(body):
    if not isinstance(body, dict):
        raise ValueError("Expected an object")
    if body.get("park") not in PARKS:
        raise ValueError("Choose a supported park preset.")
    if body.get("edition") != "bedrock":
        raise ValueError("Java exporter is not connected yet.")
    if body.get("default_layers") is not True:
        raise ValueError("Custom layer filters are not connected yet.")
    if body.get("custom_bounds") is not False:
        raise ValueError("Use the separately validated custom-area request.")
    if body.get("public_only") is not True:
        raise ValueError("Only the public inspection pipeline is connected.")
    return body["park"]

def verify_export(path, summary):
    if not path.is_file() or summary.get("archive_roundtrip_passed") is not True:
        raise ValueError("Missing validated export")
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != summary.get("output_sha256"):
        raise ValueError("Export checksum differs")
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if "level.dat" not in names or not any(n.startswith("db/") for n in names):
            raise ValueError("Missing Bedrock world files")
        if z.testzip() is not None:
            raise ValueError("Corrupt export")

def world_file(root,park,premium=False):
    return root/'world'/(park+'-os.mcworld') if premium else root/(park+'.mcworld')

def worker(job_id, park, selection=None, premium=False):
    root = OUTPUT / job_id
    try:
        OUTPUT.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ)
        # The public build must not inherit premium credentials.
        for k in ("OS_DATA_HUB_API_KEY", "OS_WORLD_EXPORT_PASSPHRASE"):
            env.pop(k, None)
        with LOCK:
            JOBS[job_id]["status"] = "running"
        command=[sys.executable,"-m","studio.preset_build","--park",park,"--output",str(root)]
        if premium:
            command=[sys.executable,"-m","studio.premium_build","--park",park,"--output",str(root)]
        elif selection is not None:
            command=[sys.executable,"-m","studio.custom_area","--output",str(root),
                     "--bounds",json.dumps(selection["bounds_wgs84"]),
                     "--expected-grid",json.dumps(selection["bounds_bng"])]
        command=[sys.executable,'-m','studio.metered_worker',job_id,command[2],*command[3:]]
        result = subprocess.run(command,cwd=ROOT,env=env,stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,timeout=3600)
        usage=budget.job_usage(job_id)
        if not usage or usage["blocked"]:
            raise ValueError("Generation budget blocked or usage unavailable.")
        if result.returncode != 0:
            raise ValueError("Public builder failed. Check dependencies and data availability.")
        summary = json.loads((root / "summary.json").read_text())
        verify_export(world_file(root,park,premium), summary)
        if premium and summary.get("private_use_only") is not True:raise ValueError("Private export marker missing.")
        if selection is not None and (summary.get("selection",{}).get("bounds_bng")!=selection["bounds_bng"] or summary.get("chunks")!=selection["chunks"]):
            raise ValueError("Custom extent verification failed.")
        with LOCK:
            JOBS[job_id].update(status="complete", chunks=summary.get("chunks"),
                                checked_voxels=summary.get("full_volume_voxels_checked"))
    except Exception:
        try:usage=budget.job_usage(job_id)
        except Exception:usage=None
        message="Request budget reached. Increase limits only if your provider allowance permits." if usage and usage["blocked"] else "Build or verification failed. Check the GIS/Bedrock dependencies and public data availability."
        with LOCK:
            JOBS[job_id].update(status="failed", message=message)
    finally:
        with LOCK:
            JOBS[job_id]["finished"] = time.time()

def start_job(body):
    selection=None
    premium=isinstance(body,dict) and body.get("premium") is True
    approved=None
    if premium:
        if not costs.enabled():raise ValueError("Experimental premium mode is not enabled locally.")
        if body.get("park") not in PARKS or body.get("custom_bounds") is not False or body.get("edition")!="bedrock" or body.get("default_layers") is not True or body.get("public_only") is not False:
            raise ValueError("Premium mode supports named Bedrock presets with default layers only.")
        if body.get("private_use_ack") is not True or body.get("cost_ack") is not True:
            raise ValueError("Confirm private licence entitlement and the authorised spending cap.")
        approved=costs.valid_pence(body.get("approved_pence"),costs.MAX_PREMIUM_ATTEMPTS*costs.RATE)
        if not credentials.status().get("stored"):raise ValueError("Store an OS credential first.")
        park=body["park"]
    elif isinstance(body,dict) and body.get('custom_bounds') is True:
        if body.get('edition')!='bedrock' or body.get('default_layers') is not True or body.get('public_only') is not True or body.get('experimental_ack') is not True:
            raise ValueError('Custom-area inspection requires Bedrock, default layers, public sources and acknowledgement.')
        selection=resolve_plan(body.get('bounds'),body.get('expected_grid'))
        park='custom-area'
    else:park = validate_request(body)
    with LOCK:
        if any(j["status"] in ("queued", "running") for j in JOBS.values()):
            raise ValueError("A local generation is already running.")
        job_id = uuid.uuid4().hex
        if premium:
            available=budget.snapshot()["available"]
            with budget.db() as c:quote=costs.premium_quote(c,available)
            if approved>quote["approved_limit_pence"]:raise ValueError("Request or monetary budget changed. Recalculate your authorised cap.")
        budget.begin_generation(job_id,approved)
        JOBS[job_id] = {"id": job_id, "park": park, "status": "queued", "started": time.time(), "selection": selection,"premium":premium}
    threading.Thread(target=worker, args=(job_id, park, selection, premium), daemon=True).start()
    return job_id

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def valid_host(self):
        return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")
    def reply(self, data, code=200, mime="application/json"):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        if not self.valid_host():
            return self.reply({"error": "Local host only"}, 403)
        path = urlsplit(self.path).path
        assets = {"/": ("index.html", "text/html; charset=utf-8"),
                  "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                  "/voxel-view.js": ("voxel-view.js", "text/javascript; charset=utf-8"),
                  "/style.css": ("style.css", "text/css; charset=utf-8")}
        if path in assets:
            name, mime = assets[path]
            return self.reply((STATIC / name).read_bytes(), mime=mime)
        if path == "/api/config":
            return self.reply({"parks": [{"id": k, "name": v, "bounds": DISPLAY_BOUNDS[k]} for k,v in PARKS.items()],
                               "premium_env_present": bool(os.environ.get("OS_DATA_HUB_API_KEY")),
                               "editions": ["bedrock"], "custom_bounds": True, "premium_enabled":costs.enabled(), **provider_config()})
        if path == "/api/settings":
            try:
                with budget.db() as c:money=costs.state(c)
                return self.reply({"usage":budget.snapshot(),"credential":credentials.status(),"money":money})
            except Exception:return self.reply({"error":"Local usage database unavailable."},503)
        if path == "/api/jobs":
            with LOCK:
                data = [dict(j) for j in JOBS.values()]
            for job in data:
                root=OUTPUT/job['id']
                try:
                    job['requests']=budget.job_usage(job['id'])
                    with budget.db() as c:job['cost']=costs.job_state(c,job['id'])
                except Exception:job['requests']=None
                job['preview_ready']=(root/'preview.json').is_file()
                job['preview_unavailable']=(root/'preview-unavailable').is_file()
                if (job.get('selection') is not None or job.get('premium')) and job['status']=='running':
                    try:
                        stage=json.loads((OUTPUT/job['id']/'stage.json').read_text(encoding='utf-8')).get('stage')
                        if isinstance(stage,str) and len(stage)<=120:job['stage']=stage
                    except (OSError,ValueError,TypeError):pass
            return self.reply(data)
        parts = path.split("/")
        if len(parts)==5 and parts[1:3]==["api","jobs"] and parts[4]=="preview":
            with LOCK:
                job=dict(JOBS.get(parts[3],{}))
            if not job:return self.reply({"error":"Unknown job"},404)
            file=OUTPUT/job["id"]/"preview.json"
            if not file.is_file():return self.reply({"error":"Preview not ready"},404)
            if file.stat().st_size>8_000_000:return self.reply({"error":"Preview exceeds payload limit"},422)
            return self.reply(file.read_bytes())
        if len(parts) == 5 and parts[1:3] == ["api", "jobs"] and parts[4] == "download":
            with LOCK:
                job = dict(JOBS.get(parts[3], {}))
            if job.get("status") != "complete":
                return self.reply({"error": "No verified export"}, 404)
            file = world_file(OUTPUT/job["id"],job["park"],job.get("premium",False))
            if not file.is_file():
                return self.reply({"error": "Export missing"}, 404)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", 'attachment; filename="' + file.name + '"')
            self.send_header("Content-Length", str(file.stat().st_size))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            with file.open("rb") as f:
                import shutil
                shutil.copyfileobj(f, self.wfile)
            return
        return self.reply({"error": "Not found"}, 404)
    def do_POST(self):
        if not self.valid_host() or self.headers.get("Origin") not in (f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"):
            return self.reply({"error": "Local same-origin request required"}, 403)
        if self.path not in ("/api/jobs", "/api/plan", "/api/search", "/api/datum", "/api/limits", "/api/key/save", "/api/key/remove", "/api/key/test", "/api/money/settings", "/api/money/sync", "/api/money/estimate", "/api/premium/quote"):
            return self.reply({"error": "Not found"}, 404)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 8192 or self.headers.get_content_type() != "application/json":
                raise ValueError("Invalid request")
            body = json.loads(self.rfile.read(length))
            if self.path=="/api/premium/quote":
                available=budget.snapshot()["available"]
                with budget.db() as c:quote=costs.premium_quote(c,available)
                return self.reply(quote)
            if self.path.startswith("/api/money/"):
                with budget.db() as c:
                    if self.path=="/api/money/settings":costs.save_settings(c,body)
                    elif self.path=="/api/money/sync":costs.sync(c,body)
                    else:return self.reply(costs.estimate(c,body))
                    return self.reply(costs.state(c))
            if self.path == "/api/limits":
                budget.save_limits(body)
                return self.reply(budget.snapshot())
            if self.path == "/api/key/save":
                return self.reply(credentials.store(body.get("key") if isinstance(body,dict) else None))
            if self.path == "/api/key/remove":
                return self.reply(credentials.remove())
            if self.path == "/api/key/test":
                return self.reply(credentials.test_connection())
            if self.path == "/api/datum":
                return self.reply(setup_datum())
            if self.path == "/api/plan":
                return self.reply(plan(body.get("bounds") if isinstance(body,dict) else None))
            if self.path == "/api/search":
                return self.reply(search(body.get("query") if isinstance(body,dict) else None))
            return self.reply({"id": start_job(body)}, 202)
        except (ValueError, TypeError) as exc:
            return self.reply({"error": str(exc)}, 400)
        except Exception:
            return self.reply({"error": "Provider or local planning unavailable."}, 502)

if __name__ == "__main__":
    print(f"Voxel Mapper Studio: http://127.0.0.1:{PORT}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
