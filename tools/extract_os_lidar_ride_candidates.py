"""Pair mapped ride routes with OS context and measured LiDAR, without invented track."""
import json
from pathlib import Path
from collections import Counter
import numpy as np
from scipy.spatial import cKDTree
from shapely.geometry import LineString,shape,mapping
from shapely.strtree import STRtree
from pyproj import Transformer
from voxel_mapper.public_evidence import sha


def run(os_root,osm,cloud,dtm,mosaic,output):
    import laspy,rasterio
    from affine import Affine
    output.mkdir(parents=True,exist_ok=False)
    layers={p.stem:json.loads(p.read_text())['features']for p in os_root.glob('*.geojson')}
    explicit={name:sum(any(word in str(f['properties']).lower()for word in ['roller_coaster','roller coaster','amusement ride'])for f in fs)for name,fs in layers.items()}
    snapshot=json.loads(osm.read_text())
    if snapshot.get('remark'):raise ValueError('Incomplete OSM snapshot')
    project=Transformer.from_crs(4326,27700,always_xy=True);routes=[];context=[];sample_xy=[];sample_route=[];sample_chain=[]
    lines=layers['Topography_TopographicLine'];line_geoms=[shape(f['geometry'])for f in lines];tree=STRtree(line_geoms)
    areas=layers['Topography_TopographicArea'];area_geoms=[shape(f['geometry'])for f in areas];area_tree=STRtree(area_geoms)
    for e in snapshot['elements']:
        t=e.get('tags',{})
        if e.get('type')!='way' or t.get('roller_coaster')!='track' or len(e.get('geometry',[]))<2:continue
        coords=[project.transform(p['lon'],p['lat'])for p in e['geometry']];g=LineString(coords);idx=len(routes);covered=t.get('tunnel')in ['yes','building_passage']or t.get('covered')=='yes'
        near=tree.query(g.buffer(3));related=[]
        for j in near:
            f=lines[int(j)];p=f['properties'];related.append(p['TOID']);context.append({'type':'Feature','geometry':f['geometry'],'properties':{'OS_TOID':p['TOID'],'OS_group':p.get('DescriptiveGroup'),'OS_term':p.get('DescriptiveTerm'),'near_OSM_way':e['id'],'role':'generic_OS_context_not_confirmed_track'}})
        structures=[]
        for j in area_tree.query(g.buffer(12)):
            f=areas[int(j)];p=f['properties']
            if any(s in str(p.get('DescriptiveGroup'))for s in ['Building','Structure']):
                structures.append(p['TOID']);context.append({'type':'Feature','geometry':f['geometry'],'properties':{'OS_TOID':p['TOID'],'near_OSM_way':e['id'],'role':'nearby_structure_footprint_not_confirmed_theming'}})
        routes.append({'osm_way_id':e['id'],'name':t.get('name','Unnamed mapped track segment'),'tags':t,'covered_or_tunnel':covered,'length_m':g.length,'OS_nearby_line_toids':related,'OS_nearby_structure_toids':structures,'geometry':mapping(g)})
        if covered:continue
        for d in np.arange(0,g.length+.01,.75):
            point=g.interpolate(d);sample_xy.append([point.x,point.y]);sample_route.append(idx);sample_chain.append(d)
    nearest=cKDTree(sample_xy);route_index=np.asarray(sample_route);chain=np.asarray(sample_chain);data=np.load(mosaic);rgb=data['rgb'];tf=Affine(*data['transform']);selected=[];classes=Counter();seen=0
    with rasterio.open(dtm)as src:
        terrain=src.read(1);inv=~src.transform
        with laspy.open(cloud)as f:
            cloud_crs=f.header.parse_crs()
            if cloud_crs and cloud_crs.to_epsg()!=27700:raise ValueError('LiDAR CRS differs from OS')
            for chunk in f.chunk_iterator(500000):
                xy=np.column_stack([np.asarray(chunk.x),np.asarray(chunk.y)]);dist,ids=nearest.query(xy,distance_upper_bound=2.5);valid=np.isfinite(dist);classification=np.asarray(chunk.classification);seen+=len(xy)
                for c,n in zip(*np.unique(classification[valid],return_counts=True)):classes[int(c)]+=int(n)
                valid&=~np.isin(classification,[2,3,4,5,7,18]);take=np.where(valid)[0]
                if not len(take):continue
                x,y=xy[take].T;col,row=inv*(x,y);col=np.floor(col).astype(int);row=np.floor(row).astype(int);inside=(row>=0)&(row<src.height)&(col>=0)&(col<src.width);take=take[inside];row=row[inside];col=col[inside];z=np.asarray(chunk.z)[take];ground=terrain[row,col];height=z-ground;ok=(height>1.5)&np.isfinite(ground)&(ground>0);take=take[ok];z=z[ok];height=height[ok]
                if not len(take):continue
                xx,yy=xy[take].T;gx,gz=~tf*(xx,yy);gx=np.clip(np.floor(gx).astype(int),0,rgb.shape[1]-1);gz=np.clip(np.floor(gz).astype(int),0,rgb.shape[0]-1);colour=rgb[gz,gx];selected.append(np.column_stack([xx,z,yy,height,route_index[ids[take]],chain[ids[take]],dist[take],classification[take],colour]))
    values=np.concatenate(selected)if selected else np.empty((0,11));np.savez_compressed(output/'measured-candidates.npz',values=values,columns=np.array(['easting','ODN_height','northing','height_above_DTM','route_index','chainage_m','horizontal_route_distance_m','LAS_class','aerial_R','aerial_G','aerial_B']))
    for i,r in enumerate(routes):
        v=values[values[:,4]==i];r['measured_candidate_returns']=len(v);r['observed_1m_chainage_bins']=len(np.unique(np.floor(v[:,5])))if len(v)else 0;r['candidate_height_range_ODN']=[float(v[:,1].min()),float(v[:,1].max())]if len(v)else None
    (output/'mapped-routes.geojson').write_text(json.dumps({'type':'FeatureCollection','features':[{'type':'Feature','geometry':r['geometry'],'properties':{k:v for k,v in r.items()if k!='geometry'}}for r in routes]}))
    (output/'OS-context.geojson').write_text(json.dumps({'type':'FeatureCollection','features':context}))
    report={'schema':'OS-LiDAR-aerial-ride-candidates-v1','OS_explicit_ride_features':explicit,'mapped_track_ways':len(routes),'covered_ways_without_overhead_height_inference':sum(r['covered_or_tunnel']for r in routes),'LiDAR_returns_scanned':seen,'measured_nonvegetation_elevated_route_corridor_returns':len(values),'corridor_LAS_classes_before_filter':dict(classes),'sources':{str(p):sha(p)for p in [osm,cloud,dtm,mosaic,*os_root.glob('*.geojson')]},'geometry_status':'Mapped 2D routes and unaccepted measured 3D returns; no complete track mesh or theming model claimed','world_blocks_changed':0,'limitations':['OS cached features contain no explicit ride class; generic lines and footprints are context only.','OSM track identity is separate from OS; mapped routes are not surveyed track centre lines.','A 2.5m horizontal corridor cannot distinguish vertically overlapping track, supports, fences or structures.','LiDAR classification can miss vegetation; selected returns are review candidates, not confirmed track.','1m aerial RGB is context only, not automatic theming or material ground truth.','2022 LiDAR can predate rebuilt rides such as Nemesis Reborn. Source dates may differ.','Tunnels, covered sections, missing returns, track banking and hidden theming are not reconstructed.']}
    (output/'report.json').write_text(json.dumps(report,indent=2));print({k:v for k,v in report.items()if k not in ['sources','limitations']},flush=True)
