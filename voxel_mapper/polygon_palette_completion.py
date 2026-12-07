"""Texture inference on fixed OS polygon cells; inferred labels never become training labels."""
import heapq
import numpy as np

def complete_polygon_palette(observed,polygon_ids,*,occluded=None,connections=(),pixel_size_m=1.,max_connection_distance_m=20.):
    """Nearest supported material by in-polygon path distance, preserving holes.

    Disconnected parts are not shortcuts. Connections are explicit reviewed
    polygon pairs; only entirely unsupported components use connected evidence.
    Provenance:0unknown,1observed,2same-polygon fill,3connected inference.
    Class5 is a render-only weathered-asphalt group, never a training label.
    """
    from scipy.ndimage import label
    observed=np.asarray(observed);ids=np.asarray(polygon_ids)
    if observed.ndim!=2 or ids.shape!=observed.shape or not np.isin(observed,[1,2,3,4,255]).all():raise ValueError('Aligned material labels and OS IDs required')
    if not np.issubdtype(ids.dtype,np.integer) or np.any(ids<0) or pixel_size_m<=0:raise ValueError('Nonnegative polygon IDs and positive pixel size required')
    hidden=np.zeros(ids.shape,bool) if occluded is None else np.asarray(occluded,bool)
    if hidden.shape!=ids.shape:raise ValueError('Aligned occlusion required')
    source=(ids>0)&np.isin(observed,[1,2,3,4])&~hidden
    output=np.full(ids.shape,255,np.uint8);output[source]=observed[source];provenance=np.zeros(ids.shape,np.uint8);provenance[source]=1;distance=np.full(ids.shape,np.inf,float);distance[source]=0
    adjacency={}
    for left,right in connections:
        if left<=0 or right<=0 or left==right:raise ValueError('Explicit distinct polygon connection required')
        adjacency.setdefault(left,set()).add(right);adjacency.setdefault(right,set()).add(left)
    h,w=ids.shape
    # Multi-source Dijkstra never crosses a polygon boundary, a courtyard or gap.
    queue=[(0.,int(z),int(x),int(observed[z,x])) for z,x in zip(*np.where(source))];heapq.heapify(queue)
    while queue:
        d,z,x,material=heapq.heappop(queue)
        if d!=distance[z,x] or output[z,x]!=material:continue
        for nz,nx in [(z-1,x),(z+1,x),(z,x-1),(z,x+1)]:
            if not 0<=nz<h or not 0<=nx<w or ids[nz,nx]!=ids[z,x]:continue
            candidate=d+pixel_size_m
            if candidate<distance[nz,nx]:distance[nz,nx]=candidate;output[nz,nx]=material;provenance[nz,nx]=2;heapq.heappush(queue,(candidate,nz,nx,material))
    # Reviewable connectivity can supply a whole occluded component. It uses
    # original evidence only, so inferred labels do not cascade between polygons.
    structure=np.array([[0,1,0],[1,1,1],[0,1,0]],bool)
    for ident in np.unique(ids[ids>0]):
        components,count=label((ids==ident)&(output==255),structure=structure)
        neighbours=adjacency.get(int(ident),set())
        if not neighbours:continue
        anchors=np.column_stack(np.where(source&np.isin(ids,list(neighbours))))
        if not len(anchors):continue
        from scipy.spatial import cKDTree
        tree=cKDTree(anchors*pixel_size_m)
        for component in range(1,count+1):
            targets=np.column_stack(np.where(components==component));dist,index=tree.query(targets*pixel_size_m);good=dist<=max_connection_distance_m
            if not good.any():continue
            # A connected hidden segment gets a coherent dominant group. Opposing
            # stone/asphalt evidence deliberately resolves to weathered asphalt.
            values=observed[tuple(anchors[index[good]].T)];unique,counts=np.unique(values,return_counts=True)
            material=5 if set(map(int,unique))=={3,4} else int(unique[np.argmax(counts)])
            for (z,x),d in zip(targets,dist):output[z,x]=material;distance[z,x]=d;provenance[z,x]=3
    # Contact transition only; brick and established material evidence stay intact.
    weather=np.zeros(ids.shape,bool)
    for z,x in zip(*np.where(np.isin(output,[3,4]))):
        if output[z,x]!=3:continue
        contact=any(0<=nz<h and 0<=nx<w and ids[nz,nx]>0 and output[nz,nx]==4 and (ids[nz,nx]==ids[z,x] or ids[nz,nx] in adjacency.get(int(ids[z,x]),set())) for nz,nx in [(z-1,x),(z+1,x),(z,x-1),(z,x+1)])
        if contact:weather[z,x]=True
    render=output.copy();render[weather]=5
    return {'resolved_labels':output,'render_groups':render,'provenance':provenance,'support_distance_m':distance.astype(np.float32),'weathered_asphalt':weather|(render==5),'training_labels_unchanged':True,'geometry_changed':False,'confidence_note':'Provenance and distance describe support; no calibrated confidence probability.'}
