"""Fit the reference-inspired hybrid renderer to actual park crown envelopes.

Individual stems, species and branches remain inferred. The observed columns
and upper elevation are hard spatial limits; no replacement with v4 on failure.
"""
from collections import Counter
import math
import numpy as np
from scipy.ndimage import distance_transform_edt
from voxel_mapper.crown_quality import footprint_quality,shape_quality
from voxel_mapper.metric_forest import connected_to_root
from voxel_mapper.hybrid_tree import generate

def fit_measured(target,zone,ground,surface,*,seed=7310,blocked=None,headroom=None,observed_bottom=None):
    zone=np.asarray(zone,bool);h,w=zone.shape
    blocked=np.zeros_like(zone) if blocked is None else np.asarray(blocked,bool)
    paths=np.zeros_like(zone) if headroom is None else np.asarray(headroom,bool)
    valid=zone&~blocked&np.isfinite(surface)
    top=np.full(zone.shape,-32768,np.int32);top[valid]=np.rint(surface[valid]).astype(np.int32)-1
    valid&=(top>=ground+2)
    stems=valid&~paths
    zz,xx=np.where(stems)
    if not len(xx):return {},{"status":"withheld_no_safe_stem","style":"hybrid_measured_v1"}
    pz,px=np.where(valid);peak=int(top[valid].max());edge=distance_transform_edt(np.pad(valid,1))[1:-1,1:-1]
    # Prefer a central, high enough, grounded stem; consider a second candidate
    # when a crooked template cannot reach the measured apex.
    score=.4*((xx-px.mean())**2+(zz-pz.mean())**2)+.3*((xx-target["x"])**2+(zz-target["z"])**2)-2*edge[zz,xx]**2+.8*(peak-top[zz,xx])
    order=np.argsort(score,kind="stable")
    best=None;reason="withheld_hybrid_fit"
    for attempt,j in enumerate(order[:2]):
        x,z=int(xx[j]),int(zz[j]);base=int(ground[z,x])+1;H=peak-base+1
        if not 3<=H<=64:reason="withheld_size_outside_algorithm_range";continue
        q=footprint_quality(valid,H)
        if not q["plausible"] or (H>=6 and q["minor_span_m"]<2):
            reason="withheld_implausible_narrow_crown";continue
        root=(x,base,z)
        # Radius reaches the far edge of the asymmetric observed crown. The
        # exact measured mask still clips every candidate block.
        R=float(np.hypot(px-x,pz-z).max());W=max(3,2*math.ceil(R)+1)
        if W>65:reason="withheld_size_outside_algorithm_range";continue
        family="conifer" if H>=9 and q["equivalent_diameter_m"]/H<.62 else "broadleaf"
        def allowed(p):
            dx,dy,dz=p;ax,ay,az=x+dx,base+dy,z+dz
            return (0<=ax<w and 0<=az<h and valid[az,ax] and -64<=ay<=319
                and ground[az,ax]+1<=ay<=top[az,ax]
                and (not paths[az,ax] or ay>=ground[az,ax]+3)
                and (dy!=0 or ay==ground[az,ax]+1))
        peaks=np.flatnonzero(top[pz,px]==peak)
        k=int(peaks[np.argmin((px[peaks]-x)**2+(pz[peaks]-z)**2)])
        apex=(int(px[k]-x),H-1,int(pz[k]-z))
        if H>=6:
            raw,stats=generate(family,H,W,seed+attempt*1009,allowed=allowed,apex=apex,measured=True)
        else:
            # Small crowns get a compact log/fence stem and rounded leaves,
            # not a scaled-down mature tree or a large slab root system.
            raw={}
            for y in range(H-1):
                if not allowed((0,y,0)):break
                raw[(0,y,0)]="oak_log" if y==0 else "oak_fence"
            for dx,dz in ((1,0),(0,1),(-1,0),(0,-1)):
                if allowed((dx,0,dz)):raw[(dx,0,dz)]="oak_slab";break
            for dy in range(1,H):
                for dx in range(-2,3):
                    for dz in range(-2,3):
                        p=(dx,dy,dz)
                        if p not in raw and allowed(p) and (dx*dx+dz*dz)+(dy-(H-2))**2<=max(1.5,(H*.42)**2):
                            raw[p]="oak_leaves"
            raw=connected_to_root(raw,(0,0,0));stats={"branch_cluster_anchors":1}
        if not raw:continue
        b={(x+dx,base+dy,z+dz):n for (dx,dy,dz),n in raw.items()}
        # Lower raw-LiDAR observations guide nearby foliage. Add at most
        # two connected voxels per column, never a deep vertical curtain.
        if observed_bottom is not None:
            leaves={}
            for (ax,ay,az),n in b.items():
                if n.endswith("_leaves") and ((ax,az) not in leaves or ay<leaves[(ax,az)][0]):leaves[(ax,az)]=(ay,n)
            for (ax,az),(ay,n) in leaves.items():
                low=int(observed_bottom[az,ax])
                if low==32767:continue
                for yy in range(ay-1,max(ay-3,low-1),-1):
                    if not allowed((ax-x,yy-base,az-z)) or (ax,yy,az) in b:break
                    b[(ax,yy,az)]=n
        b=connected_to_root(b,root)
        if not b:continue
        actual=max(y for _,y,_ in b)-base+1
        quality=shape_quality(b,root,actual)
        if not quality["plausible"] or abs(H-actual)>1:continue
        leafcols={(ax,az) for (ax,ay,az),n in b.items() if n.endswith("_leaves")}
        if not leafcols:continue
        coverage=len(leafcols)/int(valid.sum())
        counts=Counter(b.values());leaves=sum(n for k,n in counts.items() if k.endswith("_leaves"))
        logs=sum(n for k,n in counts.items() if "_log" in k)
        fences=sum(n for k,n in counts.items() if k.endswith("_fence"));slabs=sum(n for k,n in counts.items() if k.endswith("_slab"))
        if not logs:continue
        row={"status":"procedural_tree_in_observed_envelope","style":"hybrid_measured_v1","family":family if H>=6 else "compact_young_tree",
            "origin_xyz":list(root),"target_height_blocks":H,"achieved_height_blocks":actual,
            "height_target_difference_m":actual-H,"observed_peak_top_difference_m":float(base+actual-np.max(surface[valid])),
            "target_crown_width_m":int(target["width_m"]),"achieved_width_m":int(max(np.ptp([p[0] for p in b])+1,np.ptp([p[2] for p in b])+1)),
            "blocks":len(b),"leaf_blocks":leaves,"wood_blocks":len(b)-leaves,"leaf_to_wood_ratio":leaves/max(1,len(b)-leaves),
            "crown_coverage":coverage,"generated_leaf_columns":len(leafcols),"observed_eligible_crown_columns":int(valid.sum()),
            "log_blocks":logs,"fence_blocks":fences,"slab_blocks":slabs,"branch_cluster_anchors":stats.get("branch_cluster_anchors",0),
            "shape_quality":quality,"branch_local_leaf_noise":stats.get("branch_local_leaf_noise",0.0),"seed":seed,"stem_verified":False,"species_verified":False,"branches_measured":False}
        if best is None or coverage>best[1]["crown_coverage"]:best=(b,row)
        if coverage>=.65:break
    return best if best is not None else ({},{"status":reason,"style":"hybrid_measured_v1"})
