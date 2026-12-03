"""Train a provisional appearance classifier from sparse numbered screenshots."""
import argparse,json,io
from pathlib import Path
from collections import Counter
import numpy as np
from PIL import Image,ImageDraw
from voxel_mapper.path_colour_regions import rgb_to_lab
from voxel_mapper.public_evidence import sha
# Assistant-selected interiors near the user's numbered cues, NOT full polygon masks.
# Coordinates are image pixels, not geographical coordinates.
PATCHES={
 2:[(3,[80,380,125,420]),(3,[190,440,235,470])],
 3:[(3,[470,610,490,625])],
 4:[(2,[190,460,220,510]),(2,[235,710,275,760])],
 5:[(1,[220,790,240,805]),(2,[355,740,380,760]),(4,[305,1047,320,1058])],
 6:[(1,[245,580,280,620]),(1,[300,675,335,710])],
 7:[(1,[310,40,340,60]),(1,[495,690,525,725]),(1,[505,870,535,910]),(4,[155,1190,190,1220]),(4,[380,580,410,615])],
 8:[(1,[340,580,385,625]),(1,[405,700,450,740])],
 9:[(3,[80,735,115,765]),(3,[270,650,300,680])],
 10:[(2,[315,800,350,835]),(2,[355,870,390,900]),(3,[435,1030,465,1060])],
 11:[(2,[130,880,165,910]),(3,[330,820,360,850]),(3,[330,740,360,770])]
}

def clean_pixels(rgb):
    from scipy.ndimage import binary_dilation
    a=np.asarray(rgb).astype(float);r,g,b=np.moveaxis(a,-1,0)
    digits=(r>100)&(r>g*1.35)&(r>b*1.25)
    excluded=binary_dilation(digits,iterations=5)|((g-r>15)&(g-b>8))
    return ~excluded

def features(rgb,valid=None):
    from scipy.ndimage import uniform_filter,sobel
    a=np.asarray(rgb,dtype=float);lab=rgb_to_lab(a);light=lab[:,:,0]
    mean=uniform_filter(light,size=7,mode='reflect');var=np.maximum(0,uniform_filter(light**2,size=7,mode='reflect')-mean**2)
    gradient=np.hypot(sobel(light,axis=0),sobel(light,axis=1))/8
    f=np.concatenate([lab,np.sqrt(var)[...,None],gradient[...,None]],axis=2)
    return f if valid is None else f[valid]

def train(source,output,*,extra_annotations=None):
    from sklearn.ensemble import RandomForestClassifier
    import joblib
    if output.exists():raise ValueError('Fresh experiment required')
    from voxel_mapper.material_training_policy import validate_training_images
    output.mkdir(parents=True);output.chmod(0o700);x=[];y=[];rows=[];thumbs=[]
    jobs=[(str(number),source/f'{number}-Photo-{number}.jpg',patches)for number,patches in PATCHES.items()]
    if extra_annotations:
        manifest=json.loads(extra_annotations.read_text())
        excluded={str(v)for v in manifest.get('exclude_base_image_ids',[])}
        jobs=[job for job in jobs if job[0]not in excluded]
        jobs.extend((entry['id'],extra_annotations.parent/entry['image'],entry['patches'])for entry in manifest['images'])
    validate_training_images([sha(path) for _,path,_ in jobs])
    for number,path,patches in jobs:
        rgb=np.asarray(Image.open(path).convert('RGB'));valid=clean_pixels(rgb);f=features(rgb)
        for label,rect in patches:
            left,top,right,bottom=rect;take=valid[top:bottom,left:right];sample=f[top:bottom,left:right][take]
            if len(sample)<25:continue
            # Bounded deterministic sub-sampling; pixels remain correlated observations.
            sample=sample[::max(1,len(sample)//200)][:200];x.append(sample);y.extend([label]*len(sample));rows.append({'image':str(number)+':'+path.name,'source_sha256':sha(path),'palette_class':label,'pixel_rectangle':rect,'training_pixels':len(sample),'annotation_kind':'assistant_selected_interior_near_user_number','geographical_registration':'unknown','source_lineage':'ArcGIS_imagery_unresolved'})
            pixels=rgb[top:bottom,left:right].copy();pixels[~take]=[50,50,50];crop=Image.fromarray(pixels);crop=crop.resize((100,80));thumbs.append((label,number,crop))
    x=np.concatenate(x);y=np.asarray(y);augmented=[]
    for delta in (-8,0,8):
        modified=x.copy();modified[:,0]=np.clip(modified[:,0]+delta,0,100);augmented.append(modified)
    training_x=np.concatenate(augmented);training_y=np.tile(y,3);model=RandomForestClassifier(n_estimators=200,max_depth=8,min_samples_leaf=12,class_weight='balanced',random_state=41,n_jobs=2);model.fit(training_x,training_y)
    from voxel_mapper.material_training_policy import active_policy
    policy=active_policy()
    provenance={'batch_id':policy['batch_id'] if policy else 'unconfigured','source_image_sha256s':[sha(path) for _,path,_ in jobs],'overlays_excluded':True}
    joblib.dump({'training_provenance':provenance,'model':model,'feature_names':['L','a','b','local_L_std_7px','L_gradient'],'labels':{1:'red_brick',2:'brown_brick',3:'asphalt',4:'stone'},'provisional':True},output/'model.joblib')
    # No train accuracy claim; validation needs genuinely independent reviewed geography.
    report={'schema':'provisional-screenshot-palette-classifier-v1','classes':model.classes_.tolist(),'training_pixel_observations':len(y),'augmented_training_rows':len(training_y),'augmentation':'Lab L +/-8; appearance augmentation only, not independent observations','class_pixel_counts':{str(k):v for k,v in Counter(map(int,y)).items()},'patch_count':len(rows),'source_screenshots':len({r['image']for r in rows}),'model_sha256':sha(output/'model.joblib'),'excluded_base_image_ids':sorted(excluded)if extra_annotations else[],'validation_metrics':None,'world_blocks_changed':0,'georeferenced_labels_created':0,'patches':rows,'limitations':['Sparse weak patch labels; assistant-selected crops require user review.','All screenshots may share imagery lineage; overlapping views are not independent validation.','No claimed park accuracy or calibrated confidence; probabilities are uncalibrated.','Class4 is sparsely represented.','Image colour, compression, shadows and oblique views can confound the model.','Training is for user palette appearance, not proof of physical materials.','Inference must be restricted to OS paving and never modify geometry.','Source imagery licence and capture date unresolved; raw screenshots/model remain private.']}
    (output/'training-report.json').write_text(json.dumps(report,indent=2))
    sheet=Image.new('RGB',(600,((len(thumbs)+4)//5)*110),'white');draw=ImageDraw.Draw(sheet)
    for i,(label,number,crop)in enumerate(thumbs):
        px=i%5*120;py=i//5*110;sheet.paste(crop,(px,py+20));draw.text((px,py),f'Photo{number} class{label}',fill='black')
    sheet.save(output/'training-patches.png')
    print(json.dumps({k:v for k,v in report.items()if k not in ('patches','limitations')},indent=2));return report

def predict_palette(model_bundle,rgb,path_mask,*,minimum_probability=.6,semantic_exclusion=None):
    from voxel_mapper.material_training_policy import validate_material_bundle
    validate_material_bundle(model_bundle)
    mask=np.asarray(path_mask,dtype=bool)
    if mask.shape!=np.asarray(rgb).shape[:2]:raise ValueError('Aligned mapped-path mask required')
    if not .5<=minimum_probability<=1:raise ValueError('Bounded abstention threshold required')
    if semantic_exclusion is not None:
        excluded=np.asarray(semantic_exclusion,dtype=bool)
        if excluded.shape!=mask.shape:raise ValueError('Aligned semantic exclusion required')
        mask=mask&~excluded
    valid=mask&clean_pixels(rgb);out=np.full(mask.shape,255,np.uint8);candidates=np.full(mask.shape,255,np.uint8);scores=np.full(mask.shape,np.nan,np.float32)
    if valid.any():
        model=model_bundle['model'];prob=model.predict_proba(features(rgb,valid));best=prob.argmax(axis=1);strength=prob.max(axis=1);prediction=model.classes_[best];prediction[strength<minimum_probability]=255
        candidates[valid]=prediction
        prediction[~np.isin(prediction,[1,2,3,4])]=255
        out[valid]=prediction;scores[valid]=strength
    return {'palette_labels':out,'candidate_labels':candidates,'uncalibrated_probability':scores,'geometry_changed':False,'reviewed_ground_truth':False}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--extra-annotations',type=Path);a=p.parse_args();train(a.source,a.output,extra_annotations=a.extra_annotations)
