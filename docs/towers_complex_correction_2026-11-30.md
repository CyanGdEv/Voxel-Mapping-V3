# Towers complex correction test

The original protected OSM ruin footprint way/70684272 covers only one wing.
Nearby parent building footprints went through generic footprint/eaves extrusion,
which can mistake ruin wall tops for roof support. Heritage review now protects
whole one-hop neighbouring building footprints, without recursively absorbing
modern buildings. Protection means review required, not a claim of rooflessness.

The correction scopes way/70684272, way/107364372, way/70684271 and way/70689505.
Only generated wool additions with recorded air predecessors are removed; other
solids remain. Raw EA 2022 class-6 observations are restored over this scope.
The Historic England listing 1374685 confirms the house designation but its
cached designation geometry is a tiny location marker, not a footprint source.

Test export: Alton_Towers_Corrected_Foundations.mcworld.
- 4,989 inferred blocks removed; 3,286 measured masonry voxels restored.
- Source contains 4,801 class-6 voxels; eight mixed vegetation voxels withheld.
- 11,486 inferred stone-brick basal support blocks elsewhere; 937 heritage wall
  columns excluded. No subsurface foundation depth inferred.
- Wall generation now starts above actual packed terrain block indices, fixing
  a floor-versus-rounded-height mismatch that left one-block basal air gaps.
- Native archive roundtrip, unrelated record preservation, and every accepted
  edit readback passed. Four targeted unit tests passed. No Minecraft client test.

This is an incomplete measured reconstruction. Sparse returns do not justify
inventing windows, arches, roof planes or continuous wall surfaces. Some older
geometry remains where its provenance does not support safe automatic removal.
