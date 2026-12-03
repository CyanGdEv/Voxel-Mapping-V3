"""Restore measured ruin masonry observations, never inferred complete roofs."""
import json
from pathlib import Path
from collections import Counter
import numpy as np
from voxel_mapper.public_evidence import sha

def prepare(osm,packed,cloud,output,*,ruin_feature='way/70684272', context_features=()):
    import laspy,rasterio
    from affine import Affine
    from pyproj import Transformer
    from shapely.geometry import shape
    from shapely.ops import transform
    from shapely import contains_xy
    meta=json.loads((packed/'sources.json').read_text());tf=Affine(*meta['grid_transform']);a=dict(np.load(packed/'sources.npz'));h,w=meta['shape'];offset=meta['vertical_offset_m'];features=json.loads(osm.read_text())['features'];ruin=next(f for f in features if f.get('id')==ruin_feature and(f['properties'].get('historic')=='ruins'or f['properties'].get('building')=='ruins'));selected=[ruin]+[f for f in features if f.get('id') in context_features];
    from shapely.ops import unary_union
    g=unary_union([transform(Transformer.from_crs(4326,27700,always_xy=True).transform,shape(f['geometry'])) for f in selected]).buffer(2);west,south,east,north=g.bounds;observations=[];classes=[];scanned=0
    with laspy.open(cloud)as reader:
        if reader.header.parse_crs().to_epsg()!=27700:raise ValueError('Point cloud CRS differs')
        for p in reader.chunk_iterator(500000):
            scanned+=len(p);e=np.asarray(p.x);n=np.asarray(p.y);valid=(e>=west)&(e<=east)&(n>=south)&(n<=north)&~np.asarray(p.withheld,bool)&~np.asarray(p.synthetic,bool);valid&=(np.asarray(p.return_number)>=1)&(np.asarray(p.return_number)<=np.asarray(p.number_of_returns))
            index=np.flatnonzero(valid)
            if not len(index):continue
            index=index[contains_xy(g,e[index],n[index])];x,z=~tf*(e[index],n[index]);y=np.asarray(p.z)[index]-offset;xyz=np.column_stack([x,y,z]);voxels=np.floor(np.round(xyz,8)).astype(np.int32);bounded=(voxels[:,0]>=0)&(voxels[:,0]<w)&(voxels[:,2]>=0)&(voxels[:,2]<h)&(voxels[:,1]>=-64)&(voxels[:,1]<320);observations.append(voxels[bounded]);classes.append(np.asarray(p.classification)[index][bounded])
        if scanned!=reader.header.point_count:raise ValueError('Cloud scan truncated')
    if not observations:raise ValueError('No valid measured returns in selected ruin region')
    xyz=np.concatenate(observations);classification=np.concatenate(classes);unique,inverse=np.unique(xyz,axis=0,return_inverse=True);building=np.bincount(inverse,weights=classification==6,minlength=len(unique)).astype(int);vegetation=np.bincount(inverse,weights=np.isin(classification,[3,4,5]),minlength=len(unique)).astype(int)
    # Direct class6 evidence only. Shared vegetation voxels stay ambiguous, not fabricated masonry.
    use=(building>0)&(vegetation==0);edits=[];below_ground=0
    for point,count in zip(unique[use],building[use]):
        x,y,z=map(int,point)
        if y<=int(a['dtm_y'][z,x]):below_ground+=1;continue
        edits.append({'xyz':[x+2304,y,z],'before':'minecraft:air','after':'minecraft:gray_wool','states':{},'kind':'measured_class6_ruin_return_voxel','TOID':ruin['id'],'building_return_count':int(count)})
    p={'operation_family':'structures','edits':edits,'measured_source':'EA 2022 classified raw point cloud','source_hashes':{'cloud':sha(cloud),'osm':sha(osm),'terrain_payload':sha(packed/'sources.npz')},'ruin_feature':ruin['id'],'context_features':list(context_features),'point_records_scanned':scanned,'ROI_return_points':len(xyz),'unique_ROI_voxels':len(unique),'class6_voxels':int(np.count_nonzero(building)),'ambiguous_class6_vegetation_voxels_withheld':int(np.count_nonzero((building>0)&(vegetation>0))),'below_ground_voxels_withheld':below_ground,'roof_extrusion':False,'surface_gap_inference':False,'limitations':['Provider class6 indicates building returns, not reviewed material labels.','Measured voxels only; sparse source gaps remain.','No courtyard closure, roof extrusion, terrain draping or invented building heights.','Mixed vegetation/building voxels withheld; current solid geometry preserved.','Two-metre footprint tolerance captures wall-boundary returns, not new reconstructed footprint geometry.']}
    output.write_text(json.dumps(p,indent=2));print({k:v for k,v in p.items()if k not in ('edits','limitations','source_hashes')})
