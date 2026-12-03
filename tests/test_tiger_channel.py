import unittest
import numpy as np
from voxel_mapper.tiger_channel import channel_conflicts,connect_approach,EMPTY
class TigerChannelTests(unittest.TestCase):
    def test_water_core_replaces_only_connected_low_paving(self):
        core=np.zeros((16,16),bool);core[6:9,2:14]=True
        paths=np.zeros_like(core);paths[:,6:10]=True
        wet=core&~paths;roads=np.zeros_like(core);buildings=np.zeros_like(core)
        terrain=np.full(core.shape,30.);terrain[5,:]=33.
        result=channel_conflicts(core,paths,roads,buildings,wet,terrain)
        self.assertEqual(int(result.sum()),12)
        self.assertTrue(np.all(~result|core))
        roads[:,8]=True;terrain[6,6]=35.
        result=channel_conflicts(core,paths,roads,buildings,wet,terrain)
        self.assertFalse(result[:,8].any());self.assertFalse(result[6,6])
    def test_approach_only_emitted_on_supported_route_to_dry_bank(self):
        g=np.full((16,16),63,np.int16);dsm=np.full(g.shape,64.)
        paths=np.zeros_like(g,bool);paths[8,6:12]=True
        water=np.zeros_like(paths);water[8,6:9]=True
        blocked=np.zeros_like(paths);existing=np.full(g.shape,EMPTY,np.int16)
        deck={(x,8):67. for x in range(3,6)}
        dsm[8,6:12]=[67,67,66.5,66,65.5,65]
        g[8,11]=64
        args=(deck,1,np.array([4.5,8.5]),np.array([1.,0.]),paths,g,dsm,water,blocked,existing)
        route,ok=connect_approach(*args)
        self.assertTrue(ok);self.assertEqual(len(route),5)
        self.assertTrue(all(paths[z,x] for x,z in route))
        blocked[8,8]=True
        route,ok=connect_approach(*args)
        self.assertFalse(ok);self.assertEqual(route,{})
