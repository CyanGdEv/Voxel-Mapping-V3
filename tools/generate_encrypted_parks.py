"""Headless full-backend generation; publish authenticated ciphertext only."""
import argparse,io,json,os,sys,tempfile,threading,time,zipfile,traceback,hashlib,shutil
from urllib.parse import urlsplit
from pathlib import Path
from unittest.mock import patch
from tools import build_os_park as engine
from tools.os_export_crypto import encrypt,decrypt,MAX_BYTES


def run(park,source,output,**kwargs):
    from voxel_mapper.studio.phase55 import FLAGS
    from voxel_mapper.studio.phase55_native import export
    from voxel_mapper.studio.bedrock_storage import require_storage
    from voxel_mapper.acquisition import ensure_ea_grid
    from voxel_mapper.natural_materials import enrich_pack,compose_with_hedges
    from tools import generate_surveyed_park as composer
    datum=source/'datum';datum.mkdir()
    if ensure_ea_grid(datum)['status']!='downloaded':
        raise ValueError('Accurate OSTN15 datum grid required')
    # Establish complete public elevation before consuming premium OS quota.
    progress=kwargs.get('progress',lambda stage:None)
    staged=os.environ.get('EA_TERRAIN_INPUTS')
    provenance=json.loads((Path(staged)/'provenance.json').read_text()) if staged else None
    for surface in (False,True):
        stage='ea_dsm' if surface else 'ea_dtm'
        progress(stage+'_start')
        if staged:
            from voxel_mapper.public_elevation_cache import validate_grid
            name=park+('-dsm.tif' if surface else '-dtm.tif')
            row=next(row for row in provenance['files'] if row['file']==name)
            bounds=engine.PARKS[park]['bounds_bng']
            raster=Path(staged)/name
            if row['bounds_bng']!=bounds or row['surface'] is not surface or hashlib.sha256(raster.read_bytes()).hexdigest()!=row['sha256']:
                raise ValueError('Staged terrain identity or checksum differs')
            validate_grid(raster,bounds,surface)
            shutil.copyfile(raster,source/('ea-dsm.tif' if surface else 'ea-dtm.tif'))
        else:
            engine.elevation(engine.PARKS[park]['bounds_bng'],source,surface)
        progress(stage+'_end')
    original_prepare=engine.prepare
    original_volume=composer.chunk_volume
    def prepare(src,packed):
        original_prepare(src,packed)
        enrich_pack(src,packed)
        return json.loads((packed/'park.json').read_text())
    def volume(arrays,cx,cz,base):
        return compose_with_hedges(original_volume,arrays,cx,cz,base)
    def reference(path):
        require_storage()
        return path
    with patch.object(engine,'prepare',prepare),patch.object(engine,'export',export),patch.object(engine,'make_reference',reference),patch.object(composer,'chunk_volume',volume):
        result=engine.run(park,source,output,fetch_os=True,trees_enabled=True,**FLAGS,**kwargs)
    if provenance:
        result['staged_public_terrain']=provenance
        (output/'private-export-report.json').write_text(json.dumps(result,indent=2))
    return result

def quiet_build(park,source,output,**kwargs):
    # Suppress native/library output at FD level as well as Python messages.
    # Public CI only emits controlled status; never include exceptions/URLs.
    sys.stdout.flush();sys.stderr.flush()
    stdout=os.dup(1);stderr=os.dup(2)
    started=time.monotonic()
    allowed={'base_acquisition','base_acquisition_complete','supplement_acquisition','supplement_acquisition_complete','reconstruction','source_audit','native_reference','native_compose_encode','archive_roundtrip','full_voxel_readback','verified'}
    from voxel_mapper.ngd_park import ROLES
    sources={'os_mastermap','ea_dtm','ea_dsm','os_ngd','material_evidence','bathymetry','osm_guides','lidar_intensity','overture_surfaces','geograph_metadata','expanded_lidar'}|{'ngd_'+role for role in ROLES}
    allowed.update(name+suffix for name in sources for suffix in ('_start','_end'))
    allowed.update({'native_chunks_checkpoint','readback_chunks_checkpoint'})
    stop=threading.Event();lock=threading.Lock();active=set();last=['starting']
    def log(message):
        os.write(stdout,(message+' | elapsed '+str(int(time.monotonic()-started))+'s\n').encode('ascii'))
    def progress(stage):
        if stage not in allowed:return
        with lock:
            if stage.endswith('_start'):active.add(stage[:-6])
            elif stage.endswith('_end'):active.discard(stage[:-4])
            last[0]=stage
            log('Stage: '+stage)
    def heartbeat():
        while not stop.wait(60):
            with lock:
                log('Heartbeat: last='+last[0]+' | active_sources='+(','.join(sorted(active)) or 'none'))
    thread=threading.Thread(target=heartbeat,daemon=True)
    try:
        with open(os.devnull,"wb") as null:
            os.dup2(null.fileno(),1);os.dup2(null.fileno(),2)
            thread.start()
            try:
                return run(park,source,output,progress=progress,**kwargs)
            finally:
                stop.set();thread.join()
                sys.stdout.flush();sys.stderr.flush()
    finally:
        os.dup2(stdout,1);os.dup2(stderr,2);os.close(stdout);os.close(stderr)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--park',choices=engine.PARKS,required=True)
    p.add_argument('--encrypted',type=Path,required=True)
    a=p.parse_args()
    os.umask(0o077)
    key=os.environ.get('OS_DATA_HUB_API_KEY','')
    password=os.environ.get('OS_WORLD_EXPORT_PASSPHRASE') or key
    if not key or len(password)<20:
        sys.exit('Missing OS secret or insufficient encryption passphrase; no requests made.')
    if a.encrypted.exists():sys.exit('Output already exists.')
    with tempfile.TemporaryDirectory(dir=os.environ.get('RUNNER_TEMP')) as tmp:
        root=Path(tmp);source=root/'source';source.mkdir()
        try:
            report=quiet_build(a.park,source,root/'output')
            if report.get('archive_roundtrip_passed') is not True or report.get('trees_enabled') is not True or report['paving_audit']['missing_os_paving_cells']!=0:
                raise ValueError('Export validation failed')
            bundle=io.BytesIO()
            with zipfile.ZipFile(bundle,'w',zipfile.ZIP_DEFLATED) as z:
                for name in (a.park+'-os.mcworld','private-export-report.json','construction-guides.npz','construction-guides.json','material-coverage.npz','material-preview.png'):
                    path=root/'output'/name
                    if path.exists():z.write(path,name)
            clear=bundle.getvalue()
            if len(clear)>MAX_BYTES:raise ValueError('Export exceeds encryption budget')
            ciphertext=encrypt(clear,password)
            if decrypt(ciphertext,password)!=clear:raise ValueError('Encryption verification failed')
            a.encrypted.parent.mkdir(parents=True,exist_ok=True)
            with a.encrypted.open('xb') as out:out.write(ciphertext)
        except Exception as exc:
            response=getattr(exc,'response',None)
            status=getattr(response,'status_code',None)
            host=urlsplit(getattr(response,'url','')).hostname
            provider=host if host in {'environment.data.gov.uk','api.os.uk','cdn.proj.org'} else 'withheld'
            print('Generation failed ('+type(exc).__name__+'); HTTP status='+str(status)+'; provider='+str(provider),flush=True)
            # Static code locations only: never log exception text, URLs, locals or source data.
            for frame in traceback.extract_tb(exc.__traceback__):
                if '/tools/' in frame.filename or '/voxel_mapper/' in frame.filename:
                    print('Code location: '+Path(frame.filename).name+':'+str(frame.lineno),flush=True)
            sys.exit(1)
    print('Native readback, paving coverage, tree enablement and encryption verified. Temporary plaintext removed.',flush=True)

if __name__=='__main__':main()
