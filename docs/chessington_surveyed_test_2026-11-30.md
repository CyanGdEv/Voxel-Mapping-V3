# Chessington World of Adventures test world

`Chessington_V3_Surveyed_Test.mcworld` applies the Alton Towers construction
rules to a fresh Chessington scene. This reuses deterministic surveyed geometry
and user block palettes, not a newly trained model or copied Alton chunks.

## Sources and frame

- BNG bounds516480,161664,518144,163200, at1metre per block.
- World originX0/Z0 maps to BNG516480/163200; Z increases south.
- LocalY is ODN elevation+32, quantized using the existing surface-top convention.
- EA1m composite DTM and last-return DSM: complete native aligned1536×1664 grids.
  Survey observation dates vary; recent attractions may postdate the elevation.
- OS MasterMap intake:2,427areas,6,684lines,126points, all layers complete.
  Acquisition used95 bounded requests (maximum141 including pagination extension).
  API account billing/quota and premium redistribution terms are not independently
  verified. Raw OS geometry stays outside Git in the private evidence directory.
- OS points are retained as context; not all points become fabricated objects.
- Nominatim verified the park identity; Overpass was unavailable. Ground geometry
  uses OS polygons rather than estimated OSM widths.

## Result

- 2,555,904terrain cells;360,069path/paving cells;42,800water cells.
- 698complete inferred building envelopes and23height-unsupported features withheld.
- Gray wool walls; white wool and native white-wool slabs form roofs.
- Exact approved stone/asphalt recipes selected by OS classes, not aerial colour.
- 69,435generic boundary proxy columns,17,488path half-slab transitions.
- DSM-height vegetation shells:35,006canopy columns,3,693procedural trunk locations.
  These are not surveyed individual tree positions/species or raw point-cloud meshes.
- Artificial solid terrain backing, ground reconstructed before vegetation.
- Roof polygon holes remain open; walls are solid shells. No fabricated coaster
  meshes or unsupported engineered bridge decks are claimed.

World name: `Chessington World of Adventures - Surveyed V3 - White Roofs`.
Spawn: `849 98 751`.

## Validation

9,984native chunks written and archive-roundtrip checked. Native palette/state
and full-volume readback checked119,488,512voxels, including117,832roof blocks,
148,665gray-wall blocks and2,555,904heightmap columns. No Alton terrain/chunks
copied. Native wool slabs bypass the older translator. Two focused tests cover
roof half-height conventions, solid wall continuity and vegetation precedence.
No Minecraft client validation was performed.

The generic builder is `python -m tools.generate_surveyed_park`, with explicit
source/packed/output/work paths and a native palette/biome-format reference.
`prepare` binds sources by hash; `export` creates a fresh void seed and validates
all generated chunks before returning. Existing Alton worlds are untouched.

Attribution: contains OS data © Crown copyright and database right2026; OS
Premium account terms apply. Contains Environment Agency information ©
Environment Agency and/or database right, supplied under OGL3.0.
