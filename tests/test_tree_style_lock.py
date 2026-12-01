from collections import Counter
from voxel_mapper.tree_style import reference_tree,active_style
from voxel_mapper.tree_reference_catalog import catalog,choose_reference
from voxel_mapper.forest_algorithm import generate


def test_only_user_twenty_tree_reference_set_is_enabled():
    cfg=active_style();assert cfg['active_style']=='reference_world_catalog'
    assert cfg['allowed_styles']==['reference_world_catalog']
    assert catalog(cfg)['reference_count']==20


def test_all_twenty_reference_dimensions_replay_approved_native_counts():
    cfg=active_style()
    for row in catalog(cfg)['examples']:
        assert choose_reference(row['observed_height'],row['observed_width'],cfg)['id']==row['id']
        blocks,_,_=reference_tree(row['observed_height'],row['observed_width'],1)
        leaves=sum(n.endswith('_leaves')for n in blocks.values())
        assert leaves==row['leaf_blocks']
        assert len(blocks)-leaves==row['wood_blocks']


def test_reference_styles_include_both_narrow_and_bushy_crowns():
    narrow,_,_=reference_tree(17,9,1);broad,_,_=reference_tree(17,13,1)
    assert sum(n.endswith('_leaves')for n in broad.values())>3*sum(n.endswith('_leaves')for n in narrow.values())


def test_cached_reference_templates_return_defensive_copies():
    first,_,_=reference_tree(13,7,1);expected=first.copy();first.clear()
    second,_,_=reference_tree(13,7,9)
    assert second==expected


def test_short_conifer_variants_never_form_negative_radius_powers():
    for seed in range(8):
        blocks,_=generate(('spruce',4,3),7310+seed)
        assert blocks and all(0<=p[1]<4 for p in blocks)
