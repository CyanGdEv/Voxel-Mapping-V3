"""Train image-context screening from clean uploaded imagery and semantic masks."""
import json
from pathlib import Path
import numpy as np
from PIL import Image
from voxel_mapper.public_evidence import sha
from tools.train_screenshot_palette import features

def train(source,output):
    from scipy.ndimage import binary_erosion,binary_dilation
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import classification_report,confusion_matrix
    import joblib
    metadata=json.loads((source/'annotations.json').read_text());rgb=np.asarray(Image.open(source/metadata['image']).convert('RGB'));mask=np.asarray(Image.open(source/metadata['semantic_mask']))
    if mask.shape!=rgb.shape[:2] or not np.isin(mask,np.arange(8)).all():raise ValueError('Mask/image mismatch')
    output.mkdir(parents=True,exist_ok=False);f=features(rgb);z,x=np.indices(mask.shape);tiles=((z//128)*17+(x//128)*31)%5;heldout=tiles==0;guard=binary_dilation(heldout,iterations=8);train_x=[];train_y=[];test_x=[];test_y=[];rows=[]
    for cls in range(1,8):
        interior=binary_erosion(mask==cls,iterations=2);a=np.column_stack(np.where(interior&~guard));b=np.column_stack(np.where(interior&heldout))
        a=a[::max(1,len(a)//4000)][:4000];b=b[::max(1,len(b)//1500)][:1500]
        if len(a)<25:raise ValueError('Insufficient clean training support for class '+str(cls))
        train_x.append(f[tuple(a.T)]);train_y.extend([cls]*len(a))
        if len(b):test_x.append(f[tuple(b.T)]);test_y.extend([cls]*len(b))
        rows.append({'class':cls,'training_pixels':len(a),'spatial_holdout_pixels':len(b)})
    model=RandomForestClassifier(n_estimators=120,max_depth=12,min_samples_leaf=12,class_weight='balanced',random_state=61,n_jobs=2);model.fit(np.concatenate(train_x),train_y);pred=model.predict(np.concatenate(test_x))
    bundle={'model':model,'namespace':'aerial_semantic_context','classes':metadata['label_definitions'],'provisional':True,'material_classifier':False};joblib.dump(bundle,output/'semantic_gate.joblib')
    report={'schema':'aerial-semantic-context-prototype-v1','source_hashes':{n:sha(source/n) for n in ['annotations.json',metadata['image'],metadata['semantic_mask']]},'classes':rows,'holdout_method':'128px spatial tiles,8px training exclusion guard; same-image internal check only','same_image_holdout_metrics':classification_report(test_y,pred,labels=list(range(1,8)),output_dict=True,zero_division=0),'confusion_matrix':confusion_matrix(test_y,pred,labels=list(range(1,8))).tolist(),'model_sha256':sha(output/'semantic_gate.joblib'),'georeferenced':False,'world_blocks_changed':0,'limitations':['Approximate masks and single image, not independently validated park accuracy.','Road/parking and pedestrian hardscape are semantic classes, not asphalt/stone labels.','Tree candidates partly originate from colour heuristics; probabilities are uncalibrated.','Coloured material overlays are excluded from colour training.','Cannot apply these image-pixel masks to OS world coordinates until registration is established.']}
    (output/'training-report.json').write_text(json.dumps(report,indent=2));print({'trained_rows':len(train_y),'holdout_rows':len(test_y),'model_sha256':report['model_sha256']})

def predict_context(bundle,rgb,*,minimum_probability=.6):
    """Unknown remains excluded; roads/hardscape are candidates, not materials."""
    f=features(rgb);prob=bundle['model'].predict_proba(f.reshape(-1,f.shape[-1]));best=prob.argmax(1);strength=prob.max(1);labels=bundle['model'].classes_[best].reshape(f.shape[:2]);score=strength.reshape(f.shape[:2]);excluded=~np.isin(labels,[4,6])|(score<minimum_probability)
    return {'semantic_labels':labels,'semantic_exclusion':excluded,'uncalibrated_probability':score,'material_labels_created':False}
