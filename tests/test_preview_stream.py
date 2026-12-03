import base64
import json
import multiprocessing as mp
import queue
import tempfile
import unittest
from pathlib import Path
from voxel_mapper.studio.preview_stream import PlacementWriter, RECORD, read_page, metadata
from voxel_mapper.studio.jobs import worker

class PreviewStreamTests(unittest.TestCase):
    def test_full_generation_exceeds_old_cap_and_replays_every_record(self):
        from test_studio import sample,request
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);features=sample();features['features'][0]['properties']['height_m']=200
            fixture=root/'fixture.json';fixture.write_text(json.dumps(features))
            ctx=mp.get_context('spawn');events=queue.Queue()
            worker(root,root/'job',request(),events,ctx.Event(),ctx.Event(),{},fixture)
            received=[]
            while not events.empty():received.append(events.get())
            self.assertEqual(received[-1]['type'],'complete',received[-1])
            count=received[-1]['report']['voxel_records'];self.assertGreater(count,100000)
            self.assertEqual(metadata(root/'job')['records'],count)
            self.assertTrue(all('blocks' not in e for e in received if e['type']=='blocks'))
            rows=[];offset=0
            while offset<count:
                page=read_page(root/'job',offset);rows.extend(RECORD.iter_unpack(base64.b64decode(page['data'])));offset+=page['count']
            original=[json.loads(line) for line in (root/'job/voxels.jsonl').read_text().splitlines()]
            self.assertEqual([row[:3] for row in rows],[(r['x'],r['y'],r['z']) for r in original])
            self.assertEqual(received[-2]['records'] if received[-2]['type']=='blocks' else count,count)

    def test_live_page_visibility_and_pause_do_not_require_a_viewer(self):
        with tempfile.TemporaryDirectory() as d:
            writer=PlacementWriter(d)
            try:
                for i in range(3):writer.write([{'x':i,'y':0,'z':0,'kind':'building'}])
                page=read_page(d,1,1);self.assertEqual(page['count'],1);self.assertEqual(page['available'],3)
                self.assertEqual(next(RECORD.iter_unpack(base64.b64decode(page['data'])))[:3],(1,0,0))
            finally:writer.close()
            self.assertEqual(read_page(d,3)['count'],0)
            for offset,limit in ((-1,1),(0,5000),(True,10)):
                with self.assertRaises(ValueError):read_page(d,offset,limit)
