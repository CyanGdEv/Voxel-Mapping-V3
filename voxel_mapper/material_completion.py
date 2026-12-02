"""Bounded vectorised geodesic fill on fixed unambiguous mapped paving polygons."""
import numpy as np

def complete(labels,polygon_ids,paths,blocked,*,max_distance=24):
    if labels.ndim!=2 or any(a.shape!=labels.shape for a in (polygon_ids,paths,blocked)):
        raise ValueError("Aligned completion grids required")
    if not isinstance(max_distance,int) or not 1<=max_distance<=64 or np.any(labels>30):
        raise ValueError("Bounded valid material labels required")
    out=labels.copy()
    eligible=paths&(polygon_ids>0)&~blocked
    frontier=np.where(eligible,labels,0).astype(np.uint8)
    # Distance 255 means no supported path; conflict cells are not traversed.
    distance=np.full(labels.shape,255,np.uint8);distance[frontier!=0]=0
    ties=np.zeros(labels.shape,bool)
    shifts=[(np.s_[1:,:],np.s_[:-1,:]),(np.s_[:-1,:],np.s_[1:,:]),
            (np.s_[:,1:],np.s_[:,:-1]),(np.s_[:,:-1],np.s_[:,1:])]
    for step in range(1,max_distance+1):
        if not frontier.any():break
        next_label=np.zeros_like(out);disagree=np.zeros_like(ties)
        available=eligible&(out==0)&~ties
        for target,origin in shifts:
            incoming=frontier[origin];current=next_label[target]
            match=available[target]&(incoming!=0)&(polygon_ids[target]==polygon_ids[origin])
            disagree[target]|=match&(current!=0)&(current!=incoming)
            current[match]=incoming[match]
        ties|=disagree
        use=(next_label!=0)&~ties
        if not use.any():break
        out[use]=next_label[use];distance[use]=step
        frontier=np.where(use,next_label,0).astype(np.uint8)
    filled=(labels==0)&(out!=0)
    return out,distance,ties,{"filled_cells":int(filled.sum()),"withheld_equal_distance_conflicts":int(ties.sum()),"maximum_support_distance_m":max_distance,
        "unresolved_polygon_cells":int((eligible&(out==0)).sum()),"method":"four-neighbour wavefront; same polygon only; no recursive cross-polygon inference"}

def render_preview(path,labels,paths,provenance):
    """RGB appearance overview; magenta denotes unresolved paving, not a material."""
    import rasterio
    colors=np.array([(0,0,0),(165,77,56),(137,100,74),(65,68,72),(163,165,160),(111,112,110),(198,197,190),(170,152,122),(146,109,70),(189,155,107),(53,51,55),(148,149,143),(115,115,110),(201,177,130),(135,112,81),(81,133,54),(62,164,65),(132,88,61),(184,188,190),(218,194,143),(153,155,150),(68,74,80),(96,73,51),(163,118,101),(170,171,166),(150,108,77),(186,51,52),(57,86,177),(101,104,102),(127,131,129),(119,88,65)],np.uint8)
    rgb=colors[labels];rgb[paths&(labels==0)]=(230,40,190);rgb[~paths]=(24,30,25)
    # Inferred fills are deliberately darker than their seed appearance.
    inferred=np.isin(provenance,[5,6]);rgb[inferred]=(rgb[inferred].astype(np.float32)*.72).astype(np.uint8)
    with rasterio.open(path,"w",driver="PNG",width=labels.shape[1],height=labels.shape[0],count=3,dtype="uint8") as ds:ds.write(np.moveaxis(rgb,-1,0))
