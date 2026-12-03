"""Opt-in genuine OS data check. Downloads Terrain 50 once, then verifies reuse."""
import json
import sys
from pathlib import Path
from queue import Queue
from threading import Event
from voxel_mapper.studio.jobs import worker

root=Path(sys.argv[1]);root.mkdir(parents=True,exist_ok=True)
request={'bbox':[-1.811,53.348,-1.8105,53.3483],'name':'Measured Mam Tor terrain check',
         'layers':['terrain'],'edition':'java','export_format':'java-zip'}
for job in ('000000000001','000000000002'):
    worker(root,root/'worlds'/job,request,Queue(),Event(),Event(),{'generation':10,'daily':20,'retries':0})
    result=json.loads((root/'worlds'/job/'job.json').read_text())
    if result['status']!='completed':raise RuntimeError(result.get('error','Generation failed'))
    assert result['export']['block_states_ok'] and result['export']['blocks_read_back']>0
    source=next(s for s in result['report']['sources'] if s['id']=='terrain')
    records=[json.loads(line) for line in (root/'worlds'/job/'voxels.jsonl').read_text().splitlines()]
    heights=[r['y'] for r in records if r['kind']=='terrain']
    from voxel_mapper.studio.acquisition import Acquisition
    usage=Acquisition(root/'cache').usage(job)
    if job.endswith('2'):assert not usage,'Second generation reacquired unchanged elevation'
    print(json.dumps({'job':job,'source':source,'surface_min':min(heights),'surface_max':max(heights),
                     'blocks':result['export']['blocks_read_back'],'requests':usage,'validated':True}),flush=True)
