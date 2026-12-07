import contextlib,io,json,tempfile,unittest
from pathlib import Path
import numpy as np
class MeasuredRuinTests(unittest.TestCase):
    def test_only_pure_building_returns_restore_without_roof_extrusion(self):
        import laspy
        from pyproj import CRS,Transformer
        from tools.restore_ruin_lidar import prepare
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory);(root/'sources.json').write_text(json.dumps({'grid_transform':[1,0,400000,0,-1,300016],'shape':[16,16],'vertical_offset_m':98}));np.savez(root/'sources.npz',dtm_y=np.full((16,16),2))
            inv=Transformer.from_crs(27700,4326,always_xy=True);ring=[inv.transform(x,y)for x,y in [(400002,300002),(400014,300002),(400014,300014),(400002,300014),(400002,300002)]]
            (root/'osm.json').write_text(json.dumps({'features':[{'id':'test-ruin','properties':{'historic':'ruins'},'geometry':{'type':'Polygon','coordinates':[ring]}}]}))
            header=laspy.LasHeader(point_format=3,version='1.2');header.add_crs(CRS.from_epsg(27700));las=laspy.LasData(header);las.x=[400005.2,400006.2,400006.3,400008.2];las.y=[300005.2]*4;las.z=[104.2]*4;las.classification=[6,6,5,1];las.return_number=[1]*4;las.number_of_returns=[1]*4;las.write(root/'points.las')
            with contextlib.redirect_stdout(io.StringIO()):prepare(root/'osm.json',root,root/'points.las',root/'plan.json',ruin_feature='test-ruin')
            p=json.loads((root/'plan.json').read_text());self.assertEqual(len(p['edits']),1);self.assertEqual(p['ambiguous_class6_vegetation_voxels_withheld'],1)
            self.assertFalse(p['roof_extrusion']);self.assertFalse(p['surface_gap_inference']);self.assertEqual(p['edits'][0]['after'],'minecraft:gray_wool')
