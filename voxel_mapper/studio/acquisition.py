"""Budgeted public acquisition. All attempts reserve budget before network I/O."""
import hashlib
import json
import sqlite3
import time
import uuid
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
import requests
from voxel_mapper.cli import fetch_osm, parse_osm
import xml.etree.ElementTree as ET

DEFAULTS = {"generation": 10000, "daily": 50000, "monthly": 100000, "spend_per_generation_pence": 14000, "spend_daily_pence": 42000, "concurrency": 1,
            "retries": 1, "cache_days": 7, "cache": True, "stop_at_budget": True}

class BudgetExceeded(ValueError):
    pass

class Acquisition:
    def __init__(self, root, settings=None, on_attempt=None):
        self.on_attempt = on_attempt
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.settings = {**DEFAULTS, **(settings or {})}
        self.db = self.root / "usage.sqlite"
        with self.connection() as db:
            db.execute("CREATE TABLE IF NOT EXISTS requests(provider TEXT, job TEXT, stamp TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS spend_reservations(job TEXT, stamp TEXT, provider TEXT, amount_millipence INTEGER)")

    @contextmanager
    def connection(self):
        # sqlite3's context manager commits/rolls back but does not close the
        # connection. Explicit closing is necessary for Windows file ownership.
        with closing(sqlite3.connect(self.db, timeout=30)) as db:
            with db:
                yield db

    def reserve(self, provider, job, *, cost_millipence=0):
        now = datetime.now(timezone.utc).isoformat()
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            for scope, column, value, limit, setting in (
                ("per-generation", "job", job, self.settings["generation"], "Per generation"),
                ("daily", "substr(stamp,1,10)", now[:10], self.settings["daily"], "Daily attempts"),
                ("monthly", "substr(stamp,1,7)", now[:7], self.settings["monthly"], "Monthly attempts"),
            ):
                count = db.execute(f"SELECT count(*) FROM requests WHERE {column}=?", (value,)).fetchone()[0]
                if count >= limit:
                    raise BudgetExceeded(
                        f"Local {scope} request budget reached ({count}/{limit}). "
                        f"Adjust Settings → Request budgets → {setting} to continue. "
                        "No new provider request was sent."
                    )
            if cost_millipence:
                job_cost=db.execute("SELECT coalesce(sum(amount_millipence),0) FROM spend_reservations WHERE job=?",(job,)).fetchone()[0]
                day_cost=db.execute("SELECT coalesce(sum(amount_millipence),0) FROM spend_reservations WHERE substr(stamp,1,10)=?",(now[:10],)).fetchone()[0]
                job_cap=self.settings["spend_per_generation_pence"]*1000
                day_cap=self.settings["spend_daily_pence"]*1000
                if job_cost+cost_millipence>job_cap:
                    raise BudgetExceeded(f"Estimated OS data cost would exceed the £{job_cap/100000:.2f} per-park limit. Cached data is reused; no new request was sent.")
                if day_cost+cost_millipence>day_cap:
                    raise BudgetExceeded(f"Estimated OS data cost would exceed the £{day_cap/100000:.2f} daily limit. Cached data is reused; no new request was sent.")
            db.execute("INSERT INTO requests VALUES (?,?,?)", (provider, job, now))
            if cost_millipence: db.execute("INSERT INTO spend_reservations VALUES (?,?,?,?)",(job,now,provider,cost_millipence))
        if self.on_attempt:
            self.on_attempt(self.usage(job))

    def usage(self, job=None):
        with self.connection() as db:
            query = "SELECT provider,count(*) FROM requests"
            params = ()
            if job:
                query += " WHERE job=?"
                params = (job,)
            return dict(db.execute(query + " GROUP BY provider", params))

    def cached(self, key, loader, provider, job, *, cost_millipence=0, persistent=False):
        name = hashlib.sha256(key.encode()).hexdigest()
        path = self.root / (name + ".json")
        if self.settings["cache"] and path.exists() and (persistent or time.time() - path.stat().st_mtime < self.settings["cache_days"] * 86400):
            return json.loads(path.read_text()), True
        for attempt in range(self.settings["retries"] + 1):
            self.reserve(provider, job, cost_millipence=cost_millipence)
            try:
                result = loader()
                temp = path.with_suffix(".tmp")
                temp.write_text(json.dumps(result))
                temp.replace(path)
                return result, False
            except (requests.RequestException, ValueError):
                if attempt >= self.settings["retries"]:
                    raise
        raise RuntimeError("Acquisition failed")

    def osm(self, bounds, job, provider="osm-map"):
        if provider == "overpass":
            return self.cached("osm-v1:" + json.dumps(bounds), lambda: fetch_osm(bounds), "overpass", job)
        if provider != "osm-map":
            raise ValueError("Unsupported geometry provider")
        def load():
            response = requests.get("https://www.openstreetmap.org/api/0.6/map", params={"bbox": ",".join(map(str, bounds))}, headers={"User-Agent": "VoxelMapperStudio/0.1"}, timeout=40)
            response.raise_for_status()
            return parse_osm_map(response.content)
        return self.cached("osm-map-v1:" + json.dumps(bounds), load, "osm-map", job)

    def search(self, query):
        if not 2 <= len(query.strip()) <= 200:
            raise ValueError("Enter a place name between 2 and 200 characters")
        def load():
            response = requests.get("https://nominatim.openstreetmap.org/search", params={"q": query, "format": "json", "limit": 5}, headers={"User-Agent": "VoxelMapperStudio/0.1 (desktop location search)"}, timeout=20)
            response.raise_for_status()
            return response.json()
        # Requests are explicit button actions, not per-keystroke autocomplete.
        return self.cached("search:" + query.strip().lower(), load, "nominatim", "search:" + uuid.uuid4().hex)[0]


def parse_osm_map(content):
    """Resolve native OSM XML nodes into the same evidence model as Overpass."""
    root = ET.fromstring(content)
    nodes = {node.attrib["id"]: {"lon": float(node.attrib["lon"]), "lat": float(node.attrib["lat"])} for node in root.findall("node")}
    elements = []
    for way in root.findall("way"):
        refs = [nd.attrib["ref"] for nd in way.findall("nd")]
        if not all(ref in nodes for ref in refs):
            raise ValueError("OSM response contains unresolved node references")
        elements.append({"type": "way", "id": int(way.attrib["id"]), "geometry": [nodes[ref] for ref in refs], "tags": {tag.attrib["k"]: tag.attrib["v"] for tag in way.findall("tag")}})
    for relation in root.findall("relation"):
        elements.append({"type":"relation", "id":int(relation.attrib["id"]), "tags":{tag.attrib["k"]:tag.attrib["v"] for tag in relation.findall("tag")}})
    raw = {"elements": elements, "original_xml": content.decode("utf-8")}
    return parse_osm(raw)
