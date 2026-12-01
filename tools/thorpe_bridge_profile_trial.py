"""Thorpe bridge footprint/profile trial from public OSM geometry and EA rasters."""
import json
from pathlib import Path
import numpy as np
from scipy.ndimage import median_filter
from rasterio.features import rasterize
from shapely.geometry import Polygon,LineString,mapping
from pyproj import Transformer
from voxel_mapper.public_evidence import sha
from tools.repair_chessington_tiger_bridge import slab_at_surface


def longitudinal_profile(along,heights):
    start=int(np.floor(along.min()));end=int(np.floor(along.max()));bins=np.arange(start,end+1);profile=np.full(len(bins),np.nan)
    for i,b in enumerate(bins):
        sample=heights[(along>=b-2)&(along<b+3)&np.isfinite(heights)]
        if len(sample):profile[i]=np.percentile(sample,25)
    if np.any(~np.isfinite(profile)):raise ValueError('Missing cross-section surface; withhold rather than invent heights')
    working=profile.copy()
    # A single terminal canopy/parapet cell must not create a four-metre
    # deck spike. Only one terminal metre may borrow adjacent section height;
    # this bounded inference is recorded against the unmodified raw profile.
    if len(working)>=4:
        for end,near in [(0,slice(1,4)),(-1,slice(-4,-1))]:
            reference=float(np.median(working[near]))
            if abs(working[end]-reference)>.35:working[end]=reference
    smooth=median_filter(working,size=5,mode='nearest')
    if np.max(np.abs(np.diff(smooth)))>.35:raise ValueError('Abrupt interior surface jump: bridge requires explicit stair or roof/deck review')
    return bins+.5,smooth,profile


def prepare(source,packed):
    import rasterio
    from affine import Affine
    from tools.generate_surveyed_park import ID,NAMES
    from voxel_mapper.raw_preview import height_indices
    packed.mkdir(exist_ok=False);project=Transformer.from_crs(4326,27700,always_xy=True);osm=json.loads((source/'osm.json').read_text());bounds=[503232,168192,503872,168640];west,south,east,north=bounds;w=east-west;h=north-south
    with rasterio.open(source/'dtm.tif')as dt:
        win=__import__('rasterio').windows.from_bounds(*bounds,dt.transform);terrain=dt.read(1,window=win);tf=dt.window_transform(win)
    with rasterio.open(source/'dsm.tif')as ds:surface=ds.read(1,window=win)
    if not np.isfinite(terrain).all()or np.any(terrain<-100):raise ValueError('Invalid terrain')
    offset=-64;ground=height_indices(terrain,offset);empty=np.full((h,w),-32768,np.int16);material=np.full((h,w),ID['grass_block'],np.uint16);classes=np.zeros((h,w),np.uint8);water=[];paths=[];features=[];excluded=[]
    for e in osm['elements']:
        tags=e['tags'];coords=[project.transform(q['lon'],q['lat'])for q in e['geometry']]
        if len(coords)<2:continue
        if tags.get('natural')=='water'and coords[0]==coords[-1]and len(coords)>=4:
            p=Polygon(coords)
            if p.is_valid:water.append((mapping(p),1))
        if tags.get('highway')in ['footway','path','pedestrian','service']and not tags.get('bridge')and tags.get('man_made')!='bridge':paths.append((mapping(LineString(coords).buffer(1.5)),1))
        if tags.get('bridge')and (tags.get('attraction')or tags.get('access')=='no'or tags.get('bridge:structure')=='floating'):excluded.append({'osm_way_id':e['id'],'tags':tags})
        if tags.get('man_made')=='bridge'and coords[0]==coords[-1]and len(coords)>=4:features.append((e,Polygon(coords)))
    if water:material[rasterize(water,out_shape=(h,w),transform=tf).astype(bool)]=ID['water']
    if paths:
        m=rasterize(paths,out_shape=(h,w),transform=tf).astype(bool);material[m]=ID['stone_bricks'];classes[m]=4
    rows=[];edits=[]
    for e,p in features:
        core=rasterize([(mapping(p),1)],out_shape=(h,w),transform=tf).astype(bool);deck=rasterize([(mapping(p),1)],out_shape=(h,w),transform=tf,all_touched=True).astype(bool);z,x=np.where(core)
        if len(x)<10:continue
        xy=np.c_[x+.5,z+.5];centre=xy.mean(0);_,_,v=np.linalg.svd(xy-centre);axis=v[0];along=(xy-centre)@axis;across=(xy-centre)@v[1];central=np.abs(across)<=2.5
        try:chain,profile,raw=longitudinal_profile(along[central],surface[core][central])
        except ValueError as error:rows.append({'osm_way_id':e['id'],'status':'withheld','reason':str(error)});continue
        targets=[]
        for zz,xx in zip(*np.where(deck)):
            d=(np.array([xx+.5,zz+.5])-centre)@axis;odn=float(np.interp(d,chain,profile));y,state,top=slab_at_surface(odn-offset)
            # Changes affect only the measured footprint's top surface. DTM
            # backing is retained; no unmeasured under-deck cutout is invented.
            if ground[zz,xx]>y:raise ValueError('Bridge surface lies below more than one terrain cell')
            before='minecraft:'+NAMES[int(material[zz,xx])]if ground[zz,xx]==y else'minecraft:air';targets.append({'xyz':[int(xx),int(y),int(zz)],'before':before,'after':'minecraft:normal_stone_slab','states':state,'kind':'Thorpe_longitudinal_bridge_deck_candidate','osm_way_id':e['id'],'top_surface_y':top})
        heights={(p['xyz'][0],p['xyz'][2]):p['top_surface_y']for p in targets};maximum=max(abs(height-heights[n])for (x,z),height in heights.items()for n in [(x+1,z),(x,z+1)]if n in heights)
        if maximum>.5:raise ValueError('Deck has an unwalkable height discontinuity')
        start=next(iter(heights));seen={start};queue=[start]
        for x,z in queue:
            for n in [(x-1,z),(x+1,z),(x,z-1),(x,z+1)]:
                if n in heights and n not in seen:seen.add(n);queue.append(n)
        if len(seen)!=len(heights):raise ValueError('Footprint raster disconnected')
        rows.append({'osm_way_id':e['id'],'status':'DSM_profile_candidate','footprint_cells':len(targets),'profile_length_m':float(chain[-1]-chain[0]),'surface_ODN_range':[float(profile.min()),float(profile.max())],'single_median_flattening_max_error_m':float(np.max(np.abs(profile-np.median(profile)))),'quantized_top_max_error_m':max(abs(p['top_surface_y']-(float(np.interp((np.array([p['xyz'][0]+.5,p['xyz'][2]+.5])-centre)@axis,chain,profile))-offset))for p in targets),'max_adjacent_step_m':maximum,'four_connected':True,'profile_chainage_local_m':chain.tolist(),'profile_ODN':profile.tolist(),'raw_cross_section_p25_ODN':raw.tolist(),'terminal_or_filtered_outlier_bins':np.flatnonzero(np.abs(raw-profile)>.5).tolist(),'world_centre_xz':centre.tolist(),'axis_xz':axis.tolist(),'entrance_connections_verified':False});edits.extend(targets)
    arrays={'ground_y':ground,'ground_material':material,'surface_classes':classes,'roof_y':empty,'roof_half':np.zeros((h,w),bool),'wall_top':empty,'seam_low':empty,'boundary_top':empty,'step_slabs':np.zeros((h,w),bool),'canopy_y':empty,'trunk_top':empty,'lowcover':np.zeros((h,w),np.uint8)};np.savez_compressed(packed/'park.npz',**arrays)
    meta={'park':'Thorpe Park - Bridge Profile Inspection','shape':[h,w],'crs':'EPSG:27700','grid_transform':list(tf)[:6],'bounds_bng':bounds,'vertical_offset_m':offset,'native_palette':NAMES,'ground_base_y':int(ground.min())-8,'spawn_xyz':[420,90,200],'payload_sha256':sha(packed/'park.npz'),'source_hashes':{str(p):sha(p)for p in [source/'osm.json',source/'dtm.tif',source/'dsm.tif']},'limitations':['Inspection terrain and three mapped bridge footprints only; not a complete Thorpe Park recreation.','OS credential unavailable: bridge polygons are OSM, not OS.','Context path widths use an illustrative 3m corridor; bridge widths use mapped polygons.','DSM upper surfaces can include rails/covering; no raw LiDAR deck returns verified.','No rails, supports, hidden cutouts or entrance ramps are invented.']};(packed/'park.json').write_text(json.dumps(meta,indent=2));plan={'operation_family':'structures','edits':edits,'bridges':rows,'excluded_bridge_ways':excluded,'world_geometry_role':'Provisional bridge footprint and longitudinal height test','limitations':meta['limitations'],'entrance_connections_verified':False};(source/'bridge-plan.json').write_text(json.dumps(plan,indent=2));print('Bridge profiles',[(p['osm_way_id'],p.get('footprint_cells'),p.get('surface_ODN_range'))for p in rows],flush=True)
