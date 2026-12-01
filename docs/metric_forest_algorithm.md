# Metric forest generation

The mapper now includes the user's supplied `generate_forest.py` branching/lobe/space-colonisation algorithm. `voxel_mapper/forest_algorithm.py` retains its generation method and original source SHA256. The standalone 20-tree demo, custom NBT/LevelDB writer and import-time world generation are excluded. The mapper's existing native Bedrock exporter handles persistence and readback instead.

Enable or configure park generation through:

```json
"forest_generation": {"enabled": true, "seed": 7310, "max_trees": null}
```

Generation is enabled by default in the current park tool. `max_trees: null` processes every eligible target; an integer bounds a preview. To update an existing packed park, use `tools.add_metric_forest_to_park.prepare(source, packed, output, max_trees=None)`, then export it or use `tools.plan_metric_forest_patch.prepare` to retain unrelated native edits from an existing world.

The algorithm supports the supplied oak, birch, garden, willow, spruce, beech and pine archetypes. Park generation currently uses generic broadleaf/oak morphology with explicit unknown-species status. Selecting an archetype does not establish a real species.

## What 1:1 means here

One block represents one metre. Canopy maxima are derived from DSM minus DTM inside mapped canopy. Flat maxima select a central seed, then deterministic priority flooding partitions connected crowns. These are inferred tree targets, not independently surveyed stems or verified individual-tree counts.

Each generated tree starts at the existing native ground surface. Its requested height comes from the local observed DSM top, and its horizontal extent is clipped to the segmented crown footprint. Per-column observed upper surfaces, terrain, buildings, barriers, water and bridge footprints constrain placement. Paths retain two blocks of headroom. Disconnected fragments are removed. Trees missing the observed top by more than one metre are withheld and retain the legacy canopy renderer. Unprocessed or unsupported targets also retain the prior representation.

Height, achieved width and target width are reported per tree. The crown silhouette, branches, roots, species and stem position remain procedural/inferred. Raster-relative height fit is not independent 3D accuracy, and crown width can remain below its target. This is not a survey-perfect reconstruction of each actual tree.

## Pipeline and native states

Sparse tree blocks are sorted by chunk, indexed by chunk offsets, and composed before final roof priority. Trees can span chunk boundaries and increase a chunk's vertical extent. Native log axes, persistent leaves, fences and root slabs use proper palette states. Existing palette IDs remain a prefix; appended aliases are checked by full native name/state identity during export. Trees cannot replace structures or mapped paving voxels.

A native patch compares the previous canopy representation against the new composition and checks actual block names/states before changes, preserving unrelated bridge/building edits. Source hashes and explicit synthetic/mapped evidence roles accompany the tree report.

## Thorpe Park validation

The supplied algorithm was tested across all 246 eligible canopy targets in the current OS-based Thorpe world. It produced 234 rooted trees; 12 unsupported/poor-fit targets kept their prior canopy representation. The test adds the generated tree layer while preserving the previously built park and bridge geometry. Generated tops differ from source DSM peaks by at most 0.853m. That is raster fit, not surveyed accuracy or species validation.

The exporter verified 31,266 edits and native palette/state readback. Focused tests cover flat-crown seed placement, deterministic rooted connected trees, clipping/protection, directional logs, persistent foliage, unique palette aliases, chunk-edge placement and vertical allocation, plus existing compositor/bridge regressions. The native world audit verified all 234 roots and unrelated voxels. A separate two-chunk native export smoke test passed for directional logs, persistent leaves and fences using the updated primary exporter. No Minecraft client check is claimed.
