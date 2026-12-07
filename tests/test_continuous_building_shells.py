import contextlib,io,json,tempfile,unittest
from pathlib import Path
import numpy as np

class ContinuousShellTests(unittest.TestCase):
    def test_missing_roof_corner_keeps_eaves_supported_wall_and_courtyard_open(self):
        import rasterio
        from affine import Affine
        from tools.reconstruct_os_buildings import prepare
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory);tf=Affine(1,0,100,0,-1,200)
            (root/'sources.json').write_text(json.dumps({'grid_transform':list(tf)[:6],'shape':[16,16],'vertical_offset_m':98}))
            terrain=np.full((16,16),100,np.float32);surface=np.full((16,16),107,np.float32);surface[2:5,2:5]=125
            for name,a in [('dtm',terrain),('dsm',surface)]:
                with rasterio.open(root/(name+'.tif'),'w',driver='GTiff',width=16,height=16,count=1,dtype='float32',crs='EPSG:27700',transform=tf)as f:f.write(a,1)
            feature={'type':'Feature','properties':{'TOID':'building','DescriptiveGroup':'Building','AbsHMin':100.,'AbsH2':105.,'AbsHMax':108.},'geometry':{'type':'Polygon','coordinates':[[[102,198],[110,198],[110,190],[102,190],[102,198]],[[106,194],[108,194],[108,192],[106,192],[106,194]]]}}
            (root/'Topography_TopographicArea.geojson').write_text(json.dumps({'features':[feature]}));(root/'osm.json').write_text(json.dumps({'features':[]}));np.savez(root/'anchors.npz',centroids=np.array([[8.,9.,8.]]))
            with contextlib.redirect_stdout(io.StringIO()):prepare(root,root,root/'anchors.npz',root/'dtm.tif',root/'dsm.tif',root/'osm.json',root/'plan.json')
            p=json.loads((root/'plan.json').read_text());self.assertEqual(p['features'][0]['status'],'supported_shell_candidate')
            voxels={(e['x'],e['y'],e['z']):e for e in p['voxels']}
            self.assertIn((2,2,2),voxels);self.assertIn((2,3,2),voxels);self.assertEqual(voxels[(2,3,2)]['basis'],'OS_eaves_height_facade_inference')
            roofs=[e for e in p['voxels']if e['block'].startswith('white_wool')]
            self.assertFalse(any(6<=e['x']<8 and 6<=e['z']<8 for e in roofs))
