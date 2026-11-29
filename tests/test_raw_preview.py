import importlib.util
import unittest

import numpy as np

from voxel_mapper.raw_preview import (rgb_indices,height_indices,unique_return_voxels,
    merge_reviewed,place_surface,finalize_display_heightmap,RGB,STONE,colour,validate_point_payload,point_voxel_position)


class RawPreviewTests(unittest.TestCase):
    def test_custom_point_offsets_and_overlay_validation(self):
        a={'point_chunk':np.array([0,3]),'point_x':np.array([2,7]),'point_z':np.array([4,8]),'point_y':np.array([-2,93]),'point_colour':np.array([1,2])}
        validate_point_payload(a,32,32)
        self.assertEqual(point_voxel_position(a,1,32,(640,1280)),[663,93,1304])
        a['point_chunk']=np.array([3,0])
        with self.assertRaisesRegex(ValueError,'Sorted'):validate_point_payload(a,32,32)
        a={key:np.repeat(value[:1],2) for key,value in a.items()}
        with self.assertRaisesRegex(ValueError,'Duplicate'):validate_point_payload(a,32,32)

    def test_audit_scope_excludes_preserved_raw_reference_at_smaller_offsets(self):
        from tools.verify_raw_preview import atlas_chunk_sets
        sources,markers=atlas_chunk_sets({'views':[{'source_shape':[16,16],'x_offset':0,'z_offset':3840,'points':False}],
                                         'platform_chunks_added':[]})
        self.assertEqual(sources,{(0,240)})
        self.assertNotIn((144,0),sources|markers)
        self.assertEqual(markers,{(0,238),(1,238),(2,238),(3,238)})

    def test_colour_quantisation_keeps_unknowns_and_surface_datum(self):
        rgb=np.array([[RGB[0],RGB[15]]],np.uint8)
        self.assertEqual(rgb_indices(rgb,np.array([[True,False]])).tolist(),[[1,STONE]])
        result=height_indices(np.array([[192.,np.nan,97.]]),98)
        self.assertEqual(result.tolist(),[[93,-32768,-2]])
        with self.assertRaises(ValueError):height_indices(np.array([1000.]),98)

    def test_voxel_bins_preserve_half_open_boundaries_and_class_conflicts(self):
        keys,palette,conflicts=unique_return_voxels(
            [0.1,0.9,1.,2.,-0.1,0.2],[93.1,93.9,94.,90.,90.,float('nan')],
            [0.1,0.9,0.,0.,0.,0.],[2,5,6,6,6,6],2,1)
        self.assertEqual(keys.tolist(),[157,542])
        self.assertEqual(palette.tolist(),[colour('magenta'),colour('white')])
        self.assertEqual(conflicts,1)

    def test_conflicting_reviewed_labels_remain_unknown(self):
        target=np.array([[1,255]],np.uint8);conflict=np.zeros((1,2),bool)
        merge_reviewed(target,np.array([[9,7]],np.uint8),conflict)
        merge_reviewed(target,np.array([[1,7]],np.uint8),conflict)
        self.assertEqual(target.tolist(),[[255,7]])
        self.assertTrue(conflict[0,0])


@unittest.skipUnless(importlib.util.find_spec('amulet'),'optional isolated Bedrock environment')
class NativeRawSurfaceTests(unittest.TestCase):
    def test_height_encoding_matches_minecraft_saved_observations(self):
        import json
        from pathlib import Path
        from amulet.api.chunk import Chunk
        from amulet.api.block import Block
        evidence=json.loads((Path(__file__).parent/'fixtures/minecraft_saved_v9_heights.json').read_text())
        for record in evidence['chunks']:
            c=Chunk(*record['chunk']);c.block_palette.get_add_block(Block('universal_minecraft','air'))
            solid=c.block_palette.get_add_block(Block('universal_minecraft','stone'))
            for sample in record['samples']:c.blocks[sample['local_x'],sample['top_block_y'],sample['local_z']]=solid
            finalize_display_heightmap(c)
            for sample in record['samples']:self.assertEqual(int(c.misc['height'][sample['local_z'],sample['local_x']]),sample['stored_height'])

    def test_surface_append_is_guarded_without_explicit_preview_opt_in(self):
        from tools.export_raw_preview import append_surface_preview
        with self.assertRaisesRegex(ValueError,'opt-in'):
            append_surface_preview(None,None,None,None,None,None)

    def test_skin_axes_negative_heights_and_unknown_cells(self):
        from amulet.api.chunk import Chunk
        from amulet.api.block import Block
        c=Chunk(0,0);c.block_palette.get_add_block(Block('universal_minecraft','air'))
        stone=c.block_palette.get_add_block(Block('universal_minecraft','stone'))
        h=np.full((16,16),-32768,np.int16);p=np.full((16,16),STONE,np.uint8)
        h[3,7]=-2;h[8,2]=93
        ids=np.zeros(23,np.uint32);ids[STONE]=stone
        place_surface(c,h,p,ids)
        self.assertEqual(c.blocks[7,-2,3],stone)
        self.assertEqual(c.blocks[2,93,8],stone)
        self.assertEqual(c.blocks[7,-3,3],0)
        self.assertEqual(c.blocks[3,93,7],0)
        finalize_display_heightmap(c)
        self.assertEqual(c.misc['height'][3,7],63)
        self.assertEqual(c.misc['height'][8,2],158)
        self.assertEqual(c.misc['height'][0,0],0)
        from amulet.level.formats.leveldb_world.interface.chunk.base_leveldb_interface import BaseLevelDBInterface
        import struct
        codec=BaseLevelDBInterface.__new__(BaseLevelDBInterface)
        raw=codec._encode_height(c)
        self.assertEqual(struct.unpack_from('<h',raw,2*(3*16+7))[0],63)
        self.assertEqual(struct.unpack_from('<h',raw,2*(8*16+2))[0],158)
