"""Surveyed-footprint, class-6-supported building shell preview; no invented openings."""
import json,zipfile,struct
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.bedrock_patch import extract_archive,snapshot


def roof_piece(height):
    if not np.isfinite(height)or not -63<=height<=319:raise ValueError('Bounded roof height required')
    top=round(float(height)*2)/2
    return (int(np.floor(top)),'white_wool_slab')if top%1 else(int(top)-1,'white_wool')

def supported_roof_gaps(xz,heights,valid):
    """One-hop local plane interpolation; never use generated cells as anchors."""
    from scipy.spatial import cKDTree
    coords=np.asarray(xz,dtype=float);values=np.asarray(heights,dtype=float).copy();known=np.asarray(valid,dtype=bool);filled=np.zeros(len(values),bool)
    if known.sum()<3:return values,filled
    tree=cKDTree(coords[known]);points=coords[known];levels=values[known]
    for i in np.flatnonzero(~known):
        neighbours=tree.query_ball_point(coords[i],2.5)
        if len(neighbours)<3:continue
        near=points[neighbours]-coords[i];z=levels[neighbours]
        if np.linalg.matrix_rank(near-near.mean(axis=0))<2 or np.ptp(z)>2:continue
        design=np.column_stack([near,np.ones(len(near))]);fit=np.linalg.lstsq(design,z,rcond=None)[0]
        if np.linalg.norm(fit[:2])>1 or np.max(np.abs(design@fit-z))>.35:continue
        # Only interpolate inside the supporting triangle/hull, never extrapolate an edge.
        from scipy.spatial import Delaunay
        if Delaunay(near).find_simplex([[0,0]])[0]<0:continue
        values[i]=fit[2];filled[i]=True
    return values,filled


def complete_local_roof(xz,heights,valid):
    """Bounded same-roof fit with original support; limited edge extrapolation."""
    from scipy.spatial import cKDTree
    xy=np.asarray(xz,float);roof=np.asarray(heights,float).copy();known=np.asarray(valid,bool);filled=np.zeros(len(roof),bool)
    if known.sum()<6:return roof,filled
    support=xy[known];levels=roof[known];tree=cKDTree(support)
    for i in np.flatnonzero(~known):
        distance,index=tree.query(xy[i],k=min(32,len(support)),distance_upper_bound=5.)
        ok=np.isfinite(distance);distance=np.atleast_1d(distance)[ok];index=np.atleast_1d(index)[ok]
        if len(index)<6 or distance.min()>2.:continue
        near=support[index]-xy[i];z=levels[index]
        if np.linalg.matrix_rank(near-near.mean(0))<2 or np.ptp(z)>5:continue
        design=np.column_stack([near,np.ones(len(near))]);fit=np.linalg.lstsq(design,z,rcond=None)[0];residual=np.abs(design@fit-z)
        if np.linalg.norm(fit[:2])>1.25 or np.quantile(residual,.9)>.4 or residual.max()>.75:continue
        # Edge extension stays inside the OS footprint, within2m of measured support.
        roof[i]=fit[2];filled[i]=True
    return roof,filled


def prepare(cache,packed,anchors,dtm,dsm,osm,output):
    import rasterio
    from rasterio.features import rasterize
    from affine import Affine
    from scipy.ndimage import binary_erosion
    from scipy.spatial import cKDTree
    from shapely.geometry import shape
    from shapely.ops import transform
    from pyproj import Transformer
    meta=json.loads((packed/'sources.json').read_text());tf=Affine(*meta['grid_transform']);h,w=meta['shape'];offset=meta['vertical_offset_m'];a=np.load(anchors)['centroids'];tree=cKDTree(a[:,[0,2]])
    with rasterio.open(dtm)as f:terrain=f.read(1,masked=True).filled(np.nan)-offset
    if (packed/'sources.npz').exists():ground_voxel_y=np.load(packed/'sources.npz')['dtm_y']
    else:
        from voxel_mapper.raw_preview import height_indices
        ground_voxel_y=height_indices(terrain+offset,offset)
    with rasterio.open(dsm)as f:
        if f.transform!=tf or f.shape!=(h,w):raise ValueError('DSM grid differs')
        surface=f.read(1,masked=True).filled(np.nan)-offset
    from voxel_mapper.heritage_scope import protected_building_shapes
    project=Transformer.from_crs(4326,27700,always_xy=True).transform
    ruins=[g for _,g in protected_building_shapes(json.loads(osm.read_text())['features'],project)]
    features=json.loads((cache/'Topography_TopographicArea.geojson').read_text())['features'];voxels={};rows=[]
    for f in features:
        p=f['properties']
        if 'Building'not in str(p.get('DescriptiveGroup')):continue
        g=shape(f['geometry']);row={'TOID':p['TOID'],'version_date':p.get('VersionDate')}
        if not g.is_valid or 'Archway'in str(p.get('DescriptiveTerm'))or any(g.intersects(r)for r in ruins):row['status']='protected_heritage_archway_or_invalid';rows.append(row);continue
        mask=rasterize([(f['geometry'],1)],out_shape=(h,w),transform=tf,dtype='uint8').astype(bool);zz,xx=np.where(mask)
        if not len(xx):continue
        distance,index=tree.query(np.column_stack([xx+.5,zz+.5]));roof=surface[zz,xx];ground=terrain[zz,xx]
        valid=np.isfinite(roof)&np.isfinite(ground)&(roof-ground>=2)&(roof-ground<=35)&(distance<=2)&(np.abs(a[index,1]-roof)<=2)
        bha=p.get('AbsH2');maximum=p.get('AbsHMax');base=p.get('AbsHMin')
        row['OS_height_attributes']={k:p.get(k)for k in ('AbsHMin','AbsH2','AbsHMax','RelH2','RelHMax','BHAConf','BHAProcessDate')}
        provider_supported=np.zeros(len(xx),bool)
        if all(isinstance(v,(int,float))and np.isfinite(v)for v in (bha,maximum,base))and base<bha<=maximum and maximum-base<=40:
            provider_supported=np.isfinite(roof)&np.isfinite(ground)&(roof>=bha-offset-1)&(roof<=maximum-offset+1)&(roof-ground>=2)&(roof-ground<=35)
            valid|=provider_supported
        row['OS_height_constrained_roof_cells']=int(provider_supported.sum())
        row['cells']=len(xx);row['supported_cells']=int(valid.sum())
        if valid.mean()<.7:row['status']='insufficient_roof_support';rows.append(row);continue
        original_valid=valid.copy()
        roof,filled=supported_roof_gaps(np.column_stack([xx,zz]),roof,valid)
        extended,extra=complete_local_roof(np.column_stack([xx,zz]),surface[zz,xx],original_valid)
        filled&=np.isfinite(ground)&(roof-ground>=2)&(roof-ground<=35)
        extra&=~filled&np.isfinite(ground)&(extended-ground>=2)&(extended-ground<=35)
        roof[extra]=extended[extra];filled|=extra
        valid=valid|filled
        # Complete only enclosed holes of one consistent roof surface. This cannot
        # close courtyard holes or extend a roof across an exterior boundary.
        from voxel_mapper.feature_continuity import bounded_roof_holes
        x0,x1=int(xx.min()),int(xx.max())+1;z0,z1=int(zz.min()),int(zz.max())+1
        local_mask=mask[z0:z1,x0:x1];local_support=np.zeros(local_mask.shape,bool);local_heights=np.full(local_mask.shape,np.nan)
        local_support[zz[valid]-z0,xx[valid]-x0]=True;local_heights[zz[valid]-z0,xx[valid]-x0]=roof[valid]
        enclosed=bounded_roof_holes(local_mask,local_support,local_heights)
        for i in np.flatnonzero(~valid):
            level=enclosed.get((int(xx[i])-x0,int(zz[i])-z0))
            if level is not None and np.isfinite(ground[i]) and 2<=level-ground[i]<=35:roof[i]=level;valid[i]=True;filled[i]=True
        row['locally_interpolated_roof_cells']=int(filled.sum())
        boundary=mask&~binary_erosion(mask);placed=Counter()
        roof_levels={(int(x),int(z)):roof_piece(r)[0]for x,z,r,ok in zip(xx,zz,roof,valid)if ok}
        # Seal vertical seams beneath adjacent roof samples at different heights.
        for (x,z),ry in roof_levels.items():
            if boundary[z,x]:continue
            lower=[roof_levels[n]for n in [(x-1,z),(x+1,z),(x,z-1),(x,z+1)]if n in roof_levels]
            if lower and ry-min(lower)<=12:
                for y in range(min(lower),ry):voxels[(x,y,z)]={'block':'white_wool','TOID':p['TOID'],'basis':'vertical_connection_beneath_adjacent_measured_roof_cells'};placed['roof_seam']+=1
        for x,z,r,b,ok in zip(xx,zz,roof,ground,valid):
            if not ok:continue
            ry,name=roof_piece(r)
            voxels[(int(x),ry,int(z))]={'block':name,'TOID':p['TOID'],'basis':'local_interpolated_roof_or_DSM_class6_consistent_roof'};placed['roof']+=1
        wallmask=rasterize([(g.boundary,1)],out_shape=(h,w),transform=tf,all_touched=True,dtype='uint8').astype(bool)
        roof_tree=cKDTree(np.column_stack([xx[valid],zz[valid]]));valid_roof=roof[valid]
        missing_wall_columns=0;wall_columns=0;wall_uses_eaves=0
        for wz,wx in zip(*np.where(wallmask)):
            distance,index=roof_tree.query([wx,wz]);ground_level=terrain[wz,wx]
            if not np.isfinite(ground_level):continue
            target=roof_levels.get((int(wx),int(wz)))
            basis='continuous_facade_under_supported_roof'
            if target is None:
                if isinstance(bha,(int,float))and np.isfinite(bha)and 2<=bha-offset-ground_level<=35:
                    target=int(np.floor(bha-offset));basis='OS_eaves_height_facade_inference';wall_uses_eaves+=1
                elif distance<=2.:target=roof_piece(valid_roof[index])[0];basis='nearby_supported_roof_facade_inference'
                else:missing_wall_columns+=1;continue
            wall_columns+=1
            for y in range(int(ground_voxel_y[wz,wx])+1,target):
                if (int(wx),y,int(wz))not in voxels:voxels[(int(wx),y,int(wz))]={'block':'gray_wool','TOID':p['TOID'],'basis':basis};placed['wall']+=1
        row.update(wall_columns=wall_columns,unresolved_wall_columns=missing_wall_columns,OS_eaves_wall_columns=wall_uses_eaves)
        row.update(status='supported_shell_candidate',counts=dict(placed));rows.append(row)
    output.write_text(json.dumps({'voxels':[dict(x=x,y=y,z=z,**e)for (x,y,z),e in sorted(voxels.items())],'features':rows,'source_hashes':{k:sha(v)for k,v in [('areas',cache/'Topography_TopographicArea.geojson'),('anchors',anchors),('dtm',dtm),('dsm',dsm),('osm',osm)]},'offset_m':offset,'target_game':'Bedrock 26.50','limitations':['Roof samples require class-6 proximity and DSM agreement; sources share LiDAR lineage.','Vertical facade shells are inferred, not surveyed architectural detail or interior geometry.','Courtyard polygon holes retained. Ruin proximity and archways withheld.','Unsupported roof cells remain unknown; no fabricated complete roof over missing evidence.','White wool slabs are native 26.50 blocks, patched after older codec export.']},indent=2));print(Counter(r['status']for r in rows),'voxels',len(voxels))

def export(plan,baseline,output,work):
    import amulet,leveldb
    from amulet.api.block import Block
    from amulet_nbt import StringTag,NamedTag,CompoundTag,IntTag
    from amulet.level.formats.leveldb_world.interface.chunk.base_leveldb_interface import BaseLevelDBInterface
    from voxel_mapper.raw_preview import finalize_display_heightmap
    if output.exists()or work.exists():raise ValueError('Fresh derivative paths required')
    p=json.loads(plan.read_text());identity=sha(baseline);extract_archive(baseline,work);w=amulet.load_level(str(work));edits=[];slabs=[];affected=set();withheld=Counter();candidates=p['voxels']
    # All 26.50 slab placeholders are confined to these exact new positions.
    try:
        for e in candidates:
            x,y,z=e['x']+2304,e['y'],e['z'];old,_=w.get_version_block(x,y,z,'minecraft:overworld',('bedrock',(1,21,120)))
            if old.namespaced_name not in ('minecraft:air','minecraft:white_wool'):withheld[old.namespaced_name]+=1;continue
            props={};name=e['block']
            if name=='white_wool_slab':name='smooth_quartz_slab';props={'minecraft:vertical_half':StringTag('bottom')};slabs.append([x,y,z])
            w.set_version_block(x,y,z,'minecraft:overworld',('bedrock',(1,21,120)),Block('minecraft',name,props));edits.append(dict(e,world_xyz=[x,y,z],previous=old.namespaced_name));affected.add((x//16,z//16))
        for cx,cz in affected:
            c=w.get_chunk(cx,cz,'minecraft:overworld');finalize_display_heightmap(c);c.changed=True
        w.save()
    finally:w.close()
    # Use the existing native palette codec to preserve new blocks unknown to the old translator.
    codec=BaseLevelDBInterface();groups=defaultdict(list)
    for x,y,z in slabs:groups[struct.pack('<ii',x//16,z//16)+b'\x2f'+struct.pack('b',y//16)].append((x%16,y%16,z%16))
    db=leveldb.LevelDB(str(work/'db'),create_if_missing=False)
    try:
        for key,positions in groups.items():
            raw=db.get(key)
            if raw[0]!=9 or raw[1]!=1:raise ValueError('Expected single-storage v9 subchunk')
            values,palette,tail=codec._load_palette_blocks(raw[3:])
            if tail:raise ValueError('Unexpected native remainder')
            version=palette[0].compound['version'].py_int
            tag=NamedTag(CompoundTag({'name':StringTag('minecraft:white_wool_slab'),'states':CompoundTag({'minecraft:vertical_half':StringTag('bottom')}),'version':IntTag(version)}));index=len(palette);palette=list(palette)+[tag]
            for pos in positions:
                if palette[int(values[pos])].compound['name'].py_str!='minecraft:smooth_quartz_slab':raise ValueError('Placeholder differs')
                values[pos]=index
            db.put(key,raw[:3]+codec._save_palette_subchunk(values,palette))
    finally:db.close()
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6)as archive:
        for f in sorted(work.rglob('*')):
            if f.is_file()and not f.name.endswith('.lock'):archive.write(f,f.relative_to(work))
    check=work.with_name(work.name+'-check');extract_archive(output,check);records=snapshot(check);decoded={}
    for e in edits:
        x,y,z=e['world_xyz'];key=struct.pack('<ii',x//16,z//16)+b'\x2f'+struct.pack('b',y//16)
        if key not in decoded:decoded[key]=codec._load_palette_blocks(records[key][3:])[:2]
        values,palette=decoded[key];b=palette[int(values[x%16,y%16,z%16])].compound
        if b['name'].py_str!='minecraft:'+e['block']:raise ValueError('Native exported material differs')
        if e['block'].endswith('_slab')and b['states']['minecraft:vertical_half'].py_str!='bottom':raise ValueError('Slab half differs')
    assert sha(baseline)==identity
    report=dict(p,voxels=edits,placed_counts=dict(Counter(e['block']for e in edits)),native_checks=len(edits),withheld=dict(withheld),baseline_preserved=True,output_sha256=sha(output),minecraft_client_tested=False)
    output.with_suffix('.json').write_text(json.dumps(report,indent=2));print(report['placed_counts'],'verified',len(edits),'withheld',dict(withheld))
