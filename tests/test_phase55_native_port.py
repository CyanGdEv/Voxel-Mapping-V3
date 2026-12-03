import io,json,tempfile,unittest
from pathlib import Path
import numpy as np
from tools.generate_surveyed_park import NAMES,ID,chunk_volume
from voxel_mapper.public_evidence import sha
from voxel_mapper.studio.bedrock_storage import available
from voxel_mapper.studio.phase55_native import export,palette,read_section,BLOCK_VERSION
from voxel_mapper.studio.bedrock_codec import encode_storage
import struct

@unittest.skipUnless(available(),'Native Bedrock component required')
class Phase55NativePortTests(unittest.TestCase):
    def test_every_upstream_block_name_and_state_survives(self):
        states=palette();ids=np.arange(4096,dtype=np.uint16).reshape(16,16,16)%len(states)
        raw=struct.pack('<BBb',9,1,4)+encode_storage([states[int(n)] for n in ids.transpose(0,2,1).ravel()],BLOCK_VERSION)
        self.assertTrue(np.array_equal(read_section(raw,4,states),ids))
    def test_composed_volume_full_readback_and_incremental_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);packed=p/'packed';packed.mkdir()
            a={k:np.full((16,16),-32768,np.int16) for k in ('roof_y','wall_top','seam_low','boundary_top','canopy_y','trunk_top')}
            a.update(ground_y=np.full((16,16),70,np.int16),ground_material=np.full((16,16),ID['grass_block'],np.uint16),roof_half=np.zeros((16,16),bool),step_slabs=np.zeros((16,16),bool),lowcover=np.zeros((16,16),np.uint16))
            # Exercise the entire native source palette without any Java conversion.
            a['ground_material'].flat[:len(NAMES)-1]=np.arange(1,len(NAMES),dtype=np.uint16)
            np.savez_compressed(packed/'park.npz',**a)
            meta={'park':'Port parity fixture · 世界','shape':[16,16],'ground_base_y':58,'spawn_xyz':[8,73,8],'native_palette':NAMES,'payload_sha256':sha(packed/'park.npz')}
            (packed/'park.json').write_text(json.dumps(meta))
            expected,start=chunk_volume(a,0,0,58)
            result=export(packed,p/'first.mcworld',p/'native',chunk_workers=1)
            import nbtlib as nbt
            level=nbt.File.parse(io.BytesIO((p/'native/level.dat').read_bytes()[8:]),byteorder='little')
            self.assertEqual(int(level['Difficulty']),0);self.assertEqual(int(level['Generator']),5)
            self.assertEqual(int(level['GameType']),1)
            self.assertTrue(result['archive_roundtrip_passed'])
            self.assertEqual(result['full_volume_voxels_checked'],expected.size)
            self.assertEqual(result['blocks'],np.count_nonzero(expected))
            warm=export(packed,p/'second.mcworld',p/'native2',prior_world=p/'first.mcworld',prior_report=p/'first.json',chunk_workers=2)
            self.assertEqual(warm['incremental_chunks']['reused_chunks'],1)
            self.assertEqual(warm['full_volume_voxels_checked'],expected.size)
    def test_synthetic_one_metre_dtm_dsm_uses_original_reconstruction(self):
        from voxel_mapper.studio.phase55_check import check
        with tempfile.TemporaryDirectory() as tmp:
            result=check(tmp)
            self.assertTrue(result['passed']);self.assertEqual(result['chunks'],4)
            self.assertEqual(result['roof_cells'],64)
            self.assertGreater(result['full_volume_voxels_checked'],result['blocks'])

    def test_vectorized_packing_roundtrips_all_used_palette_widths(self):
        from voxel_mapper.studio.phase55_native import encode_section
        states=palette()
        for count in (1,2,3,5,9,17,33,65,88):
            with self.subTest(count=count):
                expected=np.arange(4096,dtype=np.uint16).reshape(16,16,16)%count
                raw=struct.pack('<BBb',9,1,4)+encode_section(expected,states)
                np.testing.assert_array_equal(read_section(raw,4,states),expected)
