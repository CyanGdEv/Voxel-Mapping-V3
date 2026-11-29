# Additional LiDAR, historical terrain and tree context

Eight more source-display views and twelve numeric auxiliary channels have been
prepared for the Alton Towers crop. The combined broad training download now has
59 auxiliary channels, alongside its original RGB, reviewed labels and existing
model context. No model was trained or promoted and no accepted world was edited.

## Acquired and processed evidence

| Evidence | Native grid / usable coverage | Interpretation |
|---|---|---|
| EA first-return DSM, 5 January 2022, P_10682 | 1m; 2,196,960 cells, 98.60% | Observed first-return surface elevation, metres ODN. Cached survey newly included in the atlas. |
| First-return height minus same-survey DTM | 1m; 1,851,533 cells, 83.09% | Surface height above terrain; no automatic tree/building classification. Negative differences remain unknown. |
| First-return minus last-return DSM | 1m; 1,782,657 cells, 80.00% | Difference between interpolated survey products; not canopy density or a material label. Negative differences remain unknown. |
| EA vegetation object model | 1m; 933,642 positive cells, 41.90% | Automated vegetation classification with height. Zero background is excluded from numeric height, not treated as confirmed absence. Hillshade is excluded. |
| EA DTM, 1 December 1999, P_1478 | 2m; 543,142 cells, 97.50% | Newly downloaded historical terrain, not current terrain. Two native tiles contribute to the crop. |
| 2022 minus 1999 terrain datasets | 2m; 543,142 cells | 2022's four 1m cells are averaged into each 2m cell. Both sources identify ODN, but 1999 uses OSTN97 / OSGM91. Uncorrected dataset difference is not confirmed terrain change. |
| Forest Research Trees Outside Woodland V2 | Native BNG polygons; 1,004 retained | Provider predictions with category, mean/min/max/std height and LiDAR year: six numeric channels, two displays. |

The historical terrain archive downloaded successfully: 30,559,073 bytes, SHA-256
`ff40694f266f43325f6339e8d06ca452797cf8995f7df8c5d514a9cbd3c43fc3`.
Its advertised companion 1999 DSM returned HTTP 404. The current EA catalogue
returned fourteen entries, none finer than 1m for this query. No finer survey or
complete park-wide coverage has been established.

The historical dataset difference ranges from -7.99m to +11.14m, median +0.355m.
These values include survey, processing, registration and real-world differences;
they are not an earthworks measurement or an estimated correction.

## Trees Outside Woodland V2

The [Forestry Commission catalogue](https://www.data.gov.uk/dataset/fe2894f3-3225-4b9f-a59d-9992a0fcc6b7/national-trees-outside-woodland-map-version-2)
licenses the product under OGL. The official OGC Features endpoint initially
returned 503; `f=json` subsequently succeeded. Both pages were acquired and the
1,023 distinct IDs reconciled to `numberMatched`. A second acquisition requested
native EPSG:27700 coordinates, avoiding the rounded EPSG:4326 rendering.

Fifteen invalid native geometries were retained in the raw source but rejected
from processing; four more had no positive-area intersection with the exact BNG
crop. The 1,004 retained polygons comprise 439 lone-tree polygons, 237 groups,
23 small woodlands and 305 NFI overhang-canopy polygons. They are **not** a count
of individual trees. All 1,004 identify P_10682 and LiDAR year 2022, so they are
not independent corroboration of the existing EA survey. OS, OSM, Planet imagery,
NFI and Living England also contribute to the provider's processing/classification.

Six rasters preserve the polygon attributes. Height statistics are constant
within each source polygon, not new pixelwise measurements; the 1m raster grid
does not establish 1m survey accuracy. Unmapped areas remain unknown. The raw
source retains habitat and urban/rural attributes without invented taxonomies.
No trunks, species, tree positions or canopy volumes are inferred.

## Downloads and coordinates

Each world contains the complete unchanged raw LiDAR/aerial reference plus the
listed additional displays. All are below 13 MB in decimal bytes:

| Download | Bytes | Displays / teleport commands |
|---|---:|---|
| `Alton_Training_Return_Surfaces.mcworld` | 12,753,958 | First-return DSM `/tp 512 160 13200`; height above terrain `/tp 2816 160 13200`; return spread `/tp 5120 160 13200` |
| `Alton_Training_Vegetation_Historic_Terrain.mcworld` | 10,756,010 | VOM `/tp 512 160 14480`; 1999 terrain `/tp 2816 160 14480`; dataset difference `/tp 5120 160 14480` |
| `Alton_Training_Trees_Outside_Woodland_V2.mcworld` | 10,524,246 | Tree classes `/tp 512 160 15760`; polygon mean height `/tp 2816 160 15760` |

Raw reference: `/tp 2744 160 400`. Existing players may retain their previous
position. These are additional download volumes; earlier six-view and public
atlases remain available unchanged. Views retain one metre per block, with
explicit layout translations. The displays use a one-block **2022 terrain** skin:
even the historical view is a colour map on that skin, not a replacement terrain.
Magenta means unknown. Continuous colours run blue to white using recorded limits:
100–220m DSM/1999, 0–40m height/VOM/TOW mean, 0–20m spread, -5–+5m difference.
TOW classes use lime for lone-tree polygons, green for groups, cyan for small
woodland and orange for NFI overhang.

`Alton_Public_Context_59_Channel_Broad_Training.zip` is 5,536,620 bytes and includes
all 47 original broad chips. Every original member except the augmented manifest
is byte-identical; all original sample fields, georeferences and split groups are
preserved. Auxiliary arrays carry numeric values, validity and source-cell IDs.
This replaces neither ground-truth labels nor the production 28-channel schema:
the existing model does not automatically consume the 59 auxiliary channels.

The two small supplements for the larger original registered archive are
`Alton_Extra_LiDAR_History_327_Sidecar.zip` (12,172,143 bytes) and
`Alton_TOW_V2_327_Sidecar.zip` (1,377,751 bytes). Both contain 327 aligned records;
19 remain unregistered. They reference the original registered V2 archive by
SHA-256, without copying its RGB/label files. Rotations, overlapping samples,
same-feature statistics and shared survey/model lineages remain dependent.

Three numerical source bundles, each below 12 MB, contain the new rasters,
catalogues, acquisition receipts and reproduction scripts. The download manifest
records every artifact's size and SHA-256. TOW data attribution includes Forestry
Commission copyright and OS Crown copyright/database right 2026; survey products
contain Environment Agency information under OGL 3.0.

## Verification and limitations

`clip_raster_archive` mosaics only congruent native grids, preserves nodata,
rejects differing overlap, rejects lossy value encodings and supports explicit
member selection so a hillshade cannot silently become a height raster. Regression
tests exercise gaps, shifted grids, overlap conflicts and paired-raster exclusion.

Native audits checked all 13,369,344 new LiDAR/historical display surface cells,
4,456,448 TOW display cells and all corresponding heightmap entries. Complete
new non-air counts agree. All 43,229 raw-reference database records are unchanged
in each export. Split worlds reproduce exactly the selected records of the fully
verified larger world, then pass extraction/database comparison and Amulet reopen.
Minecraft client import/render/play/save has not been tested.

Radar/annual Sentinel composite index requests still return 503; no numeric SAR
assets were acquired. NCEA hedgerows are not yet published under OGL according
to the TOW methodology report. Planning work is recorded separately in
`alton_planning_discovery_2026-11-29.json`: its seventeen leads are an incomplete
discovery queue, with current register access blocked and no drawing reuse or
as-built geometry accepted.

Machine-readable metrics and artifact hashes:
`additional_public_evidence_2026-11-29.json`.
