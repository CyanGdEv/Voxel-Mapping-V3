import numpy as np
from tools.refine_wicker_track_geometry import descriptors


def test_track_direction_uses_horizontal_tangent_and_keeps_height():
    x=np.linspace(0,10,51)
    points=np.column_stack([x,2+x*.2,np.zeros_like(x)])
    original=points.copy()
    features,chain,distance=descriptors(points,np.array([[0,0],[10,0]]))
    assert np.allclose(points,original)
    assert np.allclose(features[:,7],1)
    assert np.allclose(chain,x)
    assert np.allclose(distance,0)
    assert np.all(features[:,3]<.3)


def test_vertical_support_is_not_horizontal_track():
    points=np.column_stack([np.zeros(51),np.linspace(0,10,51),np.zeros(51)])
    features,_,_=descriptors(points,np.array([[-2,0],[2,0]]))
    assert np.allclose(features[:,3],1)
    assert np.allclose(features[:,7],0)
