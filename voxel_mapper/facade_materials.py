"""Experimental facade material learning with building-disjoint evaluation."""
import numpy as np

MATERIALS = ("brick", "sandstone", "stone", "timber", "plaster", "concrete", "glass")
PALETTE = dict(zip(MATERIALS, ("brick_block", "sandstone", "stone_bricks",
    "oak_planks", "white_concrete", "light_gray_concrete", "glass")))

def train_materials(samples, *, threshold=.85, margin=.20, seed=71):
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import confusion_matrix
    x=np.asarray(samples["features"],np.float32)
    y=np.asarray(samples["labels"])
    buildings=np.asarray(samples["building_ids"],str)
    captures=np.asarray(samples["capture_groups"],str)
    held=set(map(str,samples["held_out_buildings"]))
    n=len(x)
    if x.ndim!=2 or x.shape[1]!=6 or not n or not np.isfinite(x).all() or np.any((x<0)|(x>1)):
        raise ValueError("Expected six normalized appearance features")
    if any(a.shape!=(n,) for a in (y,buildings,captures)) or not np.isin(y,MATERIALS).all():
        raise ValueError("Invalid material labels or group identities")
    if not held or not held<=set(buildings) or "" in buildings or "" in captures:
        raise ValueError("Explicit building-disjoint holdout required")
    test=np.isin(buildings,list(held));train=~test
    if set(captures[train])&set(captures[test]):
        raise ValueError("Capture leakage across building split")
    if len(set(buildings[train]))<2 or len(held)<2 or not 0<threshold<=1 or not 0<=margin<=1:
        raise ValueError("At least two buildings in each split and valid thresholds required")
    if set(y[train])!=set(MATERIALS) or set(y[test])!=set(MATERIALS):
        raise ValueError("All material classes must occur in both splits")
    # Weight each building equally; account for class imbalance separately.
    _,bi,bc=np.unique(buildings[train],return_inverse=True,return_counts=True)
    model=RandomForestClassifier(n_estimators=160,min_samples_leaf=2,class_weight="balanced",
                                 random_state=seed,n_jobs=1)
    model.fit(x[train],y[train],sample_weight=1/bc[bi])
    def infer(a):
        probs=model.predict_proba(a)
        order=np.argsort(probs,axis=1)
        best=order[:,-1]
        score=probs[np.arange(len(a)),best]
        gap=score-probs[np.arange(len(a)),order[:,-2]]
        return model.classes_[best],score,gap
    pred,score,gap=infer(x[test])
    accept=(score>=threshold)&(gap>=margin)
    cm=confusion_matrix(y[test][accept],pred[accept],labels=MATERIALS)
    total=np.array([(y[test]==m).sum() for m in MATERIALS])
    metrics={"classes":list(MATERIALS),"train_buildings":len(set(buildings[train])),
        "held_out_buildings":sorted(held),"test_samples":int(test.sum()),
        "accepted_samples":int(accept.sum()),"coverage":float(accept.mean()),
        "accepted_accuracy":float((pred[accept]==y[test][accept]).mean()) if accept.any() else None,
        "class_coverage":dict(zip(MATERIALS,(cm.sum(axis=1)/total).tolist())),
        "class_recall_including_abstention":dict(zip(MATERIALS,(cm.diagonal()/total).tolist())),
        "accepted_confusion":cm.tolist(),"threshold":threshold,"margin":margin,"production_promoted":False}
    def predict(features,known):
        features=np.asarray(features,np.float32);known=np.asarray(known,bool)
        if features.shape!=known.shape+(6,):raise ValueError("Feature grid mismatch")
        if not np.isfinite(features[known]).all() or np.any((features[known]<0)|(features[known]>1)):
            raise ValueError("Invalid query features")
        labels=np.full(known.shape,255,np.uint8);confidence=np.zeros(known.shape,np.float32)
        if known.any():
            p,s,g=infer(features[known]);idx=np.array([MATERIALS.index(m) for m in p])
            labels[known]=np.where((s>=threshold)&(g>=margin),idx,255)
            confidence[known]=s
        return labels,confidence
    return predict,metrics

def material_candidates(face, labels, scores, source_hash):
    """Review candidates only, not native edits. No extrapolation or roof inference."""
    from voxel_mapper.facade_openings import digest
    if labels.shape!=scores.shape:raise ValueError("Material grid mismatch")
    x,y,z=face["origin_xyz"];dx,dz=face["tangent_xz"]
    if tuple((dx,dz)) not in ((1,0),(-1,0),(0,1),(0,-1)):
        raise ValueError("Cardinal facade required")
    result=[]
    for v,u in np.argwhere(labels!=255):
        label=int(labels[v,u]);material=MATERIALS[label]
        row={"feature_id":face["feature_id"],"face_id":face["id"],
            "xyz":[int(x+u*dx),int(y+v),int(z+u*dz)],"material":material,
            "block":PALETTE[material],"confidence":float(scores[v,u]),
            "source_sha256":source_hash,"status":"candidate_review_required"}
        row["id"]=digest(row);result.append(row)
    return result
