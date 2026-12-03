from tools.generate_surveyed_park import is_bridge_feature
from tools.repair_chessington_tiger_bridge import slab_at_surface


def test_compound_building_bridge_requires_bridge_handling():
    assert is_bridge_feature({'DescriptiveGroup':'Building,Structure','DescriptiveTerm':'Footbridge'})
    assert not is_bridge_feature({'DescriptiveGroup':'Building','DescriptiveTerm':None})


def test_deck_top_is_quantized_surface_not_terrain_or_block_bottom():
    for measured in [78.93,98.16,99,102.27]:
        y,states,top=slab_at_surface(measured)
        assert abs(top-measured)<=.25
        assert y+(.5 if states['minecraft:vertical_half']=='bottom'else 1)==top
