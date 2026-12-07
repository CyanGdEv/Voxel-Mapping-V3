# Public evidence training atlas, 29 November 2026

The Alton crop now has 47 additional numeric context channels and 19 additional
source-display views. This expands the evidence available for interpretation;
it adds no material ground truth and trains or promotes no reconstruction model.
The existing raw LiDAR/aerial reference remains byte-identical in every download.
No accepted production-world geometry is changed.

## Actual new acquisitions

| Source | Retained evidence | Meaning and limits |
|---|---|---|
| EA WWNP / OS | 19 water-body and 98 woodland polygons | Historical OS-derived extract; exact underlying OS edition unspecified. One further woodland polygon touched the crop only and was excluded. |
| Natural England | 3 ancient-woodland and 105 priority-habitat polygons | Four habitat categories; constituent inputs include NFI/OS. The revised ancient-woodland layer returned zero intersections. |
| OpenStreetMap | 10,507 elements: 9,235 nodes, 1,241 ways, 31 relations | 1,601 ways/tagged points form displayable geometry. Relations remain in the raw snapshot; no guessed multipolygon assembly. Tags, source IDs and timestamp retained. |
| Microsoft Global ML Building Footprints | 253 clipped building polygons | 223,520 regional features scanned. Published tile uploaded February 2026; individual imagery dates vary/are not established. Predicted footprints, not measured walls. |
| ESA WorldCover 2021 | Native nominal 10m categorical crop | Separate taxonomy/year from the existing Esri/Impact Observatory 2025 layer. Does not label individual paving or lawn blocks. |
| ETH global canopy height 2020 | Nominal 10m height and standard-deviation crops | Sentinel-2/GEDI-derived predictions, not individual-tree measurements. Retain uncertainty and 255 nodata. |
| Sentinel-2 Collection 1 | 13 May and 19 June 2025 | Blue/green/red/NIR at 10m; two SWIR bands at 20m. Cloud/shadow/uncertain/snow/nodata masks retained. Physical reflectance and NDVI/NDWI/NDMI provided. |
| ISRIC SoilGrids | Eight surface-property/statistic rasters plus clay interval-width derivative | 250m predictions, 0–5cm depth. Each crop is 11×5 cells with 50 valid cells; no fine soil-material labels or soil depth inferred. |
| BGS 50K WMS | Rendered bedrock and superficial-deposit maps | 1:50,000 source scale, rendered at 8m per image pixel. RGB style context, not licensed fine vector boundaries or material IDs. Artificial-ground/mass-movement maps had no nontransparent pixels in this request. |

Soil properties retained: clay median and 5th/95th percentile bounds, sand median,
pH median, silt mean, bulk-density mean and nitrogen mean. Conventional units
are explicit: texture percent, pH, kg/dm³ and g/kg. Clay interval width is the
upper minus lower prediction bound, in percentage points. The medians are not
silently substituted for means. Some organic-carbon/coarse-fragment requests
failed or were not advertised and are not included.

The catalogue contains six physical spectral bands and three indices per date,
three canopy/land-cover layers, nine soil channels, eleven vector indicators or
categories, and six BGS rendered colour components: 47 auxiliary channels total.
Each layer declares units, source hash, lineage, evidence type and
`ground_truth: false`.

## Satellite calibration check

The legacy Earth Search collection returned contradictory offset metadata.
Using it literally would subtract 0.1 reflectance twice and invalidate much of
the vegetation signal. The legacy files were excluded from the derived inputs.
Both acquisitions were reacquired from `sentinel-2-c1-l2a`.

Across every red/NIR pixel in both clipped dates, Collection-1 DN minus legacy
DN equals exactly 1,000. Collection-1 scale 0.0001 and offset -0.1 are applied
once. The code rejects ambiguous legacy collection radiometry rather than
guessing from brightness or the unreliable item-level offset flag. Index
calculations require finite, nonnegative bands and nonzero denominators. SCL
classes 4/5/6 are eligible; no SCL class is promoted to a material label.

## Download layout

`Alton_Training_All_Public_Compact.mcworld` is 25,006,004 bytes: the raw LiDAR
reference plus all 19 new contextual views. These smaller download volumes
contain the same full-resolution records, each with the complete raw reference:

| World | Bytes | Additional views |
|---|---:|---|
| `Alton_Training_Satellite_Canopy.mcworld` | 13,852,056 | WorldCover, canopy height/uncertainty, June RGB, NDVI, NDWI, NDMI |
| `Alton_Training_Soil_Geology.mcworld` | 12,970,814 | Clay, sand, pH, bulk density, clay interval width, two BGS maps |
| `Alton_Training_Mapping_Footprints.mcworld` | 11,661,252 | May RGB, historical OS polygons, habitat/ancient woodland, current OSM, Microsoft footprints |

The original six-view compact atlas remains available separately; it includes
the DSM, intensity, original GIS/land-cover and reviewed-label displays. These
download volumes are modality collections, **not** independent train/test splits.
All views retain one metre per block. Display copies are arranged with explicit
layout offsets; their positions in the atlas do not describe real geography.

Default spawn/raw reference: `/tp 2744 160 400`. New context-view teleports:

| View | Command |
|---|---|
| WorldCover 2021 | `/tp 512 160 4240` |
| Canopy height | `/tp 2816 160 4240` |
| Canopy uncertainty | `/tp 5120 160 4240` |
| Clay median | `/tp 512 160 5520` |
| Sand median | `/tp 2816 160 5520` |
| Soil pH | `/tp 5120 160 5520` |
| Bulk density | `/tp 512 160 6800` |
| Clay interval width | `/tp 2816 160 6800` |
| June NDVI | `/tp 5120 160 6800` |
| June NDWI | `/tp 512 160 8080` |
| June NDMI | `/tp 2816 160 8080` |
| May RGB | `/tp 5120 160 8080` |
| June RGB | `/tp 512 160 9360` |
| OS water/woodland | `/tp 2816 160 9360` |
| Habitats/ancient woodland | `/tp 5120 160 9360` |
| Current OSM | `/tp 512 160 10640` |
| BGS bedrock map | `/tp 2816 160 10640` |
| BGS superficial map | `/tp 5120 160 10640` |
| Microsoft footprints | `/tp 512 160 11920` |

Continuous displays use a blue-to-white scale with recorded bounds; magenta
means unknown. BGS and RGB views quantise source colours to the display palette.
Vector-map neutral backgrounds mean unmapped, not verified absence. Priority
habitat/OSM overlaps use documented display precedence, while their complete
feature records remain in the source bundle. No context map extrudes walls,
completes trees/paths, assigns soil blocks or invents lake depth.

## Numerical training data

Minecraft colours are lossy encodings. Use the numerical companion data when
training an interpretation model:

- `Alton_Public_Context_47_Channel_Broad_Training.zip` contains all 47 original
  broad chips, their unchanged reviewed labels/RGB/georeferences/split groups,
  the existing context, and aligned 47-channel auxiliary arrays.
- The full registered archive can be paired with a 46-channel sidecar and a
  one-channel Microsoft supplement. Sidecars reference the original archive by
  SHA-256 and sample ID; they do not duplicate its large RGB files.
- Each auxiliary NPZ contains `values` (H,W,C float32), `valid` (bool) and
  `source_cell_ids` (int64, -1 for unknown). Original values are not normalised
  using validation data. Native source grids and the catalogue are retained.

Both sidecars completed and were verified for all 327 registered records; the
other 19 records remain unregistered. The 46-channel sidecar is 15,605,079 bytes
and the Microsoft supplement 1,199,894 bytes. All original manifest fields,
including upstream lineage hashes, georeferences and split groups, are unchanged.
The separate numerical source bundle is 4,475,523 bytes and contains the new
native clips, processed rasters, catalogues and acquisition receipts. The full
cached classified LAS remains available in the workspace and is not duplicated
into this small bundle.

Rotated/overlapping chips, observations within the same coarse soil/satellite
cell, provider-model derivatives and datasets with shared lineage cannot become
independent validation examples. Soil validation needs separation at the native
250m-cell scale or broader holdouts. Rasterised vector cell IDs are display-grid
IDs, not independent survey samples; use the original feature IDs/lineage too.
PHI includes NFI/OS inputs; OSM/Microsoft/Overture can share imagery/features;
Sentinel-based products overlap in lineage. Count neither channels nor providers
as independent corroborating votes.

The existing 28-channel model/schema remains supported. It does **not**
automatically consume these 47 additional channels. Model extension, synchronised
augmentation, controlled ablations, geographic holdouts and calibrated acceptance
remain necessary before predictions can qualify for production block placement.
No new ground-truth masks were created and no real-data model was trained here.

## Verification and reproduction

All original broad archive members except the augmented manifest reproduce
byte-for-byte; every original sample field remains unchanged. Every auxiliary
array's validity agrees with finite numeric values, and unknown source-cell IDs
remain -1. Shared coarse-cell IDs are regression-tested across overlapping chips.

The native audits check every 40,108,032 source surface cells in the initial 18
new views and every 2,228,224 cells in the Microsoft supplement. They also compare
all corresponding native height entries with independently decoded block tops.
The raw reference is preserved through both stages. Each download is rebuilt
from the verified logical records, re-extracted, compared in full and reopened
with Amulet. Minecraft client import/render/play/save has not been tested.

Tests: 75 general tests pass with four optional native skips; all ten native
Bedrock/preview tests pass in the pinned runtime.

```sh
python -m tools.acquire_public_rasters --config reacquire-public-rasters.json --output new-native-cache
python -m tools.pack_public_context --dataset registered.zip \
  --catalog combined-catalog.json --output public-context.zip
python -m tools.pack_public_context --dataset registered.zip \
  --catalog combined-catalog.json --output public-sidecar.zip --sidecar
/workspace/bedrock-venv/bin/python -m tools.export_raw_preview \
  --packed atlas-packed --baseline raw-reference.mcworld --layout atlas-layout.json \
  --output training-atlas.mcworld --work native-world --report world-report.json
/workspace/bedrock-venv/bin/python -m tools.verify_raw_preview \
  --packed atlas-packed --world native-world-export-check --report world-report.json \
  --output world-verification.json
```

Source selectors, requests, native clips, processed rasters, catalogue, layout,
acquisition/processing scripts and hashes are retained under
`/workspace/evidence/expansion-2026-11-29/`. Output paths must be fresh. Generic
acquisition/packing code is separate from the dated Alton experiment configuration.
Existing archives and worlds are preserved.

## Sources, rights and remaining gaps

- [WWNP woodland constraints, OGL](https://www.data.gov.uk/dataset/8e5fc315-a3cc-4659-b444-44bc72f4d6f7/wwnp-woodland-constraints): contains OS data © Crown copyright/database right and Environment Agency information © 2015.
- [Ancient woodland, OGL](https://www.planning.data.gov.uk/dataset/ancient-woodland), [priority habitats metadata](https://services.arcgis.com/JJzESW51TqeY9uat/arcgis/rest/services/Priority_Habitats_Inventory_England/FeatureServer/0/metadata?f=html&format=default): Natural England/OS and the named contributing providers, including Cumbria Wildlife Trust CC-BY-4.0 material where applicable.
- [OpenStreetMap, ODbL](https://www.openstreetmap.org/copyright): © OpenStreetMap contributors; raw snapshot and derived geometry remain separately identifiable.
- [Microsoft footprints, CDLA Permissive 2.0](https://github.com/microsoft/GlobalMLBuildingFootprints): Microsoft; publication/upload dates do not establish imagery acquisition dates.
- [ESA WorldCover, CC-BY-4.0](https://esa-worldcover.org/en/data-access): © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium.
- [Sentinel COGs, free/full/open Sentinel terms](https://registry.opendata.aws/sentinel-2-l2a-cogs/): contains modified Copernicus Sentinel data 2025; COGs served by Element 84. [Radiometric metadata issue](https://github.com/Element84/earth-search/issues/71).
- [ETH canopy, CC-BY-4.0](https://langnico.github.io/globalcanopyheight/): Lang, Jetz, Schindler and Wegner (2023), *A high-resolution canopy height model of the Earth*, Nature Ecology & Evolution.
- [SoilGrids data/units/uncertainty](https://docs.isric.org/globaldata/soilgrids/SoilGrids_faqs_01.html), [CC-BY-4.0 access policy](https://docs.isric.org/globaldata/soilgrids/SoilGrids_faqs_02.html): ISRIC SoilGrids; provider-modelled predictions, not new soil sampling.
- [BGS 50K WMS, OGL](https://www.bgs.ac.uk/technologies/web-map-services-wms/web-map-services-geology-50k/): Contains British Geological Survey materials © UKRI 2026. Only the openly offered rendered maps are used here.

Overture's November release was discoverable, but the bounded buildings query
failed with HTTP 503 on a public Parquet object: **zero Overture features acquired**.
Some SoilGrids properties failed. SoilScapes and planning drawings are excluded
where a suitable open reuse licence/georeferencing has not been established.
Other public sources can be added after the same availability, licence, alignment
and lineage checks; this is not a claim to have exhausted every public dataset.
The supplied baseline RGB's acquisition/licensing scope remains unknown, so the
private preview does not establish permission to republish that imagery.
