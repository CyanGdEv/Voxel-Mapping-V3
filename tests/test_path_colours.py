import io,json,tempfile,unittest,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from tools.audit_path_colours import collect_cells

class ColourEvidenceTests(unittest.TestCase):
    def test_overlap_is_not_an_independent_observation_and_conflicts_withheld(self):
        with tempfile.TemporaryDirectory() as directory:
            archive=Path(directory)/'chips.zip'
            def png(a):
                b=io.BytesIO();Image.fromarray(a).save(b,format='PNG');return b.getvalue()
            samples=[]
            with zipfile.ZipFile(archive,'w') as z:
                for i in range(3):
                    rgb=np.full((1,2,3),100,dtype='uint8')
                    if i==2:rgb[0,0]=200
                    z.writestr(f'{i}.png',png(rgb));z.writestr(f'{i}-labels.png',png(np.array([[7,7]],dtype='uint8')))
                    samples.append({'image':f'{i}.png','labels':f'{i}-labels.png','source_group':'shared','georef':{'crs':'EPSG:27700','transform':[1,0,0,0,-1,1]}})
                z.writestr('manifest.json',json.dumps({'samples':samples}))
            cells,conflicts=collect_cells(archive)
            self.assertEqual(conflicts,1);self.assertEqual(len(cells),1)
            self.assertEqual(next(iter(cells.values())),(7,(100,100,100)))
