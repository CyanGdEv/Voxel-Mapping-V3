import unittest
import numpy as np
from tools.seal_towers_wall_openings import closed_profile
class SolidRuinEnvelopeTests(unittest.TestCase):
    def test_long_window_run_and_ring_seam_are_closed(self):
        actual=closed_profile([0,5,20,35],[5,35],[10,12],40)
        np.testing.assert_allclose(actual,[11,10,11,12])
    def test_no_source_does_not_invent_height(self):
        self.assertTrue(np.isnan(closed_profile([0,5],[],[],10)).all())
    def test_roof_completion_preserves_original_samples(self):
        from tools.complete_white_roof_envelopes import nearest_roof_profile
        levels,distance=nearest_roof_profile([[0,0],[10,0]],[12,15],[[0,0],[9,0],[10,0]])
        np.testing.assert_equal(levels,[12,15,15]);np.testing.assert_equal(distance,[0,1,0])

    def test_whole_envelope_audit_rejects_stale_gray_roof_and_partial_wall(self):
        import tempfile,json
        from pathlib import Path
        from unittest.mock import patch
        from tools.audit_solid_envelopes import verify
        class Reader:
            def __init__(self,path):pass
            def get(self,*xyz):return ('minecraft:oak_fence',{}) if xyz==(1,2,3) else ('minecraft:gray_wool',{})
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);walls=root/'walls.json';roof=root/'roof.json';output=root/'audit.json'
            walls.write_text(json.dumps({'wall_envelope_targets':[[1,2,3]],'features':[]}))
            roof.write_text(json.dumps({'surface_targets':[{'xyz':[4,5,6],'after':'minecraft:white_wool','states':{},'kind':'completed_white_wool_roof_surface'}],'features':[]}))
            with patch('tools.audit_solid_envelopes.NativeBlocks',Reader):
                with self.assertRaises(ValueError):verify(walls,roof,root,output)
            audit=json.loads(output.read_text());self.assertEqual(len(audit['nonfull_wall_targets']),1);self.assertEqual(len(audit['mismatched_roof_and_join_targets']),1)
