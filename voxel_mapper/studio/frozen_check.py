"""Offline executable check: packaged Qt assets, QWebChannel, spawned workers,
and actual Java/Bedrock native exports. Synthetic geometry is labelled as such.
This is a packaging diagnostic, never user-facing reconstruction progress.
"""
import json
import multiprocessing as mp
import queue
import sys
import tempfile
import time
from pathlib import Path
from .jobs import worker


def _worker_check(root,edition):
    fixture=root/'synthetic-fixture.geojson'
    fixture.write_text(json.dumps({'type':'FeatureCollection','features':[{
        'type':'Feature','id':'synthetic-building','properties':{
            'kind':'building','source_id':'synthetic','height_m':3,'base_elevation_m':0},
        'geometry':{'type':'Polygon','coordinates':[[[.0001,.0001],[.0003,.0001],[.0003,.0003],[.0001,.0003],[.0001,.0001]]]}
    }]}),encoding='utf-8')
    request={'name':'Synthetic packaging diagnostic','bbox':[0,0,.0005,.0005],
        'layers':['building'],'edition':edition,
        'export_format':'java-zip' if edition=='java' else 'bedrock-mcworld',
        'sources':[{'id':'synthetic','url':'https://example.org/synthetic-packaging-test','license':'CC0 synthetic geometry'}]}
    ctx=mp.get_context('spawn');events=ctx.Queue();cancel=ctx.Event();pause=ctx.Event()
    process=ctx.Process(target=worker,args=(str(root),str(root/edition),request,events,cancel,pause,{},str(fixture)))
    process.start()
    try:
        deadline=time.monotonic()+90;terminal=None
        while time.monotonic()<deadline:
            try:event=events.get(timeout=1)
            except queue.Empty:
                if not process.is_alive():raise RuntimeError(f'{edition} frozen worker exited without completion')
                continue
            if event['type'] in ('complete','cancelled','error'):
                terminal=event;break
        if not terminal or terminal['type']!='complete' or not terminal['native_export']:
            raise RuntimeError(f'{edition} frozen worker failed: {terminal}')
        process.join(10)
        if process.exitcode!=0:raise RuntimeError(f'{edition} worker exit code: {process.exitcode}')
        result=terminal['export']
        if not result['archive_ok'] or not result['block_states_ok'] or not result['chunks_read_back'] or not result['blocks_read_back']:
            raise RuntimeError('Frozen native export did not pass readback')
        return {'edition':edition,'chunks':result['chunks_read_back'],'blocks':result['blocks_read_back'],'passed':True}
    finally:
        if process.is_alive():cancel.set();process.join(2)
        if process.is_alive():process.terminate();process.join(5)
        events.close()


def _qt_check(root):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from .desktop import Window
    assets=Path(__file__).parent/'web'
    if not (assets/'index.html').is_file():raise RuntimeError('Packaged frontend assets are missing')
    app=QApplication.instance() or QApplication([])
    app.setApplicationName('VoxelMapperStudioPackagingCheck')
    window=Window(root/'qt-state',assets)
    # No remote imagery or provider access is necessary to test the bundled shell.
    from PySide6.QtWebEngineCore import QWebEngineSettings
    window.view.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls,False)
    window.show()
    result={'passed':False,'error':'Qt bridge did not initialise'}
    def poll():
        window.page.runJavaScript("document.querySelector('#connection')?.textContent",observed)
    def observed(value):
        if value=='Desktop engine connected':
            timer.stop()
            window.shell.navigate('library')
            QTimer.singleShot(350,check_native_navigation)
    def check_native_navigation():
        window.page.runJavaScript("document.documentElement.classList.contains('native-shell') && !document.querySelector('#page-library').classList.contains('hidden')",native_observed)
    def native_observed(value):
        if value is True and window.shell.buttons['library'].isChecked():
            result.update(passed=True,bridge='Desktop engine connected',native_navigation=True);result.pop('error',None)
        else:result['error']='Native workspace navigation did not reach embedded workspace'
        window.close();app.quit()
    timer=QTimer();timer.timeout.connect(poll);timer.start(300)
    QTimer.singleShot(30000,app.quit)
    app.exec();timer.stop();window.close()
    if not result['passed']:raise RuntimeError(result['error'])
    return result


def main(report_path):
    report_path=Path(report_path).resolve()
    result={'frozen':bool(getattr(sys,'frozen',False)),'platform':sys.platform,'passed':False,
            'test_data':'Synthetic packaging diagnostic; no real-world accuracy claim'}
    try:
        from .bedrock_storage import require_storage
        require_storage()
        with tempfile.TemporaryDirectory(prefix='voxel-frozen-check-') as temp:
            root=Path(temp)
            result['exports']=[_worker_check(root,edition) for edition in ('java','bedrock')]
            from .phase55 import capabilities
            if capabilities()['available']:
                from .phase55_check import check
                result['full_backend']=check(root/'full-backend')
            result['desktop']=_qt_check(root)
        result['passed']=True
    except BaseException as exc:
        result['error']=f'{type(exc).__name__}: {exc}'
    report_path.parent.mkdir(parents=True,exist_ok=True)
    report_path.write_text(json.dumps(result,indent=2),encoding='utf-8')
    return 0 if result['passed'] else 1
