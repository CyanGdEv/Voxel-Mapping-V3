"""Find original RGB counterparts; never import old labels or old model weights."""
import json,hashlib
from pathlib import Path
import cv2,numpy as np
from PIL import Image

def match(root,policy_path,output,*,annotation_root):
    cv2.setNumThreads(2);policy=json.loads(policy_path.read_text());batch=Path(annotation_root);sift=cv2.SIFT_create(nfeatures=1800);cache={}
    def compute(path):
        if path not in cache:
            rgb=np.asarray(Image.open(path).convert('RGB'));scale=min(1.,1000/max(rgb.shape[:2]));gray=cv2.cvtColor(cv2.resize(rgb,None,fx=scale,fy=scale),cv2.COLOR_RGB2GRAY);kp,d=sift.detectAndCompute(gray,None);cache[path]=(scale,kp,d,rgb.shape[:2])
        return cache[path]
    candidates=list(root.rglob('*.jpg'))+list(root.rglob('*.jpeg'));matcher=cv2.BFMatcher();results=[]
    for row in policy['annotation_references']:
        if 'overview' in row['id']:continue
        path=batch/row['id'];s,k,d,shape=compute(path);options=[]
        if d is None:continue
        for clean in candidates:
            cs,ck,cd,cshape=compute(clean)
            if cd is None:continue
            pairs=matcher.knnMatch(d,cd,k=2);good=[a for a,b in pairs if a.distance<.7*b.distance]
            if len(good)<16:continue
            a=np.float32([k[m.queryIdx].pt for m in good]);b=np.float32([ck[m.trainIdx].pt for m in good]);H,inliers=cv2.findHomography(a,b,cv2.RANSAC,2.5)
            if H is None:continue
            keep=inliers.ravel().astype(bool);n=int(keep.sum())
            if n<20:continue
            pred=cv2.perspectiveTransform(a[keep,None,:],H)[:,0];error=float(np.median(np.linalg.norm(pred-b[keep],axis=1)));span=np.ptp(a[keep],axis=0);coverage=float(np.prod(span)/(shape[0]*shape[1]*s*s));full=np.diag([1/cs,1/cs,1])@H@np.diag([s,s,1])
            options.append({'clean_image':str(clean),'inliers':n,'median_error_resized_px':error,'span_coverage':coverage,'homography_annotation_to_clean':full.tolist(),'clean_sha256':hashlib.sha256(clean.read_bytes()).hexdigest()})
        options.sort(key=lambda r:r['inliers'],reverse=True);best=options[0] if options else None
        r={'annotation_id':row['id'],'annotation_sha256':row['sha256'],'match':best,'status':'candidate_requires_overlay_validation' if best and best['inliers']>=40 and best['span_coverage']>=.1 else 'no_sufficient_match'};results.append(r);print(row['id'],r['status'],best and (best['inliers'],round(best['span_coverage'],2)),flush=True)
    output.write_text(json.dumps({'pairs':results,'old_labels_used':False,'old_models_used':False},indent=2))
