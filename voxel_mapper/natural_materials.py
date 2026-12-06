"""Automatic, provenance-preserving broad habitat materials and hedgerows."""
import hashlib
import json
from pathlib import Path

import numpy as np

SENTINEL_CLASSES={1:"water",2:"trees",4:"flooded_vegetation",5:"crops",7:"built_area",8:"bare_ground",9:"snow_ice",10:"clouds",11:"rangeland"}

def enrich_pack(source,packed):
    """Apply only coarse land-cover styling and measured NGD hedge attributes."""
    import rasterio
    from affine import Affine
    from rasterio.warp import Resampling,reproject
    from shapely.geometry import shape
    from voxel_mapper.ngd_park import load as load_ngd
    from voxel_mapper.public_evidence import sha
    from tools.generate_surveyed_park import ID

    source,packed=Path(source),Path(packed)
    meta=json.loads((packed/'park.json').read_text(encoding='utf-8'))
    payload=packed/'park.npz'
    with np.load(payload,allow_pickle=False) as archive:arrays={k:archive[k].copy() for k in archive.files}
    ground=arrays['ground_y'];h,w=ground.shape
    transform=Affine(*meta['grid_transform'][:6]);crs=rasterio.crs.CRS.from_user_input(meta['crs'])
    report={'status':'unavailable','source_id':'sentinel2-landcover','reason':'not_acquired','nominal_resolution_m':10,'changed_cells':0,'class_counts':{}}
    lcroot=source/'landcover';lcmeta=lcroot/'landcover-report.json'
    sentinel_classes=None
    priority_classes=None
    living_classes=None
    if lcmeta.exists():
        evidence=json.loads(lcmeta.read_text(encoding='utf-8'))
        if evidence.get('status')=='available':
            raster=lcroot/evidence['path']
            if sha(raster)!=evidence.get('sha256'):raise ValueError('Sentinel land-cover checksum mismatch')
            classes=np.full((h,w),255,np.uint8)
            with rasterio.open(raster) as ds:
                if ds.count!=1 or ds.crs is None or ds.crs.to_epsg()!=3857 or abs(abs(ds.res[0])-10)>.02 or abs(abs(ds.res[1])-10)>.02:raise ValueError('Unexpected Sentinel land-cover grid')
                reproject(rasterio.band(ds,1),classes,src_transform=ds.transform,src_crs=ds.crs,src_nodata=ds.nodata,dst_transform=transform,dst_crs=crs,dst_nodata=255,resampling=Resampling.nearest)
            sentinel_classes=classes
            materials=arrays['ground_material'];surface=arrays['surface_classes']
            natural=(surface==0)&np.isin(materials,[ID['grass_block'],ID['dirt'],ID['coarse_dirt'],ID['dirt_with_roots']])
            z,x=np.indices((h,w));rng=((x.astype(np.int64)*73856093)^(z.astype(np.int64)*19349663)^0x62E1)%100
            eligible=np.isin(classes,[2,4,8,11])&natural
            rangeland=(classes==11)&natural;bare=(classes==8)&natural;trees=(classes==2)&natural;wetveg=(classes==4)&natural
            materials[rangeland&(rng<8)]=ID['coarse_dirt'];materials[rangeland&(rng>=8)&(rng<14)]=ID['dirt_with_roots']
            materials[bare&(rng<65)]=ID['coarse_dirt'];materials[bare&(rng>=65)]=ID['dirt']
            materials[trees&(rng<18)]=ID['dirt_with_roots']
            materials[wetveg&(rng<35)]=ID['dirt_with_roots'];materials[wetveg&(rng>=35)&(rng<60)]=ID['coarse_dirt']
            cover=arrays.get('lowcover')
            if cover is not None:
                cover[rangeland&(rng<16)]=ID['short_grass']
                cover[wetveg&(rng<12)]=ID['fern']
            unique,count=np.unique(classes[eligible],return_counts=True)
            report={'status':'applied' if eligible.any() else 'available_no_overlap','source_id':evidence['source']['id'],'url':evidence['source']['url'],'licence':evidence['source']['license'],'attribution':evidence['source']['attribution'],'year':evidence['year'],'sha256':evidence['sha256'],'nominal_resolution_m':10,'applied_cells':int(eligible.sum()),'changed_cells':int(np.count_nonzero(eligible)),'class_counts':{SENTINEL_CLASSES[int(k)]:int(v) for k,v in zip(unique,count)},'policy':'Broad habitat context drives only natural ground block variation. Water, built, crop, paved and unknown classes are withheld; 10 m source pixels are not presented as 1 m habitat detail.'}
        else:
            report.update(status='unavailable',reason=evidence.get('error','source_unavailable'))

    ngd_layers,ngd_report=load_ngd(source)
    # Public England-only evidence is cached separately from paid OS material.
    # It adds broad habitat context and never edits the terrain/water geometry.
    context_root=source/'habitat-context'
    def read_context(report_name):
        try:
            receipt=json.loads((context_root/report_name).read_text(encoding='utf-8'))
            raster=context_root/receipt['path']
            if sha(raster)!=receipt.get('sha256'):raise ValueError('context raster checksum mismatch')
            with rasterio.open(raster) as ds:
                dest=np.full((h,w),-1,np.int16)
                reproject(rasterio.band(ds,1),dest,src_transform=ds.transform,src_crs=ds.crs,src_nodata=ds.nodata,dst_transform=transform,dst_crs=crs,dst_nodata=-1,resampling=Resampling.nearest)
            return dest,receipt
        except (OSError,KeyError,ValueError,json.JSONDecodeError):return None,None
    priority_classes,priority_receipt=read_context('priority-habitat-report.json')
    living_classes,living_receipt=read_context('living-england-report.json')
    # OS NGD Land is already included in the authenticated source bundle. Its
    # polygon attribution is higher-resolution and more UK-specific than the
    # 10 m satellite fallback. Restrict this palette pass to explicit natural
    # land-cover classes and cells the terrain builder marked as natural.
    land_counts={};land_mask=np.zeros((h,w),dtype=bool);land_report={'status':'not_acquired','features_considered':0,'applied_cells':0}
    land_features=ngd_layers.get('land',[])
    if land_features:
        from rasterio.features import rasterize
        from rasterio.transform import from_bounds
        grid=from_bounds(*meta['bounds_bng'],w,h)
        materials=arrays['ground_material'];surface=arrays['surface_classes']
        natural=(surface==0)&np.isin(materials,[ID['grass_block'],ID['dirt'],ID['coarse_dirt'],ID['dirt_with_roots']])
        codes={'rough grassland':'rough_grassland','heath':'heath','marsh':'marsh','bare earth or grass':'bare_earth_grass','bare earth':'bare_earth_grass'}
        features_by_class={name:[] for name in set(codes.values())}
        for feature in land_features:
            land_report['features_considered']+=1;p=feature.get('properties',{})
            raw=p.get('oslandcovertierb') or p.get('oslandcovertiera') or p.get('description') or ''
            labels=raw if isinstance(raw,(tuple,list)) else str(raw).split(',')
            normalized={str(label).strip().lower() for label in labels}
            target=next((codes[label] for label in normalized if label in codes),None)
            if target is None:continue
            geom=shape(feature.get('geometry') or {})
            if geom.geom_type not in ('Polygon','MultiPolygon') or geom.is_empty or not geom.is_valid:continue
            features_by_class[target].append((geom,1))
        # Resolve overlaps deterministically: features only paint where exactly
        # one selected OS class covers the cell. Sentinel remains the fallback.
        class_masks={}
        for name,shapes in features_by_class.items():
            if shapes:
                class_masks[name]=rasterize(shapes,out_shape=(h,w),transform=grid,fill=0,dtype='uint8',all_touched=False).astype(bool)
        if class_masks:
            stack=np.stack(list(class_masks.values()));unambiguous=(stack.sum(axis=0)==1)&natural;land_mask=unambiguous
            z,x=np.indices((h,w));rng=((x.astype(np.int64)*73856093)^(z.astype(np.int64)*19349663)^0x62E1)%100
            for index,(name,mask) in enumerate(class_masks.items()):
                active=mask&unambiguous;land_counts[name]=int(active.sum())
                if name=='rough_grassland':
                    materials[active&(rng<10)]=ID['coarse_dirt'];materials[active&(rng>=10)&(rng<16)]=ID['dirt_with_roots']
                    cover=arrays.get('lowcover')
                    if cover is not None:cover[active&(rng<20)]=ID['short_grass']
                elif name=='heath':
                    materials[active&(rng<22)]=ID['coarse_dirt'];materials[active&(rng>=22)&(rng<34)]=ID['dirt_with_roots']
                    cover=arrays.get('lowcover')
                    if cover is not None:cover[active&(rng<18)]=ID['fern']
                elif name=='marsh':
                    materials[active&(rng<25)]=ID['dirt_with_roots'];materials[active&(rng>=25)&(rng<42)]=ID['coarse_dirt']
                    cover=arrays.get('lowcover')
                    if cover is not None:cover[active&(rng<30)]=ID['fern']
                else:
                    materials[active&(rng<65)]=ID['coarse_dirt'];materials[active&(rng>=65)]=ID['dirt']
            land_report={'status':'applied' if unambiguous.any() else 'available_no_overlap','source_id':'os-ngd-land','features_considered':land_report['features_considered'],'applied_cells':int(unambiguous.sum()),'class_counts':land_counts,'licence':'Existing OS NGD account/key entitlement','attribution':'Contains OS data © Crown copyright and database right'}
        else:land_report.update(status='available_no_mapped_classes',source_id='os-ngd-land')
    # Sentinel fills natural cells outside mapped OS habitat polygons.
    sentinel_applied=0
    if sentinel_classes is not None:
        materials=arrays['ground_material'];surface=arrays['surface_classes']
        natural=(surface==0)&np.isin(materials,[ID['grass_block'],ID['dirt'],ID['coarse_dirt'],ID['dirt_with_roots']])
        classes=sentinel_classes;z,x=np.indices((h,w));rng=((x.astype(np.int64)*73856093)^(z.astype(np.int64)*19349663)^0x62E1)%100
        active=np.isin(classes,[2,4,8,11])&natural&~land_mask
        sentinel_applied=int(active.sum())
        rangeland=(classes==11)&active;bare=(classes==8)&active;trees=(classes==2)&active;wetveg=(classes==4)&active
        materials[rangeland&(rng<8)]=ID['coarse_dirt'];materials[rangeland&(rng>=8)&(rng<14)]=ID['dirt_with_roots']
        materials[bare&(rng<65)]=ID['coarse_dirt'];materials[bare&(rng>=65)]=ID['dirt']
        materials[trees&(rng<18)]=ID['dirt_with_roots'];materials[wetveg&(rng<35)]=ID['dirt_with_roots'];materials[wetveg&(rng>=35)&(rng<60)]=ID['coarse_dirt']
        cover=arrays.get('lowcover')
        if cover is not None:cover[rangeland&(rng<16)]=ID['short_grass'];cover[wetveg&(rng<12)]=ID['fern']
        unique,count=np.unique(classes[active],return_counts=True)
        report.update(status='applied' if active.any() else 'available_no_overlap',applied_cells=sentinel_applied,changed_cells=int(active.sum()),class_counts={SENTINEL_CLASSES[int(k)]:int(v) for k,v in zip(unique,count)},policy='Sentinel-2 broad classes are applied only to natural ground outside mapped OS NGD Land habitat polygons. Water, built, crop, paved and unknown classes are withheld; 10 m pixels are not represented as 1 m habitat detail.')
    # Priority habitat polygons provide stronger thematic evidence and Living
    # England fills only locations not classified above. Neither defines a
    # physical shoreline: only add flora/material variation on mapped natural
    # ground; existing water/path/structure masks remain authoritative.
    priority_applied=living_applied=0
    materials=arrays['ground_material'];surface=arrays['surface_classes']
    natural=(surface==0)&np.isin(materials,[ID['grass_block'],ID['dirt'],ID['coarse_dirt'],ID['dirt_with_roots']])
    z,x=np.indices((h,w));rng=((x.astype(np.int64)*73856093)^(z.astype(np.int64)*19349663)^0x62E1)%100
    if priority_classes is not None:
        priority_mask=(priority_classes>=0)&natural
        priority_applied=int(priority_mask.sum())
        wet=np.isin(priority_classes,[11,14,25])&priority_mask
        heath=np.isin(priority_classes,[10,23,24])&priority_mask
        grass=np.isin(priority_classes,[8,9,21,22])&priority_mask
        bog=np.isin(priority_classes,[1,12,15,16,17,18,20])&priority_mask
        materials[wet&(rng<35)]=ID['dirt_with_roots'];materials[wet&(rng>=35)&(rng<55)]=ID['coarse_dirt']
        materials[heath&(rng<24)]=ID['coarse_dirt'];materials[heath&(rng>=24)&(rng<38)]=ID['dirt_with_roots']
        materials[grass&(rng<12)]=ID['dirt_with_roots'];materials[bog&(rng<28)]=ID['dirt_with_roots'];materials[bog&(rng>=28)&(rng<44)]=ID['coarse_dirt']
        cover=arrays.get('lowcover')
        if cover is not None:cover[heath&(rng<20)]=ID['fern'];cover[wet&(rng<28)]=ID['fern'];cover[bog&(rng<32)]=ID['fern']
    if living_classes is not None:
        active=(living_classes>=0)&natural&((priority_classes<0) if priority_classes is not None else True)&~land_mask
        if sentinel_classes is not None:active&=~np.isin(sentinel_classes,[2,4,8,11])
        living_applied=int(active.sum())
        labels={0:'Arable and Horticultural',1:'Bare Ground',2:'Bare Sand',3:'Bog',4:'Bracken',5:'Broadleaved, Mixed and Yew Woodland',6:'Built-up Areas and Gardens',7:'Coastal Saltmarsh',8:'Coastal Sand Dunes',9:'Coniferous Woodland',10:'Dwarf Shrub Heath',11:'Fen, Marsh and Swamp',12:'Improved and Semi-Improved Grassland',13:'Scrub',14:'Solar Farms',15:'Unimproved Grassland',16:'Water'}
        bare=np.isin(living_classes,[1,2,8])&active;bog=np.isin(living_classes,[3,11])&active;heath=np.isin(living_classes,[10,13])&active;grass=np.isin(living_classes,[12,15])&active;wood=np.isin(living_classes,[5,9])&active
        materials[bare&(rng<65)]=ID['coarse_dirt'];materials[bare&(rng>=65)]=ID['dirt']
        materials[bog&(rng<26)]=ID['dirt_with_roots'];materials[bog&(rng>=26)&(rng<43)]=ID['coarse_dirt']
        materials[heath&(rng<20)]=ID['coarse_dirt'];materials[grass&(rng<10)]=ID['dirt_with_roots'];materials[wood&(rng<16)]=ID['dirt_with_roots']
        cover=arrays.get('lowcover')
        if cover is not None:cover[(bog|heath)&(rng<24)]=ID['fern'];cover[grass&(rng<15)]=ID['short_grass']
    report['uk_habitat_context']={'priority_habitat_inventory_cells':priority_applied,'living_england_cells':living_applied,'priority_habitat_release':priority_receipt.get('release') if priority_receipt else None,'living_england_release':living_receipt.get('release') if living_receipt else None,'priority_source_sha256':priority_receipt.get('sha256') if priority_receipt else None,'living_source_sha256':living_receipt.get('sha256') if living_receipt else None,'policy':'England habitat labels apply only to eligible natural terrain. They do not override water, paths, buildings, or OS NGD habitat polygons.'}
    if land_report.get('status')!='not_acquired':report['os_ngd_land']=land_report
    report['source_summary']={'os_ngd_land_cells':int(land_report.get('applied_cells',0)),'sentinel_fallback_cells':sentinel_applied,'precedence':'OS NGD Land explicit mapped habitats first; Sentinel-2 10 m broad context fills remaining natural ground.'}
    try:
        from voxel_mapper.habitat_context import rasterize_habitats
        report['uk_priority_habitats']=rasterize_habitats(source,packed)
        # rasterize_habitats updates park.json/payload; reload arrays before
        # appending the measured canopy context below.
        with np.load(payload,allow_pickle=False) as archive:arrays={k:archive[k].copy() for k in archive.files}
        meta=json.loads((packed/'park.json').read_text(encoding='utf-8'))
        ground=arrays['ground_y'];h,w=ground.shape
    except (ImportError,FileNotFoundError):
        report['uk_priority_habitats']={'status':'not_acquired','priority_cells':0,'living_cells':0}
    sentinel=np.full((h,w),-32768,np.int16);hedge_counts={'features_considered':0,'features_used':0,'withheld':0,'columns':0,'height_blocks_range':None,'width_m_range':None,'method':'OS NGD Field Boundary measured width/height; buffered leaf volume is a procedural rendering'}
    if ngd_layers.get('fieldboundary'):
        from rasterio.features import rasterize
        from rasterio.transform import from_bounds
        grid=from_bounds(*meta['bounds_bng'],w,h)
        materials=arrays['ground_material'];surface=arrays['surface_classes']
        natural=(surface==0)&np.isin(materials,[ID['grass_block'],ID['dirt'],ID['coarse_dirt'],ID['dirt_with_roots']])
        for feature in ngd_layers['fieldboundary']:
            hedge_counts['features_considered']+=1;p=feature.get('properties',{})
            description=str(p.get('description','')).strip().lower()
            if description not in ('hedge','tree canopy','wooded strip') or p.get('iswoodlandboundary') is True:
                hedge_counts['withheld']+=1;continue
            def number(*keys):
                for key in keys:
                    value=p.get(key)
                    if isinstance(value,(int,float)) and np.isfinite(value):return float(value)
                return None
            height=number('averageheight_m','maximumheight_m');width=number('averagewidth_m','maximumwidth_m')
            if height is None or width is None or not .5<=height<=12 or not .5<=width<=6:
                hedge_counts['withheld']+=1;continue
            geom=shape(feature['geometry'])
            if geom.geom_type not in ('LineString','MultiLineString') or geom.is_empty or not geom.is_valid:
                hedge_counts['withheld']+=1;continue
            area=geom.buffer(width/2,cap_style='flat',join_style='round')
            x0=max(0,int(np.floor(area.bounds[0]-grid.c))-1);x1=min(w,int(np.ceil(area.bounds[2]-grid.c))+1)
            z0=max(0,int(np.floor((grid.f-area.bounds[3])/abs(grid.e)))-1);z1=min(h,int(np.ceil((grid.f-area.bounds[1])/abs(grid.e)))+1)
            if x1<=x0 or z1<=z0:hedge_counts['withheld']+=1;continue
            local=rasterize([(area,1)],out_shape=(z1-z0,x1-x0),transform=grid*Affine.translation(x0,z0),dtype='uint8',all_touched=True).astype(bool)
            mask=local&natural[z0:z1,x0:x1]
            mask&=(arrays.get('boundary_top',np.full((h,w),-32768))[z0:z1,x0:x1]==-32768)&(arrays.get('wall_top',np.full((h,w),-32768))[z0:z1,x0:x1]==-32768)
            if 'canopy_y' in arrays:mask&=arrays['canopy_y'][z0:z1,x0:x1]==-32768
            top=ground[z0:z1,x0:x1]+int(np.rint(height));target=sentinel[z0:z1,x0:x1]
            target[mask]=np.maximum(target[mask],top[mask])
            hedge_counts['features_used']+=1;hedge_counts['columns']+=int(mask.sum())
            if hedge_counts['height_blocks_range'] is None:hedge_counts['height_blocks_range']=[int(np.rint(height)),int(np.rint(height))]
            else:hedge_counts['height_blocks_range']=[min(hedge_counts['height_blocks_range'][0],int(np.rint(height))),max(hedge_counts['height_blocks_range'][1],int(np.rint(height)))]
            if hedge_counts['width_m_range'] is None:hedge_counts['width_m_range']=[width,width]
            else:hedge_counts['width_m_range']=[min(hedge_counts['width_m_range'][0],width),max(hedge_counts['width_m_range'][1],width)]
        hedge_counts['source_status']=ngd_report.get('catalogue_status','available')
        hedge_counts['columns']=int(np.count_nonzero(sentinel!=-32768))
    arrays['hedge_top']=sentinel
    np.savez_compressed(payload,**arrays)
    meta['payload_sha256']=sha(payload)
    meta['procedural_material_mapping']=report
    meta['hedgerow_geometry']=hedge_counts
    meta['counts']['hedge_columns']=hedge_counts['columns']
    if report.get('status')=='applied':meta.setdefault('source_hashes',{})['landcover']=report['sha256']
    (packed/'park.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    return report,hedge_counts

def compose_with_hedges(original,a,cx,cz,base):
    """Add measured-height hedge foliage without changing the pinned palette."""
    from tools.generate_surveyed_park import ID
    volume,start=original(a,cx,cz,base)
    if 'hedge_top' not in a:return volume,start
    sl=(slice(cz*16,cz*16+16),slice(cx*16,cx*16+16));top=a['hedge_top'][sl].T;ground=a['ground_y'][sl].T
    cells=np.argwhere(top!=-32768)
    if not len(cells):return volume,start
    max_y=int(top[top!=-32768].max())
    needed=((max_y//16)+1)*16-start
    if needed>volume.shape[1]:
        expanded=np.zeros((16,needed,16),dtype=volume.dtype);expanded[:,:volume.shape[1],:]=volume;volume=expanded
    for x,z in cells:
        lo=int(ground[x,z])+1;hi=int(top[x,z])
        if lo<start or hi>=start+volume.shape[1]:continue
        layer=volume[x,lo-start:hi-start+1,z];layer[(layer==0)|(layer==ID['short_grass'])|(layer==ID['fern'])]=ID['oak_leaves']
    return volume,start
