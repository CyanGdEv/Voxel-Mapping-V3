"""Train latest labelled materials from geometrically and photometrically paired RGB."""
import json
from pathlib import Path
from collections import Counter
import numpy as np
from PIL import Image
from voxel_mapper.public_evidence import sha
from tools.train_matched_material_pilot import extract_pair
from tools.train_screenshot_palette import features

HUES={'red':lambda h:(h<12)|(h>172),'yellow':lambda h:(h>=15)&(h<40),'cyan':lambda h:(h>=75)&(h<96),'blue':lambda h:(h>=96)&(h<120),'purple':lambda h:(h>=120)&(h<165)}

def legend_rgb(rgb,name):
    import cv2
    colors,count=np.unique(rgb[-160:].reshape(-1,3),axis=0,return_counts=True);hsv=cv2.cvtColor(colors[None,:,:],cv2.COLOR_RGB2HSV)[0];valid=HUES[name](hsv[:,0])&(hsv[:,1]>70)&(hsv[:,2]>100);idx=np.flatnonzero(valid)
    if not len(idx):raise ValueError('No unambiguous legend swatch for '+name)
    winner=idx[np.argmax(count[idx])]
    if count[winner]<30:raise ValueError('Insufficient flat legend swatch for '+name)
    return colors[winner].tolist()

def screen_samples(rgb,labels):
    """Reject vegetation, high-variance cars/edges and strong within-region outliers."""
    from scipy.ndimage import uniform_filter,maximum_filter,binary_erosion
    c=rgb.astype(float);gray=c.mean(2);mean=uniform_filter(gray,7);std=np.sqrt(np.maximum(0,uniform_filter(gray**2,7)-mean**2));trees=(c[:,:,1]>c[:,:,0]*1.08)&(c[:,:,1]>c[:,:,2]*1.08);clean=~trees&(maximum_filter(std,size=5)<16)&(gray>45)&(gray<220)
    out=np.full(labels.shape,255,np.uint8)
    for code in np.unique(labels[labels!=255]):
        use=labels==code
        if not use.any():continue
        median=float(np.median(gray[use]));keep=use&clean&(np.abs(gray-median)<35);keep=binary_erosion(keep,iterations=1);out[keep]=code
    return out

def train(root,pairs_file,policy_path,output):
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import classification_report,confusion_matrix
    from sklearn.model_selection import GroupShuffleSplit
    import joblib
    if output.exists():raise ValueError('Fresh batch output required')
    policy=json.loads(policy_path.read_text());refs={r['id']:r for r in policy['annotation_references']};pairs=json.loads(pairs_file.read_text())['pairs'];rows=[];samples=[];targets=[];groups=[];used_hashes=[];annotation_hashes=[];coords=[]
    output.mkdir(parents=True)
    mapping=policy['annotation_material_mapping']
    for pair in pairs:
        if pair['status']!='candidate_requires_overlay_validation':continue
        ref=refs[pair['annotation_id']]
        if sha(root/pair['annotation_id'])!=ref['sha256'] or pair['annotation_sha256']!=ref['sha256']:raise ValueError('Latest annotation identity differs')
        annotated=np.asarray(Image.open(root/pair['annotation_id']).convert('RGB'));clean_path=Path(pair['match']['clean_image']);clean=np.asarray(Image.open(clean_path).convert('RGB'));colors=[];legend={}
        if sha(clean_path)!=pair['match']['clean_sha256']:raise ValueError('Clean counterpart identity differs')
        for color,meaning in ref['legend'].items():
            if color not in HUES:continue
            value=mapping[meaning]['appearance_class'];code=6 if value is None and ('gravel' in meaning or 'aggregate' in meaning) else 255 if value is None else value;paint=legend_rgb(annotated,color);colors.append((code,paint));legend[color]={'meaning':meaning,'sample_class':code,'paint_rgb':paint}
        rgb,labels,validation=extract_pair(annotated,clean,pair['match']['homography_annotation_to_clean'],colors)
        # Uniform composition and low residual prove matching imagery, not material truth.
        useful=[r for r in validation if r['appearance_class']!=255 and r['pixels']>=150]
        if not useful or any(r['median_rgb_blend_residual']>4 for r in useful):continue
        screened=screen_samples(rgb,labels);f=features(rgb);counts={}
        # Nearby/overlapping views of a site share a validation group.
        ident=pair['annotation_id'];group='parking' if ident.startswith('1-') else 'mutiny' if ident.startswith('3-') else 'gardens'
        for code in sorted(set(np.unique(screened))-{255}):
            xy=np.column_stack(np.where(screened==code));counts[str(int(code))]=len(xy)
            if len(xy)<100:continue
            xy=xy[::max(1,len(xy)//2000)][:2000];samples.append(f[tuple(xy.T)]);targets.extend([int(code)]*len(xy));groups.extend([group]*len(xy));coords.extend([[len(rows),int(z),int(x)] for z,x in xy])
        if counts:
            Image.fromarray(screened).save(output/(str(len(rows))+'-material-mask.png'));used_hashes.append(sha(clean_path));annotation_hashes.append(ref['sha256']);rows.append({'annotation_id':ident,'annotation_sha256':ref['sha256'],'clean_sha256':sha(clean_path),'clean_image':str(clean_path),'group':group,'legend':legend,'validation':validation,'screened_pixels':counts,'image_to_image_homography':pair['match']['homography_annotation_to_clean'],'image_to_OS_registration':'not_established'})
    if not samples:raise ValueError('No validated clean training samples')
    x=np.concatenate(samples).astype(np.float32);y=np.asarray(targets,np.uint8);groups=np.asarray(groups);classes=sorted(map(int,np.unique(y)));np.savez_compressed(output/'training-samples.npz',features=x,labels=y,groups=groups,coordinates=np.asarray(coords))
    # Group holdout cannot validate classes unique to one site. Report that limit.
    splitter=GroupShuffleSplit(n_splits=1,test_size=.34,random_state=23);ti,vi=next(splitter.split(x,y,groups));probe=RandomForestClassifier(n_estimators=120,max_depth=10,min_samples_leaf=12,class_weight='balanced',random_state=84,n_jobs=2);probe.fit(x[ti],y[ti]);pred=probe.predict(x[vi]);metrics=classification_report(y[vi],pred,labels=classes,output_dict=True,zero_division=0)
    model=RandomForestClassifier(n_estimators=160,max_depth=10,min_samples_leaf=12,class_weight='balanced',random_state=84,n_jobs=2);model.fit(x,y)
    provenance={'batch_id':policy['batch_id'],'source_image_sha256s':sorted(set(used_hashes)),'annotation_source_sha256s':sorted(set(annotation_hashes)),'overlays_excluded':True,'old_labels_used':False,'supported_material_classes':classes,'scope':'latest paired labelled views; appearance candidates only'}
    bundle={'model':model,'training_provenance':provenance,'labels':{1:'brick_candidate',2:'tan_brick_candidate',3:'asphalt',4:'stone_candidate',6:'gravel_candidate'},'provisional':True,'deployment_status':'blocked_pending_OS_registration_and_class_coverage'};joblib.dump(bundle,output/'material_batch.joblib')
    report={'schema':'latest-clean-material-batch-v1','training_provenance':provenance,'pairs':rows,'samples':len(y),'class_samples':dict(Counter(map(int,y))),'missing_original_material_classes':sorted({1,2,3,4}-set(classes)),'group_holdout':{'training_sites':sorted(set(groups[ti])),'held_out_sites':sorted(set(groups[vi])),'classes_absent_from_training':sorted(set(map(int,y[vi]))-set(map(int,y[ti]))),'metrics':metrics,'confusion_matrix':confusion_matrix(y[vi],pred,labels=classes).tolist()},'model_sha256':sha(output/'material_batch.joblib'),'world_blocks_changed':0,'limitations':['Only latest annotation labels supervise these newly uploaded RGB counterparts.','Possible/likely material annotations remain weak evidence; no field verification.','Cars/shadows/vegetation are heuristically screened, not guaranteed fully removed.','Gravel stays a distinct candidate, not stone or brown brick.','No OS registration; no automatic world repaint. Group-exclusive classes cannot be validated by this split.']}
    (output/'training-report.json').write_text(json.dumps(report,indent=2));print('validated pairs',len(rows),'samples',len(y),'classes',classes,'missing',report['missing_original_material_classes'],flush=True)

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('root','pairs_file','policy_path','output'):parser.add_argument('--'+name.replace('_','-'),type=Path,required=True)
    train(**vars(parser.parse_args()))
