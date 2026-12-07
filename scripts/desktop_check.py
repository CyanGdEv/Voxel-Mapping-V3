"""Optional Qt integration check; --live exercises public search and generation.

Run after frontend build. A real display or QT_QPA_PLATFORM=offscreen is required.
For CI software WebGL use the Chromium flags documented in docs/STUDIO.md.
"""
import argparse
import json
import sys
import tempfile
import time
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from voxel_mapper.studio.desktop import Window, LocalPage


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--live',action='store_true')
    parser.add_argument('--export',action='store_true',help='Verify native export in live mode')
    parser.add_argument('--edition',choices=('java','bedrock'),default='java')
    parser.add_argument('--artifacts',type=Path,default=Path(tempfile.mkdtemp(prefix='voxel-desktop-')))
    args=parser.parse_args()
    args.artifacts.mkdir(parents=True,exist_ok=True)
    app=QApplication([])
    window=Window(args.artifacts/'app-data',Path(__file__).resolve().parents[1]/'studio/frontend/dist')
    window.resize(1440,1080)
    window.show()
    errors=[]
    def console(self,level,message,line,source):
        if level == LocalPage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
            errors.append(message)
    LocalPage.javaScriptConsoleMessage=console
    state={'stage':'load','started':time.monotonic(),'busy':False}
    result={'passed':False}
    def finish(error=None):
        timer.stop()
        result.update(passed=not error,error=error,console_errors=errors)
        window.grab().save(str(args.artifacts/'desktop.png'))
        (args.artifacts/'desktop-check.json').write_text(json.dumps(result,indent=2))
        print(json.dumps(result,indent=2),flush=True)
        window.close()
        app.quit()
    def poll():
        if time.monotonic()-state['started']>150:
            finish('Timed out at '+state['stage']);return
        if state['busy']:return
        state['busy']=True
        script='''JSON.stringify({bridge:document.querySelector('#connection')?.textContent,
          results:document.querySelectorAll('[data-result]').length,
          status:document.querySelector('#job-status')?.textContent,
          records:document.querySelector('#records')?.textContent,
          canvas:document.querySelectorAll('#viewport canvas').length,
          view:document.querySelector('#viewport')?.dataset,
          toast:document.querySelector('#toast')?.textContent})'''
        def observed(raw):
            state['busy']=False
            if not raw:return
            info=json.loads(raw)
            if state['stage']=='load' and info.get('bridge')=='Desktop engine connected':
                window.page.runJavaScript("document.querySelector('#finish-setup').click()")
                if args.edition=='bedrock':
                    window.page.runJavaScript("document.querySelector('[data-edition=bedrock]').click()")
                if not args.export:
                    window.page.runJavaScript("document.querySelector('#export-format').value='voxels'")
                if not args.live:
                    result.update(info);finish();return
                state['stage']='search'
                window.page.runJavaScript("document.querySelector('#query').value='Elizabeth Tower';document.querySelector('#search-form').requestSubmit()")
            elif state['stage']=='search' and info.get('results'):
                window.page.runJavaScript("document.querySelector('[data-result]').click()")
                state['stage']='draw';state['draw_after']=time.monotonic()+1
            elif state['stage']=='draw' and time.monotonic()>state['draw_after']:
                window.page.runJavaScript('''document.querySelector('#draw').click();
                  {const map=document.querySelector('#map'),r=map.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;
                  map.dispatchEvent(new MouseEvent('mousedown',{bubbles:true,clientX:x-90,clientY:y-70,button:0,buttons:1}));
                  map.dispatchEvent(new MouseEvent('mousemove',{bubbles:true,clientX:x+90,clientY:y+70,button:0,buttons:1}));
                  map.dispatchEvent(new MouseEvent('mouseup',{bubbles:true,clientX:x+90,clientY:y+70,button:0}));}
                  document.querySelector('#world-name').value='Desktop real-data pilot';document.querySelector('#generate').click();''')
                state['stage']='generate'
            elif state['stage']=='generate' and info.get('status') in ('COMPLETE','ERROR','CANCELLED'):
                result.update(info)
                if info['status']!='COMPLETE':finish('Generation failed: '+str(info));return
                reports=sorted((args.artifacts/'app-data/worlds').glob('*/quality-report.json'),key=lambda path:path.stat().st_mtime,reverse=True)
                report=json.loads(reports[0].read_text()) if reports else {}
                result['actual_voxel_records']=report.get('voxel_records',0)
                if not report.get('voxel_records') or int(info['records'].replace(',',''))!=report['voxel_records']:
                    finish('Displayed counter differs from actual artifact');return
                if args.export:
                    from zipfile import ZipFile
                    if args.edition=='bedrock':
                        from voxel_mapper.studio.bedrock_export import BedrockExporter as Exporter
                        filename='bedrock-world.mcworld'
                    else:
                        from voxel_mapper.studio.java_export import JavaExporter as Exporter
                        filename='java-world.zip'
                    archive=reports[0].parent/filename
                    validation=Exporter().validate(archive)
                    result['native_export']={'path':str(archive),'chunks':validation.chunks_read_back,'blocks':validation.blocks_read_back}
                    if not validation.valid:
                        finish('Native export failed validation: '+str(validation.errors));return
                if info['canvas']!=1:
                    finish('WebGL preview unavailable');return
                state['stage']='visualize'
                state['finish_at']=time.monotonic()+5
            elif state['stage']=='visualize' and time.monotonic()>state['finish_at'] and info.get('view',{}).get('caughtUp')=='true':
                result['construction']=info['view']
                if int(info['view']['played'])!=result['actual_voxel_records']:
                    finish('Construction viewer omitted records');return
                if args.export and int(info['view']['worldBlocks'])!=result['native_export']['blocks']:
                    finish('Construction viewer differs from exported world');return
                finish()
        window.page.runJavaScript(script,observed)
    timer=QTimer();timer.timeout.connect(poll);timer.start(300)
    app.exec()
    return 0 if result['passed'] else 1

if __name__=='__main__':
    sys.exit(main())
