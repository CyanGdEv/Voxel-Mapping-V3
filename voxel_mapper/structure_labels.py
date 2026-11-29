"""Exact user-marker supervision, separate from noisy LiDAR source classes.

Marker colours describe semantics, not construction materials. A marker placed
into air is retained as a human geometry annotation, not a measured return.
"""
import hashlib
import json
from pathlib import Path,PurePosixPath
import struct
import tempfile
import zipfile

from .bedrock_patch import extract_archive,snapshot


SCHEMA='reviewed-structure-voxels-v1'
CLASSES={1:'ride_support',2:'ride_track',3:'vegetation',4:'building',5:'queue_line',255:'ignore_unreviewed'}


def file_sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def normalise_world_archive(source,output):
    """Strip one observed world wrapper; preserve world-member bytes exactly."""
    if output.exists():raise ValueError('Fresh normalized archive required')
    with zipfile.ZipFile(source) as src:
        members=src.infolist();names=[m.filename for m in members]
        if len(names)!=len(set(names)) or len(names)>10000 or sum(m.file_size for m in members)>512*1024**2:
            raise ValueError('Bounded duplicate-free world ZIP required')
        for m in members:
            p=PurePosixPath(m.filename)
            if p.is_absolute() or '..' in p.parts or '\\' in m.filename or (m.external_attr>>16)&0o170000==0o120000:
                raise ValueError('Unsafe world archive member')
        roots=[PurePosixPath(n).parent for n in names if PurePosixPath(n).name=='level.dat' and not n.startswith('__MACOSX/')]
        if len(roots)!=1:raise ValueError('Exactly one native world required')
        root=roots[0];selected=[]
        for m in members:
            p=PurePosixPath(m.filename)
            if m.is_dir() or not p.is_relative_to(root) or m.filename.startswith('__MACOSX/'):continue
            relative=p.relative_to(root).as_posix()
            selected.append((m,relative))
        relative_names={n for _,n in selected}
        if not {'level.dat','levelname.txt'}<=relative_names or not any(n.startswith('db/') for n in relative_names):
            raise ValueError('Native world assets missing')
        output.parent.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED) as dst:
            for m,n in selected:dst.writestr(n,src.read(m))
    return {'source_archive_sha256':file_sha(source),'normalized_archive_sha256':file_sha(output),
            'world_root':str(root),'world_members_preserved':len(selected),'ignored_wrapper_members':len(members)-len(selected)}


def marker_colour(name,states):
    """Only full wool blocks; unused palette entries/slabs are not markings."""
    colours=('white','light_gray','brown','orange')
    for c in colours:
        if name=='minecraft:'+c+'_wool':return c
    if name=='minecraft:wool' and states.get('color') in colours:return states['color']
    return None


def marker_annotation(marker,confirmed,*,source_sha256,baseline_sha256,offset_xz,shape,grid,source_occupied):
    """Accept only explicit colour meanings at changed registered source voxels."""
    x,y,z=marker['xyz'];sx,sz=x-offset_xz[0],z-offset_xz[1];h,w=shape
    inside=0<=sx<w and 0<=sz<h
    colour=marker['marker_colour'];semantic=confirmed.get(colour)
    if semantic is not None and (semantic not in CLASSES.values() or semantic=='ignore_unreviewed'):raise ValueError('Unknown structural semantic target')
    changed=marker['before_block']!=marker['marker_block'] or marker.get('before_states',{})!=marker.get('marker_states',{})
    eligible=inside and changed and source_occupied and semantic is not None
    target=next((k for k,v in CLASSES.items() if v==semantic),255) if eligible else 255
    role='outside_source_view' if not inside else 'observed_voxel_relabel' if source_occupied else 'human_added_geometry' if marker['before_block']=='minecraft:air' else 'nonreturn_surface_annotation'
    return {**marker,'schema':SCHEMA,'source_archive_sha256':source_sha256,'baseline_archive_sha256':baseline_sha256,
            'source_grid_voxel':[sx,y,sz] if inside else None,
            'source_cell_centre_bng':[grid[0]*(sx+.5)+grid[1]*(sz+.5)+grid[2],grid[3]*(sx+.5)+grid[4]*(sz+.5)+grid[5]] if inside else None,
            'semantic_label':semantic,'marker_meaning_confirmed':semantic is not None,'changed_from_baseline':changed,
            'annotation_role':role,
            'geometry_evidence':'observed_return' if source_occupied else 'unmeasured_annotation',
            'training_eligible':eligible,'training_target':target,'accepted_for_block_edits':False,
            'status':'reviewed_semantic_label' if eligible else 'outside_registered_source_view' if not inside else 'unconfirmed_marker_meaning' if semantic is None else 'unmeasured_geometry_annotation' if not source_occupied else 'preexisting_marker_not_a_new_annotation'}


def extract_markers(marked_archive,baseline_archive,raw_packed,output,*,confirmed,offset_xz=(2304,0),minimum_matching_fraction=.99):
    """Read native palettes, establish unchanged reference, and preserve all marks.

    The source archive remains immutable. Reads/LevelDB recovery occur only on
    disposable copies. Neither this function nor its output accepts block edits.
    """
    import numpy as np
    from amulet.level.formats.leveldb_world.interface.chunk.base_leveldb_interface import BaseLevelDBInterface
    if output.exists():raise ValueError('Fresh marker output required')
    if not .99<=minimum_matching_fraction<=1:raise ValueError('At least 99% unchanged source subchunks required')
    for c,label in confirmed.items():
        if c not in ('white','light_gray','brown','orange') or label not in CLASSES.values() or label=='ignore_unreviewed':raise ValueError('Explicit supported marker meanings required')
    meta=json.loads((raw_packed/'sources.json').read_text())
    if meta.get('model_inference') is not False or file_sha(raw_packed/'sources.npz')!=meta['payload_sha256']:raise ValueError('Original raw evidence identity required')
    with np.load(raw_packed/'sources.npz',allow_pickle=False) as a:
        h,w=meta['shape']
        if len(offset_xz)!=2 or any(type(v) is not int or v%16 for v in offset_xz) or h<=0 or w<=0 or h%16 or w%16 or h*w>4_000_000:raise ValueError('Aligned bounded source-view coordinates required')
        cid=a['point_chunk'].astype(np.int64);px=cid%(w//16)*16+a['point_x'];pz=cid//(w//16)*16+a['point_z'];py=a['point_y']
        source_keys=np.sort((pz*w+px)*384+py+64)
    source_hash=file_sha(marked_archive);baseline_hash=file_sha(baseline_archive)
    output.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix='marker-world-read-') as td:
        temp=Path(td);normalised=temp/'normalized.mcworld';normalisation=normalise_world_archive(marked_archive,normalised)
        extract_archive(normalised,temp/'marked');extract_archive(baseline_archive,temp/'baseline')
        before=snapshot(temp/'baseline');after=snapshot(temp/'marked')
        x0,z0=offset_xz
        source_subchunks=[k for k in before if len(k)==10 and k[8]==47 and x0//16<=struct.unpack('<ii',k[:8])[0]<(x0+w)//16 and z0//16<=struct.unpack('<ii',k[:8])[1]<(z0+h)//16]
        matched=sum(after.get(k)==before[k] for k in source_subchunks)
        if not source_subchunks or matched/len(source_subchunks)<minimum_matching_fraction:raise ValueError('Source world identity/registration not established')
        codec=BaseLevelDBInterface.__new__(BaseLevelDBInterface);cache={};annotations=[];independent=[]
        def decode(key,raw):
            if raw is None:return None
            if len(raw)<4 or raw[:2]!=b'\x09\x01' or raw[2:3]!=key[9:10] or raw[3]&1:raise ValueError('Unsupported marker subchunk storage')
            values,palette,rest=codec._load_palette_blocks(raw[3:])
            if rest or values.min()<0 or values.max()>=len(palette):raise ValueError('Invalid marker palette/storage')
            return values,palette
        for key,raw in sorted(after.items()):
            if len(key)!=10 or key[8]!=47 or b'wool' not in raw:continue
            values,palette=decode(key,raw);cx,cz=struct.unpack('<ii',key[:8]);cy=struct.unpack('b',key[9:10])[0]
            for i,tag in enumerate(palette):
                name=tag.compound['name'].py_str;state_tags=tag.compound.get_compound('states').py_dict
                states={k:(v.py_str if hasattr(v,'py_str') else v.py_data) for k,v in state_tags.items()}
                colour=marker_colour(name,states)
                if colour is None:continue
                for lx,ly,lz in np.argwhere(values==i):
                    xyz=[cx*16+int(lx),cy*16+int(ly),cz*16+int(lz)]
                    if key not in cache:cache[key]=decode(key,before.get(key))
                    old=cache[key];old_tag=None if old is None else old[1][int(old[0][lx,ly,lz])].compound
                    old_name='minecraft:air' if old_tag is None else old_tag['name'].py_str
                    old_states={} if old_tag is None else {k:(v.py_str if hasattr(v,'py_str') else v.py_data) for k,v in old_tag.get_compound('states').py_dict.items()}
                    sx,sz=xyz[0]-x0,xyz[2]-z0;known=False
                    if 0<=sx<w and 0<=sz<h:
                        point_key=(sz*w+sx)*384+xyz[1]+64;pos=np.searchsorted(source_keys,point_key);known=pos<len(source_keys) and source_keys[pos]==point_key
                    marker={'xyz':xyz,'marker_block':name,'marker_colour':colour,'before_block':old_name,'before_states':old_states,'marker_states':states}
                    annotation=marker_annotation(marker,confirmed,source_sha256=source_hash,baseline_sha256=baseline_hash,offset_xz=offset_xz,shape=(h,w),grid=meta['grid_transform'],source_occupied=bool(known))
                    annotations.append(annotation);independent.append((xyz,name,colour))
        # A different native reader verifies every occupied marker block.
        import amulet
        world=amulet.load_level(str(temp/'marked'))
        try:
            for xyz,name,colour in independent:
                b,_=world.get_version_block(*xyz,'minecraft:overworld',('bedrock',(1,21,120)))
                properties={k:(v.py_str if hasattr(v,'py_str') else v.py_data) for k,v in getattr(b,'properties',{}).items()}
                if marker_colour(b.namespaced_name,properties)!=colour:raise ValueError('Independent marker block decode disagrees')
        finally:world.close()
    if source_hash!=file_sha(marked_archive):raise ValueError('Source archive changed during extraction')
    import collections
    report={'schema':SCHEMA,'marked_archive_sha256':source_hash,'baseline_archive_sha256':baseline_hash,'raw_payload_sha256':meta['payload_sha256'],
            'normalisation':normalisation,'raw_subchunks_compared':len(source_subchunks),'raw_subchunks_identical':matched,'unchanged_fraction':matched/len(source_subchunks),
            'markers':len(annotations),'marker_colours':dict(collections.Counter(a['marker_colour'] for a in annotations)),
            'training_labels':dict(collections.Counter(a['semantic_label'] for a in annotations if a['training_eligible'])),
            'source_return_relabels':sum(a['annotation_role']=='observed_voxel_relabel' for a in annotations),
            'human_added_geometry_marks':sum(a['annotation_role']=='human_added_geometry' for a in annotations),
            'nonreturn_surface_marks':sum(a['annotation_role']=='nonreturn_surface_annotation' for a in annotations),
            'unconfirmed_markers':sum(not a['marker_meaning_confirmed'] for a in annotations),'independently_decoded_marker_checks':len(independent),
            'classes':CLASSES,'confirmed_meanings':confirmed,'source_view_offset_xz':list(offset_xz),
            'source_frame':{'horizontal_crs':meta.get('crs'),'grid_transform':meta.get('grid_transform'),'vertical_offset_m':meta.get('vertical_offset_m'),
                            'measured_centroid_axes':'X east from source origin; Y observed ODN minus vertical offset; Z south from source origin'},
            'model_trained':False,'production_blocks_changed':0,
            'policy':'Exact changed observed voxel semantics only. User-added geometry is retained separately, unknown colours stay ignored, markers do not specify construction materials or neighbouring labels.'}
    (output/'annotations.jsonl').write_text(''.join(json.dumps(a)+'\n' for a in annotations))
    (output/'report.json').write_text(json.dumps(report,indent=2)+'\n');return report


def pack_marker_supervision(annotations,areas,output,*,source_shape,source_frame=None):
    """Join exact reviewed targets to measured 3-D descriptors, not RGB labels.

    Overlapping area copies never create independent examples. Conflicting
    target semantics are withheld. A single marker campaign stays one group.
    """
    import collections
    import numpy as np
    if output.exists():raise ValueError('Fresh supervision ZIP required')
    rows=[json.loads(s) for s in annotations.read_text().splitlines() if s.strip()]
    if len(rows)>100000 or not 1<=len(areas)<=8:raise ValueError('Supervision budget exceeded')
    h,w=source_shape;targets={};conflicts=set();campaigns=set()
    if any(type(v) is not int or v<=0 for v in source_shape) or h*w>4_000_000:raise ValueError('Bounded native source shape required')
    for row in rows:
        if not row.get('training_eligible'):continue
        xyz=row['source_grid_voxel'];label=row['training_target']
        if row.get('schema')!=SCHEMA or row.get('geometry_evidence')!='observed_return' or row.get('marker_meaning_confirmed') is not True or row.get('changed_from_baseline') is not True or len(xyz)!=3 or any(type(v) is not int for v in xyz) or not (0<=xyz[0]<w and 0<=xyz[2]<h and -64<=xyz[1]<320) or label not in CLASSES or label==255 or row.get('semantic_label')!=CLASSES[label]:
            raise ValueError('Reviewed exact structural target required')
        campaigns.add(row['source_archive_sha256'])
        key=(xyz[2]*w+xyz[0])*384+xyz[1]+64
        if key in targets and targets[key]['training_target']!=label:conflicts.add(key)
        targets.setdefault(key,row)
    for key in conflicts:targets.pop(key,None)
    if len(campaigns)>1:raise ValueError('Separate campaigns before assigning geographic groups')
    wanted=np.array(sorted(targets),np.int64);found={};overlap=0
    feature_names=['linearity','planarity','scattering','roughness_m','return_count','vegetation_return_fraction','building_return_fraction']
    for area in areas:
        with np.load(area['path'],allow_pickle=False) as src:
            v=src['voxels'];n=len(v)
            if v.shape!=(n,3) or n>1_000_000 or not np.issubdtype(v.dtype,np.integer):raise ValueError('Bounded integer descriptor voxels required')
            ox,oz=area['origin_xz'];gx,gz=v[:,0].astype(np.int64)+ox,v[:,2].astype(np.int64)+oz
            if np.any(gx<0) or np.any(gx>=w) or np.any(gz<0) or np.any(gz>=h) or np.any(v[:,1]<-64) or np.any(v[:,1]>=320):raise ValueError('Descriptor outside native source grid')
            keys=(gz*w+gx)*384+v[:,1]+64;order=np.argsort(keys);keys=keys[order]
            if len(np.unique(keys))!=n:raise ValueError('Duplicate descriptor voxel')
            pos=np.searchsorted(keys,wanted);good=pos<n
            good[good]&=keys[pos[good]]==wanted[good]
            indices=order[pos[good]];query=wanted[good]
            # Load each compressed array once, not once per labelled point.
            centres=src['measured_centroids'][indices].copy();centres[:,0]+=ox;centres[:,2]+=oz
            total=src['source_return_counts'][indices]
            if np.any(total<=0):raise ValueError('Measured return support required')
            values=np.column_stack([src['linearity'][indices],src['planarity'][indices],src['scattering'][indices],src['roughness'][indices],total,src['source_vegetation_counts'][indices]/total,src['source_building_counts'][indices]/total]).astype(np.float32)
            for j,key in enumerate(query):
                if int(key) in found:overlap+=1;continue
                found[int(key)]=(values[j],centres[j])
    selected=sorted(found)
    if not selected:raise ValueError('No measured descriptor matches for reviewed targets')
    labels=np.array([targets[k]['training_target'] for k in selected],np.uint8)
    features=np.array([found[k][0] for k in selected],np.float32);centres=np.array([found[k][1] for k in selected],np.float64)
    voxel=np.array([targets[k]['source_grid_voxel'] for k in selected],np.int32)
    hashes={targets[k]['source_archive_sha256'] for k in selected}
    if len(hashes)!=1:raise ValueError('Separate campaigns before assigning geographic groups')
    manifest={'schema':'reviewed-structure-supervision-v1','annotations_sha256':file_sha(annotations),'classes':CLASSES,'features':feature_names,
              'source_shape_hw':list(source_shape),'source_frame':source_frame or {'status':'source-grid coordinates only; physical frame must be read from matching raw payload'},
              'samples':len(selected),'class_counts':dict(collections.Counter(CLASSES[int(c)] for c in labels)),
              'group_id':'user_marker_campaign_'+next(iter(hashes)),'overlapping_area_copies_merged':overlap,
              'conflicting_targets_withheld':len(conflicts),'unmatched_reviewed_targets':len(wanted)-len(selected),
              'normalisation':'None; native physical descriptors and explicit validity; no validation statistics fitted',
              'policy':'All examples belong to one marker campaign/object-area group. No random-point train/validation split or automatic negative labels. Semantic targets are not material or block-placement instructions.',
              'area_sources':[{'path':str(a['path']),'sha256':file_sha(a['path']),'origin_xz':list(a['origin_xz'])} for a in areas],'model_trained':False}
    import io
    buffer=io.BytesIO();np.savez_compressed(buffer,source_grid_voxels=voxel,measured_xyz_source_grid=centres,features=features,valid=np.isfinite(features),labels=labels)
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('manifest.json',json.dumps(manifest,indent=2));z.writestr('supervision.npz',buffer.getvalue())
    return {**manifest,'output_sha256':file_sha(output),'output_bytes':output.stat().st_size}


def nearby_review_candidates(xyz,seed_xyz,seed_labels,already_reviewed,*,radius=2):
    """One-hop review retrieval from measured seeds; never propagate labels."""
    import numpy as np
    from scipy.spatial import cKDTree
    q,s=np.asarray(xyz,dtype=np.float64),np.asarray(seed_xyz,dtype=np.float64)
    labels=np.asarray(seed_labels);known=np.asarray(already_reviewed,dtype=bool)
    if q.ndim!=2 or q.shape[1]!=3 or s.ndim!=2 or s.shape[1]!=3 or len(q)>1_000_000 or not 1<=len(s)<=100000 or not np.isfinite(q).all() or not np.isfinite(s).all() or labels.shape!=(len(s),) or known.shape!=(len(q),) or not 0<radius<=3:
        raise ValueError('Bounded finite paired review observations/seeds required')
    if not np.issubdtype(labels.dtype,np.integer) or any(int(v) not in CLASSES or int(v)==255 for v in labels):raise ValueError('Confirmed semantic seeds required')
    distance,index=cKDTree(s).query(q,distance_upper_bound=radius)
    take=np.isfinite(distance)&~known
    return {'indices':np.flatnonzero(take),'nearest_seed_indices':index[take],
            'distance_m':distance[take],'training_target':np.full(int(take.sum()),255,np.uint8)}
