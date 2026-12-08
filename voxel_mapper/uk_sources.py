"""Optional UK enrichment sources: Overture buildings, OS NGD heights, EA LiDAR terrain."""
import json
import os
import re
import subprocess
import sys
import time
import tempfile
from pathlib import Path

import numpy as np
import requests
from pyproj import Transformer
from shapely import contains_xy
from shapely.geometry import shape
from shapely.ops import transform
from shapely.strtree import STRtree

USER_AGENT = {"User-Agent": "voxel-mapper/3.1 (https://github.com/CyanGdEv/Voxel-Mapping-V3)"}
EA_BASE = "https://environment.data.gov.uk/spatialdata/{}/wcs"
EA_DTM = "lidar-composite-digital-terrain-model-dtm-1m"
EA_DSM = "lidar-composite-digital-surface-model-last-return-dsm-1m"
OS_NGD_ITEMS = "https://api.os.uk/features/ngd/ogcapi/v1/collections/bld-fts-buildingpart/items"
METRES_PER_LEVEL = 3.2

SOURCES = {
    "overture": {"id": "overture", "url": "https://docs.overturemaps.org/attribution/", "license": "ODbL-1.0"},
    "os-ngd": {"id": "os-ngd", "url": "https://docs.os.uk/os-apis/accessing-os-apis/os-ngd-api", "license": "OS Data Hub terms of use"},
    "ea-lidar": {"id": "ea-lidar", "url": "https://environment.data.gov.uk/dataset/lidar-composite-dtm-1m",
                 "license": "OGL-UK-3.0", "vertical_datum": "ODN (Newlyn)"},
}


def get_with_retry(url, params=None, attempts=5, **kwargs):
    for attempt in range(attempts):
        response = requests.get(url, params=params, headers=USER_AGENT, **kwargs)
        if response.status_code not in (429, 502, 503, 504) or attempt == attempts - 1:
            response.raise_for_status()
            return response
        time.sleep(float(response.headers.get("Retry-After", 0)) or 10 * (attempt + 1))


def register_source(config, key):
    sources = config.setdefault("sources", [])
    if all(s["id"] != key for s in sources):
        sources.append(dict(SOURCES[key]))


def _parse_height(value):
    try:
        height = float(str(value).removesuffix(" m").removesuffix("m"))
    except (TypeError, ValueError):
        return None
    return height if height > 0 else None


def osm_height_from_levels(properties):
    levels = _parse_height(properties.get("building:levels"))
    return levels * METRES_PER_LEVEL if levels else None


def fetch_overture_buildings(bbox):
    west, south, east, north = bbox
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "buildings.geojson"
        subprocess.run(["overturemaps", "download", f"--bbox={west},{south},{east},{north}", "-f", "geojson", "-t", "building", "-o", str(target)],
                       check=True, timeout=600)
        return json.loads(target.read_text()).get("features", [])


def fetch_os_ngd_buildings(bbox, key):
    west, south, east, north = bbox
    features, url = [], OS_NGD_ITEMS
    params = {"bbox": f"{west},{south},{east},{north}", "limit": 100, "key": key}
    while url:
        response = get_with_retry(url, params, timeout=120)
        page = response.json()
        features.extend(page.get("features", []))
        url = next((link["href"] for link in page.get("links", []) if link.get("rel") == "next"), None)
        params = None
    return features


def _ngd_height(properties):
    for name in ("relativeheightmaximum", "relativeheightroofbase"):
        height = _parse_height(properties.get(name))
        if height:
            return height
    return None


def _overture_height(properties):
    height = _parse_height(properties.get("height"))
    if height:
        return height
    floors = _parse_height(properties.get("num_floors"))
    return floors * METRES_PER_LEVEL if floors else None


def merge_buildings(collection, candidates, source_id, height_of, min_overlap=0.5, add_unmatched=True):
    """Fill missing OSM building heights from candidates; optionally add footprints OSM lacks."""
    buildings = [f for f in collection["features"] if f["properties"].get("kind") == "building" and f["geometry"]["type"] == "Polygon"]
    geoms = [shape(f["geometry"]) for f in buildings]
    tree = STRtree(geoms)
    stats = {"heights_filled": 0, "features_added": 0}
    for candidate in candidates:
        if candidate.get("geometry", {}).get("type") != "Polygon":
            continue
        geometry = shape(candidate["geometry"])
        if geometry.is_empty or not geometry.is_valid:
            continue
        height = height_of(candidate.get("properties", {}))
        best, best_overlap = None, 0.0
        for index in tree.query(geometry):
            overlap = geometry.intersection(geoms[index]).area / min(geometry.area, geoms[index].area)
            if overlap > best_overlap:
                best, best_overlap = index, overlap
        if best is not None and best_overlap >= min_overlap:
            properties = buildings[best]["properties"]
            if height and "height_m" not in properties and "height" not in properties and "building:levels" not in properties:
                properties["height_m"] = height
                properties["height_source"] = source_id
                stats["heights_filled"] += 1
        elif add_unmatched:
            properties = {"kind": "building", "source_id": source_id}
            if height:
                properties.update(height_m=height, height_source=source_id)
            collection["features"].append({"type": "Feature", "id": f"{source_id}/{candidate.get('id', len(collection['features']))}",
                                           "geometry": candidate["geometry"], "properties": properties})
            stats["features_added"] += 1
    return stats


class Raster:
    def __init__(self, array, transform_, nodata):
        self.array = np.where(array == nodata, np.nan, array) if nodata is not None else array.astype(float)
        self.array = np.where(np.isfinite(self.array) & (np.abs(self.array) < 1e6), self.array, np.nan)
        self.xs = transform_.c + (np.arange(array.shape[1]) + 0.5) * transform_.a
        self.ys = transform_.f + (np.arange(array.shape[0]) + 0.5) * transform_.e

    def values(self, geometry):
        minx, miny, maxx, maxy = geometry.bounds
        cols = np.where((self.xs >= minx) & (self.xs <= maxx))[0]
        rows = np.where((self.ys >= miny) & (self.ys <= maxy))[0]
        if not len(cols) or not len(rows):
            return None, None
        grid_x, grid_y = np.meshgrid(self.xs[cols], self.ys[rows])
        mask = contains_xy(geometry, grid_x, grid_y)
        return np.ix_(rows, cols), mask


def fetch_ea_raster(kind, bbox_bng, pad=20):
    import rasterio
    from rasterio.io import MemoryFile
    base = EA_BASE.format(kind)
    capabilities = get_with_retry(base, {"service": "WCS", "version": "2.0.1", "request": "GetCapabilities"}, timeout=120)
    coverage = next((c for c in re.findall(r"<wcs:CoverageId>([^<]*)", capabilities.text) if "Elevation" in c), None)
    if not coverage:
        raise ValueError(f"No elevation coverage found for {kind}")
    minx, miny, maxx, maxy = bbox_bng
    params = [("service", "WCS"), ("version", "2.0.1"), ("request", "GetCoverage"), ("coverageId", coverage), ("format", "image/tiff"),
              ("subset", f"E({int(minx - pad)},{int(maxx + pad)})"), ("subset", f"N({int(miny - pad)},{int(maxy + pad)})")]
    response = get_with_retry(base, params, timeout=300)
    with MemoryFile(response.content) as memory, memory.open() as dataset:
        return Raster(dataset.read(1), dataset.transform, dataset.nodata)


def apply_lidar(collection, bbox):
    to_bng = Transformer.from_crs("EPSG:4326", "EPSG:27700", always_xy=True)
    west, south, east, north = bbox
    corners = [to_bng.transform(x, y) for x, y in ((west, south), (east, south), (east, north), (west, north))]
    bounds = (min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners))
    dtm, dsm = fetch_ea_raster(EA_DTM, bounds), fetch_ea_raster(EA_DSM, bounds)
    stats = {"base_elevation_set": 0, "heights_derived": 0, "outside_coverage": 0}
    for feature in collection["features"]:
        properties = feature["properties"]
        geometry = transform(to_bng.transform, shape(feature["geometry"]))
        if geometry.geom_type != "Polygon":
            geometry = geometry.buffer(1)
        index, mask = dtm.values(geometry)
        ground = dtm.array[index][mask] if index is not None and mask.any() else np.array([])
        ground = ground[np.isfinite(ground)]
        if not len(ground):
            stats["outside_coverage"] += 1
            continue
        if "base_elevation_m" not in properties:
            properties["base_elevation_m"] = round(float(np.percentile(ground, 10)), 2)
            properties["base_elevation_source"] = "ea-lidar"
            stats["base_elevation_set"] += 1
        needs_height = all(k not in properties for k in ("height_m", "height", "building:levels"))
        if properties.get("kind") == "building" and needs_height and geometry.geom_type == "Polygon":
            if dsm.array.shape != dtm.array.shape:
                continue
            surface = dsm.array[index][mask]
            diff = (surface - dtm.array[index][mask])
            diff = diff[np.isfinite(diff)]
            if len(diff) and np.percentile(diff, 90) >= 2.0:
                properties["height_m"] = round(float(np.percentile(diff, 90)), 2)
                properties["height_source"] = "ea-lidar"
                stats["heights_derived"] += 1
    return stats


def os_ngd_step(config, collection, bbox):
    key = os.environ.get("OS_DATA_HUB_KEY")
    if not key:
        return {"skipped": "OS_DATA_HUB_KEY not set"}
    register_source(config, "os-ngd")
    return merge_buildings(collection, fetch_os_ngd_buildings(bbox, key), "os-ngd", _ngd_height, add_unmatched=False)


def overture_step(config, collection, bbox):
    register_source(config, "overture")
    return merge_buildings(collection, fetch_overture_buildings(bbox), "overture", _overture_height)


def lidar_step(config, collection, bbox):
    register_source(config, "ea-lidar")
    return apply_lidar(collection, bbox)


def enrich(config, collection, enabled):
    """Apply configured UK sources in precedence order; returns a report dict."""
    bbox = config["bbox"]
    report = {}
    for feature in collection["features"]:
        properties = feature["properties"]
        if properties.get("kind") == "building" and all(k not in properties for k in ("height_m", "height")):
            height = osm_height_from_levels(properties)
            if height:
                properties["height_m"] = height
                properties["height_source"] = "osm building:levels"
    steps = {"os_ngd": os_ngd_step, "overture": overture_step, "ea_lidar": lidar_step}
    for name in ("os_ngd", "overture", "ea_lidar"):
        if name in enabled:
            try:
                report[name] = steps[name](config, collection, bbox)
            except (requests.RequestException, subprocess.SubprocessError, ValueError, OSError) as error:
                print(f"Enrichment source {name} failed: {error}", file=sys.stderr)
                report[name] = {"error": str(error)}
    return report
