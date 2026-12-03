import json,tempfile,unittest
from pathlib import Path
from tools.merge_os_topography import merge
class TileMergeTests(unittest.TestCase):
    def test_shared_features_deduplicate_and_revision_conflicts_fail(self):
        types=['Topography_TopographicArea','Topography_TopographicLine','Topography_TopographicPoint']
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory);reports=[{'requests_made':1,'layers':[{'type':t,'complete':True}for t in types]}for _ in range(2)];(root/'tile-reports.json').write_text(json.dumps(reports))
            feature={'type':'Feature','geometry':{'type':'Point','coordinates':[1,2]},'properties':{'TOID':'shared','VersionDate':'2026-11-30'}}
            for i in range(2):
                tile=root/f'tile-{i}';tile.mkdir()
                for kind in types:(tile/(kind+'.geojson')).write_text(json.dumps({'features':[feature]}))
            r=merge(root)
            self.assertTrue(r['complete']);self.assertEqual(r['layers'][types[0]]['unique_features'],1);self.assertEqual(r['layers'][types[0]]['duplicate_tile_observations'],1)
            feature['properties']['VersionDate']='different';(root/'tile-1'/(types[0]+'.geojson')).write_text(json.dumps({'features':[feature]}))
            with self.assertRaises(ValueError):merge(root)
