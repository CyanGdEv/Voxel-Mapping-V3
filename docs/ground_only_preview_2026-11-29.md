# Ground-only natural-material preview — 2026-11-29

**Superseded:** this first preview contains a confirmed historical-water error
in the Wicker Man area. Use the [corrected preview](ground_water_correction_2026-11-29.md).
Native export verification below does not validate present-day surface semantics.

`Alton_Ground_Only_Terrain_Preview.mcworld` is a standalone **1,892,870-byte**
Bedrock preview of the retained **2,048 × 1,088m** Alton Towers crop. It contains
solid bare-earth terrain, textured ground/path surfaces and native water blocks.
No trees, buildings, ride geometry, wool markers, diagnostic colours or source
world chunks/entities are copied. This is a display derivative, not a trained
model prediction or an accepted production repair. Existing world archives are
preserved unchanged.

SHA-256: `1738531a83fd9d28635809e9918546cbb15ccd17fea1f03926cfce44e4686702`.
Creative-mode spawn: **2904, 84, 420**. Source view offset: X=2304, Z=0.
The world uses a void generator outside the generated rectangle. Import the
`.mcworld` into Minecraft Bedrock. Native codec/archive checks pass; Minecraft
client import/render/play/save has **not** been executed.

## Source-based appearance

- EA P_10682 bare-earth DTM, surveyed **2022-01-05**, provides the complete 1m
  terrain grid. EPSG:27700; bounds E406912–408960, N342896–343984. Heights retain
  the existing 98m vertical offset and block quantization. No DSM canopy or
  roof geometry is used.
- Cached OSM provides **583 rendered path/plaza features**. Published surface
  tags select asphalt→gray concrete, paving stones→stone bricks,
  concrete→light-gray concrete, compacted/gravel→gravel, wood→oak planks,
  sett/cobblestone→cobblestone. Unspecified paving uses smooth stone.
  **565 line features use nominal widths**: 3m pedestrian paths and 5m roads.
  Published bounded widths and mapped plaza polygons are retained. Bridges,
  positive-layer paths and tunnels are excluded, except building passages.
- **5,535 reviewed label cells** override contextual styles. These include
  1,986 brick-paving and 1,198 stone-paving labels; generic paving remains
  generic. The original accepted-label array is retained separately.
- Historical OS woodland/water polygons and ESA WorldCover 2021 at native
  10m provide broad display context. Woodland/tree-cover areas use coarse dirt
  as a floor style, with mapped paths drawn across them. Grassland/background
  uses grass. This does not establish soil composition or the true surface
  beneath canopy/removed structures. Historical OS dates/alignment and current
  correspondence remain uncertain. Ten historical water features overlapping
  newer OSM water are withheld.
- **22 mapped water features** yield **47,907 water surface cells**. Use actual
  `minecraft:water` with `liquid_depth=0`, not blue concrete. Water occupies one
  block over artificial support; underwater depth is unknown. Flat DTM/shore
  proxies are bounded to a one-block change. High banks and conflicting levels
  do not produce guessed deep basins; uncertain channels retain DTM steps.
  Actual changes: **5,268 water cells lowered one block**, no raised cells;
  every nonwater height is unchanged. In-game water updates at uncertain
  shorelines remain untested.

Final top-surface counts: grass 807,004; coarse dirt 1,185,959; gravel 1,054;
stone bricks 6,072; brick 1,986; gray concrete 71,798; smooth stone 105,636;
water 47,907; oak planks 599; cobblestone 209. This input crop has no final
plain-dirt/mud/sand/concrete-style cells. No invented fine soil labels are added.

The backing is **166,781,461 artificial stone blocks**, from Y=-6 up to but
excluding each surface. It gives a solid preview rather than a floating skin;
it is not measured geological stratigraphy, soil depth or lake-bed depth.

## Provenance and training limits

`accepted_ground_labels` stays separate from `ground` render styles;
`new_accepted_labels_added=0`. GIS/provider predictions and nominal paths never
become fine material ground truth. Provenance codes: 0 unknown/background style,
1 broad land-cover style, 2 mapped woodland-floor style, 3 nominal line corridor,
4 published-width line, 5 mapped plaza, 6 reviewed label, 7 water proxy. Sources
can share lineage and are not independent corroboration. This preview contains
no RGB inference, model retraining, promotion or claimed park-wide accuracy.

The matching JSON records all source hashes, exact surface/provenance counts,
archive identity, native export and verification receipts. OSM is ODbL context;
EA/OS open-data provenance remains in the cached acquisition manifests;
ESA WorldCover is provider land cover, not independently reviewed labels.
A separate downloadable data bundle contains the styled payload, original
accepted labels, provenance, path/water derivations and reports, not the full
original LiDAR/aerial archives. The map PNGs are data-derived shaded maps,
**not Minecraft screenshots**; actual native blocks supply in-game textures.

## Complete native verification

The existing exporter now accepts an explicit ground-only mode, clears only a
fresh working-copy database, writes a new single-view world and preserves the
source archive hash. **152,956 source logical records are intentionally omitted**,
including source chunks/player data. No other world baseline is modified.

Independent re-extraction/native palette decoding verifies all **2,228,224
surface cells**, all **166,781,461 support blocks**, all **8,704 chunks** and
all **2,228,224 height entries** (`top Y + 65` for minimum Y=-64). Expected and
actual nonair counts both equal **169,009,685**. No marker platforms, raw point
voxels, global entity records or chunks outside the terrain rectangle remain.
Amulet separately reopens the exported world and checks sampled blocks.
ZIP CRC and final copied download SHA-256 also pass.

Main local suite: **118 total, 109 executed, nine optional native skips**, all
executed tests pass. Isolated minimal native suite: **45 total, 25 executed,
20 optional GIS/vector/learning skips**, all executed tests pass. Five new tests
cover style/nominal-width separation, under-canopy paths, reviewed precedence,
water/no-depth semantics, negative-Y support and native omission of original
tree/building/player records. The GIS test runs in the main environment; four
other tests execute in the isolated native environment. CI includes the native
new suite alongside the existing regression checks.

## Reproduction

Install GIS dependencies in the source-preparation environment and the pinned
Bedrock dependencies in the native environment. Use the existing cached inputs:

```bash
python -m tools.prepare_ground_preview \
  --raw /workspace/experiments/raw-source-preview/packed \
  --dtm /workspace/evidence/alton/ea-2022/ea-national-dtm.tif \
  --osm /workspace/evidence/expansion-2026-11-29/osm-context.geojson \
  --os-polygons /workspace/evidence/expansion-2026-11-29/os-polygons/gis-evidence.geojson \
  --landcover /workspace/evidence/expansion-2026-11-29/esa-worldcover-2021.tif \
  --output /workspace/evidence/new-ground-packed

/workspace/bedrock-venv/bin/python -m tools.export_raw_preview \
  --packed /workspace/evidence/new-ground-packed \
  --layout /workspace/evidence/new-ground-packed/layout.json \
  --baseline /workspace/experiments/Alton_Park_Walls_And_Faces_Updated.mcworld \
  --output /workspace/experiments/new-ground.mcworld \
  --work /workspace/experiments/new-ground-native \
  --report /workspace/evidence/new-ground-export.json --ground-only

/workspace/bedrock-venv/bin/python -m tools.verify_raw_preview \
  --packed /workspace/evidence/new-ground-packed \
  --world /workspace/experiments/new-ground-native-export-check \
  --report /workspace/evidence/new-ground-export.json \
  --output /workspace/evidence/new-ground-native-verification.json
```

Use fresh output/work/report paths. No new exporter, production acceptance rule
or automatic label-propagation mechanism is introduced.
