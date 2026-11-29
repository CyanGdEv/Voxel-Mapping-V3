# Structural context review from the reported raw-world defects

The supplied screenshots identify foliage/structure confusion, incomplete roof
and wall samples, and sparse geometry around Wicker Man, Oblivion, the monorail
and Towers ruins. The green blocks in this atlas encode EA vegetation classes;
they are not predictions from the trained ground-surface U-Net. That model's
ground-material targets do not provide a trained ride/building classifier.

This cycle implements measured local-shape analysis, a bounded connection
proposer and an actual native Bedrock review world. It does not claim to solve
complete structures or to accept unreviewed semantic classifications.

## Changes

`local_shape_metrics` in the existing `lidar_shells.py` measures linearity,
planarity, scattering and roughness from measured voxel centroids. Neighbourhoods
use at most 24 observed occupied voxels within 2.5m, with at least six required.
Repeated returns in one voxel do not become distributed spatial support.
Descriptors are not calibrated class probabilities; sparse/degenerate support
remains unknown.

The new `tools.audit_structure_context` CLI attaches existing OSM building and
ride context on the recovered BNG grid. Four-metre ride buffers are **search
corridors**, not track widths or solid structure volumes. Overlapping mapped
features are ambiguous. Underground track is excluded. Neither a footprint nor
a green class becomes ground truth.

The gap proposer uses original observations only:

- A planar connection requires two nonparallel opposing pairs of anchors with
  the same mapped feature ID. The tool restricts these anchors to predominantly
  EA class-6 voxels with locally planar shape.
- A line connection requires four same-feature, locally linear anchors on both
  sides of a one-voxel gap.
- Fits must have at most 0.20m roughness and intersect the proposed voxel cube.
  The largest permitted anchor span is 2√2 metres. No iteration grows a surface
  using previously inferred points.
- Occupied cells, unknown terrain, near-ground candidates and protected ruin
  columns cannot be filled. Larger gaps are left unresolved. Separate feature
  hypotheses for the same voxel remain unresolved.

These are review hypotheses. A small window can resemble a sampling hole;
the geometry tests alone do not establish that a connection should be built.

An existing canopy bug was also fixed: `repair_lidar_canopy` could remove a leaf
overlapping protected structure, then reinsert it during pinhole closing. It now
retains the protected mask through closing, including generator inputs, and
reports only permitted additions. This helper was not used to make the raw
atlas, so that bug is not claimed as the cause of the screenshot classifications.

## Executed real-data audit

The six visible camera coordinates were mapped from the raw view's layout offset
X=2304 into two chunk-aligned source crops. Screenshots locate review areas;
their individual white markers were not recovered as exact voxel labels.

| Area | Source crop X,Z,width,height | Raw points | Occupied voxels | Semantic review candidates | Short gap candidates |
|---|---|---:|---:|---:|---:|
| West structures | 0,576,512,512 | 1,545,483 | 804,299 | 541 | 104 |
| Central structures | 512,192,512,512 | 976,912 | 651,292 | 312 | 91 |
| Total | Two 512m-square crops | 2,522,395 | 1,455,591 | 853 | 195 |

All 195 connections are planar. No line connection passed the stricter tests.
This is not evidence that the rides are complete or that green voxels elsewhere
are correct vegetation. The source scan covers all 10,537,336 cached LAS points;
425 flagged/noise/invalid-return-metadata points are excluded consistently with
the raw atlas.

Examples of flags within mapped contexts:

- Towers ruins: 114 possible semantic conflicts among 4,156 elevated occupied
  voxels; 1,788 of those source voxels have vegetation-majority returns.
- Above-ground Oblivion ways: 84 possible conflicts across five mapped segments.
- Two central monorail ways: 109 possible conflicts. Their elevated occupied
  voxels are mostly vegetation-majority in the EA classification.

Those are corridor/footprint observations, not counts of confirmed mistaken
ride/building voxels. Real vegetation can coexist in the same corridor. Wicker
Man's mapped attraction point falls inside the central crop; proximity to that
point does not label its supports or determine their geometry.

The ruin footprint protects 1,837 columns against gap filling. No complete roof
is added to the ruins; no arch/window or original missing wall is inferred closed.
Ruin walls with larger gaps need reviewed surfaces and opening boundaries, or
aligned reusable surveys/drawings. Unseen building facades cannot be recovered
accurately from an airborne footprint and sparse points alone.

The LiDAR is dated 5 January 2022; the mapped OSM snapshot is 29 November 2026.
Their temporal alignment is unverified. Current ride names/layouts may postdate
the survey and must not be treated as a dated 2022 as-built record. Context and
geometry descriptors remain dependent on their original source lineages.

## Review-world download

`Alton_Structure_Context_Review.mcworld`: 8,629,728 bytes, SHA-256
`34e4be2e5ee41de2cc476eb28e8cb4cee6dedd7df2130aad6ffb0acf55dd4144`.

It preserves the complete raw reference and adds two translated 3-D review tiles:

| View | Layout origin X,Z | Example teleport |
|---|---|---|
| Original raw reference | 2304,0 | `/tp 2660 140 722` |
| West review crop | 0,0 | `/tp 320 140 190` near the ruins; `/tp 140 140 120` near Oblivion |
| Central review crop | 640,0 | `/tp 857 150 256` near screenshot 2; `/tp 809 150 195` near the mapped Wicker Man attraction point |

Original raw-reference spawn/platform is retained. Existing players may keep
their imported position. In the review tiles, yellow marks possible semantic
conflicts, cyan marks inferred planar connections and orange would mark inferred
line connections. White/green/magenta elsewhere retain their original source
display meaning. These colours are not final Minecraft construction materials.

All 1,455,591 original crop point positions are present. Exactly 853 display
colours change at the flagged positions, and 195 new inferred positions are
added. None replaces an observed voxel. Every candidate is at least 2m above
the local known terrain; measured minimum candidate-centre clearances are 2.562m
west and 2.165m central. These translated views do not alter the production park
or the original raw-reference geometry.

`Alton_Structure_Context_Review_Queue.zip` is 73,795 bytes. It contains all 853
exact semantic-review locations and the 195 geometry proposals with measured
anchors/source IDs. Semantic targets remain ignored (255); zero new labels or
repairs are accepted. The queue includes source-grid, raw-reference and review
tile coordinates, descriptors, return counts and explicit epoch uncertainty.

The source-map preview enlarges candidate symbols for visibility; it is not a
Minecraft screenshot. Original and accepted-repair world hashes remain unchanged.

## Both directions of label confusion and confirmed markers

The bidirectional review pass also flags 3,935 source class-6 voxels whose local
shape is irregular/volumetric: 2,788 west and 1,147 central. These might be foliage
misclassified as building, or genuine corners, joints and complex structures.
They are not automatically relabelled, removed or recoloured in the review world.
Combined with the first 853 flags, the supplementary queue contains 4,788 ignored
semantic targets. Tests ensure sparse/unknown geometry cannot become a confident
review classification. The CLI now emits both flag directions from the same
measured descriptors, and replay confirms the first 853 flags are unchanged.

The user confirmed **white wool = ride support structure** and **brown wool =
ride track**. `structural_marker_review_2026-11-29.json` records these meanings.
The saved world was subsequently received and its occupied markers extracted;
see `marked_world_supervision_2026-11-29.md`. Its actual support-looking colour is
light-gray wool, whose meaning remains pending, and orange wool is also present.
Confirming marker meaning does not label nearby source points.

`Alton_Structure_Bidirectional_Review_Queue.zip` contains both directions, the
measured-anchor proposals and marker schema. Source dates, original class counts,
exact coordinate systems and ignored-label status are retained. The original
8.6 MB review world remains unchanged by this additional audit.

## Validation and reproduction

The 84-test suite passes with four optional native skips; all eleven separate
native tests pass. New regressions cover lines versus planes/sparse support,
protected ruin/opening columns, feature separation, nonrecursive large-gap
preservation, the canopy collision bug and custom point-overlay coordinates.

Native audits check every 524,288 added terrain skin cells, all 1,455,786 display
point voxels and every corresponding height entry. Both native non-air counts
agree exactly. Every one of the 43,229 original raw-reference database records
survives the export chain unchanged. Re-extraction, complete database comparison
and independent Amulet reopening pass. The latest world has not been tested in
the Minecraft client.

Replaying the final geometric cube-intersection rules on the cached measured
descriptors reproduces the exact 104/91 exported proposals. Independent point-set
comparison confirms all raw crop points survive and colour changes are confined
to the 853 semantic-review positions. JSON receipts record source/artifact/code
hashes and the exact camera/crop configuration.

Run the audit with `python -m tools.audit_structure_context --config CONFIG.json
--output FRESH_DIRECTORY`. Config declares the LAS, dated raw-payload identity,
DTM, registration, OSM and bounded source crops. In the pinned native runtime,
use `tools.export_raw_preview` with each area's emitted `layout.json`, chaining
fresh copies; `tools.verify_raw_preview` checks the full added views.

The subsequent marked-world ingestion supplies exact coordinates for confirmed
track labels. Pending colour meanings and reviewed opening/surface boundaries
remain necessary before broader support, monorail or ruin reconstruction. The
screenshots alone do not promote whole structures into accepted geometry.
