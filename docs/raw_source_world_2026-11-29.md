# Alton Towers raw-source world, 29 November 2026

**Heightmap correction:** The subsequent [park-wide surface repair](park_building_surface_repair_2026-11-29.md) found that these previews used absolute heights where Minecraft-saved v9 chunks require heights relative to minimum Y=-64. Earlier height checks repeated that incorrect assumption. Source/block counts and training results remain unchanged; use the corrected derivative for client-compatible heightmaps.

A separate native Bedrock world combines the existing park with six source
visualisations **before model inference**. It is an evidence viewer, not an
accepted reconstruction upgrade. All 63,650 original database records, including
the latest 38 verified block repairs, remain byte-identical. Only new atlas
chunks were added. Outside the database, only `level.dat` and `levelname.txt`
changed, for the preview name, creative-mode spawn and disabled random ticks.

Output: `Alton_Towers_Raw_Sources_No_AI.mcworld`, 37,083,034 bytes.
SHA-256: `ef75817e40bdde9df93e4f6390eee9674ab0b3a59f7889f1c7ad778d39a18f4c`.
Baseline SHA-256:
`4825dadc4a0e0d4e3874affff1583dba0d631280a79b3e7af1bd9ca4a73f1ae1`.

## Visiting the views

Import the `.mcworld` in Bedrock. The world retains Bedrock 1.21.120 metadata.
The existing park remains at its original coordinates. The new default spawn is
on a white viewing platform at `(2336,160,-40)`; a saved imported player can keep
its previous location because original player records were preserved. Commands
were already enabled in the supplied world. Use creative flight and these
teleports to visit the source views:

| View | Teleport | Full source-grid layout offset X,Z |
|---|---|---|
| Raw LiDAR returns + aerial terrain colours | `/tp 2744 160 400` | 2304, 0 |
| Measured DSM surface | `/tp 5048 160 400` | 4608, 0 |
| Satellite land-cover classes | `/tp 2744 160 1680` | 2304, 1280 |
| GIS + archived OSM evidence map | `/tp 5048 160 1680` | 4608, 1280 |
| Raw ground-return intensity | `/tp 2744 160 2960` | 2304, 2560 |
| Reviewed ground labels, courtyard focus | `/tp 5497 130 2911` | 4608, 2560 |
| Original park, comparable Mutiny area | `/tp 440 160 400` | 0, 0 |

Each view covers the same 2,048 × 1,088 metre crop at **one metre per block**.
Offsets arrange copies for comparison; they do not represent a new geographic
registration. Source pixel centres are E=406912+X+0.5, N=343984-Z-0.5.
Terrain block bottom is round(DTM ODN)-99; raw point voxels use floor(Z ODN-98).
Spatial quantisation is not a claim of metre-level source accuracy.

This uses the aligned, usable sources already cached for the supplied park crop.
The 19 unregistered training views cannot be placed reliably and remain excluded.
Survey archives outside the crop and uncertain/unreviewed labels are not invented
into geometry. Different source footprints leave visible gaps.
"Raw" here means no trained reconstruction model was applied: the supplied
DTM/DSM, satellite classifications and GIS are already provider-derived products.
DTM values over water do not establish lake-floor elevations or water depth.

## What the blocks mean

- **Raw returns:** 10,537,336 source points become 5,685,809 unique metre voxels
  after 425 noise/flag/invalid-metadata exclusions. No points are connected into
  walls, branches or filled canopies. Grey = ground return, white = building
  return, lime/green = classified vegetation, light grey = unclassified,
  blue = water return, orange = bridge return, yellow = other classification.
  Magenta marks 236,789 voxels with conflicting observed point classes. These
  colours encode survey classes, not actual construction materials.
- **Terrain/aerial:** a one-block DTM skin preserves the 2,228,224 terrain cells.
  The supplied georeferenced RGB mosaic covers 1,499,136 cells; its colours are
  quantised to concrete colours for display. Missing imagery stays neutral stone.
  There is no inferred subsurface soil thickness or geology. Ground returns can
  overlap this skin, producing grey measured-return dots in the raw view.
- **DSM:** 2,196,914 observed raster cells are shown as a skin at measured height.
  The remaining 31,310 cells stay empty. No invented side walls or roof closure.
- **Satellite:** nearest-neighbour display of the cached nominal 10m 2025 product.
  Blue=water, green=trees, cyan=flooded vegetation, yellow=crops, red=built area,
  brown=bare ground, white=snow/ice, light grey=clouds, lime=rangeland.
  Magenta is outside available coverage/unknown. A red cell is not a paving label,
  and lime is not verified lawn. Resampling does not create finer information.
- **GIS:** all 441 cached source features are considered; only their intersection
  with this crop is visible. Pink=heritage designation, lime=habitat coverage,
  green=woodland context, cyan=river centreline, blue=water polygon,
  white=generalised building footprint, magenta=heritage location. Later colours
  in this list take display priority over earlier overlaps. Individual source
  masks remain in the payload. Archived OSM positive line cells overlay the map:
  orange=pedestrian, yellow=building, blue=water. There are 323 archived pedestrian
  cells, zero building/water positives. No widths, depths or heights are inferred.
  Habitat colours show source coverage, not fine vegetation/material labels.
- **Intensity:** the observed class-2 LAS mean covers 1,729,427 cells. Black,
  grey, light grey and white show four brightness bins between the crop's 2nd
  and 98th percentiles. Magenta = no observation. This is uncalibrated intensity,
  not soil identification or reflectance. Original values remain in the source
  raster and the percentile bounds are recorded in the source report.
- **Reviewed labels:** 474 grass, 1,198 stone paving, 1,986 brick paving,
  18 asphalt and 1,859 unspecified paving cells. Overlaps are deduplicated;
  disagreements remain ignored. Stone is the unknown background, grass blocks
  encode reviewed grass, stone bricks encode stone paving, bricks encode brick,
  grey concrete encodes asphalt, light grey concrete encodes unspecified paving.

There is **no separate verified soil survey or reviewed soil/mud/gravel coverage**
in the available cache. LiDAR class 2 means ground, not soil. No soil map, material
model output, automatic path completion, synthetic lake depth, building extrusion
or model-based reconstruction is added by this export.

## Verification and reproducibility

Amulet's existing Bedrock encoder writes only new chunks on a fresh baseline
copy; the bounded production repair writer is unchanged. The archive was
re-extracted, its complete database compared, and reopened through Amulet with
228 sampled block checks. An additional independent native palette audit checks
**every one of 13,338,034 source surface cells and 5,685,809 return voxels**.
The exact new non-air count is 18,085,195, including 6,656 artificial direction
marker/platform blocks. There are 52,224 source chunks and 26 marker/platform
chunks. The native count equals the source surfaces plus return voxels minus
945,304 shared occupied indices, plus the markers. Original records are unchanged.

The exporter explicitly computes native signed Data3D height metadata from each
new chunk's occupied blocks; Amulet otherwise defaults it to zero for new chunks.
The verification also compares all 13,376,000 atlas height entries against independently
decoded observed tops, including negative Y and empty DSM columns. Biome payloads
and original chunk height metadata are preserved.

The general 70-test suite passes with four optional native skips; all nine
Bedrock/preview tests pass in the isolated native runtime. Minecraft client
import, rendering and save have **not** been tested. Existing translation and
world metadata remain tied to the supplied Bedrock version.

```sh
python -m tools.prepare_raw_preview --config raw-preview-config.json --output packed
/workspace/bedrock-venv/bin/python -m tools.export_raw_preview \
  --packed packed --baseline verified.mcworld --output raw.mcworld \
  --work native-world --report world-report.json
/workspace/bedrock-venv/bin/python -m tools.verify_raw_preview \
  --packed packed --world native-world-export-check --report world-report.json \
  --output full-verification.json
```

All output paths must be fresh. The config explicitly identifies registration,
DTM, DSM, intensity, classified cloud, LiDAR metadata, RGB archive, land cover,
GIS GeoJSON, broad label archive, fine pilot NPZ and pilot coverage receipt.
The machine-readable source report records hashes for every input. World and
full-verification receipts accompany this document in the download bundle.

EA P_10682 was surveyed 5 January 2022 (OGL-3.0); the cached satellite map is
2025 (Impact Observatory/Microsoft/Esri, CC-BY-4.0). GIS attribution/licensing
and acquisition metadata remain in the accompanying original source receipts.
Inputs can have different dates, coverage and resolutions. The user-supplied RGB
archive's acquisition/licensing scope remains unknown. The bundle is a private
diagnostic preview and does not establish permission to republish that imagery.
