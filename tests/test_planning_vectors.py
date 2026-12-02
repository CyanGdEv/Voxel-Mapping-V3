import importlib.util,tempfile,unittest
from pathlib import Path
import numpy as np
from voxel_mapper.planning_vectors import inventory,register_plan,register_lines
class PlanningVectorTests(unittest.TestCase):
    def controls(self):
        s=100*.0254/72
        def rows(points):return [[x,y,400000+s*x,300000-s*y] for x,y in points]
        return rows([(0,0),(100,0),(100,100),(0,100)]),rows([(20,20),(80,30),(55,75)])
    def test_scale_and_held_out_checks(self):
        fit,check=self.controls()
        r=register_plan(fit,check,[0,0,100,100],100)
        self.assertLess(r["check_rmse_m"],1e-7)
        with self.assertRaisesRegex(ValueError,"scale"):register_plan(fit,check,[0,0,100,100],200)
        check[0][2]+=1
        with self.assertRaisesRegex(ValueError,"checkpoints"):register_plan(fit,check,[0,0,100,100],100)
    def test_only_reviewed_lines_within_hull(self):
        fit,check=self.controls();r=register_plan(fit,check,[0,0,100,100],100)
        page={"page":0,"vectors":[{"id":"a","primitive":"l","coordinates_pt":[[10,10],[90,90]],"source_sha256":"a"*64},
            {"id":"b","primitive":"l","coordinates_pt":[[10,10],[110,90]],"source_sha256":"a"*64},
            {"id":"c","primitive":"c","coordinates_pt":[[10,10],[20,20],[30,30],[40,40]],"source_sha256":"a"*64}]}
        f=register_lines(page,r,["a","b","c"]);self.assertEqual(len(f),1);self.assertFalse(f[0]["properties"]["placement_eligible"])
        with self.assertRaises(ValueError):register_lines(page,r,["missing"])
    @unittest.skipUnless(importlib.util.find_spec("pymupdf"),"optional planning runtime")
    def test_native_pdf_vectors_and_hints(self):
        import pymupdf
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"drawing.pdf"
            with pymupdf.open() as doc:
                page=doc.new_page(width=200,height=200)
                page.draw_line((10,10),(100,100))
                page.insert_text((10,150),"Scale 1:100; width 2500 mm")
                doc.save(path)
            r=inventory(path);self.assertEqual(r["vector_count"],1)
            self.assertEqual(r["pages"][0]["vectors"][0]["coordinates_pt"],[[10.,10.],[100.,100.]])
            hints=r["pages"][0]["dimension_and_scale_hints"]
            self.assertTrue(any(x.get("denominator")==100 for x in hints))
            self.assertTrue(any(x.get("metres")==2.5 for x in hints))
            self.assertFalse(r["training_eligible"])
