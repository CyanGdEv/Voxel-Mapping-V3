"""Sparse LiDAR foliage-shell repair helpers.

Coordinates are integer Minecraft blocks in (x, y, z) order. The repair is
deliberately conservative: it closes only one-block enclosed pinholes and
clips canopy voxels from protected structures plus an optional clearance.
"""

from __future__ import annotations

from collections.abc import Iterable

Voxel = tuple[int, int, int]
_NEIGHBOURS_26 = tuple(
    (dx, dy, dz)
    for dx in (-1, 0, 1)
    for dy in (-1, 0, 1)
    for dz in (-1, 0, 1)
    if (dx, dy, dz) != (0, 0, 0)
)
_FACES_6 = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


def clip_canopy_to_obstacles(
    leaves: Iterable[Voxel],
    protected: Iterable[Voxel],
    *,
    clearance: int = 1,
) -> tuple[set[Voxel], int]:
    """Remove foliage in ruin/building voxels and a cubic clearance around them.

    ``protected`` should contain surveyed or otherwise high-confidence structure
    voxels (for example ruin roofs and masonry). A clearance of one block prevents
    leaves from visually intersecting those surfaces. Negative coordinates work.
    """
    if clearance < 0:
        raise ValueError("clearance must be non-negative")
    leaf_set = set(leaves)
    blocked: set[Voxel] = set()
    for x, y, z in set(protected):
        for dx in range(-clearance, clearance + 1):
            for dy in range(-clearance, clearance + 1):
                for dz in range(-clearance, clearance + 1):
                    blocked.add((x + dx, y + dy, z + dz))
    clipped = leaf_set - blocked
    return clipped, len(leaf_set) - len(clipped)


def fill_enclosed_leaf_pinholes(
    leaves: Iterable[Voxel],
    *,
    minimum_neighbours: int = 20,
) -> tuple[set[Voxel], int]:
    """Fill isolated one-voxel holes in dense 3-D leaf shells.

    A candidate must have all six face neighbours occupied and at least
    ``minimum_neighbours`` of its 26 surrounding voxels occupied. It also has to
    be adjacent to the input canopy, so this never expands an outer shell. Gaps
    larger than one voxel remain open for branches and canopy variation.
    """
    if not 1 <= minimum_neighbours <= 26:
        raise ValueError("minimum_neighbours must be between 1 and 26")
    leaf_set = set(leaves)
    candidates: set[Voxel] = set()
    for x, y, z in leaf_set:
        for dx, dy, dz in _NEIGHBOURS_26:
            p = (x + dx, y + dy, z + dz)
            if p not in leaf_set:
                candidates.add(p)
    additions: set[Voxel] = set()
    for x, y, z in candidates:
        if not all((x + dx, y + dy, z + dz) in leaf_set for dx, dy, dz in _FACES_6):
            continue
        support = sum((x + dx, y + dy, z + dz) in leaf_set for dx, dy, dz in _NEIGHBOURS_26)
        if support >= minimum_neighbours:
            additions.add((x, y, z))
    return leaf_set | additions, len(additions)


def repair_lidar_canopy(
    leaves: Iterable[Voxel],
    protected_structures: Iterable[Voxel],
    *,
    clearance: int = 1,
    minimum_neighbours: int = 20,
) -> tuple[set[Voxel], dict[str, int]]:
    """Clip structural collisions, then close only fully enclosed pinholes."""
    leaf_set = set(leaves)
    protected_set = set(protected_structures)
    clipped, removed = clip_canopy_to_obstacles(
        leaf_set, protected_set, clearance=clearance
    )
    repaired, _ = fill_enclosed_leaf_pinholes(
        clipped, minimum_neighbours=minimum_neighbours
    )
    # Closing a hole must never reinsert the structural collision just removed.
    repaired, _ = clip_canopy_to_obstacles(repaired,protected_set,clearance=clearance)
    filled = len(repaired)-len(clipped)
    return repaired, {
        "input_leaf_voxels": len(leaf_set),
        "removed_structure_overlaps": removed,
        "filled_enclosed_pinholes": filled,
        "output_leaf_voxels": len(repaired),
    }


def local_shape_metrics(xyz, *, radius=2.5, neighbours=24, minimum_neighbours=6):
    """Describe local measured shape, without assigning a semantic class.

    One representative per occupied voxel prevents repeated returns in a voxel
    from masquerading as distributed support. Ratios are descriptors, not
    calibrated probabilities. Sparse/degenerate neighbourhoods remain unknown.
    """
    import numpy as np
    from scipy.spatial import cKDTree
    a=np.asarray(xyz,dtype=np.float64)
    if a.ndim!=2 or a.shape[1]!=3 or len(a)>1_000_000 or not np.isfinite(a).all():
        raise ValueError('Bounded finite XYZ observations required')
    if not 0<radius<=5 or not 4<=minimum_neighbours<=neighbours<=64:
        raise ValueError('Bounded neighbourhood parameters required')
    result={k:np.full(len(a),np.nan,np.float32) for k in ('linearity','planarity','scattering','roughness')}
    result['neighbours']=np.zeros(len(a),np.uint8)
    if len(a)<minimum_neighbours:return result
    tree=cKDTree(a);k=min(neighbours,len(a))
    for start in range(0,len(a),8192):
        stop=min(start+8192,len(a));distance,index=tree.query(a[start:stop],k=k,distance_upper_bound=radius)
        valid=np.isfinite(distance);count=valid.sum(1);points=a[np.minimum(index,len(a)-1)]
        mean=(points*valid[:,:,None]).sum(1)/np.maximum(count,1)[:,None]
        centred=np.where(valid[:,:,None],points-mean[:,None,:],0)
        cov=np.einsum('nki,nkj->nij',centred,centred)/np.maximum(count,1)[:,None,None]
        eigen=np.maximum(np.linalg.eigvalsh(cov),0);good=(count>=minimum_neighbours)&(eigen[:,2]>1e-8)
        result['neighbours'][start:stop]=count
        for key,values in [('linearity',(eigen[:,2]-eigen[:,1])/np.maximum(eigen[:,2],1e-8)),
                           ('planarity',(eigen[:,1]-eigen[:,0])/np.maximum(eigen[:,2],1e-8)),
                           ('scattering',eigen[:,0]/np.maximum(eigen[:,2],1e-8)),
                           ('roughness',np.sqrt(eigen[:,0]))]:
            result[key][start:stop][good]=values[good]
    return result


def structural_review_flags(building_counts,vegetation_counts,total_counts,metrics,building_ids,ride_ids):
    """Bidirectional source-label/shape review flags, never corrected labels.

    Irregular class-6 neighbourhoods may be vegetation or genuine complex
    structure. Contextual linear/planar vegetation may be structure or real
    branches. Both stay unlabelled until reviewed.
    """
    import numpy as np
    b,v,n=map(np.asarray,(building_counts,vegetation_counts,total_counts))
    shape={k:np.asarray(metrics[k]) for k in ('planarity','linearity','roughness','scattering')}
    arrays=[v,n,np.asarray(building_ids),np.asarray(ride_ids)]+list(shape.values())
    if b.ndim!=1 or any(a.shape!=b.shape for a in arrays) or any(not np.isfinite(a).all() for a in (b,v,n)) or np.any(n<=0) or np.any(b<0) or np.any(v<0) or np.any(b+v>n):
        raise ValueError('Paired disjoint source counts and shape/context arrays required')
    planar=(shape['planarity']>=.45)&(shape['roughness']<=.25)
    linear=(shape['linearity']>=.8)&(shape['roughness']<=.25)
    return {'vegetation_structure_conflict':(v/n>=.5)&(((np.asarray(building_ids)>=0)&planar)|((np.asarray(ride_ids)>=0)&linear)),
            'irregular_structure_class':(b/n>=.8)&(shape['scattering']>=.15)&(shape['roughness']>=.35)}


def propose_structural_links(voxels, xyz, feature_ids, shape_metrics, *,
                             planar_anchors, linear_anchors, occupied=None,
                             protected_columns=(), max_candidates=20000):
    """Propose single-voxel connections for review, never accepted block edits.

    Planes need two nonparallel opposing anchor pairs. Lines need four anchors
    straddling the gap. Every anchor must refer to the same mapped feature.
    Proposals cannot feed subsequent proposals, cross occupied voxels, or fill
    protected ruin/opening columns. Unseen full walls/roofs are not extruded.
    """
    import numpy as np
    v=np.asarray(voxels);a=np.asarray(xyz,dtype=np.float64);ids=np.asarray(feature_ids)
    planar=np.asarray(planar_anchors,dtype=bool);linear=np.asarray(linear_anchors,dtype=bool)
    if v.ndim!=2 or v.shape[1]!=3 or a.shape!=v.shape or len(v)>1_000_000 or not np.issubdtype(v.dtype,np.integer) or not np.isfinite(a).all():
        raise ValueError('Bounded paired native voxel/XYZ observations required')
    if ids.shape!=(len(v),) or planar.shape!=ids.shape or linear.shape!=ids.shape or not np.issubdtype(ids.dtype,np.integer):
        raise ValueError('Paired feature IDs and anchor masks required')
    if not 1<=max_candidates<=100000:raise ValueError('Bounded candidate budget required')
    if any(np.asarray(shape_metrics[k]).shape!=ids.shape for k in ('planarity','linearity','roughness')):
        raise ValueError('Paired shape metrics required')
    planar=planar&(np.asarray(shape_metrics['planarity'])>=.45)&(np.asarray(shape_metrics['roughness'])<=.25)
    linear=linear&(np.asarray(shape_metrics['linearity'])>=.8)&(np.asarray(shape_metrics['roughness'])<=.25)
    lookup={tuple(map(int,p)):i for i,p in enumerate(v)}
    if len(lookup)!=len(v):raise ValueError('One observation per voxel required')
    busy=set(lookup) if occupied is None else set(lookup)|set(occupied)
    protected=set(protected_columns)
    directions=[d for d in _NEIGHBOURS_26 if next(n for n in d if n)>0 and sum(n*n for n in d)<=2]
    # Only native one-voxel gaps; the largest diagonal anchor span is 2sqrt(2)m.
    pairs={}
    for i in np.flatnonzero((planar|linear)&(ids>=0)):
        p=v[i]
        for d in directions:
            end=tuple(int(p[j]+2*d[j]) for j in range(3));other=lookup.get(end)
            if other is None or ids[other]!=ids[i]:continue
            middle=tuple(int(p[j]+d[j]) for j in range(3))
            if middle in busy or (middle[0],middle[2]) in protected:continue
            key=(middle,int(ids[i]));pairs.setdefault(key,[]).append((int(i),other,d))
            if len(pairs)>max_candidates:raise ValueError('Gap proposal budget exceeded')
    proposals=[]
    for (middle,feature),support in sorted(pairs.items()):
        plane_pairs=[(i,j,d) for i,j,d in support if planar[i] and planar[j]]
        nonparallel=any(np.linalg.norm(np.cross(p[2],q[2]))>0 for n,p in enumerate(plane_pairs) for q in plane_pairs[n+1:])
        mode=None;anchors=[]
        if nonparallel:
            anchors=sorted({i for p in plane_pairs for i in p[:2]});points=a[anchors]
            centre=points.mean(0);_,singular,basis=np.linalg.svd(points-centre,full_matrices=False)
            roughness=float(singular[-1]/np.sqrt(len(points)))
            residual=abs(float((np.asarray(middle)+.5-centre)@basis[-1]))
            if roughness<=.20 and residual<=.5*np.abs(basis[-1]).sum()+1e-9 and singular[1]>.25:mode='planar_one_voxel_gap'
        if mode is None:
            for i,j,d in support:
                if not (linear[i] and linear[j]):continue
                left=tuple(middle[k]-2*d[k] for k in range(3));right=tuple(middle[k]+2*d[k] for k in range(3))
                ii,jj=lookup.get(left),lookup.get(right)
                if ii is None or jj is None or not (linear[ii] and linear[jj]) or ids[ii]!=feature or ids[jj]!=feature:continue
                anchors=sorted({ii,i,j,jj});points=a[anchors];centre=points.mean(0)
                _,singular,basis=np.linalg.svd(points-centre,full_matrices=False)
                delta=np.asarray(middle)+.5-centre
                roughness=float(np.sqrt(np.sum(singular[1:]**2)/len(points)))
                residual=float(np.linalg.norm(delta-(delta@basis[0])*basis[0]))
                direction=basis[0];moving=np.abs(direction)>1e-9
                crosses=bool(np.all(np.abs(delta[~moving])<=.5+1e-9))
                if moving.any():
                    bounds=np.stack([(delta[moving]-.5)/direction[moving],(delta[moving]+.5)/direction[moving]])
                    crosses=crosses and float(bounds.min(0).max())<=float(bounds.max(0).min())+1e-9
                if roughness<=.20 and crosses:mode='linear_one_voxel_gap';break
        if mode is not None:
            proposals.append({'voxel':list(middle),'feature_id':feature,'method':mode,
                              'anchor_voxels':[v[i].tolist() for i in anchors],
                              'fit_roughness_m':roughness,'voxel_centre_residual_m':residual,
                              'status':'review_candidate','geometry_type':'inferred','accepted_for_block_edits':False})
    # Different feature hypotheses for one empty voxel remain unresolved.
    counts={}
    for p in proposals:counts[tuple(p['voxel'])]=counts.get(tuple(p['voxel']),0)+1
    return [p for p in proposals if counts[tuple(p['voxel'])]==1]


def fit_surface_planes(xyz, *, seed=41, minimum_support=16, max_planes=12,
                       residual_m=.20, trials=384, normal_filter=None):
    """Deterministic measured-plane hypotheses, not completed building volumes.

    Each input is one measured voxel centroid. Robust inliers are removed only
    from subsequent fits, never from the source world. No recursive anchors.
    """
    import numpy as np
    p=np.asarray(xyz,float)
    if p.ndim!=2 or p.shape[1]!=3 or len(p)>100000 or not np.isfinite(p).all():
        raise ValueError('Bounded finite measured surface points required')
    if not 8<=minimum_support or not 1<=max_planes<=24 or not 0<residual_m<=.3 or not 32<=trials<=1024:
        raise ValueError('Bounded robust plane parameters required')
    remaining=np.arange(len(p));rng=np.random.default_rng(seed);planes=[]
    for _ in range(max_planes):
        if len(remaining)<minimum_support:break
        # Spatially distributed voxel observations, not repeated point returns.
        sample=remaining if len(remaining)<=4000 else rng.choice(remaining,4000,replace=False)
        q=p[sample];best=None;best_count=0
        for __ in range(trials):
            a,b,c=q[rng.choice(len(q),3,replace=False)]
            normal=np.cross(b-a,c-a);length=np.linalg.norm(normal)
            if length<.5:continue
            normal/=length
            # Near-horizontal/sloping roofs and near-vertical facades only.
            if normal_filter is not None:
                if not normal_filter(normal):continue
            elif .25<abs(normal[1])<.4:continue
            take=np.abs((q-a)@normal)<=residual_m
            count=int(take.sum())
            if count>best_count:best=(a,normal);best_count=count
        if best is None or best_count<minimum_support:break
        take=np.abs((p[remaining]-best[0])@best[1])<=residual_m
        indices=remaining[take]
        for __ in range(2):
            centre=p[indices].mean(0);_,s,basis=np.linalg.svd(p[indices]-centre,full_matrices=False);normal=basis[-1]
            indices=remaining[np.abs((p[remaining]-centre)@normal)<=residual_m]
            if len(indices)<minimum_support:break
        if len(indices)<minimum_support:break
        centre=p[indices].mean(0);_,s,basis=np.linalg.svd(p[indices]-centre,full_matrices=False);normal=basis[-1]
        if s[1]<1.5 or (normal_filter is not None and not normal_filter(normal)):
            if normal_filter is None:break
            remaining=remaining[~np.isin(remaining,indices)];continue  # No surface from a line.
        rmse=float(np.sqrt(np.mean(((p[indices]-centre)@normal)**2)))
        planes.append({'indices':indices,'centre':centre,'normal':normal,'rmse_m':rmse})
        remaining=remaining[~np.isin(remaining,indices)]
    return planes


def triangulated_surface_gaps(xyz, plane, *, occupied, allowed, protected=(),
                              max_edge_m=8., max_reach_m=3., max_candidates=10000, close_quantization_cracks=False, surface_kind=None):
    """Rasterize only short triangles bracketed by *original measured* anchors.

    All three triangle edges and nearest-anchor reach are bounded. Occupied
    positions/projected surface cells, protected openings and caller evidence
    gates are enforced. No full hull extrusion, wall downfill or recursive fill.
    ``allowed`` must validate the fitted XYZ and whether the surface is a roof.
    """
    import numpy as np
    from scipy.spatial import Delaunay,cKDTree,QhullError
    p=np.asarray(xyz,float);normal=np.asarray(plane['normal'],float);centre=np.asarray(plane['centre'],float)
    if p.ndim!=2 or p.shape[1]!=3 or not np.isfinite(p).all() or len(p)>100000:
        raise ValueError('Finite measured anchors required')
    if not 0<max_edge_m<=8 or not 0<max_reach_m<=3 or not 1<=max_candidates<=50000:
        raise ValueError('Bounded surface gap parameters required')
    drop=int(np.argmax(np.abs(normal)));axes=[i for i in range(3) if i!=drop]
    if abs(normal[drop])<.5:raise ValueError('Stable plane projection required')
    q=p[:,axes]
    # One vote per projected metre cell; existing cells cannot gain thickness.
    cell=np.floor(q).astype(int);_,unique=np.unique(cell,axis=0,return_index=True)
    p=p[unique];q=q[unique];cells={tuple(v) for v in cell}
    if len(q)<8:return []
    try:mesh=Delaunay(q)
    except QhullError:return []
    lo=np.floor(q.min(0)).astype(int);hi=np.floor(q.max(0)).astype(int)
    if np.prod(hi-lo+1)>100000:raise ValueError('Surface projection budget exceeded')
    query=np.indices(tuple(hi-lo+1)).reshape(2,-1).T+lo+.5
    simplex=mesh.find_simplex(query);inside=simplex>=0
    query=query[inside];simplex=simplex[inside]
    ids=mesh.simplices[simplex];tri=p[ids]
    longest=np.maximum.reduce([np.linalg.norm(tri[:,0]-tri[:,1],axis=1),np.linalg.norm(tri[:,0]-tri[:,2],axis=1),np.linalg.norm(tri[:,1]-tri[:,2],axis=1)])
    nearest=cKDTree(q).query(query)[0]
    good=(longest<=max_edge_m)&(nearest<=max_reach_m)
    occupied=occupied if isinstance(occupied,(set,frozenset)) else set(occupied)
    protected=protected if isinstance(protected,(set,frozenset)) else set(protected)
    if surface_kind not in (None,'roof','wall'):raise ValueError('Supported explicit surface kind required')
    result=[];roof=abs(normal[1])>=.4 if surface_kind is None else surface_kind=='roof'
    anchor_tree=cKDTree(p)
    for uv,anchors,edge,reach in zip(query[good],ids[good],longest[good],nearest[good]):
        sampled_cell=tuple(np.floor(uv).astype(int)) in cells
        if sampled_cell and not close_quantization_cracks:continue
        point=np.zeros(3);point[axes]=uv
        point[drop]=centre[drop]-((point[axes]-centre[axes])@normal[axes])/normal[drop]
        reach=float(anchor_tree.query(point)[0])
        if reach>max_reach_m or not allowed(point,roof):continue
        # A sloped measured plane can cross two neighbouring normal-axis voxels
        # inside one projected metre cell. Supercover those exact intersections;
        # do not arbitrarily extrude thickness or walls down to terrain.
        half_span=.5*np.abs(normal[axes]).sum()/abs(normal[drop]) if close_quantization_cracks else 0.
        low=int(np.floor(point[drop]-half_span+1e-9));high=int(np.floor(point[drop]+half_span-1e-9))
        if half_span==0:low=high=int(np.floor(point[drop]))
        for height in range(low,high+1):
            vv=np.floor(point).astype(int);vv[drop]=height;voxel=tuple(vv)
            if voxel in occupied or (voxel[0],voxel[2]) in protected:continue
            if not close_quantization_cracks and any(tuple(voxel[i]+(d if i==drop else 0) for i in range(3)) in occupied for d in (-1,1)):continue
            result.append({'voxel':[int(v) for v in voxel],
                'anchor_xyz':p[anchors].tolist(),'surface':'roof' if roof else 'wall',
                'method':'plane_voxel_intersection' if sampled_cell else 'triangle_bracketed_gap',
                'max_triangle_edge_m':float(edge),'nearest_anchor_m':float(reach),
                'plane_rmse_m':float(plane['rmse_m']),'geometry_type':'inferred',
                'status':'unaccepted_surface_preview','accepted_for_block_edits':False})
            if len(result)>max_candidates:raise ValueError('Surface candidate budget exceeded')
    return result


def potential_surface_openings(xyz, plane, *, minimum_cells=2):
    """Rectangular enclosed measurement voids to withhold, not verified windows.

    This cannot detect every opening. Facade holes without independent evidence
    remain uncertain; caller reports this mask as a precaution, never a label.
    """
    import numpy as np
    from scipy.ndimage import binary_fill_holes,label,find_objects
    p=np.asarray(xyz,float);drop=int(np.argmax(np.abs(plane['normal'])))
    axes=[i for i in range(3)if i!=drop];cells=np.floor(p[:,axes]).astype(int)
    lo=cells.min(0);hi=cells.max(0);size=hi-lo+1
    if np.prod(size)>100000:raise ValueError('Bounded opening projection required')
    grid=np.zeros(tuple(size),bool);local=cells-lo;grid[local[:,0],local[:,1]]=True
    empty=binary_fill_holes(grid)&~grid;groups,n=label(empty)
    keep=set()
    for ident,sl in enumerate(find_objects(groups),1):
        if sl is None:continue
        component=groups[sl]==ident;area=int(component.sum())
        if area<minimum_cells or area/component.size<.8:continue
        for cell in np.argwhere(groups==ident)+lo:keep.add(tuple(map(int,cell)))
    return axes,keep
