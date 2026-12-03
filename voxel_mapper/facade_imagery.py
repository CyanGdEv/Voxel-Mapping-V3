"""Rectify and fuse independently registered facade photographs.

Pixel coordinates are OpenCV pixel centres. Metric coordinates are facade
metres (u right, v up). No uncalibrated camera or unseen surface is invented.
"""
import math
import numpy as np
import cv2

def rectify(rgb, fit, check, shape, valid=None):
    rgb=np.asarray(rgb)
    if rgb.ndim!=3 or rgb.shape[2]!=3 or rgb.dtype!=np.uint8:
        raise ValueError("Expected uint8 RGB")
    h,w=map(int,shape)
    if not 1<=h<=128 or not 1<=w<=256:
        raise ValueError("Bounded facade extent required")
    def controls(p,minimum):
        a=np.asarray(p,dtype=float)
        if a.ndim!=2 or a.shape[1]!=4 or len(a)<minimum or not np.isfinite(a).all():
            raise ValueError("Controls are pixel x,y, facade u,v")
        if np.any(a[:,:2]<0) or np.any(a[:,0]>rgb.shape[1]-1) or np.any(a[:,1]>rgb.shape[0]-1):
            raise ValueError("Control outside photo")
        if np.any(a[:,2:]<0) or np.any(a[:,2]>w) or np.any(a[:,3]>h):
            raise ValueError("Control outside facade")
        if len(np.unique(a[:,:2],axis=0))!=len(a) or len(np.unique(a[:,2:],axis=0))!=len(a):
            raise ValueError("Duplicate control")
        return a
    f=controls(fit,4);c=controls(check,2)
    if np.min(np.linalg.norm(f[:,None,:2]-c[None,:,:2],axis=2))<2 or np.min(np.linalg.norm(f[:,None,2:]-c[None,:,2:],axis=2))<.25:
        raise ValueError("Check controls must be separate")
    hull=cv2.convexHull(f[:,2:].astype(np.float32))
    if cv2.contourArea(hull)<.25*h*w:
        raise ValueError("Calibration controls cover too little of facade")
    mat,_=cv2.findHomography(f[:,:2],f[:,2:],0)
    if mat is None or not np.isfinite(mat).all() or abs(np.linalg.det(mat))<1e-12:
        raise ValueError("Degenerate homography")
    def rmse(a):
        pred=cv2.perspectiveTransform(a[None,:,:2],mat)[0]
        return float(np.sqrt(np.mean(np.sum((pred-a[:,2:])**2,axis=1))))
    fit_error,check_error=rmse(f),rmse(c)
    if not math.isfinite(check_error) or fit_error>.35 or check_error>.5:
        raise ValueError("Facade registration check failed")
    # Eight samples per metre, allowing robust per-cell appearance statistics.
    scale=8
    offset=np.array([[scale,0,-.5],[0,scale,-.5],[0,0,1]],float)
    H=offset@mat
    coverage=np.ones(rgb.shape[:2],np.uint8) if valid is None else np.asarray(valid,dtype=np.uint8)
    if coverage.shape!=rgb.shape[:2] or not np.isin(coverage,[0,1]).all():
        raise ValueError("Invalid visibility mask")
    out=cv2.warpPerspective(rgb,H,(w*scale,h*scale),flags=cv2.INTER_LINEAR)
    mask=cv2.warpPerspective(coverage,H,(w*scale,h*scale),flags=cv2.INTER_NEAREST)>0
    # No extrapolation beyond fitted control hull.
    interior=np.zeros(mask.shape,np.uint8)
    points=np.rint(hull[:,0]*scale-.5).astype(np.int32)
    cv2.fillConvexPoly(interior,points,1)
    mask&=interior.astype(bool)
    pixels=out.reshape(h,scale,w,scale,3).transpose(0,2,1,3,4).reshape(h,w,64,3)
    known=mask.reshape(h,scale,w,scale).transpose(0,2,1,3).reshape(h,w,64)
    count=known.sum(axis=2);valid_cells=count>=48
    # Invalid source pixels never contribute. Avoid all-NaN medians.
    features=np.zeros((h,w,6),np.float32)
    for r,cx in np.argwhere(valid_cells):
        p=pixels[r,cx,known[r,cx]].astype(np.float32)/255
        features[r,cx,:3]=np.median(p,axis=0)
        features[r,cx,3:]=np.std(p,axis=0)
    return features,valid_cells,{"fit_rmse_m":fit_error,"check_rmse_m":check_error,"visible_cells":int(valid_cells.sum())}

def fuse(views,*,min_groups=2,max_rgb_spread=.22):
    """One vote per capture group, median fusion; disagreement becomes unknown."""
    if not views or min_groups<1 or not 0<=max_rgb_spread<=1:
        raise ValueError("Invalid fusion settings")
    groups={}
    shape=views[0][1].shape
    for group,features,valid in views:
        if not group or features.shape!=shape or valid.shape!=shape[:2]:
            raise ValueError("Inconsistent view grids")
        groups.setdefault(group,[]).append((features,valid))
    votes=[]
    for group in sorted(groups):
        seq=groups[group]
        votes.append(np.stack([np.where(v[...,None],f,np.nan) for f,v in seq]))
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore",RuntimeWarning)
        grouped=np.stack([np.nanmedian(v,axis=0) for v in votes])
        count=np.isfinite(grouped[...,0]).sum(axis=0)
        median=np.nanmedian(grouped,axis=0)
        spread=np.nanmax(grouped[...,:3],axis=0)-np.nanmin(grouped[...,:3],axis=0)
    known=(count>=min_groups)&(np.nan_to_num(spread,nan=1).max(axis=-1)<=max_rgb_spread)
    return np.nan_to_num(median).astype(np.float32),known,count

def train_predict(training,queries,*,threshold=.8,seed=41):
    """Supervised experimental classifier with held-out capture groups.

    training rows: features Nx6, labels N, groups N, held_out group names.
    Return held-out metrics and predictions from training groups only.
    """
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import confusion_matrix
    x=np.asarray(training["features"],dtype=np.float32);y=np.asarray(training["labels"])
    groups=np.asarray(training["groups"]);held=set(training["held_out"])
    if x.ndim!=2 or x.shape[1]!=6 or len(x)!=len(y) or len(x)!=len(groups) or not np.isfinite(x).all() or y.dtype.kind not in "iu" or not np.isin(y,[0,1,2]).all():
        raise ValueError("Invalid supervised samples")
    if not held or not held<=set(groups) or not 0<threshold<=1:
        raise ValueError("Explicit held-out groups required")
    test=np.isin(groups,list(held));train=~test
    if len(set(groups[train]))<2 or set(y[train])!={0,1,2} or set(y[test])!={0,1,2}:
        raise ValueError("All three classes and separate training groups required")
    # Equal total influence per capture group, even if it contains more rows.
    _,inverse,counts=np.unique(groups[train],return_inverse=True,return_counts=True)
    weights=1/counts[inverse]
    model=RandomForestClassifier(n_estimators=96,min_samples_leaf=2,random_state=seed,n_jobs=1)
    model.fit(x[train],y[train],sample_weight=weights)
    def infer(a):
        p=model.predict_proba(a);return model.classes_[p.argmax(axis=1)],p.max(axis=1)
    pred,confidence=infer(x[test]);accepted=confidence>=threshold
    cm=confusion_matrix(y[test][accepted],pred[accepted],labels=[0,1,2])
    result={"held_out_groups":sorted(held),"train_samples":int(train.sum()),"test_samples":int(test.sum()),
            "accepted_test_samples":int(accepted.sum()),"coverage":float(accepted.mean()),
            "accepted_accuracy":float((pred[accepted]==y[test][accepted]).mean()) if accepted.any() else None,
            "accepted_confusion":cm.tolist(),"threshold":threshold,"production_promoted":False}
    features,known=queries
    labels=np.full(known.shape,255,np.uint8);scores=np.zeros(known.shape,np.float32)
    if known.any():
        q,prob=infer(features[known]);labels[known]=np.where(prob>=threshold,q,255);scores[known]=prob
    return labels,scores,result
