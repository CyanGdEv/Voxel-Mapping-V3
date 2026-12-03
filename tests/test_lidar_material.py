import unittest
import numpy as np
from voxel_mapper.lidar_material import infer,select_tiles,BASE
class LiDARMaterialTests(unittest.TestCase):
    def test_calibration_abstains_and_never_overwrites(self):
        shape=(192,192);z,x=np.indices(shape);values=((x//48)+1)*1000.;reviewed=np.where(z<160,x//48+1,0).astype(np.uint8)
        paths=np.ones(shape,bool);ids=np.ones(shape,np.uint16);labels=reviewed.copy();blocked=np.zeros(shape,bool)
        labels[170,1]=4;blocked[171,1]=True;paths[172,1]=False;values[173,1]=np.nan
        result,rows=infer(values,ids,reviewed,paths,labels,blocked)
        self.assertEqual(rows[0]['status'],'calibrated_candidate')
        self.assertEqual(result[180,1],1);self.assertEqual(result[180,160],4)
        self.assertFalse(result[170:174,1].any());self.assertFalse(result[:160].any())
        reviewed[reviewed==4]=0
        result,rows=infer(values,ids,reviewed,paths,labels,blocked)
        self.assertFalse(result.any());self.assertEqual(rows[0]['status'],'insufficient_reviewed_calibration')
    def test_tiles_keep_latest_and_reject_untrusted_url(self):
        def row(year,tile):
            return {'product':{'id':'national_lidar_programme_point_cloud'},'resolution':{'id':'1'},'year':{'id':year},'tile':{'id':tile},'uri':f'{BASE}/national_lidar_programme_point_cloud/{year}/1/{tile}'}
        rows=[row('2022','SK0540'),row('2023','SK0540'),row('2022','SK0541')]
        self.assertEqual([r[:2] for r in select_tiles({'count':3,'results':rows})],[('SK0540','2023'),('SK0541','2022')])
        rows[0]['uri']='https://example.com'
        with self.assertRaises(ValueError):select_tiles({'count':3,'results':rows})
