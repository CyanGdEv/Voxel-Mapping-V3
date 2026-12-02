"""Provider-independent selection planning. No acquisition or export side effects."""
import math
import os
from pathlib import Path
import time
import threading
import json
from urllib.parse import urlsplit, urlencode
from urllib.request import Request, urlopen

MAX_AREA = 4_000_000
GRID_NAME = 'uk_os_OSTN15_NTv2_OSGBtoETRS.tif'
DATUM_CACHE = Path.home() / '.voxel-mapper-studio' / 'datum'
DATUM_LOCK = threading.Lock()
LOCK = threading.Lock()
CACHE = {}
LAST = 0.0

def validate_bounds(bounds):
    if not isinstance(bounds, (list, tuple)) or len(bounds) != 4:
        raise ValueError("Expected west, south, east, north.")
    if any(type(v) not in (int, float) or not math.isfinite(v) for v in bounds):
        raise ValueError("Coordinates must be finite numbers.")
    w, s, e, n = bounds
    if not (-180 <= w < e <= 180 and -85 <= s < n <= 85):
        raise ValueError("Invalid rectangle or antimeridian crossing.")
    return tuple(bounds)

def estimate(bounds):
    w,s,e,n = validate_bounds(bounds)
    # Spherical estimate only: projected grid is authoritative.
    radius = 6371008.8
    area = radius**2 * math.radians(e-w) * (math.sin(math.radians(n))-math.sin(math.radians(s)))
    return {"area_m2_estimate": round(area), "within_area_budget": area <= MAX_AREA}

def accurate_transformer():
    from pyproj import datadir
    from pyproj.transformer import TransformerGroup
    local=DATUM_CACHE/"proj-grids"
    if (local/GRID_NAME).is_file():
        datadir.append_data_dir(str(local.resolve()))
    group=TransformerGroup(4326,27700,always_xy=True,allow_ballpark=False)
    if not group.best_available or not group.transformers or not 0<=group.transformers[0].accuracy<=1:
        return None
    return group.transformers[0]

def setup_datum():
    # Only called after an explicit UI request; not part of the planning endpoint.
    from voxel_mapper.acquisition import ensure_ea_grid
    with DATUM_LOCK:
        DATUM_CACHE.mkdir(parents=True,exist_ok=True)
        receipt=ensure_ea_grid(DATUM_CACHE)
        if receipt.get("status")!="downloaded" or accurate_transformer() is None:
            raise ValueError("Accurate UK datum grid unavailable.")
        return {"status":"ready","sha256":receipt["sha256"]}

def plan(bounds):
    b = validate_bounds(bounds)
    result = estimate(b)
    result.update(bounds_wgs84=list(b), status="unavailable", reason="Accurate local OSTN15 transform required.")
    if not result["within_area_budget"]:
        return dict(result, status="rejected", reason="Selection exceeds 4 km².")
    w,s,e,n = b
    # This is a coarse service region gate, not a coverage assertion.
    if not (-6.5 <= w < e <= 2 and 49.8 <= s < n <= 56):
        return dict(result, status="rejected", reason="Initial terrain provider is England-only; coverage must still be checked.")
    try:
        transformer=accurate_transformer()
        if transformer is None:return result
        x0,y0,x1,y1 = transformer.transform_bounds(*b,densify_pts=41,errcheck=True)
        if not all(math.isfinite(v) for v in (x0,y0,x1,y1)):
            return result
    except Exception:
        return result
    grid = [math.floor(x0/16)*16,math.floor(y0/16)*16,math.ceil(x1/16)*16,math.ceil(y1/16)*16]
    width,height = grid[2]-grid[0],grid[3]-grid[1]
    if width <= 0 or height <= 0 or width>4000 or height>4000 or width*height > MAX_AREA:
        return dict(result, status="rejected", reason="Chunk-aligned extent exceeds 4 km².")
    return dict(result,status="planned",reason="Aligned extent includes chunk-edge padding. Public terrain coverage is checked during generation.",
                bounds_bng=grid,width_m=width,height_m=height,chunks=width*height//256,aligned_area_m2=width*height)

def provider_config():
    # No public geocoding or tile service is enabled by default.
    tile = os.environ.get("VOXEL_STUDIO_TILE_URL","").strip()
    parsed = urlsplit(tile)
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password or not all(x in tile for x in ("{z}","{x}","{y}")):
        tile = ""
    if tile and not os.environ.get("VOXEL_STUDIO_MAP_ATTRIBUTION","").strip():
        tile = ""
    return {"tile_url":tile,"map_attribution":os.environ.get("VOXEL_STUDIO_MAP_ATTRIBUTION","") if tile else "",
            "search_enabled":bool(search_endpoint())}

def search_endpoint():
    endpoint=os.environ.get("VOXEL_STUDIO_GEOCODER_URL","").strip()
    p=urlsplit(endpoint)
    if p.scheme != "https" or not p.netloc or p.username or p.password or p.query or p.fragment:
        return ""
    return endpoint

def search(query):
    global LAST
    endpoint=search_endpoint()
    if not endpoint:
        raise ValueError("Configure a licensed Nominatim-compatible geocoder first.")
    if not isinstance(query,str) or not 3 <= len(query.strip()) <= 160:
        raise ValueError("Enter 3–160 characters.")
    q=" ".join(query.split())
    key=(endpoint,q.casefold())
    with LOCK:
        now=time.monotonic()
        if key in CACHE and now-CACHE[key][0] < 86400:
            return CACHE[key][1]
        if now-LAST < 1.1:
            raise ValueError("Search rate limit; retry shortly.")
        LAST=now
        req=Request(endpoint+"?"+urlencode({"q":q,"format":"jsonv2","limit":5}),headers={"User-Agent":"VoxelMapperStudio-dev/0.2 (https://github.com/CyanGdEv/Voxel-Mapping-V3)"})
        with urlopen(req,timeout=10) as response:
            raw=response.read(262145)
        if len(raw)>262144:raise ValueError("Search response exceeded limit.")
        data=json.loads(raw)
        if not isinstance(data,list):raise ValueError("Invalid geocoder response.")
        out=[]
        for item in data[:5]:
            try:
                lat,lon=float(item["lat"]),float(item["lon"])
                s,n,w,e=map(float,item["boundingbox"])
                b=validate_bounds([w,s,e,n])
                if not math.isfinite(lat) or not math.isfinite(lon) or not -85<=lat<=85 or not -180<=lon<=180:continue
                out.append({"name":str(item["display_name"])[:300],"lat":lat,"lon":lon,"bounds":list(b)})
            except (KeyError,TypeError,ValueError):continue
        if len(CACHE)>=128:CACHE.pop(next(iter(CACHE)))
        CACHE[key]=(time.monotonic(),out)
        return out
