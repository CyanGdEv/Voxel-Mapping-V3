# Corrected ground-preview water placement — 2026-11-29

The first ground-only preview incorrectly placed water in the Wicker Man area.
Its complete native export checks verified that requested blocks were written
correctly; they did **not** establish that historical water boundaries represented
present-day ground. The user identified this semantic error. The corrected
preview supersedes the first ground-only download; existing archives are kept.

## Cause and implementation

The preview promoted historical OS WWNP water polygons into present-day water
whenever they did not intersect an OSM water way. That is not valid evidence of
current water. In addition, the cached OSM context contained ways/tagged points
but omitted relations from its rendered geometry, although the complete raw
Overpass snapshot was already available. This omitted lake islands and some
current water boundaries, allowing old polygons to fill the gaps incorrectly.

- Historical-only water no longer creates water blocks, regardless of terrain
  flatness or absence from OSM. All 19 historical features remain cached and
  are reported as withheld; 13 overlap current mapping. Overlap/shared lineage
  is not independent corroboration.
- Assemble complete OSM water multipolygons from the existing raw snapshot,
  including split/reversed ring segments and dry inner rings. Do not snap,
  close missing geometry, infer members, or repair ambiguous topology. Withhold
  an entire incomplete/invalid relation and report why.
- Two current water relations assemble successfully: `4025117` (The Boating
  Lake, six inner rings) and `4025126` (one inner ring). All seven dry islands
  remain free of water in the raster. Together they retain 958 dry cells;
  308 of those cells were incorrectly water in the first preview.
- Existing reviewed ground masks override contextual maps. Their original
  accepted-label bytes remain identical; no new supervised labels are added.
  This is a source-policy correction, not ground-model retraining/promotion.

The cached OSM database snapshot is **2026-11-29T03:35:06Z**, not a field-survey
or imagery acquisition date. Individual OSM geometries can still be stale or
inaccurate. The historic WWNP extract has no specified underlying OS edition.
The aligned RGB reference visibly contains Wicker Man at the conflicting
polygon, but its imagery date/licensing scope remains unknown; it was inspected
locally and is not redistributed in the correction downloads. ESA WorldCover
2021 also marks 2,360 of the 2,384 cells as broad built cover and none as water;
coarse provider classification is contextual evidence, not a fine ground label.
No algorithm uses a Wicker Man-specific coordinate/name exclusion.

## Actual changes

Historical source `os-water-wwnp/1601084`, around Minecraft X2959/Z429:

| Measure | First preview | Corrected preview |
|---|---:|---:|
| Water cells within that 2,384-cell polygon | 2,384 | **0** |
| Grass display cells | 0 | 2,292 |
| Coarse-dirt floor display cells | 0 | 24 |
| Mapped generic paving cells | 0 | 68 |

All terrain heights there equal the original DTM block heights. Dry styles are
still display approximations, not newly accepted grass/material annotations.

Across the retained 2,048 × 1,088m crop: water count changes from 47,907 to
**43,584**; 4,913 water cells become dry styles and 590 dry cells become water
using current boundaries. **5,503 top-material cells** and **6,093 height
columns** change. Every top-material change involves old/new water, and every
height change occurs in an old/new water column. All 5,535 reviewed label cells
remain unchanged. The corrected preview renders 15 current mapped water
features plus the same 583 path/plaza features; 565 path lines retain explicitly
nominal preview widths. No tree, building, ride or debug overlays are added.

`Alton_Ground_Terrain_Preview_Water_Corrected.mcworld`: **1,889,273 bytes**.
SHA-256: `304a4903e3f50e9eb737520b9b84debac2d9ccab0e722c40a789a393037b472e`.
Spawn: **2904,84,420**. The original supplied world and first preview remain
unchanged. Prefer this corrected download.

Complete native checks pass for all 2,228,224 surfaces/height entries,
166,777,824 support blocks and 8,704 chunks; expected/actual nonair totals are
169,006,048. Native verification receipts and all source identities are in the
matching JSON.
This remains a preview: most path widths/background/floor materials are nominal,
ground under removed structures may be unknown, water is shallow with proxy
levels and artificial stone backing, and lake depth/geology are not inferred.
Minecraft client import/render/physics/play/save has not been tested. Correcting
this identified water error does not establish park-wide ground-material accuracy.

## Reproduction and regression coverage

Use the preceding ground-only report's source preparation/export/verification
commands, add the raw snapshot to preparation, and use fresh corrected outputs:

```bash
python -m tools.prepare_ground_preview \
  --raw /workspace/experiments/raw-source-preview/packed \
  --dtm /workspace/evidence/alton/ea-2022/ea-national-dtm.tif \
  --osm /workspace/evidence/expansion-2026-11-29/osm-context.geojson \
  --osm-raw /workspace/evidence/expansion-2026-11-29/osm-current.json \
  --os-polygons /workspace/evidence/expansion-2026-11-29/os-polygons/gis-evidence.geojson \
  --landcover /workspace/evidence/expansion-2026-11-29/esa-worldcover-2021.tif \
  --output /workspace/evidence/new-corrected-ground-packed
```

`--osm-raw` is optional for callers with already complete GeoJSON; omitting it
never enables historical water fallback. This correction reuses the existing
exporter and does not widen production acceptance gates.

The main suite passes **120 total / 111 executed / nine optional native skips**.
The isolated minimal native suite passes **47 total / 25 executed / 22 optional
GIS/vector/learning skips**. Two new relation tests verify dry islands from
split/reversed rings and whole-relation withholding for incomplete members.
The GIS integration fixture now places a historical water polygon across an
explicit current dry island: the island stays dry, a current boundary stays
water, and an additional historical-only polygon outside current water stays
dry. Historical data adds no water. Existing native tests still verify
source-object omission, actual water encoding, solid backing and heightmaps.

## Source notices for preview/data downloads

© OpenStreetMap contributors, ODbL 1.0:
<https://www.openstreetmap.org/copyright>. OSM-derived source geometry and
preview derivations retain ODbL attribution and source provenance.

Contains OS data © Crown copyright and database right; © Environment Agency
copyright and/or database right 2015 (historical WWNP extract, contextual only).
Contains Environment Agency LiDAR data © Environment Agency copyright and/or
database right. Open Government Licence v3.0:
<https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/>.

ESA WorldCover 2021, ESA WorldCover consortium, CC BY 4.0:
<https://esa-worldcover.org/en/data-access>. Land cover is a provider prediction;
no attribution implies provider endorsement of these preview block choices.
The downloadable bundle contains derived styles, original reviewed labels and
source/provenance receipts, not proprietary Minecraft assets or reference RGB.
