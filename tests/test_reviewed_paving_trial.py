import numpy as np
from tools.paint_reviewed_paving_trial import connected_fill, brick_choice


def test_fill_keeps_holes_and_unseeded_components():
    mask = np.array([[1, 1, 0, 1], [1, 0, 0, 1]], dtype=bool)
    filled, distance = connected_fill(mask, [(0, 0)])
    assert filled.sum() == 3
    assert not filled[:, 3].any()
    assert not filled[1, 1]
    assert distance[1, 0] == 1


def test_coordinate_palette_is_repeatable_and_shape_equivalent():
    for x in range(100):
        assert brick_choice(x, 8) == brick_choice(x, 8)
        assert brick_choice(x, 8, 'slab').endswith('_slab')
        assert brick_choice(x, 8, 'stairs').endswith('_stairs')
