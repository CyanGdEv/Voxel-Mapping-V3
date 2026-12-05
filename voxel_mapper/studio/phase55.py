"""Desktop orchestration of the pinned Phase 55 backend. No coarse fallback."""
import hashlib
import importlib.util
import json
import math
import os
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
    return {'backend':'phase55','source_commit':SOURCE_COMMIT,'available':not missing,'missing':missing,'resolution_m':1,'sources':['EA DTM 1m','EA DSM 1m','EA LiDAR','OS MasterMap','OS NGD'],'native_target':'Bedrock 1.21.120','client_parity_verified':False}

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

def execute(request,source,output,cache,emit,checkpoint,on_blocks=None,on_preview_grid=None):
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
    def native(*args,**kwargs):
        if on_preview_grid is not None:
            on_preview_grid(json.loads((Path(args[0])/'park.json').read_text())['shape'])
        return export(*args,**kwargs,checkpoint=checkpoint,on_blocks=on_blocks)
    def reference(path):
        from .bedrock_storage import require_storage
        require_storage();return path
    from .python_worker import frozen_scripts
    with frozen_scripts(),patch.dict(engine.PARKS,{profile:config}),patch.object(engine,'export',native),patch.object(engine,'make_reference',reference):
        result=engine.run(profile,source,output,fetch_os=True,progress=stage,
                          public_elevation_cache=cache/'ea'/hashlib.sha256(json.dumps(bounds).encode()).hexdigest(),
                          public_lidar_cache=cache/'lidar',**FLAGS)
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
        legend=[{'id':i+1,'kind':name,'name':name,'priority':0,'confidence':'see backend provenance'} for i,name in enumerate(NAMES)]
        def prepare_preview(shape):
            nonlocal writer
            try:
                writer=OverviewWriter(job_dir,legend,shape)
                emit('palette',palette=legend,preview_format=OVERVIEW_FORMAT,preview_kind=writer.info['preview_kind'],sample_extent_m=writer.info['sample_extent_m'],tile_size_m=writer.info['tile_size_m'],maximum_records=writer.info['maximum_records'],total_chunks=writer.info['total_chunks'])
            except (OSError,ValueError):
                emit('preview_warning',message='Surface preview unavailable; native generation continues.')
        last_update=0.0
        def blocks(cx,cz,volume,start,total,chunks):
            nonlocal last_update,writer
            checkpoint()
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
            result,artifact=execute(request,private/'source',private/'generation',root/'backend-cache',emit,guarded_checkpoint,blocks,prepare_preview)
            transport.check()
        if not result.get('archive_roundtrip_passed'):raise ValueError('Native archive validation failed')
        native=json.loads(artifact.with_suffix('.json').read_text());total=native['blocks']
        emit('blocks',records=total,preview_records=writer.count if writer else 0,chunks_touched=result['chunks'],features=None,rate=round(total/max(.001,time.monotonic()-started)))
        emit('export',chunks_written=result['chunks'],blocks_written=total)
        artifact=publish_world(artifact,job_dir/artifact.name,result)
        report={'voxel_records':total,'preview_records':writer.count if writer else 0,'preview_kind':'whole_area_overview','issues':[{'severity':'limitation','reason':reason} for reason in result['limitations']],'limitations':result['limitations'],'backend_report':str(private/'generation/private-export-report.json'),'source_commit':SOURCE_COMMIT}
        export_info={'path':str(artifact),'edition':'bedrock','target_version':'1.21.120','format':'bedrock-mcworld','archive_ok':True,'block_states_ok':True,'chunks_read_back':result['chunks'],'blocks_read_back':total,'valid':True}
        manifest.update(status='completed',report=report,blocks=total,export=export_info,elapsed=round(time.monotonic()-started,2))
        atomic_json(job_dir/'quality-report.json',report);atomic_json(job_dir/'export-validation.json',export_info)
        emit('complete',stage='Full backend native archive and voxel readback verified',report=report,path=str(job_dir),native_export=True,export=export_info)
    except Cancelled:manifest['status']='cancelled';emit('cancelled',stage='Cancelled; completed source files retained')
    except Exception as exc:
        manifest['status']='failed'
        message=str(exc) if isinstance(exc,ValueError) and not ('key' in locals() and key and key in str(exc)) else 'Full backend failed. No reduced-quality fallback or successful export was reported.'
        manifest['error']=message;emit('error',message=message)
    finally:
        if writer:writer.close()
        if old is None:os.environ.pop('OS_DATA_HUB_API_KEY',None)
        else:os.environ['OS_DATA_HUB_API_KEY']=old
        atomic_json(job_dir/'job.json',manifest)
