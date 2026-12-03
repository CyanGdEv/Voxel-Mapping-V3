"""Retrieve spatially distinct appearance matches to explicit user point reviews."""
import json,csv,zipfile,io
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from voxel_mapper.public_evidence import sha

def select_similar(xy,distances,seed_xy,previous_xy,*,max_distance=.35,seed_clearance=8.,previous_clearance=4.,spacing=8.,limit=24):
    from scipy.spatial import cKDTree
    xy=np.asarray(xy,float);d=np.asarray(distances,float);eligible=(d<=max_distance)&(cKDTree(seed_xy).query(xy)[0]>=seed_clearance)
    if len(previous_xy):eligible&=cKDTree(previous_xy).query(xy)[0]>=previous_clearance
    indices=np.flatnonzero(eligible);indices=indices[np.argsort(d[indices],kind='stable')];picked=[]
    for index in indices:
        if any(np.linalg.norm(xy[index]-xy[j])<spacing for j in picked):continue
        picked.append(int(index))
        if len(picked)>=limit:break
    return picked,int(eligible.sum())

def retrieve(scan,training_samples,reviews,review_payload,previous_contact,archive,output):
    from scipy.spatial import cKDTree
    if output.exists():raise ValueError('Fresh similarity output required')
    report=json.loads((scan/'sampling-report.json').read_text());assert sha(archive)==report['imagery_archive_sha256'];assert sha(training_samples)==report['training_sample_sha256'];
    from tools.retrain_reviewed_materials import verified_reviews
    from voxel_mapper.material_training_policy import active_policy
    source,accepted=verified_reviews(reviews,review_payload,active_policy());verified=source['reviews'];seed=accepted['features'];data=np.load(scan/'candidate-observations.npz');rows=list(csv.DictReader((scan/'all-material-candidates.csv').open()));assert len(rows)==len(data['features']);base=np.load(training_samples)['features'];centre=np.median(base,axis=0);scale=np.maximum(np.subtract(*np.percentile(base,[75,25],axis=0)),1.);distance,index=cKDTree((seed-centre)/scale).query((data['features']-centre)/scale);xy=np.column_stack([data['easting'],data['northing']]);seed_xy=np.array([[r['easting_cell'],r['northing_cell']] for r in verified]);previous=json.loads(previous_contact.read_text())['cards'];prior_xy=np.array([[r['easting_cell'],r['northing_cell']] for r in previous]);selected,total=select_similar(xy,distance,seed_xy,prior_xy)
    if not selected:raise ValueError('No spatially distinct appearance matches at the fixed threshold')
    output.mkdir(parents=True);cards=[];sheet=Image.new('RGB',(720,((len(selected)+3)//4)*165),'white');draw=ImageDraw.Draw(sheet)
    with zipfile.ZipFile(archive)as z:
        for number,i in enumerate(selected,1):
            row=rows[i];raw=np.asarray(Image.open(io.BytesIO(z.read(row['source_image']))).convert('RGB'));x,y=int(row['pixel_x']),int(row['pixel_y']);crop=raw[max(0,y-24):min(raw.shape[0],y+25),max(0,x-24):min(raw.shape[1],x+25)];patch=Image.fromarray(crop).resize((135,125));marker=ImageDraw.Draw(patch);mx=(x-max(0,x-24)+.5)*135/crop.shape[1];my=(y-max(0,y-24)+.5)*125/crop.shape[0];marker.ellipse((mx-4,my-4,mx+4,my+4),outline='cyan',width=1);px=(number-1)%4*180;py=(number-1)//4*165;sheet.paste(patch,(px,py+35));draw.text((px,py),f"#{number} brick-like? d={distance[i]:.3f}",fill='black');draw.text((px,py+16),f"{int(xy[i,0])}, {int(xy[i,1])}",fill='black')
            card={**row,'card_id':number,'review_round':2,'proposal_type':'brick_appearance_similarity_only','appearance_distance':float(distance[i]),'nearest_reviewed_card':int(verified[int(index[i])]['card_id']),'same_polygon_as_seed':row['TOID']==verified[int(index[i])]['TOID'],'accepted_training_label':False,'reviewed_appearance':None,'reviewer':'','review_notes':''};cards.append(card)
    sheet.save(output/'brick-like-review-round2.png');(output/'contact-review.json').write_text(json.dumps({'cards':cards,'accepted_training_labels':0,'review_round':2,'source_scan_sha256':sha(scan/'sampling-report.json')},indent=2))
    with (output/'brick-like-review-round2.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(cards[0]));writer.writeheader();writer.writerows(cards)
    summary={'reviewed_seed_points':len(verified),'similar_unreviewed_cells':total,'spatially_distinct_cards':len(cards),'review_round':2,'feature_distance_threshold':.35,'minimum_seed_separation_m':8,'minimum_previous_card_separation_m':4,'minimum_new_card_spacing_m':8,'source_model_sha256':report['model_sha256'],'source_review_sha256':sha(reviews),'source_review_payload_sha256':sha(review_payload),'new_accepted_labels':0,'world_blocks_changed':0,'limitations':['Appearance similarity is not material verification or calibrated confidence.','Known reviewed locations and previous card locations excluded; same imagery lineage/geographic overlap can remain.','No patch/polygon propagation or pseudo-label training.']};(output/'similarity-report.json').write_text(json.dumps(summary,indent=2));print(summary)
