"""Measured ground-return density and local planar residuals from native LAZ.

One-pass float64 sufficient statistics per 1 m cell; no invented subcell
samples, no mixing survey tiles, no interpolation. Roughness is a sensor-
scale residual, not a direct material identifier or physical microtexture.
"""
import numpy as np

class PlaneMoments:
    def __init__(self,size):
        self.m=np.zeros((9,size),np.float64)
    def add(self,index,x,y,z):
        # x/y are fractional metre coordinates in each cell; z is metres.
        # Local centering prevents cancellation from large BNG coordinates.
        for i,v in enumerate((x,y,z,x*x,y*y,z*z,x*y,x*z,y*z)):
            np.add.at(self.m[i],index,v)
    def finish(self,counts):
        result=np.full(counts.shape,np.nan,np.float32)
        eligible=np.flatnonzero(counts>=6)
        # Solve centered 2x2 least squares in bounded slices.
        for start in range(0,len(eligible),100000):
            ids=eligible[start:start+100000];n=counts[ids].astype(np.float64)
            x,y,z,xx,yy,zz,xy,xz,yz=self.m[:,ids]/n
            a=xx-x*x;b=xy-x*y;c=yy-y*y
            u=xz-x*z;v=yz-y*z;var=zz-z*z
            disc=np.sqrt(np.maximum(0,(a-c)**2+4*b*b))
            eig=(a+c-disc)/2;det=a*c-b*b
            good=(eig>=.005)&(det>0)&np.isfinite(var)
            residual=np.full(len(ids),np.nan)
            residual[good]=var[good]-(c[good]*u[good]**2-2*b[good]*u[good]*v[good]+a[good]*v[good]**2)/det[good]
            good&=np.isfinite(residual)&(residual>=-1e-7)
            result[ids[good]]=np.sqrt(np.maximum(0,residual[good]))
        return result

def read_features(root,bounds,shape):
    import json
    from voxel_mapper.lidar_calibration import read_grid
    from voxel_mapper.public_evidence import sha
    receipt=root/'intensity-receipt.json'
    if not receipt.exists():return None
    r=json.loads(receipt.read_text())
    if r.get('status')!='available' or r.get('surface_feature_schema')!='ground-plane-moments-v1':return None
    if r.get('bounds')!=list(bounds):raise ValueError('Surface feature extent mismatch')
    paths=[root/'ground-return-density.tif',root/'ground-plane-roughness.tif',root/'ground-intensity-survey.tif']
    for p,k in zip(paths,('density_sha256','roughness_sha256','survey_sha256')):
        if sha(p)!=r[k]:raise ValueError('Surface feature checksum mismatch')
    density=read_grid(paths[0],bounds,shape);roughness=read_grid(paths[1],bounds,shape);ids=read_grid(paths[2],bounds,shape,index=True)
    if np.any(ids>len(r['tiles'])) or not np.array_equal(np.isfinite(density),ids!=0) or np.any(np.isfinite(density)&((density<2)|(density!=np.floor(density)))) or np.any(np.isfinite(roughness)&((density<6)|~np.isfinite(density)|(roughness<0))):raise ValueError('Surface feature validity mismatch')
    return density,roughness,ids

def unresolved_audit(labels,paths,polygons,constraints,blocked,density=None,roughness=None):
    """Rank unresolved regions without exposing premium geometry in public logs."""
    if any(a.shape!=paths.shape for a in (labels,polygons,constraints,blocked)):raise ValueError('Unaligned gap audit')
    missing=paths&(labels==0);eligible=missing&~blocked&(polygons>0)&(constraints!=4)
    density_ok=np.zeros_like(paths) if density is None else np.isfinite(density)
    rough_ok=np.zeros_like(paths) if roughness is None else np.isfinite(roughness)
    # 0 not unresolved; 1 needs sensor data; 2 intensity/density only;
    # 3 density+roughness available; 4 blocked/ambiguous (review geometry).
    priority=np.zeros_like(labels);priority[missing]=4;priority[eligible]=1
    priority[eligible&density_ok]=2;priority[eligible&density_ok&rough_ok]=3
    total=int(missing.sum())
    rows=[]
    for code in range(1,5):
        rows.append({'category':code,'cells':int((priority==code).sum())})
    # 64m tiles are workload hints, not new labels or geometries.
    tiles=[]
    for z in range(0,paths.shape[0],64):
        for x in range(0,paths.shape[1],64):
            a=priority[z:z+64,x:x+64];n=int((a!=0).sum())
            if n:tiles.append({'row':z,'column':x,'unresolved_cells':n,'sensor_ready_cells':int((a==3).sum()),'sensor_missing_cells':int((a==1).sum()),'manual_review_cells':int((a==4).sum())})
    tiles.sort(key=lambda a:(-a['unresolved_cells'],a['row'],a['column']))
    return priority,{'unresolved_cells':total,'eligible_cells':int(eligible.sum()),'categories':rows,'density_observed_unresolved':int((missing&density_ok).sum()),'roughness_observed_unresolved':int((missing&rough_ok).sum()),'priority_tiles':tiles,'material_assignments':0}
