import tempfile,unittest
from pathlib import Path
import numpy as np
from voxel_mapper.mesh_surface import read_obj,voxelize,check_registration,audit_surface

class MeshSurfaceTests(unittest.TestCase):
    grid={"shape":[16,16],"transform":[1,0,100,0,-1,200],"vertical_offset_m":0}
    def world(self,p):
        p=np.asarray(p,float);return np.column_stack([p[:,0]+100,200-p[:,2],p[:,1]])
    def test_face_plane_and_no_edge_only_neighbours(self):
        v=self.world([[1,70,1],[3,70,1],[1,70,3]])
        cells,r=voxelize(v,np.array([[0,1,2]]),self.grid)
        self.assertEqual(set(cells),{(1,70,1),(1,70,2),(2,70,1)})
        self.assertEqual(r["solid_fill_voxels"],0)
    def test_closed_cube_remains_hollow(self):
        v=self.world([[x,y,z] for x in (1.2,4.8) for y in (70.2,73.8) for z in (1.2,4.8)])
        faces=[]
        for a,b,c,d in [(0,1,3,2),(4,5,7,6),(0,1,5,4),(2,3,7,6),(0,2,6,4),(1,3,7,5)]:
            faces.extend([[a,b,c],[a,c,d]])
        cells,r=voxelize(v,np.array(faces),self.grid)
        self.assertNotIn((2,71,2),cells);self.assertEqual(len(cells),56)
        self.assertEqual(r["inferred_faces"],0)
    def test_registration_and_ambiguous_faces(self):
        v=self.world([[1.1,70.2,1.1],[3.1,70.2,1.1],[1.1,70.2,3.1],[3.1,70.2,3.1]])
        checks=[{"vertex_index":i,"xyz_bng_odn":p.tolist()} for i,p in enumerate(v)]
        self.assertEqual(check_registration(v,checks)["rmse_m"],0)
        faces=np.array([[0,1,2],[1,3,2]])
        source={"crs":"EPSG:27700","vertical_datum":"ODN","axis_order":["easting","northing","ODN_height"],"units":"m","geometry_kind":"surveyed_mesh","observation_date":"2022-01-05","lineage":"survey","sha256":"a"*64}
        review=[{"face_index":i,"feature_id":"ride","role":role,"reviewed":True} for i,role in enumerate(("ride_track","ride_support"))]
        r=audit_surface(v,faces,self.grid,source,checks,review,measured_cells=[[1,70,1]])
        self.assertGreater(r["counts"]["mixed_reviewed_faces"],0);self.assertEqual(r["accepted_production_voxels"],0)
        checks[0]["xyz_bng_odn"][2]+=1
        with self.assertRaisesRegex(ValueError,"checkpoints failed"):check_registration(v,checks)
    def test_no_implicit_triangulation(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"mesh.obj";path.write_text("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nf 1 2 3 4\n")
            with self.assertRaisesRegex(ValueError,"Triangular"):read_obj(path)
            path.write_text("v 0 0 0\nv 1 0 0\nv 1 1 0\nf 1 2 3\n")
            v,f=read_obj(path);self.assertEqual(f.tolist(),[[0,1,2]])
