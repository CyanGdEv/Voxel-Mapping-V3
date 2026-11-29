import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

import numpy as np

from voxel_mapper.ground_preview import BLOCKS,INDEX,path_style,fill_ground_support


class GroundStyleTests(unittest.TestCase):
    def test_published_and_nominal_widths_do_not_become_training_labels(self):
        a=path_style({'highway':'footway','width':'2.5 m','surface':'paving_stones'})
        self.assertEqual(a['width_m'],2.5);self.assertEqual(a['width_source'],'published');self.assertEqual(a['block'],'stone_bricks');self.assertFalse(a['accepted_training_label'])
        for width in ['unknown','2;4','1000']:
            a=path_style({'highway':'service','width':width,'surface':'asphalt'})
            self.assertEqual(a['width_m'],5);self.assertEqual(a['width_source'],'nominal_preview');self.assertEqual(a['block'],'gray_concrete')
        self.assertEqual(path_style({'highway':'footway'})['block'],'smooth_stone')

    def test_bridges_tunnels_and_non_ground_features_are_excluded(self):
        for tags in [{'highway':'footway','bridge':'yes'},{'highway':'path','tunnel':'yes'},{'highway':'footway','layer':'1'},{'building':'yes'},{'natural':'tree'}]:self.assertIsNone(path_style(tags))
        self.assertIsNotNone(path_style({'highway':'footway','tunnel':'building_passage'}))
        self.assertTrue(all(not any(x in name for x in ['leaves','log','wool','deepslate'])for name in BLOCKS))


@unittest.skipUnless(importlib.util.find_spec('rasterio'),'optional GIS runtime')
class GroundSourceTests(unittest.TestCase):
    def test_paths_cross_woodland_reviewed_paving_wins_and_water_has_no_depth(self):
        import rasterio
        from affine import Affine
        from pyproj import Transformer
        from tools.prepare_ground_preview import prepare
        from tools.export_raw_preview import sha
        with tempfile.TemporaryDirectory()as td:
            r=Path(td);tf=Affine(1,0,406912,0,-1,343984)
            for name,values in [('dtm',np.full((16,16),180.,np.float32)),('lc',np.full((16,16),10,np.uint8))]:
                with rasterio.open(r/(name+'.tif'),'w',driver='GTiff',width=16,height=16,count=1,dtype=values.dtype,crs='EPSG:27700',transform=tf)as f:f.write(values,1)
            raw=r/'raw';raw.mkdir();labels=np.full((16,16),255,np.uint8);labels[8,8]=7
            np.savez_compressed(raw/'sources.npz',reviewed_labels=labels)
            meta={'shape':[16,16],'grid_transform':list(tf)[:6],'crs':'EPSG:27700','vertical_offset_m':98,'payload_sha256':sha(raw/'sources.npz'),'source_hashes':{'dtm':sha(r/'dtm.tif')}}
            (raw/'sources.json').write_text(json.dumps(meta))
            project=Transformer.from_crs(27700,4326,always_xy=True)
            def ll(x,z):return list(project.transform(406912+x,343984-z))
            features=[{'type':'Feature','id':'way/path','properties':{'highway':'footway','surface':'asphalt','width':'3'},'geometry':{'type':'LineString','coordinates':[ll(1,8),ll(15,8)]}},
                {'type':'Feature','id':'way/wood','properties':{'natural':'wood'},'geometry':{'type':'Polygon','coordinates':[[ll(0,0),ll(16,0),ll(16,16),ll(0,16),ll(0,0)]]}},
                {'type':'Feature','id':'way/water','properties':{'natural':'water'},'geometry':{'type':'Polygon','coordinates':[[ll(12,12),ll(15,12),ll(15,15),ll(12,15),ll(12,12)]]}}]
            (r/'osm.json').write_text(json.dumps({'features':features}));(r/'os.json').write_text('{"features":[]}')
            prepare(raw,r/'dtm.tif',r/'osm.json',r/'os.json',r/'lc.tif',r/'out');a=np.load(r/'out/sources.npz');m=json.loads((r/'out/sources.json').read_text())
            self.assertEqual(int(a['ground'][8,3]),INDEX['gray_concrete']);self.assertEqual(int(a['ground'][8,8]),INDEX['brick_block']);self.assertEqual(int(a['ground'][2,2]),INDEX['coarse_dirt']);self.assertEqual(int(a['ground'][13,13]),INDEX['water'])
            self.assertEqual(int(a['accepted_ground_labels'][2,2]),255);self.assertEqual(m['new_accepted_labels_added'],0);self.assertFalse(m['water_depth_inferred']);self.assertEqual(len(a['point_y']),0)


@unittest.skipUnless(importlib.util.find_spec('amulet'),'isolated native Bedrock runtime')
class NativeGroundPreviewTests(unittest.TestCase):
    def test_support_fill_stays_below_surface_and_respects_negative_y(self):
        from amulet.api.chunk import Chunk
        from amulet.api.block import Block
        c=Chunk(0,0);c.block_palette.get_add_block(Block('universal_minecraft','air'));stone=c.block_palette.get_add_block(Block('universal_minecraft','stone'))
        heights=np.full((16,16),-32768,np.int16);heights[3,7]=-2
        fill_ground_support(c,heights,-6,stone)
        for y in range(-6,-2):self.assertEqual(c.blocks[7,y,3],stone)
        self.assertEqual(c.blocks[7,-2,3],0);self.assertEqual(c.blocks[7,-7,3],0);self.assertEqual(c.blocks[3,-4,7],0)

    def test_standalone_world_omits_source_objects_and_preserves_real_water(self):
        import amulet,leveldb
        from amulet.level.formats.leveldb_world.format import LevelDBFormat
        from amulet.api.block import Block
        from amulet_nbt import IntTag
        from tools.export_raw_preview import export,sha
        from tools.verify_raw_preview import verify
        from voxel_mapper.bedrock_patch import snapshot
        from voxel_mapper.raw_preview import finalize_display_heightmap
        with tempfile.TemporaryDirectory()as td:
            r=Path(td);template=r/'template';wrapper=LevelDBFormat(str(template));wrapper.create_and_open('bedrock',(1,21,120));wrapper.close()
            (template/'levelname.txt').write_text('Source with tree and building')
            world=amulet.load_level(str(template));dim='minecraft:overworld';c=world.create_chunk(0,0,dim);c.block_palette.get_add_block(Block('universal_minecraft','air'))
            tree=c.block_palette.get_add_block(Block('universal_minecraft','oak_log'));building=c.block_palette.get_add_block(Block('universal_minecraft','stone_bricks'));c.blocks[1,90,1]=tree;c.blocks[2,90,2]=building;finalize_display_heightmap(c);c.changed=True;world.save();world.close()
            db=leveldb.LevelDB(str(template/'db'),create_if_missing=False)
            try:db.put(b'~local_player',b'fixture-player-record-not-to-copy')
            finally:db.close()
            archive=r/'template.mcworld'
            with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED)as z:
                for p in template.rglob('*'):
                    if p.is_file():z.write(p,p.relative_to(template))
            before=sha(archive);packed=r/'packed';packed.mkdir();ground=np.full((16,16),INDEX['grass_block'],np.uint8);ground[3,4]=INDEX['water'];ground[7,8]=INDEX['brick_block']
            arrays={'ground':ground,'dtm_y':np.full((16,16),80,np.int16),'point_chunk':np.empty(0,np.int32),'point_x':np.empty(0,np.uint8),'point_z':np.empty(0,np.uint8),'point_y':np.empty(0,np.int16),'point_colour':np.empty(0,np.uint8)}
            np.savez_compressed(packed/'sources.npz',**arrays)
            (packed/'sources.json').write_text(json.dumps({'shape':[16,16],'model_inference':False,'preview_kind':'ground_only_natural_materials','payload_sha256':sha(packed/'sources.npz'),'block_palette':BLOCKS,'ground_profile':{'base_y':75,'support_block':'stone'},'limitations':[]}))
            layout={'name':'Ground only','direction_markers':False,'spawn_xyz':[2310,84,6],'views':[{'title':'ground','role':'ground','points':False,'x_offset':2304,'z_offset':0}]}
            with self.assertRaisesRegex(ValueError,'explicit ground-only'):export(packed,archive,r/'bad.mcworld',r/'bad',r/'bad.json',layout=layout)
            report=export(packed,archive,r/'out.mcworld',r/'out',r/'result.json',layout=layout,ground_only=True)
            result=verify(packed,r/'out-export-check',r/'result.json')
            self.assertEqual(sha(archive),before);self.assertTrue(report['standalone']);self.assertGreater(report['source_records_intentionally_omitted'],0)
            self.assertEqual(report['added_chunks'],1);self.assertEqual(result['ground_support_blocks_checked'],5*256);self.assertEqual(result['new_nonair_blocks'],6*256)
            self.assertNotIn(b'~local_player',snapshot(r/'out-export-check'))
            reopened=amulet.load_level(str(r/'out-export-check'))
            try:self.assertEqual(int(reopened.level_wrapper.root_tag.compound['Generator'].py_int),5)
            finally:reopened.close()
