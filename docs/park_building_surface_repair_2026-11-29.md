# Park-wide building-surface repair preview — 2026-11-29

The full retained 2,048 × 1,088m park/resort crop was audited. The final preview
adds **9,716 inferred roof blocks within 191 mapped building footprints** and
corrects the earlier exporter’s heightmap encoding throughout the world. Original
blocks, user annotations and the preceding track comparison remain in place.
This is an experimental roof-surface derivative, not a complete building repair
or an accepted production reconstruction. **Large missing facades remain
unresolved; no wall fill passed the conservative gate.**

## What actually ran

- Scanned all 10,537,336 cached EA P_10682/2022-01-05 returns. Use 96,902 pure
  building-class occupied voxel centroids; 6,557 class-6 points in mixed-class
  voxels are excluded from surface anchors. Duplicate returns are not extra
  spatial votes. Existing raw occupied voxels remain protected.
- Audit all 255 mapped building footprints, including 35 with no pure building
  returns, plus 885 unmapped source-return components. Components can be pieces
  of one building or classification errors; they are **not 885 extra buildings**.
- Fit bounded robust planes to original measured anchors. Minimum 16 supporting
  voxels, 0.20m inlier tolerance, non-degenerate surface span; maximum 12 planes
  per group. No footprint extrusion or wall downfill.
- Triangulated roof proposals need three original anchors, every 3-D triangle
  edge at most 8m and nearest original anchor at most 3m. DSM agreement within
  0.75m and height above the DTM are consistency vetoes. DTM/DSM/cloud share one
  survey lineage and do not constitute independent evidence.
- Sloped planes are voxelized at their actual cube intersections to connect
  metre-quantization cracks. This adds bounded surface voxels, not guessed roof
  thickness or building interiors. Fits/constraints never grow from new fills.
- Wall proposals have tighter 2.5m triangle / 1.25m reach limits. None qualify.
  Wider facade gaps and ambiguous openings need aligned facade/drawing evidence.
- Preserve 1,837 mapped ruin/courtyard columns, mapped overlaps, observed voxels
  and native occupied positions. This does not establish all real windows or
  skylights; unrecorded openings remain a limitation of inferred roof surfaces.

The audit generated 13,837 roof candidates: 9,216 plane-intersection voxels in
already sampled projection cells and 4,621 triangle-bracketed gap voxels. These
are voxel counts, not counts of independent holes. Another 2,472 competing
proposal occurrences were withheld. The final world applies only the **9,716
mapped-footprint candidates**. The other 4,121 candidates in 228 unmapped return
groups stay in review data because source class-6 can itself contain foliage.
No new labels are generated for training. A learned building classifier was not
trained or promoted in this cycle.

There are 1,376 proposed roof voxels within the 192m square centred on the supplied
camera at raw-world (2828,89,460); some are review-only. Camera position does not
uniquely identify the pictured building or provide its facing direction. One
nearby mapped example, Courtyard Tavern BBQ, receives 268 roof voxels; its missing
lower facades remain visible in the source-voxel comparison.

## Exporter heightmap bug found and fixed

Earlier previews used absolute `top_y + 1` in native Data3D heightmaps. That
assumption was wrong for these v9 chunks with world minimum Y=-64. Minecraft’s
saved chunks store `top_y + 1 - minimum_y`, hence **top_y + 65**, with zero for
empty columns. For example, an observed top block at Y=85 has stored height 150.

Two affected Minecraft-saved chunks each have the 64-block offset in all 256
columns. Eight small scalar observations and source-record hashes are retained
in `tests/fixtures/minecraft_saved_v9_heights.json`; the source world binary is
not committed. The global baseline audit finds 11 chunks already using native
relative heights and 35,027 using the older absolute encoding. The exporter now
checks actual world bounds and normalizes every overworld Data3D heightmap.

`finalize_display_heightmap`, the native exporter and the independent verifier
now use the client-compatible encoding. The regression includes real saved
observations plus negative-Y, empty-column and serialized-byte checks. Prior
height verification compared bytes against the same incorrect assumption;
those archived checks do **not** certify Minecraft-compatible heightmaps. The
older world files remain byte-for-byte historical artifacts. Prefer this corrected
derivative. Ground/track model metrics and source label counts are unchanged.

This metadata fix may affect rendering/height behavior. It does not create
missing wall blocks or establish that every reported visual gap was caused by
heightmaps. No Minecraft client import/render/play/save was executed here.

## Native world result

Download: `Alton_Park_Building_Repairs.mcworld` — 11,021,470 bytes.
SHA-256: `03a1d9625e439f81142b2c9d304f7c9f218ecda8ded742fd887bfeb8422b9637`.

Cyan concrete marks the inferred roof additions; original white/green/magenta
source colours retain their meaning. The earlier track tiles remain at their
existing coordinates. Return near the supplied camera using `/tp 2828 110 460`.
The internal world name/assets are inherited from the baseline.

- All 9,716 changes are additions into previously empty blocks; **zero existing
  blocks are replaced or removed**. Native source anchors are checked at their
  fixed raw-view translation before writes. Unmapped candidates are withheld.
- Correct global heightmaps; preserve biome payloads and unrelated native records.
  Exact changed record/chunk/height counts are in the matching JSON.
- Native codec round trips and exact changed-array comparisons, export/re-extract
  database equality, independent Amulet reads of every addition, and a second
  full before/after verifier all pass. The verifier checks all 8,969,728 height
  columns across the park and auxiliary comparison views against stored blocks using the corrected client encoding.
- Non-database assets and the original baseline archive remain unchanged. Amulet’s
  bounds probe can refresh level metadata on a working copy, so original asset
  bytes are restored before packaging. LevelDB compaction drops obsolete physical
  records while preserving every final logical record, keeping download size small.
- Production patch acceptance/budget gates stay unchanged. These inferred surfaces
  are separately marked development output, not accepted measured geometry.

## Reproduction and limits

Use the existing GIS runtime (`.[gis]`) and the same cached inputs named by SHA-256
in the JSON. OSM footprints supply dated context (ODbL); EA data use OGL. They
have different dates and cannot establish a current as-built facade layout.

```sh
python -m tools.repair_park_buildings --raw "$RAW_PACKED" --cloud "$CLOUD" --dtm "$DTM" --dsm "$DSM" --osm "$OSM" --output "$AUDIT"
```

In the pinned Amulet/NumPy 1.26 Bedrock runtime, use fresh output paths:

```sh
python -m tools.export_raw_preview --packed "$RAW_PACKED" --baseline "$BASELINE" --output "$WORLD" --work "$WORK" --report "$REPORT" --surface-audit "$AUDIT" --allow-surface-preview
python -m tools.verify_raw_preview --packed "$RAW_PACKED" --world "$REEXTRACTED_WORLD" --baseline-extracted "$EXTRACTED_BASELINE" --report "$REPORT" --output "$VERIFICATION"
```

The surface mode reuses the existing native codec/exporter/verifier. Its default
raw-view source offset is (2304,0), independently bound to measured anchors in the
world. Ordinary atlas mode continues to create separate chunks. The surface
fitting algorithm is not specific to an Alton ride or building layout.

Local suite: 105 total, seven optional native skips; isolated native suite:
32 total, 19 executed, 13 optional GIS/learning skips. Six geometric regressions
cover held-out roof gaps, protected openings/occupied points, large unsupported
spans, separate roof pitches, exact slope/cube intersections and facade limits.

Remaining work includes reviewed building/foliage negatives, independent facade
and roof-opening evidence, larger unsupported spans, temporally aligned geometry,
ruin-specific interpretation and in-game validation. A fully closed shell would
require assumptions about the missing walls that this preview does not establish.

The subsequent [wall and angled-face cycle](park_walls_and_faces_2026-11-29.md) adds measured-context infill and flags nearby-ruin/historic footprint ambiguities, including 416 earlier unaccepted roof voxels for review. These remain in the baseline; they are not verified roof or training labels.
