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
            if __import__('os').name!='nt':self.assertEqual((root/(types[0]+'.geojson')).stat().st_mode&0o777,0o600)
    def test_missing_key_or_unbounded_pagination_is_rejected(self):
        with patch.dict('os.environ',{},clear=True):
            with self.assertRaises(ValueError):acquire_gardens('/unused')
        with self.assertRaises(ValueError):acquire_gardens('/unused',key='test',max_pages=31)

    def test_filtered_park_intake_uses_advertised_geometry_and_toid_pagination(self):
        from voxel_mapper.os_survey import acquire_paving
        class Response:
            status_code=200
            content=b'<schema xmlns:gml="http://www.opengis.net/gml/3.2"><element name="Shape" type="gml:SurfacePropertyType"/></schema>'
            def json(self):return {'type':'FeatureCollection','features':[{'type':'Feature','geometry':{'type':'Polygon','coordinates':[[[0,0],[1,0],[1,1],[0,0]]]},'properties':{'TOID':'one'}}]}
        with tempfile.TemporaryDirectory()as td:
            with patch('voxel_mapper.os_survey.requests.get',return_value=Response())as get:
                r=acquire_paving(td,key='fake-credential')
            self.assertTrue(r['complete']);self.assertEqual(r['features'],1);self.assertEqual(get.call_count,2)
            params=get.call_args.kwargs['params'];self.assertIn('<fes:ValueReference>Shape',params['filter']);self.assertNotIn('sortBy',params)
            with patch('voxel_mapper.os_survey.requests.get',side_effect=AssertionError('Cache must avoid network')):
                self.assertEqual(acquire_paving(td,key='fake-credential')['requests_made'],0)


@unittest.skipUnless(__import__('importlib').util.find_spec('rasterio'),'optional GIS runtime')
class SurveyedPavingAlignmentTests(unittest.TestCase):
    def test_native_grid_holes_bridge_exclusion_and_stone_display_keep_original_labels(self):
        import numpy as np
        import rasterio
        from affine import Affine
        from tools.prepare_surveyed_paving import prepare
        from voxel_mapper.public_evidence import sha
        from voxel_mapper.ground_preview import INDEX
        with tempfile.TemporaryDirectory()as td:
            root=Path(td);base=root/'base';survey=root/'survey';base.mkdir();survey.mkdir();tf=Affine(1,0,100,0,-1,200)
            labels=np.full((16,16),255,np.uint8);labels[12,12]=7
            ground=np.full((16,16),INDEX['grass_block'],np.uint8);prov=np.zeros((16,16),np.uint8);prov[10,10]=3;ground[10,10]=INDEX['gray_concrete']
            np.savez_compressed(base/'sources.npz',ground=ground,style_provenance=prov,dtm_y=np.full((16,16),80,np.int16),measured_terrain_y=np.full((16,16),80,np.int16),accepted_ground_labels=labels)
            (base/'sources.json').write_text(json.dumps({'shape':[16,16],'crs':'EPSG:27700','grid_transform':list(tf)[:6],'payload_sha256':sha(base/'sources.npz'),'vertical_offset_m':98,'limitations':[]}));(base/'layout.json').write_text('{"name":"fixture"}')
            polygon={'type':'Polygon','coordinates':[[[101,199],[107,199],[107,193],[101,193],[101,199]],[[103,197],[105,197],[105,195],[103,195],[103,197]]]}
            features=[{'type':'Feature','geometry':polygon,'properties':{'TOID':'path','DescriptiveGroup':'Path','DescriptiveTerm':'null','Make':'Manmade'}},
                {'type':'Feature','geometry':{'type':'Polygon','coordinates':[[[109,191],[112,191],[112,188],[109,188],[109,191]]]},'properties':{'TOID':'bridge','DescriptiveGroup':'Path,Structure','DescriptiveTerm':'Footbridge','Make':'Manmade'}}]
            (survey/'surface-candidates.geojson').write_text(json.dumps({'type':'FeatureCollection','features':features}));(survey/'report.json').write_text(json.dumps({'complete':True,'source_file_sha256':sha(survey/'surface-candidates.geojson')}))
            with rasterio.open(root/'dtm.tif','w',driver='GTiff',width=16,height=16,count=1,dtype='float32',crs='EPSG:27700',transform=tf)as f:f.write(np.full((16,16),179.,np.float32),1)
            r=prepare(survey,base,root/'output',root/'dtm.tif')
            with np.load(root/'output/sources.npz') as archive:a=dict(archive)
            self.assertEqual(a['ground'][2,2],INDEX['stone']);self.assertEqual(a['ground'][3,3],INDEX['grass_block']);self.assertEqual(a['ground'][10,10],INDEX['grass_block']);self.assertEqual(a['ground'][12,12],INDEX['stone'])
            np.testing.assert_array_equal(a['accepted_ground_labels'],labels);self.assertEqual(len(r['bridges_withheld']),1);self.assertEqual(r['polygon_holes'],1);self.assertEqual(r['new_accepted_labels'],0)
            # The revised materials view keeps reviewed brick, includes mapped
            # manmade plazas and does not turn vegetation-floor context into soil.
            ground[14,14]=INDEX['coarse_dirt'];np.savez_compressed(base/'sources.npz',ground=ground,style_provenance=prov,dtm_y=np.full((16,16),80,np.int16),measured_terrain_y=np.full((16,16),80,np.int16),accepted_ground_labels=labels)
            meta=json.loads((base/'sources.json').read_text());meta['payload_sha256']=sha(base/'sources.npz');(base/'sources.json').write_text(json.dumps(meta))
            features.append({'type':'Feature','geometry':{'type':'Polygon','coordinates':[[[108,198],[110,198],[110,196],[108,196],[108,198]]]},'properties':{'TOID':'plaza','DescriptiveGroup':'General Surface','DescriptiveTerm':'null','Make':'Manmade'}})
            (survey/'surface-candidates.geojson').write_text(json.dumps({'type':'FeatureCollection','features':features}));(survey/'report.json').write_text(json.dumps({'complete':True,'source_file_sha256':sha(survey/'surface-candidates.geojson')}))
            report=prepare(survey,base,root/'materials',root/'dtm.tif',ground_materials=True)
            with np.load(root/'materials/sources.npz') as archive:styled=dict(archive)
            self.assertEqual(styled['ground'][14,14],INDEX['grass_block']);self.assertEqual(styled['ground'][12,12],INDEX['brick_block']);self.assertEqual(styled['ground'][2,8],INDEX['stone'])
            np.testing.assert_array_equal(styled['accepted_ground_labels'],labels);self.assertTrue(report['ground_materials_mode'])


class GardenResumeTests(unittest.TestCase):
    def test_resume_budget_can_complete_after_initial_four_pages(self):
        class Response:
            status_code=200
            def json(self):return {'type':'FeatureCollection','features':[]}
        with tempfile.TemporaryDirectory()as td:
            root=Path(td);kind='Topography_TopographicLine'
            (root/'advertised-types.json').write_text(json.dumps([kind]))
            for page in range(4):
                features=[{'properties':{'TOID':str(page*100+i)}}for i in range(100)]
                (root/(kind+'-'+str(page)+'.json')).write_text(json.dumps({'type':'FeatureCollection','features':features}))
            with patch('voxel_mapper.os_survey.requests.get',return_value=Response())as get:
                report=acquire_gardens(root,key='fake',max_pages=30)
            layer=next(r for r in report['layers']if r['type']==kind)
            self.assertTrue(layer['complete']);self.assertEqual(layer['features'],400)
            self.assertEqual(get.call_count,1)
            self.assertEqual(get.call_args.kwargs['params']['startIndex'],400)

class SurveyEnvelopeTests(unittest.TestCase):
    def test_custom_envelope_is_sent_and_cache_cannot_be_reused_elsewhere(self):
        class Response:
            status_code=200
            def json(self):return {'type':'FeatureCollection','features':[]}
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory);(root/'advertised-types.json').write_text(json.dumps(['Topography_TopographicPoint']))
            with patch('voxel_mapper.os_survey.requests.get',return_value=Response())as get:
                acquire_gardens(root,key='fake',max_pages=1,bounds=(100,200,300,400))
            self.assertEqual(get.call_args.kwargs['params']['bbox'],'100,200,300,400,EPSG:27700')
            with self.assertRaises(ValueError):acquire_gardens(root,key='fake',bounds=(101,200,300,400))


class SurveyCompletenessTests(unittest.TestCase):
    def test_short_page_cannot_claim_complete_inventory(self):
        class Response:
            status_code=200
            def json(self):return {'type':'FeatureCollection','features':[{'properties':{'TOID':'a'}}],'numberMatched':2}
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);kind='Topography_TopographicArea'
            (root/'advertised-types.json').write_text(json.dumps([kind]))
            report=acquire_gardens(root,key='fake',request_get=lambda *a,**kw:Response())
            self.assertFalse(report['layers'][0]['complete']);self.assertEqual(report['layers'][0]['status'],'failed')
