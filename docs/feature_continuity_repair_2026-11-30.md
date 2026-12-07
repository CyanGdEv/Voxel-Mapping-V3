# Whole-feature continuity repair

The prior Towers correction restored isolated measured voxels but did not build
continuous wall surfaces. Generic boundary generation also omitted a dilated
one-block strip around paths, water and buildings, and assumed native target
cells were air even when recorded procedural plants occupied them.

## Changes

- Construct opaque ruin wall skins on surveyed OS building polygon rings.
  Original EA class-6 returns within 1.5m of each ring supply wall-top anchors.
  Heights follow each ring's own stationing, including the closing seam; local
  interpolation is limited to8m between anchors with at most3m height difference,
  or2m from a measured anchor. Unsupported wall columns remain unresolved.
- This is explicit wall inference, not surveyed door/window geometry. Known
  mapped paths, archways, existing steps and connected bridge clearance stay open.
- Close small enclosed roof gaps only when the surrounding original roof support
  fits one consistent plane. Exterior gaps and courtyard holes are excluded.
- Render generic obstructing OS boundaries at actual crossings rather than omit
  a dilated exclusion strip. Join adjacent terrain-height steps with bounded
  vertical columns. They remain pattern height proxies, not verified fences.
- Use actual native block preconditions, allowing only recorded procedural cover
  to yield. Preserve other solids and native26.50 wool slabs.
- Both the normal building generator and boundary generator use the corrections;
  the repair command also checks existing worlds and produces coverage receipts.

## Test export

`Alton_Feature_Continuity_Test.mcworld`, based on
`Alton_Towers_Corrected_Foundations.mcworld`:

- 10,698 gray-wool ruin wall blocks.
- 26 roof cells:17white wool and9white-wool slabs.
- 14,856 boundary pattern blocks.
- 177 orphaned recorded plant halves cleared.

Native whole-target readback before → after missing cells:

| Family | Targets | Missing before | Missing after |
|---|---:|---:|---:|
| Supported roofs | 84,761 | 26 | 0 |
| Supported building walls | 67,714 | 0 | 0 |
| Locally supported ruin walls | 14,161 | 11,626 | 0 |
| Eligible boundary proxies | 77,283 | 15,398 | 0 |

Targets are counted per feature and basis; coincident targets can share one
physical voxel. Occupancy means non-plant/non-water solid, not verified material
or architectural accuracy. Counts exclude withheld geometry. There are still
344 ruin ring columns with unresolved heights and3,542 unresolved roof
footprint cells outside this repair's locally supported targets. Zero target gaps does
not mean all source footprints or architectural surfaces are complete.

Every accepted edit passed native name/state readback, the exported archive
round-tripped identically, unrelated native records were preserved, and all
1,755 protected navigation voxels were unchanged.13 targeted unit tests pass.
No Minecraft client validation was performed.

Tools: `repair_feature_continuity.prepare`, `ground_foliage_preview.export`,
`audit_feature_continuity.run`. Source hashes, per-feature coverage and withheld
statuses are recorded beside the export. The wall coverage image is a native
readback diagnostic, not a Minecraft screenshot.
