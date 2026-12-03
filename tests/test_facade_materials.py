import importlib.util
import unittest
import numpy as np
from voxel_mapper.facade_materials import MATERIALS,train_materials,material_candidates

def fixture():
    rng=np.random.default_rng(51)
    colours=np.array([[.65,.2,.1],[.85,.7,.4],[.25,.3,.25],[.45,.27,.15],
                      [.95,.95,.9],[.55,.55,.55],[.2,.55,.8]])
    x=[];y=[];b=[];g=[]
    for building in ("a","b","c","d"):
        for material,colour in zip(MATERIALS,colours):
            for _ in range(30):
                x.append(np.r_[np.clip(colour+rng.normal(0,.005,3),0,1),[.02,.02,.02]])
                y.append(material);b.append(building);g.append("capture-"+building)
    return {"features":x,"labels":y,"building_ids":b,"capture_groups":g,"held_out_buildings":["c","d"]}

@unittest.skipUnless(importlib.util.find_spec("sklearn"),"optional learning runtime")
class MaterialLearningTests(unittest.TestCase):
    def test_building_holdout_accuracy_and_abstention(self):
        samples=fixture();predict,report=train_materials(samples)
        self.assertGreater(report["accepted_accuracy"],.95)
        self.assertGreater(report["coverage"],.8)
        self.assertEqual(report["train_buildings"],2)
        self.assertFalse(report["production_promoted"])
        f=np.array(samples["features"][:2]).reshape(1,2,6)
        labels,scores=predict(f,[[True,False]])
        self.assertEqual(labels.tolist(),[[0,255]])
    def test_capture_leakage_and_missing_classes_rejected(self):
        s=fixture();s["capture_groups"][-1]=s["capture_groups"][0]
        with self.assertRaisesRegex(ValueError,"Capture leakage"):train_materials(s)
        s=fixture();s["labels"]=["brick"]*len(s["labels"])
        with self.assertRaises(ValueError):train_materials(s)
    def test_candidate_mapping_and_unknown_exclusion(self):
        face={"feature_id":"b","id":"f","origin_xyz":[15,70,4],"tangent_xz":[1,0]}
        a=material_candidates(face,np.array([[0,255,1]]),np.array([[.92,0,.91]]),"a"*64)
        self.assertEqual([r["xyz"] for r in a],[[15,70,4],[17,70,4]])
        self.assertEqual([r["block"] for r in a],["brick_block","sandstone"])
        self.assertEqual(a,material_candidates(face,np.array([[0,255,1]]),np.array([[.92,0,.91]]),"a"*64))
