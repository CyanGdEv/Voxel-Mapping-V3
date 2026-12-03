"""Restore mapped open watercourses and LiDAR-height cascade previews.

No hidden culvert tunnels or themed waterfalls are invented. Channels use a
labelled one-block shallow bed proxy; real water depths are not surveyed here.
"""
import json
from pathlib import Path
from collections import Counter
import numpy as np
from voxel_mapper.feature_continuity import NativeBlocks
from voxel_mapper.public_evidence import sha

def falling_levels(low,high,*,max_drop=6):
    """Vertical water riser only between neighbouring mapped wet cells."""
    return list(range(int(low)+1,int(high)+1)) if 0<int(high)-int(low)<=max_drop else []

def prepare(cache,packed,native,output,*,navigation=(),bridge=None):
    from affine import Affine
    from shapely.geometry import shape,mapping
    from rasterio.features import rasterize
    a=np.load(packed/'sources.npz');terrain=a['dtm_y'];meta=json.loads((packed/'sources.json').read_text());tf=Affine(*meta['grid_transform']);h,w=meta['shape'];reader=NativeBlocks(native)
    layers={name:json.loads((cache/('Topography_Topographic'+name+'.geojson')).read_text())['features'] for name in ['Area','Line','Point']}
    def raster(g):
        l,b,r,t=g.bounds;x0=max(0,int(np.floor(l-tf.c))-1);z0=max(0,int(np.floor(tf.f-t))-1);x1=min(w,int(np.ceil(r-tf.c))+1);z1=min(h,int(np.ceil(tf.f-b))+1)
        if x1<=x0 or z1<=z0:return []
        m=rasterize([(mapping(g),1)],out_shape=(z1-z0,x1-x0),transform=tf*Affine.translation(x0,z0),all_touched=True,dtype='uint8');zz,xx=np.where(m);return [(int(x+x0),int(z+z0)) for x,z in zip(xx,zz)]
    path_geometries=[(f['geometry'],1) for f in layers['Area'] if any(k in str(f['properties'].get('DescriptiveGroup')) for k in ['Path','Road Or Track','Building'])]
    protected_mask=rasterize(path_geometries,out_shape=(h,w),transform=tf,dtype='uint8').astype(bool)
    protected=set()
    for receipt in navigation:
        p=json.loads(receipt.read_text())
        for e in p.get('placed_transitions',[])+[e for e in p.get('edits',[]) if e.get('kind')=='mapped_step_DTM_transition_candidate']:
            x,y,z=e['xyz']
            for dy in [0,1,2]:protected.add((x,y+dy,z))
    if bridge:
        b=json.loads(bridge.read_text())
        for x,z in b['all_deck_cells']:
            for dy in [0,1,2]:protected.add((x+2304,b['deck_block_y']+dy,z))
    rows=[];courses={};falls=[];counts=Counter();edits={};targets={};natural={'minecraft:grass_block','minecraft:dirt','minecraft:coarse_dirt','minecraft:dirt_with_roots','minecraft:stone','minecraft:gravel','minecraft:sand','minecraft:mud'}
    plants={'minecraft:short_grass','minecraft:tall_grass','minecraft:fern','minecraft:oak_leaves'}
    for layer in ['Area','Line']:
        for f in layers[layer]:
            p=f['properties'];term=str(p.get('DescriptiveTerm'));group=str(p.get('DescriptiveGroup'))
            if 'Inland Water' not in group or term not in ('Watercourse','Waterfall'):continue
            g=shape(f['geometry']);row={'TOID':p['TOID'],'layer':layer,'term':term,'status':'mapped_watercourse_preview','source_version':p.get('VersionDate'),'geometry_confidence':'OS mapped polygon' if layer=='Area' else 'OS line; one-block quantized width proxy','elevation_confidence':'EA DTM metre-quantized surface; local drops inferred','material_confidence':'OS water classification','accepted_columns':0,'withheld_columns':0};rows.append(row)
            if not g.is_valid or g.is_empty:row['status']='invalid_geometry_withheld';continue
            cells=raster(g)
            if term=='Waterfall':falls.append((g,row,cells));row['status']='explicit_waterfall_cross_section_review';continue
            for x,z in cells:
                if protected_mask[z,x]:row['withheld_columns']+=1;counts['mapped_path_or_building_crossing']+=1;continue
                ground=int(terrain[z,x]);old=reader.get(x+2304,ground,z)[0]
                # Existing water remains at its previously accepted elevation.
                level=ground if old=='minecraft:water' else ground-1
                if old not in natural|{'minecraft:water'}:row['withheld_columns']+=1;counts['non_natural_surface_conflict']+=1;continue
                if any((x+2304,y,z) in protected for y in [level,ground]):row['withheld_columns']+=1;continue
                courses[x,z]={'level':level,'ground':ground,'row':row};row['accepted_columns']+=1
    def propose(x,y,z,after,states,kind,row,allow):
        xyz=(x+2304,int(y),z);old,oldstates=reader.get(*xyz)
        if xyz in protected:counts['navigation_preserved']+=1;return False
        if old not in allow:counts[kind+':solid_conflict']+=1;return False
        if old!=after or oldstates!=states:edits[xyz]={'xyz':list(xyz),'before':old,'after':after,'states':states,'kind':kind,'TOID':row['TOID']}
        targets[xyz]={'xyz':list(xyz),'after':after,'states':states,'kind':kind,'TOID':row['TOID']}
        return True
    # Containment check: do not put a new source against an unmapped open bank.
    safe={}
    for (x,z),v in courses.items():
        level=v['level'];bank_open=False
        for nx,nz in [(x-1,z),(x+1,z),(x,z-1),(x,z+1)]:
            if (nx,nz) in courses:continue
            if not (0<=nx<w and 0<=nz<h):bank_open=True;break
            name=reader.get(nx+2304,level,nz)[0]
            if name in {'minecraft:air',*plants}:bank_open=True;break
        if bank_open:v['row']['withheld_columns']+=1;v['row']['accepted_columns']-=1;counts['open_bank_withheld']+=1;continue
        below=reader.get(x+2304,level-1,z)[0]
        if below in {'minecraft:air','minecraft:water',*plants}:v['row']['withheld_columns']+=1;v['row']['accepted_columns']-=1;counts['unsupported_bed_withheld']+=1;continue
        safe[x,z]=v
    # Recheck final edges after withholding neighbours; a rejected cell must not
    # leave an otherwise accepted source facing an unmapped air opening.
    while True:
        remove=[]
        for (x,z),v in safe.items():
            for nx,nz in [(x-1,z),(x+1,z),(x,z-1),(x,z+1)]:
                if (nx,nz) in safe:continue
                if reader.get(nx+2304,v['level'],nz)[0] in {'minecraft:air',*plants}:remove.append((x,z));break
        if not remove:break
        for key in remove:
            v=safe.pop(key);v['row']['accepted_columns']-=1;v['row']['withheld_columns']+=1;counts['final_open_bank_withheld']+=1
    for (x,z),v in safe.items():
        ground=v['ground'];level=v['level'];row=v['row']
        if level<ground:propose(x,ground,z,'minecraft:air',{},'shallow_channel_clearance_proxy',row,natural|plants|{'minecraft:air'})
        propose(x,level,z,'minecraft:water',{'liquid_depth':0},'mapped_watercourse_surface',row,natural|{'minecraft:water','minecraft:air'})
        # Clear procedural low vegetation directly above the channel only.
        for y in [ground+1,ground+2]:
            if reader.get(x+2304,y,z)[0] in plants:propose(x,y,z,'minecraft:air',{},'clear_channel_vegetation',row,plants)
    fall_columns=0;unresolved_drops=[]
    for (x,z),v in safe.items():
        higher=[safe[n]['level'] for n in [(x-1,z),(x+1,z),(x,z-1),(x,z+1)] if n in safe and safe[n]['level']>v['level']]
        if not higher:continue
        high=max(higher);levels=falling_levels(v['level'],high)
        if not levels:unresolved_drops.append({'xz':[x+2304,z],'drop_blocks':high-v['level']});continue
        for y in levels:
            # Source terrain is removed only at the one-block shallow channel top.
            # Additional curtain voxels occupy air, not carved cliff interiors.
            xyz=(x+2304,y,z);current=edits.get(xyz,{}).get('after',reader.get(*xyz)[0])
            if current!='minecraft:air':continue
            old=reader.get(*xyz)[0]
            if old not in natural|plants|{'minecraft:air'}:continue
            # Replace any preceding clearance edit at this same voxel atomically.
            if propose(x,y,z,'minecraft:water',{'liquid_depth':8},'DTM_profile_cascade_riser_proxy',v['row'],natural|plants|{'minecraft:air'}):fall_columns+=1
    # A waterfall marker is a lip, not a full stream route. Only reconstruct it
    # when it intersects an accepted mapped wet corridor; otherwise retain evidence.
    for g,row,cells in falls:
        near=[(x,z) for x,z in cells if (x,z) in safe]
        row['accepted_columns']=len(near);row['status']='mapped_waterfall_over_accepted_channel' if near else 'waterfall_lip_retained_no_supported_channel'
        row['LiDAR_lip_ground_range_blocks']=[int(min(terrain[z,x] for x,z in cells)),int(max(terrain[z,x] for x,z in cells))] if cells else None
    result={'operation_family':'structures','edits':list(edits.values()),'water_targets':list(targets.values()),'features':rows,'audit_counts':dict(counts),'channel_columns':[{'xz':[x+2304,z],'water_y':v['level'],'DTM_ground_y':v['ground'],'TOID':v['row']['TOID']} for (x,z),v in safe.items()],'accepted_channel_columns':len(safe),'cascade_riser_voxels':fall_columns,'unresolved_large_drops':unresolved_drops,'protected_navigation_voxels':[list(v) for v in sorted(protected)],'source_hashes':{str(p):sha(p) for p in [packed/'sources.npz',*[cache/('Topography_Topographic'+n+'.geojson') for n in ['Area','Line','Point']]]},'Nemesis_status':'No mapped watercourse/waterfall in acquired OS data around ride; no themed cascade invented.','limitations':['Line widths and one-block shallow channel beds are explicit preview proxies, not surveyed depths.','Cascades are local DTM steps within mapped wet corridors, not detailed rock-face reconstruction.','Culvert interiors are not excavated; mapped paths/buildings, decks and step clearance retained.','Explicit waterfall lips without an accepted channel remain unresolved.','Water containment is statically checked before export; Minecraft fluid simulation has not been client-tested.']}
    output.write_text(json.dumps(result,indent=2));print('columns',len(safe),'edits',len(edits),'cascade voxels',fall_columns,'withheld',dict(counts),'explicit falls',[(r['TOID'],r['status']) for g,r,c in falls])

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('cache','packed','native','output'):parser.add_argument('--'+key,type=Path,required=True)
    parser.add_argument('--navigation',type=Path,action='append',default=[])
    parser.add_argument('--bridge',type=Path)
    prepare(**vars(parser.parse_args()))
