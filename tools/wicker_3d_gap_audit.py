"""Measure observed support and unresolved 3D gaps without inventing elevations."""
import csv,json
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
from shapely.geometry import LineString,mapping
from voxel_mapper.public_evidence import sha


def project(xy,route):
    delta=np.diff(route,axis=0);length=np.linalg.norm(delta,axis=1);chain=np.r_[0,np.cumsum(length)];best=np.full(len(xy),np.inf);along=np.zeros(len(xy));seg=np.zeros(len(xy),int)
    for i,(a,d,L)in enumerate(zip(route[:-1],delta,length)):
        if L<1e-8:continue
        t=np.clip((xy-a)@d/(L*L),0,1);distance=np.linalg.norm(xy-a-t[:,None]*d,axis=1);use=distance<best;best[use]=distance[use];along[use]=chain[i]+t[use]*L;seg[use]=i
    return best,along,seg


def run(source,refinement,osm,cloud,dtm,output):
    import laspy,rasterio
    output.mkdir(parents=True,exist_ok=False);geo=json.loads((source/'mapped-circuit-bng.geojson').read_text());route=np.asarray(geo['features'][0]['geometry']['coordinates']);original=json.loads((source/'report.json').read_text());snapshot=json.loads(osm.read_text());ways={e['id']:e for e in snapshot['elements']if e['type']=='way'};covered=[]
    for w in original['route']['ways']:
        element=ways[w['source_way_id']];tags=w['tags'];covered.extend([tags.get('covered')not in(None,'no')or tags.get('tunnel')not in(None,'no')]*(len(element['geometry'])-1))
    if len(covered)!=len(route)-1:raise ValueError('Covered segment lineage differs; do not guess')
    covered=np.array(covered);length=np.linalg.norm(np.diff(route,axis=0),axis=1);total=float(length.sum());bins=int(np.ceil(total));data=dict(np.load(refinement/'refinement.npz'));xyz=data['xyz_BNG_ODN'];state=data['review_state'];distance,along,seg=project(xyz[:,[0,2]],route);bid=np.minimum(along.astype(int),bins-1);captured=(state==1)&(distance<=2.5)&~covered[seg];prior=(state==2)&(distance<=2.5)&~covered[seg];ref=np.zeros(len(xyz),bool);ref[data['coherent_candidate_indices']]=True;ref&=~covered[seg]
    count=lambda mask:np.bincount(bid[mask],minlength=bins)
    accepted=count(captured);candidate=count(prior|ref);route_line=LineString(route);mid=np.minimum(np.arange(bins)+.5,total);positions=np.array([[route_line.interpolate(d).x,route_line.interpolate(d).y]for d in mid]);_,_,binseg=project(positions,route);covered_bins=covered[binseg];existing_ids=set(data['original_source_index'].tolist());retrieved=[];available=np.zeros(bins,int);point_ordinal=0
    # Search original source afresh, widening the horizontal corridor to 5m.
    with rasterio.open(dtm)as terrain,laspy.open(cloud)as las:
        lower=route.min(0)-6;upper=route.max(0)+6
        for chunk in las.chunk_iterator(500000):
            x=np.asarray(chunk.x);n=np.asarray(chunk.y);z=np.asarray(chunk.z);inside=(x>=lower[0])&(x<=upper[0])&(n>=lower[1])&(n<=upper[1]);ids=np.flatnonzero(inside);point_ordinal_before=point_ordinal;point_ordinal+=len(x)
            if not len(ids):continue
            xy=np.column_stack([x[ids],n[ids]]);d,s,segment=project(xy,route);b=np.minimum(s.astype(int),bins-1);classes=np.asarray(chunk.classification)[ids];ground=np.array([v[0]for v in terrain.sample(xy)]);h=z[ids]-ground;usable=(d<=5)&(h>=.75)&(h<=40)&~covered[segment]&~np.isin(classes,[2,3,4,5,7,18])&np.isfinite(ground)&(ground>0);available+=np.bincount(b[usable],minlength=bins)
            for j in np.flatnonzero(usable&(accepted[b]==0)):
                ordinal=point_ordinal_before+int(ids[j])
                if ordinal in existing_ids:continue
                retrieved.append([ordinal,x[ids[j]],z[ids[j]],n[ids[j]],s[j],d[j],h[j],int(classes[j])])
    rows=[]
    for i in range(bins):
        status='covered_height_unknown'if covered_bins[i]else'reviewed_3d_support'if accepted[i]else'candidate_only'if candidate[i]else'unclassified_returns_available'if available[i]else'no_usable_returns'
        v=xyz[captured&(bid==i),1];rows.append(dict(start_m=i,end_m=min(i+1,total),status=status,reviewed_returns=int(accepted[i]),candidate_returns=int(candidate[i]),usable_corridor_returns=int(available[i]),observed_min_ODN=float(v.min())if len(v)else None,observed_max_ODN=float(v.max())if len(v)else None))
    with(output/'coverage.csv').open('w')as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    gaps=[];start=0
    for i in range(1,bins+1):
        if i==bins or rows[i]['status']!=rows[start]['status']:
            end=min(float(i),total);gaps.append({'start_m':start,'end_m':end,'length_m':end-start,'status':rows[start]['status'],'geometry':mapping(LineString([route_line.interpolate(d)for d in np.linspace(start,end,max(2,int(end-start)+1))]))});start=i
    (output/'coverage-intervals.geojson').write_text(json.dumps({'type':'FeatureCollection','features':[{'type':'Feature','geometry':g['geometry'],'properties':{k:v for k,v in g.items()if k!='geometry'}}for g in gaps]}))
    fresh=np.array(retrieved).reshape(-1,8);np.savez_compressed(output/'gap-search-returns.npz',values=fresh,columns=np.array(['original_source_index','easting','ODN_height','northing','chainage_m','horizontal_distance_m','height_above_DTM','LAS_class']))
    summary={s:sum(r['end_m']-r['start_m']for r in rows if r['status']==s)for s in set(r['status']for r in rows)};report={'route_horizontal_length_m':total,'coverage_horizontal_metres_by_status':summary,'new_original_returns_retrieved_in_missing_sections':len(fresh),'reviewed_source_returns':int(captured.sum()),'gap_intervals':len([g for g in gaps if g['status']!='reviewed_3d_support']),'longest_gaps':sorted([{k:v for k,v in g.items()if k!='geometry'}for g in gaps if g['status']!='reviewed_3d_support'],key=lambda g:g['length_m'],reverse=True)[:12],'true_3d_shape_error_m':None,'inferred_height_points':0,'world_blocks_changed':0,'sources':{str(p):sha(p)for p in [source/'report.json',source/'mapped-circuit-bng.geojson',refinement/'refinement.npz',osm,cloud,dtm]},'limitations':['These are horizontal route bins with measured 3D support, not percentage completeness of a 3D mesh.','No verified full 3D reference exists; absolute shape error and missing volume are unknown.','Projection at crossing/nearby track branches can be ambiguous; no height continuity is assumed.','Fresh widened-corridor returns are unclassified review evidence, not recovered track.','Covered sections never receive invented overhead heights.','Track width, banking, supports and theming completeness remain unmeasured.']};(output/'report.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items()if k not in ['sources','limitations','longest_gaps']},indent=2))
