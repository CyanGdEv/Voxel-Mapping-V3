import unittest,tempfile,zipfile
from pathlib import Path
import numpy as np
from rasterio.io import MemoryFile
from rasterio.transform import from_origin
from voxel_mapper.lidar_survey_expansion import inventory,select,read_published,BASE,PRODUCT,CLOUD
class ExpandedTests(unittest.TestCase):
    def test_catalogue_identity_and_epochs(self):
        def row(p,y):
            return {"product":{"id":p},"year":{"id":y},"tile":{"id":"SK0540"},"resolution":{"id":"1"},"uri":f"{BASE}/{p}/{y}/1/SK0540"}
        raw=[row(PRODUCT,"2022"),row(PRODUCT,"2024"),row(CLOUD,"2022"),row(CLOUD,"2024"),row("lidar_point_cloud","2018")]
        a,b=select(inventory({"count":len(raw),"results":raw}))
        self.assertEqual(a[0]["year"],"2024");self.assertEqual(b[0]["year"],"2022")
        self.assertEqual(len(inventory({"count":len(raw),"results":raw})),5)
    def test_native_crop_and_nodata(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/"archive.zip"
            with MemoryFile() as m:
                with m.open(driver="GTiff",width=3,height=3,count=1,dtype="uint8",crs="EPSG:27700",transform=from_origin(0,3,1,1),nodata=255) as ds:ds.write(np.array([[1,2,3],[4,255,6],[7,8,9]],np.uint8),1)
                data=m.read()
            with zipfile.ZipFile(path,"w") as z:z.writestr("Intensity_LZ_SK0540_P_123_20220101_20220102.tif",data)
            a,r=read_published(path,{"tile":"SK0540","year":"2022"},[1,0,4,2])
            self.assertEqual(a.shape,(2,3));self.assertTrue(np.isnan(a[0,0]));self.assertEqual(a[0,1],6);self.assertTrue(np.isnan(a[:,2]).all());self.assertEqual(r["cells"],3)
