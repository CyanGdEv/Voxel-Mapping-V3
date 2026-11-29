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
