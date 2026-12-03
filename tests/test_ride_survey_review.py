import json,tempfile,unittest
from pathlib import Path
import numpy as np
from voxel_mapper.ride_survey_acquisition import candidates
from voxel_mapper.survey import BASE
from voxel_mapper.public_evidence import sha
from tools.review_ride_scene import export_review,import_review
class RideSurveyReviewTests(unittest.TestCase):
    def test_advertised_dtm_cloud_pairs_only(self):
        rows=[]
        for year,roles in [("2024",["dtm"]),("2023",["dtm","point_cloud"]),("2022",["dtm","point_cloud"])]:
            for role in roles:
                prod="national_lidar_programme_"+role
                rows.append({"product":{"id":prod},"year":{"id":year},"tile":{"id":"SK0540"},"resolution":{"id":"1"},"uri":f"{BASE}/{prod}/{year}/1/SK0540"})
        self.assertEqual([r[0] for r in candidates({"count":len(rows),"results":rows})],["2023","2022"])
        with self.assertRaises(ValueError):candidates({"count":99,"results":rows})
    def test_review_preserves_coordinates_and_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);scene=d/"scene";scene.mkdir();path=scene/"scene.npz"
            np.savez(path,xyz_bng_odn=[[1.25,2.5,3.75],[1.5,2.5,3.75]],original_source_index=[7,9],provider_class=[5,1])
            (scene/"scene.json").write_text(json.dumps({"file":"scene.npz","sha256":sha(path),"source_sha256":"a"*64}))
            review=d/"review";export_review(scene,review);table=review/"points.csv"
            lines=table.read_text().splitlines();lines[1]+="ride_theming";table.write_text("\n".join(lines)+"\n")
            out=d/"approved.json";self.assertEqual(import_review(scene,table,review/"review-source.json",out),1)
            self.assertEqual(json.loads(out.read_text())["returns"][0]["source_index"],7)
            lines[1]=lines[1].replace("1.25","1.26");table.write_text("\n".join(lines)+"\n")
            with self.assertRaisesRegex(ValueError,"Original point changed"):import_review(scene,table,review/"review-source.json",d/"bad.json")
