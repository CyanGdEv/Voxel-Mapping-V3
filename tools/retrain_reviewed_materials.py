"""Retrain from the active material data plus explicitly approved point reviews."""
import json
from pathlib import Path
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.material_training_policy import active_policy,validate_material_bundle

def verified_reviews(manifest,payload,policy):
    review=json.loads(manifest.read_text());identity=sha(manifest)
    if policy.get('active_reviewed_sample_manifest_sha256') not in (None,identity):raise ValueError('Use the latest cumulative user review manifest')
    entry=next((r for r in policy.get('reviewed_material_sample_manifests',[]) if r['review_manifest_sha256']==identity),None)
    if not entry or sha(payload)!=entry['feature_payload_sha256']:raise ValueError('User review manifest/payload not approved')
    rows=review['reviews'];arrays=dict(np.load(payload));n=len(rows)
    if arrays['features'].shape!=(n,5) or not np.isfinite(arrays['features']).all():raise ValueError('Finite five-feature review vectors required')
    if len(arrays['features'])!=n or len(arrays['labels'])!=n or n!=entry['accepted_sample_points']:raise ValueError('Review sample counts differ')
    if {r['card_id'] for r in rows}!=set(entry['card_ids']):raise ValueError('Review card IDs differ')
    overrides=policy.get('explicit_material_area_overrides')
    correction=None
    if overrides:
        correction_path=Path(overrides['config'])
        if sha(correction_path)!=overrides['sha256']:raise ValueError('Area correction provenance mismatch')
        correction=json.loads(correction_path.read_text())
    for i,r in enumerate(rows):
        if correction:
            west,south,east,north=correction['gardens_envelope_bng'];e=float(r.get('easting_sample',r['easting_cell']));n=float(r.get('northing_sample',r['northing_cell']))
            if r.get('TOID')in correction['weathered_route_toids'] or west<=e<=east and south<=n<=north:raise ValueError('Brick point superseded by explicit weathered-asphalt area correction; reconcile reviews before retraining')
        if r.get('reviewer')!='user' or r.get('accepted_training_label') is not True or r['reviewed_appearance']!='brick':raise ValueError('Only explicitly accepted brick point reviews supported')
        if arrays['labels'][i]!=1 or arrays['easting'][i]!=r['easting_cell'] or arrays['northing'][i]!=r['northing_cell']:raise ValueError('Review point identity differs')
    return review,arrays

def retrain(parent_model,parent_samples,parent_sampling_report,review_manifest,review_payload,output):
    import joblib
    from sklearn.ensemble import RandomForestClassifier
    policy=active_policy()
    if output.exists():raise ValueError('Fresh reviewed model directory required')
    if sha(parent_model) not in {policy['current_experimental_model_sha256'],policy.get('base_material_model_sha256')}:raise ValueError('Current active model required')
    parent=joblib.load(parent_model);validate_material_bundle(parent,purpose='review')
    if parent['training_provenance'].get('reviewed_point_count',0):raise ValueError('Use canonical base data so reviewed points are not counted twice')
    sampling=json.loads(parent_sampling_report.read_text())
    if sha(parent_samples)!=sampling['training_sample_sha256'] or sampling['model_sha256']!=sha(parent_model):raise ValueError('Parent training data identity differs')
    review,addition=verified_reviews(review_manifest,review_payload,policy);base=dict(np.load(parent_samples));x=np.concatenate([base['features'],addition['features']]).astype(np.float32);y=np.r_[base['labels'],addition['labels']];model=RandomForestClassifier(n_estimators=160,max_depth=10,min_samples_leaf=12,class_weight='balanced',random_state=84,n_jobs=2)
    # Five reviewed points remain five points: no generated neighbourhood labels,
    # replication or hidden weighting of user corrections.
    model.fit(x,y);output.mkdir(parents=True);np.savez_compressed(output/'training-samples.npz',features=x,labels=y)
    provenance={**parent['training_provenance'],'review_manifest_sha256s':[sha(review_manifest)],'review_payload_sha256s':[sha(review_payload)],'reviewed_point_count':len(addition['labels']),'supported_material_classes':sorted(map(int,model.classes_))}
    bundle={**parent,'model':model,'training_provenance':provenance,'deployment_status':'review_only_missing_stone_and_world_registration'};joblib.dump(bundle,output/'material_batch.joblib')
    report={'schema':'user-corrected-material-retrain-v1','parent_model_sha256':sha(parent_model),'parent_training_sample_sha256':sha(parent_samples),'model_sha256':sha(output/'material_batch.joblib'),'training_sample_sha256':sha(output/'training-samples.npz'),'training_provenance':provenance,'base_samples':len(base['labels']),'user_reviewed_samples_added':len(addition['labels']),'total_training_samples':len(y),'reviewed_cards':sorted(r['card_id'] for r in review['reviews']),'review_weight':1,'pseudo_labels_added':0,'independent_validation':None,'world_blocks_changed':0,'limitations':['Five reviewed sample points only, not entire cards/polygons.','Reviewed points are training data and cannot be counted as independent new discoveries.','No stone class examples; review-only deployment. Equal weighting means changes may be modest.']}
    (output/'training-report.json').write_text(json.dumps(report,indent=2));print('Retrained on',len(y),'samples including',len(addition['labels']),'reviewed points')
    return report
