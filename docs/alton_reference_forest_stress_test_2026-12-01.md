# Alton Towers reference-tree stress test

The user requested the locked reference style at Alton Towers, where woodland contains thousands of possible trees. The current corrected Alton world is retained as baseline, including weathered garden/lakeside paving, solid buildings, watercourses and prior structures.

The full OS tree-cover polygons and aligned EA 2022 DTM/DSM produced 2,955 eligible crown targets. This is a canopy-derived search count, not a surveyed individual-tree inventory. The native-aware pass rendered 2,842 rooted procedural trees in the sole approved style: oak-fence stems/branches and separated spruce-foliage tiers. Crowns are deliberately narrow and capped at seven metres. Height targets retain one block per metre; rendered tops differ from DSM tops by at most 0.5m. Stems, partitions, species and branches remain inferred.

The remaining 113 targets are withheld by size, collision, height-fit or actual root-support checks. Seven candidates over native air/water were explicitly removed instead of being given invented roots. Existing low vegetation is retained except where inserted tree voxels occupy it. Tree cells never replace terrain, water, structures or paving.

For scale, canopy peak/crown extraction now scans component bounding boxes rather than the entire raster for every object. Deterministic reference templates cache eight seed variants per height/width/material combination, returning defensive copies. Short conifers clamp branch starting heights to avoid negative fractional-power radii; all eight short-tree variants are tested.

`tools/alton_reference_forest.py` prepares a hash-bound sparse payload against actual native blocks, crops to observed canopy/height envelopes, checks native root support and reconnects fragments to stems. `tools/export_sparse_forest.py` applies vectors by native subchunk, preserving prior palettes/unknown modern states, all unrelated records and biome tails. It updates heightmaps and checks full changed-subchunk arrays plus archive readback. It uses compact numeric payloads instead of hundreds of thousands of verbose JSON edits.

The final deliverable is `Alton_Towers_Reference_Forest_Style_Test.mcworld`, with 167,106 verified tree cells across 4,047 modified subchunks. Independent readback verified all 2,842 roots, native fence/leaf states, source ground clearance, and unchanged voxels outside target cells. Eight style/metric/cache checks passed. Spawn is X2880 Y105 Z488 near the previous park spawn. The overview is a data map, not a game screenshot. No Minecraft client validation is claimed.
