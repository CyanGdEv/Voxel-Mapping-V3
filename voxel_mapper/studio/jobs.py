"""Spawn-safe generation jobs and durable artifacts."""
import json
import math
import os
import time
import uuid
from dataclasses import asdict
from pathlib import Path
from voxel_mapper.cli import build
from .acquisition import Acquisition
from .preview_stream import PlacementWriter, PALETTE

LAYERS = {"building", "path", "parking", "water", "structure", "attraction", "terrain"}

class Cancelled(Exception):
    pass

def atomic_json(path, value):
    path = Path(path)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, indent=2))
    os.replace(temp, path)

def validate_request(request):
    if request.get("engine")=="phase55":
        from .phase55 import validate
        return validate(request)
    bounds = request.get("bbox", [])
    if len(bounds) != 4 or not all(isinstance(v, (float, int)) and math.isfinite(v) for v in bounds):
        raise ValueError("Select a valid bounding box")
    w, s, e, n = bounds
    if not (-180 <= w < e <= 180 and -85 < s < n < 85):
        raise ValueError("Invalid bounds; split areas crossing the antimeridian")
    area = (e-w)*111320*math.cos(math.radians((s+n)/2))*(n-s)*111320
    if area > 250000:
        raise ValueError("This preview milestone is limited to 0.25 km². Select a smaller area.")
    if request.get("edition") not in ("java", "bedrock"):
        raise ValueError("Choose Java or Bedrock")
    if not request.get("layers") or not set(request["layers"]).issubset(LAYERS):
        raise ValueError("Choose at least one available reconstruction layer")
    if request.get("terrain_source","automatic") not in ("automatic","imported"):
        raise ValueError("Unsupported elevation source")
    if "terrain" in request["layers"] and request.get("terrain_source","automatic")=="automatic":
        from .terrain_acquisition import required_grids
        required_grids(bounds)
    export_format = request.get("export_format", "voxels")
    if export_format not in ("voxels", "java-folder", "java-zip", "bedrock-folder", "bedrock-mcworld"):
        raise ValueError("Unsupported world export format")
    if export_format.startswith("java-") and request["edition"] != "java":
        raise ValueError("Java export requires the Java edition target")
    if export_format.startswith("bedrock-"):
        if request["edition"] != "bedrock":
            raise ValueError("Bedrock export requires the Bedrock edition target")
        from .bedrock_storage import require_storage
        require_storage()
    return area

def worker(root, job_dir, request, events, cancel, pause, settings, fixture=None):
    if request.get("engine")=="phase55":
        from .phase55 import worker as full_worker
        return full_worker(root,job_dir,request,events,cancel,pause,settings)
    started = time.monotonic()
    job_dir, root = Path(job_dir), Path(root)
    manifest = {"id": job_dir.name, "name": request.get("name", "Untitled world")[:100], "request": request, "status": "running", "created": time.time()}
    sequence = 0
    placements = None
    def emit(kind, **payload):
        nonlocal sequence
        sequence += 1
        event = {"type": kind, "seq": sequence, "job": job_dir.name, "elapsed": round(time.monotonic()-started, 2), **payload}
        # Journals exclude bulk geometry; voxels.jsonl is the authoritative full stream.
        with (job_dir / "events.jsonl").open("a") as stream:
            stream.write(json.dumps({k:v for k,v in event.items() if k != "blocks"}) + "\n")
        events.put(event)
    def checkpoint():
        was_paused = pause.is_set()
        if was_paused:
            emit("paused", stage="Paused at a safe batch boundary")
        while pause.is_set():
            if cancel.wait(.1):
                raise Cancelled()
        if cancel.is_set():
            raise Cancelled()
        if was_paused:
            emit("resumed", stage="Resuming reconstruction")
    try:
        job_dir.mkdir(parents=True, exist_ok=True)
        atomic_json(job_dir / "job.json", manifest)
        validate_request(request)
        checkpoint()
        emit("stage", stage="Acquiring source geometry")
        acquisition = Acquisition(root / "cache", settings, lambda usage: emit("usage", providers=usage, cached=False))
        if set(request["layers"])=={"terrain"}:
            collection={"type":"FeatureCollection","features":[]}
            skipped,cached,sources=[],True,[]
        elif fixture:
            collection = json.loads(Path(fixture).read_text())
            skipped, cached = [], True
            sources = request.get("sources", [])
        else:
            (collection, raw, skipped), cached = acquisition.osm(request["bbox"], job_dir.name, request.get("provider", "osm-map"))
            atomic_json(job_dir / "osm-raw.json", raw)
            sources = [{"id": "osm", "url": "https://www.openstreetmap.org/copyright", "license": "ODbL-1.0"}]
        emit("usage", providers=acquisition.usage(job_dir.name), cached=cached)
        collection["features"] = [f for f in collection["features"] if f.get("properties", {}).get("kind", "structure") in request["layers"]]
        terrain=None
        if "terrain" in request["layers"]:
            emit("stage",stage="Downloading and preparing measured OS terrain")
            if request.get("terrain_source","automatic")=="imported":
                from .terrain import Terrain
                grid=root/"terrain.asc"
                if not grid.exists():raise ValueError("No imported elevation grid is available. Choose automatic terrain.")
                terrain_text=grid.read_text();terrain=Terrain(terrain_text)
                (job_dir/"terrain.asc").write_text(terrain_text)
                sources.append({"id":"terrain","url":"https://osdatahub.os.uk/downloads/open/Terrain50","license":"User-supplied BNG elevation; verify original dataset licence","resolution_m":terrain.cell,"sha256":__import__("hashlib").sha256(terrain_text.encode()).hexdigest()})
            else:
                from .terrain_acquisition import acquire
                terrain,source=acquire(acquisition,request["bbox"],job_dir.name,job_dir/"terrain",checkpoint,lambda **counts:emit("download",**counts))
                sources.append(source)
        if not collection["features"] and not terrain:
            raise ValueError("No supported source geometry was found in the selected area/layers.")
        atomic_json(job_dir / "input.geojson", collection)
        checkpoint()
        emit("stage", stage="Reconstructing at 1 metre per block")
        chunks, features = set(), set()
        placements = PlacementWriter(job_dir)
        emit("palette", palette=PALETTE, preview_format="voxel-mapper-placements-v1")
        def batch(records, count):
            checkpoint()
            for block in records:
                chunks.add((block["x"]//16, block["z"]//16))
                features.add(block["feature"])
            placements.write(records)
            emit("blocks", records=count, chunks_touched=len(chunks), features=len(features), rate=round(count/max(.001,time.monotonic()-started)))
        report = build({"bbox": request["bbox"], "sources": sources, "voxel_size_m": 1, "max_area_m2": 250000, "max_voxels": 2000000}, collection, job_dir, batch, checkpoint, terrain)
        if terrain:
            report["limitations"].extend([f"Elevation sampled from a {terrain.cell:g} m BNG grid using nearest cells; 1 m blocks do not imply 1 m source accuracy", "Terrain columns are filled to three blocks below the lowest selected surface; subsurface material is inferred, with no measured geology or underground structures"])
        report["skipped_osm"] = skipped
        atomic_json(job_dir / "quality-report.json", report)
        checkpoint()
        if not report["voxel_records"]:
            raise ValueError("No blocks were reconstructed from this selection")
        native_export = False
        export_info = None
        export_format = request.get("export_format", "voxels")
        if export_format != "voxels":
            from .block_store import voxel_blocks
            from .exporters import export_validated
            edition = request["edition"]
            emit("stage", stage="Composing " + edition.title() + " blocks and writing native chunks")
            metadata = {"accuracy_findings":len(report["issues"]), "limitations":report["limitations"],
                        "source_voxel_sha256":report["sha256"], "skipped_osm_relations":len(skipped),
                        "sources":[{"id":source["id"], "license":source["license"]} for source in sources]}
            def progress(**counts):
                emit("export", **counts)
            def validated(validation):
                nonlocal export_info
                export_info = {**asdict(validation), "errors": list(validation.errors)}
            if edition == "java":
                from .java_export import JavaExporter as Exporter
                target_version = "1.20.4"
                filename = "java-world.zip" if export_format == "java-zip" else "java-world"
            else:
                from .bedrock_export import BedrockExporter as Exporter
                target_version = "1.20.50"
                filename = "bedrock-world.mcworld" if export_format == "bedrock-mcworld" else "bedrock-world"
            exporter = Exporter(manifest["name"], metadata, checkpoint, progress, lambda stage: emit("stage",stage=stage))
            destination = job_dir / filename
            artifact = export_validated(exporter, voxel_blocks(job_dir/"voxels.jsonl",metadata,checkpoint), destination, validated)
            export_info.update(path=str(artifact), edition=edition, target_version=target_version, format=export_format)
            atomic_json(job_dir/"export-validation.json", export_info)
            native_export = True
        manifest.update(status="completed", report=report, blocks=report["voxel_records"], export=export_info,
                        elapsed=round(time.monotonic()-started,2))
        atomic_json(job_dir / "job.json", manifest)
        emit("complete", stage=request["edition"].title()+" export validated" if native_export else "Voxel reconstruction complete",
             report=report, path=str(job_dir), native_export=native_export, export=export_info)
    except Cancelled:
        manifest["status"] = "cancelled"
        atomic_json(job_dir / "job.json", manifest)
        emit("cancelled", stage="Cancelled; cached source data retained")
    except Exception as exc:
        manifest["status"] = "failed"
        # Providers have no secret keys; never propagate request URL or response text.
        message = str(exc) if isinstance(exc, ValueError) else "Acquisition or generation failed. Check connectivity and retry using the cached data."
        manifest["error"] = message
        atomic_json(job_dir / "job.json", manifest)
        emit("error", message=message)
    finally:
        if placements:
            placements.close()
        atomic_json(job_dir / "job.json", manifest)

def new_job_id():
    return uuid.uuid4().hex[:12]
