"""Actual palette-model inference and native texture-only edits on a world copy."""
import json,io,zipfile,struct
from pathlib import Path
from collections import defaultdict,Counter
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.bedrock_patch import extract_archive,snapshot
from voxel_mapper.path_palette_recipes import RECIPES,NATIVE_STATES
from voxel_mapper.path_textures import apply_palette_textures

def prepare(model_path,archive,survey,packed,output):
    import joblib
    from PIL import Image
    from affine import Affine
    from rasterio.features import rasterize
    from tools.train_screenshot_palette import predict_palette
    model=joblib.load(model_path);meta=json.loads((packed/'sources.json').read_text());a=dict(np.load(packed/'sources.npz'));tf=Affine(*meta['grid_transform']);h,w=meta['shape'];sur=json.loads(survey.read_text());geoms=[(f['geometry'],1)for f in sur['features']if 'bridge'not in str(f['properties'].get('DescriptiveTerm')).lower()and ('Path'in str(f['properties'].get('DescriptiveGroup'))or f['properties'].get('Make')=='Manmade')]
    from shapely.geometry import shape,box
    from shapely.strtree import STRtree
    geometry_tree=STRtree([shape(g)for g,_ in geoms])
    observations=defaultdict(list)
    with zipfile.ZipFile(archive)as z:
        manifest=json.loads(z.read('manifest.json'))
        for sample in manifest['samples']:
            if sample['georef']['crs']!=meta['crs']:raise ValueError('CRS differs')
            chip_tf=Affine(*sample['georef']['transform']);rgb=np.asarray(Image.open(io.BytesIO(z.read(sample['image']))).convert('RGB'));bounds=box(*__import__('rasterio').transform.array_bounds(*rgb.shape[:2],chip_tf));nearby=[geoms[int(i)]for i in geometry_tree.query(bounds)];paths=rasterize(nearby,out_shape=rgb.shape[:2],transform=chip_tf,dtype='uint8').astype(bool)if nearby else np.zeros(rgb.shape[:2],bool);pred=predict_palette(model,rgb,paths)
            for row,col in zip(*np.where(pred['palette_labels']!=255)):
                east,north=chip_tf*(col+.5,row+.5);x,zz=~tf*(east,north);x,zz=int(np.floor(x)),int(np.floor(zz))
                if 0<=x<w and 0<=zz<h:observations[(x,zz)].append(int(pred['palette_labels'][row,col]))
    labels=np.full((h,w),255,np.uint8);conflicts=0
    for (x,z),votes in observations.items():
        if len(set(votes))!=1:conflicts+=1;continue
        labels[z,x]=votes[0]
    # Render only a bounded observed crop, while retaining absolute-coordinate seed.
    zz,xx=np.where(labels!=255)
    if not len(xx):raise ValueError('No non-abstaining predictions')
    x0,x1,z0,z1=int(xx.min()),int(xx.max())+1,int(zz.min()),int(zz.max())+1;sl=(slice(z0,z1),slice(x0,x1));height=a['dtm_y'][sl];classes=labels[sl];eligible=classes!=255
    rendered=apply_palette_textures(np.full(classes.shape,'unchanged',object),classes,eligible,height,np.zeros_like(eligible),RECIPES,origin=(2304+x0,z0))
    from voxel_mapper.ground_preview import BLOCKS
    edits=[]
    for z,x in zip(*np.where(eligible)):
        gx,gz=x+x0,z+z0;old=BLOCKS[int(a['ground'][gz,gx])]
        if old not in ('stone','stone_bricks','brick_block','gray_concrete','smooth_stone','cobblestone','light_gray_concrete'):continue
        edits.append({'xyz':[int(gx+2304),int(a['dtm_y'][gz,gx]),int(gz)],'before':'minecraft:'+old,'after':'minecraft:'+rendered['blocks'][z,x],'states':NATIVE_STATES.get(rendered['blocks'][z,x],{}),'palette_class':int(classes[z,x]),'procedural_weathering':bool(rendered['procedural_weathering'][z,x])})
    output.write_text(json.dumps({'edits':edits,'model_sha256':sha(model_path),'archive_sha256':sha(archive),'survey_sha256':sha(survey),'packed_sha256':sha(packed/'sources.npz'),'conflicting_overlap_cells_withheld':conflicts,'class_prediction_counts':{str(i):int(np.count_nonzero(labels==i))for i in range(1,5)},'threshold':.6,'inference_not_reviewed_labels':True,'geometry_changed':False,'independent_accuracy':None},indent=2));print('Texture candidates',len(edits),'classes',Counter(e['palette_class']for e in edits))

def export(plan,baseline,output,work):
    import leveldb
    from amulet_nbt import NamedTag,CompoundTag,StringTag,IntTag
    from amulet.level.formats.leveldb_world.interface.chunk.base_leveldb_interface import BaseLevelDBInterface
    if output.exists()or work.exists():raise ValueError('Fresh paths required')
    p=json.loads(plan.read_text());identity=sha(baseline);extract_archive(baseline,work);original=snapshot(work);groups=defaultdict(list)
    for e in p['edits']:
        x,y,z=e['xyz'];groups[struct.pack('<ii',x//16,z//16)+b'\x2f'+struct.pack('b',y//16)].append(e)
    codec=BaseLevelDBInterface();changes={};accepted=[];withheld=Counter()
    for key,edits in groups.items():
        raw=original.get(key)
        if raw is None or raw[:2]!=b'\x09\x01':raise ValueError('Unsupported native subchunk')
        values,palette,tail=codec._load_palette_blocks(raw[3:]);before=values.copy();values=values.astype(np.uint32);palette=list(palette);version=palette[0].compound['version'].py_int;expected=set();target_indices={}
        if tail:raise ValueError('Native remainder')
        for e in edits:
            x,y,z=e['xyz'];pos=(x%16,y%16,z%16);old=palette[int(values[pos])].compound
            if old['name'].py_str!=e['before']or old['states'].py_dict:withheld['native_surface_or_shape_differs']+=1;continue
            tag=NamedTag(CompoundTag({'name':StringTag(e['after']),'states':CompoundTag({k:IntTag(v)for k,v in e['states'].items()}),'version':IntTag(version)}))
            if old==tag.compound:continue
            signature=(e['after'],tuple(sorted(e['states'].items())))
            if signature not in target_indices:
                target_indices[signature]=len(palette);palette.append(tag)
            values[pos]=target_indices[signature];expected.add(pos);accepted.append(e)
        if not expected:continue
        encoded=raw[:3]+codec._save_palette_subchunk(values,palette);actual,pp,remainder=codec._load_palette_blocks(encoded[3:])
        if remainder or not np.array_equal(actual,values)or set(map(tuple,np.argwhere(actual!=before)))!=expected:raise ValueError('Unrequested native changes')
        changes[key]=encoded
    db=leveldb.LevelDB(str(work/'db'),create_if_missing=False)
    try:
        for key,value in changes.items():db.put(key,value)
        db.compact()
    finally:db.close()
    final=snapshot(work)
    if set(final)!=set(original)or any(final[k]!=changes.get(k,v)for k,v in original.items()):raise ValueError('Unrelated native record changed')
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6)as z:
        for f in sorted(work.rglob('*')):
            if f.is_file()and not f.name.endswith('.lock'):z.write(f,f.relative_to(work))
    check=work.with_name(work.name+'-check');extract_archive(output,check)
    if snapshot(check)!=final:raise ValueError('Archive roundtrip differs')
    verified_cache={}
    for e in accepted:
        x,y,z=e['xyz'];key=struct.pack('<ii',x//16,z//16)+b'\x2f'+struct.pack('b',y//16);
        if key not in verified_cache:verified_cache[key]=codec._load_palette_blocks(final[key][3:])[:2]
        values,palette=verified_cache[key];entry=palette[int(values[x%16,y%16,z%16])].compound
        assert entry['name'].py_str==e['after']
        assert {k:v.py_int for k,v in entry['states'].items()}==e['states']
    assert sha(baseline)==identity
    report=dict(p,edits=accepted,changed_blocks=len(accepted),placed_counts=dict(Counter(e['after']for e in accepted)),withheld=dict(withheld),native_checks=len(accepted),geometry_unchanged=True,all_other_native_records_unchanged=True,heightmaps_unchanged=True,output_sha256=sha(output),output_bytes=output.stat().st_size,minecraft_client_tested=False)
    output.with_suffix('.json').write_text(json.dumps(report,indent=2));print('Verified texture edits',len(accepted),'blocks',report['placed_counts'])
