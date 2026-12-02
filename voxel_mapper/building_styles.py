"""Source-tagged building material rendering without modifying shell geometry."""
from collections import Counter
import numpy as np
from shapely.geometry import shape

WALLS = {
    "brick": "brick_block", "stone": "stone_bricks",
    "wood": "oak_planks", "timber": "oak_planks",
    "concrete": "light_gray_concrete", "glass": "glass",
}
ROOFS = {
    "brick": ("brick_block", "brick_slab"),
    "roof_tiles": ("brick_block", "brick_slab"),
    "tile": ("brick_block", "brick_slab"),
    "stone": ("stone", "normal_stone_slab"),
    "slate": ("stone", "normal_stone_slab"),
    "wood": ("oak_planks", "oak_slab"),
    "timber": ("oak_planks", "oak_slab"),
}
def material_key(value):
    return str(value or "").strip().lower()

def build_styles(areas, building_rows, arrays, cells, block_ids):
    """Reuse the exact shell rasteriser; overlapping footprint ownership is withheld."""
    grid=arrays["ground_y"].shape
    owner_count=np.zeros(grid,np.uint16)
    buildings=[]
    accepted={str(row["TOID"]) for row in building_rows
              if row["status"]=="complete_inferred_envelope"}
    for feature in areas:
        p=feature["properties"]
        if "Building" not in str(p.get("DescriptiveGroup")) or "bridge" in str(p.get("DescriptiveTerm")).lower():
            continue
        geometry=shape(feature["geometry"])
        if geometry.is_empty or not geometry.is_valid:
            continue
        z,x=cells(geometry)
        bz,bx=cells(geometry.boundary,True)
        if not len(x):
            continue
        # The same building may claim both interior and boundary. Count once.
        flat=np.unique(np.concatenate((z*grid[1]+x,bz*grid[1]+bx)))
        owner_count.ravel()[flat]+=1
        buildings.append((p,z,x,bz,bx))
    wall=np.zeros(grid,np.uint16)
    roof=np.zeros(grid,np.uint16)
    half=np.zeros(grid,np.uint16)
    report=[]
    for p,z,x,bz,bx in buildings:
        identity=str(p["TOID"])
        tags=p.get("source_tags") or {}
        wm=material_key(tags.get("building:material"))
        rm=material_key(tags.get("roof:material"))
        if not wm and not rm:
            continue
        row={"id":identity,"wall_tag":wm,"roof_tag":rm,
             "wall_columns":0,"roof_columns":0}
        report.append(row)
        if identity not in accepted:
            row["status"]="no_supported_shell"
            continue
        if wm in WALLS:
            good=(owner_count[bz,bx]==1)&(arrays["wall_top"][bz,bx]!=-32768)&(arrays["boundary_top"][bz,bx]==-32768)
            wall[bz[good],bx[good]]=block_ids[WALLS[wm]]
            row["wall_columns"]=int(good.sum())
        if rm in ROOFS:
            full,slab=ROOFS[rm]
            good=(owner_count[z,x]==1)&(arrays["roof_y"][z,x]!=-32768)
            roof[z[good],x[good]]=block_ids[full]
            half[z[good],x[good]]=block_ids[slab]
            row["roof_columns"]=int(good.sum())
        row["status"]="styled" if row["wall_columns"] or row["roof_columns"] else "unsupported_or_ambiguous"
    return {"style_wall":wall,"style_roof":roof,"style_roof_half":half}, {
        "counts":dict(Counter(r["status"] for r in report)),
        "wall_columns":int(np.count_nonzero(wall)),
        "roof_columns":int(np.count_nonzero(roof)),
        "features":report,
        "limitations":["Materials are explicit source tags rendered using approximate Minecraft palettes.",
                       "Unknown materials and ambiguous overlapping footprints remain unchanged.",
                       "No windows, doors, interiors or roof geometry inferred by this pass."]}

def apply_styles(volume, arrays, sl, start, ids):
    """Only recolour existing shell blocks; never create or remove occupied cells."""
    sw=arrays["style_wall"][sl].T
    sr=arrays["style_roof"][sl].T
    sh=arrays["style_roof_half"][sl].T
    for x,z in zip(*np.where(sw)):
        col=volume[x,:,z]
        col[col==ids["gray_wool"]]=sw[x,z]
    for x,z in zip(*np.where(sr)):
        y=int(arrays["roof_y"][sl].T[x,z])-start
        low=int(arrays["seam_low"][sl].T[x,z])-start
        if not 0<=low<=y<volume.shape[1]:
            raise ValueError("Invalid styled roof bounds")
        seam=volume[x,low:y,z]
        seam[seam==ids["white_wool"]]=sr[x,z]
        expected=ids["white_wool_slab"] if arrays["roof_half"][sl].T[x,z] else ids["white_wool"]
        if volume[x,y,z]!=expected:
            raise ValueError("Styled roof does not match baseline")
        volume[x,y,z]=sh[x,z] if expected==ids["white_wool_slab"] else sr[x,z]
