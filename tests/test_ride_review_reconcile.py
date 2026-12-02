import json,tempfile,unittest
from pathlib import Path
import numpy as np
from voxel_mapper.ride_review_reconcile import legacy_summary,reconcile
from voxel_mapper.public_evidence import sha
class ReconcileTests(unittest.TestCase):
    def test_actual_campaign_summary(self):
        r=legacy_summary(json.loads((Path(__file__).resolve().parents[1]/"docs/wicker_man_track_extraction_2026-11-29.json").read_text()))
        self.assertEqual(r["reviewed_track_voxels"],190)
        self.assertEqual(r["returns_in_track_voxels"],286)
        self.assertEqual(r["provider_vegetation_class_returns"],286)
        self.assertIn("ride_theming",r["possible_point_roles"])
        self.assertEqual(r["point_labels_accepted"],0)
    def test_mixed_returns_and_original_coordinate_replay(self):
        import laspy
        from pyproj import CRS
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);path=d/"source.las";side=d/"side.npz"
            h=laspy.LasHeader(point_format=6,version="1.4");h.scales=np.array([.01,.01,.01]);h.offsets=np.array([400000.,300000.,0.]);h.add_crs(CRS.from_epsg(27700))
            las=laspy.LasData(h);las.x=[400001.2,400001.4,400004.2];las.y=[300014.8]*3;las.z=[110.2,110.4,111.2]
            las.classification=[5,1,1];las.return_number=[1]*3;las.number_of_returns=[1]*3;las.write(path)
            coords=np.column_stack([np.asarray(las.x),np.asarray(las.z),np.asarray(las.y)])
            np.savez(side,original_source_index=np.array([2,0,1]),xyz_BNG_ODN=coords[[2,0,1]],review_state=[3,1,1])
            report={"extraction":{"source_hashes":{"cloud":sha(path)},"source_frame":{"horizontal_crs":"EPSG:27700","grid_transform":[1,0,400000,0,-1,300016],"vertical_offset_m":40}},"source_class_counts_within_selected_voxels":{"1":{"5":1,"1":1}}}
            r=reconcile(path,side,report,expected_sidecar_sha256=sha(side))
            self.assertEqual(r["counts"],{"provider_semantic_conflict":1,"point_review_required":2})
            self.assertEqual(r["point_review_queue"][0]["xyz"],r["point_review_queue"][1]["xyz"])
            self.assertTrue(all(x["point_role"]=="unknown" and not x["native_placement_eligible"] for x in r["point_review_queue"]))
            coords[0,1]+=.2
            np.savez(side,original_source_index=np.array([0,1,2]),xyz_BNG_ODN=coords,review_state=[1,1,3])
            with self.assertRaisesRegex(ValueError,"Coordinates differ"):reconcile(path,side,report,expected_sidecar_sha256=sha(side))
