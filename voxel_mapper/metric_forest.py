"""Metric canopy-constrained procedural trees; tree identities remain inferred."""
import hashlib,heapq
from collections import deque
import numpy as np
from scipy.ndimage import maximum_filter,label,find_objects
from voxel_mapper.tree_style import reference_tree,active_style


def canopy_targets(ground,surface,mask,*,minimum_height=4.,spacing_m=7):
    chm=surface-ground;valid=mask&np.isfinite(chm)&(chm>=minimum_height);peaks=valid&(chm==maximum_filter(np.where(valid,chm,-np.inf),size=spacing_m));components,n=label(peaks,np.ones((3,3)));seeds=[]
    peak_boxes=find_objects(components)
    for i in range(1,n+1):
        box=peak_boxes[i-1];z,x=np.where(components[box]==i);z=z+box[0].start;x=x+box[1].start;order=np.lexsort((x,z,(x-x.mean())**2+(z-z.mean())**2,-chm[z,x]));seeds.append((int(z[order[0]]),int(x[order[0]])))
    zones=np.zeros(mask.shape,np.int32);queue=[]
    for i,(z,x)in enumerate(seeds,1):zones[z,x]=i;heapq.heappush(queue,(-float(chm[z,x]),i,z,x))
    while queue:
        _,i,z,x=heapq.heappop(queue)
        for nz,nx in [(z-1,x),(z+1,x),(z,x-1),(z,x+1)]:
            if 0<=nz<mask.shape[0]and 0<=nx<mask.shape[1]and valid[nz,nx]and zones[nz,nx]==0:zones[nz,nx]=i;heapq.heappush(queue,(-float(chm[nz,nx]),i,nz,nx))
    targets=[]
    crown_boxes=find_objects(zones)
    for i,(z,x)in enumerate(seeds,1):
        box=crown_boxes[i-1];zz,xx=np.where(zones[box]==i);zz=zz+box[0].start;xx=xx+box[1].start
        if len(xx)<9:continue
        width=max(int(xx.max()-xx.min()+1),int(zz.max()-zz.min()+1));targets.append({'zone_id':i,'x':x,'z':z,'height_m':float(chm[z,x]),'width_m':width,'canopy_cells':len(xx),'position_basis':'inferred canopy maximum; not surveyed stem','species_basis':'reference visual style; species unverified'})
    return targets,zones


def connected_to_root(blocks,root):
    if root not in blocks:return {}
    seen={root};queue=deque([root])
    while queue:
        p=queue.popleft()
        for axis in range(3):
            for delta in [-1,1]:
                q=list(p);q[axis]+=delta;q=tuple(q)
                if q in blocks and q not in seen:seen.add(q);queue.append(q)
    return {p:blocks[p]for p in seen}


def fit_tree(target,zone,ground_y,surface_local,*,species='oak',seed=7310,blocked=None,headroom=None):
    """One block = one metre; clip morphology to observed crown/height envelope."""
    x,z=target['x'],target['z'];base=int(ground_y[z,x])+1;peak=float(surface_local[z,x]);height=int(round(peak-base));width=int(target['width_m'])
    if not 4<=height<=64 or not 3<=width:return {},{'status':'withheld_size_outside_algorithm_range','target_height_blocks':height}
    raw,nodes,style_width=reference_tree(height,width,seed);result={};h,w=zone.shape
    for(dx,dy,dz),name in raw.items():
        xx,yy,zz=x+dx,base+dy,z+dz
        if not(0<=xx<w and 0<=zz<h)or not zone[zz,xx]:continue
        if blocked is not None and blocked[zz,xx]:continue
        if yy<=ground_y[zz,xx]or yy+.5>surface_local[zz,xx]+.5:continue
        if headroom is not None and headroom[zz,xx]and yy<ground_y[zz,xx]+3:continue
        if '_log_'in name and name.endswith('_y'):name=name[:-2]
        result[(int(xx),int(yy),int(zz))]=name
    before=len(result);root=(x,base,z);result=connected_to_root(result,root)
    if not result:return {},{'status':'withheld_no_connected_root','target_height_blocks':height}
    xyz=np.array(list(result));actual_height=int(xyz[:,1].max()-base+1);actual_width=int(max(np.ptp(xyz[:,0])+1,np.ptp(xyz[:,2])+1))
    if abs(base+actual_height-peak)>1.:return {},{'status':'withheld_observed_height_fit_exceeds_one_metre','observed_peak_top_difference_m':float(base+actual_height-peak),'target_height_blocks':height}
    style=active_style();reference_id=None;archetype='reference_conifer_like_shape'
    if style['active_style']=='reference_world_catalog':
        from voxel_mapper.tree_reference_catalog import choose_reference
        selected=choose_reference(height,width,style);reference_id=selected['id'];archetype=selected['generator_archetype']
    return result,{'status':'procedural_tree_in_observed_envelope','origin_xyz':list(root),'target_height_blocks':height,'achieved_height_blocks':actual_height,'height_target_difference_m':actual_height-height,'observed_peak_top_difference_m':float(base+actual_height-peak),'target_crown_width_m':width,'achieved_width_m':actual_width,'blocks':len(result),'disconnected_blocks_removed':before-len(result),'branch_nodes':nodes,'species_archetype':archetype,'style':style['active_style'],'reference_example_id':reference_id,'style_limited_width_m':style_width,'seed':seed,'stem_verified':False,'species_verified':False,'branches_measured':False}


def integrate(a,terrain,surface,*,vertical_offset,block_ids,max_trees=None,seed=7310,protected_mask=None):
    observed=a['canopy_y']!=-32768;targets,zones=canopy_targets(terrain,surface,observed);targets.sort(key=lambda t:(abs(t['height_m']-12),t['z'],t['x']));blocked=(a['roof_y']!=-32768)|(a['wall_top']!=-32768)|(a['boundary_top']!=-32768);paths=np.isin(a['surface_classes'],[3,4,5]);blocked|=a['surface_classes']==5
    if protected_mask is not None:blocked|=protected_mask
    blocks={};rows=[];selected=np.zeros(observed.shape,bool)
    for t in targets[:max_trees]:
        zone=zones==t['zone_id'];identity=f"{seed}:{t['x']}:{t['z']}";tree_seed=int.from_bytes(hashlib.blake2s(identity.encode(),digest_size=4).digest(),'little');tree,report=fit_tree(t,zone,a['ground_y'],surface-vertical_offset,seed=tree_seed,blocked=blocked,headroom=paths);rows.append({**t,**report})
        if tree:blocks.update(tree);selected|=zone
        if len(rows)%8==0:print('Metric forest targets processed',len(rows),flush=True)
    # Replace only selected legacy shells; the rest retain their prior renderer.
    a['canopy_y'][selected]=-32768;a['trunk_top'][selected]=-32768
    h,w=observed.shape;chunk_width=w//16;xyz=np.array(list(blocks),np.int32).reshape(-1,3);ids=np.array([block_ids[blocks[tuple(p)]]for p in xyz],np.uint16);chunk=xyz[:,2]//16*chunk_width+xyz[:,0]//16 if len(xyz)else np.array([],int);order=np.argsort(chunk,kind='stable');counts=np.bincount(chunk,minlength=(h//16)*chunk_width);a['forest_xyz']=xyz[order];a['forest_block']=ids[order];a['forest_chunk_offsets']=np.r_[0,np.cumsum(counts)].astype(np.int64)
    achieved=[r for r in rows if r['status']=='procedural_tree_in_observed_envelope']
    return {'maximum_observed_top_difference_m':max([abs(r['observed_peak_top_difference_m'])for r in achieved]or[0]),'tree_style':active_style(),'algorithm':'user_lobes_space_colonisation_metric_envelope_v1','units':'1 Minecraft block = 1 metre','detected_canopy_targets':len(targets),'attempted_targets':len(rows),'generated_trees':sum(r['status']=='procedural_tree_in_observed_envelope'for r in rows),'forest_blocks':len(xyz),'tree_limit':max_trees,'targets':rows,'limitations':['DSM/DTM and mapped canopy constrain scale/envelope; they do not establish individual tree identities.','Canopy maxima/stem positions, watershed crown partition, species, roots and branches are inferred.','Target/top heights have 1m voxel quantization; achieved dimensions are reported per tree.','Unprocessed crowns keep the legacy canopy renderer.','Paths retain two blocks of headroom; structures and water are protected.']}
