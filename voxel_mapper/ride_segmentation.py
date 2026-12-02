"""Multi-class measured point segmentation; no geometry synthesis or promotion."""
import math
import numpy as np

ROLES=("ride_track","ride_support","ride_theming","ride_platform","queue_structure","building","vegetation","other")
REQUIRED={"ride_track","ride_support","ride_theming","vegetation"}
UNKNOWN=255
RADII=(.5,1.5,3.,5.)

def descriptors(xyz, hag=None, *, max_points=250000, neighbours=96):
    """Local covariance features in original E,N,ODN coordinates.

    Deduplicate exact coordinates for neighbourhood statistics. No provider LAS
    class, label, absolute location or synthetic points enter the descriptors.
    """
    from scipy.spatial import cKDTree
    xyz=np.asarray(xyz,dtype=np.float64)
    if xyz.ndim!=2 or xyz.shape[1]!=3 or not 1<=len(xyz)<=max_points or not np.isfinite(xyz).all():
        raise ValueError("Bounded finite Nx3 measured coordinates required")
    if not 8<=neighbours<=256:raise ValueError("Invalid neighbour cap")
    unique,inverse=np.unique(xyz,axis=0,return_inverse=True)
    local=unique-unique[0]
    tree=cKDTree(local);k=min(neighbours,len(local))
    names=["height_above_ground_m"]
    for radius in RADII:
        names.extend(f"{name}_{radius:g}m" for name in
            ("linearity","planarity","scattering","roughness","axis_vertical","normal_vertical",
             "horizontal_span","vertical_span","log_neighbour_count","neighbour_cap_reached"))
    out=np.full((len(unique),len(names)-1),np.nan,np.float32)
    support=np.zeros(len(unique),bool)
    for start in range(0,len(local),2048):
        sl=slice(start,start+2048)
        dist,index=tree.query(local[sl],k=k,distance_upper_bound=max(RADII))
        if k==1:dist=dist[:,None];index=index[:,None]
        near=local[np.minimum(index,len(local)-1)]-local[sl,None,:]
        for j,radius in enumerate(RADII):
            valid=dist<=radius;count=valid.sum(axis=1)
            mean=(near*valid[...,None]).sum(axis=1)/np.maximum(count[:,None],1)
            centred=(near-mean[:,None,:])*valid[...,None]
            cov=np.einsum("nki,nkj->nij",centred,centred)/np.maximum(count[:,None,None],1)
            values,vectors=np.linalg.eigh(cov);values=np.maximum(values,0)
            lo,mid,hi=values.T;den=np.maximum(hi,1e-12)
            span=np.max(np.where(valid[...,None],near,-np.inf),axis=1)-np.min(np.where(valid[...,None],near,np.inf),axis=1)
            f=np.column_stack([(hi-mid)/den,(mid-lo)/den,lo/den,np.sqrt(lo),
                np.abs(vectors[:,2,2]),np.abs(vectors[:,2,0]),np.hypot(span[:,0],span[:,1]),span[:,2],
                np.log1p(count),((count==k)&(k==neighbours)).astype(float)])
            f[count<4,:8]=np.nan
            out[sl,j*10:(j+1)*10]=f
            if radius==1.5:support[sl]=count>=4
    if hag is None:hag=np.full(len(xyz),np.nan)
    hag=np.asarray(hag,float)
    if hag.shape!=(len(xyz),) or np.isinf(hag).any():raise ValueError("Invalid ground context")
    return np.column_stack([hag,out[inverse]]).astype(np.float32),support[inverse],names

def reviewed_labels(ordinals,xyz,review):
    """Point-level review only; a reviewed voxel does not label all its returns."""
    lookup={int(i):j for j,i in enumerate(ordinals)}
    labels=np.full(len(ordinals),UNKNOWN,np.uint8);seen=set()
    for r in review:
        i=r["source_index"]
        if type(i) is not int or i not in lookup or i in seen or r.get("reviewed") is not True or r.get("role") not in ROLES:
            raise ValueError("Invalid point review")
        j=lookup[i];seen.add(i)
        if not np.array_equal(np.asarray(r["xyz_bng_odn"],float),xyz[j]):
            raise ValueError("Point review coordinate mismatch")
        labels[j]=ROLES.index(r["role"])
    return labels

def train(scenes,held_out_parks,*,threshold=.85,margin=.20,seed=87):
    """Independent park holdout, train-only imputation and class-aware scoring.

    Scene fields: park, source_sha256, features, labels, supported.
    No unknown label is used as a negative; only point-reviewed samples train.
    """
    from sklearn.ensemble import ExtraTreesClassifier
    from sklearn.metrics import confusion_matrix
    if not 0<threshold<=1 or not 0<=margin<=1:raise ValueError("Invalid confidence gates")
    held=set(held_out_parks);parks={s["park"] for s in scenes}
    if not held or not held<parks or len(parks-held)<2:raise ValueError("At least two training parks and a separate held-out park required")
    train_s=[s for s in scenes if s["park"] not in held];test_s=[s for s in scenes if s["park"] in held]
    if {s["source_sha256"] for s in train_s}&{s["source_sha256"] for s in test_s}:
        raise ValueError("Survey source leakage across split")
    def collect(seq):
        f=[];y=[];g=[];ok=[]
        for s in seq:
            a=np.asarray(s["features"],float);labels=np.asarray(s["labels"]);supported=np.asarray(s["supported"],bool)
            if a.ndim!=2 or len(a)!=len(labels) or labels.shape!=supported.shape or np.isinf(a).any() or not np.isin(labels,[*range(len(ROLES)),UNKNOWN]).all():
                raise ValueError("Invalid scene features or labels")
            take=labels!=UNKNOWN
            f.append(a[take]);y.append(labels[take]);g.extend([s["park"]]*int(take.sum()));ok.append(supported[take])
        return np.concatenate(f),np.concatenate(y),np.asarray(g),np.concatenate(ok)
    x,y,g,support=collect(train_s);t,truth,_,ts=collect(test_s)
    x,y,g=x[support],y[support],g[support]
    active=set(y.tolist())
    if not {ROLES.index(r) for r in REQUIRED}<=active or set(truth.tolist())!=active:
        raise ValueError("Required classes and matching held-out reviewed classes needed")
    if len(set(g))<2:raise ValueError("Supported training labels required in two parks")
    if any(len(set(g[y==c]))<2 for c in active):
        raise ValueError("Each active role requires labels from two training parks")
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore",RuntimeWarning)
        median=np.nan_to_num(np.nanmedian(x,axis=0),nan=0)
    def impute(a):
        a=np.asarray(a,float);missing=np.isnan(a)
        return np.column_stack([np.where(missing,median,a),missing])
    _,idx,counts=np.unique(g,return_inverse=True,return_counts=True)
    model=ExtraTreesClassifier(n_estimators=192,min_samples_leaf=2,max_depth=20,class_weight="balanced",random_state=seed,n_jobs=1)
    model.fit(impute(x),y,sample_weight=1/counts[idx])
    def predict(features,supported):
        f=np.asarray(features,float);supported=np.asarray(supported,bool)
        if f.ndim!=2 or f.shape[1]!=len(median) or supported.shape!=(len(f),) or np.isinf(f).any():raise ValueError("Invalid prediction scene")
        label=np.full(len(f),UNKNOWN,np.uint8);confidence=np.zeros(len(f),np.float32);gap=np.zeros(len(f),np.float32)
        if supported.any():
            p=model.predict_proba(impute(f[supported]));rank=np.argsort(p,axis=1)
            best=rank[:,-1];ii=np.arange(len(best));score=p[ii,best];delta=score-p[ii,rank[:,-2]]
            label[supported]=np.where((score>=threshold)&(delta>=margin),model.classes_[best],UNKNOWN)
            confidence[supported]=score;gap[supported]=delta
        return label,confidence,gap
    pred,_,_=predict(t,ts);accepted=pred!=UNKNOWN
    classes=sorted(active);cm=confusion_matrix(truth[accepted],pred[accepted],labels=classes)
    totals=np.array([(truth==c).sum() for c in classes])
    metrics={"train_parks":sorted(parks-held),"held_out_parks":sorted(held),
        "training_reviewed_supported_points":len(y),"test_reviewed_points":len(truth),
        "accepted_test_points":int(accepted.sum()),"coverage":float(accepted.mean()),
        "accepted_accuracy":float((pred[accepted]==truth[accepted]).mean()) if accepted.any() else None,
        "roles":[ROLES[c] for c in classes],"accepted_confusion":cm.tolist(),
        "recall_including_abstention":{ROLES[c]:float(cm[i,i]/totals[i]) for i,c in enumerate(classes)},
        "threshold":threshold,"margin":margin,"model_promoted":False,"provider_class_used":False}
    return predict,metrics
