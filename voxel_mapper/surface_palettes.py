"""Physical surface palettes. Separate namespace from path class and training IDs."""
from voxel_mapper.path_palette_recipes import RECIPES,WEATHERED_ASPHALT
# First four patterns remain exactly user-approved. Other mixes are proposed
# visual approximations, not claims about composition of physical materials.
PALETTES={1:RECIPES[1],2:RECIPES[2],3:RECIPES[3],4:RECIPES[4],
 5:WEATHERED_ASPHALT,
 6:[("light_gray_concrete",65),("stone",20),("polished_andesite",15)],
 7:[("gravel",70),("andesite",20),("cobblestone",10)],
 8:[("oak_planks",75),("spruce_planks",20),("acacia_planks",5)],
 9:[("sandstone",35),("gravel",30),("smooth_sandstone",20),("brown_terracotta",15)],
 10:[("gray_concrete",50),("black_concrete",25),("gray_wool",25)],
 11:[("stone_bricks",45),("cracked_stone_bricks",20),("light_gray_concrete",25),("andesite",10)],
 12:[("cobblestone",55),("andesite",25),("mossy_cobblestone",10),("stone",10)],
 13:[("sandstone",55),("smooth_sandstone",25),("cut_sandstone",20)],
 14:[("coarse_dirt",45),("packed_mud",35),("gravel",20)],
 15:[("grass_block",80),("coarse_dirt",15),("dirt",5)],
 16:[("green_wool",65),("green_concrete",25),("lime_wool",10)],
 17:[("brown_concrete",50),("brown_terracotta",30),("brown_wool",20)],
 18:[("iron_block",70),("light_gray_concrete",20),("polished_andesite",10)],
 19:[("sand",80),("sandstone",15),("gravel",5)],
 20:[("polished_andesite",45),("light_gray_concrete",35),("stone_bricks",20)],
 21:[("deepslate_tiles",55),("polished_deepslate",30),("gray_concrete",15)],
 22:[("spruce_planks",70),("dark_oak_planks",20),("oak_planks",10)],
 23:[("brick_block",40),("stone_bricks",30),("brown_terracotta",20),("andesite",10)],
 24:[("gray_concrete",45),("light_gray_concrete",35),("andesite",20)],
 25:[("brown_terracotta",40),("packed_mud",30),("acacia_planks",20),("gravel",10)],
 26:[("red_concrete",55),("red_wool",30),("red_terracotta",15)],
 27:[("blue_concrete",55),("blue_wool",30),("light_blue_concrete",15)],
 28:[("gray_concrete",50),("gravel",35),("stone",15)],
 29:[("stone_bricks",50),("andesite",30),("cobblestone",20)],
 30:[("brown_terracotta",50),("coarse_dirt",30),("packed_mud",20)],
}
LABELS={1:"red_brick",2:"brown_brick",3:"asphalt",4:"stone_paving",5:"weathered_asphalt",6:"concrete",7:"gravel",8:"boardwalk",9:"resin_bound_buff",10:"rubber_dark",11:"printed_concrete_stone",12:"cobblestone",13:"sandstone",14:"compacted",15:"grass",16:"artificial_grass",17:"rubber_brown",18:"metal",19:"sand",20:"concrete_block_paving",21:"slate",22:"dark_timber",23:"mixed_brick_stone",24:"weathered_concrete",25:"resin_bound_brown",26:"rubber_red",27:"rubber_blue",28:"porous_asphalt",29:"stone_sett",30:"soil"}
BY_NAME={name:code for code,name in LABELS.items()}
# Only explicit unambiguous OSM surface tags may use these render approximations.
# Generic paved, paving_stones, brick and resin_bound do not identify colours.
OSM_CODES={"asphalt":3,"concrete":6,"concrete:plates":6,"gravel":7,"fine_gravel":7,"wood":8,"cobblestone":12,"sett":29,"compacted":14,"grass":15,"artificial_turf":16,"metal":18,"sand":19,"ground":30,"dirt":30}
def apply(material,labels,rng,ids):
    for code,recipe in PALETTES.items():
        if not (labels==code).any():continue
        total=0
        for name,weight in recipe:
            use=(labels==code)&(rng>=total)&(rng<total+weight)
            material[use]=ids[name];total+=weight
