import tempfile,unittest
from pathlib import Path
from voxel_mapper.geometry_evidence_gate import audit_geometry,verified_sources
from voxel_mapper.public_evidence import sha
from tools.add_environment_details import prepare_details
def proposal(id="a",pos=(2,70,3),feature="ride",kind="lidar_return"):
    return {"id":id,"xyz":list(pos),"feature_id":feature,"geometry_kind":kind}
def obs(pos=(2,70,3),feature="ride",state="occupied",reviewed=True):
    return {"xyz":list(pos),"feature_id":feature,"state":state,"kind":"lidar_return","source_id":"s","reviewed":reviewed}
class GeometryEvidenceTests(unittest.TestCase):
    def test_only_exact_reviewed_evidence(self):
        p=[proposal(),proposal("b",(3,70,3)),proposal("c",kind="procedural_template")]
        r=audit_geometry(p,[obs()],{"s":{}})
        self.assertEqual(r["counts"],{"directly_supported_review_candidate":1,"missing_direct_evidence":1,"inferred_geometry_withheld":1})
        self.assertFalse(r["native_placement_performed"])
    def test_conflicts_protection_and_review(self):
        p=[proposal()]
        for rows,protected,status in [
            ([obs(),obs(state="free")],[],"conflicting_evidence"),
            ([obs(),obs(feature="other")],[],"conflicting_evidence"),
            ([obs()],[(2,70,3)],"protected"),
            ([obs(reviewed=False)],[],"missing_direct_evidence")]:
            self.assertEqual(audit_geometry(p,rows,{"s":{}},protected=protected)["counts"],{status:1})
    def test_source_hash_and_registration(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"survey.bin";path.write_bytes(b"source")
            s={"id":"s","file":path.name,"sha256":sha(path),"registration_rmse_m":.2,
               "observation_date":"2022-01-05","crs":"EPSG:27700","vertical_datum":"ODN"}
            self.assertIn("s",verified_sources([s],tmp))
            with self.assertRaises(ValueError):verified_sources([{**s,"registration_rmse_m":.8}],tmp)
            path.write_bytes(b"changed")
            with self.assertRaises(ValueError):verified_sources([s],tmp)
    def test_generic_furniture_requires_explicit_preview(self):
        with self.assertRaisesRegex(ValueError,"inferred preview"):
            prepare_details(None,None,None)
