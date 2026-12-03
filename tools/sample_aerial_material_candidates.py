"""Propose material-review data from aerial RGB, restricted to fixed OS paving.

No old labels are read; no pseudo-labels become supervised training data, and no
world edits are produced. Partial-class models are allowed only for this review.
"""
import json,csv,io,zipfile
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
from PIL import Image
from voxel_mapper.public_evidence import sha
from voxel_mapper.material_training_policy import active_policy,validate_material_bundle
from tools.train_screenshot_palette import features

ALLOWED_REGISTRATION={'exact_rgb_crop_and_rotation_match','reviewed_direct_affine_image_match_with_spatial_holdouts'}

def rgb_quality(rgb):
    from scipy.ndimage import uniform_filter,maximum_filter
    c=np.asarray(rgb,float);gray=c.mean(2);mean=uniform_filter(gray,7);std=np.sqrt(np.maximum(0,uniform_filter(gray**2,7)-mean**2));green=(c[:,:,1]>c[:,:,0]*1.08)&(c[:,:,1]>c[:,:,2]*1.08)
    return ~green&(gray>45)&(gray<220)&(c.max(2)<245)&(maximum_filter(std,5)<16)

def merge_votes(rows):
    """Resolve only agreement between views; never count repeated pixels as truth."""
    bycell=defaultdict(list)
    for row in rows:bycell[(row['easting_cell'],row['northing_cell'],row['TOID'])].append(row)
    result=[];conflicts=0
    for key,votes in sorted(bycell.items()):
        classes={v['candidate_class'] for v in votes if v['proposal_status']=='material_candidate'}
        supported=[v for v in votes if v['proposal_status']=='material_candidate']
        representative=max(supported if len(classes)==1 else votes,key=lambda r:r['model_score_uncalibrated'])
        row=dict(representative,source_observations=len(votes),source_views=len({v['source_view'] for v in votes}))
        if len(classes)>1:row['proposal_status']='conflicting_views_review';row['candidate_class']=255;conflicts+=1
        elif not classes:row['proposal_status']='uncertain_review';row['candidate_class']=255
        else:row['candidate_class']=next(iter(classes))
        result.append(row)
    return result,conflicts

def sample(model_path,training_samples,archive,os_areas,output,*,minimum_score=.7,max_support_distance=3.,review_limit=3000):
    import joblib
    from affine import Affine
    from shapely.geometry import shape,mapping,box
    from shapely.strtree import STRtree
    from rasterio.features import rasterize
    from scipy.spatial import cKDTree
    if output.exists():raise ValueError('Fresh sampling output required')
    if not .5<=minimum_score<=1 or max_support_distance<=0 or review_limit<1:raise ValueError('Bounded proposal thresholds required')
    policy=active_policy()
    if sha(model_path)!=policy['current_experimental_model_sha256']:raise ValueError('Latest experimental model hash required')
    bundle=joblib.load(model_path);validate_material_bundle(bundle,purpose='review');model=bundle['model'];training=np.load(training_samples)['features'];centre=np.median(training,axis=0);scale=np.maximum(np.subtract(*np.percentile(training,[75,25],axis=0)),1.);support=cKDTree((training-centre)/scale)
    source=json.loads(os_areas.read_text());polygons=[];toids=[];blocks=[]
    for f in source['features']:
        p=f['properties'];group=str(p.get('DescriptiveGroup'));g=shape(f['geometry'])
        if not g.is_valid or g.is_empty:continue
        if 'Building' in group or 'Inland Water' in group:blocks.append(g);continue
        eligible='Path' in group or 'Road Or Track' in group or ('General Surface' in group and p.get('Make')=='Manmade')
        if not eligible or 'bridge' in str(p.get('DescriptiveTerm')).lower():continue
        interior=g.buffer(-.35)
        if not interior.is_empty:polygons.append(interior);toids.append(p['TOID'])
    tree=STRtree(polygons);blocked_tree=STRtree(blocks);observations=[];views=[];patches={};output.mkdir(parents=True);read_members=[]
    with zipfile.ZipFile(archive) as z:
        manifest=json.loads(z.read('manifest.json'))
        for item in manifest['samples']:
            georef=item.get('georef');registration=item.get('georef_provenance',{});method=registration.get('method');view={'source_view':item['sample_id'],'status':'unregistered_withheld'};views.append(view)
            if not georef or georef.get('crs')!='EPSG:27700' or method not in ALLOWED_REGISTRATION:continue
            raw=z.read(item['image']);read_members.append(item['image']);rgb=np.asarray(Image.open(io.BytesIO(raw)).convert('RGB'));h,w=rgb.shape[:2];tf=Affine(*georef['transform']);corners=[tf*(x,y) for x,y in [(0,0),(w,0),(0,h),(w,h)]];extent=box(min(p[0] for p in corners),min(p[1] for p in corners),max(p[0] for p in corners),max(p[1] for p in corners));near=tree.query(extent);clipped=[(mapping(polygons[int(i)]),int(i)+1) for i in near]
            if not clipped:view['status']='no_OS_paving';continue
            ids=rasterize(clipped,out_shape=(h,w),transform=tf,dtype='int32');obstacles=blocked_tree.query(extent)
            if len(obstacles):blocked=rasterize([(mapping(blocks[int(i)]),1) for i in obstacles],out_shape=(h,w),transform=tf,dtype='uint8').astype(bool);ids[blocked]=0
            eligible=(ids>0)&rgb_quality(rgb);yy,xx=np.where(eligible)
            if not len(xx):view['status']='no_clean_paving_pixels';continue
            e,n=tf*(xx+.5,yy+.5);ec=np.floor(e).astype(np.int64);nc=np.floor(n).astype(np.int64);error=(e-ec-.5)**2+(n-nc-.5)**2
            # At most one representative per metre cell and view, not thousands
            # of correlated high-resolution pixels at the same ground location.
            order=np.lexsort((error,nc,ec));keys=np.column_stack([ec[order],nc[order]]);first=np.r_[True,np.any(keys[1:]!=keys[:-1],axis=1)];choose=order[first];yy,xx,e,n,ec,nc=yy[choose],xx[choose],e[choose],n[choose],ec[choose],nc[choose];f=features(rgb)[yy,xx];prob=model.predict_proba(f);best=prob.argmax(1);score=prob.max(1);second=np.partition(prob,-2,axis=1)[:,-2];distance,_=support.query((f-centre)/scale);candidate=model.classes_[best]
            for i,(y,x) in enumerate(zip(yy,xx)):
                accepted=score[i]>=minimum_score and score[i]-second[i]>=.15 and distance[i]<=max_support_distance;row={'easting_cell':int(ec[i]),'northing_cell':int(nc[i]),'easting_sample':float(e[i]),'northing_sample':float(n[i]),'TOID':toids[int(ids[y,x])-1],'candidate_class':int(candidate[i]) if accepted else 255,'top_model_class':int(candidate[i]),'model_score_uncalibrated':float(score[i]),'support_distance':float(distance[i]),'proposal_status':'material_candidate' if accepted else 'uncertain_review','source_view':item['sample_id'],'source_image':item['image'],'pixel_x':int(x),'pixel_y':int(y),'registration_method':method,'untrained_stone_alternative':True,'accepted_training_label':False};row.update({name:float(value) for name,value in zip(['feature_L','feature_a','feature_b','feature_contrast','feature_gradient'],f[i])});observations.append(row)
                key=(item['sample_id'],int(x),int(y))
                # Keep bounded review patches only; never save a new training mask.
                if len(patches)<1500 and i%max(1,len(xx)//30)==0:
                    patches[key]=Image.fromarray(rgb[max(0,y-24):min(h,y+25),max(0,x-24):min(w,x+25)]).resize((100,100))
            view.update(status='sampled_review_only',sampled_metre_cells=len(xx),paving_pixel_count=int(eligible.sum()),registration_provenance=registration)
    resolved,conflicts=merge_votes(observations)
    with (output/'all-material-candidates.csv').open('w',newline='') as file:
        writer=csv.DictWriter(file,fieldnames=list(resolved[0]));writer.writeheader();writer.writerows(resolved)
    # Include uncertain/novel samples so a reviewer can add missing stone examples.
    groups=defaultdict(list)
    for row in resolved:groups[str(row['candidate_class'])].append(row)
    selected=[]
    for code,rows in sorted(groups.items()):
        rows.sort(key=lambda r:(r['easting_cell'],r['northing_cell']));step=max(1,len(rows)//max(1,review_limit//len(groups)));selected.extend(rows[::step][:max(1,review_limit//len(groups))])
    if not selected:raise ValueError('No review samples from eligible registered aerial coverage')
    with (output/'material-review-queue.csv').open('w',newline='') as file:
        writer=csv.DictWriter(file,fieldnames=list(selected[0]));writer.writeheader();writer.writerows(selected)
    # Deduplicated candidate coverage is an audit derivative, not training labels.
    np.savez_compressed(output/'candidate-observations.npz',easting=np.array([r['easting_cell'] for r in resolved]),northing=np.array([r['northing_cell'] for r in resolved]),candidate=np.array([r['candidate_class'] for r in resolved],np.uint8),model_score=np.array([r['model_score_uncalibrated'] for r in resolved],np.float32),features=np.array([[r[k] for k in ['feature_L','feature_a','feature_b','feature_contrast','feature_gradient']] for r in resolved],np.float32))
    from PIL import ImageDraw
    cards=[]
    for code in sorted(groups):
        available=[r for r in groups[code] if (r['source_view'],r['pixel_x'],r['pixel_y']) in patches]
        for r in available[::max(1,len(available)//4)][:4]:cards.append((r,patches[(r['source_view'],r['pixel_x'],r['pixel_y'])]))
    sheet=Image.new('RGB',(600,((len(cards)+3)//4)*135),'white');draw=ImageDraw.Draw(sheet)
    names={1:'brick?',2:'tan brick?',3:'asphalt?',4:'stone?',6:'gravel?',255:'uncertain'}
    for i,(r,patch) in enumerate(cards):
        x=i%4*150;y=i//4*135;sheet.paste(patch,(x,y+30));draw.text((x,y),f"#{i+1} {names[r['candidate_class']]} {r['model_score_uncalibrated']:.2f}",fill='black');draw.text((x,y+15),f"{r['easting_cell']}, {r['northing_cell']}",fill='black')
    sheet.save(output/'material-review-contact.png')
    (output/'contact-review.json').write_text(json.dumps({'cards':[dict(r,card_id=i+1,reviewed_appearance=None,review_notes='') for i,(r,_) in enumerate(cards)],'accepted_training_labels':0},indent=2))
    report={'schema':'OS-constrained-aerial-material-review-proposals-v1','model_sha256':sha(model_path),'imagery_archive_sha256':sha(archive),'OS_area_sha256':sha(os_areas),'training_sample_sha256':sha(training_samples),'source_images_sampled':sum(v['status']=='sampled_review_only' for v in views),'unregistered_views_withheld':sum(v['status']=='unregistered_withheld' for v in views),'source_observations':len(observations),'unique_OS_paving_cells':len(resolved),'candidate_counts':dict(Counter(str(r['candidate_class']) for r in resolved)),'conflicting_view_cells':conflicts,'review_queue_rows':len(selected),'accepted_new_training_labels':0,'world_blocks_changed':0,'geometry_changed':False,'earlier_label_files_read':False,'read_archive_members':read_members,'views':views,'limitations':['Candidates require review before training; scores are uncalibrated.','Model lacks stone training coverage; asphalt/brick/gravel predictions can conceal stone.','Registered coverage is partial and source-relative; absolute survey accuracy and imagery date are unverified.','Screenshot training scale differs from some imagery chips; nearest-support screening does not prove material identity.','OS paving constrains sampling geometry, not material truth. No old archive label masks are used.','Proposed scenes can overlap the training geography or share imagery lineage; this is not independent validation.']}
    (output/'sampling-report.json').write_text(json.dumps(report,indent=2));print({k:report[k] for k in ['source_images_sampled','source_observations','unique_OS_paving_cells','candidate_counts','conflicting_view_cells','review_queue_rows','accepted_new_training_labels']},flush=True)

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('model_path','training_samples','archive','os_areas','output'):parser.add_argument('--'+name.replace('_','-'),type=Path,required=True)
    parser.add_argument('--minimum-score',type=float,default=.7)
    parser.add_argument('--max-support-distance',type=float,default=3.)
    parser.add_argument('--review-limit',type=int,default=3000)
    sample(**vars(parser.parse_args()))
