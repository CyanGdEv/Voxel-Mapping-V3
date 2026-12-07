# Entrance mixed paving correction

The brick trial overgeneralized point labels to the entire connected OS polygon and hid the explicitly annotated weathered-asphalt strip between brick areas at Towers Street. Explicit area annotations must take priority over point-seeded inferred fill.

The current purple annotation was aligned directly to the source-relative 1m aerial mosaic using 156/191 SIFT/RANSAC inliers, median residual 0.395m. The saved registration configuration binds the source annotation and mosaic by SHA256. Alignment is not an absolute survey; strip boundaries remain uncertain by roughly 1–2 blocks. Purple RGB supplies only label coverage, never colour training evidence.

`tools/restore_annotated_paving.py` intersects the registered purple area with previously changed full-ground brick trial voxels. It replaces 1,337 blocks with the approved 70% asphalt / 30% stone weathered mix. Other brick remains. Slabs, stairs, buildings, water, lawns and air cannot become eligible through this correction.

Delivered `Alton_Entrance_Mixed_Paving_Test.mcworld`, with a distinct internal name. Native archive readback passed for all 1,337 edits. Full native comparison verified every changed voxel is planned, every other voxel is identical, all heightmaps are identical, and air occupancy is unchanged. A regression check covers explicit-mask scope and preservation of adjacent paving and partial blocks. No Minecraft client test was performed.
