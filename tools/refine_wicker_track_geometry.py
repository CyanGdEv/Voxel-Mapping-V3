"""Ride-local PCA/route refinement, with spatially buffered reviewed-label tests."""
import json
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import precision_recall_fscore_support
from voxel_mapper.public_evidence import sha


def descriptors(xyz,route):
    neighbours=cKDTree(xyz);delta=np.diff(route,axis=0);length=np.linalg.norm(delta,axis=1);valid=length>1e-8;start=route[:-1][valid];delta=delta[valid];length=length[valid];unit=delta/length[:,None];distance=np.full(len(xyz),np.inf);segment=np.zeros(len(xyz),int);chain=np.zeros(len(xyz));cumulative=np.r_[0,np.cumsum(length)]
    for j,(a,d,L)in enumerate(zip(start,delta,length)):
        t=np.clip(((xyz[:,[0,2]]-a)@d)/(L*L),0,1);dist=np.linalg.norm(xyz[:,[0,2]]-a-t[:,None]*d,axis=1);take=dist<distance;distance[take]=dist[take];segment[take]=j;chain[take]=cumulative[j]+t[take]*L
    rows=[]
    for i,p in enumerate(xyz):
        ids=neighbours.query_ball_point(p,2.5);local=xyz[ids];vals,vec=np.linalg.eigh(np.cov(local.T))if len(ids)>=4 else (np.zeros(3),np.eye(3));vals=np.maximum(vals,0);v=vec[:,-1];den=max(vals[-1],1e-9);horizontal=v[[0,2]];align=abs(horizontal@unit[segment[i]])/max(np.linalg.norm(horizontal),1e-9)
        rows.append([(vals[-1]-vals[-2])/den,(vals[-2]-vals[0])/den,vals[0]/den,abs(v[1]),len(ids),np.ptp(local[:,1]),distance[i],align])
    return np.array(rows),chain,distance


def run(source,output):
    import laspy,rasterio
    output.mkdir(parents=True,exist_ok=False);cloud=laspy.read(source/'unclassified-route-corridor.laz');side=dict(np.load(source/'unclassified-route-corridor.annotations.npz'));xyz=np.column_stack([cloud.x,cloud.z,cloud.y]);states=side['track_review_state'];geo=json.loads((source/'mapped-circuit-bng.geojson').read_text());route=np.asarray(geo['features'][0]['geometry']['coordinates']);f,chain,dist=descriptors(xyz,route)
    with rasterio.open('/workspace/evidence/alton/ea-2022/ea-national-dtm.tif')as dtm:
        ground=np.array([v[0]for v in dtm.sample(xyz[:,[0,2]])]);height=xyz[:,1]-ground
    f=np.column_stack([f,height]);review=np.isin(states,[1,4]);ids=np.flatnonzero(review);y=(states[ids]==1).astype(int);xy=xyz[:,[0,2]];blocks=np.floor(xy/10).astype(int);fold=(blocks[:,0]*17+blocks[:,1]*31)%4;results=[]
    for k in range(4):
        test=ids[fold[ids]==k]
        if len(test)==0:continue
        separation=cKDTree(xy[test]).query(xy[ids])[0];train=ids[(fold[ids]!=k)&(separation>3)]
        if len(np.unique(states[train]))<2:continue
        for name,columns in [('shape_only',[0,1,2,3,4,5,8]),('shape_route_direction',list(range(9)))]:
            model=RandomForestClassifier(n_estimators=100,max_depth=7,min_samples_leaf=5,class_weight='balanced',random_state=91,n_jobs=2);model.fit(f[train][:,columns],states[train]==1);prob=model.predict_proba(f[test][:,columns])[:,1];pred=prob>=.85;precision,recall,f1,_=precision_recall_fscore_support(states[test]==1,pred,average='binary',zero_division=0);results.append({'fold':k,'model':name,'training_returns':len(train),'heldout_returns':len(test),'heldout_track_returns':int(np.sum(states[test]==1)),'precision':precision,'recall':recall,'f1':f1,'buffer_m':3})
    model=RandomForestClassifier(n_estimators=160,max_depth=7,min_samples_leaf=5,class_weight='balanced',random_state=91,n_jobs=2);model.fit(f[ids],y);score=model.predict_proba(f)[:,1]
    # Retrieval remains review-only. Adjacency cannot turn a point into truth.
    eligible=np.isin(states,[2,3])&(score>=.85)&(dist<=2.5)&(height>=.75)&~np.isin(np.asarray(cloud.classification),[2,3,4,5,7,18]);retained=np.flatnonzero(eligible);anchors=np.flatnonzero((states==1)|eligible);adj=cKDTree(xyz[anchors]);coherent=[]
    for i in retained:
        near=anchors[adj.query_ball_point(xyz[i],3.)];near=near[near!=i];along=np.abs(chain[near]-chain[i]);compatible=near[(along<=5)&(along>.3)]
        if len(compatible)>=2:coherent.append(i)
    kept=np.asarray(coherent,int);np.savez_compressed(output/'refinement.npz',xyz_BNG_ODN=xyz,review_state=states,original_source_index=side['original_source_index'],features=f,model_score=score,chainage_m=chain,raw_candidate_indices=retained,coherent_candidate_indices=kept)
    old=int(np.sum(states==2));report={'source_hashes':{str(p):sha(p)for p in [source/'unclassified-route-corridor.laz',source/'unclassified-route-corridor.annotations.npz',source/'mapped-circuit-bng.geojson']},'source_returns':len(xyz),'reviewed_track_returns':int(np.sum(states==1)),'reviewed_nontrack_returns':int(np.sum(states==4)),'old_candidate_returns':old,'previous_candidates_retained':int(np.sum(states[kept]==2)),'new_candidate_returns':len(retained),'local_continuity_candidate_returns':len(kept),'spatially_buffered_evaluation':results,'feature_names':['linearity','planarity','scattering','principal_verticality','neighbour_count','local_vertical_range','route_distance','horizontal_tangent_alignment','height_above_terrain'],'threshold':.85,'model_scores_calibrated':False,'world_blocks_changed':0,'inferred_gap_points':0,'limitations':['Reviewed labels cover only one Wicker Man section. Spatial folds are not independent full-ride validation.','Neighbourhood descriptors use the existing extracted corridor; edges truncate local context.','Crossings can have ambiguous nearest-route chainage; local adjacency does not resolve banking or track/support identity.','Previous candidates remain unaccepted and are never used as training labels.','No new support/theming ground truth or complete track mesh is claimed.','More candidates is not proof of greater accuracy.']};(output/'report.json').write_text(json.dumps(report,indent=2));print({k:v for k,v in report.items()if k not in ['source_hashes','spatially_buffered_evaluation','feature_names','limitations']},flush=True)
