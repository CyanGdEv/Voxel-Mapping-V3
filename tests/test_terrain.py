import json
import tempfile
import unittest
from pathlib import Path
from pyproj import Transformer
from voxel_mapper.cli import build
from voxel_mapper.studio.terrain import Terrain
from voxel_mapper.studio.os_maps import tile
from unittest.mock import patch,Mock

class TerrainTests(unittest.TestCase):
    def test_measured_surface_and_grounded_building(self):
        lon,lat=Transformer.from_crs(27700,4326,always_xy=True).transform(530000,180000)
        grid=Terrain('ncols 4\nnrows 4\nxllcorner 529900\nyllcorner 179900\ncellsize 50\nNODATA_value -9999\n'+('42 42 42 42\n'*4))
        self.assertEqual(grid.height_at(lon,lat),42)
        bbox=[lon-.000015,lat-.00001,lon+.000015,lat+.00001]
        feature={'type':'Feature','id':'b','properties':{'kind':'building','source_id':'osm','height_m':2},'geometry':{'type':'Polygon','coordinates':[[[bbox[0],bbox[1]],[bbox[2],bbox[1]],[bbox[2],bbox[3]],[bbox[0],bbox[3]],[bbox[0],bbox[1]]]]}}
        with tempfile.TemporaryDirectory() as tmp:
            build({'bbox':bbox,'sources':[{'id':'osm','url':'https://example.org','license':'test'},{'id':'terrain','url':'https://example.org','license':'test'}]}, {'features':[feature]},Path(tmp),terrain=grid)
            records=[json.loads(line) for line in (Path(tmp)/'voxels.jsonl').read_text().splitlines()]
            self.assertEqual({r['y'] for r in records if r['kind']=='terrain'},{42})
            self.assertEqual({r['y'] for r in records if r['kind']=='building'},{43,44})
        with self.assertRaises(ValueError):grid.height_at(0,0)
    def test_os_key_is_header_only(self):
        acquisition=Mock();acquisition.cached.side_effect=lambda key,load,*args:(load(),False)
        response=Mock(status_code=200,content=b'\x89PNG\r\n\x1a\nbytes')
        with patch.dict('sys.modules',{'keyring':Mock(get_password=Mock(return_value='private-test-key'))}),patch('requests.get',return_value=response) as get:
            self.assertTrue(tile(acquisition,14,8186,5448).startswith('data:image/png'))
            self.assertNotIn('private-test-key',get.call_args.args[0])
            self.assertEqual(get.call_args.kwargs['headers'],{'key':'private-test-key'})
            response.status_code=403
            with self.assertRaisesRegex(ValueError,'permission'):tile(acquisition,14,8186,5448)
    def test_terrain_job_exports_both_editions(self):
        from voxel_mapper.studio.jobs import worker
        from threading import Event
        from queue import Queue
        for edition,fmt in [('java','java-zip'),('bedrock','bedrock-mcworld')]:
            with self.subTest(edition=edition),tempfile.TemporaryDirectory() as tmp:
                from voxel_mapper.studio.bedrock_storage import available
                if edition=="bedrock" and not available():self.skipTest("Install native/bedrock_storage for Bedrock terrain checks")
                root=Path(tmp)
                (root/'terrain.asc').write_text('ncols 4\nnrows 4\nxllcorner 529900\nyllcorner 179900\ncellsize 50\nNODATA_value -9999\n'+('42 42 42 42\n'*4))
                lon,lat=Transformer.from_crs(27700,4326,always_xy=True).transform(530000,180000)
                job=root/'worlds'/'000000000001'
                worker(root,job,{'bbox':[lon-.000015,lat-.00001,lon+.000015,lat+.00001],'edition':edition,'export_format':fmt,'layers':['terrain'],'terrain_source':'imported'},Queue(),Event(),Event(),{})
                result=json.loads((job/'job.json').read_text())
                self.assertEqual(result['status'],'completed',result)
                self.assertTrue(result['export']['block_states_ok'])
                self.assertGreater(result['export']['blocks_read_back'],0)
    def test_sloping_terrain_columns_have_no_hollow_gaps(self):
        class Slope:
            def height_at(self,lon,lat):return 40 if lon<0 else 50
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            build({'bbox':[-.00002,-.00001,.00002,.00001],'sources':[]},{'features':[]},path,terrain=Slope())
            columns={}
            for line in (path/'voxels.jsonl').read_text().splitlines():
                r=json.loads(line);columns.setdefault((r['x'],r['z']),[]).append(r['y'])
            self.assertTrue(columns)
            for heights in columns.values():self.assertEqual(heights,list(range(37,max(heights)+1)))
