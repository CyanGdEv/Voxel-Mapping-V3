import numpy as np
from tools.thorpe_bridge_profile_trial import longitudinal_profile


def test_profile_preserves_a_rising_bridge_instead_of_one_median():
    along=np.repeat(np.arange(40)+.5,5)
    heights=15+along*.04
    chain,smooth,raw=longitudinal_profile(along,heights)
    assert smooth[-1]-smooth[0]>1.3
    assert np.max(np.abs(np.diff(smooth)))<.1
    assert len(chain)==40


def test_profile_does_not_fill_an_unobserved_long_gap():
    along=np.r_[np.arange(6)+.5,np.arange(15,22)+.5]
    try:longitudinal_profile(along,np.full(len(along),15.))
    except ValueError as error:assert 'Missing cross-section'in str(error)
    else:raise AssertionError('Unobserved gap was filled')


def test_interior_vertical_jump_is_withheld():
    along=np.repeat(np.arange(40)+.5,5);heights=np.where(along<20,15.,20.)
    try:longitudinal_profile(along,heights)
    except ValueError as error:assert 'Abrupt interior'in str(error)
    else:raise AssertionError('Interior vertical jump became a deck')
