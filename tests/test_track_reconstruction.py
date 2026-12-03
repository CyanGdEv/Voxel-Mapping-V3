import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from voxel_mapper.raw_preview import validate_preview_identity
from voxel_mapper.track_reconstruction import (fit_curve,curve_context,buffered_folds,shape_features,
    bridge_short_gaps,component_count,infer_local,train_local)


class PreviewIdentityTests(unittest.TestCase):
    def test_model_preview_requires_opt_in_identity_and_nonproduction_scope(self):
        from tools.export_raw_preview import sha
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)
            for name in ['sources.npz','model.pkl','predictions.npz']:(p/name).write_bytes(name.encode())
            meta={'payload_sha256':sha(p/'sources.npz'),'model_inference':True,
                  'production_repair':False,'preview_kind':'unaccepted_model_reconstruction',
                  'model_artifacts':{role:{'file':file,'sha256':sha(p/file)}
                    for role,file in [('model','model.pkl'),('predictions','predictions.npz')]}}
            with self.assertRaisesRegex(ValueError,'opt-in'):validate_preview_identity(p,meta)
            validate_preview_identity(p,meta,allow_model_preview=True)
            meta['production_repair']=True
            with self.assertRaisesRegex(ValueError,'diagnostic'):validate_preview_identity(p,meta,allow_model_preview=True)
            meta['production_repair']=False
            (p/'model.pkl').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'identity'):validate_preview_identity(p,meta,allow_model_preview=True)
            meta['model_artifacts']['model']['file']='../model.pkl'
            with self.assertRaisesRegex(ValueError,'filename'):validate_preview_identity(p,meta,allow_model_preview=True)


@unittest.skipUnless(importlib.util.find_spec('scipy'),'optional structural GIS runtime')
class TrackGeometryTests(unittest.TestCase):
    def test_degenerate_and_reversing_track_are_rejected(self):
        with self.assertRaises(ValueError):fit_curve(np.zeros((12,3)))
        t=np.linspace(0,2*np.pi,40)
        with self.assertRaises(ValueError):fit_curve(np.column_stack([np.cos(t)*10,np.zeros(len(t)),np.sin(t)*10]))

    def test_brackets_do_not_cross_occupied_or_protected_and_never_recurse(self):
        anchors=np.array([[0,0,0],[2,0,0],[7,0,0]])
        fill,links=bridge_short_gaps(anchors,anchors)
        self.assertEqual(fill.tolist(),[[1,0,0]])
        self.assertEqual(component_count(anchors),3)
        self.assertEqual(component_count(np.concatenate([anchors,fill])),2)
        for link in links:
            self.assertIn(link['start'],anchors.tolist());self.assertIn(link['end'],anchors.tolist())
            self.assertLessEqual(link['length_m'],2.5)
        fill,_=bridge_short_gaps(anchors,np.concatenate([anchors,[[1,0,0]]]))
        self.assertEqual(len(fill),0)
        fill,_=bridge_short_gaps(anchors,anchors,protected=[[1,0,0]])
        self.assertEqual(len(fill),0)
        fill,_=bridge_short_gaps(anchors,anchors,max_new_voxels=0)
        self.assertEqual(len(fill),0)
        with self.assertRaises(ValueError):bridge_short_gaps(anchors,anchors,max_gap_m=4)

    def test_measured_shape_axes_and_missing_neighbourhoods(self):
        t=np.arange(12.)
        vertical=np.column_stack([t*0,t,t*0])
        horizontal=np.column_stack([t+100,t*0,t*0])
        isolated=np.array([[200.,0,0]])
        p=np.concatenate([vertical,horizontal,isolated])
        f,names=shape_features(p,p[:,1],np.ones(len(p)))
        self.assertGreater(f[5,names.index('axis_vertical_3m')],.99)
        self.assertLess(f[17,names.index('axis_vertical_3m')],.01)
        self.assertTrue(np.isnan(f[-1,names.index('linearity_3m')]))
        self.assertEqual(f[-1,names.index('count_3m')],1)

    def test_buffered_holdouts_and_train_only_curve(self):
        from scipy.spatial import cKDTree
        t=np.arange(40.)
        track=np.column_stack([t,np.full(len(t),8),.005*t*t])
        support=track.copy();support[:,1]-=5
        xyz=np.concatenate([track,support]);labels=np.r_[np.full(40,2),np.full(40,1)]
        seen=[]
        for train,test in buffered_folds(xyz,labels,buffer_m=3):
            self.assertGreater(cKDTree(xyz[test][:,[0,2]]).query(xyz[train][:,[0,2]])[0].min(),3)
            self.assertFalse(set(train)&set(test));seen.extend(test)
            curve=fit_curve(xyz[train][labels[train]==2])
            self.assertTrue(np.isfinite(curve_context(xyz[test],curve)[1]).all())
        self.assertEqual(sorted(seen),list(range(80)))

    def test_model_score_cannot_escape_original_seed_reach_or_local_tube(self):
        class Certain:
            def predict_proba(self,x):return np.tile([0.,1.],(len(x),1))
        track=np.column_stack([np.arange(20.),np.zeros(20),np.zeros(20)])
        curve=fit_curve(track)
        model={'models':[Certain()],'curve':curve,'threshold':.8}
        query=np.array([[20,0,0],[21,0,6],[29,0,0]])
        take,*_=infer_local(model,query,np.zeros((3,1)),track)
        self.assertEqual(take.tolist(),[True,False,False])
        with self.assertRaises(ValueError):infer_local(model,query,np.zeros((3,1)),track,reach_m=100)


@unittest.skipUnless(importlib.util.find_spec('sklearn'),'optional structure-train extra')
class TrackLearningTests(unittest.TestCase):
    def test_real_classifier_folds_missing_features_and_reproducibility(self):
        t=np.arange(36.)
        track=np.column_stack([t,np.full(len(t),8),.005*t*t])
        support=track.copy();support[:,1]-=5
        xyz=np.concatenate([track,support]);labels=np.r_[np.full(36,2),np.full(36,1)]
        features=np.column_stack([xyz[:,1],np.full(len(xyz),np.nan)])
        model,report=train_local(xyz,labels,features,seeds=(41,))
        model2,report2=train_local(xyz,labels,features,seeds=(41,))
        self.assertEqual(report,report2)
        for fold in report['folds']:
            self.assertTrue(set(fold['curve_training_indices'])<=set(fold['train_indices']))
            self.assertFalse(set(fold['curve_training_indices'])&set(fold['test_indices']))
        self.assertGreater(report['diagnostics']['shape_only'][0]['recall'],.8)
        bad=labels.copy();bad[0]=255
        with self.assertRaisesRegex(ValueError,'reviewed'):train_local(xyz,bad,features,seeds=(41,))


@unittest.skipUnless(importlib.util.find_spec('shapely'),'optional mapped circuit runtime')
class MappedCircuitTests(unittest.TestCase):
    @staticmethod
    def circuit():
        from pyproj import Transformer
        project=Transformer.from_crs(3857,4326,always_xy=True)
        coords={1:(0,0),2:(20,0),3:(20,20),4:(0,20)}
        result=[]
        for ident,nodes in [(10,[1,2]),(11,[3,2]),(12,[3,4]),(13,[4,1])]:
            result.append({'type':'way','id':ident,'nodes':nodes,'tags':{'roller_coaster':'track'},
                'geometry':[dict(zip(['lon','lat'],project.transform(coords[n][0],-coords[n][1])))for n in nodes]})
        return result

    def test_shared_node_reversed_ways_form_complete_horizontal_circuit(self):
        from voxel_mapper.track_reconstruction import mapped_track_circuit,project_track_points
        ways=self.circuit();ways[0]['tags']['covered']='yes'
        r=mapped_track_circuit(ways,[[5,1],[10,1]],[1,0,0,0,-1,0],'EPSG:3857')
        self.assertTrue(r['closed']);self.assertAlmostEqual(r['horizontal_length_m'],80,places=5)
        self.assertEqual(r['path_xz'].shape[1],2);self.assertEqual(len(r['ways']),4)
        self.assertTrue(any(w['reversed']for w in r['ways']));self.assertEqual(sum(r['covered_segments']),1);self.assertAlmostEqual(r['mapped_covered_horizontal_length_m'],20.,places=5)
        distance,chainage,_=project_track_points([[5,1],[21,8]],[[0,0],[20,0],[20,20]])
        np.testing.assert_allclose(distance,[1,1]);np.testing.assert_allclose(chainage,[5,28])

    def test_open_branched_or_incomplete_mapping_never_becomes_closed_track(self):
        from voxel_mapper.track_reconstruction import mapped_track_circuit
        for kind in ['open','branch','missing_geometry','coordinate_conflict']:
            ways=self.circuit()
            if kind=='open':ways.pop()
            if kind=='branch':
                extra=dict(ways[0]);extra.update(id=99,nodes=[1,5],geometry=[ways[0]['geometry'][0],{'lon':-.0001,'lat':0.}]);ways.append(extra)
            if kind=='missing_geometry':ways[0]['geometry'].pop()
            if kind=='coordinate_conflict':ways[1]['geometry'][-1]={'lon':.00015,'lat':0.}
            with self.assertRaises(ValueError,msg=kind):mapped_track_circuit(ways,[[5,1]],[1,0,0,0,-1,0],'EPSG:3857')


@unittest.skipUnless(importlib.util.find_spec('sklearn'),'optional learning runtime')
class CircuitLearningTests(unittest.TestCase):
    def test_reversing_circuit_diagnostics_have_buffered_reviewed_only_folds(self):
        from voxel_mapper.track_reconstruction import train_circuit_shapes
        from scipy.spatial import cKDTree
        t=np.linspace(0,2*np.pi,90,endpoint=False)
        track=np.column_stack([np.cos(t)*20,np.full(len(t),8.),np.sin(t)*20]);support=track.copy();support[:,1]=2
        xyz=np.concatenate([track,support]);labels=np.r_[np.full(90,2),np.full(90,1)]
        features=np.column_stack([xyz[:,1],np.zeros(len(xyz))])
        model,report=train_circuit_shapes(xyz,labels,features,seeds=(41,))
        self.assertEqual(len(model['models']),1);self.assertEqual(report['runs'][0]['recall'],1.)
        seen=[]
        for fold in report['folds']:
            train,test=fold['train_indices'],fold['test_indices'];seen.extend(test)
            self.assertGreater(cKDTree(xyz[test][:,[0,2]]).query(xyz[train][:,[0,2]])[0].min(),3.)
        self.assertEqual(sorted(seen),list(range(len(xyz))))
        labels[0]=255
        with self.assertRaisesRegex(ValueError,'Reviewed'):train_circuit_shapes(xyz,labels,features,seeds=(41,))


@unittest.skipUnless(importlib.util.find_spec('laspy'),'optional original-return runtime')
class TrackReturnExtractionTests(unittest.TestCase):
    def test_original_fields_and_point_ordinals_survive_without_promoting_candidates(self):
        import laspy
        from pyproj import CRS
        from tools.extract_mapped_track import extract_returns
        with tempfile.TemporaryDirectory()as td:
            r=Path(td);header=laspy.LasHeader(point_format=3,version='1.2');header.scales=[.01,.01,.01];header.add_crs(CRS.from_epsg(27700))
            header.add_extra_dim(laspy.ExtraBytesParams(name='Amplitude',type=np.uint16,scales=[.01],offsets=[0.]))
            # Unregistered opaque bytes reproduce the real source's metadata
            # shape: preserve them, rather than rewriting ExtraBytes dimensions.
            header.point_format.add_extra_dimension(laspy.ExtraBytesParams(name='ExtraBytes',type=np.dtype('13u1')))
            source=laspy.LasData(header);source.x=[100.25,101.25,102.25];source.y=[199.75,198.75,197.75];source.z=[110.25,111.25,112.25];source.intensity=[10,20,30];source.classification=[5,6,2];source.return_number=[1,1,1];source.number_of_returns=[1,1,1];source.Amplitude=[1.,2.,3.];source.ExtraBytes=np.arange(39,dtype=np.uint8).reshape(3,13);source.write(r/'original.las')
            report=extract_returns(r/'original.las',np.array([[0,12,0]]),np.array([[1,13,1]]),np.array([.85]),{'shape':[16,16],'grid_transform':[1,0,100,0,-1,200],'vertical_offset_m':98,'crs':'EPSG:27700'},r/'track.laz')
            data=laspy.read(r/'track.laz');self.assertEqual(report['extracted_returns'],2)
            np.testing.assert_array_equal(data.ExtraBytes,source.ExtraBytes[:2]);np.testing.assert_allclose(data.Amplitude,[1.,2.])
            self.assertEqual(list(data.classification),[5,6]);self.assertEqual(list(data.intensity),[10,20]);np.testing.assert_allclose(data.x,[100.25,101.25]);np.testing.assert_allclose(data.z,[110.25,111.25])
            before=(r/'original.las').read_bytes()
            with self.assertRaisesRegex(ValueError,'Fresh distinct'):extract_returns(r/'original.las',np.array([[0,12,0]]),np.array([[1,13,1]]),np.array([.85]),{'shape':[16,16],'grid_transform':[1,0,100,0,-1,200],'vertical_offset_m':98,'crs':'EPSG:27700'},r/'original.las')
            self.assertEqual((r/'original.las').read_bytes(),before)
            with np.load(r/'track.annotations.npz') as archive:sidecar=dict(archive)
            self.assertEqual(list(sidecar['original_source_index']),[0,1]);self.assertEqual(list(sidecar['track_review_state']),[1,2]);self.assertTrue(np.isnan(sidecar['track_model_score'][0]));self.assertAlmostEqual(float(sidecar['track_model_score'][1]),.85,places=6)


@unittest.skipUnless(importlib.util.find_spec('amulet'),'isolated native Bedrock runtime')
class NativeIsolatedTrackTests(unittest.TestCase):
    def test_isolated_view_reopens_every_point_and_copies_no_park_records(self):
        from tools.export_track_comparison import export_isolated
        from tools.export_raw_preview import sha
        from voxel_mapper.raw_preview import colour
        with tempfile.TemporaryDirectory()as td:
            r=Path(td);preview=r/'preview';preview.mkdir()
            np.savez_compressed(preview/'sources.npz',track=np.full((16,16),colour('light_gray'),np.uint8),inspection_floor_y=np.full((16,16),70,np.int16),
                point_chunk=np.zeros(3,np.int32),point_x=np.array([1,2,4],np.uint8),point_z=np.array([1,2,4],np.uint8),
                point_y=np.array([82,83,84],np.int16),point_colour=np.array([colour('red'),colour('yellow'),colour('brown')],np.uint8))
            for name in ['model.pkl','predictions.npz']:(preview/name).write_bytes(name.encode())
            meta={'shape':[16,16],'model_inference':True,'geometry_inference':True,'semantic_review':True,
                'preview_kind':'unaccepted_model_reconstruction','production_repair':False,'payload_sha256':sha(preview/'sources.npz'),
                'model_artifacts':{role:{'file':name,'sha256':sha(preview/name)}for role,name in [('model','model.pkl'),('predictions','predictions.npz')]}}
            (preview/'sources.json').write_text(json.dumps(meta))
            (preview/'layout.json').write_text(json.dumps({'name':'Isolated track fixture','spawn_xyz':[2310,90,6],'direction_markers':False,
                'views':[{'title':'track','role':'track','height_role':'inspection_floor_y','points':True,'x_offset':2304,'z_offset':0}]}))
            report=export_isolated(preview,r/'track.mcworld',r/'native',r/'report.json')
            self.assertEqual(report['park_source_records_copied'],0);self.assertEqual(report['independent_track_block_checks'],3)
            self.assertEqual(report['native_verification']['new_nonair_blocks'],259)
            self.assertEqual(report['native_verification']['native_heightmap_columns_checked'],256)
