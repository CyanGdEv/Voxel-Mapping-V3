import json
import importlib.util
from pathlib import Path
import tempfile
import unittest
import zipfile

from voxel_mapper.structure_labels import normalise_world_archive,marker_colour,marker_annotation


class StructureLabelTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec('scipy'),'optional GIS neighbourhood dependency')
    def test_anchor_neighbourhood_prioritises_review_without_recursive_label_propagation(self):
        import numpy as np
        from voxel_mapper.structure_labels import nearby_review_candidates
        p=nearby_review_candidates([[0,0,0],[1.5,0,0],[3,0,0]],[[0,0,0]],[1],[True,False,False],radius=2)
        self.assertEqual(p['indices'].tolist(),[1]);self.assertEqual(p['training_target'].tolist(),[255]);self.assertEqual(p['distance_m'].tolist(),[1.5])

    def annotation(self,**overrides):
        args=dict(source_sha256='source',baseline_sha256='baseline',offset_xz=(2304,0),shape=(1088,2048),grid=[1,0,406912,0,-1,343984],source_occupied=True)
        args.update(overrides)
        marker={'xyz':[2405,95,730],'marker_colour':'brown','marker_block':'minecraft:brown_wool','before_block':'minecraft:green_concrete'}
        return marker_annotation(marker,{'brown':'ride_track'},**args)

    def test_semantic_labels_have_exact_grid_and_never_accept_geometry_edits(self):
        a=self.annotation();self.assertTrue(a['training_eligible']);self.assertEqual(a['training_target'],2)
        self.assertEqual(a['source_grid_voxel'],[101,95,730]);self.assertEqual(a['source_cell_centre_bng'],[407013.5,343253.5]);self.assertFalse(a['accepted_for_block_edits'])
        b=self.annotation(source_occupied=False);self.assertEqual(b['training_target'],255);self.assertEqual(b['annotation_role'],'nonreturn_surface_annotation')
        c=self.annotation(offset_xz=(0,0));self.assertEqual(c['training_target'],255);self.assertEqual(c['status'],'outside_registered_source_view')

    def test_unconfirmed_colours_and_preexisting_wool_are_not_training_labels(self):
        args=dict(source_sha256='s',baseline_sha256='b',offset_xz=(0,0),shape=(16,16),grid=[1,0,0,0,-1,16],source_occupied=True)
        marker={'xyz':[1,5,2],'marker_colour':'light_gray','marker_block':'minecraft:light_gray_wool','before_block':'minecraft:green_concrete'}
        a=marker_annotation(marker,{'white':'ride_support'},**args);self.assertEqual(a['training_target'],255);self.assertIsNone(a['semantic_label'])
        marker['before_block']=marker['marker_block'];a=marker_annotation(marker,{'light_gray':'ride_support'},**args);self.assertFalse(a['training_eligible'])
        marker.update(marker_colour='white',marker_block='minecraft:wool',before_block='minecraft:wool',before_states={'color':'brown'},marker_states={'color':'white'})
        self.assertTrue(marker_annotation(marker,{'white':'ride_support'},**args)['training_eligible'])
        marker.update(marker_colour='orange',marker_block='minecraft:orange_wool',before_block='minecraft:green_concrete',before_states={},marker_states={})
        self.assertEqual(marker_annotation(marker,{'orange':'queue_line'},**args)['training_target'],5)
        self.assertIsNone(marker_colour('minecraft:white_wool_slab',{}));self.assertEqual(marker_colour('minecraft:wool',{'color':'brown'}),'brown')

    def test_wrapper_normalisation_preserves_members_and_rejects_unsafe_or_multiple_worlds(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);source=root/'input.zip';expected={'level.dat':b'native','levelname.txt':b'world','db/CURRENT':b'manifest'}
            with zipfile.ZipFile(source,'w') as z:
                for name,content in expected.items():z.writestr('folder/'+name,content)
                z.writestr('__MACOSX/folder/._level.dat',b'wrapper-metadata')
            r=normalise_world_archive(source,root/'clean.zip');self.assertEqual(r['world_members_preserved'],3)
            with zipfile.ZipFile(root/'clean.zip') as z:
                self.assertEqual(set(z.namelist()),set(expected))
                for name,content in expected.items():self.assertEqual(z.read(name),content)
            for name,member in [('escape','folder/../escape'),('second','another/level.dat')]:
                path=root/(name+'.zip')
                with zipfile.ZipFile(path,'w') as z:
                    for key,value in expected.items():z.writestr('folder/'+key,value)
                    z.writestr(member,b'bad')
                with self.assertRaises(ValueError):normalise_world_archive(path,root/(name+'-out.zip'))

    def test_supervision_merges_area_copies_and_withholds_conflicting_targets(self):
        import io
        import numpy as np
        from voxel_mapper.structure_labels import pack_marker_supervision
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);v=np.array([[1,10,2],[2,11,3]],np.int32);p=root/'shape.npz'
            np.savez_compressed(p,voxels=v,measured_centroids=v+.5,linearity=[np.nan,.9],planarity=[np.nan,.05],scattering=[np.nan,.01],roughness=[np.nan,.01],source_return_counts=[4,10],source_vegetation_counts=[4,0],source_building_counts=[0,10])
            kwargs=dict(source_sha256='a'*64,baseline_sha256='b'*64,offset_xz=(0,0),shape=(16,16),grid=[1,0,0,0,-1,16],source_occupied=True)
            rows=[marker_annotation({'xyz':xyz,'marker_colour':'brown','marker_block':'minecraft:brown_wool','before_block':'minecraft:green_concrete'},{'brown':'ride_track'},**kwargs) for xyz in v.tolist()]
            annotations=root/'annotations.jsonl';annotations.write_text(''.join(json.dumps(r)+'\n' for r in rows));areas=[{'path':p,'origin_xz':[0,0]}]*2
            report=pack_marker_supervision(annotations,areas,root/'data.zip',source_shape=(16,16));self.assertEqual(report['samples'],2);self.assertEqual(report['overlapping_area_copies_merged'],2)
            with zipfile.ZipFile(root/'data.zip') as z:
                a=np.load(io.BytesIO(z.read('supervision.npz')));self.assertTrue(np.array_equal(a['valid'],np.isfinite(a['features'])));self.assertEqual(a['labels'].tolist(),[2,2])
            conflict={**rows[0],'training_target':1,'semantic_label':'ride_support'};annotations.write_text(''.join(json.dumps(r)+'\n' for r in rows+[conflict]))
            report=pack_marker_supervision(annotations,areas,root/'conflict.zip',source_shape=(16,16));self.assertEqual(report['samples'],1);self.assertEqual(report['conflicting_targets_withheld'],1)


@unittest.skipUnless(importlib.util.find_spec('amulet'),'optional isolated Bedrock environment')
class NativeMarkerTests(unittest.TestCase):
    def test_native_marker_diff_ignores_unused_palette_and_requires_reference_identity(self):
        import numpy as np
        import leveldb
        import struct
        from unittest.mock import patch
        from amulet_nbt import NamedTag,CompoundTag,StringTag,IntTag
        from amulet.level.formats.leveldb_world.interface.chunk.base_leveldb_interface import BaseLevelDBInterface
        from voxel_mapper.structure_labels import extract_markers,file_sha
        codec=BaseLevelDBInterface.__new__(BaseLevelDBInterface)
        tags=[NamedTag(CompoundTag({'name':StringTag('minecraft:'+n),'states':CompoundTag(),'version':IntTag(18168865)})) for n in ['air','green_concrete','brown_wool','white_wool','orange_wool']]
        tags[2]=NamedTag(CompoundTag({'name':StringTag('minecraft:wool'),'states':CompoundTag({'color':StringTag('brown')}),'version':IntTag(18168865)}))
        tail=struct.pack('<I',len(tags))+b''.join(t.save_to(compressed=False,little_endian=True) for t in tags)
        def encode(a):return b'\x09\x01\x05'+codec._encode_packed_array(a,min_bit_size=3)+tail
        base=np.zeros((16,16,16),np.uint16);base[2,1,3]=1
        changed=base.copy();changed[2,1,3]=2;changed[4,1,3]=3
        class Reader:
            def get_version_block(self,x,y,z,*args):
                class B:pass
                b=B();b.namespaced_name='minecraft:brown_wool' if x==2 else 'minecraft:white_wool';return b,None
            def close(self):pass
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);archives=[]
            for name in ['baseline','marked']:
                world=root/name;world.mkdir();(world/'level.dat').write_bytes(b'fixture');(world/'levelname.txt').write_text(name)
                db=leveldb.LevelDB(str(world/'db'),create_if_missing=True)
                try:
                    for x in range(10):
                        for z in range(10):db.put(struct.pack('<ii',x,z)+b'\x2f\x05',encode(changed if name=='marked' and x==z==0 else base))
                finally:db.close()
                archive=root/(name+'.zip')
                with zipfile.ZipFile(archive,'w') as out:
                    for p in world.rglob('*'):
                        if p.is_file():out.write(p,p.relative_to(world))
                archives.append(archive)
            packed=root/'packed';packed.mkdir();np.savez_compressed(packed/'sources.npz',point_chunk=np.array([0]),point_x=np.array([2]),point_y=np.array([81]),point_z=np.array([3]))
            (packed/'sources.json').write_text(json.dumps({'shape':[160,160],'model_inference':False,'payload_sha256':file_sha(packed/'sources.npz'),'grid_transform':[1,0,0,0,-1,160]}))
            with patch('amulet.load_level',return_value=Reader()):
                report=extract_markers(archives[1],archives[0],packed,root/'result',confirmed={'brown':'ride_track','white':'ride_support'},offset_xz=(0,0))
                self.assertEqual(report['markers'],2);self.assertEqual(report['training_labels'],{'ride_track':1});self.assertEqual(report['human_added_geometry_marks'],1);self.assertEqual(report['independently_decoded_marker_checks'],2)
                with self.assertRaisesRegex(ValueError,'identity/registration'):
                    extract_markers(archives[1],archives[0],packed,root/'bad',confirmed={'brown':'ride_track'},offset_xz=(0,0),minimum_matching_fraction=.999)
