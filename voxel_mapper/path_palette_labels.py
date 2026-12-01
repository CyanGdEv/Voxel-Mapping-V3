"""User-defined appearance labels, separate from semantic/material ground truth."""
import numpy as np
PALETTE_CLASSES={1:'red_terracotta_mix',2:'warm_tan_brown_mix',3:'dark_grey',4:'light_grey_stone_mix'}
IGNORE=255

def reviewed_palette_mask(labels,path_mask,exclusion_mask):
    """Keep only deliberately reviewed clean-image pixels on mapped paving.

    Exclusions include annotation digits, map controls, foliage and uncertainty.
    This does not convert old material IDs into these new appearance IDs.
    """
    labels=np.asarray(labels);path_mask=np.asarray(path_mask,dtype=bool);excluded=np.asarray(exclusion_mask,dtype=bool)
    if labels.shape!=path_mask.shape or labels.shape!=excluded.shape or labels.ndim!=2:raise ValueError('Aligned 2D masks required')
    if not np.isin(labels,[0,1,2,3,4,255]).all():raise ValueError('Unknown appearance class')
    out=np.full(labels.shape,IGNORE,np.uint8);keep=path_mask&~excluded&np.isin(labels,[1,2,3,4]);out[keep]=labels[keep]
    return out


def infer_occluded_palette(reviewed,polygon_ids,occluded,*,maximum_distance_m=15,pixel_size_m=1):
    """Bounded same-polygon, two-anchor agreement for unseen paving only.

    Returns separate inference, NEVER an expanded training-label mask. Two
    pixels are spatial supports, not independent sources or calibrated confidence.
    Conflicting, distant and outside-path targets abstain. Visible unknown pixels
    are left for image classification. Polygon IDs must come from exact geometry.
    """
    from scipy.spatial import cKDTree
    reviewed=np.asarray(reviewed);ids=np.asarray(polygon_ids);hidden=np.asarray(occluded,dtype=bool)
    if reviewed.ndim!=2 or reviewed.shape!=ids.shape or reviewed.shape!=hidden.shape:raise ValueError('Aligned grids required')
    if not np.isin(reviewed,[1,2,3,4,255]).all():raise ValueError('Reviewed appearance labels only')
    if not 0<maximum_distance_m<=30 or not 0<pixel_size_m<=2:raise ValueError('Bounded metric distance required')
    inferred=np.full(reviewed.shape,IGNORE,np.uint8);support_distance=np.full(reviewed.shape,np.nan,np.float32)
    for ident in np.unique(ids[hidden]):
        if ident<=0:continue
        known=np.column_stack(np.where((ids==ident)&np.isin(reviewed,[1,2,3,4])&~hidden))
        targets=np.column_stack(np.where((ids==ident)&hidden&(reviewed==IGNORE)))
        if len(known)<2 or not len(targets):continue
        distance,index=cKDTree(known*pixel_size_m).query(targets*pixel_size_m,k=2)
        labels=reviewed[known[index][:,:,0],known[index][:,:,1]]
        good=(distance[:,1]<=maximum_distance_m)&(labels[:,0]==labels[:,1])
        z,x=targets[good].T;inferred[z,x]=labels[good,0];support_distance[z,x]=distance[good,1]
    return {'inferred_labels':inferred,'support_distance_m':support_distance,
        'training_labels_unchanged':True,'method':'same_polygon_two_nearest_agree','calibrated_confidence':False}
