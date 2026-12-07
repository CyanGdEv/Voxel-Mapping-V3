# Solid wall and white-roof envelopes

User requested filling windows and other openings to obtain solid geometry, then
reported further wall/roof openings and requested white wool and roof slabs.

The new test world is `Alton_Solid_Geometry_White_Roofs.mcworld`. It is based on
`Alton_Feature_Continuity_Test.mcworld` through two native-safe patch stages:

1. `seal_towers_wall_openings.prepare`: close the mapped Towers wall rings from
   actual terrain blocks to their wall-top envelope. Periodic per-ring height
   interpolation fills longer runs previously withheld. Nearby original class6
   measurements can support rings without returns; invalid/absent local heights
   may use OS AbsH2 as a labelled envelope proxy. Windows, doors and wall
   passages are deliberately sealed. Roofless interiors/courtyards stay empty.
   This adds 4,665 gray-wool blocks; all 1,780 ring columns receive a height.
2. `complete_white_roof_envelopes.prepare`: complete roof footprints for 528
   supported non-heritage building features, retaining polygon holes. Nearest
   original roof heights supply unobserved parts of each feature; this is an
   explicitly inferred complete envelope.21 terrain-conflicting cells use OS
   eaves or same-feature median measured roof clearance. White wool and native
   bottom-half white-wool slabs form roofs, full white wool joins height steps,
   and gray wool closes wall-to-roof gaps. This adds/replaces 11,303white wool,
   1,725white-wool slabs and7,859gray wool blocks.

The roof planner also fixes a conflicting-edit defect: when a later overlapping
feature already matches its desired roof material in the baseline, any pending
older wall edit at that voxel must be removed. Otherwise a correct existing
white slab could silently turn gray despite successful per-edit readback.
Roof risers stop above terrain, where the ground already closes the envelope.

## Verification

`audit_solid_envelopes.verify` checks all final targets, not just changed cells:

- 18,136 Towers wall targets contain full masonry/wool blocks; zero gaps or
  partial blocks. Current palette:16,692gray wool,1,443white wool,1andesite.
- 105,640 roof/join targets match expected names and states exactly.
- Roof/roof-join palette contains only64,129white wool and33,652white-wool slabs.
- Zero unresolved height cells within these completed wall/roof envelopes.
- Every patch passed native archive roundtrip, unrelated-record preservation and
  accepted-edit state readback.13 targeted tests pass, including a regression
  audit that rejects a stale gray roof and a non-solid fence in a wall envelope.
- No Minecraft client validation has been performed.

Saved receipts retain source hashes and label inference. This is a solid
geometric envelope, not a surveyed reconstruction of openings or roof forms.
Unsupported building features without roof evidence are not newly roofed, and
heritage ruin courtyards are not closed by invented roofs.
