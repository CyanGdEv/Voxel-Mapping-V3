"""Survey-local non-RGB material candidates, with separate mapped-label provenance.

Intensity is not calibrated reflectance. Local intensity texture and 1m DTM
variation are context features, not measured sub-metre material roughness.
No inferred labels ever enter calibration; no weak asphalt expansion.
"""
import json
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.connected_materials import LOOKUP
from voxel_mapper.surface_palettes import LABELS

def read_grid(path,bounds,shape,*,index=False):
    import rasterio
    from rasterio.transform import from_bounds
    with rasterio.open(path) as ds:
        if ds.crs is None or ds.crs.to_epsg()!=27700 or ds.shape!=shape or ds.count!=1 or ds.transform!=from_bounds(*bounds,shape[1],shape[0]):
            raise ValueError("Material sensor grid differs")
        return ds.read(1) if index else ds.read(1,masked=True).astype(np.float32).filled(np.nan)

def feature_grid(intensity,survey,terrain,eligible,sid):
    from scipy.ndimage import uniform_filter
    mask=eligible&(survey==sid)&np.isfinite(intensity)&np.isfinite(terrain)
    if mask.sum()<100:return None,mask
    lo,hi=np.percentile(intensity[mask],[10,90])
    if hi-lo<1:return None,mask
    norm=np.zeros(intensity.shape,np.float32)
    norm[mask]=(intensity[mask]-lo)/(hi-lo)
    weight=uniform_filter(mask.astype(np.float32),3)
    mu=uniform_filter(norm,3)/np.maximum(weight,1e-6)
    sd=np.sqrt(np.maximum(0,uniform_filter(norm**2,3)/np.maximum(weight,1e-6)-mu**2))
    # Local DTM gradient is scale-dependent contextual information.
    # NaN and insufficient same-survey neighbourhoods are withheld.
    gy,gx=np.gradient(terrain);slope=np.hypot(gx,gy)
    f=np.stack((norm,mu,sd,slope),axis=-1)
    return f,mask&(weight>=.44)&np.isfinite(f).all(2)

def classify(intensity,survey,terrain,visible,paths,polygons,constraints,labels,provenance,blocked):
    from scipy.ndimage import binary_dilation
    from scipy.spatial import cKDTree
    from sklearn.ensemble import RandomForestClassifier
    if any(a.shape!=paths.shape for a in (intensity,survey,terrain,visible,polygons,constraints,labels,provenance,blocked)):raise ValueError("Unaligned LiDAR calibration arrays")
    if np.any(labels>30) or np.any(constraints>4):raise ValueError("Unknown material or surface constraint")
    result=np.zeros_like(labels);rows=[]
    base=paths&(polygons>0)&~blocked&visible&(constraints!=4)
    # Prefer reviewed material observations if present. Mapped labels are weak
    # supervision; they are never promoted to reviewed or physical ground truth.
    for sid in np.unique(survey[survey>0]):
        f,valid=feature_grid(intensity,survey,terrain,base,sid)
        row={"survey":int(sid),"status":"insufficient_calibration","assigned_cells":0,"eligible_cells":int(valid.sum())}
        rows.append(row)
        if f is None:continue
        verified=valid&(provenance==2)&(labels!=0)&LOOKUP[constraints,labels]
        mapped=valid&(provenance==1)&(labels!=0)&LOOKUP[constraints,labels]
        reviewed=bool(verified.any())
        known=verified if reviewed else mapped
        row["calibration_basis"]="reviewed_only" if reviewed else "mapped_tags_only"
        row["available_samples"]={LABELS[int(c)]:int((known&(labels==c)).sum()) for c in np.unique(labels[known])}
        groups=np.unique(polygons[known])
        if len(groups)<9:continue
        hold_groups=groups[::3];hold=np.isin(polygons,hold_groups)
        train=known&~hold&~binary_dilation(hold,iterations=8)
        test=known&hold
        supported=[]
        for c in np.unique(labels[known]):
            tr=train&(labels==c);te=test&(labels==c)
            if tr.sum()>=80 and te.sum()>=30 and len(np.unique(polygons[tr]))>=3 and len(np.unique(polygons[te]))>=2:supported.append(int(c))
        row["supported_classes"]=[LABELS[c] for c in supported]
        if len(supported)<3:continue
        flat=f.reshape(-1,f.shape[-1]);target=labels.ravel();indices=[]
        for c in supported:
            loc=np.flatnonzero(train&(labels==c));indices.extend(loc[::max(1,(len(loc)+3999)//4000)])
        xx=flat[indices];yy=target[indices]
        model=RandomForestClassifier(n_estimators=120,max_depth=12,min_samples_leaf=8,class_weight="balanced",n_jobs=2,random_state=53).fit(xx,yy)
        centre=np.median(xx,axis=0);scale=np.maximum(np.percentile(xx,75,axis=0)-np.percentile(xx,25,axis=0),.025)
        trees={c:cKDTree((xx[yy==c]-centre)/scale) for c in supported}
        def predict(index):
            p=model.predict_proba(flat[index]);best=p.argmax(1);score=p.max(1)
            margin=score-np.partition(p,-2,axis=1)[:,-2];pred=model.classes_[best].astype(np.uint8)
            ok=(score>=(.85 if reviewed else .9))&(margin>=.25)
            for c in supported:
                positions=np.flatnonzero(ok&(pred==c))
                if len(positions):
                    distance,_=trees[c].query((flat[index[positions]]-centre)/scale)
                    ok[positions[distance>2.5]]=False
            pred[~ok]=0
            return pred
        # All known held-out classes are negatives, including unsupported ones.
        ti=np.flatnonzero(test);pred=predict(ti);truth=target[ti]
        stats=[];passing=[]
        for c in supported:
            n=int((pred==c).sum());hit=int(((pred==c)&(truth==c)).sum());actual=int((truth==c).sum())
            precision=hit/n if n else 0.;recall=hit/actual
            passed=n>=20 and precision>=(.8 if reviewed else .85) and recall>=.3
            stats.append({"class":LABELS[c],"precision":precision,"recall":recall,"predicted":n,"heldout":actual,"passed":passed})
            if passed and (reviewed or c not in (3,5,28)):passing.append(c)
        row.update(validation=stats,training_samples=len(indices),heldout_samples=len(ti),holdout_polygons=len(hold_groups),accepted_classes=[LABELS[c] for c in passing])
        if not passing:row["status"]="validation_abstained";continue
        candidate=valid&(labels==0)
        # Weak map calibration needs an explicit compatible NGD surface group.
        # Unmapped broad categories alone are never material labels.
        if not reviewed:candidate&=(constraints>0)&(constraints<4)
        ids=np.flatnonzero(candidate)
        for start in range(0,len(ids),50000):
            idx=ids[start:start+50000];pred=predict(idx)
            keep=np.isin(pred,passing)&LOOKUP[constraints.ravel()[idx],pred]
            result.ravel()[idx[keep]]=pred[keep]
        row.update(status="heldout_candidate",assigned_cells=int((result[survey==sid]!=0).sum()))
    return result,{"surveys":rows,"assigned_cells":int((result!=0).sum()),"validation_scope":"whole mapped polygons with eight-metre spatial guard; no independent physical accuracy claim"}

def resolve(source,bounds,paths,polygons,constraints,labels,provenance,blocked):
    """Independent raw and published intensity candidates. No cross-product averaging."""
    root=source/"materials";shape=paths.shape
    terrain=read_grid(source/"ea-dtm.tif",bounds,shape)
    canopy=read_grid(source/"ea-dsm.tif",bounds,shape)-terrain
    raw=np.zeros_like(labels);published=np.zeros_like(labels);report={}
    rpath=root/"intensity-receipt.json"
    if rpath.exists():
        r=json.loads(rpath.read_text());ip=root/"ground-intensity.tif";sp=root/"ground-intensity-survey.tif"
        if r.get("status")=="available":
            if r.get("bounds")!=list(bounds) or sha(ip)!=r["sha256"] or sha(sp)!=r["survey_sha256"]:raise ValueError("Raw calibration source mismatch")
            v=read_grid(ip,bounds,shape);sid=read_grid(sp,bounds,shape,index=True)
            raw,report["raw"]=classify(v,sid,terrain,np.ones(shape,bool),paths,polygons,constraints,labels,provenance,blocked)
    ep=root/"published-intensity-catalogue.json"
    if ep.exists():
        r=json.loads(ep.read_text());meta=r.get("published_raster")
        if meta:
            ip=root/"published-intensity.tif";sp=root/"published-survey.tif"
            if r.get("bounds")!=list(bounds) or sha(ip)!=meta["sha256"] or sha(sp)!=meta["survey_sha256"]:raise ValueError("Published calibration source mismatch")
            v=read_grid(ip,bounds,shape);sid=read_grid(sp,bounds,shape,index=True)
            # Published surface intensity can measure vegetation/objects. Limit
            # to near-ground DSM cells; this is a visibility proxy, not proof.
            visible=np.isfinite(canopy)&(canopy>=-.25)&(canopy<=.35)
            published,report["published"]=classify(v,sid,terrain,visible,paths,polygons,constraints,labels,provenance,blocked)
    disagreement=(raw!=0)&(published!=0)&(raw!=published)
    output=np.where(raw!=0,raw,published).astype(np.uint8);output[disagreement]=0
    report.update(assigned_cells=int((output!=0).sum()),conflicts_withheld=int(disagreement.sum()),both_products_agree=int(((raw==published)&(raw!=0)).sum()),raw_only=int(((raw!=0)&(published==0)).sum()),published_only=int(((published!=0)&(raw==0)).sum()),independent_corroboration=False)
    return output,report
