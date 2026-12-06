"""Generated regional-only derivative of Phase 55 prepare and chunk_volume.

Source: tools/generate_surveyed_park.py at pinned Phase 55 identity.
Regenerate only via tools/build_regional_variant.py. Original source untouched.
"""
import json
from pathlib import Path
from collections import Counter
import numpy as np
from tools.generate_surveyed_park import NAMES,ID,RECIPES,PALETTES,apply_surface_palettes,is_bridge_feature,quantized_roof,sha
from .regional_patterns import POLICY,pattern_origin,global_pattern

def prepare(source,output):
    import rasterio
    from rasterio.features import rasterize
    from affine import Affine
    from shapely.geometry import shape,mapping
    from scipy.spatial import cKDTree
    from scipy.ndimage import binary_dilation,maximum_filter
    from voxel_mapper.raw_preview import height_indices
    config=json.loads((source/'config.json').read_text());public_mapping=config.get('geometry_source')=='OSM'
    paths_by_role={role:source/'mapping'/(role+'.geojson') if public_mapping else source/'os'/('Topography_Topographic'+suffix+'.geojson')for role,suffix in [('areas','Area'),('lines','Line'),('points','Point')]}
    report=json.loads((source/('mapping'if public_mapping else'os')/'acquisition-report.json').read_text())
    if public_mapping:
        if not report.get('complete_for_returned_API_extract'):raise ValueError('Incomplete public mapping intake')
    elif not all(r['complete'] for r in report['layers']):raise ValueError('Incomplete OS acquisition')
    with rasterio.open(source/'ea-dtm.tif') as f:
        terrain=f.read(1,masked=True).filled(np.nan);tf=f.transform;h,w=f.shape;crs=f.crs
    with rasterio.open(source/'ea-dsm.tif') as f:
        if f.transform!=tf or f.shape!=(h,w) or f.crs!=crs:raise ValueError('LiDAR grids differ')
        surface=f.read(1,masked=True).filled(np.nan)
    if not np.isfinite(terrain).all() or h%16 or w%16 or h*w>4_000_000:raise ValueError('Complete aligned bounded terrain required')
    origin=pattern_origin(config['bounds_bng'],list(tf)[:6],(h,w),str(crs))
    offset=-32;ground=height_indices(terrain,offset);zz,xx=np.indices((h,w));rng=global_pattern(xx,zz,origin)
    material=np.full((h,w),ID['grass_block'],np.uint8);classes=np.zeros((h,w),np.uint8);woods=np.zeros((h,w),bool);water=woods.copy();paths=woods.copy();buildings=woods.copy()
    roof=np.full((h,w),-32768,np.int16);half=woods.copy();wall=np.full((h,w),-32768,np.int16);seam=wall.copy();boundary=wall.copy();steps=woods.copy();rows=[]
    areas=json.loads(paths_by_role['areas'].read_text())['features'];lines=json.loads(paths_by_role['lines'].read_text())['features']
    points=json.loads(paths_by_role['points'].read_text())['features'] if paths_by_role['points'].exists() else []
    def cells(g,boundary=False):
        l,b,r,t=g.bounds;x0=max(0,int(np.floor(l-tf.c))-1);z0=max(0,int(np.floor(tf.f-t))-1);x1=min(w,int(np.ceil(r-tf.c))+1);z1=min(h,int(np.ceil(tf.f-b))+1)
        if x1<=x0 or z1<=z0:return np.array([],int),np.array([],int)
        mask=rasterize([(mapping(g),1)],out_shape=(z1-z0,x1-x0),transform=tf*Affine.translation(x0,z0),all_touched=boundary,dtype='uint8');z,x=np.where(mask);return z+z0,x+x0
    from voxel_mapper.park_structures import is_water,build as build_structures
    from voxel_mapper.ngd_park import load as load_ngd,structural_features,surface_masks
    ngd_layers,ngd_report=load_ngd(source) if not public_mapping else ({},{'catalogue_status':'not_acquired'})
    ngd_structures,ngd_counts=structural_features(ngd_layers,areas,lines) if ngd_layers else ({'area':[],'line':[],'point':[]},{})
    water_rows=[];road_mask=np.zeros_like(paths);tiger_water_core=np.zeros_like(paths);tiger_water_reclassified=np.zeros_like(paths)
    # Provider polygons take precedence; no centreline widening or image materials.
    for f in areas:
        p=f['properties'];g=shape(f['geometry'])
        if not g.is_valid or g.is_empty:continue
        z,x=cells(g)
        if not len(x):continue
        group=str(p.get('DescriptiveGroup'));term=str(p.get('DescriptiveTerm'));made=p.get('Make');row={'TOID':p['TOID'],'cells':len(x),'class':group,'term':term,'status':'context_only'}
        if is_bridge_feature(p):
            row['status']='bridge_requires_layered_deck_and_approach_solution';rows.append(row);continue
        if 'Building' in group:buildings[z,x]=True;material[z,x]=ID['stone'];row['status']='building_footprint'
        elif is_water(p):
            water[z,x]=True;material[z,x]=ID['water'];classes[z,x]=5;row['status']='water_DTM_surface_no_depth_inference'
        elif 'Path' in group or 'Road Or Track' in group or ('General Surface' in group and made=='Manmade') or ('Roadside' in group and made=='Manmade'):
            code=3 if 'Road Or Track' in group else 4;paths[z,x]=True;classes[z,x]=code;row['status']='OS_class_paving_recipe'
            if code==3:road_mask[z,x]=True
        elif 'Natural Environment' in group:
            woods[z,x]=any(k in term for k in ('Trees','Scrub','Heath'));row['status']='mapped_vegetation_context'
        rows.append(row)
    # Supplement exact mapped open water, including narrow water polygons,
    # while preserving OS paving and other building footprints.
    for f in areas:
        p=f['properties'];geom=shape(f['geometry'])
        if not is_water(p) or not geom.is_valid or geom.is_empty:continue
        z,x=cells(geom,True);use=~buildings[z,x]&~paths[z,x]
        water[z[use],x[use]]=True
        water_rows.append({'id':p['TOID'],'source':'OS','touched_cells':int(len(x)),'accepted_cells':int(use.sum())})
    extra=source/'tiger-water.geojson'
    if extra.exists():
        for f in json.loads(extra.read_text())['features']:
            geom=shape(f['geometry']);cz,cx=cells(geom,False);tiger_water_core[cz,cx]=True
            z,x=cells(geom,True);use=~(paths[z,x]|buildings[z,x]|water[z,x])
            water[z[use],x[use]]=True
            water_rows.append({'id':f['properties']['TOID'],'source':'OSM','touched_cells':int(len(x)),'new_cells':int(use.sum())})
    if extra.exists():
        from voxel_mapper.tiger_channel import channel_conflicts
        tiger_water_reclassified=channel_conflicts(tiger_water_core,paths,road_mask,buildings,water,terrain)
        water[tiger_water_reclassified]=True
    ngd_bridge_mask=np.zeros_like(paths)
    for f in areas+ngd_structures['area']:
        if is_bridge_feature(f['properties']):
            geom=shape(f['geometry'])
            if geom.is_valid and not geom.is_empty:
                bz,bx=cells(geom,True);ngd_bridge_mask[bz,bx]=True
    ngd_path,ngd_water,ngd_water_widths=surface_masks(ngd_layers,cells,paths,buildings,water,ngd_bridge_mask,return_report=True)
    paths|=ngd_path;classes[ngd_path]=4;water|=ngd_water
    mapped_approaches=paths.copy()
    # Polygon precedence is independent of feature order. Natural woodland
    # context must never recolour a mapped hard surface or building/water.
    paths &= ~(buildings | water)
    classes[buildings & ~water]=0
    classes[water]=5
    material[buildings & ~water]=ID['stone'];material[water]=ID['water']
    for code in (3,4):
        total=0
        for name,weight in RECIPES[code]:
            use=(classes==code)&(rng>=total)&(rng<total+weight);material[use]=ID[name];total+=weight
    from voxel_mapper.material_pipeline import resolve as resolve_materials
    material_layers={}
    surface_labels,material_report=resolve_materials(source,areas,ngd_layers,cells,paths,layers=material_layers)
    apply_surface_palettes(material,surface_labels,rng,ID)
    natural_ground=woods & ~paths & ~buildings & ~water
    material[natural_ground & (rng<18)]=ID['dirt_with_roots'];material[natural_ground & (rng>=18)&(rng<35)]=ID['coarse_dirt']
    # Complete opaque roof/wall envelopes from OS BHA and observed DSM. All
    # unsupported portions use explicitly recorded same-feature/eaves proxies.
    building_rows=[]
    for f in areas:
        p=f['properties'];g=shape(f['geometry'])
        if is_bridge_feature(p) or 'Building' not in str(p.get('DescriptiveGroup')) or not g.is_valid or g.is_empty:continue
        z,x=cells(g)
        if not len(x):continue
        if config.get('building_mode')=='markings_2d':
            building_rows.append({'TOID':p['TOID'],'status':'footprint_marking_only','cells':len(x)})
            continue
        eaves=p.get('AbsH2');maximum=p.get('AbsHMax');base=p.get('AbsHMin');valid=np.isfinite(surface[z,x])&(surface[z,x]-terrain[z,x]>=2)&(surface[z,x]-terrain[z,x]<=50)
        bha=all(isinstance(v,(int,float)) and np.isfinite(v) for v in (eaves,maximum,base)) and base<eaves<=maximum
        if bha:valid&=(surface[z,x]>=eaves-1)&(surface[z,x]<=maximum+1)
        levels=surface[z,x].astype(float);proxy=np.zeros(len(x),bool)
        if valid.any():
            distance,index=cKDTree(np.column_stack([x[valid],z[valid]])).query(np.column_stack([x,z]));levels[~valid]=levels[valid][index[~valid]];proxy[~valid]=True
        elif bha:levels[:]=eaves;proxy[:]=True
        else:
            building_rows.append({'TOID':p['TOID'],'status':'no_supported_height','cells':len(x)});continue
        bad=(levels-terrain[z,x]<2)|(levels-terrain[z,x]>65)
        if bad.any():
            relative=float(np.median(levels[~bad]-terrain[z[~bad],x[~bad]])) if (~bad).any() else float(eaves-base) if bha else np.nan
            levels[bad]=terrain[z[bad],x[bad]]+relative;proxy[bad]=True
        valid=np.isfinite(levels)&(levels-terrain[z,x]>=2)&(levels-terrain[z,x]<=65)
        if not valid.all():building_rows.append({'TOID':p['TOID'],'status':'inconsistent_height_withheld','cells':len(x)});continue
        ry,rhalf=quantized_roof(levels-offset);roof[z,x]=ry;half[z,x]=rhalf
        wz,wx=cells(g.boundary,True);_,index=cKDTree(np.column_stack([x,z])).query(np.column_stack([wx,wz]));tops=ry[index];wall[wz,wx]=np.maximum(wall[wz,wx],tops)
        # Seam geometry is per-feature, so a nearby unrelated roof cannot supply height.
        lookup={(int(a),int(b)):int(y) for a,b,y in zip(x,z,ry)}
        for (a,b),y in lookup.items():
            low=min([lookup.get(n,y) for n in ((a-1,b),(a+1,b),(a,b-1),(a,b+1))]);seam[b,a]=max(int(ground[b,a])+1,low)
        building_rows.append({'TOID':p['TOID'],'status':'complete_inferred_envelope','cells':len(x),'OS_height_attributes':{k:p.get(k) for k in ('AbsHMin','AbsH2','AbsHMax','BHAConf','BHAProcessDate')},'height_proxy_cells':int(proxy.sum()),'roof_half_slabs':int(rhalf.sum())})
    for f in lines+areas:
        if 'Step' in str(f['properties'].get('DescriptiveTerm')):
            geom=shape(f['geometry'])
            if geom.is_valid and not geom.is_empty:
                z,x=cells(geom,True);steps[z,x]=True
    structural_layers,structural_report=build_structures(areas+ngd_structures['area'],lines+ngd_structures['line'],cells,ground,terrain,surface,offset,paths,buildings,water,wall,approach_paths=mapped_approaches,points=points+ngd_structures['point'],transform=tf)
    boundary=np.maximum.reduce([structural_layers[k] for k in ("fence_top","rock_top","retaining_top","unknown_boundary_top")])
    # Walkable half-height transition previews on moderate path slopes.
    rise=np.zeros((h,w),bool)
    for dz,dx in [(1,0),(-1,0),(0,1),(0,-1)]:
        adjacent=(np.roll(ground,(dz,dx),(0,1))-ground==1)&np.roll(paths,(dz,dx),(0,1))
        if dz==1:adjacent[0,:]=False
        if dz==-1:adjacent[-1,:]=False
        if dx==1:adjacent[:,0]=False
        if dx==-1:adjacent[:,-1]=False
        rise|=adjacent
    step_slabs=paths&rise&~buildings&~water&(wall==-32768)&(boundary==-32768)&(structural_layers['bridge_y']==-32768)
    # DSM foliage shells follow observed canopy heights, with ground/structures
    # created first. Trunk positions/species are procedural, not surveyed trees.
    from voxel_mapper.canopy_evidence import canopy_extent
    # Do not erode crowns just because a path crosses the mapped woodland.
    # Bridge footprints are excluded before attempting contextual extension.
    canopy_protected=buildings|water|(boundary!=-32768)|(wall!=-32768)
    for f in areas:
        if is_bridge_feature(f['properties']):
            g=shape(f['geometry'])
            if g.is_valid and not g.is_empty:
                bz,bx=cells(g,True);canopy_protected[bz,bx]=True
    canopy_mask,overhang_candidates=canopy_extent(woods,terrain,surface,paths,canopy_protected,max_overhang=4)
    canopy=np.full((h,w),-32768,np.int16);canopy[canopy_mask]=height_indices(surface,offset)[canopy_mask]
    trunks=np.full((h,w),-32768,np.int16);maxima=canopy_mask&(surface==maximum_filter(np.where(canopy_mask,surface,-1000),size=7))&~binary_dilation(paths,iterations=1)&(rng<70);trunks[maxima]=canopy[maxima]-2
    forest_settings=config.get('forest_generation',{'enabled':True})
    if not forest_settings.get('enabled',True):
        canopy[:]=-32768;trunks[:]=-32768
    lowcover=~paths&~buildings&~water&(boundary==-32768)&(rng<5);cover=np.where(lowcover,np.where(woods,ID['fern'],ID['short_grass']),0).astype(np.uint8)
    # Spawn on a mapped path near the park centre, with clear headroom.
    z,x=np.where(paths&~buildings&~water&(wall==-32768)&(canopy==-32768));i=np.argmin((x-850)**2+(z-750)**2);sx,sz=int(x[i]),int(z[i]);spawn=[sx,int(ground[sz,sx])+3,sz]
    arrays={'ground_y':ground,'ground_material':material,'surface_classes':classes,'roof_y':roof,'roof_half':half,'wall_top':wall,'seam_low':seam,'boundary_top':boundary,'step_slabs':step_slabs,'canopy_y':canopy,'trunk_top':trunks,'lowcover':cover}
    from voxel_mapper.transport_detail import resolve as resolve_transport
    transport_protected=buildings|water|(boundary!=-32768)|(structural_layers['bridge_y']!=-32768)|step_slabs|(wall!=-32768)
    paint,transport_report=resolve_transport(source,tf,ground,paths,classes==3,transport_protected,surface_labels,mode=config.get('transport_detail','basic'),ngd=ngd_layers)
    arrays['transport_markings']=paint
    arrays['transport_protected']=transport_protected
    arrays['surface_material_labels']=surface_labels
    arrays.update(material_layers)
    arrays.update(structural_layers)
    from voxel_mapper.bathymetry import load_beds
    bathy_bed,bathy_report=load_beds(source,tf,ground,water,offset,paths|buildings|(boundary!=-32768)|(structural_layers['bridge_y']!=-32768))
    arrays['surveyed_bed_y']=bathy_bed
    arrays['tiger_water_reclassified']=tiger_water_reclassified
    arrays['ngd_path_added']=ngd_path;arrays['ngd_water_added']=ngd_water
    guide_report=None
    if config.get('building_mode')=='markings_2d':
        from voxel_mapper.construction_guides import build as build_guides
        ride_features=list(lines)
        if (source/'ride-guide.geojson').exists():ride_features+=json.loads((source/'ride-guide.geojson').read_text())['features']
        guides,guide_report=build_guides(buildings,ground,ride_features,cells,ID,paths|water|(structural_layers['bridge_y']!=-32768)|(boundary!=-32768),boundary=boundary,bridge=structural_layers['bridge_y'])
        arrays.update(guides)
        # Explicitly ensure no shell or roof-profile blocks are emitted.
        for key in ('roof_y','wall_top','seam_low'):arrays[key][:]=-32768
        arrays['roof_half'][:]=False
        arrays['lowcover'][guides['guide_block']!=0]=0
    style_report=None
    if config.get('building_material_styles',True) and guide_report is None:
        from voxel_mapper.building_styles import build_styles
        styles,style_report=build_styles(areas,building_rows,arrays,cells,ID)
        arrays.update(styles)
    forest_settings=config.get('forest_generation',{'enabled':True});forest_report=None
    vertical_guide=None;vegetation_report=None
    evidence=source/'vegetation-evidence'
    if evidence.exists() and forest_settings.get('enabled',True):
        from voxel_mapper.park_vegetation import load,guide
        profiles,receipt=load(evidence,config['bounds_bng'])
        vertical_guide,vegetation_report=guide(profiles,terrain,surface,canopy_mask,canopy_protected,paths,offset)
        vegetation_report['source_receipt_sha256']=sha(evidence/'report.json')
        vegetation_report['source_payload_sha256']=receipt['payload_sha256']
        vegetation_report['survey']=receipt['survey']
    if forest_settings.get('enabled',True):
        from voxel_mapper.metric_forest import integrate
        protected=np.zeros((h,w),bool)
        for f in areas:
            if is_bridge_feature(f['properties']):
                bz,bx=cells(shape(f['geometry']),True);protected[bz,bx]=True
        forest_report=integrate(arrays,terrain,surface,vertical_offset=offset,block_ids=ID,max_trees=forest_settings.get('max_trees'),seed=forest_settings.get('seed',7310),protected_mask=protected,observed_bottom=vertical_guide,renderer=forest_settings.get("renderer","hybrid"))
    output.mkdir(parents=True,exist_ok=True);np.savez_compressed(output/'park.npz',**arrays)
    metadata={'park':config['park'],'shape':[h,w],'crs':str(crs),'grid_transform':list(tf)[:6],'bounds_bng':config['bounds_bng'],'vertical_offset_m':offset,'native_palette':NAMES,'ground_base_y':int(ground.min())-12,'spawn_xyz':spawn,'payload_sha256':sha(output/'park.npz'),'source_hashes':{str(p):sha(p) for p in [source/'ea-dtm.tif',source/'ea-dsm.tif',*paths_by_role.values()]},'building_features':building_rows,'area_features':rows,'counts':{'terrain_cells':h*w,'path_and_paving_cells':int(paths.sum()),'water_cells':int(water.sum()),'roof_cells':int((roof!=-32768).sum()),'wall_columns':int((wall!=-32768).sum()),'boundary_columns':int((boundary!=-32768).sum()),'canopy_columns':int((arrays['canopy_y']!=-32768).sum()),'procedural_trunks':int((arrays['trunk_top']!=-32768).sum()),'step_slab_cells':int(step_slabs.sum())},'model_inference':False,'geometry_inference':True,'limitations':['Reuses deterministic surveyed reconstruction rules and user palettes, not a newly trained model.','Roof/wall skins and OS class materials are inferred; OS polygons remain authoritative.','EA composite DSM/DTM have differing historical observation dates; recent attractions may be absent.','DSM vegetation shells and procedural trunks are not measured individual-tree reconstructions or raw point-cloud meshes.','OS generic obstructing boundaries are pattern height proxies, not verified fences.','Ponds retain DTM surface and no new depth; no engineered bridge decks or ride geometry fabricated.','Solid support beneath terrain is artificial backing, not measured geology.','Step slabs improve one-metre path rises; steeper jumps are not certified walkable.'],'minecraft_client_tested':False}
    metadata['regional_pattern_policy']=POLICY
    metadata['regional_pattern_origin']=list(origin)
    if guide_report is not None:
        metadata['construction_guides']=guide_report
        metadata['building_mode']='markings_2d'
        metadata['ride_guide_source']=json.loads((source/'ride-guide-receipt.json').read_text()) if (source/'ride-guide-receipt.json').exists() else {'status':'not_acquired'}
        metadata['limitations']=[v for v in metadata['limitations'] if 'Roof/wall skins' not in v]
        metadata['limitations']+=guide_report['limitations']
    metadata['ngd']={'acquisition':ngd_report,'structural_candidates':ngd_counts,'added_path_cells':int(ngd_path.sum()),'added_water_cells':int(ngd_water.sum()),'water_network_widths':ngd_water_widths,'land_and_network_policy':'Provider-published OS NGD Water Link widths only; missing widths remain unknown.'}
    metadata['structures']=structural_report
    metadata['material_evidence']=material_report
    metadata['transport_detail']=transport_report
    metadata['bathymetry']=bathy_report
    if bathy_report['accepted_cells']:
        metadata['ground_base_y']=max(-64,min(metadata['ground_base_y'],int(bathy_bed[bathy_bed!=-32768].min())-12))
        metadata['limitations']=[v for v in metadata['limitations'] if not v.startswith('Ponds retain DTM')]
        metadata['limitations'].append('Surveyed bed cells only; unsurveyed water retains existing shallow representation. No bed material inferred.')
    metadata['trees_enabled']=bool(forest_settings.get('enabled',True))
    metadata['water_features']=water_rows
    metadata['tiger_water_reclassified_cells']=int(tiger_water_reclassified.sum())
    if (source/'tiger-water-receipt.json').exists():metadata['tiger_water_source']=json.loads((source/'tiger-water-receipt.json').read_text())
    metadata['limitations']=[v for v in metadata['limitations'] if 'OS generic obstructing boundaries' not in v and 'no engineered bridge decks' not in v and 'DSM vegetation shells' not in v]
    metadata['limitations']+=structural_report['limitations']+['Water surfaces follow mapped polygons and quantized DTM; actual depth and hidden channels are not measured.']
    if forest_report is not None:
        metadata['forest_generation']=forest_report
        metadata['canopy_context']={'mapped_woodland_columns':int((canopy_mask&~overhang_candidates).sum()),'contextual_DSM_path_overhang_columns':int(overhang_candidates.sum()),'overhang_semantic_identity_verified':False,'maximum_context_distance_m':4}
    if vegetation_report is not None:metadata['raw_vegetation_guide']=vegetation_report
    if style_report is not None:metadata['building_material_styles']=style_report
    metadata['geometry_source']='OpenStreetMap'if public_mapping else'OS MasterMap Topography'
    if public_mapping:
        metadata['mapping_acquisition']=report
        metadata['limitations']=[v.replace('OS polygons remain authoritative','OSM outlines are used; centreline path widths can be inferred').replace('OS generic obstructing boundaries','OSM mapped barriers')for v in metadata['limitations']]
    (output/'park.json').write_text(json.dumps(metadata,indent=2));print(metadata['counts'],Counter(b['status'] for b in building_rows),flush=True)
    return metadata


def chunk_volume(a,cx,cz,base,*,origin):
    """Compose ground, structures, then vegetation; roofs have final structural priority."""
    from voxel_mapper.retaining_walls import wall_block,SLABS
    sl=(slice(cz*16,cz*16+16),slice(cx*16,cx*16+16));g=a['ground_y'][sl].T;roof=a['roof_y'][sl].T;wall=a['wall_top'][sl].T;bound=a['boundary_top'][sl].T;canopy=a['canopy_y'][sl].T;trunk=a['trunk_top'][sl].T
    maximum=int(max(g.max()+2,roof.max(),wall.max(),bound.max(),canopy.max()))
    if 'bridge_y' in a:maximum=max(maximum,int(a['bridge_y'][sl].max()))
    if 'guide_ride_y' in a:maximum=max(maximum,int(a['guide_ride_y'][sl].max()))
    if 'forest_chunk_offsets'in a:
        index=cz*(a['ground_y'].shape[1]//16)+cx;lo,hi=a['forest_chunk_offsets'][index:index+2]
        if hi>lo:maximum=max(maximum,int(a['forest_xyz'][lo:hi,1].max()))
    if 'detail_chunk_offsets' in a:
        index=cz*(a['ground_y'].shape[1]//16)+cx;dlo,dhi=a['detail_chunk_offsets'][index:index+2]
        if dhi>dlo:maximum=max(maximum,int(a['detail_xyz'][dlo:dhi,1].max()))
    if 'measured_chunk_offsets' in a:
        index=cz*(a['ground_y'].shape[1]//16)+cx;plo,phi=a['measured_chunk_offsets'][index:index+2]
        if phi>plo:maximum=max(maximum,int(a['measured_xyz'][plo:phi,1].max()))
    top=(maximum//16+1)*16;start=(base//16)*16;y=np.arange(start,top)[None,:,None];v=np.zeros((16,top-start,16),np.uint16)
    v[(y>=base)&(y<=g[:,None,:])]=ID['stone']
    x,z=np.indices((16,16));v[x,g-start,z]=a['ground_material'][sl].T
    if 'transport_markings' in a:
        paint=a['transport_markings'][sl].T;use=paint!=0
        v[x[use],g[use]-start,z[use]]=np.where(paint[use]==8,ID['yellow_wool'],ID['white_concrete'])
    if 'surveyed_bed_y' in a:
        bed=a['surveyed_bed_y'][sl].T
        for lx,lz in zip(*np.where(bed!=-32768)):
            lo=int(bed[lx,lz])+1;hi=int(g[lx,lz])
            if lo<start or hi>=top or lo>hi:raise ValueError('Invalid surveyed bed volume')
            v[lx,lo-start:hi-start+1,lz]=ID['water']
    if 'guide_block' in a:
        marks=a['guide_block'][sl].T;use=marks!=0
        v[x[use],g[use]-start,z[use]]=marks[use]
    v[(y>g[:,None,:])&(y<wall[:,None,:])]=ID['gray_wool']
    if 'fence_top' in a:
        for key in ('unknown_boundary_top','retaining_top','rock_top'):
            tops=a[key][sl].T
            halves=a[key+"_half"][sl].T if key+"_half" in a else np.zeros_like(tops,bool)
            for lx,lz in zip(*np.where(tops!=-32768)):
                lower=int(g[lx,lz])+1
                if key=="retaining_top" and "retaining_base" in a:
                    rb=int(a["retaining_base"][sl].T[lx,lz])
                    if rb!=-32768:lower=max(start,min(lower,rb))
                for yy in range(lower,int(tops[lx,lz])+1):
                    name=wall_block(origin[0]+cx*16+lx,yy,origin[1]+cz*16+lz) if key!='rock_top' else ('stone','andesite','cobblestone')[(origin[0]+cx*16+lx+yy+origin[1]+cz*16+lz)%3]
                    if halves[lx,lz] and yy==tops[lx,lz]:name=SLABS[name]
                    v[lx,yy-start,lz]=ID[name]
        f=a['fence_top'][sl].T;foundation=np.maximum.reduce([g,a['rock_top'][sl].T,a['retaining_top'][sl].T])
        for lx,lz in zip(*np.where(f!=-32768)):
            for yy in range(int(foundation[lx,lz])+1,int(f[lx,lz])+1):v[lx,yy-start,lz]=ID['oak_fence']
    else:
        for lx,lz in zip(*np.where(bound!=-32768)):
            for yy in range(int(g[lx,lz])+1,int(bound[lx,lz])+1):v[lx,yy-start,lz]=ID[wall_block(origin[0]+cx*16+lx,yy,origin[1]+cz*16+lz)]
    steps=a['step_slabs'][sl].T;v[x[steps],g[steps]+1-start,z[steps]]=ID['normal_stone_slab']
    cover=a['lowcover'][sl].T;use=(cover!=0)&(wall==-32768)&(bound==-32768);v[x[use],g[use]+1-start,z[use]]=cover[use]
    for lx,lz in zip(*np.where(trunk!=-32768)):
        lo=int(g[lx,lz])+1;hi=int(trunk[lx,lz]);v[lx,lo-start:hi-start+1,lz]=ID['oak_log']
    for lx,lz in zip(*np.where(canopy!=-32768)):
        hi=int(canopy[lx,lz]);lo=max(int(g[lx,lz])+3,hi-2)
        # Never remove an existing structural/path voxel.
        section=v[lx,lo-start:hi-start+1,lz];section[section==0]=ID['oak_leaves']
    # Metric trees only replace empty/legacy vegetation voxels; roofs remain last.
    if 'forest_chunk_offsets'in a:
        index=cz*(a['ground_y'].shape[1]//16)+cx;lo,hi=a['forest_chunk_offsets'][index:index+2]
        for (x,yy,z),code in zip(a['forest_xyz'][lo:hi],a['forest_block'][lo:hi]):
            local=(int(x)%16,int(yy)-start,int(z)%16)
            if 0<=local[1]<v.shape[1] and v[local] in (0,ID['oak_log'],ID['oak_leaves'],ID['short_grass'],ID['fern']):v[local]=code
    # Roofs and joints are last: vegetation cannot overwrite their geometry.
    seam=a['seam_low'][sl].T
    for lx,lz in zip(*np.where(roof!=-32768)):
        yy=int(roof[lx,lz]);low=int(seam[lx,lz]);v[lx,low-start:yy-start,lz]=ID['white_wool'];v[lx,yy-start,lz]=ID['white_wool_slab'] if a['roof_half'][sl].T[lx,lz] else ID['white_wool']
    if 'bridge_y' in a:
        deck=a['bridge_y'][sl].T;bh=a['bridge_half'][sl].T
        for lx,lz in zip(*np.where(deck!=-32768)):
            yy=int(deck[lx,lz]);v[lx,yy-start,lz]=ID['normal_stone_slab'] if bh[lx,lz] else ID['stone_bricks']
            for dy in (1,2):
                if yy+dy-start<v.shape[1] and v[lx,yy+dy-start,lz] in (ID['fern'],ID['short_grass']):v[lx,yy+dy-start,lz]=0
    if 'style_wall' in a:
        from voxel_mapper.building_styles import apply_styles
        apply_styles(v,a,sl,start,ID)
    if 'detail_chunk_offsets' in a:
        for (xx,yy,zz),code in zip(a['detail_xyz'][dlo:dhi],a['detail_block'][dlo:dhi]):
            local=(int(xx)%16,int(yy)-start,int(zz)%16)
            if not 0<=local[1]<v.shape[1] or v[local]!=0:raise ValueError('Environment detail collides with composed baseline')
            v[local]=code
    if 'opening_chunk_offsets' in a:
        index=cz*(a['ground_y'].shape[1]//16)+cx;olo,ohi=a['opening_chunk_offsets'][index:index+2]
        for (xx,yy,zz),before,after in zip(a['opening_xyz'][olo:ohi],a['opening_before'][olo:ohi],a['opening_after'][olo:ohi]):
            local=(int(xx)%16,int(yy)-start,int(zz)%16)
            if not 0<=local[1]<v.shape[1] or v[local]!=before:raise ValueError('Opening baseline mismatch')
            v[local]=after
    if 'material_chunk_offsets' in a:
        index=cz*(a['ground_y'].shape[1]//16)+cx;mlo,mhi=a['material_chunk_offsets'][index:index+2]
        for (xx,yy,zz),before,after in zip(a['material_xyz'][mlo:mhi],a['material_before'][mlo:mhi],a['material_after'][mlo:mhi]):
            local=(int(xx)%16,int(yy)-start,int(zz)%16)
            if not 0<=local[1]<v.shape[1] or v[local]!=before or after==0:raise ValueError('Facade material baseline mismatch')
            v[local]=after
    if 'measured_chunk_offsets' in a:
        for (xx,yy,zz),code in zip(a['measured_xyz'][plo:phi],a['measured_block'][plo:phi]):
            if int(xx)//16!=cx or int(zz)//16!=cz:raise ValueError('Measured placement chunk mismatch')
            local=(int(xx)%16,int(yy)-start,int(zz)%16)
            if not 0<=local[1]<v.shape[1] or v[local]!=0 or not 0<int(code)<len(NAMES):
                raise ValueError('Measured placement must add approved blocks to air only')
            v[local]=code
    if 'guide_ride_y' in a:
        ride_y=a['guide_ride_y'][sl].T
        for lx,lz in zip(*np.where(ride_y!=-32768)):
            yy=int(ride_y[lx,lz])-start
            if not 0<=yy<v.shape[1] or v[lx,yy,lz]!=0:
                raise ValueError("Raised ride marker conflicts with composed world")
            v[lx,yy,lz]=ID['yellow_wool']
    return v,start


