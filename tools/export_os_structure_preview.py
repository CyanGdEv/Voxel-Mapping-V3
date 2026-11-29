"""Add provenance-tracked OS markouts and terrain-following steps to a world copy."""
import argparse,json,zipfile,shutil
from pathlib import Path
from collections import Counter
import numpy as np
from voxel_mapper.bedrock_patch import extract_archive
from voxel_mapper.public_evidence import sha


def role(properties,kind):
    group=str(properties.get('DescriptiveGroup',''));term=str(properties.get('DescriptiveTerm',''))
    if 'Overhead'in term or 'Bridge'in term or 'Archway'in term:return None
    if 'Step'in term:return 'steps'
    if 'Building'in group:return 'building_outline'
    if kind=='line'and properties.get('PhysicalPresence')=='Obstructing':return 'obstructing_boundary'
    if kind=='area'and 'Fountain'in term:return 'fountain_outline'
    return None


def prepare(sources,packed):
    from affine import Affine
    from rasterio.features import rasterize
    from shapely.geometry import shape,mapping,box
    meta=json.loads((packed/'sources.json').read_text())
    if sha(packed/'sources.npz')!=meta['payload_sha256']:raise ValueError('Source hash mismatch')
    arrays=np.load(packed/'sources.npz');tf=Affine(*meta['grid_transform']);heights=arrays['dtm_y'];h,w=heights.shape
    extent=box(tf.c,tf.f-h,tf.c+w,tf.f);placements={};counts=Counter();records=[]
    for kind,name in [('area','Topography_TopographicArea.geojson'),('line','Topography_TopographicLine.geojson')]:
        data=json.loads((sources/name).read_text())
        if data.get('crs',{}).get('properties',{}).get('name')!='EPSG:27700':raise ValueError('BNG required')
        for feature in data['features']:
            p=feature['properties'];r=role(p,kind)
            if r is None:continue
            g=shape(feature['geometry'])
            if not g.is_valid:continue
            if kind=='area'and r!='steps':g=g.boundary
            g=g.intersection(extent)
            if g.is_empty:continue
            mask=rasterize([(mapping(g),1)],out_shape=(h,w),transform=tf,all_touched=kind=='line'or r!='steps',dtype='uint8')
            n=0
            for z,x in zip(*np.where(mask)):
                y=int(heights[z,x])
                if y==-32768:continue
                if arrays['ground'][z,x]==13:continue # preserve mapped water
                # Higher priority building/boundary markouts cannot be erased by later step lines.
                priority={'steps':1,'fountain_outline':2,'obstructing_boundary':3,'building_outline':4}[r]
                key=(int(x),int(z));old=placements.get(key)
                if old and old['priority']>=priority:continue
                direction=None
                if r=='steps':
                    # Cardinal uphill direction sampled from existing terrain, never inferred height.
                    candidates=[(int(heights[nz,nx])-y,d)for nx,nz,d in [(x+1,z,0),(x-1,z,1),(x,z+1,2),(x,z-1,3)]if 0<=nx<w and 0<=nz<h and heights[nz,nx]!=-32768]
                    rise,direction=max(candidates,default=(0,None))
                    if rise<=0:direction=None
                placements[key]={'x':int(x),'z':int(z),'y':y,'role':r,'priority':priority,'direction':direction,'TOID':p['TOID'],'version_date':p.get('VersionDate')};n+=1
            if n:counts[r]+=1;records.append({'TOID':p['TOID'],'role':r,'source_version':p.get('VersionDate')})
    return placements,counts,records


def export(sources,packed,baseline,output,work):
    import amulet
    from amulet.api.block import Block
    from amulet_nbt import IntTag,ByteTag
    if output.exists()or work.exists():raise ValueError('Fresh output/work required')
    identity=sha(baseline)
    plan=json.loads((sources/'structure-placement-plan.json').read_text());placements={i:e for i,e in enumerate(plan['placements'])};counts=plan['counts'];records=plan['features']
    if sha(packed/'sources.npz')!=plan['packed_sha256']:raise ValueError('Plan source differs')
    extract_archive(baseline,work);world=amulet.load_level(str(work));changes=[];ox=2304;affected=set()
    blocks={'building_outline':'white_wool','obstructing_boundary':'light_gray_wool','fountain_outline':'cyan_wool','steps':'orange_wool','bridge_deck_candidate':'blue_wool'}
    try:
        for e in placements.values():
            x,z,y=e['x']+ox,e['z'],e['y'];name=blocks[e['role']];props={}
            # Stair-shaped blocks only where terrain supports a sampled uphill direction.
            # Flat/unknown step positions remain explicit orange survey markers.
            if e['role']=='steps'and e['direction']is not None:
                name='stone_stairs';props={'weirdo_direction':IntTag(e['direction']),'upside_down_bit':ByteTag(0)}
            yy=e['deck_block_y']if e['role']=='bridge_deck_candidate'else y if e['role']=='steps'else y+1
            previous,_=world.get_version_block(x,yy,z,'minecraft:overworld',('bedrock',(1,21,120)))
            if e['role']!='steps'and previous.namespaced_name!='minecraft:air':continue
            b=Block('minecraft',name,props);world.set_version_block(x,yy,z,'minecraft:overworld',('bedrock',(1,21,120)),b)
            affected.add((x//16,z//16))
            changes.append(dict(e,world_xyz=[x,yy,z],block=name,previous=previous.namespaced_name))
        from voxel_mapper.raw_preview import finalize_display_heightmap
        for cx,cz in affected:
            chunk=world.get_chunk(cx,cz,'minecraft:overworld');finalize_display_heightmap(chunk);chunk.changed=True
        world.save()
    finally:world.close()
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6)as archive:
        for p in sorted(work.rglob('*')):
            if p.is_file()and not p.name.endswith('.lock'):archive.write(p,p.relative_to(work))
    check=work.with_name(work.name+'-check');extract_archive(output,check);world=amulet.load_level(str(check))
    try:
        for e in changes:
            b,_=world.get_version_block(*e['world_xyz'],'minecraft:overworld',('bedrock',(1,21,120)))
            if b.namespaced_name!='minecraft:'+e['block']:raise ValueError('Native readback differs')
    finally:world.close()
    if sha(baseline)!=identity:raise ValueError('Baseline changed')
    report={'source_cache_partial':not plan.get('complete_acquisition',False),'features_used':dict(counts),'placed_blocks':dict(Counter(e['block']for e in changes)),'independent_native_checks':len(changes),'baseline_preserved':True,'baseline_sha256':identity,'output_sha256':sha(output),'output_bytes':output.stat().st_size,'changes':changes,'features':records,'limitations':['Gardens acquisition envelope only; not complete park OS coverage.','White wool building outlines, light grey wool obstructing boundaries (not verified walls), cyan wool fountains.','Orange wool indicates mapped steps without resolvable uphill direction; stone stairs use local DTM direction only.','One-block outline markers are not surveyed heights; no roof/wall volumes inferred.','Blue wool is an unaccepted bridge deck candidate from DSM, not independently classified deck returns. Two other bridges withheld.','1m DTM cannot resolve individual real stair risers.','Provider positional accuracy unvalidated; no client test; no new training labels.']}
    output.with_suffix('.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items()if k not in ('changes','features')},indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['sources','packed','baseline','output','work']:p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();export(a.sources,a.packed,a.baseline,a.output,a.work)
