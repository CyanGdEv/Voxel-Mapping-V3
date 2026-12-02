import unittest,tempfile
from pathlib import Path
import numpy as np
from shapely.geometry import box,LineString,mapping
from affine import Affine
from rasterio.features import rasterize
from voxel_mapper.ngd_park import select_collections,acquire,load,structural_features,surface_masks
def feature(g,d,id="a",**props):return {"id":id,"geometry":mapping(g),"properties":{"osid":id,"description":d,**props}}
class NGDTests(unittest.TestCase):
    def test_discovery_versions(self):
        self.assertEqual(select_collections([{"id":"str-fts-structureline-1"},{"id":"str-fts-structureline-2"},{"id":"foo"}]),{"structureline":"str-fts-structureline-2"})
    def test_bounded_access_and_partial_rejection(self):
        class Response:
            status_code=200
            def __init__(self,data):self.data=data
            def json(self):return self.data
        calls=[]
        def get(url,**kw):
            calls.append(url)
            if url.endswith("/collections"):return Response({"collections":[{"id":"str-fts-fieldboundary-1"},{"id":"wtr-fts-water-3"}]})
            f=feature(LineString([(400001,300001),(400005,300005)]),"Wall") if "fieldboundary" in url else feature(box(400001,300001,400005,300005),"Water")
            return Response({"type":"FeatureCollection","features":[f],"numberMatched":1 if "fieldboundary" in url else 2,"links":[]})
        with tempfile.TemporaryDirectory() as d:
            r=acquire(Path(d),(400000,300000,400016,300016),key="test-secret",get=get)
            self.assertEqual(r["collections"]["fieldboundary"]["status"],"complete")
            self.assertEqual(r["collections"]["water"]["status"],"incomplete")
            layers,_=load(Path(d));self.assertEqual(set(layers),{"fieldboundary"});self.assertEqual(len(calls),3)
        calls.clear()
        with tempfile.TemporaryDirectory() as d:
            parallel=acquire(Path(d),(400000,300000,400016,300016),key="test-secret",get=get,workers=2)
            self.assertEqual(parallel,r);self.assertEqual(len(calls),3)
    def test_classification_and_protected_surfaces(self):
        layers={"fieldboundary":[feature(LineString([(1,1),(4,1)]),"Wall"),feature(LineString([(1,2),(4,2)]),"Other",id="b")],
                "water":[feature(box(2,2,5,5),"Water")],"roadtrackorpath":[feature(box(4,4,8,8),"Path"),feature(box(8,8,12,12),"Transport Curtilage",id="c")]}
        st,c=structural_features(layers,[],[]);self.assertEqual(len(st["line"]),1);self.assertEqual(st["line"][0]["properties"]["DescriptiveTerm"],"Wall")
        mask=np.zeros((16,16),bool);p=mask.copy();p[3,3]=True
        def cells(g,touched=False):return np.where(rasterize([(mapping(g),1)],out_shape=mask.shape,transform=Affine.identity(),all_touched=touched).astype(bool))
        path,water=surface_masks(layers,cells,p,mask,mask,mask)
        self.assertFalse(water[3,3]);self.assertTrue(water[2,2]);self.assertTrue(path[6,6]);self.assertFalse(path[4,4]);self.assertFalse(path[10,10])

    def test_role_progress_and_normalised_loop_rejection(self):
        from voxel_mapper.ngd_park import BNG
        from urllib.parse import urlencode
        class Response:
            status_code=200
            def __init__(self,data):self.data=data
            def json(self):return self.data
        stages=[];bounds=(400000,300000,400016,300016)
        def get(url,**kw):
            if url.endswith('/collections'):return Response({'collections':[{'id':'str-fts-structureline-1'}]})
            return Response({'type':'FeatureCollection','features':[feature(LineString([(400001,300001),(400005,300005)]),'Wall')],'links':[{'rel':'next','href':url+'?'+urlencode({'bbox':','.join(map(str,bounds)),'bbox-crs':BNG,'crs':BNG,'limit':100})}]})
        with tempfile.TemporaryDirectory() as d:
            report=acquire(Path(d),bounds,key='fake-key',get=get,progress=stages.append)
            self.assertEqual(report['requests'],2)
            self.assertEqual(report['collections']['structureline']['status'],'ValueError')
            self.assertEqual(stages,['ngd_structureline_start','ngd_structureline_end'])
            self.assertEqual(load(Path(d))[0],{})
    def test_buffered_matching_keeps_same_threshold(self):
        old={'geometry':mapping(LineString([(0,0),(10,0)])),'properties':{'DescriptiveTerm':'Wall','DescriptiveGroup':'Structure'}}
        layers={'structureline':[feature(LineString([(1,.1),(9,.1)]),'Wall','a'),feature(LineString([(1,2),(9,2)]),'Wall','b')]}
        out,counts=structural_features(layers,[],[old]);self.assertEqual(counts['matched_existing'],1)
        self.assertEqual([f['properties']['TOID'] for f in out['line']],['ngd:b'])
