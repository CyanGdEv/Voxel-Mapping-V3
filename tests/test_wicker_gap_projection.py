import numpy as np
from tools.wicker_3d_gap_audit import project


def test_projection_clamps_route_ends_without_inventing_heights():
    xy=np.array([[-1,2],[5,3],[12,0]])
    distance,chain,segment=project(xy,np.array([[0,0],[10,0]]))
    assert np.allclose(distance,[np.sqrt(5),3,2])
    assert np.allclose(chain,[0,5,10])
    assert np.all(segment==0)


def test_degenerate_segment_does_not_break_route_chainage():
    distance,chain,segment=project(np.array([[4,1]]),np.array([[0,0],[0,0],[10,0]]))
    assert np.allclose(distance,1)
    assert np.allclose(chain,4)
    assert segment[0]==1
