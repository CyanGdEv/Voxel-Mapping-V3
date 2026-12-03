"""Mapped park furniture: deterministic, atomic, explicitly inferred block models."""
from collections import Counter
import math
import numpy as np

SUPPORTED = {
    ("amenity", "bench"): "bench",
    ("leisure", "picnic_table"): "picnic_table",
    ("amenity", "picnic_table"): "picnic_table",
    ("highway", "street_lamp"): "lamp",
    ("barrier", "bollard"): "bollard",
    ("amenity", "waste_basket"): "bin",
}

def kind_for(tags):
    if any(tags.get(k) not in (None, "", "no", "0") for k in ("disused", "abandoned", "demolished", "proposed", "construction", "indoor", "bridge", "tunnel", "covered")):
        return None
    return next((kind for (key, value), kind in SUPPORTED.items()
                 if tags.get(key) == value), None)

def template(kind):
    """Local (along, up, away) offsets: deliberately generic, not measured shape."""
    if kind == "bench":
        return [(i, 1, 0, "oak_slab") for i in (0, 1)] + [
            (i, 1, 1, "oak_log") for i in (0, 1)]
    if kind == "picnic_table":
        return [(0, 1, 0, "oak_fence"), (0, 2, 0, "oak_slab"),
                (0, 1, -1, "oak_slab"), (0, 1, 1, "oak_slab")]
    if kind == "lamp":
        return [(0, y, 0, "oak_fence") for y in (1, 2, 3)] + [(0, 4, 0, "glowstone")]
    if kind == "bollard":
        return [(0, 1, 0, "stone_bricks")]
    if kind == "bin":
        return [(0, 1, 0, "gray_wool")]
    raise ValueError("Unsupported detail kind")

def plan_details(arrays, features, transform, block_ids, occupied):
    """Features have id, projected x/z coordinates (easting/northing), and OSM tags.

    Keep mapped anchors fixed. All template voxels must be empty, on level,
    non-travel ground, and outside building/water/boundary/step columns.
    Orientation derives from nearby mapped paving; no unobserved objects are spawned.
    occupied(x,y,z) reads the composed baseline (including trees and roofs).
    """
    ground = np.asarray(arrays["ground_y"])
    h, w = ground.shape
    if h % 16 or w % 16:
        raise ValueError("Chunk-aligned grid required")
    a, b, c, d, e, f = map(float, transform)
    if (a, b, d, e) != (1, 0, 0, -1):
        raise ValueError("North-up one-metre grid required")
    names = ("grass_block", "dirt", "coarse_dirt", "dirt_with_roots")
    allowed = np.isin(arrays["ground_material"], [block_ids[n] for n in names])
    paths = np.isin(arrays["surface_classes"], [3, 4])
    blocked = paths | (arrays["surface_classes"] == 5) | ~allowed
    for key in ("roof_y", "wall_top", "boundary_top"):
        blocked |= arrays[key] != -32768
    blocked |= arrays["step_slabs"].astype(bool)
    placed, decisions = {}, []
    seen = set()
    for feature in sorted(features, key=lambda p: str(p["id"])):
        identity = str(feature["id"])
        if identity in seen:
            raise ValueError("Duplicate mapped feature id: " + identity)
        seen.add(identity)
        tags = feature["tags"]
        kind = kind_for(tags)
        if kind is None:
            continue
        row = {"id": identity, "kind": kind, "source_tags": tags,
               "geometry": "generic_inferred_template", "anchor": None}
        decisions.append(row)
        east, north = float(feature["east"]), float(feature["north"])
        if not math.isfinite(east) or not math.isfinite(north):
            row["status"] = "invalid_coordinate"
            continue
        x, z = math.floor(east-c), math.floor(f-north)
        row["anchor"] = [x, z]
        if not (0 <= x < w and 0 <= z < h):
            row["status"] = "outside_grid"
            continue
        # Choose nearest path cell within eight metres, tie-break by coordinates.
        # Use a cardinal away direction so seats face the path.
        neighbours = [( (px-x)**2+(pz-z)**2, pz, px)
                      for pz in range(max(0,z-8), min(h,z+9))
                      for px in range(max(0,x-8), min(w,x+9))
                      if paths[pz,px] and 0 < (px-x)**2+(pz-z)**2 <= 64]
        if not neighbours:
            row["status"] = "no_nearby_path"
            continue
        _, pz, px = min(neighbours)
        dx, dz = x-px, z-pz
        ax, az = ((1 if dx>0 else -1), 0) if abs(dx)>=abs(dz) else (0, (1 if dz>0 else -1))
        y = int(ground[z,x])
        proposed = {}
        for along, up, away, name in template(kind):
            p = (x-az*along+ax*away, y+up, z+ax*along+az*away)
            proposed[p] = block_ids[name]
        reason = None
        for xx, yy, zz in proposed:
            if not (0<=xx<w and 0<=zz<h and -64<=yy<=319):
                reason = "outside_world"; break
            if blocked[zz,xx] or int(ground[zz,xx]) != y:
                reason = "protected_or_uneven_ground"; break
            if (xx,yy,zz) in placed or occupied(xx,yy,zz):
                reason = "native_collision"; break
        if reason:
            row["status"] = reason
            continue
        placed.update(proposed)
        row.update(status="placed_inferred", cells=len(proposed), facing=[-ax,-az])
    # Same chunk-local sparse representation as forest layer.
    cols = w//16
    chunk = lambda p: (p[2]//16)*cols+p[0]//16
    ordered = sorted(placed, key=lambda p: (chunk(p),p))
    offsets = np.zeros((h//16)*cols+1,dtype=np.int64)
    for p in ordered:
        offsets[chunk(p)+1] += 1
    np.cumsum(offsets,out=offsets)
    payload = {"detail_xyz":np.asarray(ordered,dtype=np.int32).reshape(-1,3),
               "detail_block":np.asarray([placed[p] for p in ordered],dtype=np.uint16),
               "detail_chunk_offsets":offsets}
    return payload, {"counts":dict(Counter(row["status"] for row in decisions)),
                     "placed_voxels":len(placed), "features":decisions,
                     "limitations":["Mapped OSM positions only; shapes, direction and dimensions are inferred.",
                                    "No path, roof, water, wall, vegetation or baseline block is changed.",
                                    "Generic visual proxies, not measured furniture or verified Minecraft-client appearance."]}
