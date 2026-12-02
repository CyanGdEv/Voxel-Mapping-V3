"""Bedrock tests use real native storage when the optional package is installed."""
import io
import json
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
import nbtlib as nbt
from voxel_mapper.studio.exporters import Block, Validation, export_validated
from voxel_mapper.studio.bedrock_palette import translate_state, state, verify_native, BLOCK_VERSION
from voxel_mapper.studio.bedrock_codec import encode_subchunk, decode_subchunk, serialize_state, height_biomes
from voxel_mapper.studio.bedrock_export import BedrockExporter, chunk_prefix
from voxel_mapper.studio.bedrock_storage import Database, available, StorageError

HAS_STORAGE=available()

class BedrockCodecTests(unittest.TestCase):
    def test_direction_translation_and_lossy_states_are_explicit(self):
        for direction,number in {'east':0,'west':1,'south':2,'north':3}.items():
            value=translate_state('oak_stairs',(('facing',direction),('half','top')))[0]
            self.assertEqual(value.typed()['weirdo_direction'],{'type':'int','value':number})
            self.assertEqual(value.typed()['upside_down_bit'],{'type':'byte','value':1})
        for name,properties in [('oak_stairs',(('shape','inner_left'),)),('oak_fence',(('north','true'),)),
                                ('oak_leaves',(('persistent','false'),)),('grass_block',(('snowy','true'),))]:
            with self.subTest(name=name),self.assertRaises(ValueError):translate_state(name,properties)

    def test_waterlogging_uses_secondary_storage(self):
        layers=translate_state('oak_slab',(('waterlogged','true'),('type','top')))
        self.assertEqual(len(layers),2)
        self.assertEqual(layers[0].name,'minecraft:wooden_slab')
        self.assertEqual(layers[1].name,'minecraft:water')
        base=[(-1,-63,-2,layers[0])];water=[(-1,-63,-2,layers[1])]
        decoded=decode_subchunk(encode_subchunk(-4,base,water),-1,-1,-4)
        self.assertEqual(decoded[0][0][:3],(-1,-63,-2))
        self.assertEqual(decoded[1][0][3],'minecraft:water')

    def test_xzy_order_and_padded_words_cross_boundaries(self):
        rows=[]
        for i in range(48):
            value=state('water',liquid_depth=('int',i%16))
            rows.append((i%16,64+(i//16),7,value))
        decoded=decode_subchunk(encode_subchunk(4,rows),0,0,4)[0]
        expected={(x,y,z):v.typed() for x,y,z,v in rows}
        self.assertEqual({r[:3]:r[4] for r in decoded},expected)

    def test_native_state_types_and_versions_are_verified(self):
        with self.assertRaises(ValueError):verify_native('minecraft:water',{'liquid_depth':{'type':'byte','value':0}})
        with self.assertRaises(ValueError):verify_native('minecraft:water',{'liquid_depth':{'type':'int','value':True}})
        data=encode_subchunk(0,[(0,0,0,state('stone'))])
        bad=data.replace(struct.pack('<i',BLOCK_VERSION),struct.pack('<i',BLOCK_VERSION+1))
        with self.assertRaises(ValueError):decode_subchunk(bad,0,0,0)

    def test_truncated_and_wrong_subchunk_headers_fail(self):
        data=encode_subchunk(0,[(0,0,0,state('stone'))])
        for broken in (data[:-1],b'\x08'+data[1:],data+b'extra',data[:3]+bytes([data[3]|1])+data[4:]):
            with self.subTest(size=len(broken)),self.assertRaises((ValueError,EOFError,KeyError)):
                decode_subchunk(broken,0,0,0)
        with self.assertRaises(ValueError):decode_subchunk(data,0,0,1)

    def test_heightmap_uses_first_free_cell_and_overworld_offset(self):
        rows=[(1,-61,2,'minecraft:stone',{}),(1,-60,2,'minecraft:tallgrass',{})]
        data=height_biomes(rows)
        self.assertEqual(struct.unpack('<256H',data[:512])[2*16+1],4)
        self.assertEqual(len(data),637)

@unittest.skipUnless(HAS_STORAGE,'Install native/bedrock_storage for native Bedrock checks')
class BedrockNativeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)

    def world(self,name='world'):
        return export_validated(BedrockExporter(),[Block(-1,-64,-1,'stone'),
            Block(16,65,0,'oak_slab',(('waterlogged','true'),)),Block(17,66,0,'water')],self.root/name)

    def test_folder_and_mcworld_reopen_all_layers(self):
        for name in ('world','world.mcworld'):
            path=self.world(name);validation=BedrockExporter().validate(path)
            self.assertTrue(validation.valid,validation.errors)
            self.assertEqual(validation.chunks_read_back,2)
            self.assertEqual(validation.blocks_read_back,3)
            self.assertEqual(validation.secondary_blocks_read_back,1)
            if name.endswith('.mcworld'):
                with zipfile.ZipFile(path) as archive:
                    self.assertIn('level.dat',archive.namelist());self.assertIn('db/CURRENT',archive.namelist())
                    self.assertFalse(any(name.startswith('world/') for name in archive.namelist()))

    def test_storage_sync_compaction_and_binary_keys(self):
        path=self.root/'database'
        with Database(path,True) as database:
            database.batch({b'\x00key':b'\x00value\xff'})
            database.compact()
        self.assertTrue(list(path.glob('*.ldb')))
        with Database(path) as database:self.assertEqual(database.get(b'\x00key'),b'\x00value\xff')
        with self.assertRaises(StorageError):database.get(b'\x00key')

    def test_validation_does_not_modify_native_world_files(self):
        import hashlib
        path=self.world()
        before={p.relative_to(path):hashlib.sha256(p.read_bytes()).hexdigest() for p in path.rglob('*') if p.is_file()}
        self.assertTrue(BedrockExporter().validate(path).valid)
        after={p.relative_to(path):hashlib.sha256(p.read_bytes()).hexdigest() for p in path.rglob('*') if p.is_file()}
        self.assertEqual(before,after)

    def test_changed_block_is_rejected_even_with_valid_database_crc(self):
        path=self.world()
        with Database(path/'db') as database:
            key=chunk_prefix(-1,-1)+b'/'+struct.pack('b',-4)
            database.batch({key:encode_subchunk(-4,[(-1,-64,-1,state('dirt',dirt_type=('string','normal')))])})
        result=BedrockExporter().validate(path)
        self.assertFalse(result.valid);self.assertIn('readback',result.errors[0])

    def test_missing_subchunk_and_extra_untracked_data_fail(self):
        path=self.world()
        with Database(path/'db') as database:database.batch({b'unexpected':b'data'})
        self.assertFalse(BedrockExporter().validate(path).valid)
        with Database(path/'db') as database:
            database.batch({b'unexpected':None,chunk_prefix(-1,-1)+b'/'+struct.pack('b',-4):None})
        self.assertFalse(BedrockExporter().validate(path).valid)

    def test_native_sstable_corruption_fails(self):
        path=self.world();table=next((path/'db').glob('*.ldb'));table.write_bytes(table.read_bytes()[:20])
        self.assertFalse(BedrockExporter().validate(path).valid)

    def test_level_header_corruption_is_rejected(self):
        path=self.world();data=(path/'level.dat').read_bytes()
        (path/'level.dat').write_bytes(struct.pack('<I',8)+data[4:])
        self.assertFalse(BedrockExporter().validate(path).valid)

    def test_unsafe_archive_and_duplicate_names_fail(self):
        path=self.world('world.mcworld')
        with zipfile.ZipFile(path,'a') as archive:archive.writestr('../outside','bad')
        self.assertFalse(BedrockExporter().validate(path).valid)

    def test_lossy_state_and_failed_validation_never_publish(self):
        with self.assertRaises(ValueError):export_validated(BedrockExporter(),[Block(0,64,0,'oak_stairs',(('shape','outer_left'),))],self.root/'bad.mcworld')
        self.assertFalse((self.root/'bad.mcworld').exists())
        with patch.object(BedrockExporter,'validate',return_value=Validation(False,0,False,('Readback failed',))):
            with self.assertRaises(ValueError):self.world('rejected.mcworld')
        self.assertFalse((self.root/'rejected.mcworld').exists())
        self.assertFalse(list(self.root.glob('.voxel-export-*')))

    def test_cancel_before_publication_leaves_no_native_world(self):
        def cancel():raise InterruptedError('Cancelled')
        with self.assertRaises(InterruptedError):export_validated(BedrockExporter(checkpoint=cancel),[Block(0,64,0,'stone')],self.root/'cancelled.mcworld')
        self.assertFalse((self.root/'cancelled.mcworld').exists())

class BedrockPreflightTests(unittest.TestCase):
    def test_missing_storage_is_reported_before_acquisition(self):
        from voxel_mapper.studio.jobs import validate_request
        request={'bbox':[0,0,.0005,.0005],'layers':['building'],'edition':'bedrock','export_format':'bedrock-mcworld'}
        with patch('voxel_mapper.studio.bedrock_storage.require_storage',side_effect=StorageError('Native component unavailable')):
            with self.assertRaisesRegex(StorageError,'unavailable'):validate_request(request)
        with self.assertRaises(ValueError):validate_request({**request,'edition':'java'})

@unittest.skipUnless(HAS_STORAGE,'Install native/bedrock_storage for native worker checks')
class BedrockWorkerTests(unittest.TestCase):
    def test_spawned_worker_exports_native_bedrock_with_real_events(self):
        import multiprocessing as mp
        import queue
        from test_studio import sample,request
        from voxel_mapper.studio.jobs import worker
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fixture=root/'fixture.json';fixture.write_text(json.dumps(sample()))
            ctx=mp.get_context('spawn');events=ctx.Queue();cancel=ctx.Event();pause=ctx.Event()
            process=ctx.Process(target=worker,args=(d,str(root/'job'),{**request(),'edition':'bedrock','export_format':'bedrock-mcworld'},events,cancel,pause,{},str(fixture)))
            process.start()
            try:
                received=[]
                while True:
                    event=events.get(timeout=20);received.append(event)
                    if event['type'] in ('complete','error','cancelled'):break
                process.join(10)
                self.assertEqual(process.exitcode,0)
                self.assertEqual(event['type'],'complete',event)
                self.assertEqual(event['export']['edition'],'bedrock')
                self.assertTrue(event['native_export'])
                self.assertTrue(any(e['type']=='export' for e in received))
                self.assertTrue(BedrockExporter().validate(Path(event['export']['path'])).valid)
                self.assertEqual(json.loads((root/'job/job.json').read_text())['export'],event['export'])
            finally:
                if process.is_alive():process.terminate();process.join(5)
                events.close()

    def test_validation_cancellation_keeps_evidence_without_publishing(self):
        import multiprocessing as mp
        import queue
        from test_studio import sample,request
        from voxel_mapper.studio.jobs import worker
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fixture=root/'fixture.json';fixture.write_text(json.dumps(sample()))
            ctx=mp.get_context('spawn');events=queue.Queue();cancel=ctx.Event();pause=ctx.Event()
            original=BedrockExporter.validate
            def cancel_validation(exporter,path):cancel.set();return original(exporter,path)
            with patch.object(BedrockExporter,'validate',cancel_validation):
                worker(root,root/'job',{**request(),'edition':'bedrock','export_format':'bedrock-mcworld'},events,cancel,pause,{},fixture)
            received=[]
            while not events.empty():received.append(events.get())
            self.assertEqual(received[-1]['type'],'cancelled')
            self.assertFalse(any(e['type']=='complete' for e in received))
            self.assertFalse((root/'job/bedrock-world.mcworld').exists())
            self.assertTrue((root/'job/voxels.jsonl').exists())
            self.assertEqual(json.loads((root/'job/job.json').read_text())['status'],'cancelled')
