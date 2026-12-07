# Measured wall and angled-face infill — 2026-11-29

The new native preview adds **1,084 inferred wall/face blocks on 52 mapped
building footprints**, preserving the previous roof repairs, track tiles, user
markings and every existing block. Of these additions, 505 belong to near-vertical
planes and 579 to oblique planes. This does not complete unseen facades or provide
reviewed wall/material labels. All additions remain unaccepted geometric inference.

## Actual source processing

Audited the full retained 2,048 × 1,088m crop and all 255 mapped footprints. The
initial pure-building-return pass yielded only 87 candidates, primarily angled
faces. It could not establish widespread vertical walls from roof-dominated points.

The final pass reuses the hash-verified 96,902 pure class-6 voxel centroids and
streams all 10,537,336 original EA P_10682/2022 returns. A bounded footprint-edge
search retains 39,826 below-roof returns in 25,201 occupied voxels, with measured
centroids/counts cached between runs. Vegetation, unclassified and mixed-return
positions are contextual geometry, not corrected semantic labels. No existing
source point is recoloured or used as automatic reviewed training supervision.
Cloud/DTM/DSM share the same survey lineage; source-class diversity is not
independent evidence. OSM context is differently dated and can be incomplete.

## Fitting complex faces

- Search within 1.5m of mapped exterior edges at least 3m long. Footprints define
  context, not the plane position or an invented wall volume. Under-roof returns
  are compared with measured terrain and a local 3×3 DSM maximum.
- Fit vertical and oblique hypotheses separately so dense sloping roof edges do
  not consume sparse vertical evidence. Multiple 3-D planes are supported; no
  normal is snapped to an axis or forced vertical. Plan normals must agree with
  the edge's horizontal search orientation within 25°, with normal-Y at most 0.8.
- Minimum 12 inlier voxels, 0.20m plane tolerance, non-degenerate 2-D surface span,
  and two separated metre bins each containing at least 1.5m of vertical support.
  Each plane additionally needs at least four original pure class-6 seeds spread
  at least 2m along the edge. Foliage/context alone cannot establish a new plane.
- Every triangle uses original measured vertices: maximum 3-D edge 4m, nearest
  vertex 1.75m, and at most 4m from the fixed original building seeds. New fills
  never become anchors. Interpolation stays within the measured triangle mesh.
- Voxelize actual plane/cube intersections, including diagonal and tilted faces,
  to connect quantization cracks without forcing rectangular walls or roof
  thickness. Curved detail and unsupported junctions remain unknown.
- Preserve the lower 2.5m door zone, mapped ruin/courtyard columns, open shelters,
  and potential enclosed rectangular openings of at least two projected cells.
  Added blocks themselves must stay wholly above the lower door zone; plane
  samples alone do not guarantee this for tilted/quantized surfaces.
  Thirty potential opening cells are withheld in the final audit; these are a
  precaution, not verified windows. Small/unrecorded openings can remain ambiguous.
- Withhold 692 competing proposal occurrences at ambiguous overlaps. Counts are
  proposed voxels, not numbers of independent holes, buildings or validation votes.

The existing `wall` placement bucket includes oblique facade/facet patches; it
is not a reviewed semantic class. Near-vertical means |normal-Y|≤0.25 (about
14.5° from vertical). The other faces are sloped; some can be roof-edge features.
There is no building-model training, calibrated confidence or park-wide accuracy
claim in this cycle.

## Heritage context correction

An untagged footprint lies only 3.84m from the mapped Towers ruins. A second
untagged neighbour also falls within an 8m review buffer. Adjacency cannot prove
these are intact facades whose openings should be sealed. The final pass therefore
withholds new infill for known historic structures and nearby-ruin footprints,
including Flag Tower. This is a conservative review flag, not a new ruin label.

Heritage exclusions reduced the broader 1,745-candidate / 63-footprint trial to
1,262 candidates. Checking whole-block bottoms against terrain, rather than only
fitted plane samples, withheld another 178 unique blocks that could enter the
lower door zone. The final world adds 1,084 blocks on 52 footprints. Known ruin/courtyard exclusions retain 1,837 protected columns.
The earlier roof baseline contains **416 unaccepted roof additions** in these
now-flagged footprints. They remain unchanged and are listed in a separate
heritage-review queue. They are not confirmed errors, verified roofs or accepted
training labels; no automatic rollback or further wall infill is performed there.

## Native export and verification

`Alton_Park_Walls_And_Faces_Updated.mcworld`: **11,023,677 bytes**.
SHA-256: `56b7b858e8e41785bc0f9b39c582c5f0ddcd20b1d62a886100c5f57394edc54d`.
Baseline roof world remains unchanged at SHA-256
`03a1d9625e439f81142b2c9d304f7c9f218ecda8ded742fd887bfeb8422b9637`.

Orange concrete marks new wall/angled-face candidates; cyan retains earlier roof
inferences. The original raw class colours and wool annotations stay intact.
Example: Towers Trading Company receives 49 additions; use `/tp 2748 103 296`.
TH13TEEN Station receives 98; use `/tp 2816 102 952`. These examples identify
source footprints, not a guarantee that every opening/feature was reconstructed.

The existing diagnostic exporter appends only into air in a fresh world copy.
For contextual anchors it additionally verifies the exact source palette against
the hash-checked raw payload and native world; original class-6 plane seeds must
remain distinct white source voxels. Human changes/registration conflicts cause
withholding. Source colours are never promoted to accepted material labels.
The audit is bound to the exact roof-world baseline hash.

Every addition passes native codec round-trip, exact affected-array comparison,
export/re-extraction equality and an independent Amulet block read. A second
verifier compares all changed geometry with the baseline and checks all
8,969,728 height columns across the park and auxiliary views. Native relative
height encoding from the previous fix is retained; only new column tops need
updates. Biome payloads, unrelated records and non-database assets are preserved.
LevelDB compaction keeps this full world below 13 MB.

Minecraft client import/render/play/save was **not tested**. Production patch
acceptance/budgets and the ground/track models remain unchanged. Larger missing
walls, interiors, uncertain openings and fine curved architecture need additional
aligned evidence and reviewed labels; this preview does not invent them.

## Reproduction

Use the existing GIS runtime and the previous roof audit/native receipts:

```sh
python -m tools.repair_park_facades --raw "$RAW" --roof-audit "$ROOF_AUDIT" --roof-native "$ROOF_RECEIPT" --dtm "$DTM" --dsm "$DSM" --osm "$OSM" --cloud "$CLOUD" --output "$AUDIT"
```

Use fresh paths in the isolated pinned Bedrock runtime:

```sh
python -m tools.export_raw_preview --packed "$RAW" --baseline "$ROOF_WORLD" --output "$WORLD" --work "$WORK" --report "$REPORT" --surface-audit "$AUDIT" --allow-surface-preview
python -m tools.verify_raw_preview --packed "$RAW" --world "$EXTRACTED_OUTPUT" --baseline-extracted "$EXTRACTED_ROOF_WORLD" --report "$REPORT" --output "$VERIFICATION"
```

The matching JSON records exact counts and input/artifact hashes. Measured context,
plane/proposal receipts, applied native edits, the heritage queue and a source-voxel
comparison are saved outside Git in the downloadable evidence bundle. Generated
orange/cyan geometry must remain separate from accepted ground-truth labels.

Local regression suite: 113 total, seven optional native skips. Minimal isolated
native suite: 40 total, 21 execute/pass and 19 optional GIS/vector/learning skips.
Tests cover tilted/diagonal planes, multiple facets, opening masks, line rejection,
raw-context anchor binding and untagged neighbours of mapped ruins. The live park
trial and full native before/after audit verify actual world placement.
