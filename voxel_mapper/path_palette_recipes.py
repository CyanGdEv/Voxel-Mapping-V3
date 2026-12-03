"""Exact user-approved paving recipes; IDs match numbered appearance evidence."""
RECIPES={
    1:[('brick_block',40),('hardened_clay',30),('polished_granite',20),('acacia_planks',10)],
    2:[('packed_mud',35),('brown_mushroom_block',25),('brown_terracotta',20),('mud_bricks',15),('acacia_planks',5)],
    3:[('gray_concrete',70),('gray_wool',30)],
    4:[('stone_bricks',35),('stone',20),('andesite',15),('polished_andesite',15),('cracked_stone_bricks',10),('cobblestone',5)],
}
NATIVE_STATES={'brown_mushroom_block':{'huge_mushroom_bits':14}}

def recipe_config():
    return {'schema':'user-paving-recipes-v1','label_namespace':'path_palette_appearance',
        'palettes':{str(code):list(choices)for code,choices in RECIPES.items()},
        'block_states':NATIVE_STATES,'weights_source':'user_2026-11-30',
        'labels':{'1':'Red Brick Paving','2':'Brown Brick Paving','3':'Asphalt','4':'Stone Paving'},
        'geometry_changed':False,'procedural_weathering_separate_from_base_recipe':True}

# Render-only transition recipe: the approved asphalt/stone mixes at70:30.
# It does not create a fifth training/material-evidence class.
WEATHERED_ASPHALT=[('gray_concrete',49),('gray_wool',21),('stone_bricks',10.5),('stone',6),('andesite',4.5),('polished_andesite',4.5),('cracked_stone_bricks',3),('cobblestone',1.5)]

def rendering_palettes():
    return {**RECIPES,5:WEATHERED_ASPHALT}
