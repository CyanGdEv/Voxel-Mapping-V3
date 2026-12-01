"""Solid Towers wall-envelope preview: seal openings on mapped rings only."""
import json
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
from voxel_mapper.feature_continuity import NativeBlocks
from voxel_mapper.public_evidence import sha

def closed_profile(stations,anchors,heights,length):
    """Periodic interpolation on one ring, including longer user-authorized fills."""
    s=np.asarray(anchors,float);v=np.asarray(heights,float)
    if not len(s):return np.full(len(stations),np.nan)
    order=np.argsort(s);s=s[order];v=v[order]
    return np.interp(stations,np.r_[s-length,s,s+length],np.tile(v,3))

def prepare(cache,packed,native,osm,measured,foliage,output):
    from affine import Affine
    from rasterio.features import rasterize
    from shapely.geometry import shape,Point,mapping
    from shapely.ops import transform,unary_union
    from pyproj import Transformer
    from scipy.spatial import cKDTree
    meta=json.loads((packed/'sources.json').read_text());tf=Affine(*meta['grid_transform']);h,w=meta['shape'];ground=np.load(packed/'sources.npz')['dtm_y'];reader=NativeBlocks(native)
    fs=json.loads(osm.read_text())['features'];ids={'way/70684272','way/107364372','way/70684271','way/70689505'};project=Transformer.from_crs(4326,27700,always_xy=True).transform
    scope=unary_union([transform(project,shape(f['geometry'])) for f in fs if f.get('id') in ids]).buffer(2)
    raw=json.loads(measured.read_text())['edits'];points=np.array([[e['xyz'][0]-2304+.5,e['xyz'][1]+.5,e['xyz'][2]+.5] for e in raw]);bng=np.column_stack([points[:,0]+tf.c,tf.f-points[:,2]]);tree=cKDTree(bng)
    plants={tuple(e['xyz']):e['after'] for e in json.loads(foliage.read_text())['edits'] if e['after'] in ('minecraft:oak_leaves','minecraft:short_grass','minecraft:tall_grass','minecraft:fern')}
    edits={};targets=set();rows=[];counts=Counter()
    areas=json.loads((cache/'Topography_TopographicArea.geojson').read_text())['features']
    for f in areas:
        p=f['properties'];g=shape(f['geometry'])
        if 'Building' not in str(p.get('DescriptiveGroup')) or not g.is_valid or not scope.intersects(g) or g.geom_type not in ('Polygon','MultiPolygon'):continue
        for polygon in ([g] if g.geom_type=='Polygon' else g.geoms):
            for ring in [polygon.exterior,*polygon.interiors]:
                left,bottom,right,top=ring.bounds;x0=max(0,int(np.floor(left-tf.c))-1);z0=max(0,int(np.floor(tf.f-top))-1);x1=min(w,int(np.ceil(right-tf.c))+1);z1=min(h,int(np.ceil(tf.f-bottom))+1)
                if x1<=x0 or z1<=z0:continue
                mask=rasterize([(mapping(ring),1)],out_shape=(z1-z0,x1-x0),transform=tf*Affine.translation(x0,z0),all_touched=True,dtype='uint8');zz,xx=np.where(mask);cells=list(zip(xx+x0,zz+z0));buckets=defaultdict(list)
                for i,pt in enumerate(bng):
                    if ring.distance(Point(*pt))>1.5:continue
                    x,y,z=points[i]
                    if y<=ground[int(z),int(x)]+2:continue
                    s=ring.project(Point(*pt));buckets[int(np.floor(s))].append((s,y))
                anchors=[(float(np.mean([s for s,y in v])),float(np.quantile([y for s,y in v],.9))) for v in buckets.values()]
                stations=[ring.project(Point(tf.c+x+.5,tf.f-z-.5)) for x,z in cells];levels=closed_profile(stations,[a for a,b in anchors],[b for a,b in anchors],ring.length)
                fallback=0
                # For rings lacking wall returns, use only nearby measured points in
                # this same complex. This is explicitly an inferred proxy height.
                if not anchors:
                    for i,(x,z) in enumerate(cells):
                        distance,index=tree.query([tf.c+x+.5,tf.f-z-.5],k=min(24,len(points)),distance_upper_bound=8)
                        valid=np.isfinite(distance);near=points[np.atleast_1d(index)[valid],1];near=near[(near>ground[z,x]+2)&(near<=ground[z,x]+36)]
                        if len(near):levels[i]=float(np.quantile(near,.9));fallback+=1
                row={'TOID':p['TOID'],'ring_columns':len(cells),'measured_anchor_bins':len(anchors),'nearby_complex_proxy_columns':fallback,'OS_eaves_proxy_columns':0,'unresolved_columns':0,'sealed_columns':0};rows.append(row)
                for (x,z),height in zip(cells,levels):
                    base=int(ground[z,x])+1
                    if not np.isfinite(height) or not 1<=height-base<=35:
                        eaves=p.get('AbsH2');proxy=eaves-meta['vertical_offset_m'] if isinstance(eaves,(int,float)) else np.nan
                        if np.isfinite(proxy) and 1<=proxy-base<=35:height=proxy;row['OS_eaves_proxy_columns']+=1
                        else:row['unresolved_columns']+=1;continue
                    row['sealed_columns']+=1
                    for y in range(base,int(np.floor(height))+1):
                        xyz=(int(x)+2304,y,int(z));targets.add(xyz);old,states=reader.get(*xyz)
                        replace=old=='minecraft:air' or plants.get(xyz)==old or old.endswith('_slab') or old.endswith('_stairs')
                        if not replace:continue
                        edits[xyz]={'xyz':list(xyz),'before':old,'after':'minecraft:gray_wool','states':{},'kind':'user_requested_solid_ruin_wall_envelope','TOID':p['TOID']};counts[old]+=1
    for xyz,e in list(edits.items()):
        x,y,z=xyz;above=(x,y+1,z)
        if e['before']=='minecraft:tall_grass' and above not in edits and plants.get(above)=='minecraft:tall_grass' and reader.get(*above)[0]=='minecraft:tall_grass':edits[above]={'xyz':list(above),'before':'minecraft:tall_grass','after':'minecraft:air','states':{},'kind':'clear_recorded_orphaned_plant_half','TOID':e['TOID']}
    plan={'operation_family':'structures','edits':list(edits.values()),'wall_envelope_targets':[list(v) for v in sorted(targets)],'features':rows,'replaced_native_blocks':dict(counts),'source_hashes':{str(p):sha(p) for p in [packed/'sources.npz',osm,measured,foliage,cache/'Topography_TopographicArea.geojson']},'limitations':['User-requested solid wall envelope: windows, doors and mapped wall passage openings are deliberately sealed.','Mapped rings remain unchanged; courtyard interiors are not filled and no roofs are invented.','Long gaps use interpolated measured wall-top heights; rings without returns may use measured complex returns within8m. Invalid or absent local heights may use OS AbsH2 eaves as an explicit envelope-height proxy. These are inferred completion, not surveyed architecture.','Other park features outside the Towers wall envelope are preserved.']}
    output.write_text(json.dumps(plan,indent=2));print('edits',len(edits),'columns',sum(r['sealed_columns'] for r in rows),'unresolved',sum(r['unresolved_columns'] for r in rows))
