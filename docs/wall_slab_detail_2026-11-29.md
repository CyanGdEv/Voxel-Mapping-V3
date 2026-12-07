# Half-height retaining-wall detail

Added 2,299 bottom slabs to exposed tops of the existing inferred retaining-wall preview: 739 normal stone, 490 stone brick, 469 cobblestone, 380 andesite and 221 mossy stone brick. Bedrock 1.21.120 translation specifications were checked before placement. Cracked stone brick has no matching native slab, so cap positions use ordinary stone brick slabs; full blocks below retain the requested palette.

Cap selection uses fractional DTM values on the upper-bank integer contour within a 5×5m local window. Fractions below 0.5 receive a bottom slab; others retain full blocks. This is cosmetic smoothing of approximate wall candidates, not measured wall-top geometry or a new claim of physical accuracy. No random slab placement. Only blocks listed as prior wall edits are replaced; exposed air above is required. No new footprints or wall extensions, no changes to bridge/path cells.

All 2,299 native slabs independently reopened and verified for both material and bottom-half state. Affected heightmaps rebuilt. Three palette/height/slab regressions pass. The input archive is unchanged. Minecraft client testing remains outstanding.

Deliverable: `/workspace/shared/downloads/os-structures/Alton_Gardens_Walls_Slabs.mcworld`; adjacent JSON lists exact substitutions, source hashes and native verification count. Private plan: `/workspace/evidence/gardens-os-premium-2026-11-29/wall-slabs-plan.json`. Source wall-classification uncertainty remains unchanged.
