"""Read back whole-feature targets and protected navigation from native exports."""
import json
from collections import Counter,defaultdict
from voxel_mapper.feature_continuity import NativeBlocks

def run(plan,before,after,output):
    p=json.loads(plan.read_text());readers={'before':NativeBlocks(before),'after':NativeBlocks(after)};summary={};features={};plants={'minecraft:air','minecraft:oak_leaves','minecraft:short_grass','minecraft:tall_grass','minecraft:fern','minecraft:water'}
    targets={(tuple(e['xyz']),e['kind'],e.get('TOID')) for e in p['continuity_audit_voxels']}
    for stage,reader in readers.items():
        families=defaultdict(Counter);perfeature=defaultdict(Counter)
        for xyz,kind,toid in targets:
            family='ruin_walls' if kind.startswith('OS_ruin_wall') else 'boundaries' if kind.startswith('mapped_boundary') else 'building_walls' if 'facade' in kind else 'roofs'
            missing=reader.get(*xyz)[0] in plants
            families[family]['targets']+=1;families[family]['missing']+=int(missing)
            perfeature[toid]['targets']+=1;perfeature[toid]['missing']+=int(missing)
        summary[stage]={k:dict(v) for k,v in families.items()};features[stage]={str(k):dict(v) for k,v in perfeature.items()}
    unchanged=0
    for xyz in p['protected_navigation_voxels']:
        if readers['before'].get(*xyz)!=readers['after'].get(*xyz):raise ValueError('Protected navigation changed: '+str(xyz))
        unchanged+=1
    result={'summary':summary,'per_feature':features,'protected_navigation_voxels_unchanged':unchanged,'coverage_definition':'Occupied non-plant, non-water target cells. This checks block continuity, not architectural truth or in-game traversal.','unresolved_ruin_height_columns':sum(r.get('unresolved_height_columns',0) for r in p['features'])}
    output.write_text(json.dumps(result,indent=2));print(summary,'protected navigation',unchanged)
