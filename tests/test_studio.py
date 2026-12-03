import json
import multiprocessing as mp
import queue
import sqlite3
import tempfile
import unittest
from pathlib import Path
from voxel_mapper.cli import build
from voxel_mapper.studio.acquisition import Acquisition, BudgetExceeded
from voxel_mapper.studio.jobs import worker, validate_request
from voxel_mapper.studio.exporters import Block, Validation, translate, export_validated, PendingNativeExporter

# Synthetic, metric test geometry only; never presented as real-world evidence.
def sample():
    return {"type":"FeatureCollection","features":[{"type":"Feature","id":"test-building","properties":{"kind":"building","height_m":3,"base_elevation_m":0,"source_id":"test"},"geometry":{"type":"Polygon","coordinates":[[[.0001,.0001],[.0003,.0001],[.0003,.0003],[.0001,.0003],[.0001,.0001]]]}}]}

def request():
    return {"name":"Test","bbox":[0,0,.0005,.0005],"layers":["building"],"edition":"java","sources":[{"id":"test","url":"https://example.org/test","license":"CC0 synthetic fixture"}]}

class BudgetTests(unittest.TestCase):
    def test_cache_does_not_reacquire_and_limits_survive_restart(self):
        with tempfile.TemporaryDirectory() as d:
            a=Acquisition(d,{"generation":1})
            self.assertEqual(a.cached('key',lambda:{"ok":True},'provider','job'),({"ok":True},False))
            a=Acquisition(d,{"generation":1})
            self.assertEqual(a.cached('key',lambda:self.fail('cache missed'),'provider','job'),({"ok":True},True))
            with self.assertRaises(BudgetExceeded):a.reserve('provider','job')
            self.assertEqual(a.usage('job'),{'provider':1})

    def test_budget_counts_retries_and_providers_together(self):
        with tempfile.TemporaryDirectory() as d:
            a=Acquisition(d,{"daily":1})
            a.reserve('first','a')
            with self.assertRaises(BudgetExceeded):a.reserve('second','b')

    def test_failed_attempt_is_counted(self):
        with tempfile.TemporaryDirectory() as d:
            a=Acquisition(d,{"retries":1})
            def bad():raise ValueError('unavailable')
            with self.assertRaises(ValueError):a.cached('bad',bad,'provider','job')
            self.assertEqual(a.usage('job'),{'provider':2})

class JobTests(unittest.TestCase):
    def test_worker_events_match_artifact_and_provenance(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); fixture=root/'fixture.json';fixture.write_text(json.dumps(sample()))
            q=queue.Queue();ctx=mp.get_context('spawn')
            worker(root,root/'job',request(),q,ctx.Event(),ctx.Event(),{},fixture)
            events=[]
            while not q.empty():events.append(q.get())
            self.assertEqual(events[-1]['type'],'complete')
            records=[json.loads(line) for line in (root/'job/voxels.jsonl').read_text().splitlines()]
            batches=[e for e in events if e['type']=='blocks']
            from voxel_mapper.studio.preview_stream import RECORD
            data=(root/'job/placements.bin').read_bytes()
            self.assertEqual(len(data)//RECORD.size,len(records))
            self.assertEqual([r[:3] for r in RECORD.iter_unpack(data)],[(r['x'],r['y'],r['z']) for r in records])
            self.assertEqual(batches[-1]['records'],len(records))
            self.assertTrue(all(r['source']=='test' for r in records))
            self.assertEqual(json.loads((root/'job/job.json').read_text())['status'],'completed')
            self.assertFalse(events[-1]['native_export'])

    def test_spawned_worker(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fixture=root/'fixture.json';fixture.write_text(json.dumps(sample()))
            ctx=mp.get_context('spawn');q=ctx.Queue();cancel=ctx.Event();pause=ctx.Event();p=ctx.Process(target=worker,args=(d,str(root/'job'),request(),q,cancel,pause,{},str(fixture)))
            p.start();events=[]
            while True:
                try:e=q.get(timeout=15)
                except queue.Empty:p.terminate();self.fail('Worker did not finish')
                events.append(e)
                if e['type'] in ('complete','error','cancelled'):break
            p.join(10)
            self.assertEqual(p.exitcode,0)
            self.assertEqual(events[-1]['type'],'complete')
            q.close()

    def test_cancellation_is_never_success(self):
        with tempfile.TemporaryDirectory() as d:
            ctx=mp.get_context('spawn');cancel=ctx.Event();cancel.set();q=queue.Queue()
            worker(d,Path(d)/'job',request(),q,cancel,ctx.Event(),{})
            self.assertEqual(q.get()['type'],'cancelled')
            self.assertEqual(json.loads((Path(d)/'job/job.json').read_text())['status'],'cancelled')

    def test_invalid_selection_is_rejected_before_acquisition(self):
        for bbox in ([0,0,1,1],[0,0,float('nan'),1],[1,1,0,0]):
            with self.assertRaises(ValueError):validate_request({**request(),'bbox':bbox})

    def test_callback_does_not_change_engine_output(self):
        r=request();config={'bbox':r['bbox'],'sources':r['sources']}
        with tempfile.TemporaryDirectory() as a,tempfile.TemporaryDirectory() as b:
            build(config,sample(),Path(a))
            batches=[];build(config,sample(),Path(b),lambda blocks,count:batches.extend(blocks))
            self.assertEqual((Path(a)/'voxels.jsonl').read_bytes(),(Path(b)/'voxels.jsonl').read_bytes())
            self.assertEqual(len(batches),len((Path(a)/'voxels.jsonl').read_text().splitlines()))

class ExportTests(unittest.TestCase):
    def test_unsupported_translation_is_rejected(self):
        with self.assertRaises(ValueError):translate(Block(0,0,0,'stairs'), 'java')
        with self.assertRaises(ValueError):translate(Block(0,0,0,'stone',(('unknown','true'),)), 'bedrock')

    def test_validation_failure_cannot_report_success(self):
        class Broken:
            def write(self,blocks,path):return path
            def validate(self,path):return Validation(True,0,True)
        with self.assertRaises(ValueError):export_validated(Broken(),[],Path('unused'))
        with self.assertRaises(NotImplementedError):export_validated(PendingNativeExporter('java'),[],Path('unused'))

class OsmMapTests(unittest.TestCase):
    def test_native_nodes_preserve_feature_identity(self):
        from voxel_mapper.studio.acquisition import parse_osm_map
        xml=b'<osm><node id="1" lat="0" lon="0"/><node id="2" lat="0" lon=".001"/><way id="42"><nd ref="1"/><nd ref="2"/><tag k="highway" v="footway"/></way></osm>'
        collection,raw,skipped=parse_osm_map(xml)
        self.assertEqual(collection['features'][0]['id'],'osm/way/42')
        self.assertEqual(collection['features'][0]['properties']['source_id'],'osm')
        self.assertEqual(raw['original_xml'],xml.decode())
        self.assertEqual(skipped,[])

    def test_unresolved_nodes_are_not_silently_dropped(self):
        from voxel_mapper.studio.acquisition import parse_osm_map
        with self.assertRaises(ValueError):parse_osm_map(b'<osm><way id="1"><nd ref="missing"/></way></osm>')

class PauseTests(unittest.TestCase):
    def test_pause_acknowledgement_and_resume_in_spawned_worker(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fixture=root/'fixture.json';fixture.write_text(json.dumps(sample()))
            ctx=mp.get_context('spawn');q=ctx.Queue();cancel=ctx.Event();pause=ctx.Event();pause.set()
            process=ctx.Process(target=worker,args=(d,str(root/'job'),request(),q,cancel,pause,{},str(fixture)))
            process.start()
            try:
                first=q.get(timeout=15)
                self.assertEqual(first['type'],'paused')
                self.assertTrue(process.is_alive())
                pause.clear()
                self.assertEqual(q.get(timeout=15)['type'],'resumed')
                while True:
                    event=q.get(timeout=15)
                    if event['type'] in ('complete','error','cancelled'):break
                self.assertEqual(event['type'],'complete')
                process.join(10)
                self.assertEqual(process.exitcode,0)
            finally:
                if process.is_alive():process.terminate();process.join(5)
                q.close()


class NativeJobTests(unittest.TestCase):
    def test_java_export_is_completed_only_after_native_readback(self):
        from voxel_mapper.studio.java_export import JavaExporter
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fixture=root/'fixture.json';fixture.write_text(json.dumps(sample()))
            q=queue.Queue();ctx=mp.get_context('spawn')
            worker(root,root/'job',{**request(),'export_format':'java-zip'},q,ctx.Event(),ctx.Event(),{},fixture)
            events=[]
            while not q.empty():events.append(q.get())
            final=events[-1]
            self.assertEqual(final['type'],'complete',final)
            self.assertTrue(final['native_export'])
            self.assertTrue(final['export']['block_states_ok'])
            self.assertGreater(final['export']['chunks_read_back'],0)
            self.assertGreater(final['export']['blocks_read_back'],0)
            self.assertTrue(JavaExporter().validate(Path(final['export']['path'])).valid)
            manifest=json.loads((root/'job/job.json').read_text())
            self.assertEqual(manifest['status'],'completed')
            self.assertEqual(manifest['export'],final['export'])

    def test_bedrock_native_request_rejected_before_network(self):
        with self.assertRaises(ValueError):validate_request({**request(),'edition':'bedrock','export_format':'bedrock'})
        with self.assertRaises(ValueError):validate_request({**request(),'edition':'bedrock','export_format':'java-zip'})

    def test_validation_failure_keeps_evidence_without_publishing_world(self):
        from unittest.mock import patch
        from voxel_mapper.studio.exporters import Validation
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fixture=root/'fixture.json';fixture.write_text(json.dumps(sample()))
            q=queue.Queue();ctx=mp.get_context('spawn')
            with patch('voxel_mapper.studio.java_export.JavaExporter.validate',return_value=Validation(False,0,False,('Readback failed',))):
                worker(root,root/'job',{**request(),'export_format':'java-zip'},q,ctx.Event(),ctx.Event(),{},fixture)
            events=[]
            while not q.empty():events.append(q.get())
            self.assertEqual(events[-1]['type'],'error')
            self.assertFalse(any(e['type']=='complete' for e in events))
            self.assertFalse((root/'job/java-world.zip').exists())
            self.assertTrue((root/'job/quality-report.json').exists())
            self.assertEqual(json.loads((root/'job/job.json').read_text())['status'],'failed')
