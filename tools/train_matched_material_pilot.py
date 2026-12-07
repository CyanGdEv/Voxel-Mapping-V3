"""Latest-label material pilot from photometrically verified untinted counterparts.

Old numerical labels are masked, not imported. Partial class coverage never
qualifies this pilot for full-world inference.
"""
import json
from pathlib import Path
import numpy as np
from PIL import Image
from voxel_mapper.public_evidence import sha
from tools.train_screenshot_palette import features

def extract_pair(annotation,clean,homography,colors,*,maximum_residual=9):
    import cv2
    from scipy.ndimage import binary_erosion,binary_dilation,label
    annotated=np.asarray(annotation);clean=np.asarray(clean);H=np.asarray(homography,float)
    if H.shape!=(3,3) or not np.isfinite(H).all() or abs(np.linalg.det(H))<1e-9:raise ValueError('Nondegenerate image transform required')
    h,w=annotated.shape[:2];warped=cv2.warpPerspective(clean,np.linalg.inv(H),(w,h));valid=cv2.warpPerspective(np.ones(clean.shape[:2],np.uint8),np.linalg.inv(H),(w,h),flags=cv2.INTER_NEAREST)>0
    # Old drawn numbers are rejected by colour and margin, never read as labels.
    c=warped.astype(float);old_marks=(c[:,:,0]>150)&(c[:,:,0]>c[:,:,1]*1.6)&(c[:,:,0]>c[:,:,2]*1.5);valid&=~binary_dilation(old_marks,iterations=5);valid&=(c.min(2)>30)&(c.max(2)<245);valid[int(h*.84):]=False
    output=np.full((h,w),255,np.uint8);best=np.full((h,w),np.inf);records=[]
    for material,color in colors:
        delta=annotated.astype(float)-c;v=np.array(color)-c;alpha=np.sum(delta*v,axis=2)/np.maximum(np.sum(v*v,axis=2),1);residual=np.sqrt(np.mean((delta-alpha[:,:,None]*v)**2,axis=2));mask=valid&(alpha>.18)&(alpha<.65)&(residual<maximum_residual);mask=binary_erosion(mask,iterations=3);components,n=label(mask);keep=np.zeros(mask.shape,bool)
        for i in range(1,n+1):
            use=components==i
            if use.sum()>=60:keep|=use
        choose=keep&(residual<best);output[choose]=material;best[choose]=residual[choose]
        records.append({'appearance_class':material,'pixels':int(keep.sum()),'median_overlay_alpha':float(np.median(alpha[keep])) if keep.any() else None,'median_rgb_blend_residual':float(np.median(residual[keep])) if keep.any() else None})
    return warped,output,records

def train_pair(annotation,clean,pair,policy_path,output):
    import joblib
    from scipy.ndimage import binary_dilation
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import classification_report
    from voxel_mapper.material_training_policy import validate_training_images
    if output.exists():raise ValueError('Fresh pilot directory required')
    model_pair=pair['match'];rgb,labels,validation=extract_pair(np.asarray(Image.open(annotation).convert('RGB')),np.asarray(Image.open(clean).convert('RGB')),model_pair['homography_annotation_to_clean'],[(1,[232,54,48]),(3,[145,77,239])])
    if any(r['pixels']<500 or r['median_rgb_blend_residual']>3 for r in validation):raise ValueError('Insufficient photometrically verified overlap')
    policy=json.loads(policy_path.read_text());validate_training_images([sha(clean)],policy);f=features(rgb);z,x=np.indices(labels.shape);holdout=((z//32)*17+(x//32)*31)%5==0;guard=binary_dilation(holdout,iterations=8);tx=[];ty=[];vx=[];vy=[]
    for material in [1,3]:
        train=np.column_stack(np.where((labels==material)&~guard));test=np.column_stack(np.where((labels==material)&holdout));train=train[::max(1,len(train)//2000)][:2000];test=test[::max(1,len(test)//1000)][:1000]
        tx.append(f[tuple(train.T)]);ty.extend([material]*len(train));vx.append(f[tuple(test.T)]);vy.extend([material]*len(test))
    model=RandomForestClassifier(n_estimators=120,max_depth=7,min_samples_leaf=12,class_weight='balanced',random_state=77,n_jobs=2);model.fit(np.concatenate(tx),ty);pred=model.predict(np.concatenate(vx));output.mkdir(parents=True)
    provenance={'batch_id':policy['batch_id'],'source_image_sha256s':[sha(clean)],'annotation_source_sha256s':[sha(annotation)],'overlays_excluded':True,'old_labels_used':False,'supported_material_classes':[1,3],'scope':'Towers Street matched overlap only'}
    joblib.dump({'model':model,'training_provenance':provenance,'labels':{1:'brick_candidate',3:'weathered_asphalt_candidate'},'provisional':True,'deployment_status':'blocked_partial_class_coverage'},output/'material_pilot.joblib');np.savez_compressed(output/'paired-samples.npz',rgb=rgb,labels=labels)
    report={'schema':'matched-clean-rgb-material-pilot-v1','training_provenance':provenance,'pair_geometric_metrics':{k:model_pair[k] for k in ['inliers','span_coverage','median_error_resized_px','homography_annotation_to_clean']},'photometric_validation':validation,'training_samples':len(ty),'same_source_holdout_samples':len(vy),'same_source_holdout_metrics':classification_report(vy,pred,output_dict=True,zero_division=0),'model_sha256':sha(output/'material_pilot.joblib'),'world_blocks_changed':0,'missing_classes':[2,4],'limitations':['Only latest annotation labels used. Clean counterpart pixels come from existing imagery, with old drawn labels excluded.','Single matched view, only brick/asphalt appearance classes; no independent-area validation.','Weathered asphalt class3 is a render variant, not a claim of laboratory material identity.','No geospatial image-to-OS registration has been established; no world painting.','Pilot is blocked from full-world inference by class-coverage policy.']};(output/'training-report.json').write_text(json.dumps(report,indent=2));print({k:report[k] for k in ['training_samples','same_source_holdout_samples','missing_classes','world_blocks_changed']})
