"""Replace a misclassified building shell with a elevated bridge surface trial."""
import json,math
from pathlib import Path
import numpy as np
from affine import Affine
from rasterio.features import rasterize
from shapely.geometry import shape,mapping,LineString
from voxel_mapper.feature_continuity import NativeBlocks
from voxel_mapper.public_evidence import sha


def slab_at_surface(surface):
    top=round(surface*2)/2;y=math.ceil(top)-1
    return y,{'minecraft:vertical_half':'top'if top==round(top)else'bottom'},top


def prepare(source,native,output):
    meta=json.loads((source/'packed/park.json').read_text());a=dict(np.load(source/'packed/park.npz'));tf=Affine(*meta['grid_transform']);h,w=meta['shape'];features=json.loads((source/'os/Topography_TopographicArea.geojson').read_text())['features'];toid='osgb5000005334195941';feature=next(f for f in features if f['properties']['TOID']==toid);g=shape(feature['geometry']);reader=NativeBlocks(native)
    raster=lambda geometry,touched=False:rasterize([(mapping(geometry),1)],out_shape=(h,w),transform=tf,all_touched=touched,dtype='uint8').astype(bool)
    core=raster(g);deck=raster(g,True);boundary=raster(g.boundary,True);other=[shape(f['geometry']).buffer(.01)for f in features if f['properties']['TOID']!=toid and 'Building'in str(f['properties'].get('DescriptiveGroup'))and 'bridge'not in str(f['properties'].get('DescriptiveTerm','')).lower()];from shapely import union_all
    protected=raster(union_all(other),True);z,x=np.where(core);xy=np.c_[x+.5,z+.5];centre=xy.mean(0);_,_,v=np.linalg.svd(xy-centre);axis=v[0];along=(xy-centre)@axis;anchors=[]
    for sign in [-1,1]:
        extent=max(sign*along);point=centre+sign*axis*(extent+2);xx,zz=np.floor(point).astype(int);top=float(a['ground_y'][zz,xx]+1);anchors.append({'grid_xz':[int(xx),int(zz)],'top_surface_y':top,'axis_distance':float((np.array([xx+.5,zz+.5])-centre)@axis)})
    import rasterio
    with rasterio.open(source/'ea-dsm.tif')as ds:surface=ds.read(1)-meta['vertical_offset_m']
    observed=surface[core];observed=observed[np.isfinite(observed)]
    bucket=np.round(observed*4).astype(int);keys,counts=np.unique(bucket,return_counts=True);mode=keys[counts.argmax()]/4;stable=observed[np.abs(observed-mode)<=.2]
    if len(stable)<12:raise ValueError('No stable elevated surface for this bridge')
    deck_surface=float(np.median(stable));spread=float(np.percentile(stable,90)-np.percentile(stable,10))
    if spread>.25:raise ValueError('Surface is too variable for a flat deck trial')
    # Keep elevated surface separate from the lower terrain/guest path. The
    # observed upper surface may include a covering; it is a review height.
    deck&=~protected
    edits={};cleared=0;conflicts=[]
    def edit(x,y,z,new,states,kind):
        old,oldstates=reader.get(x,y,z)
        if old==new and oldstates==states:return
        edits[(x,y,z)]={'xyz':[int(x),int(y),int(z)],'before':old,'before_states':oldstates,'after':new,'states':states,'kind':kind,'TOID':toid}
    # Remove only the generated bridge shell above original ground, not nearby
    # buildings or natural terrain backing. Roof cap values are not deck heights.
    for zz,xx in zip(*np.where((core|boundary)&~protected)):
        high=int(max(a['roof_y'][zz,xx],a['wall_top'][zz,xx]))
        for y in range(int(a['ground_y'][zz,xx])+1,high+1):
            old,_=reader.get(int(xx),y,int(zz))
            if old in ['minecraft:white_wool','minecraft:white_wool_slab','minecraft:gray_wool']:edit(xx,y,zz,'minecraft:air',{},'remove_misclassified_footbridge_building_shell');cleared+=1
    heights={};full_allowed={'minecraft:air','minecraft:stone','minecraft:grass_block','minecraft:dirt','minecraft:normal_stone_slab','minecraft:stone_bricks','minecraft:gray_concrete','minecraft:gray_wool','minecraft:andesite','minecraft:polished_andesite','minecraft:cobblestone','minecraft:cracked_stone_bricks','minecraft:mossy_stone_bricks','minecraft:white_wool','minecraft:white_wool_slab'}
    for zz,xx in zip(*np.where(deck)):
        y,states,top=slab_at_surface(deck_surface)
        if not 0<=top-(int(a['ground_y'][zz,xx])+1)<=12:conflicts.append([int(xx),int(zz),'terrain_difference']);continue
        old,_=reader.get(int(xx),y,int(zz))
        if old not in full_allowed:conflicts.append([int(xx),int(zz),old]);continue
        for yy in [y+1,y+2]:
            current=edits.get((xx,yy,zz),{}).get('after',reader.get(int(xx),yy,int(zz))[0])
            if current!='minecraft:air':conflicts.append([int(xx),int(zz),'headroom']);break
        else:edit(xx,y,zz,'minecraft:normal_stone_slab',states,'elevated_DSM_bridge_surface_trial');heights[(int(xx),int(zz))]=top
    if conflicts:raise ValueError('Bridge requires conflict resolution: '+str(conflicts[:10]))
    # Check the full raster footprint and a four-neighbour walkable route.
    start=next(iter(heights));seen={start};queue=[start]
    for x,z in queue:
        for n in [(x-1,z),(x+1,z),(x,z-1),(x,z+1)]:
            if n in heights and n not in seen and abs(heights[n]-heights[(x,z)])<=.5:seen.add(n);queue.append(n)
    if len(seen)!=len(heights):raise ValueError('Disconnected/steep deck')
    report={'operation_family':'structures','edits':list(edits.values()),'bridge_TOID':toid,'lower_terrain_diagnostic_points':anchors,'entrance_connections_verified':False,'DSM_stable_surface_local_y':deck_surface,'DSM_stable_samples':len(stable),'DSM_stable_p10_p90_spread':spread,'deck_cells':len(heights),'misclassified_shell_blocks_removed':cleared,'four_neighbour_connected':True,'maximum_deck_step_m':.5,'deck_top_y_range':[min(heights.values()),max(heights.values())],'height_method':'Elevated stable DSM upper-surface candidate, kept separate from lower terrain','source_hashes':{str(p):sha(p)for p in [source/'packed/park.npz',source/'os/Topography_TopographicArea.geojson']},'limitations':['DSM upper surface can be a covering rather than the deck; this is a provisional elevation trial, not a measured deck solution.','No measured under-deck clearance is available: terrain backing is retained.','No entrance ramps, rails, supports or overhead theming are fabricated; elevated entrances remain unresolved.','Normal stone slab is an inspection material; actual deck material is unverified.','This correction targets the Footbridge nearest the supplied Tiger Rock location; visual match remains for user inspection.']};output.write_text(json.dumps(report,indent=2));print('Deck',len(heights),'cells; removed shell',cleared,'height range',report['deck_top_y_range'],flush=True)
