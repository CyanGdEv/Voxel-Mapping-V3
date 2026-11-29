import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
import numpy as np
from voxel_mapper.public_evidence import reflectance,normalised_difference,pack_auxiliary,sha,sentinel_radiometry,acquire_soil_wcs


class PublicEvidenceTests(unittest.TestCase):
    def test_unavailable_soil_statistic_is_not_silently_replaced(self):
        calls=[]
        class Response:
            content=b'<WCS_Capabilities><name>clay_0-5cm_Q0.5</name></WCS_Capabilities>'
            def raise_for_status(self):pass
        def get(url,params,timeout):calls.append(params);return Response()
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError,'not currently advertised'):
                acquire_soil_wcs('clay','mean',[-1.9,52.98,-1.88,53.],Path(td)/'soil.tif',get=get)
        self.assertEqual(len(calls),1)

    def test_radiometric_offset_and_cloud_masks_precede_indices(self):
        red=reflectance(np.array([2000,2000,0]),.0001,-.1,[True,False,False])
        nir=reflectance(np.array([4000,4000,0]),.0001,-.1,[True,False,False])
        result=normalised_difference(nir,red,[True,True,True])
        self.assertAlmostEqual(float(result[0]),.5,places=6)
        self.assertTrue(np.isnan(result[1:]).all())
        self.assertTrue(np.isnan(normalised_difference(np.array([-1.,0.]),np.array([2.,0.]),[True,True])).all())
        item={'collection':'sentinel-2-l2a','assets':{'red':{'raster:bands':[{'scale':.0001,'offset':-.1}]}}}
        with self.assertRaisesRegex(ValueError,'legacy'):sentinel_radiometry(item,'red')
        item['collection']='sentinel-2-c1-l2a'
        self.assertEqual(sentinel_radiometry(item,'red'),(.0001,-.1))

    def test_auxiliary_preserves_labels_georef_and_shared_coarse_cells(self):
        import rasterio
        from rasterio.transform import from_origin
        from PIL import Image
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);raster=root/'soil.tif'
            with rasterio.open(raster,'w',driver='GTiff',width=2,height=2,count=1,dtype='float32',crs='EPSG:27700',
                               transform=from_origin(0,500,250,250),nodata=np.nan) as dst:
                dst.write(np.array([[21.,np.nan],[32.,44.]],np.float32),1)
            layer={'id':'soil-context','path':'soil.tif','sha256':sha(raster),'license':'CC-BY-4.0',
                   'lineage_family':'same-soil-model','units':'percent','evidence_type':'provider_prediction','ground_truth':False}
            catalog=root/'catalog.json';catalog.write_text(json.dumps({'layers':[layer]}))
            img=io.BytesIO();Image.fromarray(np.ones((4,4),np.uint8)).save(img,format='PNG');raw=img.getvalue()
            georef={'crs':'EPSG:27700','transform':[1,0,10,0,-1,490]}
            records=[{'sample_id':n,'image':'image.png','labels':'labels.png','georef':georef,'split_group':'same-area'} for n in ['a','b']]
            source=root/'input.zip'
            with zipfile.ZipFile(source,'w') as z:
                z.writestr('labels.png',raw);z.writestr('image.png',raw);z.writestr('manifest.json',json.dumps({'samples':records,'source_dataset_sha256':'ancestor-evidence'}))
            out=root/'output.zip';report=pack_auxiliary(source,catalog,out)
            self.assertEqual(report['aligned_samples'],2)
            with zipfile.ZipFile(out) as z:
                self.assertEqual(z.read('labels.png'),raw);self.assertEqual(z.read('image.png'),raw)
                m=json.loads(z.read('manifest.json'));self.assertEqual(m['samples'][0]['georef'],georef)
                self.assertEqual(m['source_dataset_sha256'],'ancestor-evidence')
                a=np.load(io.BytesIO(z.read(m['samples'][0]['auxiliary_context'])))
                b=np.load(io.BytesIO(z.read(m['samples'][1]['auxiliary_context'])))
                self.assertTrue(np.all(a['values']==21));self.assertTrue(np.all(a['valid']))
                self.assertTrue(np.array_equal(a['source_cell_ids'],b['source_cell_ids']))
                self.assertEqual(np.unique(a['source_cell_ids']).tolist(),[0])
            layer['ground_truth']=True;catalog.write_text(json.dumps({'layers':[layer]}))
            with self.assertRaisesRegex(ValueError,'ground truth'):pack_auxiliary(source,catalog,root/'bad.zip')
