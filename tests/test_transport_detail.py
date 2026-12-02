import unittest
import numpy as np
from affine import Affine
from shapely.geometry import box,LineString,Point,mapping
from voxel_mapper.transport_detail import build
def f(g,k,id="a",**p):return {"id":id,"geometry":mapping(g),"properties":{"transport_kind":k,**p}}
class TransportTests(unittest.TestCase):
    def setUp(self):
        self.tf=Affine.identity();self.g=np.full((48,64),63,np.int16);self.empty=np.zeros(self.g.shape,bool);self.labels=np.zeros(self.g.shape,np.uint8)
    def test_road_paint_and_junction(self):
        paths=self.empty.copy();paths[17:24,:]=True;paths[20:,29:36]=True
        fs=[f(LineString([(1,20.5),(62,20.5)]),"road",highway="primary",lanes="2"),f(LineString([(32.5,20.5),(32.5,46)]),"road","b",highway="secondary",lanes="2")]
        paint,r=build(fs,self.tf,self.g,paths,paths,self.empty,self.labels)
        self.assertGreater(r["marking_cells"],0);self.assertFalse(paint[20,28:37].any());self.assertFalse((paint[~paths]!=0).any())
        fs.append(f(Point(16.5,20.5),"control","c",highway="crossing",crossing="zebra"))
        paint,_=build(fs,self.tf,self.g,paths,paths,self.empty,self.labels)
        self.assertTrue((paint==2).any())
    def test_parking_aisle_holes_and_no_invented_lot(self):
        paths=np.ones(self.g.shape,bool);paths[8:12,10:14]=False
        lot=f(box(2,2,60,44),"parking",surface="asphalt")
        paint,_=build([lot],self.tf,self.g,paths,self.empty,self.empty,self.labels)
        self.assertFalse(paint.any())
        aisle=f(LineString([(5,22),(55,22)]),"aisle","b",highway="service",service="parking_aisle")
        paint,r=build([lot,aisle],self.tf,self.g,paths,self.empty,self.empty,self.labels)
        self.assertTrue((paint==4).any());self.assertFalse(paint[19:25].any());self.assertFalse(paint[~paths].any())
        self.assertTrue(all(row.get("bays",0)>0 for row in r["per_feature"] if row["kind"]=="inferred_parking_bay"))
    def test_unsealed_and_reviewed_restrictions(self):
        paths=np.ones(self.g.shape,bool);protected=self.empty.copy();protected[5,5]=True
        labels=self.labels.copy();labels[5,6]=15
        line=f(LineString([(3.5,5.5),(9.5,5.5)]),"reviewed",reviewed_registration=True,source_url="https://example.org",observed_date="2026-01-01",colour="yellow")
        paint,_=build([],self.tf,self.g,paths,paths,protected,labels,reviewed=[line])
        self.assertEqual(paint[5,5],0);self.assertEqual(paint[5,6],0);self.assertEqual(paint[5,7],8)
