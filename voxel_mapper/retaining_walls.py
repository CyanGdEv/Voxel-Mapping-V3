"""User-selected diagnostic wall palette and bounded terrain height estimates."""
import hashlib
PALETTE=(('stone',32),('stone_bricks',10),('cracked_stone_bricks',11),('mossy_stone_bricks',10),('andesite',16),('cobblestone',21))
def wall_block(x,y,z):
    value=int.from_bytes(hashlib.blake2b(f'{x}:{y}:{z}:retaining-v1'.encode(),digest_size=8).digest(),'little')%100
    total=0
    for name,weight in PALETTE:
        total+=weight
        if value<total:return name

def wall_levels(first,second,*,explicit_retaining=False):
    if first is None or second is None:return None
    low,high=sorted((int(first),int(second)));rise=high-low
    if 1<=rise<=6:return {'bottom':low+1,'top':high+1,'basis':'cross_boundary_DTM_difference_candidate'}
    if explicit_retaining and rise==0:return {'bottom':high+1,'top':high+2,'basis':'user_authorised_2_block_preview_default'}
    return None

SLABS={'stone':'normal_stone_slab','stone_bricks':'stone_brick_slab','cracked_stone_bricks':'stone_brick_slab','mossy_stone_bricks':'mossy_stone_brick_slab','andesite':'andesite_slab','cobblestone':'cobblestone_slab'}
def cap_slab(material,fraction):
    """Half-height diagnostic cap from local sub-metre terrain, never random."""
    if not 0<=fraction<1:raise ValueError('Fractional terrain height required')
    return SLABS.get(material)if fraction<.5 else None
