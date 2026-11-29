import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from voxel_mapper.os_survey import acquire_gardens

class OSSurveyTests(unittest.TestCase):
    def test_cached_toid_pages_preserve_holes_and_report_incompleteness(self):
        with tempfile.TemporaryDirectory()as td:
            root=Path(td);types=['Topography_TopographicArea','Topography_TopographicLine','Topography_TopographicPoint']
            (root/'advertised-types.json').write_text(json.dumps(types))
            geometry={'type':'Polygon','coordinates':[[[0,0],[10,0],[10,10],[0,10],[0,0]],[[2,2],[2,3],[3,3],[3,2],[2,2]]]}
            for kind in types:
                for page in range(4 if kind!=types[-1]else 1):
                    n=100 if kind!=types[-1]else 2
                    features=[{'type':'Feature','geometry':geometry,'properties':{'TOID':str(page*100+i)}}for i in range(n)]
                    (root/(kind+'-'+str(page)+'.json')).write_text(json.dumps({'type':'FeatureCollection','features':features}))
            with patch('voxel_mapper.os_survey.requests.get',side_effect=AssertionError('Cache must avoid network')):
                report=acquire_gardens(root,key='test-only-credential')
            self.assertEqual(report['requests_made'],0);self.assertEqual(report['layers'][0]['features'],400);self.assertFalse(report['layers'][0]['complete']);self.assertTrue(report['layers'][2]['complete'])
            data=json.loads((root/(types[0]+'.geojson')).read_text());self.assertEqual(data['features'][0]['geometry'],geometry)
            self.assertEqual((root/(types[0]+'.geojson')).stat().st_mode&0o777,0o600)
    def test_missing_key_or_unbounded_pagination_is_rejected(self):
        with patch.dict('os.environ',{},clear=True):
            with self.assertRaises(ValueError):acquire_gardens('/unused')
        with self.assertRaises(ValueError):acquire_gardens('/unused',key='test',max_pages=5)
