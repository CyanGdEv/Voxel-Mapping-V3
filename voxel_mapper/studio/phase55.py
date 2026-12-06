"""Desktop orchestration of the pinned Phase 55 backend. No coarse fallback."""
import hashlib
import importlib.util
import json
import math
import os
import re
import time
import threading
import shutil
from pathlib import Path
from unittest.mock import patch
from .jobs import atomic_json,Cancelled

SOURCE_COMMIT='2c1762e70d0caeb4236ba0eeb7b3f004b21f4ed7'
FLAGS={name:True for name in ('lidar_materials','extra_material_sources','expanded_lidar','material_completion','connected_materials','lidar_calibration','explicit_material_areas')}
MODULES=('numpy','rasterio','scipy','laspy','lazrs','sklearn','cv2','duckdb','overturemaps')

def capabilities():
    missing=[name for name in MODULES if importlib.util.find_spec(name) is None]
    from .bedrock_storage import available
    if not available():missing.append('native Bedrock storage')
    from voxel_mapper.uk_data_sources import inventory
    return {'backend':'phase55','source_commit':SOURCE_COMMIT,'available':not missing,'missing':missing,'resolution_m':1,'sources':['EA DTM 1m','EA DSM 1m','EA LiDAR','OS MasterMap','OS NGD'],'uk_data_sources':inventory(),'native_target':'Bedrock 1.21.120','client_parity_verified':False}

def validate(request):
    bounds=request.get('bbox',[])
    if len(bounds)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in bounds):raise ValueError('Select a valid area')
    w,s,e,n=bounds
    if not (-9<w<e<3 and 49<s<n<61):raise ValueError('EA/OS backend requires an area covered by the English EA datasets')
    if (e-w)*111320*math.cos(math.radians((s+n)/2))*(n-s)*111320>3_950_000:raise ValueError('This backend requires an aligned selection below 4 km²')
    if request.get('edition')!='bedrock' or request.get('export_format')!='bedrock-mcworld':raise ValueError('The preserved Phase 55 pipeline exports native Bedrock .mcworld. Java translation requires a separate parity implementation; no lower-quality backend will be substituted.')
    if request.get('layers') and set(request['layers'])!={'terrain','building','path','water','parking','attraction','structure'}:raise ValueError('The preserved pipeline uses its complete audited layer configuration. Select the full backend preset.')

def context_profile(bounds,profiles,requested=None):
    if requested is not None:
        if requested not in ('studio-area',*profiles):raise ValueError('Unknown reconstruction profile')
        return requested
    contained=[name for name,value in profiles.items() if value['bounds_bng'][0]<=bounds[0] and value['bounds_bng'][1]<=bounds[1] and value['bounds_bng'][2]>=bounds[2] and value['bounds_bng'][3]>=bounds[3]]
    return contained[0] if len(contained)==1 else 'studio-area'

def safe_failure_message(exc,key=None):
    """Show useful backend failures while removing credentials from details."""
    detail=" ".join(str(exc).split())
    if key:
        detail=detail.replace(key,"[redacted]")
    detail=re.sub(r"(?i)(key|api[_-]?key)(\s*=\s*)([^&\s,;]+)",r"\1\2[redacted]",detail)
    detail=re.sub(r"(?i)(authorization\s*:\s*bearer\s+)\S+",r"\1[redacted]",detail)
    detail=detail[:500]
    if not detail:
        return 'Full backend failed before acquisition. Check the private job diagnostics.'
    return f"{type(exc).__name__}: {detail}"

def execute(request,source,output,cache,emit,checkpoint,on_blocks=None,on_preview_grid=None,on_terrain_preview=None):
    from pyproj.transformer import TransformerGroup
    from voxel_mapper.acquisition import ensure_ea_grid
    from tools import build_os_park as engine
    from .phase55_native import export
    cache.mkdir(parents=True,exist_ok=True);datum=cache/'datum';datum.mkdir(exist_ok=True)
    if ensure_ea_grid(datum)['status']!='downloaded':raise ValueError('OSTN15 datum grid is required; lower-accuracy coordinate conversion is forbidden')
    group=TransformerGroup(4326,27700,always_xy=True,allow_ballpark=False)
    if not group.best_available or not group.transformers or not 0<=group.transformers[0].accuracy<=1:raise ValueError('Accurate OSTN15 coordinate conversion is unavailable')
    w,s,e,n=group.transformers[0].transform_bounds(*request['bbox'],densify_pts=21)
    bounds=[math.floor(w/16)*16,math.floor(s/16)*16,math.ceil(e/16)*16,math.ceil(n/16)*16]
    if (bounds[2]-bounds[0])*(bounds[3]-bounds[1])>4_000_000:raise ValueError('Aligned native grid exceeds the backend area limit')
    profile=context_profile(bounds,engine.PARKS,request.get('profile'))
    name=engine.PARKS[profile]['park'] if profile in engine.PARKS else request.get('name','Studio area')
    config={'park':name,'bounds_bng':bounds}
    def stage(value):checkpoint();emit('stage',stage=str(value))
    writer=None
    def native(*args,**kwargs):
        nonlocal writer
        if on_preview_grid is not None:
            writer=on_preview_grid(json.loads((Path(args[0])/'park.json').read_text())['shape'],Path(args[0]))
        return export(*args,**kwargs,checkpoint=checkpoint,on_blocks=on_blocks)
    def reference(path):
        from .bedrock_storage import require_storage
        require_storage();return path
    from .python_worker import frozen_scripts
    from tools import generate_surveyed_park as composer
    # Natural-material enrichment lives in the core ``voxel_mapper`` package,
    # alongside habitat_context and the other reusable data adapters.
    from ..natural_materials import enrich_pack,compose_with_hedges
    original_prepare=engine.prepare;original_chunk_volume=composer.chunk_volume
    def prepare_with_context(area_source,packed):
        original_prepare(area_source,packed)
        enrich_pack(area_source,packed)
        return json.loads((Path(packed)/'park.json').read_text())
    def chunk_volume_with_context(arrays,cx,cz,base):
        return compose_with_hedges(original_chunk_volume,arrays,cx,cz,base)
    with frozen_scripts(),patch.dict(engine.PARKS,{profile:config}),patch.object(engine,'prepare',prepare_with_context),patch.object(composer,'chunk_volume',chunk_volume_with_context),patch.object(engine,'export',native),patch.object(engine,'make_reference',reference):
        result=engine.run(profile,source,output,fetch_os=True,progress=stage,terrain_preview=on_terrain_preview,
                          public_elevation_cache=cache/'ea'/hashlib.sha256(json.dumps(bounds).encode()).hexdigest(),
                          public_os_cache=cache/'os-mastermap',
                          public_landcover_cache=(cache/'landcover') if request.get('_reuse_landcover_cache',True) else None,public_lidar_cache=cache/'lidar',**FLAGS)
    result['desktop_backend']={'source_commit':SOURCE_COMMIT,'flags':FLAGS,'bounds_bng':bounds,'storage_port':'independent native codec; client certification pending'}
    return result,output/(profile+'-os.mcworld')

def publish_world(source,destination,receipt):
    from voxel_mapper.public_evidence import sha
    source,destination=Path(source),Path(destination)
    if receipt.get('archive_roundtrip_passed') is not True or receipt.get('output_sha256')!=sha(source):raise ValueError('Validated native world receipt is required before publishing')
    if destination.exists():raise ValueError('World destination already exists')
    temporary=destination.with_suffix(destination.suffix+'.partial')
    try:
        with source.open('rb') as src,temporary.open('xb') as target:shutil.copyfileobj(src,target)
        if sha(temporary)!=receipt['output_sha256']:raise ValueError('Published world copy failed integrity verification')
        temporary.replace(destination)
    finally:temporary.unlink(missing_ok=True)
    return destination

def worker(root,job_dir,request,events,cancel,pause,settings):
    from .acquisition import Acquisition
    from .backend_http import guard
    from .preview_stream import OverviewWriter,OVERVIEW_FORMAT
    from tools.generate_surveyed_park import NAMES
    root,job_dir=Path(root),Path(job_dir);job_dir.mkdir(parents=True,exist_ok=True)
    started=time.monotonic();seq=0;writer=None;event_lock=threading.Lock()
    manifest={'id':job_dir.name,'name':request.get('name','Studio area'),'request':request,'created':time.time(),'status':'running','backend_commit':SOURCE_COMMIT}
    def emit(kind,**payload):
        nonlocal seq
        with event_lock:
            seq+=1;event={'type':kind,'seq':seq,'job':job_dir.name,'elapsed':round(time.monotonic()-started,2),**payload}
            with (job_dir/'events.jsonl').open('a') as log:log.write(json.dumps(event)+'\n')
            events.put(event)
    def checkpoint():
        if pause.is_set():emit('paused',stage='Paused at a safe backend boundary')
        while pause.is_set():
            if cancel.wait(.1):raise Cancelled()
        if cancel.is_set():raise Cancelled()
    old=os.environ.get('OS_DATA_HUB_API_KEY')
    try:
        atomic_json(job_dir/'job.json',manifest);validate(request)
        status=capabilities()
        if not status['available']:raise ValueError('Full backend dependencies missing: '+', '.join(status['missing'])+'. Generation stopped; no legacy fallback was used.')
        import keyring
        key=keyring.get_password('VoxelMapperStudio','os-data-hub')
        if not key:raise ValueError('Save an OS key with OS Features (MasterMap) and OS NGD access before using the full backend')
        os.environ['OS_DATA_HUB_API_KEY']=key
        acquisition=Acquisition(root/'cache',settings,lambda usage:emit('usage',providers=usage,cached=False))
        import voxel_mapper.habitat_context as habitat_sources
        original_habitat_get=habitat_sources.requests.get
        def metered_habitat_get(*args,**kwargs):
            provider='natural-england'
            url=args[0] if args else kwargs.get('url','')
            if 'environment.data.gov.uk' in str(url):provider='ea-habitats'
            acquisition.reserve(provider,job_dir.name)
            return original_habitat_get(*args,**kwargs)
        habitat_sources.requests.get=metered_habitat_get
        original_habitat_post=habitat_sources.requests.post
        def metered_habitat_post(*args,**kwargs):
            acquisition.reserve('ea-lidar',job_dir.name)
            return original_habitat_post(*args,**kwargs)
        habitat_sources.requests.post=metered_habitat_post
        legend=[{'id':i+1,'kind':name,'name':name,'priority':0,'confidence':'see backend provenance'} for i,name in enumerate(NAMES)]
        def prepare_preview(shape,packed_dir):
            nonlocal writer
            try:
                import numpy as np
                with np.load(packed_dir/'park.npz',allow_pickle=False) as data:
                    ground=data['ground_y'];base=int(ground.min())-12;top=int(ground.max())
                    if 'guide_ride_y' in data:
                        rides=data['guide_ride_y'];valid=rides!=-32768
                        if valid.any():top=max(top,int(rides[valid].max()))
                    terrain_records=int((ground.astype(np.int32)-base+1).sum())
                writer=OverviewWriter(job_dir,legend,shape,ground_base_y=base,ground_top_y=top,terrain_records=terrain_records)
                emit('palette',palette=legend,preview_format=OVERVIEW_FORMAT,preview_kind=writer.info['preview_kind'],sample_extent_m=writer.info['sample_extent_m'],tile_size_m=writer.info['tile_size_m'],maximum_records=writer.info['maximum_records'],maximum_stream_records=writer.info['maximum_stream_records'],total_chunks=writer.info['total_chunks'],ground_base_y=writer.info.get('ground_base_y'),height_range=writer.info.get('height_range'))
                return writer
            except (OSError,ValueError):
                emit('preview_warning',message='Surface preview unavailable; native generation continues.')
                return None
        def prepare_terrain_preview(path,bounds):
            try:
                import base64
                import numpy as np
                import rasterio
                from rasterio.enums import Resampling
                with rasterio.open(path) as raster:
                    rows=min(128,raster.height);cols=min(128,raster.width)
                    height=raster.read(1,out_shape=(rows,cols),masked=True,resampling=Resampling.bilinear).astype(np.float32)
                values=np.asarray(height.filled(np.nan),dtype=np.float32)
                valid=np.isfinite(values)
                if not valid.any():raise ValueError('No valid elevation samples')
                values[~valid]=float(np.nanmin(values))
                # Native world y uses the backend's documented -32 m vertical offset.
                blocks=np.clip(np.rint(values)+32,-64,320).astype('<i2')
                emit('terrain_preview',rows=rows,cols=cols,width_m=bounds[2]-bounds[0],depth_m=bounds[3]-bounds[1],heights=base64.b64encode(blocks.tobytes()).decode('ascii'))
            except Exception:
                emit('preview_warning',message='Terrain preview unavailable; generation continues.')
        last_update=0.0;last_preview_region=None
        def blocks(cx,cz,volume,start,total,chunks):
            nonlocal last_update,writer,last_preview_region
            checkpoint()
            if writer is not None:
                region_key=(cx//4,cz//2)
                if region_key!=last_preview_region:
                    last_preview_region=region_key;gx,gz=region_key;chunk_cols=writer.width//16;chunk_rows=writer.height//16
                    cols=(chunk_cols+3)//4;rows=(chunk_rows+1)//2
                    width=min(4,chunk_cols-gx*4)*16;depth=min(2,chunk_rows-gz*2)*16
                    height=writer.info.get('height_range') or [-64,320]
                    display_col=gx if gz%2==0 else cols-1-gx
                    emit('preview_region',x=gx*64,z=gz*32,width=width,depth=depth,chunks=(width//16)*(depth//16),
                         index=gz*cols+display_col+1,total=cols*rows,layer='Generating live Minecraft chunks',
                         height_min=height[0],height_max=height[1],ride_height_max=height[1],preview_records=writer.count)
            if writer is not None:
                try:writer.write_native(cx,cz,volume,start)
                except (OSError,ValueError):
                    writer.close();writer=None
                    emit('preview_warning',message='Surface preview stopped; native generation continues.')
            now=time.monotonic()
            if now-last_update>=.1:
                emit('blocks',records=total,preview_records=writer.count if writer else 0,chunks_touched=chunks,features=None,rate=round(total/max(.001,now-started)))
                emit('export',chunks_written=chunks,blocks_written=total)
                last_update=now
        private_root=root/'private-backend'
        private_root.mkdir(parents=True,exist_ok=True,mode=0o700);private_root.chmod(0o700)
        private=private_root/job_dir.name;private.mkdir(mode=0o700)
        with guard(acquisition,job_dir.name,key,checkpoint) as transport:
            def guarded_checkpoint():transport.check();checkpoint()
            request['_reuse_landcover_cache']=bool(settings.get('cache',True))
            result,artifact=execute(request,private/'source',private/'generation',root/'backend-cache',emit,guarded_checkpoint,blocks,prepare_preview,prepare_terrain_preview)
            transport.check()
        if not result.get('archive_roundtrip_passed'):raise ValueError('Native archive validation failed')
        native=json.loads(artifact.with_suffix('.json').read_text());total=native['blocks']
        emit('blocks',records=total,preview_records=writer.count if writer else 0,chunks_touched=result['chunks'],features=None,rate=round(total/max(.001,time.monotonic()-started)))
        emit('export',chunks_written=result['chunks'],blocks_written=total)
        artifact=publish_world(artifact,job_dir/artifact.name,result)
        report={'voxel_records':total,'preview_records':writer.count if writer else 0,'preview_kind':writer.info['preview_kind'] if writer else 'unavailable','issues':[{'severity':'limitation','reason':reason} for reason in result['limitations']],'limitations':result['limitations'],'data_sources':{'natural_materials':result.get('procedural_material_mapping',{}),'hedgerows':result.get('hedgerow_geometry',{}),'habitats':result.get('uk_habitat_context',{}),'vegetation_context':result.get('ea_vegetation_context',{}),'inventory':result.get('uk_source_inventory',[])},'backend_report':str(private/'generation/private-export-report.json'),'source_commit':SOURCE_COMMIT}
        export_info={'path':str(artifact),'edition':'bedrock','target_version':'1.21.120','format':'bedrock-mcworld','archive_ok':True,'block_states_ok':True,'chunks_read_back':result['chunks'],'blocks_read_back':total,'valid':True}
        manifest.update(status='completed',report=report,blocks=total,export=export_info,elapsed=round(time.monotonic()-started,2))
        atomic_json(job_dir/'quality-report.json',report);atomic_json(job_dir/'export-validation.json',export_info)
        emit('complete',stage='Full backend native archive and voxel readback verified',report=report,path=str(job_dir),native_export=True,export=export_info)
    except Cancelled:manifest['status']='cancelled';emit('cancelled',stage='Cancelled; completed source files retained')
    except Exception as exc:
        manifest['status']='failed'
        message=safe_failure_message(exc,locals().get('key'))
        manifest['error']=message;emit('error',message=message)
    finally:
        if writer:writer.close()
        if old is None:os.environ.pop('OS_DATA_HUB_API_KEY',None)
        else:os.environ['OS_DATA_HUB_API_KEY']=old
        atomic_json(job_dir/'job.json',manifest)
