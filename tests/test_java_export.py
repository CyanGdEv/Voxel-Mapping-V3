"""Native serialization tests cover state packing, spatial boundaries and corruption."""
import gzip
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
import nbtlib as nbt
from voxel_mapper.studio.exporters import Block, Validation, export_validated
from voxel_mapper.studio.java_export import JavaExporter, read_region, write_region_chunk, VERSION
from voxel_mapper.studio.block_store import voxel_blocks

class JavaExportTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)

    def test_folder_and_archive_roundtrip_across_negative_regions_and_height_limits(self):
        blocks=[Block(-513,-64,-513,'stone'),Block(-512,319,-512,'water'),Block(-1,0,0,'oak_stairs',(('facing','east'),('half','top'))),
                Block(0,15,15,'grass_block'),Block(511,16,511,'oak_slab',(('type','top'),)),Block(512,64,512,'oak_fence',(('east','true'),))]
        for suffix in ('','.zip'):
            with self.subTest(suffix=suffix):
                exporter=JavaExporter('Boundary test')
                path=export_validated(exporter,iter(blocks),self.root/('world'+suffix))
                validation=exporter.validate(path)
                self.assertTrue(validation.valid,validation.errors)
                self.assertEqual(validation.chunks_read_back,6)
                if not suffix:
                    level=nbt.File.parse(io.BytesIO(gzip.decompress((path/'level.dat').read_bytes())))
                    self.assertEqual(int(level['Data']['DataVersion']),VERSION)
                    self.assertEqual(str(level['Data']['LevelName']),'Boundary test')

    def test_padded_long_arrays_with_more_than_sixteen_palette_entries(self):
        blocks=[]
        for i in range(48):
            blocks.append(Block(i%16,64+i//256,(i//16)%16,'oak_stairs',(
                ('facing',('north','south','east','west')[i%4]),
                ('half',('top','bottom')[(i//4)%2]),
                ('shape',('straight','inner_left','inner_right','outer_left','outer_right')[(i//8)%5]))))
        path=export_validated(JavaExporter(),blocks,self.root/'palette')
        with (path/'region/r.0.0.mca').open('rb') as stream:
            _,_,readback=next(read_region(stream,0,0))
        self.assertEqual(len(readback),48)
        actual={(x,y,z):(name,states) for x,y,z,name,states in readback}
        self.assertEqual(actual[(0,64,0)][1]['half'],'top')
        self.assertEqual(actual[(15,64,2)][1]['facing'],'west')

    def test_unsupported_state_does_not_publish_any_artifact(self):
        with self.assertRaises(ValueError):export_validated(JavaExporter(),[Block(0,64,0,'oak_stairs',(('facing','up'),))],self.root/'bad.zip')
        self.assertEqual(list(self.root.iterdir()),[])

    def test_missing_or_damaged_chunk_is_rejected(self):
        path=export_validated(JavaExporter(),[Block(0,64,0,'stone')],self.root/'world')
        region=path/'region/r.0.0.mca'
        content=region.read_bytes()
        region.write_bytes(content[:-1])
        self.assertFalse(JavaExporter().validate(path).valid)
        region.unlink()
        self.assertFalse(JavaExporter().validate(path).valid)

    def test_readback_detects_a_valid_but_wrong_block(self):
        path=export_validated(JavaExporter(),[Block(0,64,0,'stone')],self.root/'world')
        from voxel_mapper.studio.java_export import chunk_tag
        write_region_chunk(path/'region/r.0.0.mca',0,0,chunk_tag(0,0,[(0,64,0,'minecraft:dirt',{})]))
        validation=JavaExporter().validate(path)
        self.assertFalse(validation.valid)
        self.assertIn('readback',validation.errors[0])

    def test_unknown_serialized_state_is_rejected(self):
        path=export_validated(JavaExporter(),[Block(0,64,0,'stone')],self.root/'world')
        from voxel_mapper.studio.java_export import chunk_tag
        tag=chunk_tag(0,0,[(0,64,0,'minecraft:stone',{'invalid':'value'})])
        write_region_chunk(path/'region/r.0.0.mca',0,0,tag)
        self.assertFalse(JavaExporter().validate(path).valid)

    def test_overlap_policy_and_inference_are_preserved(self):
        metadata={}
        voxel=self.root/'voxels.jsonl'
        records=[{'x':0,'y':0,'z':0,'kind':'building','source':'survey'},
                 {'x':0,'y':0,'z':0,'kind':'path','source':'osm'}]
        voxel.write_text('\n'.join(map(json.dumps,records)))
        path=export_validated(JavaExporter(metadata=metadata),voxel_blocks(voxel,metadata),self.root/'world')
        manifest=json.loads((path/'voxel-mapper-export.json').read_text())
        self.assertEqual(manifest['composition']['input_records'],2)
        self.assertEqual(manifest['composition']['unique_positions'],1)
        self.assertEqual(manifest['composition']['confidence_counts'],{'inferred':1})
        self.assertEqual(manifest['metadata']['vertical_offset_blocks'],64)
        with (path/'region/r.0.-1.mca').open('rb') as stream:
            rows=next(read_region(stream,0,-1))[2]
        self.assertEqual(rows,[(0,64,-1,'minecraft:stone_bricks',{})])
        self.assertEqual(len(voxel.read_text().splitlines()),2)

    def test_unsafe_archive_paths_are_rejected(self):
        path=export_validated(JavaExporter(),[Block(0,64,0,'stone')],self.root/'world.zip')
        with zipfile.ZipFile(path,'a') as archive:archive.writestr('../secret','bad')
        self.assertFalse(JavaExporter().validate(path).valid)

    def test_failed_validation_and_cancel_do_not_publish_or_overwrite(self):
        class Reject(JavaExporter):
            def validate(self,path):return Validation(False,0,False,('Injected readback failure',))
        with self.assertRaises(ValueError):export_validated(Reject(),[Block(0,64,0,'stone')],self.root/'bad')
        self.assertEqual(list(self.root.iterdir()),[])
        def cancel():raise InterruptedError('Cancelled')
        with self.assertRaises(InterruptedError):export_validated(JavaExporter(checkpoint=cancel),[Block(0,64,0,'stone')],self.root/'cancel')
        existing=self.root/'existing';existing.mkdir();(existing/'keep').write_text('untouched')
        with self.assertRaises(FileExistsError):export_validated(JavaExporter(),[Block(0,64,0,'stone')],existing)
        self.assertEqual((existing/'keep').read_text(),'untouched')

    def test_tall_geometry_fails_without_compressing_scale(self):
        voxel=self.root/'voxels.jsonl'
        voxel.write_text('\n'.join(json.dumps({'x':0,'y':y,'z':0,'kind':'building'}) for y in (0,400)))
        with self.assertRaises(ValueError):list(voxel_blocks(voxel,{}))

    def test_signed_long_words_preserve_high_bits(self):
        blocks=[Block(i,64,0,'water',(('level',str(i)),)) for i in range(15)]
        blocks.append(Block(15,64,0,'water',(('level','14'),)))
        path=export_validated(JavaExporter(),blocks,self.root/'signed')
        self.assertTrue(JavaExporter().validate(path).valid)
        with (path/'region/r.0.0.mca').open('rb') as stream:
            rows=next(read_region(stream,0,0))[2]
        self.assertEqual([row for row in rows if row[:3]==(15,64,0)][0][4],{'level':'14'})

    def test_stale_evidence_checksum_never_publishes_a_world(self):
        path=self.root/'voxels.jsonl'
        path.write_text(json.dumps({'x':0,'y':0,'z':0,'kind':'building','source':'osm'})+'\n')
        metadata={'source_voxel_sha256':'0'*64}
        with self.assertRaisesRegex(ValueError,'checksum'):
            export_validated(JavaExporter(metadata=metadata),voxel_blocks(path,metadata),self.root/'stale.zip')
        self.assertFalse((self.root/'stale.zip').exists())

    def test_windows_line_endings_have_an_exact_evidence_digest(self):
        import hashlib
        path=self.root/'voxels.jsonl'
        path.write_bytes((json.dumps({'x':0,'y':0,'z':0,'kind':'building','source':'osm'})+'\r\n').encode())
        metadata={'source_voxel_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
        artifact=export_validated(JavaExporter(metadata=metadata),voxel_blocks(path,metadata),self.root/'crlf')
        self.assertTrue(JavaExporter().validate(artifact).valid)
