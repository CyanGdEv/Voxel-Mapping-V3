import unittest
from tools.reconstruct_water_details import falling_levels
class WaterDetailsTests(unittest.TestCase):
    def test_only_bounded_downward_connections(self):
        self.assertEqual(falling_levels(10,13),[11,12,13])
        self.assertEqual(falling_levels(10,10),[])
        self.assertEqual(falling_levels(13,10),[])
        self.assertEqual(falling_levels(10,20),[])
    def test_channel_carves_shallow_bed_and_keeps_mapped_path_intact(self):
        import json,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import numpy as np
        from shapely.geometry import LineString,box,mapping
        from tools.reconstruct_water_details import prepare
        terrain=np.full((16,16),20,np.int16);terrain[3,3:8]=24;terrain[5,3:8]=24;terrain[4,3:8]=[24,23,22,21,20]
        class Reader:
            def __init__(self,path):pass
            def get(self,x,y,z):
                gx=x-2304
                if not 0<=gx<16 or not 0<=z<16:return ('minecraft:air',{})
                top=int(terrain[z,gx])
                return ('minecraft:grass_block' if y==top else 'minecraft:stone' if y<top else 'minecraft:air',{})
        def feature(toid,g,group,term):return {'geometry':mapping(g),'properties':{'TOID':toid,'DescriptiveGroup':group,'DescriptiveTerm':term}}
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);packed=root/'packed';packed.mkdir();np.savez_compressed(packed/'sources.npz',dtm_y=terrain);(packed/'sources.json').write_text(json.dumps({'shape':[16,16],'grid_transform':[1,0,0,0,-1,16]}))
            data={'Area':[feature('path',box(6,11,7,12),'Path','null')],'Line':[feature('stream',LineString([(4.5,11.5),(7.5,11.5)]),'Inland Water','Watercourse')],'Point':[]}
            for layer,features in data.items():(root/('Topography_Topographic'+layer+'.geojson')).write_text(json.dumps({'features':features}))
            output=root/'plan.json'
            with patch('tools.reconstruct_water_details.NativeBlocks',Reader):prepare(root,packed,root,output)
            p=json.loads(output.read_text());self.assertGreater(p['cascade_riser_voxels'],0)
            self.assertFalse(any(e['xyz'][0]==2310 and e['xyz'][2]==4 for e in p['edits']))
            for e in p['edits']:
                x,y,z=e['xyz'];self.assertGreaterEqual(y,int(terrain[z,x-2304])-1)
            self.assertTrue(any(e['states'].get('liquid_depth')==8 for e in p['edits']))
