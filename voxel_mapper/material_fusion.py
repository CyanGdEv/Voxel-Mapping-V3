"""Fit survey-local RGB/intensity models using explicitly reviewed spatial labels.
No pseudo-labels, no changes to mapped geometry, and no claims of field validation.
"""
import json
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.surface_palettes import LABELS

def read_rgb(root,bounds,shape):
    import rasterio
    from rasterio.transform import from_bounds
    path=root/"registered-rgb.tif";receipt=root/"registered-rgb.json"
    if not path.exists() and not receipt.exists():return None
    r=json.loads(receipt.read_text())
    if (r.get("schema")!="registered-material-rgb-v1" or r.get("bounds")!=list(bounds)
        or r.get("sha256")!=sha(path) or r.get("reviewed_registration") is not True
        or r.get("clean_untinted") is not True or not r.get("licence") or not r.get("observed_date")
        or not r.get("source_url")):raise ValueError("Unverified registered RGB")
    with rasterio.open(path) as ds:
        if ds.crs is None or ds.crs.to_epsg()!=27700 or ds.shape!=shape or ds.count!=3 or ds.dtypes!=("uint8",)*3 or ds.transform!=from_bounds(*bounds,shape[1],shape[0]):raise ValueError("RGB native grid mismatch")
        a=ds.read(masked=True);rgb=np.moveaxis(a.astype(np.float32).filled(np.nan),0,-1)
    return rgb

def features(rgb,values,surveys,paths):
    """Robust within-survey intensity normalization; no cross-survey equivalence."""
    from scipy.ndimage import uniform_filter
    rgb=np.asarray(rgb,dtype=np.float32);values=np.asarray(values,dtype=np.float32)
    if rgb.shape!=paths.shape+(3,) or values.shape!=paths.shape or surveys.shape!=paths.shape:raise ValueError("Unaligned fusion inputs")
    r,g,b=np.moveaxis(rgb,-1,0);lum=(r+g+b)/3
    valid=np.isfinite(rgb).all(2)&(lum>=45)&(lum<=220)&(rgb.max(2)<245)&~((g>r*1.08)&(g>b*1.08))
    known=valid&paths
    # Mask-aware texture; avoid calculating texture across polygon exteriors.
    weight=uniform_filter(known.astype(np.float32),3)
    gray=np.where(known,lum,0);mu=uniform_filter(gray,3)/np.maximum(weight,1e-6)
    sd=np.sqrt(np.maximum(0,uniform_filter(gray**2,3)/np.maximum(weight,1e-6)-mu**2))
    valid&=(weight>=.44)&(sd<=22)
    normalized=np.full(paths.shape,np.nan,np.float32)
    for sid in np.unique(surveys[surveys>0]):
        mask=(surveys==sid)&paths&np.isfinite(values)
        if mask.sum()<100:continue
        lo,hi=np.percentile(values[mask],[10,90])
        if hi-lo<1:continue
        normalized[mask]=(values[mask]-lo)/(hi-lo)
    f=np.stack([lum/255,(r-g)/255,(b-g)/255,sd/255,normalized],axis=-1)
    return f,valid&np.isfinite(f).all(2)&paths

def classify(rgb,values,surveys,reviewed,paths,labels,blocked,polygon_ids):
    from scipy.ndimage import binary_dilation
    from sklearn.ensemble import RandomForestClassifier
    from scipy.spatial import cKDTree
    if any(a.shape!=paths.shape for a in (reviewed,labels,blocked,polygon_ids)):raise ValueError("Fusion grid mismatch")
    f,valid=features(rgb,values,surveys,paths);eligible=valid&~blocked&(polygon_ids>0)
    output=np.zeros_like(labels);rows=[]
    # Hold out entire mapped polygons, never random neighbouring pixels.
    for sid in np.unique(surveys[surveys>0]):
        known=eligible&(surveys==sid)&(reviewed>0)
        groups=np.unique(polygon_ids[known]);row={"survey":int(sid),"status":"insufficient_calibration","assigned":0}
        rows.append(row)
        if len(groups)<8:continue
        hold_groups=groups[::3];hold=np.isin(polygon_ids,hold_groups)
        train=known&~hold&~binary_dilation(hold,iterations=3);test=known&hold
        codes=set(map(int,np.unique(reviewed[train])))&set(LABELS)
        # The original four classes must be supported; other classes are fitted
        # only if both partitions contain sufficient reviewed evidence.
        supported=[c for c in sorted(codes) if (train&(reviewed==c)).sum()>=100 and (test&(reviewed==c)).sum()>=30 and len(np.unique(polygon_ids[train&(reviewed==c)]))>=2]
        if not {1,2,3,4}<=set(supported):continue
        train&=np.isin(reviewed,supported);test&=np.isin(reviewed,supported)
        # Bound class samples and keep deterministic selection.
        indices=[]
        for c in supported:
            loc=np.flatnonzero(train&(reviewed==c));indices.extend(loc[::max(1,(len(loc)+4999)//5000)])
        flat=f.reshape(-1,f.shape[-1]);target=reviewed.ravel()
        xx=flat[indices];yy=target[indices]
        model=RandomForestClassifier(n_estimators=100,max_depth=12,min_samples_leaf=8,class_weight="balanced",n_jobs=2,random_state=47).fit(xx,yy)
        centre=np.median(xx,axis=0);scale=np.maximum(np.percentile(xx,75,axis=0)-np.percentile(xx,25,axis=0),.025)
        support=cKDTree((xx-centre)/scale)
        def predict(index):
            p=model.predict_proba(flat[index]);best=p.argmax(1);scores=p.max(1)
            margin=scores-np.partition(p,-2,axis=1)[:,-2]
            distance,_=support.query((flat[index]-centre)/scale)
            return np.where((scores>=.8)&(margin>=.2)&(distance<=2.5),model.classes_[best],0)
        test_idx=np.flatnonzero(test);pred=predict(test_idx);truth=target[test_idx]
        stats=[];passed=True
        for c in supported:
            hit=int(((pred==c)&(truth==c)).sum());n=int((pred==c).sum());actual=int((truth==c).sum())
            precision=hit/n if n else 0.;recall=hit/actual
            stats.append({"class":LABELS[c],"precision":precision,"recall":recall,"predicted":n,"reviewed":actual})
            if n<20 or precision<.8 or recall<.3:passed=False
        row.update(status="validated_candidate" if passed else "validation_failed",holdout_polygons=len(hold_groups),validation=stats,training_samples=len(indices),holdout_samples=len(test_idx))
        if not passed:continue
        candidates=np.flatnonzero(eligible&(surveys==sid)&(labels==0)&(reviewed==0))
        for start in range(0,len(candidates),50000):
            index=candidates[start:start+50000];output.ravel()[index]=predict(index)
        row["assigned"]=int((output[surveys==sid]!=0).sum())
    return output,{"surveys":rows,"eligible_sensor_cells":int(eligible.sum()),"assigned_cells":int((output!=0).sum()),"validation_scope":"held-out OS polygons; not independent field truth","confidence":"forest score is not a calibrated probability"}

def polygon_grid(path_areas,cells,paths):
    ids=np.zeros(paths.shape,np.int32);ambiguous=np.zeros(paths.shape,bool)
    from shapely.geometry import shape
    for i,f in enumerate(path_areas,1):
        if "bridge" in str(f["properties"].get("DescriptiveTerm","")).lower():continue
        g=shape(f["geometry"])
        if not g.is_valid or g.is_empty or g.geom_type not in ("Polygon","MultiPolygon"):continue
        z,x=cells(g,False);use=paths[z,x];z,x=z[use],x[use]
        ambiguous[z,x]|=ids[z,x]!=0;ids[z,x]=i
    ids[ambiguous]=0;return ids
