"""Evidence-constrained procedural ground cover, separate from measured plants."""
import json,zipfile,struct
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.bedrock_patch import extract_archive,snapshot

def eligible_ground_cells(ground,wood,lawn,protected):
    arrays=[np.asarray(v)for v in (ground,wood,lawn,protected)]
    if any(a.shape!=arrays[0].shape for a in arrays):raise ValueError('Aligned ground-cover masks required')
    return (arrays[1].astype(bool)|arrays[2].astype(bool))&~arrays[3].astype(bool)&(arrays[0]==1)

def prepare(packed,osm,survey,vegetation,output,*,scrub_survey=None):
    import rasterio
    from rasterio.features import rasterize
    from scipy.ndimage import binary_dilation
    from affine import Affine
    from shapely.geometry import shape,mapping
    from shapely.ops import transform
    from pyproj import Transformer
    a=dict(np.load(packed/'sources.npz'));meta=json.loads((packed/'sources.json').read_text());h,w=meta['shape'];tf=Affine(*meta['grid_transform']);proj=Transformer.from_crs(4326,27700,always_xy=True).transform;grass=[];woods=[];protected=[]
    for f in json.loads(osm.read_text())['features']:
        p=f['properties'];g=shape(f['geometry'])
        if g.geom_type not in ('Polygon','MultiPolygon')or not g.is_valid:continue
        g=mapping(transform(proj,g))
        if p.get('natural')in ('wood','scrub')or p.get('landuse')=='forest':woods.append((g,1))
        if p.get('landuse')in ('grass','meadow')or p.get('landcover')=='grass':grass.append((g,1))
        if p.get('building')not in (None,'no')or p.get('natural')=='water':protected.append((g,1))
    for f in json.loads(survey.read_text())['features']:protected.append((f['geometry'],1))
    def mask(geoms):return rasterize(geoms,out_shape=(h,w),transform=tf,dtype='uint8').astype(bool)if geoms else np.zeros((h,w),bool)
    scrub_features=[]
    if scrub_survey:
        area_features=json.loads(scrub_survey.read_text())['features']
        scrub_features=[(f['geometry'],1)for f in area_features if 'Scrub'in str(f['properties'].get('DescriptiveTerm'))]
        protected.extend((f['geometry'],1)for f in area_features if 'Building'in str(f['properties'].get('DescriptiveGroup')))
    scrub=mask(scrub_features);wood=mask(woods)|scrub;lawn=mask(grass);exclude=binary_dilation(mask(protected),iterations=2)
    # Only current baseline grass, never paving, water, reviewed soil or structures.
    candidate=eligible_ground_cells(a['ground'],wood,lawn,exclude)
    with rasterio.open(vegetation)as f:
        if f.shape!=(h,w)or f.transform!=tf:raise ValueError('Vegetation grid differs')
        veg=f.read(1,masked=True).filled(np.nan)
    z,x=np.indices((h,w));noise=((x.astype(np.uint64)*73856093)^(z.astype(np.uint64)*19349663)^83492791);noise=(noise^(noise>>13))*1274126177;pick=(noise%1000)/1000
    patch=(((x//4*2654435761)^(z//4*2246822519))%100)/100
    edits=[]
    for zz,xx in zip(*np.where(candidate&((pick<.095)|(wood&(patch<.09)&(pick<.35))|(scrub&(patch<.4)&(pick<.65))))):
        xx,zz=int(xx),int(zz);y=int(a['dtm_y'][zz,xx]);wx=xx+2304;r=float(pick[zz,xx]);iswood=bool(wood[zz,xx]);v=float(veg[zz,xx])
        if iswood and patch[zz,xx]<.09 and r<.35:
            edits.append({'xyz':[wx,y,zz],'before':'minecraft:grass_block','after':'minecraft:dirt_with_roots','states':{},'kind':'procedural_woodland_ground_texture'});continue
        # Dirt-path is a preview worn-ground patch in mapped lawn, not a new route.
        if not iswood and patch[zz,xx]<.025 and r<.06:
            edits.append({'xyz':[wx,y,zz],'before':'minecraft:grass_block','after':'minecraft:grass_path','states':{},'kind':'procedural_worn_lawn_texture'});continue
        if scrub[zz,xx]and patch[zz,xx]<.4 and r<.65:
            name='oak_leaves';states={'persistent_bit':1,'update_bit':0};kind='procedural_mapped_scrub_leaf_cluster'
        elif np.isfinite(v)and .35<=v<=2.5 and r<.045:
            name='oak_leaves';states={'persistent_bit':1,'update_bit':0};kind='short_vegetation_height_guided_leaf_cluster'
        elif r<.018:
            name='tall_grass';states={'upper_block_bit':0};kind='procedural_tall_grass'
        elif iswood and r<.045:name='fern';states={};kind='procedural_woodland_fern'
        else:name='short_grass';states={};kind='procedural_grass'
        edits.append({'xyz':[wx,y+1,zz],'before':'minecraft:air','after':'minecraft:'+name,'states':states,'kind':kind})
        if name=='tall_grass':edits.append({'xyz':[wx,y+2,zz],'before':'minecraft:air','after':'minecraft:tall_grass','states':{'upper_block_bit':1},'kind':kind})
    report={'edits':edits,'source_hashes':{k:sha(v)for k,v in [('packed',packed/'sources.npz'),('osm',osm),('survey',survey),('vegetation',vegetation)]},'candidate_ground_cells':int(candidate.sum()),'counts':dict(Counter(e['after']for e in edits)),'limitations':['Procedural broad-cover rendering, not surveyed individual plants or species.','Leaves use mapped scrub or short-vegetation context; exact bush positions/heights/species are procedural.','Rooted dirt/worn lawn texture is stylistic, not measured soil.','Dirt-path block changes surface collision height by 1/16m; no terrain elevation grid changes.','No new path polygons or paving textures.']}
    if scrub_survey:report['source_hashes']['scrub_survey']=sha(scrub_survey)
    output.write_text(json.dumps(report,indent=2));print(report['counts'])

def export(plan,baseline,output,work,*,display_name=None):
    import leveldb
    from amulet_nbt import NamedTag,CompoundTag,StringTag,IntTag,ByteTag
    from amulet.level.formats.leveldb_world.interface.chunk.base_leveldb_interface import BaseLevelDBInterface
    if output.exists()or work.exists():raise ValueError('Fresh output paths required')
    p=json.loads(plan.read_text());identity=sha(baseline);extract_archive(baseline,work);original=snapshot(work);codec=BaseLevelDBInterface();cache={};accepted=[];withheld=Counter()
    def keyof(x,y,z):return struct.pack('<ii',x//16,z//16)+b'\x2f'+struct.pack('b',y//16)
    def decode(key):
        if key in cache:return cache[key]
        if key in original:
            raw=original[key]
            if raw[:2]!=b'\x09\x01':raise ValueError('Unsupported storage')
            values,palette,tail=codec._load_palette_blocks(raw[3:])
            if tail:raise ValueError('Unsupported secondary storage')
            cache[key]=[values.astype(np.uint32),list(palette),raw[:3]]
        else:
            near=next(k for k in original if len(k)==10 and k[:9]==key[:9]);_,pp,_=codec._load_palette_blocks(original[near][3:]);version=pp[0].compound['version'].py_int
            palette=[NamedTag(CompoundTag({'name':StringTag('minecraft:air'),'states':CompoundTag({}),'version':IntTag(version)}))];cache[key]=[np.zeros((16,16,16),np.uint32),palette,b'\x09\x01'+key[9:]]
        return cache[key]
    def block(x,y,z):
        values,palette,_=decode(keyof(x,y,z));return palette[int(values[x%16,y%16,z%16])].compound
    blocked_bridges=set()
    planned={tuple(e['xyz']):e for e in p['edits']if e.get('kind')!='connected_DSM_bridge_candidate'}
    for route in p.get('bridge_routes',[]):
        if route['status']!='connected_DSM_deck_candidate':continue
        safe=True;y=route['deck_y']
        for xx,zz in route['deck_cells']:
            x,z=xx+2304,zz
            for yy in [y+1,y+2]:
                if block(x,yy,z)['name'].py_str!='minecraft:air'or(x,yy,z)in planned:safe=False;break
            base=block(x,y,z)['name'].py_str
            if base not in ('minecraft:air','minecraft:blue_wool','minecraft:stone','minecraft:stone_bricks','minecraft:gray_concrete','minecraft:gray_wool','minecraft:andesite','minecraft:polished_andesite','minecraft:cracked_stone_bricks','minecraft:cobblestone','minecraft:grass_block')or(x,y,z)in planned:safe=False
            if not safe:break
        if not safe:blocked_bridges.add(route['TOID']);route['native_status']='withheld_native_headroom_or_structure_conflict'
        else:route['native_status']='preflight_clear'
    for e in p['edits']:
        if e.get('kind')=='connected_DSM_bridge_candidate'and e.get('TOID')in blocked_bridges:withheld['bridge_native_preflight']+=1;continue
        x,y,z=e['xyz'];old=block(x,y,z)
        if old['name'].py_str!=e['before']:withheld['native_conflict']+=1;continue
        if p.get('operation_family')!='structures'and e['after']=='minecraft:tall_grass'and e['states']['upper_block_bit']==0:
            if block(x,y+1,z)['name'].py_str!='minecraft:air':withheld['tall_plant_headroom']+=1;continue
        if p.get('operation_family')!='structures'and e['after']=='minecraft:tall_grass'and e['states']['upper_block_bit']==1:
            below=block(x,y-1,z)
            if below['name'].py_str!='minecraft:tall_grass':withheld['missing_lower_half']+=1;continue
        if p.get('operation_family')!='structures'and e['before']=='minecraft:air'and e['states'].get('upper_block_bit',0)==0:
            if block(x,y-1,z)['name'].py_str not in ('minecraft:grass_block','minecraft:dirt_with_roots'):withheld['unsupported_plant']+=1;continue
        values,palette,_=decode(keyof(x,y,z));version=palette[0].compound['version'].py_int;state=CompoundTag({k:(StringTag(v)if isinstance(v,str)else ByteTag(v)if k.endswith('_bit')else IntTag(v))for k,v in e['states'].items()});tag=NamedTag(CompoundTag({'name':StringTag(e['after']),'states':state,'version':IntTag(version)}))
        try:index=palette.index(tag)
        except ValueError:index=len(palette);palette.append(tag)
        values[x%16,y%16,z%16]=index;accepted.append(e)
    changes={k:header+codec._save_palette_subchunk(values,palette)for k,(values,palette,header)in cache.items()};changes={k:v for k,v in changes.items()if original.get(k)!=v}
    # Recompute heightmaps only for changed chunks, preserving their biome bytes.
    after=original.copy();after.update(changes)
    by_chunk=defaultdict(list)
    for key,raw in after.items():
        if len(key)==10 and key[8]==47:by_chunk[key[:8]].append((key,raw))
    for prefix in {k[:8]for k in changes}:
        top=np.full((16,16),-65,np.int16)
        for key,raw in by_chunk[prefix]:
            values,palette,tail=codec._load_palette_blocks(raw[3:]);cy=struct.unpack('b',key[9:])[0];air=np.array([q.compound['name'].py_str=='minecraft:air'for q in palette]);np.maximum(top,np.max(np.where(~air[values],np.arange(16)[None,:,None]+16*cy,-65),axis=1),out=top)
        key=prefix+b'\x2b';changes[key]=(top.T+65).astype('<i2').tobytes()+original[key][512:]
    db=leveldb.LevelDB(str(work/'db'),create_if_missing=False)
    try:
        for k,v in changes.items():db.put(k,v)
        db.compact()
    finally:db.close()
    final=snapshot(work)
    if set(final)!=set(original)|set(changes)or any(final.get(k)!=changes.get(k,v)for k,v in original.items()):raise ValueError('Unrelated native record changed')
    if display_name is not None:
        from amulet_nbt import load
        raw=(work/'level.dat').read_bytes()
        if len(raw)<8 or struct.unpack('<I',raw[4:8])[0]!=len(raw)-8:raise ValueError('Invalid Bedrock metadata header')
        tag=load(raw[8:],compressed=False,little_endian=True);tag.compound['LevelName']=StringTag(display_name)
        body=tag.save_to(compressed=False,little_endian=True)
        (work/'level.dat').write_bytes(raw[:4]+struct.pack('<I',len(body))+body)
        (work/'levelname.txt').write_text(display_name)
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6)as z:
        for f in sorted(work.rglob('*')):
            if f.is_file()and not f.name.endswith('.lock'):z.write(f,f.relative_to(work))
    check=work.with_name(work.name+'-check');extract_archive(output,check)
    if snapshot(check)!=final:raise ValueError('Export roundtrip differs')
    if display_name is not None:
        assert (check/'levelname.txt').read_text()==display_name
        assert load((check/'level.dat').read_bytes()[8:],compressed=False,little_endian=True).compound['LevelName'].py_str==display_name
    verification_cache={}
    for e in accepted:
        x,y,z=e['xyz'];key=keyof(x,y,z)
        if key not in verification_cache:verification_cache[key]=codec._load_palette_blocks(final[key][3:])[:2]
        values,palette=verification_cache[key];entry=palette[int(values[x%16,y%16,z%16])].compound
        assert entry['name'].py_str==e['after'];assert {k:(v.py_str if isinstance(v,StringTag)else v.py_int)for k,v in entry['states'].items()}==e['states']
    assert sha(baseline)==identity
    continuity={}
    for stage,records in [('before',original),('after',final)]:
        if not p.get('continuity_audit_voxels'):break
        audit_cache={};stats=Counter()
        for voxel in p['continuity_audit_voxels']:
            x,y,z=voxel['xyz'];key=keyof(x,y,z);category='wall'if 'facade'in voxel['kind']else'roof'
            if key not in records:name='minecraft:air'
            else:
                if key not in audit_cache:audit_cache[key]=codec._load_palette_blocks(records[key][3:])[:2]
                values,palette=audit_cache[key];name=palette[int(values[x%16,y%16,z%16])].compound['name'].py_str
            stats[category+'_target_cells']+=1
            if name=='minecraft:air':stats[category+'_empty_cells']+=1
            if category=='wall'and name.endswith('_slab'):stats['wall_partial_slab_cells']+=1
        continuity[stage]=dict(stats)
    report=dict(p,continuity_audit=continuity,edits=accepted,placed_counts=dict(Counter(e['after']for e in accepted)),native_checks=len(accepted),withheld=dict(withheld),baseline_preserved=True,output_sha256=sha(output),output_bytes=output.stat().st_size,minecraft_client_tested=False)
    output.with_suffix('.json').write_text(json.dumps(report,indent=2));print(report['placed_counts'],'verified',len(accepted))
