# Wicker Man circuit and track evidence extraction — 2026-11-29

Extracted the updated user markings, the complete **mapped horizontal circuit**,
and original LiDAR returns along that circuit. Exported a small isolated native
review world. **The full 3-D track is not extracted or reconstructed.** The
new classifier retrieves only limited additional evidence and must not be
promoted into a complete ride model or accepted production changes.

## Uploaded world and exact supervision

The new ZIP is 10,998,726 bytes with
SHA-256 `2286a2b821110f5b3b312ebb8141e30065ed85a51881542f92385d5fd15f919b`.
Intake strips its single `meHgFCULY-o=` wrapper on a copy; source member bytes
and the uploaded archive remain unchanged. Existing `extract_structure_markers`
reuses the original raw atlas reference, requiring at least 99% identical source
subchunks. Actual unchanged fraction is **99.8654%**. Native palette decoding and
independent Amulet reads verify all **1,351 occupied markers**.

| Confirmed meaning | Markers | Measured-voxel targets | Unmeasured annotations |
|---|---:|---:|---:|
| Brown wool: track | 261 | 190 | 71 |
| Light-gray wool: supports | 898 | 459 | 439 |
| Orange wool: queue | 192 | 113 | 79 |

There are 588 human additions into air and one nonreturn surface annotation.
Only **762 measured voxels** train: 190 track positives and 572 reviewed
support/queue negatives. Unmeasured additions and unmarked returns never become
measured targets or automatic negatives. This campaign replaces the earlier
world's supervision rather than adding overlapping copies as independent data.
All samples remain one object/campaign group. No reviewed foliage/building
negative labels are available.

The **286 original returns inside the 190 reviewed track voxels** retain source
classes 4 (16 returns) and 5 (270 returns), both vegetation classes. This exposes
provider-class disagreement with the reviewed voxel semantics. A reviewed voxel
can contain mixed physical returns; it does not certify point-level purity.
Source classification is preserved, not rewritten as reviewed point truth.

## Complete mapped horizontal circuit

Select the connected OSM track component nearest the reviewed measured seeds,
without a park name, way-ID whitelist or coordinate-specific track algorithm.
Shared node IDs establish joins. Every node has degree two; reverse segments
where required and reject incomplete/branched/open topology. The selected
component contains these eight ways:

`834919977`, `1293691421`, `1293691422`, `1293691423`, `1293691424`,
`1293691425`, `1572080594`, `1572080595`.

The continuous closed 2-D circuit is **779.259m horizontally**, with 136 ordered
vertices. This is mapped plan length, not surveyed track length or a 3-D profile.
Median horizontal distance from reviewed seed voxel centres is **1.094m**;
the next nearest component's median distance is about 196m. No alignment shift
or width correction is fitted from those labels.

OSM database snapshot: **2026-11-29T03:35:06Z**. That is not a survey/as-built
date. The map and EA 2022 LiDAR may differ. Approximately **148.557m** of the
mapped circuit is tagged covered; such segments cannot gain automatic track
candidates from overhead returns. This does not establish actual tunnel or
interior geometry. `mapped-circuit-bng.geojson` retains EPSG:27700 XY only,
without fabricated elevations.

## Actual model trial and selected observations

Reuse cached source centroids/return counts and the existing 23 multiscale
physical shape/HAG descriptors. Add horizontal distance to the mapped circuit
as contextual input; never use source LiDAR semantic classes as training labels.
Compare shape-only against shape plus route distance. There is no single-valued
local curve assumption, so a reversing circuit can be searched.

Three seeds (41/42/43), 128-tree ExtraTrees models, depth seven/minimum leaf two,
training-only median imputation/missing indicators and three **3m horizontally
buffered** longitudinal folds. Neighbourhood geometry uses the unlabelled scene;
this is a transductive selected-object diagnostic, not independent full-circuit
validation. The positive labels also identify the relevant mapped component.
No final held-out object, foliage rejection or calibrated confidence claim.

| Diagnostic at fixed 0.8 threshold | Shape only | Shape + route |
|---|---:|---:|
| Mean per-seed precision against reviewed support/queue | 92.80% | 100% |
| Mean per-seed recall | 4.21% | 5.26% |
| Mean per-seed F1 | 8.04% | 9.98% |

The deployment-matched **all-three-model minimum-score gate** on held-out
shape+route predictions has TN/FP/FN/TP **572/0/186/4**, precision 100%, recall
**2.11%**, F1 4.12%. These negatives contain no reviewed foliage/buildings.
Low recall prevents promotion; the 100% value does not establish reliable
foliage rejection. All held-out scores, target labels and fold indices are
retained in the JSON for replay.

Search the entire mapped circuit, retaining candidates only when all three
models score at least 0.8, horizontal route distance is at most 2.5m, HAG is
0.75–40m, and the position is not reviewed/protected/covered by the map.

- Retain all **190 reviewed measured track voxels** and **71 user-added
  unmeasured track positions** as distinct categories.
- Select **27 unreviewed observed track candidates**. These are measured
  positions with an unaccepted semantic hypothesis, not verified track.
- Add **zero interpolated elevations, meshes or gap blocks**.
- **108 of 780 one-metre route bins** have reviewed or candidate measured
  support; **672 bins remain without selected measured support**. This is
  retrieval coverage, not physical completeness/recall. Unselected bins can
  contain actual track among their raw returns.
- Persist **666 ignored review observations**, one per suitable unresolved
  bin. Every queued training target stays **255**, never a propagated track
  label. Six unresolved bins lack a suitable unreviewed retrieval candidate.

## Original returns and persistent separation

`track-evidence.laz` contains **331 original returns in 217 measured voxels**:
286 returns in reviewed track voxels and 45 returns in the 27 candidate voxels.
User-added unmeasured geometry is excluded from measured point clouds.

`unclassified-route-corridor.laz` contains **15,404 original returns in 9,788
voxels**, covering the full mapped circuit's 4m horizontal search corridor.
It includes track, supports, foliage, ground and buildings; it is **not an
extracted track-only training target**. Keep this broad evidence for subsequent
separation instead of discarding low-scoring or occluded observations.

Both LAZ files preserve original source point fields, scale/offset, CRS and
opaque ExtraBytes. Decompressed selected-record bytes are independently hashed
and checked against bytes read from the original LAS, in source order. All
10,537,336 source records are scanned. Companion `.annotations.npz` files bind
output row order to original point ordinals, review states and model scores:

- 1: return inside a reviewed measured track voxel.
- 2: unaccepted model candidate voxel.
- 3: unclassified search-corridor voxel.
- 4: reviewed nontrack voxel.

The source contains multiple ExtraBytes VLRs and 13 opaque unregistered bytes.
Adding annotation dimensions caused an actual unreadable metadata rewrite in
laspy. The final implementation preserves original records/VLRs and stores
annotations in sidecars. Tests reproduce scaled and opaque fields; candidate
states never replace provider classification. Source and derived data share
survey lineage and cannot count as independent evidence.

## Native inspection world

`Wicker_Man_Track_Extraction_Review.mcworld`: **13,843 bytes**.
SHA-256: `c866014fa9b86e16c797ad51513bfe60eb217ea7921aab26ca2745131e94e39f`.
Spawn **2950,112,456**, preserving original raw-view coordinates.

- Red concrete: reviewed measured track voxels.
- Brown concrete: user-added unmeasured track annotations.
- Yellow concrete: unreviewed measured track candidates.
- Blue line on a flat gray inspection floor: mapped **2-D route projection**.
  Floor Y=76 is artificial; neither it nor the blue line is terrain/track height.

No park chunks, trees, buildings, support/queue context or player records are
copied into this isolated inspection world. Original uploaded/baseline worlds
remain unchanged. Concrete colours encode evidence status, not track materials.

The existing exporter/verifier checks **288 displayed track/annotation positions**,
16,128 artificial floor cells and native height entries, **16,416 expected/actual
nonair blocks across 63 chunks**, with no extra source/global entity records.
Amulet independently reopens and checks every displayed track block. The source
payload, models, predictions and extracted-return/sidecar files replay
identically. Minecraft client import/render/physics/play/save is **untested**.
The PNG is a data-derived map/3-D plot, not an in-game screenshot.

## Validation and next unresolved work

Main suite passes **125 total / 115 executed / 10 optional native skips**.
Minimal isolated native suite passes **52 total / 26 executed / 26 optional
GIS/vector/learning skips**. New tests cover reversed-node circuit assembly,
open/branched/incomplete/coordinate-conflicting routes, cyclic-track buffered
folds, exact original LAS fields/opaque bytes/point ordinals, source overwrite
rejection and a real isolated native export with all point blocks reopened.

The extraction is ready for further review/training, but complete track geometry
requires successful separation of the unresolved corridor, reviewed foliage and
building negatives, and independently aligned height evidence where overhead
LiDAR cannot see the track. Roofs/foliage cannot supply inferred tunnel heights.
Do not promote current predictions, fill the 672 bins by interpolation or merge
this inspection view into the accepted park world.

## Reproduction

```bash
# Native runtime: same confirmed colour-meaning JSON and original raw baseline.
python -m tools.extract_structure_markers --marked "$UPLOADED_ZIP" \
  --baseline "$RAW_BASELINE" --raw-packed "$RAW_PACKED" \
  --meanings "$CONFIRMED_MEANINGS" --output "$FRESH_INTAKE"

# GIS/structure-train runtime; original source inputs remain immutable.
python -m tools.extract_mapped_track --intake "$FRESH_INTAKE" \
  --context "$SHAPE_CONTEXT" --context-origin-xz 512 192 \
  --raw "$RAW_PACKED" --osm "$CACHED_RAW_OVERPASS_JSON" \
  --dtm "$DTM" --cloud "$ORIGINAL_LAS" --output "$FRESH_EXTRACTION"

# Existing native exporter, isolated mode; no model pickle deserialization.
python -m tools.export_track_comparison --isolated \
  --preview "$FRESH_EXTRACTION/preview" --output "$NEW_WORLD" \
  --work "$FRESH_NATIVE_WORK" --report "$NEW_NATIVE_REPORT"
```

Exact source identities, frames, results and native receipts are in the matching
JSON. The complete cached raw OSM snapshot is required; the earlier ways-only
GeoJSON is insufficient for topology/source lineage. Private world/model/data
binaries stay outside Git.

Contains Environment Agency LiDAR data © Environment Agency copyright and/or
database right, OGL v3.0. © OpenStreetMap contributors, ODbL 1.0:
<https://www.openstreetmap.org/copyright>. Keep these notices and source identities
with the derived route/point datasets. No original imagery is redistributed.
