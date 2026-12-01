"""Large Alton tree-style trial preserving the current native park geometry."""
import hashlib,json
from pathlib import Path
from collections import Counter
import numpy as np
from affine import Affine
from rasterio.features import rasterize
from voxel_mapper.metric_forest import canopy_targets,fit_tree,connected_to_root
from voxel_mapper.tree_style import active_style
from voxel_mapper.feature_continuity import NativeBlocks
from voxel_mapper.public_evidence import sha


def prepare(packed,areas,dtm,dsm,native,output):
    import rasterio
    output.mkdir(exist_ok=True);
    if (output/'trees.npz').exists():raise ValueError('Fresh forest payload required')
    m=json.loads((packed/'sources.json').read_text());a=dict(np.load(packed/'sources.npz'));tf=Affine(*m['grid_transform']);h,w=m['shape'];features=json.loads(areas.read_text())['features']
    def mask(geoms):return rasterize([(g,1)for g in geoms],out_shape=(h,w),transform=tf,dtype='uint8').astype(bool)if geoms else np.zeros((h,w),bool)
    wood=mask([f['geometry']for f in features if 'Trees'in str(f['properties'].get('DescriptiveTerm',''))]);blocked=mask([f['geometry']for f in features if any(s in str(f['properties'].get('DescriptiveGroup',''))for s in ['Building','Structure','Inland Water'])or'bridge'in str(f['properties'].get('DescriptiveTerm','')).lower()]);paths=mask([f['geometry']for f in features if any(s in str(f['properties'].get('DescriptiveGroup',''))for s in ['Path','Road Or Track'])or f['properties'].get('Make')=='Manmade'and'General Surface'in str(f['properties'].get('DescriptiveGroup',''))])
    with rasterio.open(dtm)as f:
        if f.transform!=tf or f.shape!=(h,w):raise ValueError('Terrain frame mismatch')
        terrain=f.read(1)
    with rasterio.open(dsm)as f:
        if f.transform!=tf or f.shape!=(h,w):raise ValueError('Surface frame mismatch')
        surface=f.read(1)
    targets,zones=canopy_targets(terrain,surface,wood);reader=NativeBlocks(native);forest={};rows=[];mutable={'minecraft:air','minecraft:short_grass','minecraft:tall_grass','minecraft:fern','minecraft:oak_leaves','minecraft:spruce_leaves','minecraft:oak_log','minecraft:oak_fence','minecraft:spruce_fence'}
    for count,t in enumerate(targets,1):
        seed=int.from_bytes(hashlib.blake2s(f"alton-reference:{t['x']}:{t['z']}".encode(),digest_size=4).digest(),'little');zone=zones==t['zone_id'];tree,report=fit_tree(t,zone,a['dtm_y'],surface-m['vertical_offset_m'],seed=seed,blocked=blocked,headroom=paths)
        if tree:
            root=tuple(report['origin_xyz']);support=reader.get(root[0]+2304,root[1]-1,root[2])[0]
            if support in mutable or support=='minecraft:water':report['status']='withheld_native_root_support';rows.append({**t,**report});continue
            filtered={p:n for p,n in tree.items()if reader.get(p[0]+2304,p[1],p[2])[0]in mutable};filtered=connected_to_root(filtered,root)
            actual_top=max([p[1]+1 for p in filtered]or[-999]);peak=float(surface[t['z'],t['x']]-m['vertical_offset_m'])
            if root not in filtered or abs(actual_top-peak)>1:report['status']='withheld_native_collision_or_height_fit'
            else:
                forest.update({(x+2304,y,z):name for(x,y,z),name in filtered.items()});report['achieved_height_blocks']=int(actual_top-root[1]);report['height_target_difference_m']=report['achieved_height_blocks']-report['target_height_blocks'];report['blocks']=len(filtered);report['native_collision_blocks_removed']=len(tree)-len(filtered);report['origin_xyz']=[root[0]+2304,root[1],root[2]];report['observed_peak_top_difference_m']=actual_top-peak
        rows.append({**t,**report})
        if count%100==0:print('Alton tree targets',count,'/',len(targets),'rendered',sum(r['status']=='procedural_tree_in_observed_envelope'for r in rows),flush=True)
    xyz=np.array(list(forest),np.int32).reshape(-1,3);names=sorted(set(forest.values()));codes=np.array([names.index(forest[tuple(p)])for p in xyz],np.uint8);np.savez_compressed(output/'trees.npz',xyz=xyz,block_id=codes,names=np.array(names));accepted=[r for r in rows if r['status']=='procedural_tree_in_observed_envelope'];report={'park':'Alton Towers','tree_style':active_style(),'source_hashes':{str(p):sha(p)for p in [packed/'sources.npz',areas,dtm,dsm]},'detected_canopy_targets':len(targets),'rendered_trees':len(accepted),'tree_blocks':len(xyz),'block_counts':{name:int(np.sum(codes==i))for i,name in enumerate(names)},'withheld_reasons':dict(Counter(r['status']for r in rows if r['status']!='procedural_tree_in_observed_envelope')),'maximum_top_difference_m':max([abs(r['observed_peak_top_difference_m'])for r in accepted]or[0]),'trees':rows,'payload_sha256':sha(output/'trees.npz'),'limitations':['One block is one metre; trees use the current user-approved style/reference catalogue.','Canopy maxima, stem positions, crown boundaries and branch shapes are inferred; counts are not a verified tree inventory.','Visual style narrows crowns deliberately; species identity is not measured.','Existing low shrubs and non-tree park geometry are retained.']};(output/'report.json').write_text(json.dumps(report,indent=2));print({k:report[k]for k in ['detected_canopy_targets','rendered_trees','tree_blocks','maximum_top_difference_m']},flush=True)
