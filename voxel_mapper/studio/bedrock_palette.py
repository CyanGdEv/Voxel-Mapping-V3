"""Explicit Java-shaped canonical -> Bedrock 1.20.50 storage translation.

Reject states without an exact supported storage equivalent. Waterlogging uses a
second storage layer, never an unrelated substitute block. Bedrock connection and
stair corner geometry are computed by the game; explicit non-default Java-only
shape/connection states are refused rather than silently discarded.
"""
from dataclasses import dataclass
from functools import lru_cache
from .palette import java_state

TARGET_VERSION='1.20.50'
BLOCK_VERSION=18100737  # Palette state version used by Bedrock 1.20.50.

@dataclass(frozen=True)
class NativeState:
    name: str
    states: tuple[tuple[str,str,object], ...] = ()

    def typed(self):
        return {key:{'type':kind,'value':value} for key,kind,value in self.states}


def state(name, **properties):
    result=NativeState('minecraft:'+name,tuple(sorted((key,kind,value) for key,(kind,value) in properties.items())))
    verify_native(result.name,result.typed())
    return result

# This intentionally covers only translated/tested families, not every Bedrock block.
NATIVE_SCHEMAS={name:{} for name in ('air','stone','grass','cobblestone','gravel','clay','glass','oak_planks',
                                    'gray_concrete','black_concrete','orange_concrete','oak_fence')}
NATIVE_SCHEMAS.update({
    'dirt':{'dirt_type':('string',('normal',))},
    'sand':{'sand_type':('string',('normal',))},
    'stonebrick':{'stone_brick_type':('string',('default',))},
    'tallgrass':{'tall_grass_type':('string',('tall',))},
    'oak_log':{'pillar_axis':('string',('x','y','z'))},
    'leaves':{'old_leaf_type':('string',('oak',)),'persistent_bit':('byte',(1,)),'update_bit':('byte',(0,))},
    'water':{'liquid_depth':('int',tuple(range(16)))},
})
for name in ('oak_stairs','stone_brick_stairs'):
    NATIVE_SCHEMAS[name]={'upside_down_bit':('byte',(0,1)),'weirdo_direction':('int',(0,1,2,3))}
for prefix in ('','double_'):
    NATIVE_SCHEMAS[prefix+'wooden_slab']={'minecraft:vertical_half':('string',('bottom','top')),'wood_type':('string',('oak',))}
    NATIVE_SCHEMAS[prefix+'stone_block_slab']={'minecraft:vertical_half':('string',('bottom','top')),'stone_slab_type':('string',('stone_brick',))}
    NATIVE_SCHEMAS[prefix+'stone_block_slab4']={'minecraft:vertical_half':('string',('bottom','top')),'stone_slab_type_4':('string',('stone',))}


def verify_native(name,typed):
    short=name.removeprefix('minecraft:')
    if name!='minecraft:'+short or short not in NATIVE_SCHEMAS:
        raise ValueError('Unsupported Bedrock block: '+name)
    schema=NATIVE_SCHEMAS[short]
    if set(typed)!=set(schema):raise ValueError('Incomplete or unknown Bedrock state properties on '+name)
    for key,entry in typed.items():
        kind,values=schema[key]
        if not isinstance(entry,dict) or set(entry)!= {'type','value'} or entry['type']!=kind:
            raise ValueError('Incorrect Bedrock NBT state type on '+name)
        value=entry['value']
        if type(value) is not (str if kind=='string' else int) or value not in values:
            raise ValueError('Invalid Bedrock state value on '+name)


@lru_cache(maxsize=1024)
def translate_state(name,canonical_states=()):
    canonical,properties=java_state(name,canonical_states)
    short=canonical.removeprefix('minecraft:')
    if short=='grass_block':
        if properties['snowy']!='false':raise ValueError('Bedrock has no stored snowy grass equivalent; explicit snow geometry is required')
        primary=state('grass')
    elif short in ('air','stone','cobblestone','gravel','clay','glass','oak_planks','gray_concrete','black_concrete','orange_concrete'):
        primary=state(short)
    elif short in ('dirt','sand'):
        primary=state(short,**{short+'_type':('string','normal')})
    elif short=='stone_bricks':primary=state('stonebrick',stone_brick_type=('string','default'))
    elif short=='short_grass':primary=state('tallgrass',tall_grass_type=('string','tall'))
    elif short=='water':primary=state('water',liquid_depth=('int',int(properties['level'])))
    elif short=='oak_log':primary=state('oak_log',pillar_axis=('string',properties['axis']))
    elif short=='oak_leaves':
        if properties['distance']!='1' or properties['persistent']!='true':
            raise ValueError('Only persistent oak leaves with default distance are supported for Bedrock')
        primary=state('leaves',old_leaf_type=('string','oak'),persistent_bit=('byte',1),update_bit=('byte',0))
    elif short=='oak_fence':
        if any(properties[key]!='false' for key in ('north','south','east','west')):
            raise ValueError('Explicit Java fence connections have no stored Bedrock equivalent')
        primary=state('oak_fence')
    elif short.endswith('_stairs'):
        if properties['shape']!='straight':raise ValueError('Explicit Java stair corner shapes have no stored Bedrock equivalent')
        primary=state(short,upside_down_bit=('byte',int(properties['half']=='top')),
                      weirdo_direction=('int',{'east':0,'west':1,'south':2,'north':3}[properties['facing']]))
    elif short.endswith('_slab'):
        block,property_name,variant={
            'oak_slab':('wooden_slab','wood_type','oak'),
            'stone_slab':('stone_block_slab4','stone_slab_type_4','stone'),
            'stone_brick_slab':('stone_block_slab','stone_slab_type','stone_brick'),
        }[short]
        if properties['type']=='double':block='double_'+block
        primary=state(block,**{'minecraft:vertical_half':('string','top' if properties['type']=='top' else 'bottom'),
                               property_name:('string',variant)})
    else:raise ValueError('No supported Bedrock translation for '+short)
    layers=(primary,)
    if properties.get('waterlogged')=='true':layers+=(state('water',liquid_depth=('int',0)),)
    return layers
