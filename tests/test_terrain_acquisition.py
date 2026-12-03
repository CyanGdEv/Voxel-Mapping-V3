import hashlib
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch,Mock
from voxel_mapper.studio.acquisition import Acquisition,BudgetExceeded
from voxel_mapper.studio.terrain_acquisition import acquire,grid_name,required_grids

BOUNDS=[-.129,51.503,-.128,51.504]
def package():
    grid='ncols 2\nnrows 2\nxllcorner 529950\nyllcorner 179950\ncellsize 50\nNODATA_value -9999\n41 42\n43 44\n'
    nested=io.BytesIO()
    with zipfile.ZipFile(nested,'w') as z:z.writestr('TQ27.asc',grid)
    outer=io.BytesIO()
    with zipfile.ZipFile(outer,'w') as z:z.writestr('data/tq/tq27_OST50GRID.zip',nested.getvalue())
    return outer.getvalue()
class TerrainAcquisitionTests(unittest.TestCase):
    def test_grid_reference_and_boundary_selection(self):
        self.assertEqual(grid_name(530000,180000),'TQ38')
        self.assertEqual(grid_name(325000,675000),'NT27')
        self.assertTrue(required_grids(BOUNDS))
        with self.assertRaises(ValueError):required_grids([130,40,131,41])
    def test_download_cache_integrity_and_provenance(self):
        data=package();digest=hashlib.md5(data).hexdigest()
        catalog=[{'area':'GB','format':'ASCII Grid and GML (Grid)','size':len(data),'md5':digest,'url':'https://api.os.uk/downloads/v1/products/Terrain50/downloads?redirect'}]
        response=Mock(status_code=200);response.__enter__=Mock(return_value=response);response.__exit__=Mock(return_value=False);response.iter_content.return_value=[data]
        with tempfile.TemporaryDirectory() as tmp:
            acq=Acquisition(Path(tmp)/'cache',{'retries':0})
            with patch.object(acq,'cached',return_value=(catalog,True)),patch('requests.get',return_value=response) as get,patch('voxel_mapper.studio.terrain_acquisition.required_grids',return_value={'TQ27'}):
                terrain,source=acquire(acq,BOUNDS,'job',Path(tmp)/'evidence')
                self.assertEqual(terrain.cell,50);self.assertEqual(source['package_md5'],digest)
                self.assertTrue((Path(tmp)/'evidence/TQ27.asc').is_file())
                self.assertEqual(acq.usage('job'),{'os-terrain50':1})
                acquire(acq,BOUNDS,'job2',Path(tmp)/'again')
                self.assertEqual(get.call_count,1)
                self.assertEqual(acq.usage('job2'),{})
    def test_budget_reached_before_download(self):
        data=package();catalog=[{'area':'GB','format':'ASCII','size':len(data),'md5':hashlib.md5(data).hexdigest(),'url':'https://api.os.uk/download'}]
        with tempfile.TemporaryDirectory() as tmp:
            acq=Acquisition(tmp,{'generation':0})
            with patch.object(acq,'cached',return_value=(catalog,True)),patch('requests.get') as get:
                with self.assertRaises(BudgetExceeded):acquire(acq,BOUNDS,'job',Path(tmp)/'out')
                get.assert_not_called()
    def test_untrusted_download_location_is_rejected(self):
        catalog=[{'area':'GB','format':'ASCII','size':1,'md5':'a'*32,'url':'http://example.com/file.zip'}]
        with tempfile.TemporaryDirectory() as tmp:
            acq=Acquisition(tmp)
            with patch.object(acq,'cached',return_value=(catalog,True)),patch('requests.get') as get:
                with self.assertRaisesRegex(ValueError,'unsupported location'):acquire(acq,BOUNDS,'job',Path(tmp)/'out')
                get.assert_not_called()
