# Ground foliage before paving redesign

User requested ground foliage/terrain textures first, then a simpler start/end Gardens palette comparison. Used the pre-rejected-paving continuity world as baseline, so the failed classifier paving trial is not retained.

Executed evidence-constrained procedural ground cover within mapped grass/meadow, woodland and surveyed scrub on current grass surfaces. Paving, water and mapped buildings excluded with clearance masks. The short-vegetation raster did not supply accepted low leaf placements in the first run; mapped OS scrub provides context for procedural low leaf clusters. Exact bushes, plant positions/species and soil are not measured. No flowers/species classification invented.

Final native counts:45,184 short grass;27,198 tall-grass blocks forming13,599 paired plants;13,498 ferns;3,303 persistent oak leaves;17,556 rooted dirt;485 dirt-path blocks. Total107,224. Plant pairing/support and native collision preconditions checked. Rooted dirt and dirt-path patches are user-requested display texture, not geological/soil labels. Dirt-path surface is1/16m below a full block; terrain source grids remain unchanged. All foliage additions avoid overwriting actual occupied geometry.

All107,224 placed blocks/states independently read from re-extracted native data; complete database/archive roundtrip verified. Heightmaps rebuilt for affected chunks with original biome bytes retained. One fern was removed after checking additional OS building footprints, and the export roundtrip was rerun. Generator now includes those footprints in exclusions. The connected bridge remains traversable across97 deck/anchor cells with2-block headroom. Four ground-cover/bridge regressions pass. Original source archive preserved; Minecraft-client testing remains pending.

Deliverable `/workspace/shared/downloads/os-structures/Alton_Ground_Foliage_Preview.mcworld`,2,545,287 bytes; adjacent JSON provides every block, source hashes, procedural evidence kind and corrections. Implementation reuses existing native palette codec/archive utilities, preserving current native wool roof slabs. No new world exporter or production terrain labels.

## Next paving rule recorded from user

Compare representative start/end appearance on each intended Gardens path section; choose one dominant group and adjust its recipe weights to the average observed colour. Stone/asphalt combinations should use weathered asphalt. Average colour in a perceptual colour space, not numerical class IDs. Do not blend across disconnected paths, water, walls or different levels. This rule has not yet been executed; no paving textures changed in this ground-cover export. Exact path endpoints and reliable sample regions still need selection/registration. Other routes/material transitions should not be overwritten by a whole-Gardens average.
