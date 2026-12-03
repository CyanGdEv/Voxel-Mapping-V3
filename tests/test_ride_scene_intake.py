import tempfile,unittest
from pathlib import Path
import numpy as np
from voxel_mapper.ride_scene_intake import select_scene
from voxel_mapper.public_evidence import sha
class RideSceneIntakeTests(unittest.TestCase):
    def test_real_record_ordinals_and_provider_classes_kept(self):
        import laspy,rasterio
        from pyproj import CRS
        from rasterio.transform import from_origin
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);cloud=p/"cloud.las";dtm=p/"dtm.tif"
            h=laspy.LasHeader(point_format=6,version="1.4");h.scales=np.array([.01]*3);h.offsets=np.array([400000.,300000.,0.]);h.add_crs(CRS.from_epsg(27700))
            las=laspy.LasData(h);las.x=[400001.2,400001.3,400004.2,400012.2];las.y=[300014.8]*4;las.z=[110.2,110.3,111.2,112.2]
            las.classification=[5,1,7,6];las.return_number=[1]*4;las.number_of_returns=[1]*4;las.write(cloud)
            with rasterio.open(dtm,"w",driver="GTiff",width=16,height=16,count=1,dtype="float32",crs="EPSG:27700",transform=from_origin(400000,300016,1,1)) as dst:dst.write(np.full((16,16),100,np.float32),1)
            bounds=[400000,300000,400016,300016]
            receipt={"classified_cloud":{"sha256":sha(cloud)},"horizontal_crs":"EPSG:27700","vertical_datum":"ODN","survey":{"survey_start":"20220105"},"lineage_family":"EA-P-test","bounds_bng":bounds}
            crop=[400000,300000,400008,300016]
            data,r=select_scene(cloud,dtm,receipt,crop)
            self.assertEqual(data["original_source_index"].tolist(),[0,1]);self.assertEqual(data["provider_class"].tolist(),[5,1])
            np.testing.assert_allclose(data["height_above_ground_m"],[10.2,10.3])
            self.assertEqual(r["reviewed_labels"],0);self.assertEqual(r["excluded_quality_points"],1)
            with self.assertRaisesRegex(ValueError,"budget"):select_scene(cloud,dtm,receipt,crop,max_points=1)
