import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
import numpy as np
from voxel_mapper.studio.large_world import partition
from voxel_mapper.studio.regional_world import coordinates,check_overlap,read_plan,assemble,regional_workers,bounded_parallel
from threading import Barrier,get_ident
from unittest.mock import patch
from contextlib import closing
from voxel_mapper.studio.regional_world import ChunkBatch,write_chunk_limit,select_workers,calibrate_workers,verify_chunk
from voxel_mapper.public_evidence import sha

class RegionTests(unittest.TestCase):
    def test_worker_calibration_selection(self):
        self.assertEqual(select_workers({1:1.,2:.96,4:1.2}),1)
        self.assertEqual(select_workers({1:1.,2:.75,4:.7}),4)
        self.assertEqual(select_workers({1:1.,2:.7,4:.7}),2)
        self.assertEqual(calibrate_workers(lambda x:x,range(8),4),(1,{}))
        with self.assertRaises(ValueError):calibrate_workers(lambda x:x,range(65),4)

    def test_empty_section_validation(self):
        import struct
        from voxel_mapper.studio.regional_world import records_for
        from voxel_mapper.studio.phase55_native import BIOMES
        prefix=struct.pack("<ii",0,0)
        class DB:
            def __init__(self,records):self.records=records
            def get(self,k):return self.records[k]
        air=np.zeros((16,16,16),np.uint16)
        data={prefix+b"\x2c":b"\x2a",prefix+b"\x36":struct.pack("<i",2),
              prefix+b"\x2b":np.zeros((16,16),dtype="<i2").tobytes()+BIOMES}
        db=DB(data);self.assertEqual(verify_chunk(db,0,0,air,0,lambda raw,sy:air),(98304,3))
        v=air.copy();v[0,0,0]=1
        with self.assertRaisesRegex(ValueError,"readback differs"):verify_chunk(db,0,0,v,0,lambda raw,sy:air)
        data[prefix+b"\x2f"+struct.pack("b",-4)]=b"unexpected"
        with self.assertRaisesRegex(ValueError,"readback differs"):verify_chunk(db,0,0,air,0,lambda raw,sy:v)

    def test_bounded_write_batch(self):
        class DB:
            def __init__(self):self.calls=[];self.data={}
            def batch(self,records):self.calls.append(dict(records));self.data.update(records)
        db=DB();stats={k:0 for k in ("native_write_s","immediate_readback_s","write_batches","written_chunks","max_batch_chunks","max_batch_payload_bytes")}
        v=np.zeros((16,16,16),np.uint16);verified=[]
        def verify(db,x,z,v,y,decode):
            self.assertIn(bytes([x]),db.data);verified.append(x)
        batch=ChunkBatch(db,None,lambda:None,stats,limit=3,max_bytes=20000,verify=verify)
        for x in range(5):batch.add(x,0,v,0,{bytes([x]):b"v"})
        batch.flush()
        self.assertEqual([len(x) for x in db.calls],[2,2,1])
        self.assertEqual(verified,list(range(5)))
        self.assertEqual(stats["written_chunks"],5)
        self.assertLessEqual(stats["max_batch_payload_bytes"],20000)
        for invalid in (0,65,True,2.5):
            with self.assertRaises(ValueError):write_chunk_limit(invalid)

    def test_worker_limits(self):
        self.assertEqual(regional_workers(cpu_count=12),8)
        self.assertEqual(regional_workers(cpu_count=2),1)
        self.assertEqual(regional_workers(16,cpu_count=6),6)
        for invalid in (True,0,17,2.5):
            with self.assertRaises(ValueError):regional_workers(invalid,cpu_count=16)
    def test_parallel_order_and_coordinator(self):
        barrier=Barrier(2,timeout=5)
        main=get_ident();seen=[]
        def task(value):
            barrier.wait()
            return value,get_ident()
        def checkpoint():seen.append(get_ident())
        with closing(bounded_parallel(task,range(4),2,checkpoint)) as stream:
            results=list(stream)
        self.assertEqual([v for v,_ in results],list(range(4)))
        self.assertEqual(len({tid for _,tid in results}),2)
        self.assertTrue(all(tid==main for tid in seen))
        self.assertTrue(all(tid!=main for _,tid in results))
    def test_worker_exception(self):
        def task(value):
            if value==1:raise RuntimeError("test worker failure")
            return value
        with self.assertRaisesRegex(RuntimeError,"test worker failure"):
            with closing(bounded_parallel(task,range(4),2)) as stream:list(stream)

    def test_overlap_gate(self):
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE TABLE chunks(x INTEGER,z INTEGER,digest TEXT,owner INTEGER,PRIMARY KEY(x,z))")
            check_overlap(db,0,0,"a",False);check_overlap(db,0,0,"a",True)
            with self.assertRaisesRegex(ValueError,"overlap differs"):check_overlap(db,0,0,"b",False)
            with self.assertRaisesRegex(ValueError,"Duplicate"):check_overlap(db,0,0,"a",True)
    def test_global_core_ownership(self):
        p=partition([0,0,64,48],32,16)
        owned=[(x,z) for r in p["regions"] for x,z,_,_,own in coordinates(p,r) if own]
        self.assertEqual(len(owned),12);self.assertEqual(len(set(owned)),12)
    def test_plan_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=partition([0,0,32,32],16,16);path=Path(tmp)/"plan.json"
            path.write_text(json.dumps(p));self.assertEqual(read_plan(path),p)
            p["chunks"]=99;path.write_text(json.dumps(p))
            with self.assertRaises(ValueError):read_plan(path)
    def test_native_synthetic_resume(self):
        try:
            from voxel_mapper.studio.bedrock_storage import available
            from tools.generate_surveyed_park import NAMES,ID
        except ImportError as exc:self.skipTest(str(exc))
        if not available():self.skipTest("Optional native storage unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);packs=root/"packs";packs.mkdir()
            p=partition([400000,340000,400064,340032],32,16)
            plan=root/"plan.json";plan.write_text(json.dumps(p))
            for r in p["regions"]:
                folder=packs/r["id"];folder.mkdir()
                w,s,e,n=r["context_bounds_bng"];shape=(n-s,e-w)
                blank=np.full(shape,-32768,np.int16);ground=np.full(shape,32,np.int16)
                arrays={"ground_y":ground,"ground_material":np.full(shape,ID["stone"],np.uint16),
                        "roof_y":blank,"wall_top":blank,"boundary_top":blank,"canopy_y":blank,"trunk_top":blank,
                        "step_slabs":np.zeros(shape,bool),"lowcover":np.zeros(shape,np.uint16),
                        "seam_low":blank,"roof_half":np.zeros(shape,bool)}
                np.savez(folder/"park.npz",**arrays)
                cw,cs,ce,cn=r["core_bounds_bng"]
                meta={"bounds_bng":[w,s,e,n],"shape":list(shape),"grid_transform":[1,0,w,0,-1,n],"crs":"EPSG:27700",
                      "native_palette":NAMES,"vertical_offset_m":-32,"ground_base_y":20,"spawn_xyz":[cw-w+1,35,n-cn+1],
                      "payload_sha256":sha(folder/"park.npz")}
                (folder/"park.json").write_text(json.dumps(meta))
            def stop(event):
                if event["stage"]=="region_verified":raise RuntimeError("synthetic interruption")
            with self.assertRaisesRegex(RuntimeError,"synthetic interruption"):
                assemble(plan,packs,root/"work",root/"world.mcworld",workers=2,write_chunks=2,progress=stop)
            self.assertFalse((root/"world.mcworld").exists())
            events=[];replay=[]
            report=assemble(plan,packs,root/"work",root/"world.mcworld",workers=1,write_chunks=1,progress=events.append,on_verified_chunk=lambda x,z,v,start:replay.append((x,z)))
            self.assertEqual(len(replay),8)
            self.assertEqual(len(set(replay)),8)
            self.assertEqual(report["performance"]["write_statistics"]["written_chunks"],4)
            self.assertEqual(events[0]["stage"],"resumed")
            self.assertEqual(report["chunks"],8)
            self.assertEqual(report["full_volume_voxels_checked"],8*16*384*16)
            self.assertTrue(report["archive_roundtrip_passed"])

            # Fresh parallel assembly must produce the same exact native records.
            samples=[]
            parallel=assemble(plan,packs,root/"parallel-work",root/"parallel.mcworld",workers=2,write_chunks=16,on_verified_chunk=lambda x,z,v,start:samples.append((x,z,int(np.count_nonzero(v)))))
            self.assertEqual(len(samples),8)
            self.assertEqual(len({(x,z) for x,z,_ in samples}),8)
            self.assertEqual(sum(n for _,_,n in samples),parallel["blocks"])
            from voxel_mapper.studio.phase55_native import compare_records
            from voxel_mapper.studio.bedrock_storage import Database
            with Database(root/"work/native/db") as a,Database(root/"parallel-work/native/db") as b:
                self.assertGreater(compare_records(a.items(),b.items()),0)
            self.assertEqual(parallel["blocks"],report["blocks"])
            self.assertEqual(parallel["full_volume_voxels_checked"],report["full_volume_voxels_checked"])
            self.assertEqual(parallel["performance"]["active_region_packs"],1)

            # The detail reader must use the actual validated archive, not an
            # approximation reconstructed from its preview surface tiles.
            import shutil,base64
            from voxel_mapper.studio.detail_stream import DetailSession
            folder=root/"worlds"/"abcdef123456";folder.mkdir(parents=True)
            private=root/"private-regional"/folder.name;private.mkdir(parents=True)
            shutil.copyfile(plan,private/"plan.json")
            shutil.copyfile(root/"parallel.mcworld",folder/"regional.mcworld")
            (folder/"job.json").write_text(json.dumps({"status":"completed","request":{"engine":"regional-offline"},"plan_sha256":p["plan_sha256"]}))
            (folder/"export-validation.json").write_text(json.dumps(parallel))
            session=DetailSession()
            try:
                info=session.open(root,folder);self.assertEqual((info["width_chunks"],info["height_chunks"]),(4,2))
                payload=session.read(folder.name,0,0)
                volume=np.frombuffer(base64.b64decode(payload["data"]),dtype="<u2").reshape(18,384,18)
                self.assertEqual(int(volume[1,32+64,1]),ID["stone"])
                self.assertEqual(int(volume[1,33+64,1]),0)
                self.assertEqual(int(volume[17,32+64,1]),ID["stone"])
                self.assertFalse(volume[0].any())
                with self.assertRaises(ValueError):session.read(folder.name,4,0)
            finally:session.close()
            self.assertEqual(sha(folder/"regional.mcworld"),parallel["output_sha256"])

            self.assertEqual(parallel["performance"]["write_statistics"]["write_batches"],2)
            self.assertEqual(parallel["performance"]["write_statistics"]["written_chunks"],8)
            # Fail after a durable native batch, before region journal commit.
            native_batch=Database.batch
            def fail_after_write(db,values):
                native_batch(db,values)
                raise RuntimeError("synthetic mid-region write interruption")
            with patch.object(Database,"batch",fail_after_write):
                with self.assertRaisesRegex(RuntimeError,"mid-region"):
                    assemble(plan,packs,root/"crash-work",root/"crash.mcworld",workers=2,write_chunks=2)
            self.assertFalse((root/"crash.mcworld").exists())
            recovered=assemble(plan,packs,root/"crash-work",root/"crash.mcworld",workers=None,write_chunks=16)
            self.assertEqual(recovered["blocks"],parallel["blocks"])
            with Database(root/"crash-work/native/db") as a,Database(root/"parallel-work/native/db") as b:
                self.assertGreater(compare_records(a.items(),b.items()),0)
