"""Reproducibly generate the explicitly versioned regional derivative.
Run with --check to verify exact source transformation without writing.
"""
import argparse
from pathlib import Path

HEADER="\"\"\"Generated regional-only derivative of Phase 55 prepare and chunk_volume.\n\nSource: tools/generate_surveyed_park.py at pinned Phase 55 identity.\nRegenerate only via tools/build_regional_variant.py. Original source untouched.\n\"\"\"\nimport json\nfrom pathlib import Path\nfrom collections import Counter\nimport numpy as np\nfrom tools.generate_surveyed_park import NAMES,ID,RECIPES,PALETTES,apply_surface_palettes,is_bridge_feature,quantized_roof,sha\nfrom .regional_patterns import POLICY,pattern_origin,global_pattern\n\n"
EDITS=[
  [
    "    offset=-32;ground=height_indices(terrain,offset);zz,xx=np.indices((h,w));rng=((xx.astype(np.int64)*73856093)^(zz.astype(np.int64)*19349663)^171)%100",
    "    origin=pattern_origin(config['bounds_bng'],list(tf)[:6],(h,w),str(crs))\n    offset=-32;ground=height_indices(terrain,offset);zz,xx=np.indices((h,w));rng=global_pattern(xx,zz,origin)"
  ],
  [
    "    for dz,dx in [(1,0),(-1,0),(0,1),(0,-1)]:rise|=(np.roll(ground,(dz,dx),(0,1))-ground==1)&np.roll(paths,(dz,dx),(0,1))",
    "    for dz,dx in [(1,0),(-1,0),(0,1),(0,-1)]:\n        adjacent=(np.roll(ground,(dz,dx),(0,1))-ground==1)&np.roll(paths,(dz,dx),(0,1))\n        if dz==1:adjacent[0,:]=False\n        if dz==-1:adjacent[-1,:]=False\n        if dx==1:adjacent[:,0]=False\n        if dx==-1:adjacent[:,-1]=False\n        rise|=adjacent"
  ],
  [
    "    if guide_report is not None:\n        metadata['construction_guides']",
    "    metadata['regional_pattern_policy']=POLICY\n    metadata['regional_pattern_origin']=list(origin)\n    if guide_report is not None:\n        metadata['construction_guides']"
  ],
  [
    "def chunk_volume(a,cx,cz,base):",
    "def chunk_volume(a,cx,cz,base,*,origin):"
  ],
  [
    "wall_block(cx*16+lx,yy,cz*16+lz)",
    "wall_block(origin[0]+cx*16+lx,yy,origin[1]+cz*16+lz)"
  ],
  [
    "[(cx*16+lx+yy+cz*16+lz)%3]",
    "[(origin[0]+cx*16+lx+yy+origin[1]+cz*16+lz)%3]"
  ],
  [
    "wall_block(cx*16+lx,yy,cz*16+lz)",
    "wall_block(origin[0]+cx*16+lx,yy,origin[1]+cz*16+lz)"
  ]
]
def derive(source):
    start=source.index("def prepare(")
    end=source.index("def export(",source.index("def chunk_volume("))
    variant=source[start:end]
    for old,new in EDITS:
        if old not in variant:raise ValueError("Pinned regional adaptation anchor missing")
        variant=variant.replace(old,new,1)
    if "wall_block(cx*16+lx" in variant:raise ValueError("Unadapted wall pattern")
    return HEADER+variant

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--check",action="store_true");a=p.parse_args()
    root=Path(__file__).resolve().parents[1]
    result=derive((root/"tools/generate_surveyed_park.py").read_text(encoding="utf-8"))
    target=root/"voxel_mapper/studio/regional_variant.py"
    if a.check:
        if target.read_text(encoding="utf-8")!=result:raise SystemExit("Regional derivative differs from reviewed transformation.")
    else:target.write_text(result,encoding="utf-8")
if __name__=="__main__":main()
