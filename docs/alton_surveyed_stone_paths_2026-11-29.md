# Surveyed Alton Towers paths, stone preview — 2026-11-29

The bounded MasterMap surface query is complete across BNG E406912–408960,
N342896–343984, the existing 2,048 × 1,088m terrain grid. The entire cached OSM
Alton Towers Resort boundary lies inside this envelope. Completeness means the
provider query was paged to its end, not that every real-world paved surface
has been identified or independently surveyed in this cycle.

## Actual source acquisition

Received **594 unique TOID surface features**, using six successful feature
requests after one schema request and two rejected sortBy compatibility probes.
The provider does not support sortBy; startIndex pagination is checked for
missing/repeated TOIDs. The last page contains fewer than 100 records. Responses
and schema are cached privately; replay reads them without additional requests.
Network failures omit credential-bearing URLs. No key is written into code,
logs or cached request metadata. Account charges/redistribution rights remain
unverified; having no payment card is not a licence or usage guarantee.

Feature separation:

- **203 surveyed path polygons**, including source stair classifications.
- **122 surveyed manmade road/track polygons**.
- **237 broad manmade General Surface candidates**, retained separately and
  withheld from automatic path placement because their role is unresolved.
- **21 natural-track context polygons**, withheld from paving placement.
- **11 bridge features**, retained but withheld from DTM draping. Actual deck
  elevations need structure/DSM evidence, not a ground-height assumption.

All 325 selected geometries are valid and preserve their original vertices and
**39 interior rings**. Source polygons are not simplified. Rendering clips them
to the native terrain envelope without changing the cached source geometries.
This is not fine material classification: every selected path/road is rendered
as **minecraft:stone by explicit user request**.

## Alignment and existing evidence

Source and terrain share **EPSG:27700**. Rasterization uses the existing affine
`[1,0,406912,0,-1,343984]`, with no estimated translation or terrain resampling.
The path mask and ODN elevation GeoTIFFs use that exact grid. Each selected
surface cell is draped over original EA P_10682 bare-earth terrain, surveyed
2022-01-05. Existing source/world vertical offset is 98m; block top placement
retains the previous metre-quantized convention.

The selected polygons rasterize to **117,864 cells**. An additional **5,061
reviewed paving cells** use stone for the preview, while their original labels
remain byte-identical. Geometry, elevation and material confidence are recorded
separately. No new material labels or supervised targets are accepted.

The earlier OSM nominal-width/plaza displays (182,377 cells in total) are removed
before the surveyed replacement is drawn. Their uncovered background is a grass
preview placeholder, not a new lawn label. Other cached ground/water/floor
context remains. There are **166 cells** where a surveyed path overlaps the older
water proxy: the inspection world shows stone at original DTM height and records
them explicitly for review. That precedence is not independent validation of
shoreline accuracy. OSM and OS mapping can share source ancestry.

Native one-metre rasterization introduces grid quantization. CRS/grid agreement,
provider geometry and an aligned preview do not establish a measured one-metre
boundary-error result. Source edition dates and LiDAR dates differ; stair rise,
bridges and local gradients are not separately certified here.

## Actual Minecraft result

`Alton_Surveyed_Stone_Paths_Terrain.mcworld`: **1,747,838 bytes**.
SHA-256: `3e58f431e0e4b9df527ae893693c1c6dbaaae9419721611d0d77a08189fadd67`.
Spawn **2904,84,420**. Standalone ground preview; no tree/building/ride or marker
records are copied. Original and accepted worlds remain unchanged.

The existing exporter/independent verifier checks all **2,228,224 surface cells**,
**166,777,959 artificial support blocks**, all **8,704 chunks** and every native
height entry. Expected and actual nonair counts both equal **169,006,183**.
Artificial stone support is display backing, not measured geology or water depth.
ZIP CRC, native reopening and copied-download hash checks pass. Minecraft client
import/render/physics/play/save is **untested**.

Downloadable data include original selected polygons, all candidate surfaces,
exact-grid path mask, ODN path elevations, per-feature confidence/provenance,
acquisition/alignment and native verification reports. These are private Premium
account derivatives. Raw OS features and world binaries are not committed to the
public repository. Contains OS data © Crown copyright and database right;
account-specific terms and derivative redistribution rights must be checked.

## Verification and reproduction

Four paving regression tests pass: offline cache reuse, advertised geometry
property/TOID pagination, preservation of polygon holes and original labels,
bridge exclusion, nominal-width removal and default stone rendering. The full
working tree also passes 135 tests (11 optional native skips) and an isolated
58-test native suite (29 optional GIS/learning skips); those counts include
separate ongoing surface-mesh work, not just this paving commit.

Use `voxel_mapper.os_survey.acquire_paving` with the credential supplied at runtime
and a fresh private directory. The default envelope matches this terrain grid;
max_pages is bounded to 30, with 100 features per page. Preserve the cache for
replay. Then:

```bash
python -m tools.prepare_surveyed_paving --survey "$SURVEY_CACHE" \
  --base "$CORRECTED_GROUND_PACKED" --dtm "$ORIGINAL_DTM" --output "$FRESH_PACKED"
python -m tools.export_raw_preview --packed "$FRESH_PACKED" \
  --layout "$FRESH_PACKED/layout.json" --baseline "$PRESERVED_WORLD_TEMPLATE" \
  --output "$NEW_WORLD" --work "$FRESH_NATIVE_WORK" --report "$NEW_REPORT" --ground-only
python -m tools.verify_raw_preview --packed "$FRESH_PACKED" \
  --world "$FRESH_NATIVE_WORK-export-check" --report "$NEW_REPORT" --output "$NEW_VERIFICATION"
```

The base is the corrected ground-water payload, not the first historically
incorrect Wicker Man water preview. This cycle does not retrain/promote a model.
