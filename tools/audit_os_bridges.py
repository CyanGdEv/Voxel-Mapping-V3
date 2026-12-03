"""Check all mapped bridge footprints against DSM and bounded terrain anchors."""
import json
from pathlib import Path
from collections import Counter
import numpy as np

def add_candidates(cache,packed,integration):
    import rasterio
    from rasterio.features import rasterize
    from affine import Affine
    from shapely.geometry import LineString,mapping
    from tools.connect_bridge_preview import connected
    a=dict(np.load(packed/'sources.npz'));meta=json.loads((packed/'sources.json').read_text());tf=Affine(*meta['grid_transform']);h,w=meta['shape'];height=a['dtm_y'];areas=json.loads((cache/'Topography_TopographicArea.geojson').read_text())['features'];paths=rasterize([(f['geometry'],1)for f in areas if 'Path'in str(f['properties'].get('DescriptiveGroup'))or 'Road Or Track'in str(f['properties'].get('DescriptiveGroup'))],out_shape=(h,w),transform=tf,dtype='uint8').astype(bool)
    with rasterio.open('/workspace/evidence/alton/ea-2022/ea-national-dsm.tif')as f:surface=f.read(1)-meta['vertical_offset_m']
    bridges=[];edits=[]
    for f in areas:
        if 'bridge'not in str(f['properties'].get('DescriptiveTerm')).lower():continue
        m=rasterize([(f['geometry'],1)],out_shape=(h,w),transform=tf,dtype='uint8').astype(bool);z,x=np.where(m);row={'TOID':f['properties']['TOID'],'status':'insufficient_stable_deck_height','cells':len(x)};bridges.append(row)
        if len(x)<4:continue
        s=surface[z,x];g=height[z,x];median=float(np.median(s));spread=float(np.percentile(s,90)-np.percentile(s,10));rise=median-float(np.median(g));row.update(median_local_surface=median,p10_p90_spread=spread,median_terrain_difference=rise)
        if not np.isfinite(s).all()or spread>.75 or not .75<=rise<=15:continue
        y=int(np.floor(median));pts=np.column_stack([x,z]);centre=pts.mean(0);_,_,v=np.linalg.svd(pts-centre);axis=v[0];extent=int(np.ceil(np.max(np.abs((pts-centre)@axis))));anchors=[]
        for sign in [-1,1]:
            for distance in range(extent+1,extent+21):
                xx,zz=np.round(centre+sign*axis*distance).astype(int)
                if 0<=xx<w and 0<=zz<h and not m[zz,xx]and height[zz,xx]==y and paths[zz,xx]:anchors.append((int(xx),int(zz)));break
        if len(anchors)!=2:row['status']='missing_bounded_bank_anchors';continue
        line=LineString([tf*(xx+.5,zz+.5)for xx,zz in anchors]).buffer(1.5);corridor=rasterize([(mapping(line),1)],out_shape=(h,w),transform=tf,dtype='uint8').astype(bool)
        eligible=(corridor|m)&(m|paths)&(np.abs(surface-(y+1))<=.75)&(height<=y);zz,xx=np.where(eligible);cells=set(zip(map(int,xx),map(int,zz)))
        if not connected(cells,*anchors):row['status']='disconnected_supported_deck';continue
        row.update(status='connected_DSM_deck_candidate',anchors=anchors,deck_y=y,deck_cells=[list(c)for c in cells])
        for xx,zz in cells:edits.append({'xyz':[xx+2304,y,zz],'before':'minecraft:air','after':'minecraft:blue_wool','states':{},'kind':'connected_DSM_bridge_candidate','TOID':row['TOID']})
    p=json.loads(integration.read_text());existing={tuple(e['xyz'])for e in p['edits']}
    p['edits'].extend(e for e in edits if tuple(e['xyz'])not in existing);p['bridge_routes']=bridges;integration.write_text(json.dumps(p,indent=2));print(Counter(r['status']for r in bridges))
