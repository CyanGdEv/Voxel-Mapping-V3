"""Reconstruct synthetic *source* evidence before comparing regional outputs.

Unlike packed-array stress fixtures, this exercises the Phase 55 regional
prepare function, rasterisation, materials, building shells and composer.
No paid data or live network I/O. Not proof of real-site source accuracy.
"""
import json
import tempfile
import unittest
from pathlib import Path
import numpy as np
from voxel_mapper.studio.large_world import partition
from voxel_mapper.studio.regional_patterns import composer
from voxel_mapper.studio.regional_variant import prepare
from voxel_mapper.studio.regional_world import coordinates
from voxel_mapper.studio.seam_audit import audit,normalise
from voxel_mapper.studio.regional_prepare import offline_guard

def polygon(x0,y0,x1,y1,group,toid,**properties):
    return {"type":"Feature","geometry":{"type":"Polygon","coordinates":[[[x0,y0],[x1,y0],[x1,y1],[x0,y1],[x0,y0]]]},
            "properties":{"TOID":toid,"DescriptiveGroup":group,"Make":"Manmade",**properties}}

def sources(root,bounds,features):
    import rasterio
    from rasterio.transform import from_origin
    root.mkdir(parents=True)
    w,s,e,n=bounds;h,width=n-s,e-w;tf=from_origin(w,n,1,1)
    z,x=np.indices((h,width));x=x+w;y=n-z-1
    dtm=np.full((h,width),100,np.float32);dsm=dtm.copy()
    # A building straddles the ownership boundary and lies within both halos.
    dsm[(x>=400028)&(x<400036)&(y>=340016)&(y<340024)]+=8
    for name,array in (("ea-dtm.tif",dtm),("ea-dsm.tif",dsm)):
        with rasterio.open(root/name,"w",driver="GTiff",width=width,height=h,count=1,dtype="float32",crs="EPSG:27700",transform=tf,nodata=-9999) as ds:ds.write(array,1)
    osdir=root/"os";osdir.mkdir()
    for suffix,items in (("Area",features),("Line",[]),("Point",[])):
        (osdir/f"Topography_Topographic{suffix}.geojson").write_text(json.dumps({"type":"FeatureCollection","features":items}),encoding="utf-8")
    (osdir/"acquisition-report.json").write_text(json.dumps({"layers":[{"complete":True}]}),encoding="utf-8")
    (root/"config.json").write_text(json.dumps({"park":"Synthetic cross-region GIS fixture","bounds_bng":bounds,
          "geometry_source":"OS","forest_generation":{"enabled":False},"building_material_styles":False}),encoding="utf-8")

class RegionalSourceParityTests(unittest.TestCase):
    def test_whole_grid_against_independently_prepared_regions(self):
        try:import rasterio,scipy,shapely
        except ImportError as exc:self.skipTest(str(exc))
        bounds=[400000,340000,400064,340032]
        features=[polygon(400000,340004,400064,340010,"Path","synthetic-path"),
                  polygon(400028,340016,400036,340024,"Building","synthetic-building")]
        plan=partition(bounds,32,16)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);packs=root/"packs";packs.mkdir()
            plan_path=root/"plan.json";plan_path.write_text(json.dumps(plan))
            with offline_guard():
                sources(root/"full-source",bounds,features)
                full=prepare(root/"full-source",root/"full-pack")
                self.assertGreater(full["counts"]["path_and_paving_cells"],0)
                self.assertEqual(full["counts"]["roof_cells"],64)
                for r in plan["regions"]:
                    source=root/(r["id"]+"-source")
                    sources(source,r["context_bounds_bng"],features)
                    meta=prepare(source,packs/r["id"])
                    self.assertGreater(meta["counts"]["path_and_paving_cells"],0)
                    self.assertEqual(meta["counts"]["roof_cells"],64)
            report=audit(plan_path,packs,workers=2,temp_root=root)
            self.assertTrue(report["passed"],report)
            with np.load(root/"full-pack/park.npz",allow_pickle=False) as a:whole=dict(a)
            base=full["ground_base_y"];full_compose=composer(full);checked=0
            for r in plan["regions"]:
                folder=packs/r["id"]
                meta=json.loads((folder/"park.json").read_text())
                self.assertEqual(meta["ground_base_y"],base)
                with np.load(folder/"park.npz",allow_pickle=False) as a:local=dict(a)
                local_compose=composer(meta)
                for gx,gz,cx,cz,owned in coordinates(plan,r):
                    if not owned:continue
                    a,ay=full_compose(whole,gx,gz,base);b,by=local_compose(local,cx,cz,base)
                    np.testing.assert_array_equal(normalise(a,ay),normalise(b,by),err_msg=f"Core chunk {gx},{gz}")
                    checked+=1
            self.assertEqual(checked,plan["chunks"])
