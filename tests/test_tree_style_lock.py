from voxel_mapper.tree_style import reference_tree,active_style


def test_only_reference_style_and_fence_trunks_are_enabled():
    cfg=active_style();assert cfg['allowed_styles']==['slim_layered_fence']
    blocks,_,width=reference_tree(18,16,7310)
    assert width<=7
    assert set(blocks.values())=={'oak_fence','spruce_leaves'}
    assert all(blocks[(0,y,0)]=='oak_fence'for y in range(18))
    occupied={p[1]for p,name in blocks.items()if name=='spruce_leaves'}
    assert occupied
    assert any(y not in occupied for y in range(min(occupied),max(occupied)))


def test_style_is_repeatable_and_does_not_expand_observed_width():
    a,_,width=reference_tree(12,4,73);b,_,_=reference_tree(12,4,73)
    assert a==b and width<=4
