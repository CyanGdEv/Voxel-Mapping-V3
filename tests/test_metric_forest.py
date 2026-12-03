import numpy as np
from voxel_mapper.metric_forest import canopy_targets,fit_tree,connected_to_root
from tools.generate_surveyed_park import ID,NAMES,native_block_spec,chunk_volume


def test_flat_crown_uses_centre_instead_of_edge_stem():
    ground=np.zeros((15,15));surface=np.zeros((15,15));mask=np.zeros((15,15),bool);mask[3:12,3:12]=True;surface[mask]=10
    targets,zones=canopy_targets(ground,surface,mask)
    assert len(targets)==1
    assert (targets[0]['x'],targets[0]['z'])==(7,7)
    assert targets[0]['width_m']==9


def test_metric_tree_is_repeatable_rooted_and_inside_observed_bounds():
    g=np.full((17,17),63);surface=np.full((17,17),74.);zone=np.zeros((17,17),bool);zone[3:14,3:14]=True;t={'x':8,'z':8,'width_m':9}
    first,r=fit_tree(t,zone,g,surface,seed=19);second,_=fit_tree(t,zone,g,surface,seed=19)
    assert first and first==second
    assert (8,64,8)in first
    assert connected_to_root(first,(8,64,8))==first
    assert all(zone[z,x]and 64<=y<=74 for x,y,z in first)
    blocked=np.ones(zone.shape,bool);tree,r=fit_tree(t,zone,g,surface,seed=19,blocked=blocked)
    assert not tree


def test_native_palette_preserves_branch_axis_and_leaf_persistence():
    assert native_block_spec('oak_log_x')==('minecraft:oak_log',{'pillar_axis':'x'})
    assert native_block_spec('spruce_log_z')==('minecraft:spruce_log',{'pillar_axis':'z'})
    assert native_block_spec('birch_leaves')[1]=={'persistent_bit':1,'update_bit':0}
    specs=[(native_block_spec(n)[0],tuple(sorted(native_block_spec(n)[1].items())))for n in NAMES]
    assert len(specs)==len(set(specs))


def test_sparse_forest_crosses_chunk_edges_and_extends_chunk_height():
    size=(16,32);a={k:np.full(size,-32768,np.int16)for k in ['roof_y','wall_top','seam_low','boundary_top','canopy_y','trunk_top']};a.update(ground_y=np.full(size,63),ground_material=np.full(size,ID['grass_block']),roof_half=np.zeros(size,bool),step_slabs=np.zeros(size,bool),lowcover=np.zeros(size,np.uint8),forest_xyz=np.array([[15,70,1],[16,85,1]]),forest_block=np.array([ID['oak_fence'],ID['oak_log_x']]),forest_chunk_offsets=np.array([0,1,2]))
    v,start=chunk_volume(a,0,0,55);assert v[15,70-start,1]==ID['oak_fence']
    v,start=chunk_volume(a,1,0,55);assert v[0,85-start,1]==ID['oak_log_x']
