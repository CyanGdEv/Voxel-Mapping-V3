"""Calibrate approved synthetic tree morphology from a native reference world."""
import ast,json
from pathlib import Path
import numpy as np
from voxel_mapper.forest_algorithm import generate
from voxel_mapper.public_evidence import sha


def train(inspected,algorithm_source,archive,output):
    rows=json.loads(inspected.read_text());module=ast.parse(algorithm_source.read_text());specs=next(ast.literal_eval(n.value)for n in module.body if isinstance(n,ast.Assign)and any(isinstance(t,ast.Name)and t.id=='SPECS'for t in n.targets));catalog=[]
    if len(rows)!=20 or len(specs)!=20:raise ValueError('Expected twenty separated approved exemplars')
    for i,(row,spec)in enumerate(zip(rows,specs)):
        x,y,z=row['origin'];native={tuple(ast.literal_eval(p)[j]-row['origin'][j]for j in range(3)):name for p,name in row['cells'].items()};generated,nodes=generate(tuple(spec),7310+i);normal={p:(n[:-2]if '_log_'in n and n.endswith('_y')else n)for p,n in generated.items()};match=native==normal
        if not match:raise ValueError('Native exemplar differs from supplied algorithm at tree '+str(i+1))
        leaf=row['leaf_blocks'];wood=row['wood_blocks'];catalog.append({'id':'reference_'+str(i+1).zfill(2),'generator_archetype':spec[0],'target_generator_height':spec[1],'target_generator_width':spec[2],'seed':7310+i,'observed_height':row['height'],'observed_width':row['width'],'leaf_blocks':leaf,'wood_blocks':wood,'leaf_to_wood_ratio':leaf/max(wood,1),'leaf_volume_fraction':leaf/(row['height']*row['width']**2),'native_algorithm_replay_exact':match,'species_role':'approved synthetic archetype, not a field species label'})
    report={'schema':'user-approved-native-tree-reference-catalog-v1','source_world_sha256':sha(archive),'source_algorithm_sha256':sha(algorithm_source),'approval':'User explicitly supplied this 20-tree world as the appearance training/reference set','examples':catalog,'reference_count':20,'source_native_replay_exact':True,'training_method':'Example-based height/width morphology retrieval and measured generator-width calibration; no semantic species model','limitations':['Reference trees are synthetic approved styles, not labelled real trees.','Species names describe generator archetypes only.','Foliage occupancy can reduce after observed canopy/structure clipping.']};output.write_text(json.dumps(report,indent=2)+'\n');print('Verified and calibrated all',len(catalog),'native tree examples',flush=True)


def inspect_native_world(world,output):
    import struct
    from collections import Counter,deque
    from voxel_mapper.feature_continuity import NativeBlocks
    reader=NativeBlocks(world);blocks={}
    for key,raw in reader.records.items():
     if len(key)!=10 or key[8]!=47 or raw[:2]!=b'\x09\x01':continue
     values,palette,tail=reader.codec._load_palette_blocks(raw[3:]);cx,cz=struct.unpack('<ii',key[:8]);cy=struct.unpack('b',key[9:])[0]
     for i,p in enumerate(palette):
      n=p.compound['name'].py_str.split(':')[-1]
      if not any(n.endswith(s)for s in ['_leaves','_log','_fence','_slab']):continue
      states={k:v.py_data for k,v in p.compound['states'].items()};name=n+('_'+states['pillar_axis']if n.endswith('_log')and states.get('pillar_axis')in ['x','z']else'')
      for x,y,z in zip(*np.where(values==i)):blocks[(cx*16+int(x),cy*16+int(y),cz*16+int(z))]=name
    remaining=set(blocks);trees=[]
    while remaining:
     seed=remaining.pop();seen={seed};q=deque([seed])
     while q:
      p=q.popleft()
      for axis in range(3):
       for d in [-1,1]:
        n=list(p);n[axis]+=d;n=tuple(n)
        if n in remaining:remaining.remove(n);seen.add(n);q.append(n)
     if len(seen)<15:continue
     xyz=np.array(list(seen));base=int(xyz[:,1].min());wood=[p for p in seen if p[1]==base and not blocks[p].endswith('_leaves')];anchor=max(wood,key=lambda p:sum((p[0],p[1]+dy,p[2])in seen and not blocks.get((p[0],p[1]+dy,p[2]),'').endswith('_leaves')for dy in range(3)));counts=Counter(blocks[p]for p in seen);trees.append({'origin':anchor,'height':int(xyz[:,1].max()-base+1),'width':int(max(np.ptp(xyz[:,0])+1,np.ptp(xyz[:,2])+1)),'blocks':len(seen),'leaf_blocks':sum(v for n,v in counts.items()if n.endswith('_leaves')),'wood_blocks':sum(v for n,v in counts.items()if not n.endswith('_leaves')),'palette':dict(counts),'cells':{str(p):blocks[p]for p in seen}})
    trees.sort(key=lambda t:(round(t['origin'][2]/20),t['origin'][0]))
    output.write_text(json.dumps(trees));return trees
