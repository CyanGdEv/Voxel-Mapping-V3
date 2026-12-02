"""Surface-constrained, same-level network continuation over fixed paving."""
from collections import Counter,defaultdict
import numpy as np

# OS NGD Path Link surfacetypevalue exact documented labels.
# Broad surface types never generate a precise material assignment by themselves.
SURFACE={"made sealed":1,"made unsealed":2,"unmade":3}
FAMILIES={1:{1,2,3,4,5,6,8,9,10,11,12,13,16,17,18,20,21,22,23,24,25,26,27,28,29},
          2:{7,14,19},3:{15,30}}
LOOKUP=np.zeros((5,31),bool);LOOKUP[0,1:]=True
for group,codes in FAMILIES.items():LOOKUP[group,list(codes)]=True

def group(value):
    return SURFACE.get(" ".join(str(value or "").lower().split()),0)

def edge_slices():
    return [(np.s_[1:,:],np.s_[:-1,:]),(np.s_[:,1:],np.s_[:,:-1])]

def polygon_constraints(areas,ngd,ids):
    """Interior matched link lengths identify polygon surface constraints.
    Link crossings are supported only by one continuous mapped network feature,
    not polygon proximity or a shared broad surface type alone.
    """
    from shapely.geometry import shape
    from shapely.strtree import STRtree
    kinds=np.zeros(len(areas)+1,np.uint8);geoms=[];keys=[]
    for i,f in enumerate(areas,1):
        p=f["properties"];term=str(p.get("DescriptiveTerm","")).lower()
        group_name=str(p.get("DescriptiveGroup","")).lower()
        if any(w in term for w in ("bridge","tunnel","steps","stair","footbridge","roofed")):continue
        # Deliberately keep plazas/general surfaces out of cross-polygon links.
        if "path" in group_name:kinds[i]=1
        elif "road or track" in group_name:kinds[i]=2
        if not kinds[i]:continue
        g=shape(f["geometry"])
        if not g.is_valid or g.is_empty or g.geom_type not in ("Polygon","MultiPolygon"):continue
        geoms.append(g);keys.append(i)
    groups=defaultdict(set);pairs=set();matched=0
    if geoms:
        tree=STRtree(geoms)
        for role,kind in (("pathlink",1),("roadlink",2)):
            for f in ngd.get(role,[]):
                p=f["properties"]
                if p.get("startgradeseparation")!=0 or p.get("endgradeseparation")!=0:continue
                g=shape(f["geometry"])
                if g.geom_type!="LineString" or not g.is_valid or g.is_empty or g.length<4:continue
                surface=group(p.get("surfacetype"))
                # Roadlink has no Path Link surface-type guarantee. No invented sealed tag.
                if role!="pathlink":surface=0
                hits=[]
                for j in tree.query(g):
                    i=keys[int(j)]
                    if kinds[i]!=kind:continue
                    poly=geoms[int(j)]
                    if poly.buffer(-.2).intersection(g).length<2:continue
                    hits.append((i,poly))
                    if surface:groups[i].add(surface)
                if hits:matched+=1
                # Shared route AND an actual crossing of the common edge,
                # with at least 1 m of boundary contact. Tangencies don't count.
                for n,(a,pa) in enumerate(hits):
                    for b,pb in hits[n+1:]:
                        common=pa.boundary.intersection(pb.boundary)
                        if common.length>=1 and common.intersects(g):
                            pairs.add((min(a,b),max(a,b)))
    table=np.zeros(len(areas)+1,np.uint8)
    for i,s in groups.items():table[i]=next(iter(s)) if len(s)==1 else 4
    grid=table[ids]
    return grid,pairs,{"matched_network_links":matched,"candidate_connections":len(pairs),"constraint_polygons":int((table!=0).sum()),"conflicting_constraint_polygons":int((table==4).sum()),
      "constraint_cells":{name:int((grid==i).sum()) for name,i in [("made_sealed",1),("made_unsealed",2),("unmade",3),("conflicting",4)]}}

def propagate(labels,ids,paths,blocked,constraints,terrain,pairs,*,max_distance=48,maximum_step=.75):
    """Simultaneous 4-neighbour propagation from original evidence only.
    No geometry changes; boundaries need a mapped route crossing and compatible
    surface families. Distances never reset when crossing polygon boundaries.
    """
    if any(a.shape!=labels.shape for a in (ids,paths,blocked,constraints,terrain)):raise ValueError("Unaligned connected material inputs")
    if not 1<=max_distance<=64 or np.any(constraints>4) or np.any(labels>30):raise ValueError("Invalid propagation settings")
    eligible=paths&(ids>0)&~blocked&np.isfinite(terrain)&(constraints!=4)
    source=eligible&(labels!=0)&LOOKUP[constraints,labels]
    out=labels.copy();front=np.where(source,labels,0).astype(np.uint8)
    dist=np.full(labels.shape,255,np.uint8);dist[labels!=0]=0
    crossed=np.zeros_like(paths);ties=np.zeros_like(paths)
    # Only allow an edge between eligible cells and a confirmed polygon pair.
    # Numeric encoding avoids Python per-cell iteration.
    factor=int(ids.max())+1
    allowed_codes=np.array([a*factor+b for a,b in sorted(pairs)],np.int64)
    directions=[]
    for a,b in edge_slices():
        ida,idb=ids[a],ids[b];ca,cb=constraints[a],constraints[b]
        same=ida==idb
        pair=np.minimum(ida,idb).astype(np.int64)*factor+np.maximum(ida,idb)
        compatible=(ca==0)|(cb==0)|(ca==cb)
        boundary=(~same)&np.isin(pair,allowed_codes)&compatible
        edges=eligible[a]&eligible[b]&(same|boundary)&(np.abs(terrain[a]-terrain[b])<=maximum_step)
        directions.extend([(a,b,edges,~same),(b,a,edges,~same)])
    for step in range(1,max_distance+1):
        if not front.any():break
        nxt=np.zeros_like(out);n_cross=np.zeros_like(paths);disagree=np.zeros_like(paths)
        available=eligible&(out==0)&~ties
        for a,b,edges,boundary in directions:
            incoming=front[b];current=nxt[a]
            candidate=available[a]&edges&(incoming!=0)&LOOKUP[constraints[a],incoming]
            disagree[a]|=candidate&(current!=0)&(current!=incoming)
            use_cross=crossed[b]|boundary
            # At equal distance prefer the same-polygon support over cross-polygon support for identical labels.
            n_cross[a][candidate&(current==0)]=use_cross[candidate&(current==0)]
            both=candidate&(current==incoming)
            n_cross[a][both]&=use_cross[both]
            current[candidate]=incoming[candidate]
        ties|=disagree;use=(nxt!=0)&~ties
        if not use.any():break
        out[use]=nxt[use];dist[use]=step;crossed[use]=n_cross[use]
        front=np.where(use,nxt,0).astype(np.uint8)
    filled=(labels==0)&(out!=0)
    return out,dist,crossed,ties,{"filled_cells":int(filled.sum()),"cross_polygon_cells":int((filled&crossed).sum()),
      "same_polygon_cells":int((filled&~crossed).sum()),"equal_distance_conflicts":int(ties.sum()),
      "incompatible_existing_seeds":int((eligible&(labels!=0)&~source).sum()),"maximum_support_distance_m":max_distance,
      "maximum_adjacent_elevation_difference_m":maximum_step,"unresolved_eligible_cells":int((eligible&(out==0)).sum())}
